"""Optional last-resort lookup on the manufacturer's own website (off unless IW_WEB_LOOKUP=1).

barcode -> UPCitemdb (name + brand) -> SearXNG search "<brand> <name> ingredients"
-> manufacturer domain / SmartLabel pages only (retailers are never fetched)
-> robots.txt check -> fetch -> extract ingredient list -> grounding check -> cached.

Guardrails: web data is labelled as such, can add flags but never proves an allergen is
absent, every extracted item must appear word for word in the page text, and a product whose
name/brand does not clearly match is returned with needs_confirmation set.
"""
from __future__ import annotations

import re
import sqlite3
import time
import urllib.robotparser
from functools import lru_cache
from urllib.parse import urlparse

import requests

from ingrediwise import config
from ingrediwise.kb.load_kb import connect, norm
from ingrediwise.schemas import LogEntry, ProductMeta
from ingrediwise.tools.checks import ungrounded_items
from ingrediwise.tools.parse import ingredient_section, split_top_level

RETAILERS = ("amazon.", "walmart.", "target.com", "sephora.", "ulta.", "cvs.com", "walgreens.", "kroger.",
             "ebay.", "instacart.", "costco.", "etsy.", "iherb.", "boots.com", "tesco.", "wholefoodsmarket.",
             "samsclub.", "bestbuy.", "aliexpress.", "temu.", "shein.")
TRUSTED_LABEL_SITES = ("smartlabel.org", "smartlabel.")


def _get(url: str, **kw) -> requests.Response:
    return requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=config.WEB_TIMEOUT_S, **kw)


# ---------------------------------------------------------------- cache (URL + date)
def _con() -> sqlite3.Connection:
    con = connect()
    con.execute("CREATE TABLE IF NOT EXISTS web_cache (code TEXT PRIMARY KEY, json TEXT, url TEXT, fetched_at REAL)")
    return con


def _cache_get(code: str) -> ProductMeta | None:
    con = _con()
    row = con.execute("SELECT json, fetched_at FROM web_cache WHERE code=?", (code,)).fetchone()
    con.close()
    if row and time.time() - row[1] < config.CACHE_DAYS * 86400:
        return ProductMeta.model_validate_json(row[0])
    return None


def _cache_put(code: str, p: ProductMeta) -> None:
    con = _con()
    con.execute("INSERT OR REPLACE INTO web_cache VALUES (?,?,?,?)", (code, p.model_dump_json(), p.url, time.time()))
    con.commit()
    con.close()


# ---------------------------------------------------------------- steps
def upc_name(code: str) -> tuple[str, str] | None:
    """(brand, title) from UPCitemdb's free trial endpoint (no key, ~100 lookups/day)."""
    r = _get("https://api.upcitemdb.com/prod/trial/lookup", params={"upc": code})
    if r.status_code != 200:
        return None
    items = r.json().get("items") or []
    if not items:
        return None
    return items[0].get("brand") or "", items[0].get("title") or ""


def search(query: str) -> list[dict]:
    if not config.SEARXNG_URL:
        raise RuntimeError("No search provider: set SEARXNG_URL to a SearXNG instance with JSON output enabled.")
    r = _get(config.SEARXNG_URL.rstrip("/") + "/search", params={"q": query, "format": "json"})
    r.raise_for_status()
    return r.json().get("results", [])[:10]


def _brand_tokens(brand: str) -> list[str]:
    return [t for t in norm(brand).split() if len(t) >= 3 and t not in {"inc", "llc", "the", "company", "co", "brands"}]


def rank_results(results: list[dict], brand: str) -> list[str]:
    """Manufacturer domain first, then SmartLabel. Everything else (incl. retailers) is skipped."""
    tokens = _brand_tokens(brand)
    own, label = [], []
    for res in results:
        url = res.get("url") or ""
        host = urlparse(url).netloc.lower()
        if not host or any(r in host for r in RETAILERS):
            continue
        squashed = host.replace("-", "").replace(".", "")
        if tokens and any(t in squashed for t in tokens):
            own.append(url)
        elif any(s in host for s in TRUSTED_LABEL_SITES):
            label.append(url)
    return own + label


@lru_cache(maxsize=64)
def _robots(host_url: str) -> urllib.robotparser.RobotFileParser:
    rp = urllib.robotparser.RobotFileParser()
    try:
        r = _get(host_url + "/robots.txt")
        rp.parse(r.text.splitlines() if r.status_code == 200 else [])
    except requests.RequestException:
        rp.parse([])
    return rp


def allowed(url: str) -> bool:
    u = urlparse(url)
    return _robots(f"{u.scheme}://{u.netloc}").can_fetch(config.USER_AGENT, url)


def page_text(html: str) -> tuple[str, str]:
    """(title, main text) of a page."""
    title = (re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S) or [None, ""])[1].strip()
    try:
        import trafilatura
        text = trafilatura.extract(html, include_tables=True, favor_recall=True) or ""
    except ImportError:
        text = ""
    if not text:
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
        text = re.sub(r"<br\s*/?>|</p>|</li>|</div>", "\n", text, flags=re.I)
        text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", title), text


def product_matches(page: str, title: str, brand: str, name: str) -> bool:
    hay = norm(title + " " + page[:5000])
    b_ok = not _brand_tokens(brand) or any(t in hay for t in _brand_tokens(brand))
    words = [w for w in norm(name).split() if len(w) >= 4 and w not in set(_brand_tokens(brand))]
    n_ok = not words or sum(w in hay for w in words) >= max(1, len(words) // 2)
    return b_ok and n_ok


def extract_deterministic(text: str) -> tuple[list[str], float]:
    section, found = ingredient_section(text)
    if not found:
        return [], 0.0
    items = split_top_level(section)
    return items, (0.8 if len(items) >= 3 else 0.3)


def web_lookup(codes: list[str], known: ProductMeta | None = None, log: list[LogEntry] | None = None,
               extractor=None) -> ProductMeta | None:
    """extractor(text, brand, name) -> (items, traces, confidence, name_on_page) lets agent mode
    plug in the LLM extraction prompt; the default is the deterministic heading cutter."""
    log = log if log is not None else []
    code = codes[0]
    if (hit := _cache_get(code)) is not None:
        log.append(LogEntry(node="web_lookup", detail=f"cache:{hit.url}", cache_hit=True))
        return hit
    try:
        brand, name = (known.brand, known.name) if known and known.name else (upc_name(code) or ("", ""))
        if not name:
            log.append(LogEntry(node="web_lookup", detail="no product name for this barcode"))
            return None
        urls = rank_results(search(f"{brand} {name} ingredients"), brand)
    except (requests.RequestException, RuntimeError, ValueError) as e:
        log.append(LogEntry(node="web_lookup", detail=f"error: {e}"))
        return None

    for url in urls[:3]:                       # one request at a time, at most 3 pages
        if not allowed(url):
            log.append(LogEntry(node="web_lookup", detail=f"robots.txt disallows {url}"))
            continue
        t = time.perf_counter()
        try:
            r = _get(url)
        except requests.RequestException as e:
            log.append(LogEntry(node="web_lookup", detail=f"fetch error {url}: {e.__class__.__name__}"))
            continue
        if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
            continue
        title, text = page_text(r.text)
        if extractor:
            items, traces, conf, _ = extractor(text, brand, name)
        else:
            (items, conf), traces = extract_deterministic(text), []
        dropped = ungrounded_items(items, text)          # hallucination guard: word for word on the page
        items = [i for i in items if i not in dropped]
        log.append(LogEntry(node="web_lookup", detail=f"{url}: {len(items)} items, {len(dropped)} ungrounded dropped",
                            latency_ms=(time.perf_counter() - t) * 1000))
        if len(items) < 2:
            continue
        host = urlparse(url).netloc
        p = ProductMeta(source="web", category=known.category if known else "unknown", name=name, brand=brand,
                        barcode=code, ingredients_text=", ".join(items), traces_text=", ".join(traces), url=url,
                        web_data=True, extraction_confidence=conf,
                        warnings=[f"Ingredients found on {host}; they may differ from your package. "
                                  "Web data can add warnings but cannot confirm an allergen is absent: check the label."])
        if not product_matches(text, title, brand, name):
            p.needs_confirmation = f'Is this your product? "{title or host}" ({url})'
        _cache_put(code, p)
        return p
    log.append(LogEntry(node="web_lookup", detail=f"no usable manufacturer page ({len(urls)} candidates)"))
    return None

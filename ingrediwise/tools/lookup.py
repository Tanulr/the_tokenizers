"""Barcode -> product: SQLite cache -> Open Food Facts -> USDA FoodData Central -> Open Beauty Facts
(-> optional manufacturer-site web lookup). Each source gets a short timeout; errors fall through."""
from __future__ import annotations

import json
import re
import sqlite3
import time

import requests

from ingrediwise import config
from ingrediwise.kb.load_kb import connect
from ingrediwise.schemas import LogEntry, ProductMeta

OFF_FIELDS = "product_name,brands,ingredients_text_en,ingredients_text,traces,allergens_tags,traces_tags,quantity"
SOURCES = [
    ("openfoodfacts", "food", "https://world.openfoodfacts.org/api/v2/product/{code}.json"),
    ("usda", "food", "https://api.nal.usda.gov/fdc/v1/foods/search"),
    ("openbeautyfacts", "cosmetic", "https://world.openbeautyfacts.org/api/v2/product/{code}.json"),
]


def code_variants(barcode: str) -> list[str]:
    """UPC-A (12) and EAN-13 are the same number with/without a leading 0; GTIN-14 adds more zeros."""
    code = re.sub(r"\D", "", barcode or "")
    if not code:
        return []
    if len(code) == 8:          # EAN-8 / UPC-E: no zero-padding equivalents
        return [code]
    core = code.lstrip("0") or "0"
    out = [code]
    for n in (13, 12):
        if len(core) <= n and core.zfill(n) not in out:
            out.append(core.zfill(n))
    return out


def check_digit_ok(code: str) -> bool:
    if not code.isdigit() or len(code) not in (8, 12, 13, 14):
        return False
    digits = [int(c) for c in code]
    body, check = digits[:-1], digits[-1]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


# ---------------------------------------------------------------- cache
def _cache_con() -> sqlite3.Connection:
    con = connect()
    con.execute("CREATE TABLE IF NOT EXISTS product_cache (code TEXT PRIMARY KEY, json TEXT, fetched_at REAL)")
    return con


def cache_get(code: str) -> ProductMeta | None:
    con = _cache_con()
    row = con.execute("SELECT json, fetched_at FROM product_cache WHERE code=?", (code,)).fetchone()
    con.close()
    if row and time.time() - row[1] < config.CACHE_DAYS * 86400:
        return ProductMeta.model_validate_json(row[0])
    return None


def cache_put(code: str, p: ProductMeta) -> None:
    con = _cache_con()
    con.execute("INSERT OR REPLACE INTO product_cache VALUES (?,?,?)", (code, p.model_dump_json(), time.time()))
    con.commit()
    con.close()


# ---------------------------------------------------------------- sources
def _get(url: str, **kw) -> requests.Response:
    return requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=config.LOOKUP_TIMEOUT_S, **kw)


def _off_like(source: str, category: str, url: str, codes: list[str]) -> ProductMeta | None:
    for code in codes:
        r = _get(url.format(code=code), params={"fields": OFF_FIELDS})
        if r.status_code == 404:
            continue
        r.raise_for_status()
        data = r.json()
        if data.get("status") != 1:
            continue
        p = data.get("product") or {}
        traces = p.get("traces") or ""
        if "en:nuts" in (p.get("traces_tags") or []) and "nut" not in traces.lower():
            traces = ", ".join(x for x in [traces, "tree nuts"] if x)
        return ProductMeta(
            source=source, category=category, name=p.get("product_name") or "", brand=p.get("brands") or "",
            barcode=code, ingredients_text=p.get("ingredients_text_en") or p.get("ingredients_text") or "",
            traces_text=traces, db_allergen_tags=list(p.get("allergens_tags") or []),
            url=url.format(code=code).replace("/api/v2/product/", "/product/").replace(".json", ""),
        )
    return None


def _usda(codes: list[str]) -> ProductMeta | None:
    r = _get(SOURCES[1][2], params={"query": codes[0], "dataType": "Branded", "pageSize": 10,
                                    "api_key": config.USDA_API_KEY})
    r.raise_for_status()
    want = {c.lstrip("0") for c in codes}
    for f in r.json().get("foods", []):
        if (f.get("gtinUpc") or "").lstrip("0") in want:
            return ProductMeta(
                source="usda", category="food", name=(f.get("description") or "").title(),
                brand=f.get("brandName") or f.get("brandOwner") or "", barcode=f.get("gtinUpc"),
                ingredients_text=f.get("ingredients") or "",
                url=f"https://fdc.nal.usda.gov/food-details/{f.get('fdcId')}/nutrients",
            )
    return None


def lookup_product(barcode: str, log: list[LogEntry] | None = None, use_web: bool | None = None) -> ProductMeta:
    """Never raises for 'not found': returns needs_photo=True so the caller asks for a photo."""
    log = log if log is not None else []
    codes = code_variants(barcode)
    if not codes:
        return ProductMeta(source="none", needs_photo=True, warnings=["That barcode has no digits."])
    warnings = [] if any(check_digit_ok(c) for c in codes) else [
        f"{codes[0]} does not have a valid UPC/EAN check digit; it may be mistyped."]

    t = time.perf_counter()
    if (hit := cache_get(codes[0])) is not None:
        log.append(LogEntry(node="lookup", detail=f"cache:{hit.source}", cache_hit=True,
                            latency_ms=(time.perf_counter() - t) * 1000))
        return hit

    found: ProductMeta | None = None
    errors = []
    for source, category, url in SOURCES:
        t = time.perf_counter()
        try:
            p = _usda(codes) if source == "usda" else _off_like(source, category, url, codes)
            log.append(LogEntry(node="lookup", detail=f"{source}:{'hit' if p else 'miss'}", cache_hit=False,
                                latency_ms=(time.perf_counter() - t) * 1000))
        except (requests.RequestException, ValueError) as e:
            errors.append(f"{source}: {e.__class__.__name__}")
            log.append(LogEntry(node="lookup", detail=f"{source}:error {e.__class__.__name__}", cache_hit=False,
                                latency_ms=(time.perf_counter() - t) * 1000))
            continue
        if p and p.ingredients_text.strip():
            found = p
            break
        if p and found is None:
            found = p  # product known but no ingredient list: keep the name/brand for the web step

    if (found is None or not found.ingredients_text.strip()) and (config.WEB_LOOKUP if use_web is None else use_web):
        from ingrediwise.tools import web
        t = time.perf_counter()
        wp = web.web_lookup(codes, known=found, log=log)
        log.append(LogEntry(node="web_lookup", detail="hit" if wp else "miss", latency_ms=(time.perf_counter() - t) * 1000))
        if wp:
            found = wp

    if found is None:
        detail = f" ({'; '.join(errors)})" if errors else ""
        return ProductMeta(source="none", barcode=codes[0], needs_photo=True, warnings=warnings + [
            f"Barcode {codes[0]} was not found in Open Food Facts, USDA or Open Beauty Facts{detail}. "
            "Take a photo of the ingredient list, or paste it."])
    found.warnings = warnings + found.warnings
    if not found.ingredients_text.strip():
        found.needs_photo = True
        found.warnings.append(f"Found {found.name or 'the product'} in {found.source}, but no ingredient list is "
                              "recorded. Take a photo of the ingredient list, or paste it.")
    else:
        if len(re.split(r"[,;]", found.ingredients_text)) < 3:
            found.warnings.append(f"The ingredient list from {found.source} is very short and may be incomplete. "
                                  "Compare it with the physical label.")
        if not found.web_data:   # web results are cached by web.py with their URL and date
            cache_put(codes[0], found)
    return found

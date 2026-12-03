"""IngrediWise backup pipeline: lookup -> extract -> parse -> match -> rules -> explain.

Everything is deterministic except `extract_from_photo`, which makes one Claude
vision call. Each step is a plain function so it can later be wrapped as a
LangGraph node without a rewrite.
"""
from __future__ import annotations

import base64
import io
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import requests
from rapidfuzz import fuzz, process

HERE = Path(__file__).parent
KB = json.loads((HERE / "kb.json").read_text())
PROFILES = json.loads((HERE / "profiles.json").read_text())
SOURCES = KB["sources"]
ENTRIES = {e["id"]: e for e in KB["ingredients"]}

USER_AGENT = "IngrediWise/0.1 (student project)"
FUZZY_CUTOFF = 85  # fuzzy hits only count for flagged entries, so recall wins

# --------------------------------------------------------------------------
# Rules: condition -> {tag: severity}. Severity order matters for display.
# --------------------------------------------------------------------------
SEVERITY_ORDER = {"confirmed": 0, "caution": 1, "uncertain": 2}

RULES = {
    "tree_nut_allergy": {
        "tree_nut": "confirmed",
        "may_contain:tree_nut": "uncertain",
        "undisclosed_mix": "uncertain",
    },
    "eczema": {  # skin-contact concerns; not applied to food
        "fragrance": "caution",
        "fragrance_allergen": "caution",
        "preservative_allergen": "caution",
        "irritant": "caution",
        "dye": "caution",
    },
    "fragrance_sensitivity": {"fragrance": "caution", "fragrance_allergen": "caution"},
}
SKIN_ONLY_CONDITIONS = {"eczema", "fragrance_sensitivity"}

CONDITION_LABEL = {
    "tree_nut_allergy": "your tree-nut allergy",
    "eczema": "your eczema",
    "fragrance_sensitivity": "your fragrance sensitivity",
}
TAG_PHRASE = {
    "tree_nut": "a tree-nut ingredient",
    "fragrance": "an added fragrance, a common eczema trigger",
    "fragrance_allergen": "a recognized fragrance allergen",
    "preservative_allergen": "a preservative known to cause contact allergy",
    "irritant": "a commonly reported skin irritant",
    "dye": "a dye that can irritate sensitive skin",
    "undisclosed_mix": "a grouped ingredient whose individual components are not disclosed",
}


# --------------------------------------------------------------------------
# Data classes
# --------------------------------------------------------------------------
@dataclass
class Product:
    source: str  # "openfoodfacts" | "openbeautyfacts" | "photo" | "text"
    category: str  # "food" | "skin" | "unknown"
    name: str = ""
    ingredients_text: str = ""
    may_contain_text: str = ""
    db_allergen_tags: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    ocr_variant: str = ""


@dataclass
class Match:
    raw: str  # as written on the label
    entry_id: str | None  # None -> unrecognized
    method: str  # exact | contains | fuzzy | none
    score: float = 100.0
    may_contain: bool = False


@dataclass
class Flag:
    severity: str
    condition: str
    tag: str
    match: Match | None
    explanation: str


@dataclass
class Result:
    product: Product
    profile_id: str
    matches: list[Match]
    flags: list[Flag]
    unrecognized: list[str]
    summary: str


class PipelineError(Exception):
    """Raised for user-facing failures (not found, bad photo, API error)."""


# --------------------------------------------------------------------------
# 1. Lookup (Open Food Facts -> Open Beauty Facts)
# --------------------------------------------------------------------------
LOOKUP_SOURCES = [
    ("openfoodfacts", "food", "https://world.openfoodfacts.org/api/v2/product/{code}.json"),
    ("openbeautyfacts", "skin", "https://world.openbeautyfacts.org/api/v2/product/{code}.json"),
]
LOOKUP_FIELDS = "product_name,brands,ingredients_text_en,ingredients_text,traces,allergens_tags,traces_tags"


def lookup_barcode(barcode: str, timeout: float = 6.0) -> Product:
    code = re.sub(r"\D", "", barcode)
    if not code:
        raise PipelineError("Barcode must contain digits.")
    errors = []
    for source, category, url in LOOKUP_SOURCES:
        try:
            r = requests.get(
                url.format(code=code),
                params={"fields": LOOKUP_FIELDS},
                headers={"User-Agent": USER_AGENT},
                timeout=timeout,
            )
        except requests.RequestException as e:
            errors.append(f"{source}: {e.__class__.__name__}")
            continue
        if r.status_code == 404:
            continue
        if r.status_code != 200:
            errors.append(f"{source}: HTTP {r.status_code}")
            continue
        data = r.json()
        if data.get("status") != 1:
            continue
        p = data.get("product", {})
        text = p.get("ingredients_text_en") or p.get("ingredients_text") or ""
        name = " - ".join(x for x in [p.get("brands", ""), p.get("product_name", "")] if x)
        product = Product(
            source=source,
            category=category,
            name=name or code,
            ingredients_text=text,
            may_contain_text=p.get("traces", "") or "",
            db_allergen_tags=list(p.get("allergens_tags", []) or []),
        )
        for t in p.get("traces_tags", []) or []:
            if t == "en:nuts" and "nut" not in product.may_contain_text.lower():
                product.may_contain_text += ", tree nuts"
        if text and len(split_top_level(text)) < 3:
            product.warnings.append(
                f"The ingredient list in {source} is very short and may be incomplete. Compare it with the physical label."
            )
        if not text:
            product.warnings.append(
                f"Found in {source}, but no ingredient list is recorded. Try a label photo or paste the ingredients."
            )
        return product
    detail = f" ({'; '.join(errors)})" if errors else ""
    raise PipelineError(
        f"Barcode {code} not found in Open Food Facts or Open Beauty Facts{detail}. "
        "Try a label photo or paste the ingredients."
    )


# --------------------------------------------------------------------------
# 2. Extraction from a photo (the only LLM call)
# --------------------------------------------------------------------------
EXTRACT_MODEL = "claude-opus-5-5"
EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "product_name": {"type": "string"},
        "category": {"type": "string", "enum": ["food", "skin", "unknown"]},
        "ingredients_text": {"type": "string"},
        "may_contain_text": {"type": "string"},
        "fully_legible": {"type": "boolean"},
    },
    "required": ["product_name", "category", "ingredients_text", "may_contain_text", "fully_legible"],
    "additionalProperties": False,
}
EXTRACT_PROMPT = """This is a photo of a product label (food, skincare, makeup, or a household product like detergent).
Transcribe the ingredient list exactly as printed, in order, comma-separated, keeping parentheses and INCI/Latin names as written. Do not translate, correct, summarize, or add ingredients.
- ingredients_text: the full ingredient list (without the "Ingredients:" heading). Empty string if no ingredient list is visible.
- may_contain_text: any "may contain", "contains traces of", or "made in a facility that processes" statement, verbatim. Empty string if none.
- category: "food" for things you eat or drink, "skin" for anything applied to skin/hair or household products, "unknown" if unclear.
- product_name: brand and product name if visible, else empty string.
- fully_legible: false if any part of the ingredient list is cut off, blurry, or unreadable."""

MAX_IMAGE_BYTES = 4_500_000
NO_CREDS = ("Photo scanning needs Claude API credentials: run `ant auth login` or set ANTHROPIC_API_KEY. "
            "Barcode and pasted ingredients work without them.")


def _prepare_image(data: bytes) -> tuple[str, str]:
    """Return (media_type, base64) and shrink oversized photos."""
    from PIL import Image

    img = Image.open(io.BytesIO(data))
    fmt = (img.format or "").upper()
    media = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif"}.get(fmt)
    if media is None or len(data) > MAX_IMAGE_BYTES:
        img = img.convert("RGB")
        img.thumbnail((2400, 2400))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=88)
        data, media = buf.getvalue(), "image/jpeg"
    return media, base64.standard_b64encode(data).decode("utf-8")


def extract_from_photo(image_bytes: bytes) -> Product:
    import anthropic

    try:
        media_type, b64 = _prepare_image(image_bytes)
    except Exception as e:  # PIL raises several types for bad files
        raise PipelineError("Could not read that file as an image (JPEG, PNG, WebP or GIF).") from e

    client = anthropic.Anthropic()
    try:
        response = client.beta.messages.create(
            model=EXTRACT_MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={
                "effort": "low",
                "format": {"type": "json_schema", "schema": EXTRACT_SCHEMA},
            },
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": b64}},
                    {"type": "text", "text": EXTRACT_PROMPT},
                ],
            }],
        )
    except anthropic.AuthenticationError as e:
        raise PipelineError(NO_CREDS) from e
    except TypeError as e:  # raised by the SDK when no credentials are configured at all
        if "authentication" not in str(e):
            raise
        raise PipelineError(NO_CREDS) from e
    except anthropic.RateLimitError as e:
        raise PipelineError("Claude API rate limit hit; try again shortly or paste the ingredients.") from e
    except anthropic.APIStatusError as e:
        raise PipelineError(f"Claude API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise PipelineError("Could not reach the Claude API. Paste the ingredients instead.") from e

    if response.stop_reason == "refusal":
        raise PipelineError("The model declined to read this image. Paste the ingredients instead.")
    if response.stop_reason == "max_tokens":
        raise PipelineError("Extraction was cut off. Paste the ingredients instead.")
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise PipelineError("Extraction returned malformed output. Paste the ingredients instead.") from e

    product = Product(
        source="photo",
        category=data.get("category", "unknown"),
        name=data.get("product_name", "") or "Label photo",
        ingredients_text=data.get("ingredients_text", ""),
        may_contain_text=data.get("may_contain_text", ""),
    )
    if not product.ingredients_text.strip():
        raise PipelineError("No ingredient list found in the photo. Try a closer shot or paste the ingredients.")
    if not data.get("fully_legible", False):
        product.warnings.append("Part of the label was hard to read; some ingredients may be missing. Check the physical label.")
    return product


# --------------------------------------------------------------------------
# 2b. Free local extraction with Tesseract OCR (no API key, no cost)
# --------------------------------------------------------------------------
OCR_START_RE = re.compile(r"\b(?:ingredients?|ingr[eé]dients?|inci)\s*[:;.\-]?", re.I)
OCR_STOP_RE = re.compile(
    r"\n\s*(?:directions|how to use|to use|usage|warnings?|caution|keep out of|for external use|"
    r"distributed|manufactured for|made in|nutrition facts|supplement facts|store |storage|net wt|"
    r"net weight|best before|use by|www\.|questions\?|recycl)",
    re.I,
)
OCR_MIN_CONFIDENCE = 70


def _ocr_ingredient_section(text: str) -> tuple[str, bool]:
    """Cut the ingredient list out of the full label text and undo line wrapping."""
    import ocr

    span = ocr.find_heading(text)
    found = span is not None
    section = text[span[1]:] if span else text
    stop = OCR_STOP_RE.search(section)
    if stop:
        section = section[: stop.start()]
    section = re.sub(r"(\w)-\n\s*([a-z])", r"\1\2", section)  # "Gly-\ncerin" -> "Glycerin"
    section = re.sub(r"\s*[•·●▪]\s*", ", ", section)  # bullet separators
    section = re.sub(r"\s*\n\s*", " ", section)
    section = re.sub(r"\s+", " ", section).strip(" .:;")
    return section, found


def _ocr_score(text: str, conf: float) -> float:
    """How plausible a read is: heading found, and how many items our reference recognizes."""
    section, found = _ocr_ingredient_section(text)
    items = split_top_level(section)[:60]
    hits = sum(1 for it in items if match_string(it))
    junk = len(items) - hits
    return 50 * found + 8 * hits - 2 * junk + 0.3 * conf


OCR_GOOD_ENOUGH = 110  # heading + ~5 recognized items + decent confidence: stop trying variants


def extract_with_ocr(image_bytes: bytes, mode: str = "full") -> Product:
    """Free local extraction. mode="full" preprocesses (default); "basic" is the plain path."""
    try:
        import ocr
    except ImportError as e:
        raise PipelineError("OCR needs extra packages: .venv/bin/pip install -r requirements.txt") from e
    from PIL import Image

    try:
        Image.open(io.BytesIO(image_bytes)).verify()
    except Exception as e:
        raise PipelineError("Could not read that file as an image (JPEG, PNG, WebP or GIF).") from e
    try:
        r = ocr.ocr_basic(image_bytes) if mode == "basic" else ocr.ocr_best(image_bytes, _ocr_score, OCR_GOOD_ENOUGH)
    except ocr.pytesseract.TesseractNotFoundError as e:
        raise PipelineError("Tesseract is not installed. Run: brew install tesseract") from e

    section, found_heading = _ocr_ingredient_section(r.text)
    if not found_heading and r.conf < 60:
        raise PipelineError(
            f"OCR could not read an ingredient list (no 'Ingredients' heading, {r.conf:.0f}% confidence). "
            "The print is probably too small or blurry in this photo: take a close-up of just the ingredient "
            "panel, use --photo-ai (Claude vision reads small print better), or paste the ingredients."
        )
    if len(split_top_level(section)) < 2:
        raise PipelineError(
            "OCR could not find an ingredient list in the photo. Try a sharper, straight-on, well-lit shot "
            "of just the ingredients, or paste the ingredients instead."
        )
    product = Product(source="photo-ocr", category="unknown", name="Label photo (OCR)", ingredients_text=section)
    product.ocr_variant = r.variant
    if not found_heading:
        product.warnings.append("No 'Ingredients' heading found, so all text in the photo was analyzed.")
    if r.conf < OCR_MIN_CONFIDENCE:
        product.warnings.append(
            f"OCR confidence is low ({r.conf:.0f}%); some ingredients may be misread or missing. "
            "Check the physical label, or use -v to see what was read."
        )
    return product


def from_text(text: str, category: str = "unknown", name: str = "Pasted ingredients") -> Product:
    return Product(source="text", category=category, name=name, ingredients_text=text)


# --------------------------------------------------------------------------
# 3. Parse
# --------------------------------------------------------------------------
MAY_CONTAIN_RE = re.compile(
    r"(may (?:also )?contain|contains? traces? of|traces?\s*:|"
    r"(?:made|produced|manufactured|processed|packed) (?:in|on) [^:,.]*?(?:facility|equipment|line)"
    r"[^:,.]*?(?:processes|handles|uses|with))",
    re.I,
)
PREFIX_RE = re.compile(r"^\s*(ingredients?|inci|ingr[ée]dients)\s*[:\-]\s*", re.I)


def split_top_level(text: str) -> list[str]:
    """Split on commas/semicolons that are not inside (), [] or {}."""
    parts, buf, depth = [], [], 0
    for i, ch in enumerate(text):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        # A sentence break ("natural flavor. Contains: almonds") also separates items,
        # but not "No. 5" or "1.5%".
        sentence_end = ch == "." and re.match(r"\s+[A-Za-z]", text[i + 1:]) is not None
        if (ch in ",;" or sentence_end) and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return [p.strip(" .\n\t*") for p in parts if p.strip(" .\n\t*")]


def split_may_contain(text: str) -> tuple[str, str]:
    m = MAY_CONTAIN_RE.search(text)
    if not m:
        return text, ""
    return text[: m.start()], text[m.end():]


@dataclass
class ParsedItem:
    raw: str
    candidates: list[str]  # strings to try matching, most specific first


def parse_item(raw: str) -> ParsedItem:
    outer = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", raw)
    inner_groups = re.findall(r"[\(\[\{](.*?)[\)\]\}]", raw)
    inner = [p for g in inner_groups for p in split_top_level(g)]
    flat = re.sub(r"[\(\)\[\]\{\}]", " ", raw)
    cands = [c for c in [raw, outer, flat, *inner] if c.strip()]
    return ParsedItem(raw=raw.strip(), candidates=cands)


def parse(product: Product) -> tuple[list[ParsedItem], list[ParsedItem]]:
    text = PREFIX_RE.sub("", product.ingredients_text or "")
    main, may = split_may_contain(text)
    may_text = ", ".join(t for t in [may, product.may_contain_text] if t.strip())
    may_parts = [q for p in split_top_level(may_text) for q in re.split(r"\s+(?:and|or|&)\s+", p) if q.strip()]
    return [parse_item(p) for p in split_top_level(main)], [parse_item(p) for p in may_parts]


# --------------------------------------------------------------------------
# 4. Normalize / match: exact -> contains (whole phrase) -> RapidFuzz -> unknown
# --------------------------------------------------------------------------
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = s.lower()
    s = re.sub(r"\b\d+(\.\d+)?\s*%", " ", s)  # "sugar 30%"
    s = re.sub(r"\b(organic|certified|non-gmo|and/or|less than 2% of)\b", " ", s)
    s = re.sub(r"[^a-z0-9&/\- ]", " ", s)
    s = s.replace("-", " ")
    return re.sub(r"\s+", " ", s).strip()


SYNONYM_INDEX: dict[str, str] = {}
for _e in KB["ingredients"]:
    for _syn in [_e["name"], *_e["synonyms"]]:
        SYNONYM_INDEX.setdefault(norm(_syn), _e["id"])
# Longest first so "sweet almond oil" wins over "almond".
_PHRASES = sorted((s for s in SYNONYM_INDEX if len(s) >= 3), key=len, reverse=True)
_PHRASE_RES = [(s, re.compile(rf"(?<![a-z0-9]){re.escape(s)}(?![a-z0-9])")) for s in _PHRASES]
_CHOICES = list(SYNONYM_INDEX)


def _build_keywords() -> dict[str, str]:
    """Distinctive words (>= 6 letters) that occur only in flagged entries' names, e.g.
    'macadamia', 'amygdalus', 'juglans', 'parfum'. Words also used by unflagged entries
    ('sodium', 'alcohol', 'extract') are excluded, as are words shared by entries with different tags."""
    owner: dict[str, set[str]] = {}
    neutral_words: set[str] = set()
    for e in KB["ingredients"]:
        for syn in [e["name"], *e["synonyms"]]:
            for w in norm(syn).split():
                if len(w) < 6:
                    continue
                if e["tags"]:
                    owner.setdefault(w, set()).add(e["id"])
                else:
                    neutral_words.add(w)
    generic = {"kernel", "extract", "powder", "butter", "flavor", "flavors", "flavour", "natural", "sodium",
               "alcohol", "acid", "protein", "hydrolyzed", "brightener", "preservative", "sulfate"}
    out = {}
    for w, ids in owner.items():
        if w in neutral_words or w in generic:
            continue
        if len({tuple(ENTRIES[i]["tags"]) for i in ids}) == 1:
            # Prefer the entry that uses the word most ("dulcis" -> sweet almond oil, not almond protein).
            out[w] = max(sorted(ids), key=lambda i: sum(w in norm(x) for x in ENTRIES[i]["synonyms"]))
    return out


KEYWORDS = _build_keywords()
_KEYWORD_LIST = list(KEYWORDS)
KEYWORD_CUTOFF = 80  # 75 starts confusing allantoin/lanolin and citrate/citral


def match_string(s: str) -> list[tuple[str, str, float]]:
    """Return [(entry_id, method, score), ...] for one string.

    exact -> every non-overlapping known phrase inside it (longest first) -> fuzzy.
    A fuzzy hit only counts if it points at a flagged entry: a near-miss to a
    harmless entry ("benzyl alcohol" ~ "cetyl alcohol") is left unrecognized.
    """
    n = norm(s)
    if not n:
        return []
    if n in SYNONYM_INDEX:
        return [(SYNONYM_INDEX[n], "exact", 100.0)]
    hits, taken = [], []
    for phrase, rx in _PHRASE_RES:
        for m in rx.finditer(n):
            if any(m.start() < e and s0 < m.end() for s0, e in taken):
                continue
            taken.append((m.start(), m.end()))
            hits.append((SYNONYM_INDEX[phrase], "contains", 100.0))
    if hits:
        return hits
    if len(n) >= 5:
        hit = process.extractOne(n, _CHOICES, scorer=fuzz.ratio, score_cutoff=FUZZY_CUTOFF)
        if hit and ENTRIES[SYNONYM_INDEX[hit[0]]]["tags"]:
            return [(SYNONYM_INDEX[hit[0]], "fuzzy", float(hit[1]))]
    # Badly misread long names ("Macadsrnia Ternilolia Seed Od"): match distinctive words instead.
    found = []
    for w in n.split():
        if len(w) < 6:
            continue
        kw = process.extractOne(w, _KEYWORD_LIST, scorer=fuzz.ratio, score_cutoff=KEYWORD_CUTOFF)
        if kw and KEYWORDS[kw[0]] not in [f[0] for f in found]:
            found.append((KEYWORDS[kw[0]], "fuzzy", float(kw[1])))
    return found


def match_item(item: ParsedItem, may_contain: bool = False) -> list[Match]:
    """Return one Match per distinct KB entry found in the item (or one unknown)."""
    found: dict[str, Match] = {}
    for c in item.candidates:
        for eid, method, score in match_string(c):
            if eid not in found:
                found[eid] = Match(item.raw, eid, method, score, may_contain)
    tagged = [m for m in found.values() if ENTRIES[m.entry_id]["tags"]]
    if tagged:
        return tagged
    # Only neutral hits: keep the first (most specific candidate) for translation.
    return list(found.values())[:1] or [Match(item.raw, None, "none", 0.0, may_contain)]


def match_all(items: list[ParsedItem], may_items: list[ParsedItem]) -> list[Match]:
    out = [m for it in items for m in match_item(it)]
    out += [m for it in may_items for m in match_item(it, may_contain=True)]
    return out


# --------------------------------------------------------------------------
# 5. Rules + 6. Template explanations
# --------------------------------------------------------------------------
def _names(matches: list[Match]) -> str:
    """'sweet almond oil' (dropping 'almond', which it already says), 'almond and cashew'."""
    names = list(dict.fromkeys(ENTRIES[m.entry_id]["name"] for m in matches))
    names = [n for n in names if not any(n != o and n in o for o in names)]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _explain(group: list[Match], tag: str, condition: str) -> str:
    m = group[0]
    plain = _names(group)
    a, b = norm(plain), norm(m.raw)
    listed = "" if a.startswith(b) or b.startswith(a) else f' (listed as "{m.raw}")'
    because = f"Flagged because of {CONDITION_LABEL.get(condition, condition)}."
    if m.may_contain:
        return f"The label says it may contain {plain}{listed}. Cross-contact is possible. {because}"
    fuzzy = ""
    if any(x.method == "fuzzy" for x in group):
        score = min(x.score for x in group if x.method == "fuzzy")
        fuzzy = f" Matched by close spelling ({score:.0f}% similar); check the label."
    if tag == "undisclosed_mix" and condition == "tree_nut_allergy":
        return (f"Contains {plain}{listed}, {TAG_PHRASE[tag]}; it could include nut-derived components. "
                f"{because}{fuzzy}")
    return f"Contains {plain}{listed}, {TAG_PHRASE.get(tag, tag)}. {because}{fuzzy}"


def apply_rules(product: Product, matches: list[Match], profile_id: str) -> list[Flag]:
    """One flag per (condition, label item, tag), so a single ingredient is not double-reported."""
    conditions = PROFILES[profile_id]["conditions"]
    flags: list[Flag] = []
    for cond in conditions:
        if cond in SKIN_ONLY_CONDITIONS and product.category == "food":
            continue
        rule = RULES.get(cond, {})
        groups: dict[tuple[str, bool, str], list[Match]] = {}
        for m in matches:
            if not m.entry_id:
                continue
            for tag in ENTRIES[m.entry_id]["tags"]:
                if (f"may_contain:{tag}" if m.may_contain else tag) in rule:
                    groups.setdefault((m.raw, m.may_contain, tag), []).append(m)
        for (raw, may, tag), group in groups.items():
            sev = rule[f"may_contain:{tag}" if may else tag]
            flags.append(Flag(sev, cond, tag, group[0], _explain(group, tag, cond)))
        # Database-declared allergens that the ingredient text didn't surface.
        if cond == "tree_nut_allergy" and "en:nuts" in product.db_allergen_tags:
            if not any(f.condition == cond and f.severity == "confirmed" for f in flags):
                src = {"openfoodfacts": "Open Food Facts", "openbeautyfacts": "Open Beauty Facts"}.get(product.source, product.source)
                flags.append(Flag("confirmed", cond, "tree_nut", None,
                                  f"{src} lists tree nuts as an allergen for this product, but its ingredient text "
                                  f"does not show which ingredient, so the database entry may be incomplete. "
                                  f"Flagged because of {CONDITION_LABEL[cond]}."))
    flags.sort(key=lambda f: SEVERITY_ORDER[f.severity])
    return flags


def summarize(flags: list[Flag], unrecognized: list[str], conditions: list[str], product: Product) -> str:
    sev = {f.severity for f in flags}
    if not conditions:
        return "No sensitivities in this profile, so nothing was flagged. Ingredient translations are shown below."
    if "confirmed" in sev:
        return "Contains ingredients that conflict with your profile."
    if "caution" in sev:
        return "Contains ingredients that may bother your skin."
    if "uncertain" in sev or unrecognized or product.warnings:
        return "No confirmed matches, but some items could not be verified. Review the uncertain items."
    return "No listed ingredients matched your profile. This is not a guarantee; always check the physical label."


def assess(product: Product, profile_id: str) -> Result:
    if profile_id not in PROFILES:
        raise PipelineError(f"Unknown profile '{profile_id}'. Options: {', '.join(PROFILES)}")
    if not (product.ingredients_text or "").strip():
        raise PipelineError("No ingredient text to analyze. " + " ".join(product.warnings))
    items, may_items = parse(product)
    matches = match_all(items, may_items)
    flags = apply_rules(product, matches, profile_id)
    conditions = PROFILES[profile_id]["conditions"]
    unrecognized = [m.raw for m in matches if m.entry_id is None and not m.may_contain]
    # Unknowns are uncertain only for someone who has something to check.
    if conditions:
        for raw in unrecognized:
            flags.append(Flag("uncertain", "unrecognized", "", Match(raw, None, "none", 0.0),
                              f'"{raw}" is not in our ingredient reference, so it could not be checked.'))
    return Result(product, profile_id, matches, flags, unrecognized,
                  summarize(flags, unrecognized, conditions, product))


def source_urls(entry_id: str) -> list[str]:
    return [SOURCES[s] for s in ENTRIES[entry_id].get("sources", []) if s in SOURCES]

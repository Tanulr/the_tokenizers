"""No-agent pipeline (MODE=backup): always works, no LLM, no key, fully local except the
product-database lookup.

input (barcode | photo | pasted text) -> lookup or OCR -> parse -> normalize (exact + fuzzy)
-> match_profile -> match_looking_for -> template explanation -> guardrail checks.

`analyze()` is also the deterministic core the agent graph reuses.
"""
from __future__ import annotations

import re
import time

from ingrediwise import config
from ingrediwise.kb.load_kb import unverified_count
from ingrediwise.schemas import (AnalysisReport, ExtractedLabel, LogEntry, Profile, ProductMeta, ResolvedIngredient, ScanResult,
                                 VerificationReport)
from ingrediwise.tools.checks import check_explanation, language_violations
from ingrediwise.tools.explain import template_explanation
from ingrediwise.tools.normalize import normalize, normalize_all
from ingrediwise.tools.parse import parse_ingredients
from ingrediwise.tools.rules import detect_exposure, match_looking_for, match_profile, overview


class InputError(Exception):
    """A user-facing problem with the input (unknown barcode, unreadable photo...)."""


OFF_ALLERGENS = {"en:nuts": "tree nuts", "en:peanuts": "peanuts", "en:milk": "milk", "en:sesame-seeds": "sesame",
                 "en:soybeans": "soy", "en:eggs": "egg", "en:fish": "fish", "en:crustaceans": "shellfish"}
COSMETIC_HINTS = {"water", "fragrance", "glycerin", "dimethicone", "cetearyl_alcohol", "phenoxyethanol", "methylparaben",
                  "carbomer", "ethylhexylglycerin", "caprylyl_glycol", "disodium_edta", "butylene_glycol", "sls", "sles",
                  "glyceryl_stearate", "titanium_dioxide", "iron_oxides", "mica", "petrolatum", "cocamidopropyl_betaine",
                  "sodium_hydroxide", "polysorbate", "tocopherol", "limonene", "linalool"}
FOOD_HINTS = {"sugar", "salt", "corn_syrup", "dextrose", "corn_starch", "wheat", "rice", "oats", "cocoa", "vanilla",
              "natural_flavors", "baking_soda", "palm_oil", "sunflower_oil", "canola_oil", "yeast", "vinegar", "milk",
              "whey", "egg", "soy", "pectin", "honey", "niacin_vitamins", "mono_diglycerides", "citric_acid"}


def banners(report: AnalysisReport | None = None) -> list[str]:
    """A short note, only when a result actually rests on knowledge-base entries nobody has reviewed.
    Allergens declared by Open Food Facts / Open Beauty Facts are the database's own data and need no note."""
    if report is None:
        return []
    used = [f.ingredient for f in report.flags] + [h.ingredient for h in report.highlights]
    drafted = [r for r in used if r.canonical_id and not r.verified]
    if not drafted:
        return []
    if config.TRUST_UNVERIFIED:
        return [f"Note: {len(drafted)} of these results use AI-drafted ingredient rules not yet reviewed by a person "
                "(dev mode, see kb/REVIEW.md)."]
    return ["Some ingredients match knowledge-base entries not yet reviewed by a person, so they are shown as "
            "uncertain. Set IW_TRUST_UNVERIFIED=1 for development."]


def guess_category(resolved: list[ResolvedIngredient]) -> str:
    ids = {r.canonical_id for r in resolved if r.canonical_id and not r.is_trace}
    cos, food = len(ids & COSMETIC_HINTS - {"water", "tocopherol", "citric_acid"}), len(ids & FOOD_HINTS)
    if any("aqua" in r.raw.lower() or r.raw.lower().startswith("ci ") for r in resolved):
        cos += 2
    if cos >= 2 and cos > food:
        return "cosmetic"
    if food >= 2 and food > cos:
        return "food"
    return "unknown"


def db_allergen_items(product: ProductMeta, resolved: list[ResolvedIngredient]) -> list[ResolvedIngredient]:
    """Allergens the database declares that the (possibly truncated) ingredient text lacks."""
    have = {r.canonical_id for r in resolved}
    out = []
    for tag in product.db_allergen_tags:
        term = OFF_ALLERGENS.get(tag)
        if not term:
            continue
        for r in normalize(term):
            if r.canonical_id and r.canonical_id not in have:
                r.raw = f"{term} (declared in {product.source} allergen data)"
                r.verified = True          # the database's own allergen declaration, not an AI-drafted guess
                out.append(r)
    return out


def analyze(product: ProductMeta, profile: Profile, log: list[LogEntry], *, use_fuzzy: bool = True,
            resolved: list[ResolvedIngredient] | None = None) -> tuple[list[ResolvedIngredient], AnalysisReport, str]:
    """parse -> normalize -> rules. Returns (resolved, report, category)."""
    if resolved is None:
        t = time.perf_counter()
        items, traces = parse_ingredients(product.ingredients_text, product.traces_text)
        log.append(LogEntry(node="parse", detail=f"{len(items)} items, {len(traces)} traces",
                            latency_ms=(time.perf_counter() - t) * 1000))
        t = time.perf_counter()
        resolved = normalize_all(items, traces, use_fuzzy=use_fuzzy)
        resolved += db_allergen_items(product, resolved)
        steps = {}
        for r in resolved:
            steps[r.method] = steps.get(r.method, 0) + 1
        log.append(LogEntry(node="normalize", detail=", ".join(f"{k}={v}" for k, v in sorted(steps.items())),
                            latency_ms=(time.perf_counter() - t) * 1000))
    category = product.category if product.category != "unknown" else guess_category(resolved)
    exposure = detect_exposure(product.name, category)
    t = time.perf_counter()
    info: list[str] = []
    flags = match_profile(resolved, profile, category, exposure, info)
    info += overview(resolved, profile)
    complete = not product.web_data and not any("incomplete" in w for w in product.warnings)
    highlights = match_looking_for(resolved, profile, list_complete=complete,
                                   confidence=product.extraction_confidence or 1.0)
    unknowns = [r.raw for r in resolved if r.canonical_id is None]
    report = AnalysisReport(flags=flags, highlights=highlights, exposure=exposure, unknowns=unknowns, info=info)
    log.append(LogEntry(node="rules", detail=f"{len(flags)} flags, {len(highlights)} highlights, category={category}",
                        latency_ms=(time.perf_counter() - t) * 1000))
    return resolved, report, category


def finish(product: ProductMeta, profile: Profile, profile_name: str, resolved, report, category, log,
           mode: str = "backup") -> ScanResult:
    expl = template_explanation(report, profile, category, web_data=product.web_data,
                                source_name=(product.url or product.source) if product.web_data else None)
    issues = check_explanation(expl, report.flags, report.highlights, resolved)
    if language_violations("\n".join([expl.headline, *expl.per_flag])):
        raise AssertionError(f"template explanation failed guardrails: {issues}")
    product.category = category if product.category == "unknown" else product.category
    return ScanResult(mode=mode, profile_name=profile_name, product=product, resolved=resolved,
                      rules_flags=report.flags, report=report, explanation=expl, banners=banners(report), log=log,
                      verification=VerificationReport(passed=not issues, issues=issues, action="approve"))


# ---------------------------------------------------------------- inputs
def product_from_barcode(barcode: str, log: list[LogEntry]) -> ProductMeta:
    from ingrediwise.tools.lookup import lookup_product
    return lookup_product(barcode, log)


STATEMENT_RE = re.compile(r"contain|facility|equipment|\bline\b|plant|process|produced|manufactured|made (?:in|on)|"
                          r"allerg|traces?", re.I)


def label_text(label: ExtractedLabel) -> str:
    """One label text from an AI reading. A "Contains: almonds" line must stay a declaration (not become a
    "may contain" trace), so the statements are appended as sentences for the parser to classify."""
    out = [", ".join(label.ingredients)]
    for s in label.traces:
        s = re.sub(r"^contains\s+(?!traces?\b|:)", "Contains: ", s.strip(" ."), flags=re.I)
        out.append(s if STATEMENT_RE.search(s) else f"May contain {s}")
    return ". ".join(out) + "."


def read_photo(image: bytes, log: list[LogEntry], category: str = "unknown") -> ProductMeta:
    """Try config.PHOTO_READERS in order. The next reader runs only if one fails (no key, offline, timeout,
    unreadable). An AI reader that works but sees no ingredient list is a final answer: plain OCR would
    then treat directions or marketing text as ingredients."""
    from ingrediwise import llm
    from ingrediwise.tools.extract import ExtractionError, extract_with_ocr
    start, problem = time.perf_counter(), "Could not read the photo."
    for reader in config.PHOTO_READERS:
        t = time.perf_counter()
        left = config.PHOTO_BUDGET_S - (t - start)
        if left < 3:
            break
        try:
            if reader == "tesseract":
                label, _, warnings = extract_with_ocr(image)
                text, traces, source = ", ".join(label.ingredients), ", ".join(label.traces), "photo-ocr"
            else:
                from ingrediwise.agents.extraction_agent import extract_label
                llm.check_available("vision", reader)
                label = extract_label(image, log, reader, left if reader == "ollama"
                                      else min(left, config.PHOTO_CLOUD_TIMEOUT_S))
                text, traces, source, warnings = label_text(label), "", "photo-llm", []
        except ExtractionError as e:
            problem = str(e)
            log.append(LogEntry(node="extraction", detail=f"{reader} failed: ExtractionError",
                                latency_ms=(time.perf_counter() - t) * 1000))
            continue
        except Exception as e:  # noqa: BLE001 - any provider problem -> next reader
            log.append(LogEntry(node="extraction", detail=f"{reader} failed: {e.__class__.__name__}",
                                latency_ms=(time.perf_counter() - t) * 1000))
            continue
        log.append(LogEntry(node="extraction", latency_ms=(time.perf_counter() - t) * 1000,
                            detail=f"{reader}: {len(label.ingredients)} items, conf {label.confidence}"))
        # Count parsed items: a model sometimes returns the whole list as one entry.
        if len(parse_ingredients(", ".join(label.ingredients))[0]) < 2:
            raise InputError("No ingredient list found in the photo. Try a sharper close-up, or paste the text.")
        if source == "photo-llm" and label.confidence < 0.7:
            warnings = [f"Extraction confidence is low ({label.confidence:.0%})."]
        return ProductMeta(source=source, category=category, name="Label photo", ingredients_text=text,
                           traces_text=traces, warnings=warnings, extraction_confidence=label.confidence)
    raise InputError(problem)


def product_from_photo(image: bytes, log: list[LogEntry], category: str = "unknown", *, photo_only: bool = False) -> ProductMeta:
    """With an AI reader, the printed label comes first: a database entry can lack the package's own allergy
    warnings. A barcode in the photo is then only used if no ingredient list could be read. With Tesseract
    alone, the barcode comes first, because OCR can turn a barcode-only photo into junk text."""
    if photo_only:
        return read_photo(image, log, category)
    label_first = any(r != "tesseract" for r in config.PHOTO_READERS)
    problem = None
    if label_first:
        try:
            return read_photo(image, log, category)
        except InputError as e:
            problem = e
    t = time.perf_counter()
    code = None
    try:
        from ingrediwise.tools.barcode import decode_barcode
        code = None if photo_only else decode_barcode(image)
    except RuntimeError as e:
        log.append(LogEntry(node="barcode", detail=str(e)))
    log.append(LogEntry(node="barcode", detail=f"decoded {code}" if code else "no barcode in photo",
                        latency_ms=(time.perf_counter() - t) * 1000))
    if code:
        p = product_from_barcode(code, log)
        if p.ingredients_text.strip():
            return p
    if problem:
        raise problem
    p = read_photo(image, log, category)
    p.barcode = code
    return p


def product_from_text(text: str, category: str = "unknown", name: str = "Pasted ingredients") -> ProductMeta:
    return ProductMeta(source="text", category=category, name=name, ingredients_text=text)


def run(profile: Profile, *, barcode: str | None = None, image: bytes | None = None, text: str | None = None,
        category: str = "unknown", name: str | None = None, profile_name: str = "", photo_only: bool = False) -> ScanResult:
    log: list[LogEntry] = []
    if barcode:
        product = product_from_barcode(barcode, log)
        if category != "unknown":
            product.category = category
    elif image is not None:
        product = product_from_photo(image, log, category, photo_only=photo_only)
    elif text:
        product = product_from_text(text, category, name or "Pasted ingredients")
    else:
        raise InputError("Give a barcode, a photo, or ingredient text.")
    if name:
        product.name = name
    if product.needs_photo and not product.ingredients_text.strip():
        raise InputError(" ".join(product.warnings) or "No ingredients found. Take a photo of the label.")
    resolved, report, cat = analyze(product, profile, log)
    return finish(product, profile, profile_name, resolved, report, cat, log)

"""Split an ingredient list into items and pull out trace statements. Deterministic, no LLM."""
from __future__ import annotations

import re

PREFIX_RE = re.compile(r"^\s*(ingredients?|inci|ingr[ée]dients|composition)\s*[:\-.]\s*", re.I)
# Everything from one of these phrases to the end of its sentence is a trace / allergen statement.
TRACE_RE = re.compile(
    r"(may (?:also )?contain(?: traces of)?|contains? traces? of|traces?\s*:|"
    r"(?:made|produced|manufactured|processed|packed|prepared) (?:in|on|with) [^:.]*?(?:facility|equipment|line|plant)"
    r"[^:.]*?(?:that (?:also )?(?:processes|handles|uses|makes)|with|processing|handling)|"
    r"\bcontains\s*:|\ballergens?\s*:)",
    re.I,
)
# "Contains: milk, almonds" declares an allergen: it is NOT cross-contact, so those items are
# added to the ingredient list (confirmed-level), not to traces (which only reach "uncertain").
DECLARED_RE = re.compile(r"^(?:\bcontains\s*:|\ballergens?\s*:)$", re.I)
PCT_RE = re.compile(r"\(?\s*<?\s*\d+(?:[.,]\d+)?\s*%\s*\)?")


def split_top_level(text: str) -> list[str]:
    """Split on commas/semicolons outside (), [] and {}; also at sentence breaks.

    Keeps nested parentheses with their parent item, and does not split "1,2-Hexanediol"
    or "No. 5".
    """
    parts, buf, depth = [], [], 0
    for i, ch in enumerate(text):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        prev_digit = i > 0 and text[i - 1].isdigit()
        next_digit = i + 1 < len(text) and text[i + 1].isdigit()
        sentence_end = ch == "." and re.match(r"\s+[A-Za-z]", text[i + 1:]) is not None \
            and not re.search(r"\b(no|denat|st|sp|spp|var)$", "".join(buf), re.I)
        if depth == 0 and ((ch in ",;" and not (prev_digit and next_digit)) or sentence_end):
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return [clean_item(p) for p in parts if clean_item(p)]


def clean_item(item: str) -> str:
    item = PCT_RE.sub(" ", item)
    item = item.replace("*", "").replace("†", "").replace("‡", "")
    item = re.sub(r"\s+", " ", item)
    return item.strip(" .:\n\t")


def split_traces(text: str) -> tuple[str, list[str], list[str]]:
    """Return (main ingredient text, trace items, declared "Contains:" items).

    "Sugar, almonds. May contain peanuts and sesame." -> ("Sugar, almonds.", ["peanuts", "sesame"], [])
    """
    traces: list[str] = []
    declared: list[str] = []
    main = text
    while (m := TRACE_RE.search(main)):
        tail = main[m.end():]
        end = re.search(r"\.(\s|$)", tail)
        stmt, rest = (tail[: end.start()], tail[end.end():]) if end else (tail, "")
        target = declared if DECLARED_RE.match(m.group(0).strip()) else traces
        for p in split_top_level(stmt):
            target += [q.strip() for q in re.split(r"\s+(?:and|or|&)\s+|/", p) if q.strip()]
        main = main[: m.start()] + " " + rest
    return (main.strip(), [clean_item(t) for t in traces if clean_item(t)],
            [clean_item(t) for t in declared if clean_item(t)])


def parse_ingredients(text: str, extra_traces: str = "") -> tuple[list[str], list[str]]:
    """Parse a label into (ingredients, traces). Unknown items are kept as-is, never dropped."""
    text = PREFIX_RE.sub("", (text or "").strip())
    text = re.sub(r"(\w)-\n\s*(\w)", r"\1\2", text)      # undo hyphenated line wraps
    text = re.sub(r"\s*\n\s*", " ", text)
    main, traces, declared = split_traces(text)
    if extra_traces.strip():
        _, t2, _ = split_traces("may contain " + extra_traces)
        traces += [t for t in t2 if t.lower() not in {x.lower() for x in traces}]
    items = split_top_level(main)
    main_l = main.lower()
    items += [f"{d} (Contains statement)" for d in declared
              if not re.search(rf"(?<![a-z]){re.escape(d.lower())}(?![a-z])", main_l)]
    return items, traces


def item_variants(raw: str) -> list[str]:
    """Strings to try when normalizing one item, most specific first.

    "Prunus Amygdalus Dulcis (Sweet Almond) Oil" -> [full, "Prunus Amygdalus Dulcis Oil", "Sweet Almond", ...]
    "Milk chocolate (sugar, cocoa butter, milk)" -> [full, "Milk chocolate", "sugar", "cocoa butter", "milk"]
    """
    outer = re.sub(r"[\(\[\{][^\(\)\[\]\{\}]*[\)\]\}]", " ", raw)
    outer = re.sub(r"\s+", " ", outer).strip()
    inner = [p for g in re.findall(r"[\(\[\{]([^\(\)\[\]\{\}]*)[\)\]\}]", raw) for p in split_top_level(g)]
    flat = re.sub(r"\s+", " ", re.sub(r"[\(\)\[\]\{\}]", " ", raw)).strip()
    out: list[str] = []
    for v in [raw, outer, flat, *inner]:
        if v and v not in out:
            out.append(v)
    return out


HEADING_RE = re.compile(r"\b(?:ingredients?|ingr[eé]dients?|inci(?: list)?|composition)\b\s*[:\-]?", re.I)
STOP_RE = re.compile(
    r"(?:\n|\.\s)\s*(?:directions|how to use|to use|usage|warnings?|caution|keep out of|for external use|"
    r"distributed|manufactured for|made in|nutrition facts|supplement facts|storage|net wt|net weight|"
    r"best before|use by|questions\?|recycl|allergy information|dietary)",
    re.I,
)


def ingredient_section(text: str) -> tuple[str, bool]:
    """Cut the ingredient list out of page / OCR text. Returns (section, heading_found)."""
    m = HEADING_RE.search(text)
    section = text[m.end():] if m else text
    stop = STOP_RE.search(section)
    if stop:
        section = section[: stop.start() + 1]
    section = re.sub(r"(\w)-\n\s*([a-z])", r"\1\2", section)
    section = re.sub(r"\s*[•·●▪]\s*", ", ", section)
    section = re.sub(r"\s+", " ", section).strip(" .:;")
    return section, m is not None

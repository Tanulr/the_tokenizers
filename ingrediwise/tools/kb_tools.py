"""Read-only KB helpers used by agents (and by the deterministic verifier checks)."""
from __future__ import annotations

import re

from rapidfuzz import fuzz, process

from ingrediwise.kb.load_kb import get_kb, norm
from ingrediwise.schemas import Profile
from ingrediwise.tools.normalize import normalize
from ingrediwise.tools.rules import CONDITION_TAGS, allergy_hits, prefix_hits


def kb_search(query: str, k: int = 5) -> list[dict]:
    """Closest KB entries to a free-text term (synonyms, INCI, Latin, E/CI numbers)."""
    kb = get_kb()
    out, seen = [], set()
    for choice, score, _ in process.extract(norm(query), kb.choices, scorer=fuzz.WRatio, limit=k * 3):
        for i in kb.ids_for(choice):
            if i in seen:
                continue
            seen.add(i)
            e = kb.entries[i]
            out.append({"id": i, "common_name": e.common_name, "matched": choice, "tags": e.tags, "score": round(score)})
    return out[:k]


def kb_lookup(term: str) -> dict:
    """Resolve one label term exactly as the pipeline would (exact -> phrase -> fuzzy)."""
    r = normalize(term)
    return {"term": term, "results": [x.model_dump(include={"canonical_id", "common_name", "tags", "method", "confidence", "verified"}) for x in r]}


def get_source(entry_id: str) -> str | None:
    e = get_kb().get(entry_id)
    return e.source_url if e else None


def split_compound(name: str) -> list[str]:
    """'Almond & Cashew Butter Blend' -> ['Almond', 'Cashew Butter Blend']"""
    return [p.strip() for p in re.split(r"\s+(?:and|&|with)\s+|/|,|\+", name) if p.strip()]


def relevant_tags(profile: Profile, category: str) -> list[tuple[str, str]]:
    """(kind, tag) pairs the profile cares about for this category."""
    pairs = [("allergy", a) for a in profile.allergies]
    if category in {"cosmetic", "unknown"}:
        pairs += [("sensitivity", s) for s in profile.sensitivities]
        pairs += [("condition", t) for c in profile.conditions for t in CONDITION_TAGS.get(c, [])]
    return pairs


def rescan_raw_text(raw_text: str, profile: Profile, category: str) -> list[dict]:
    """Find every KB phrase in the raw label text that is relevant to the profile, wherever it
    occurs (including inside parentheses, 'natural flavors (...)', and trace statements)."""
    kb = get_kb()
    text = norm(raw_text)
    wanted = relevant_tags(profile, category)
    hits = []
    # Longest-first, non-overlapping (same as normalize): "cetearyl alcohol" is not "alcohol".
    found = []
    taken: list[tuple[int, int]] = []
    for phrase, rx in kb.phrase_res:
        if phrase not in text:
            continue
        for m in rx.finditer(text):
            if not any(m.start() < b and a < m.end() for a, b in taken):
                taken.append((m.start(), m.end()))
                if phrase not in found:
                    found.append(phrase)
    for phrase in found:
        for i in kb.ids_for(phrase):
            e = kb.entries[i]
            why = [tag for kind, tag in wanted for t in e.tags
                   if (allergy_hits(tag, t) if kind == "allergy" else prefix_hits(tag, t))]
            if why:
                hits.append({"term": phrase, "id": i, "tags": e.tags, "relevant_to": sorted(set(why))})
    return hits

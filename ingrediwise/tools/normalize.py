"""Map raw label items to KB entries: exact -> whole-phrase -> fuzzy -> candidates / unknown.

Deterministic. In agent mode, the top-K candidates of an unknown item go to an LLM pick
(which must choose one of them or "unknown"); in backup mode the item simply stays unknown.
"""
from __future__ import annotations

from rapidfuzz import fuzz, process

from ingrediwise import config
from ingrediwise.kb.load_kb import KB, get_kb, norm
from ingrediwise.schemas import ResolvedIngredient
from ingrediwise.tools.parse import item_variants


def _from_entry(raw: str, entry_id: str, method: str, conf: float, kb: KB, context: str | None,
                is_trace: bool) -> ResolvedIngredient:
    e = kb.entries[entry_id]
    return ResolvedIngredient(raw=raw, canonical_id=e.id, common_name=e.common_name, tags=list(e.tags),
                              method=method, confidence=round(conf, 3), context=context, verified=e.verified,
                              evidence=e.evidence_strength, is_trace=is_trace)


def _phrase_hits(text_norm: str, kb: KB) -> list[str]:
    """Non-overlapping whole-phrase KB synonyms in the text, longest first."""
    taken: list[tuple[int, int]] = []
    ids: list[str] = []
    for phrase, rx in kb.phrase_res:
        if phrase not in text_norm:
            continue
        for m in rx.finditer(text_norm):
            if any(m.start() < b and a < m.end() for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            ids += [i for i in kb.ids_for(phrase) if i not in ids]
    return ids


def _dedupe(ids: list[str], kb: KB) -> list[str]:
    """Drop neutral hits when a tagged hit exists, and drop an id whose tags are a subset of
    another hit's tags (e.g. "almond" inside "Prunus Amygdalus Dulcis (Sweet Almond) Oil")."""
    tagged = [i for i in ids if kb.entries[i].tags]
    if not tagged:
        return ids[:1] if ids else []
    keep = []
    for i in tagged:
        ti = set(kb.entries[i].tags)
        if any(j != i and ti < set(kb.entries[j].tags) for j in tagged):
            continue
        if any(j in keep and ti == set(kb.entries[j].tags) for j in tagged):
            continue
        keep.append(i)
    return keep


def _coverage(variant: str, entry_id: str, kb: KB) -> float:
    """Share of the item's characters covered by the longest synonym of entry_id found in it."""
    n = norm(variant)
    lens = [len(p) for p, rx in kb.phrase_res if entry_id in kb.ids_for(p) and rx.search(n)]
    lens += [len(n)] if entry_id in kb.ids_for(n) else []
    return max(lens, default=0) / max(1, len(n))


def _fuzzy_accept(ranked: list[tuple[str, float]], threshold: int) -> tuple[str, float] | None:
    """Accept the top fuzzy candidate if it clears the threshold, or if it is clearly ahead of
    the runner-up (a single OCR typo often scores 85-91)."""
    if not ranked:
        return None
    best_id, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0
    if best >= threshold or (best >= threshold - 7 and best - second >= 6):
        return best_id, best
    return None


def normalize(raw: str, is_trace: bool = False, kb: KB | None = None,
              threshold: int | None = None, use_fuzzy: bool = True) -> list[ResolvedIngredient]:
    """Resolve one label item. Returns one entry per distinct KB match (a compound item such as
    "almonds and cashews" gives two), or a single unknown entry. Never returns an empty list."""
    kb = kb or get_kb()
    threshold = threshold or config.FUZZY_THRESHOLD
    variants = item_variants(raw)

    # 1. exact (any variant), then whole-phrase containment inside the outer part and the
    #    parenthesised parts, e.g. "Natural flavors (contains almond)".
    hits: dict[str, tuple[str, float, str]] = {}
    for idx, v in enumerate(variants):
        n = norm(v)
        for i in kb.ids_for(n):
            hits.setdefault(i, ("exact", 1.0, v))
    for idx, v in enumerate(variants):
        if idx == 0 and len(variants) > 1:
            continue  # the outer + inner parts cover the full string without double counting
        for i in _phrase_hits(norm(v), kb):
            hits.setdefault(i, ("exact", 0.9, v))
    exact_full = any(m == "exact" and c == 1.0 for m, c, _ in hits.values())

    # 2. fuzzy: token_sort_ratio on every variant (handles OCR typos and word order).
    scored: dict[str, float] = {}
    for v in variants:
        n = norm(v)
        if len(n) < 4:
            continue
        for choice, score, _ in process.extract(n, kb.choices, scorer=fuzz.token_sort_ratio, limit=8):
            for i in kb.ids_for(choice):
                scored[i] = max(scored.get(i, 0), score)
    ranked = sorted(scored.items(), key=lambda kv: -kv[1])
    accept = _fuzzy_accept(ranked, threshold) if use_fuzzy else None

    if hits:
        # A short phrase found inside a misspelled name ("butter" in "Butyrospcrmum Porkii Butter") loses
        # to a strong whole-name fuzzy match; a phrase inside an otherwise unknown item still counts.
        weak = not exact_full and all(_coverage(hits[i][2], i, kb) < 0.6 for i in hits)
        if not (weak and accept and accept[0] not in hits):
            return [_from_entry(raw, i, hits[i][0], hits[i][1], kb, hits[i][2] if hits[i][2] != raw else None, is_trace)
                    for i in _dedupe(list(hits), kb)]

    if accept:
        best_id, best = accept
        # Recall over precision: if a flagged entry is nearly as close as a neutral winner, take it.
        if not kb.entries[best_id].tags:
            close = [(i, s) for i, s in ranked if kb.entries[i].tags and s >= threshold - 5]
            if close:
                best_id, best = close[0]
        return [_from_entry(raw, best_id, "fuzzy", best / 100, kb, None, is_trace)]

    # 3. unknown, with candidates for an optional LLM pick. Never dropped (safety invariant 3).
    return [ResolvedIngredient(raw=raw, method="unknown", confidence=0.0, is_trace=is_trace,
                               candidates=[i for i, _ in ranked[: config.CANDIDATES_K]])]


def normalize_all(ingredients: list[str], traces: list[str], **kw) -> list[ResolvedIngredient]:
    out: list[ResolvedIngredient] = []
    for raw in ingredients:
        out += normalize(raw, **kw)
    for raw in traces:
        out += normalize(raw, is_trace=True, **kw)
    return out

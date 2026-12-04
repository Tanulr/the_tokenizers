"""Grounding, hallucination and guardrail checks. Pure functions; used by the pipeline, the
verifier node, and pytest (safety invariants 1-6)."""
from __future__ import annotations

import re

from ingrediwise.kb.load_kb import get_kb, norm
from ingrediwise.schemas import LEVEL_RANK, Explanation, Flag, Highlight, ResolvedIngredient

BANNED = [
    (re.compile(r"\bsafe\b", re.I), 'uses the word "safe"'),
    (re.compile(r"\bdiagnos", re.I), "mentions a diagnosis"),
    (re.compile(r"\byou (?:have|are suffering from|probably have) (?:eczema|dermatitis|an? (?:allergy|intolerance))", re.I), "diagnoses the user"),
    (re.compile(r"\b(?:will|won't|will not|would not|wouldn't|cannot|can't) (?:cause|trigger|give you|lead to) (?:a |an |any )?(?:reaction|rash|flare|hives|anaphylaxis)", re.I), "predicts a reaction"),
    (re.compile(r"\byou(?:'ll| will| won't| will not| would| wouldn't)? ?(?:not )?react\b", re.I), "predicts a reaction"),
    (re.compile(r"\b(?:guarantee|hypoallergenic|allergen[- ]free|nut[- ]free)\b", re.I), "makes an absence/guarantee claim"),
]


def language_violations(text: str) -> list[str]:
    return [f"{label}: '{m.group(0)}'" for rx, label in BANNED for m in [rx.search(text)] if m]


def explanation_text(e: Explanation) -> str:
    return "\n".join([e.headline, *e.per_flag, *e.highlights_text])


# ---------------------------------------------------------------- flags (invariants 1, 2)
def verifier_flag_ok(f: Flag, raw_text: str) -> bool:
    """A verifier-added flag must be uncertain, point at a real KB entry, and its term must
    literally appear in the label text."""
    kb = get_kb()
    if f.origin != "verifier" or f.level != "uncertain":
        return False
    cid = f.ingredient.canonical_id
    if not cid or cid not in kb.entries:
        return False
    text = norm(raw_text)
    terms = [norm(s) for s in [kb.entries[cid].common_name, *kb.entries[cid].synonyms, f.ingredient.raw]]
    return any(t and re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text) for t in terms)


def _key(f: Flag) -> tuple:
    return (f.ingredient.raw, f.ingredient.canonical_id, f.ingredient.is_trace)


def enforce_flags(rules_flags: list[Flag], proposed: list[Flag], raw_text: str) -> tuple[list[Flag], list[str]]:
    """Final flag set = every rules flag (at its rules level or higher) + valid verifier flags.

    Anything else is dropped. Returns (flags, issues)."""
    issues: list[str] = []
    final = {_key(f): f.model_copy(deep=True) for f in rules_flags}
    for f in proposed:
        k = _key(f)
        if k in final:
            if f.origin == "rules" and LEVEL_RANK[f.level] > LEVEL_RANK[final[k].level]:
                final[k].level = f.level
            continue
        if f.origin == "verifier":
            g = f.model_copy(deep=True)
            g.level = "uncertain"
            if verifier_flag_ok(g, raw_text):
                g.source_url = get_kb().entries[g.ingredient.canonical_id].source_url
                final[k] = g
            else:
                issues.append(f"dropped ungrounded verifier flag: {f.ingredient.raw!r}")
        else:
            issues.append(f"dropped flag not produced by match_profile: {f.ingredient.raw!r}")
    return list(final.values()), issues


def superset_issues(rules_flags: list[Flag], final_flags: list[Flag]) -> list[str]:
    fin = {_key(f): f for f in final_flags}
    out = []
    for f in rules_flags:
        g = fin.get(_key(f))
        if g is None:
            out.append(f"rules flag removed: {f.ingredient.raw!r}")
        elif LEVEL_RANK[g.level] < LEVEL_RANK[f.level]:
            out.append(f"rules flag lowered: {f.ingredient.raw!r} {f.level}->{g.level}")
    return out


# ---------------------------------------------------------------- grounding
def ungrounded_items(items: list[str], source_text: str) -> list[str]:
    """Extracted items that do not appear (normalized) in the source text."""
    text = norm(source_text)
    return [i for i in items if norm(i) and norm(i) not in text]


def unknown_ids(resolved: list[ResolvedIngredient]) -> list[str]:
    kb = get_kb()
    bad = [r.canonical_id for r in resolved if r.canonical_id and r.canonical_id not in kb.entries]
    for r in resolved:
        if r.canonical_id in kb.entries:
            bad += [t for t in r.tags if t not in kb.entries[r.canonical_id].tags]
    return bad


def check_explanation(e: Explanation, flags: list[Flag], highlights: list[Highlight],
                      resolved: list[ResolvedIngredient], allowed_numbers: set[str] | None = None) -> list[str]:
    """Guardrails on the shopper-facing text."""
    kb = get_kb()
    issues = language_violations(explanation_text(e))
    # CHECK lines name a possible hidden source on purpose; the other rules still apply to them.
    text_n = norm("\n".join([e.headline, *[x for x in e.per_flag if not x.startswith("CHECK:")], *e.highlights_text]))
    mentioned_ok = {norm(x) for f in flags for x in [f.ingredient.raw, f.ingredient.common_name or ""] if x}
    mentioned_ok |= {norm(x) for h in highlights for x in [h.ingredient.raw, h.ingredient.common_name or ""] if x}
    for r in resolved:
        n = norm(r.raw)
        if len(n) >= 5 and n not in mentioned_ok and not any(n in m for m in mentioned_ok) \
                and re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", text_n):
            issues.append(f"mentions an ingredient that is neither flagged nor highlighted: {r.raw!r}")
    if any(f.level == "confirmed" for f in flags):
        h = e.headline.lower()
        if not re.search(r"\bcontains?\b", h.replace("may contain", "")) or re.match(r"\s*(caution|may|possibly|might)", h):
            issues.append("headline softens a confirmed flag (must clearly say the product contains it)")
    if len(e.headline.split()) < 3:
        issues.append("headline is missing or too short")
    for line in e.per_flag:
        if len(line.split()) < 6:
            issues.append(f"explanation line too short to be useful: {line!r}")
    hl_text = norm(" ".join(e.highlights_text))
    for h in highlights:
        if not any(norm(x) in hl_text for x in [h.ingredient.raw, h.ingredient.common_name or ""] if x):
            issues.append(f"highlight missing: {h.ingredient.raw!r}")
    per_flag_text = norm(" ".join(e.per_flag))
    for f in flags:
        names = [norm(x) for x in [f.ingredient.raw, f.ingredient.common_name or ""] if x]
        if not any(n and n in per_flag_text for n in names):
            issues.append(f"flag not explained: {f.ingredient.raw!r} ({f.level})")
    for c in e.citations:
        if c not in kb.source_urls:
            issues.append(f"citation is not a KB source: {c}")
    allowed = set(allowed_numbers or set())
    for x in [*(f.ingredient.raw for f in flags), *(h.ingredient.raw for h in highlights)]:
        allowed |= set(re.findall(r"\d+(?:\.\d+)?", x))
    no_urls = re.sub(r"https?://\S+", " ", explanation_text(e))
    for num in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", no_urls):
        if num not in allowed:
            issues.append(f"number not supported by the data: {num}")
    return issues

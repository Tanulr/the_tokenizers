"""Resolver: map an unknown ingredient to a KB id, or "unknown". Never invents ids: the answer
must exist in the KB AND have been returned by one of its own kb_search calls (or be one of
the normalizer's candidates). LLM-resolved matches can only ever produce *uncertain* flags
(see rules.py), so an LLM never decides a confirmed allergen."""
from __future__ import annotations

import json

from langchain_core.tools import tool
from pydantic import BaseModel

from ingrediwise.agents import prompts
from ingrediwise.agents.common import AgentError, run_react
from ingrediwise.kb.load_kb import get_kb
from ingrediwise.schemas import LogEntry, ResolvedIngredient
from ingrediwise.tools import kb_tools

MAX_ITEMS = 6


class ResolverAnswer(BaseModel):
    canonical_id: str
    evidence: str


def resolve_one(r: ResolvedIngredient, log: list[LogEntry]) -> ResolvedIngredient:
    seen: set[str] = set(r.candidates)

    @tool
    def kb_search(query: str) -> str:
        """Search the knowledge base (synonyms, INCI, Latin, E/CI numbers). Returns ids and tags."""
        hits = kb_tools.kb_search(query)
        seen.update(h["id"] for h in hits)
        return json.dumps(hits)

    @tool
    def split_compound(name: str) -> str:
        """Split a blend name ('Almond & Cashew Butter') into its parts."""
        return json.dumps(kb_tools.split_compound(name))

    user = f"Unrecognized ingredient: {r.raw!r}\nNormalizer's closest candidates: {r.candidates or 'none'}"
    try:
        ans = run_react("resolver", [kb_search, split_compound], prompts.RESOLVER, user, ResolverAnswer, log)
    except AgentError:
        return r
    kb = get_kb()
    cid = ans.canonical_id.strip()
    if cid == "unknown" or cid not in kb.entries or cid not in seen:
        log[-1].detail = (log[-1].detail or "") + f"; rejected {cid!r}" if cid != "unknown" else log[-1].detail
        return r
    e = kb.entries[cid]
    return r.model_copy(update=dict(canonical_id=cid, common_name=e.common_name, tags=list(e.tags), method="resolver",
                                    confidence=0.6, verified=e.verified, evidence=e.evidence_strength,
                                    context=f"resolver: {ans.evidence[:200]}"))


def resolve_unknowns(resolved: list[ResolvedIngredient], log: list[LogEntry]) -> tuple[list[ResolvedIngredient], int]:
    out, changed, n = [], 0, 0
    for r in resolved:
        if r.canonical_id is None and n < MAX_ITEMS and "[unreadable]" not in r.raw:
            n += 1
            new = resolve_one(r, log)
            changed += new.canonical_id is not None
            out.append(new)
        else:
            out.append(r)
    return out, changed


# ---------------------------------------------------------------- LLM pick (no tools)
def llm_pick(r: ResolvedIngredient, log: list[LogEntry]) -> ResolvedIngredient:
    """One structured call choosing among the normalizer's top-K candidates or 'unknown'."""
    from typing import Literal as L

    from pydantic import create_model

    from ingrediwise import llm
    if not r.candidates:
        return r
    kb = get_kb()
    Choice = create_model("Choice", choice=(L[tuple(r.candidates + ["unknown"])], ...), evidence=(str, ...))
    opts = "\n".join(f"- {c}: {kb.entries[c].common_name} (synonyms: {', '.join(kb.entries[c].synonyms[:6])})"
                     for c in r.candidates)
    try:
        ans = llm.structured(llm.get_text_llm(), Choice, [
            ("system", "Pick the knowledge-base entry that the label ingredient refers to, or 'unknown' if none "
                       "clearly matches. OCR typos are possible. Never guess."),
            ("user", f"Label ingredient: {r.raw!r}\nCandidates:\n{opts}")], log, "llm_pick")
    except Exception:
        return r
    if ans.choice == "unknown" or ans.choice not in r.candidates:
        return r
    e = kb.entries[ans.choice]
    return r.model_copy(update=dict(canonical_id=e.id, common_name=e.common_name, tags=list(e.tags), method="llm",
                                    confidence=0.7, verified=e.verified, evidence=e.evidence_strength,
                                    context=f"llm pick: {ans.evidence[:200]}"))

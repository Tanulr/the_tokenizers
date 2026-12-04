"""Verifier: deterministic checks first (always), then an LLM audit. It can only ADD uncertain
flags (validated in checks.enforce_flags) and ask for one rewrite; it can never remove or
lower a flag."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

from ingrediwise.agents import prompts
from ingrediwise import llm
from ingrediwise.kb.load_kb import get_kb
from ingrediwise.schemas import (AnalysisReport, Explanation, Flag, LogEntry, Profile, ResolvedIngredient,
                                 VerificationReport)
from ingrediwise.tools import kb_tools
from ingrediwise.tools.checks import check_explanation


class VerifierOutput(BaseModel):
    issues: list[str] = []
    add_uncertain_flags_for: list[str] = Field(default=[], description="Label terms that hint at an allergen but have no flag")
    action: Literal["approve", "rewrite", "fallback"] = "approve"


def _flag_for(term: str, raw_text: str, hit_id: str | None = None) -> Flag | None:
    kb = get_kb()
    if hit_id is None:
        res = kb_tools.kb_lookup(term)["results"]
        hit_id = res[0]["canonical_id"] if res and res[0]["canonical_id"] else None
    if hit_id is None or hit_id not in kb.entries:
        return None
    e = kb.entries[hit_id]
    r = ResolvedIngredient(raw=term, canonical_id=e.id, common_name=e.common_name, tags=e.tags, method="exact",
                           confidence=0.5, verified=e.verified, evidence=e.evidence_strength)
    return Flag(ingredient=r, level="uncertain", origin="verifier", source_url=e.source_url,
                reason=f'The label text mentions "{term}", which may matter for your profile. Check the label.')


def deterministic_audit(raw_text: str, profile: Profile, category: str, report: AnalysisReport,
                        expl: Explanation, resolved: list[ResolvedIngredient]) -> tuple[list[str], list[Flag]]:
    issues = check_explanation(expl, report.flags, report.highlights, resolved)
    flagged = {f.ingredient.canonical_id for f in report.flags}
    added = []
    for h in kb_tools.rescan_raw_text(raw_text, profile, category):
        if h["id"] not in flagged and not any(h["id"] == a.ingredient.canonical_id for a in added):
            f = _flag_for(h["term"], raw_text, h["id"])
            if f:
                added.append(f)
                issues.append(f"label mentions {h['term']!r} ({', '.join(h['relevant_to'])}) with no flag")
    return issues, added


def verify(raw_text: str, profile: Profile, category: str, report: AnalysisReport, expl: Explanation,
           resolved: list[ResolvedIngredient], log: list[LogEntry], use_llm: bool = True) -> VerificationReport:
    issues, added = deterministic_audit(raw_text, profile, category, report, expl, resolved)
    action = "rewrite" if any(not i.startswith("label mentions") for i in issues) else "approve"
    if use_llm:
        # The verifier's tools (rescan_raw_text, kb_lookup) are run in code and their results passed in:
        # a single structured call is far faster and more reliable on small local models than a tool loop.
        rescan = kb_tools.rescan_raw_text(raw_text, profile, category)
        user = json.dumps({
            "rescan_raw_text result": rescan,
            "deterministic check issues": issues,
            "raw_label_text": raw_text[:3000],
            "flags": [{"ingredient": f.ingredient.raw, "level": f.level, "reason": f.reason, "source": f.source_url}
                      for f in report.flags],
            "highlights": [h.ingredient.raw for h in report.highlights],
            "explanation": expl.model_dump(),
        }, indent=1)
        try:
            out = llm.structured(llm.get_text_llm(), VerifierOutput, [("system", prompts.VERIFIER), ("user", user)],
                                 log, "verifier")
            issues += [f"verifier: {i}" for i in out.issues]
            have = {a.ingredient.canonical_id for a in added} | {g.ingredient.canonical_id for g in report.flags}
            for term in out.add_uncertain_flags_for[:5]:
                f = _flag_for(term, raw_text)
                if f and f.ingredient.canonical_id not in have:   # still validated in checks.enforce_flags
                    added.append(f)
                    have.add(f.ingredient.canonical_id)
            if out.action == "rewrite" and action == "approve":
                action = "rewrite"
            elif out.action == "fallback":
                action = "fallback"
        except Exception as e:
            issues.append(f"verifier agent failed: {e.__class__.__name__}")
    return VerificationReport(passed=not issues, issues=issues, added_flags=added, action=action)

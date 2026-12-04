"""Explanation agent: shopper-facing text from flags/highlights only.

The LLM writes the headline and one plain-language "why it matters" sentence per flag; code
assembles each line with the level word, label name and KB citation (small local models get
those mechanical parts wrong). The result is checked by checks.py; on violation: one rewrite,
then the template fallback (graph.py)."""
from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field

from ingrediwise import llm
from ingrediwise.agents import prompts
from ingrediwise.schemas import AnalysisReport, Explanation, LogEntry, Profile
from ingrediwise.tools.explain import LEVEL_WORD, _concerns, template_explanation


class ExplanationDraft(BaseModel):
    headline: str = Field(description="One short sentence summarizing the warnings for this shopper")
    why: list[str] = Field(description="One plain-language sentence per flag, in the order given")


def write_explanation(report: AnalysisReport, profile: Profile, category: str, log: list[LogEntry],
                      issues: list[str] | None = None, web_note: str | None = None) -> Explanation:
    data = {
        "user_concerns": _concerns(profile, category) or "none",
        "exposure": report.exposure,
        "flags": [{"label_name": f.ingredient.raw, "plain_name": f.ingredient.common_name, "level": f.level,
                   "why (facts to use)": f.reason, "citation (from get_source)": f.source_url} for f in report.flags],
        "highlights": [h.ingredient.common_name or h.ingredient.raw for h in report.highlights],
    }
    user = ("Assessment data:\n" + json.dumps(data, indent=1) +
            f"\n\nReturn a headline and exactly {len(report.flags)} 'why' sentences, one per flag in order. "
            "Code adds the label name, level and citation to each sentence and lists the highlights.")
    if not report.flags:
        user += " There are no flags: the headline must say no listed ingredients of concern were found."
    if web_note:
        user += f"\nThe ingredients came from the web ({web_note}); say they may differ from the package."
    if issues:
        user += "\n\nYour previous draft failed these checks; fix them:\n- " + "\n- ".join(issues)
    d = llm.structured(llm.get_text_llm(), ExplanationDraft, [("system", prompts.EXPLANATION), ("user", user)], log,
                       "explanation")
    base = template_explanation(report, profile, category, web_data=bool(web_note), source_name=web_note)
    per_flag = []
    for i, f in enumerate(report.flags):
        r = f.ingredient
        name = r.raw if not r.common_name or r.common_name.lower() == r.raw.lower() else f"{r.raw} ({r.common_name})"
        why = d.why[i].strip() if i < len(d.why) and d.why[i].strip() else f.reason
        why = re.sub(r"\s*\((?:confirmed|caution|uncertain)\b[^)]*\)\.?\s*$", "", why, flags=re.I)
        why = re.sub(r"\s*(?:Source|Citation):?\s*(?:https?://\S+|null|none)\.?\s*$", "", why, flags=re.I)
        line = f"{LEVEL_WORD[f.level]}: {name}. {why}"
        if f.level == "uncertain" and "uncertain" not in line.lower():
            line += " (uncertain)"
        per_flag.append(line + (f" Source: {f.source_url}" if f.source_url else ""))
    per_flag += [x for x in base.per_flag if x.startswith(("TIP:", "CHECK:"))]
    return Explanation(headline=d.headline.strip(), per_flag=per_flag, highlights_text=base.highlights_text,
                       citations=base.citations)

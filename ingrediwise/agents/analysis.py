"""Food and skin analysis agents (shared machinery; food_agent.py / skin_agent.py pick the prompt).

The deterministic tools have already produced the flags (match_profile is the only flag
source). The agent can only add suspected hidden sources and, for skin, the exposure. It
cannot add, remove or lower a flag: its output schema has no flags field at all.
"""
from __future__ import annotations

import json
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from ingrediwise.agents import prompts
from ingrediwise.agents.common import run_react
from ingrediwise.schemas import AnalysisReport, LogEntry, Profile, ResolvedIngredient
from ingrediwise.tools import kb_tools
from ingrediwise.tools.normalize import normalize as _normalize


class AgentAnalysis(BaseModel):
    exposure: Literal["food", "leave_on", "rinse_off", "eyes", "lips"] | None = None
    suspected_hidden_sources: list[str] = Field(
        default=[], description="Short notes on possible hidden allergen sources, each naming the label item")


def _summary(resolved: list[ResolvedIngredient], report: AnalysisReport) -> str:
    rows = [f"- {r.raw!r} -> {r.canonical_id or 'UNKNOWN'} ({r.method}){' [trace]' if r.is_trace else ''}"
            for r in resolved]
    flags = [f"- {f.level}: {f.ingredient.raw!r}: {f.reason}" for f in report.flags]
    hl = [f"- {h.ingredient.raw!r}: {h.reason}" for h in report.highlights]
    return ("normalize results:\n" + "\n".join(rows) + "\n\nmatch_profile flags (final):\n" +
            ("\n".join(flags) or "- none") + "\n\nmatch_looking_for highlights:\n" + ("\n".join(hl) or "- none"))


def run_analysis(kind: str, product_name: str, raw_text: str, profile: Profile, category: str,
                 resolved: list[ResolvedIngredient], report: AnalysisReport, log: list[LogEntry]) -> AgentAnalysis:
    @tool
    def normalize(items: list[str]) -> str:
        """Map label ingredient names to knowledge-base entries."""
        return json.dumps([r.model_dump(include={"raw", "canonical_id", "common_name", "tags", "method"})
                           for i in items[:40] for r in _normalize(i)])

    @tool
    def match_profile() -> str:
        """The final rule-based flags for this product and profile."""
        return json.dumps([f.model_dump(include={"level", "reason"}) | {"ingredient": f.ingredient.raw}
                           for f in report.flags])

    @tool
    def match_looking_for() -> str:
        """Ingredients on the user's looking-for list."""
        return json.dumps([h.ingredient.raw for h in report.highlights])

    @tool
    def kb_lookup(term: str) -> str:
        """Resolve one term (e.g. something inside 'natural flavors (...)') against the knowledge base."""
        return json.dumps(kb_tools.kb_lookup(term))

    @tool
    def rescan_raw_text() -> str:
        """Every knowledge-base term in the raw label text that is relevant to this user's profile."""
        return json.dumps(kb_tools.rescan_raw_text(raw_text, profile, category))

    prompt = prompts.FOOD if kind == "food" else prompts.SKIN
    concerns = ", ".join(profile.allergies + profile.sensitivities + profile.conditions) or "none"
    user = (f"Product: {product_name or 'unknown'}\nUser profile concerns: {concerns}\n"
            f"Raw label text:\n{raw_text[:3000]}\n\n{prompts.TOOLS_ALREADY_RUN}\n\n{_summary(resolved, report)}")
    tools = [normalize, match_profile, match_looking_for, kb_lookup, rescan_raw_text]
    return run_react(f"{kind}_agent", tools, prompt, user, AgentAnalysis, log)

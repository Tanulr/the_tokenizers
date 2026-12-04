"""Coordinator. Routing is deterministic in graph.py whenever the route is obvious from state;
this LLM call is used only for the ambiguous case: which analysis agent (food or skin)
should handle a product whose category is unknown (pasted text, photo)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from ingrediwise import llm
from ingrediwise.agents import prompts
from ingrediwise.schemas import LogEntry


class Route(BaseModel):
    analysis_agent: Literal["food", "skin"]
    reason: str


def choose_analysis_agent(name: str, ingredients_text: str, log: list[LogEntry]) -> Route:
    user = (f"Product name: {name or 'unknown'}\nIngredients: {ingredients_text[:1500]}\n\n"
            "The category is unknown. Which analysis agent should handle it: food (eaten) or skin "
            "(skincare, makeup, personal care)?")
    return llm.structured(llm.get_text_llm(), Route, [("system", prompts.COORDINATOR), ("user", user)], log,
                          "coordinator")

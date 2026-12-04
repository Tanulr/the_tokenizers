"""Skin & cosmetics analysis agent (prompt: prompts.SKIN). Shared machinery lives in analysis.py."""
from functools import partial

from ingrediwise.agents.analysis import run_analysis

run_skin_agent = partial(run_analysis, "skin")

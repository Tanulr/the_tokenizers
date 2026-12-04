"""Food analysis agent (prompt: prompts.FOOD). Shared machinery lives in analysis.py."""
from functools import partial

from ingrediwise.agents.analysis import run_analysis

run_food_agent = partial(run_analysis, "food")

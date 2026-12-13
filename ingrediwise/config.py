"""All settings in one place. Every value can be overridden with an environment variable."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default).strip()


def _flag(name: str, default: bool = False) -> bool:
    return _env(name, "1" if default else "0").lower() in {"1", "true", "yes", "on"}


ROOT = Path(__file__).resolve().parent
# Keep credentials local and let explicit shell settings override .env values.
load_dotenv(ROOT.parent / ".env", override=False)
DATA_DIR = Path(_env("IW_DATA_DIR", str(ROOT / ".data")))
DB_PATH = Path(_env("IW_DB_PATH", str(DATA_DIR / "ingrediwise.sqlite")))
KB_SEED = ROOT / "kb" / "seed_ingredients.json"

# --- mode / provider -------------------------------------------------------
MODE = _env("MODE", "backup")                    # backup | agents
LLM_PROVIDER = _env("LLM_PROVIDER", "ollama")    # gemini | anthropic | vertex | ollama | openai

GEMINI_TEXT_MODEL = _env("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite")
GEMINI_VISION_MODEL = _env("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")
ANTHROPIC_TEXT_MODEL = _env("ANTHROPIC_TEXT_MODEL", "claude-haiku-4-5-20251001")
ANTHROPIC_VISION_MODEL = _env("ANTHROPIC_VISION_MODEL", ANTHROPIC_TEXT_MODEL)
VERTEX_TEXT_MODEL = _env("VERTEX_TEXT_MODEL", GEMINI_TEXT_MODEL)
VERTEX_VISION_MODEL = _env("VERTEX_VISION_MODEL", GEMINI_VISION_MODEL)
GOOGLE_CLOUD_PROJECT = _env("GOOGLE_CLOUD_PROJECT", "")
GOOGLE_CLOUD_LOCATION = _env("GOOGLE_CLOUD_LOCATION", "global")
OPENAI_TEXT_MODEL = _env("OPENAI_TEXT_MODEL", "gpt-5.4-mini")
OPENAI_VISION_MODEL = _env("OPENAI_VISION_MODEL", OPENAI_TEXT_MODEL)
OLLAMA_TEXT_MODEL = _env("OLLAMA_TEXT_MODEL", "qwen3:8b")
OLLAMA_VISION_MODEL = _env("OLLAMA_VISION_MODEL", "qwen3-vl:8b-instruct")
OLLAMA_BASE_URL = _env("OLLAMA_BASE_URL", "http://localhost:11434")

# --- reading label photos outside agent mode ---------------------------------
# Tried in order; the next one runs only if a reader fails. tesseract | openai | gemini | ollama
# Only the label photo is sent to a cloud reader, never the user's allergies.
PHOTO_READERS = [r.strip() for r in _env("IW_PHOTO_READERS", "tesseract").lower().split(",") if r.strip()]
PHOTO_CLOUD_TIMEOUT_S = float(_env("IW_PHOTO_CLOUD_TIMEOUT_S", "20"))
PHOTO_BUDGET_S = float(_env("IW_PHOTO_BUDGET_S", "55"))   # all readers together; the web page gives up at 60 s

# --- knowledge base ---------------------------------------------------------
# Only verified:true KB entries may drive rules (safety invariant 6). Until the team
# has reviewed kb/REVIEW.md, this dev switch lets unverified entries drive rules too,
# and every result then carries a "KB not yet reviewed" banner.
TRUST_UNVERIFIED = _flag("IW_TRUST_UNVERIFIED")

# --- matching ---------------------------------------------------------------
FUZZY_THRESHOLD = int(_env("FUZZY_THRESHOLD", "92"))
CANDIDATES_K = 5

# --- lookup -----------------------------------------------------------------
LOOKUP_TIMEOUT_S = float(_env("LOOKUP_TIMEOUT_S", "2"))
CACHE_DAYS = int(_env("CACHE_DAYS", "7"))
USDA_API_KEY = _env("USDA_API_KEY", "DEMO_KEY")   # free key from api.data.gov; DEMO_KEY is rate-limited
USER_AGENT = "IngrediWise/0.2 (student course project; non-commercial)"

# --- web lookup (optional last step before asking for a photo) ---------------
WEB_LOOKUP = _flag("IW_WEB_LOOKUP")
SEARXNG_URL = _env("SEARXNG_URL", "")            # e.g. http://localhost:8888
WEB_TIMEOUT_S = float(_env("WEB_TIMEOUT_S", "5"))

# --- agents -----------------------------------------------------------------
AGENT_MAX_TOOL_CALLS = 4
GRAPH_RECURSION_LIMIT = 40
MAX_REWRITES = 1

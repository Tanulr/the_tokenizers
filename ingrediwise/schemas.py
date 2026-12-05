"""All Pydantic models shared by tools, agents, pipeline and eval."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Level = Literal["confirmed", "caution", "uncertain"]
LEVEL_RANK = {"uncertain": 1, "caution": 2, "confirmed": 3}
Category = Literal["food", "cosmetic", "unknown"]
Exposure = Literal["food", "leave_on", "rinse_off", "eyes", "lips"]


class Profile(BaseModel):
    allergies: list[str] = []            # KB tags, e.g. "tree_nut:almond", "tree_nut:all"
    allergy_kind: dict[str, Literal["allergy", "intolerance", "preference"]] = {}
    allergy_severity: Literal["mild", "severe", "unknown"] = "unknown"
    check_skin_for_food_allergens: bool = True
    conditions: list[str] = []           # "eczema"
    sensitivities: list[str] = []        # "fragrance", "preservative:methylisothiazolinone"
    skin_type: str | None = None
    diet_goals: list[str] = []
    looking_for: list[str] = []          # canonical IDs or group tags to highlight
    wanted_ids: list[str] = []          # ingredients the user asked for by name; set by code only
    unmapped: list[str] = []             # user words we could not map
    confirmed_by_user: bool = False


class ExtractedLabel(BaseModel):
    ingredients: list[str] = Field(description="Ingredient list exactly as printed, one item per entry")
    traces: list[str] = Field(default=[], description="'may contain', 'processed in a facility', 'contains:' statements")
    confidence: float = Field(ge=0, le=1)


class ResolvedIngredient(BaseModel):
    raw: str
    canonical_id: str | None = None
    common_name: str | None = None
    tags: list[str] = []
    method: Literal["exact", "fuzzy", "llm", "resolver", "unknown"] = "unknown"
    confidence: float = 0.0
    # extensions (not in the original spec, all optional)
    context: str | None = None           # the full label item this came from, if different
    verified: bool = False               # KB entry has been human-reviewed
    evidence: str | None = None          # strong | moderate | weak | contested
    is_trace: bool = False
    candidates: list[str] = []           # top-K KB ids for an LLM pick when unknown


class Flag(BaseModel):
    ingredient: ResolvedIngredient
    level: Level
    reason: str
    source_url: str | None = None
    origin: Literal["rules", "verifier"] = "rules"


class Highlight(BaseModel):
    ingredient: ResolvedIngredient
    reason: str


class AnalysisReport(BaseModel):
    flags: list[Flag] = []
    highlights: list[Highlight] = []
    exposure: Exposure | None = None
    suspected_hidden_sources: list[str] = []
    unknowns: list[str] = []
    info: list[str] = []                 # extension: preference matches and other non-warning notes


class Explanation(BaseModel):
    headline: str
    per_flag: list[str] = []
    highlights_text: list[str] = []
    citations: list[str] = []


class VerificationReport(BaseModel):
    passed: bool
    issues: list[str] = []
    added_flags: list[Flag] = []
    action: Literal["approve", "rewrite", "fallback"] = "approve"


class ProductMeta(BaseModel):
    source: str                          # openfoodfacts | usda | openbeautyfacts | web | photo-ocr | photo-llm | text
    category: Category = "unknown"
    name: str = ""
    brand: str = ""
    barcode: str | None = None
    ingredients_text: str = ""
    traces_text: str = ""
    db_allergen_tags: list[str] = []
    warnings: list[str] = []
    url: str | None = None
    needs_photo: bool = False
    web_data: bool = False
    needs_confirmation: str | None = None   # "Is this your product?" prompt (web data)
    extraction_confidence: float | None = None


class LogEntry(BaseModel):
    node: str
    provider: str | None = None
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0
    cache_hit: bool | None = None
    detail: str | None = None


class ScanResult(BaseModel):
    mode: str
    profile_name: str = ""
    product: ProductMeta
    resolved: list[ResolvedIngredient] = []
    rules_flags: list[Flag] = []
    report: AnalysisReport
    explanation: Explanation
    verification: VerificationReport | None = None
    banners: list[str] = []
    log: list[LogEntry] = []

    def totals(self) -> dict:
        llm = [e for e in self.log if e.model]
        return {
            "llm_calls": len(llm),
            "input_tokens": sum(e.input_tokens for e in self.log),
            "output_tokens": sum(e.output_tokens for e in self.log),
            "latency_ms": round(sum(e.latency_ms for e in self.log)),
        }

"""Template explanations (backup mode, and the fallback when an LLM explanation fails checks)."""
from __future__ import annotations

from ingrediwise.schemas import LEVEL_RANK, AnalysisReport, Explanation, Profile
from ingrediwise.tools.rules import CONDITION_TAGS, allergy_label

SKIN_TAGS = {"fragrance", "contact_allergen", "irritant", "dye", "preservative"}
LEVEL_WORD = {"confirmed": "CONTAINS", "caution": "CAUTION", "uncertain": "UNCERTAIN"}


def _concerns(profile: Profile, category: str) -> str:
    parts = [allergy_label(a) for a in profile.allergies]
    if category != "food":
        parts += [s.split(":")[-1].replace("_", " ") for s in profile.sensitivities]
        parts += [f"{c}-related" for c in profile.conditions if c in CONDITION_TAGS]
    seen = []
    for p in parts:
        if p not in seen:
            seen.append(p)
    return ", ".join(seen)


def template_explanation(report: AnalysisReport, profile: Profile, category: str, *, web_data: bool = False,
                         source_name: str | None = None) -> Explanation:
    flags = sorted(report.flags, key=lambda f: -LEVEL_RANK[f.level])
    levels = {f.level for f in flags}
    concerns = _concerns(profile, category)
    if "confirmed" in levels:
        headline = "Contains ingredients that match your allergies."
    elif "caution" in levels:
        headline = "Contains ingredients to check against your profile."
    elif "uncertain" in levels:
        headline = "Some ingredients could not be ruled out for your profile."
    elif concerns:
        headline = f"No listed {concerns} ingredients found. Always check the physical label."
    elif profile.allergies or profile.sensitivities or profile.conditions:
        kind = "food" if category == "food" else "skin and personal-care products"
        headline = (f"Nothing in your profile applies to {kind}, so there are no warnings for you. "
                    "Always check the physical label.")
    else:
        headline = ("Your profile has no allergies or sensitivities set, so there are no warnings for you."
                    + (" Overview below." if report.info else " None of the common allergens or skin-sensitivity ingredients we track are listed."))
    if web_data and source_name:
        headline += f" Ingredients came from {source_name} and may differ from your package."

    per_flag = []
    for f in flags:
        r = f.ingredient
        name = r.raw if not r.common_name or r.common_name.lower() == r.raw.lower() else f"{r.raw} ({r.common_name})"
        line = f"{LEVEL_WORD[f.level]}: {name}. {f.reason}"
        if f.level == "uncertain" and "uncertain" not in line.lower():
            line += " (uncertain)"
        if f.source_url:
            line += f" Source: {f.source_url}"
        per_flag.append(line)
    skin_caution = any(f.level == "caution" and any(t.split(":")[0] in SKIN_TAGS for t in f.ingredient.tags) for f in flags)
    if report.exposure == "leave_on" and skin_caution:
        per_flag.append("TIP: This is a leave-on product. Consider a patch test on a small area first.")
    flagged = " ".join(per_flag).lower()
    for s in report.suspected_hidden_sources:
        s = s.strip().rstrip(".")
        if s and s.lower() not in flagged:
            per_flag.append(f'CHECK: "{s}" could hide an allergen. Ask the manufacturer if you are unsure.')

    highlights_text = [f"On your list: {h.ingredient.common_name or h.ingredient.raw}" + (
        "" if h.reason == "on your looking-for list" else f" ({h.reason})") for h in report.highlights]
    citations = sorted({f.source_url for f in flags if f.source_url})
    return Explanation(headline=headline, per_flag=per_flag, highlights_text=highlights_text, citations=citations)

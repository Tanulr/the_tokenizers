"""Deterministic profile matching. match_profile is the ONLY function that creates flags."""
from __future__ import annotations

import re

from ingrediwise import config
from ingrediwise.kb.load_kb import get_kb
from ingrediwise.schemas import LEVEL_RANK, Flag, Highlight, Profile, ResolvedIngredient

# Skin conditions -> KB tag prefixes that matter for them (skin products only).
CONDITION_TAGS = {
    "eczema": ["fragrance", "contact_allergen", "irritant", "dye"],
    "contact_dermatitis": ["fragrance", "contact_allergen", "dye"],
    "rosacea": ["fragrance", "irritant"],
}
TAG_LABEL = {
    "fragrance": "fragrance", "contact_allergen": "known contact allergen", "irritant": "skin irritant",
    "dye": "dye", "preservative": "preservative",
}
FAMILY_LABEL = {"tree_nut": "tree nut", "milk": "milk", "peanut": "peanut", "sesame": "sesame", "egg": "egg",
                "wheat": "wheat", "soy": "soy", "fish": "fish", "shellfish": "shellfish", "coconut": "coconut",
                "carmine": "carmine", "gluten": "gluten"}
PLURAL = {"tree nut": "tree nuts", "peanut": "peanuts", "egg": "eggs", "almond": "almonds", "cashew": "cashews",
          "walnut": "walnuts", "hazelnut": "hazelnuts", "pecan": "pecans", "pistachio": "pistachios",
          "macadamia": "macadamia nuts", "brazil nut": "Brazil nuts", "pine nut": "pine nuts"}
WEAK = {"weak", "contested"}
AVOID_FAMILIES = {"tree_nut", "peanut", "sesame", "milk", "egg", "wheat", "soy", "fish", "shellfish", "coconut",
                  "carmine", "gluten", "fragrance", "preservative", "irritant", "dye", "contact_allergen"}


# ---------------------------------------------------------------- tag matching
def allergy_hits(profile_tag: str, kb_tag: str) -> bool:
    """"tree_nut:all"/"tree_nut" match every tree_nut:* tag; "tree_nut:almond" matches almond
    and generic "tree_nut:unspecified" terms (e.g. "may contain tree nuts")."""
    fam = profile_tag.split(":")[0]
    if ":" not in profile_tag or profile_tag.endswith((":all", ":unspecified")):  # "tree nuts" = the whole family
        return kb_tag == fam or kb_tag.startswith(fam + ":")
    return kb_tag == profile_tag or kb_tag.startswith(profile_tag + ":") or kb_tag == f"{fam}:unspecified"


def prefix_hits(profile_tag: str, kb_tag: str) -> bool:
    return kb_tag == profile_tag or kb_tag.startswith(profile_tag + ":")


def allergy_label(tag: str) -> str:
    fam, _, sub = tag.partition(":")
    if sub and sub not in {"all", "unspecified"}:
        if fam == "milk":
            return "lactose" if sub == "lactose" else "milk protein"
        return sub.replace("_", " ")
    return FAMILY_LABEL.get(fam, fam.replace("_", " "))


# ---------------------------------------------------------------- exposure
def detect_exposure(name: str, category: str) -> str | None:
    if category == "food":
        return "food"
    n = (name or "").lower()
    if re.search(r"\b(lip|lips|lipstick|lip balm|gloss)\b", n):
        return "lips"
    if re.search(r"\b(eye|eyes|mascara|eyeliner|eyeshadow|brow)\b", n):
        return "eyes"
    if re.search(r"\b(shampoo|conditioner|wash|cleanser|soap|scrub|rinse|shower|bath|mask)\b", n):
        return "rinse_off"
    return "leave_on" if category == "cosmetic" else None


EXPOSURE_NOTE = {
    "leave_on": "This stays on the skin, so contact is longer.",
    "rinse_off": "This is rinsed off, so contact is shorter, but it can still bother sensitive skin.",
    "eyes": "Skin around the eyes is thin and reacts more easily.",
    "lips": "Lip products are partly swallowed as well as touching the skin.",
}


# ---------------------------------------------------------------- match_profile
def _usable(r: ResolvedIngredient) -> bool:
    return r.canonical_id is not None and (r.verified or config.TRUST_UNVERIFIED)


def _merge(flags: dict, r: ResolvedIngredient, level: str, reason: str) -> None:
    key = (r.raw, r.canonical_id, r.is_trace)
    url = get_kb().entries[r.canonical_id].source_url if r.canonical_id else None
    if r.method in {"llm", "resolver"} and r.canonical_id:
        # An LLM mapping is never enough for a firm warning: cap at uncertain (no LLM decides a flag).
        level = "uncertain"
        if "Identified by AI" not in reason:
            reason = f"Identified by AI as probably {r.common_name} (not confirmed). " + reason
    if key not in flags:
        flags[key] = Flag(ingredient=r, level=level, reason=reason, source_url=url, origin="rules")
        return
    f = flags[key]
    if reason not in f.reason:
        f.reason += " " + reason
    if LEVEL_RANK[level] > LEVEL_RANK[f.level]:
        f.level = level


def match_profile(resolved: list[ResolvedIngredient], profile: Profile, category: str,
                  exposure: str | None = None, info: list[str] | None = None) -> list[Flag]:
    """Apply the user's profile to resolved ingredients (traces are items with is_trace=True).

    Returns flags; preference matches are appended to `info` (they are not warnings).
    """
    flags: dict = {}
    info = info if info is not None else []
    skin = category in {"cosmetic", "unknown"}
    allergies_apply = bool(profile.allergies) and (category != "cosmetic" or profile.check_skin_for_food_allergens)
    skin_tags = list(profile.sensitivities) + [t for c in profile.conditions for t in CONDITION_TAGS.get(c, [])]
    skin_applies = skin and bool(skin_tags)
    severe = profile.allergy_severity == "severe"
    note = EXPOSURE_NOTE.get(exposure or "", "")

    for r in resolved:
        if not _usable(r):
            if r.is_trace:
                if allergies_apply:
                    _merge(flags, r, "uncertain", f'The "may contain" statement mentions "{r.raw}", which we could not identify. Check whether it involves your allergens.')
                continue
            if allergies_apply or skin_applies:
                why = ("It matches a knowledge-base entry that has not been human-reviewed yet."
                       if r.canonical_id else "We could not identify it.")
                _merge(flags, r, "uncertain", f"{why} We can't rule out that it matters for your profile.")
            continue

        name = f'"{r.raw}" ({r.common_name})' if r.common_name and r.common_name.lower() != r.raw.lower() else f'"{r.raw}"'
        # --- allergies (food allergens also apply to skin products unless the user opted out)
        if allergies_apply:
            for a in profile.allergies:
                if not any(allergy_hits(a, t) for t in r.tags):
                    continue
                label = allergy_label(a)
                kind = profile.allergy_kind.get(a, "allergy")
                if kind == "intolerance" and category == "cosmetic" and exposure != "lips":
                    continue  # intolerances are digestive: only food and lip products
                if kind == "preference":
                    info.append(f"{name} relates to your preference to avoid {label}.")
                    continue
                if r.is_trace:
                    level = "caution" if (severe and kind == "allergy") else "uncertain"
                    extra = (" Because you said your allergy is severe, treat this as a real risk."
                             if level == "caution" else "")
                    _merge(flags, r, level, f"The label says it may contain {r.raw} (cross-contact), relevant to your {label} {kind}.{extra}")
                elif r.evidence in WEAK:
                    _merge(flags, r, "uncertain", f"It is sometimes classed with {PLURAL.get(label, label)}; classification varies, so ask your allergist.")
                elif kind == "intolerance":
                    _merge(flags, r, "caution", f"It contains {label}, which you are intolerant to.")
                else:
                    _merge(flags, r, "confirmed", f"This is a {label} ingredient, and you are allergic to {PLURAL.get(label, label)}.")

        # --- skin sensitivities and conditions (skin products only; never applied to traces)
        if skin_applies and not r.is_trace:
            hit = [s for s in skin_tags if any(prefix_hits(s, t) for t in r.tags)]
            if hit:
                labels = sorted({TAG_LABEL.get(h.split(":")[0], h.split(":")[-1].replace("_", " ")) for h in hit})
                why = []
                if profile.conditions and any(h in CONDITION_TAGS.get(c, []) for c in profile.conditions for h in hit):
                    why.append(f"{'/'.join(profile.conditions)}")
                if any(h in profile.sensitivities for h in hit):
                    why.append("your listed sensitivities")
                level = "uncertain" if r.evidence in WEAK else "caution"
                text = f"This is a {' and '.join(labels)}, which can matter for {' and '.join(why)}."
                if "fragrance:undisclosed_mix" in r.tags:
                    text += " The individual fragrance components are not disclosed, so specific allergens inside it are uncertain."
                if note:
                    text += " " + note
                _merge(flags, r, level, text)
    return list(flags.values())


# ---------------------------------------------------------------- highlights
def match_looking_for(resolved: list[ResolvedIngredient], profile: Profile, list_complete: bool = False,
                      confidence: float = 1.0) -> list[Highlight]:
    """Highlights only for KB ids / group tags on the user's list. Never touches flags."""
    want = set(profile.looking_for)
    out, seen = [], set()
    for r in resolved:
        if r.is_trace or not r.canonical_id or not _usable(r):
            continue
        # Never highlight something the user avoids (allergen / sensitivity / condition tags).
        avoid = any(t.split(":")[0] in AVOID_FAMILIES for t in r.tags)
        # what this user avoids (allergy/sensitivity families, condition triggers) always wins
        mine = {t.split(":")[0] for t in profile.allergies + profile.sensitivities}
        mine |= {t for c in profile.conditions for t in CONDITION_TAGS.get(c, [])}
        conflict = any(t.split(":")[0] in mine for t in r.tags)
        # wanted_ids (asked for by name, e.g. tea tree oil; set by code) highlight unless they conflict;
        # looking_for never highlights avoid families (so "fragrance" can't become a good thing by accident)
        named = r.canonical_id in getattr(profile, "wanted_ids", [])
        hit = not conflict and (named or (not avoid and (r.canonical_id in want or any(t in want for t in r.tags))))
        if hit and r.canonical_id not in seen:
            seen.add(r.canonical_id)
            out.append(Highlight(ingredient=r, reason="on your looking-for list"))
    if "fragrance_free" in want and list_complete and confidence >= 0.9:
        main = [r for r in resolved if not r.is_trace]
        if main and all(r.canonical_id for r in main) and not any(t.startswith("fragrance") for r in main for t in r.tags):
            out.append(Highlight(ingredient=ResolvedIngredient(raw="(whole ingredient list)", method="exact", confidence=1.0),
                                 reason="no listed fragrance ingredients found"))
    return out


def overview(resolved, profile) -> list[str]:
    """For a profile with nothing to check: neutral notes on common allergens and skin-sensitivity
    ingredients the label lists. Information only, never a flag or a verdict."""
    if profile.allergies or profile.sensitivities or profile.conditions:
        return []
    food: dict[str, list[str]] = {}
    skin: dict[str, list[str]] = {}
    for r in resolved:
        if not r.canonical_id or not (r.verified or config.TRUST_UNVERIFIED):
            continue
        for t in r.tags:
            fam = t.split(":")[0]
            bucket = food if fam in FAMILY_LABEL else skin if fam in TAG_LABEL else None
            if bucket is not None and r.raw not in bucket.setdefault(fam, []):
                bucket[fam].append(r.raw + (" (may contain)" if r.is_trace else ""))
    out = []
    if food:
        out.append("Lists common allergens: " + "; ".join(f"{FAMILY_LABEL[f]} ({', '.join(v)})" for f, v in food.items()))
    if skin:
        out.append("Lists ingredients some people with sensitive skin avoid: "
                   + "; ".join(f"{TAG_LABEL[f]} ({', '.join(v)})" for f, v in skin.items()))
    if out:
        out.append("Not checked against you, because your profile has no allergies or sensitivities. "
                   "Run --onboard to set them up.")
    return out

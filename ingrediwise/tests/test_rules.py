from ingrediwise.profile_store import demo_profiles
from ingrediwise.schemas import Profile
from ingrediwise.tools.normalize import normalize_all
from ingrediwise.tools.parse import parse_ingredients
from ingrediwise.tools.rules import match_looking_for, match_profile

P = demo_profiles()


def flags(text, profile, category, exposure=None):
    items, traces = parse_ingredients(text)
    return {(f.ingredient.canonical_id, f.level) for f in match_profile(normalize_all(items, traces), profile, category, exposure)}


LOTION = "Water, Glycerin, Prunus Amygdalus Dulcis Oil, Parfum, Niacinamide"


def test_four_profiles_differ(trusted):
    got = {n: flags(LOTION, P[n], "cosmetic", "leave_on") for n in ["nut_only", "eczema_only", "both", "neither"]}
    assert got["nut_only"] == {("sweet_almond_oil", "confirmed")}
    assert got["eczema_only"] == {("fragrance", "caution")}
    assert got["both"] == {("sweet_almond_oil", "confirmed"), ("fragrance", "caution")}
    assert got["neither"] == set()


def test_food_allergen_checked_in_skin_unless_opted_out(trusted):
    p = P["nut_only"].model_copy(update={"check_skin_for_food_allergens": False})
    assert flags(LOTION, p, "cosmetic") == set()


def test_traces_uncertain_or_caution_when_severe(trusted):
    assert ("tree_nuts_generic", "uncertain") in flags("Oats. May contain tree nuts.", P["nut_mild"], "food")
    assert ("tree_nuts_generic", "caution") in flags("Oats. May contain tree nuts.", P["nut_only"], "food")


def test_intolerance_is_caution_and_skips_skin(trusted):
    assert ("lactose", "caution") in flags("Lactose, sugar", P["lactose_intolerant"], "food")
    assert flags("Water, Lactose", P["lactose_intolerant"], "cosmetic", "leave_on") == set()


def test_contested_classification_is_uncertain(trusted):
    assert ("coconut", "uncertain") in flags("Cocos Nucifera Oil", P["nut_only"], "cosmetic")


def test_skin_rules_not_applied_to_food(trusted):
    assert flags("Sugar, Limonene", P["eczema_only"], "food") == set()


def test_unknown_is_uncertain_for_sensitive_user(trusted):
    assert (None, "uncertain") in flags("Water, Zylophane Extract", P["eczema_only"], "cosmetic")


def test_preference_is_info_not_flag(trusted):
    p = Profile(allergies=["milk:all"], allergy_kind={"milk:all": "preference"})
    info = []
    items, tr = parse_ingredients("Milk, sugar")
    assert match_profile(normalize_all(items, tr), p, "food", None, info) == [] and info


def test_highlights(trusted):
    items, tr = parse_ingredients(LOTION + ", Ceramide NP")
    hl = match_looking_for(normalize_all(items, tr), P["both"])
    assert {h.ingredient.canonical_id for h in hl} == {"niacinamide", "ceramide_np"}


def test_unspecified_tree_nut_allergy_means_all_tree_nuts(trusted):
    """Regression: a profile saved as tree_nut:unspecified missed sweet almond oil."""
    p = Profile(allergies=["tree_nut:unspecified"])
    assert ("sweet_almond_oil", "confirmed") in flags("Water, Prunus Amygdalus Dulcis Oil, Parfum", p, "unknown")


def test_avoided_things_are_never_highlighted(trusted):
    """Regression: looking_for=fragrance showed Parfum in green as 'on your list'."""
    p = Profile(looking_for=["fragrance:undisclosed_mix", "fragrance"])
    items, tr = parse_ingredients("Water, Parfum")
    assert match_looking_for(normalize_all(items, tr), p) == []

"""update_profile normalization (no LLM: the tool is called directly)."""
import pytest


@pytest.fixture
def ob(monkeypatch):
    from ingrediwise.agents import profile_agent
    monkeypatch.setattr(profile_agent.llm, "get_text_llm", lambda: None)
    monkeypatch.setattr("langgraph.prebuilt.create_react_agent", lambda *a, **k: None)
    o = profile_agent.Onboarding()
    o.update = {t.name: t for t in o.tools}["update_profile"]
    return o


def test_unspecified_becomes_whole_family(ob):
    ob.update.invoke({"allergies": ["tree_nut:unspecified"]})
    assert ob.profile.allergies == ["tree_nut:all"]


def test_fragrance_free_wish_means_avoid_fragrance(ob):
    ob.update.invoke({"looking_for": ["fragrance-free", "niacinamide"]})
    assert "fragrance" in ob.profile.sensitivities
    assert "fragrance_free" in ob.profile.looking_for and "niacinamide" in ob.profile.looking_for


def test_fragrance_in_looking_for_moves_to_avoid(ob):
    ob.update.invoke({"looking_for": ["fragrance:undisclosed_mix"]})
    assert ob.profile.looking_for == [] and ob.profile.sensitivities == ["fragrance"]


def test_allergen_in_looking_for_is_rejected_not_highlighted(ob):
    ob.update.invoke({"looking_for": ["sweet_almond_oil"]})
    assert ob.profile.looking_for == [] and ob.rejected


def test_required_slots_tracked(ob):
    assert ob.missing() == ["allergies", "conditions"]
    ob.update.invoke({"allergies": ["tree_nut:all"]})
    assert ob.missing() == ["severity", "skin_check", "conditions"]
    ob.update.invoke({"allergy_severity": "severe", "check_skin_for_food_allergens": True, "conditions": "none"})
    assert ob.missing() == []


def test_summary_is_plain_language(ob):
    from ingrediwise.agents.profile_agent import summary_text
    ob.update.invoke({"allergies": ["tree_nut:all"], "sensitivities": ["preservative:methylisothiazolinone"]})
    text = summary_text(ob.profile)
    assert "tree nuts (all)" in text and "tree_nut" not in text and "methylisothiazolinone" in text


@pytest.mark.parametrize("msg", ["Update my profile to have non-fragnance products", "I want fragrance-free stuff",
                                 "no perfume please", "unscented only", "avoid fragrences"])
def test_fragrance_free_requests_recognized(msg):
    from ingrediwise.agents.profile_agent import FRAGRANCE_FREE_RE
    assert FRAGRANCE_FREE_RE.search(msg)


def test_fragrance_summary_wording(ob):
    from ingrediwise.agents.profile_agent import summary_text
    ob.update.invoke({"looking_for": ["fragrance-free"]})
    assert "fragrance (all kinds" in summary_text(ob.profile)

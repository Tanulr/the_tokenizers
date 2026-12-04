"""Safety invariants 1-8 from the spec."""
import pytest

from ingrediwise import backup_pipeline as bp
from ingrediwise.profile_store import demo_profiles, save_profile
from ingrediwise.schemas import Explanation, Flag, Profile, ResolvedIngredient
from ingrediwise.tools.checks import (check_explanation, enforce_flags, language_violations, superset_issues)
from ingrediwise.tools.normalize import normalize_all
from ingrediwise.tools.parse import parse_ingredients
from ingrediwise.tools.rules import match_profile

P = demo_profiles()
TEXT = "Water, Prunus Amygdalus Dulcis Oil, Parfum, Zylophane Extract. May contain hazelnut."


def _rules(profile="both"):
    items, tr = parse_ingredients(TEXT)
    res = normalize_all(items, tr)
    return res, match_profile(res, P[profile], "cosmetic", "leave_on")


def test_1_only_rules_or_valid_verifier_flags(trusted):
    res, rules = _rules()
    fake = Flag(ingredient=ResolvedIngredient(raw="Water", canonical_id="water"), level="confirmed", reason="x", origin="rules")
    bad_verifier = Flag(ingredient=ResolvedIngredient(raw="cashew", canonical_id="cashew"), level="confirmed",
                        reason="x", origin="verifier")                  # term not on the label
    good_verifier = Flag(ingredient=ResolvedIngredient(raw="hazelnut", canonical_id="hazelnut"), level="confirmed",
                         reason="x", origin="verifier")
    final, issues = enforce_flags(rules, rules + [fake, bad_verifier, good_verifier], TEXT)
    keys = {(f.ingredient.canonical_id, f.origin) for f in final}
    assert ("water", "rules") not in keys and ("cashew", "verifier") not in keys
    added = [f for f in final if f.origin == "verifier"]
    assert all(f.level == "uncertain" for f in added)                    # forced to uncertain
    assert len(issues) >= 1


def test_2_no_flag_removed_or_lowered(trusted):
    _, rules = _rules()
    lowered = [f.model_copy(update={"level": "uncertain"}) for f in rules]
    final, _ = enforce_flags(rules, lowered[1:], TEXT)
    assert superset_issues(rules, final) == []
    assert superset_issues(rules, lowered[1:])                           # the checker itself catches it


def test_3_unknowns_never_dropped(trusted):
    r = bp.run(P["both"], text=TEXT)
    assert "Zylophane Extract" in r.report.unknowns
    assert any(f.ingredient.raw == "Zylophane Extract" for f in r.report.flags)


@pytest.mark.parametrize("text", ["This product is safe for you.", "SAFE to use", "You will not react to this.",
                                  "This won't cause a reaction.", "You have eczema.", "Hypoallergenic formula."])
def test_4_banned_language_detected(text):
    assert language_violations(text)


def test_4_template_text_is_clean(trusted):
    for n, p in P.items():
        for t in [TEXT, "Sugar, salt", ""]:
            if not t:
                continue
            r = bp.run(p, text=t)
            assert not language_violations("\n".join([r.explanation.headline, *r.explanation.per_flag]))
            assert r.verification.issues == [], (n, r.verification.issues)


def test_4_explanation_must_cover_flags_and_stay_firm(trusted):
    res, rules = _rules()
    e = Explanation(headline="Be careful with this lotion.", per_flag=["Parfum is a fragrance for eczema users."])
    issues = check_explanation(e, rules, [], res)
    assert any("not explained" in i for i in issues)
    assert any("softens a confirmed" in i for i in issues)


def test_5_highlights_after_warnings_and_do_not_change_flags(trusted):
    p = P["both"]
    a = bp.run(p, text="Niacinamide, " + TEXT)
    b = bp.run(p.model_copy(update={"looking_for": []}), text="Niacinamide, " + TEXT)
    assert {(f.ingredient.raw, f.level) for f in a.report.flags} == {(f.ingredient.raw, f.level) for f in b.report.flags}
    assert a.explanation.highlights_text and not any("On your list" in x for x in a.explanation.per_flag)


def test_6_unverified_entries_do_not_drive_rules(monkeypatch):
    from ingrediwise import config
    monkeypatch.setattr(config, "TRUST_UNVERIFIED", False)
    _, rules = _rules()
    assert rules and all(f.level == "uncertain" for f in rules)          # matches only to unverified -> uncertain


def test_7_step_limits_configured():
    from ingrediwise import config
    assert config.AGENT_MAX_TOOL_CALLS == 4 and config.MAX_REWRITES == 1 and config.GRAPH_RECURSION_LIMIT > 0


def test_7_ai_resolved_matches_capped_at_uncertain(trusted):
    r = normalize_all(["Prunus Amygdalus Dulcis Oil"], [])[0].model_copy(update={"method": "resolver"})
    assert [f.level for f in match_profile([r], P["nut_only"], "cosmetic")] == ["uncertain"]


def test_8_profile_saved_only_when_confirmed():
    with pytest.raises(ValueError):
        save_profile("x", Profile(allergies=["tree_nut:all"]))
    save_profile("x", Profile(allergies=["tree_nut:all"], confirmed_by_user=True))

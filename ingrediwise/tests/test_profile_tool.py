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
    # the model filling fields the user never talked about does not count as an answer
    ob.last_user = "I'm allergic to tree nuts"
    ob.update.invoke({"allergy_severity": "unknown", "check_skin_for_food_allergens": True, "conditions": "none"})
    assert ob.missing() == ["severity", "skin_check", "conditions"]
    ob.last_user = "severe, yes check my skincare, and no skin conditions"
    ob.update.invoke({"allergy_severity": "severe", "check_skin_for_food_allergens": True, "conditions": "none"})
    assert ob.missing() == []


def test_summary_is_plain_language(ob):
    from ingrediwise.agents.profile_agent import summary_text
    ob.update.invoke({"allergies": ["tree_nut:all"], "sensitivities": ["preservative:methylisothiazolinone"]})
    text = summary_text(ob.profile)
    assert "tree nuts (all)" in text and "tree_nut" not in text and "methylisothiazolinone" in text


@pytest.mark.parametrize("msg", ["Update my profile to have non-fragnance products", "I want fragrance-free stuff",
                                 "no perfume please", "unscented only", "avoid fragrences",
                                 "perfume makes me itch", "I am sensitive to fragrance"])
def test_fragrance_free_requests_recognized(msg):
    from ingrediwise.agents.profile_agent import FRAGRANCE_FREE_RE
    assert FRAGRANCE_FREE_RE.search(msg)


def test_fragrance_summary_wording(ob):
    from ingrediwise.agents.profile_agent import summary_text
    ob.update.invoke({"looking_for": ["fragrance-free"]})
    assert "fragrance (all kinds" in summary_text(ob.profile)


@pytest.mark.parametrize("slot,msg,expected", [
    ("conditions", "no", {"conditions": []}),
    ("conditions", "None that I know of", {"conditions": []}),
    ("conditions", "skip", {"conditions": []}),
    ("conditions", "I have eczema", {"conditions": ["eczema"]}),
    ("conditions", "no skin conditions, but perfume makes me itch", {"conditions": []}),
    ("severity", "not sure", {"allergy_severity": "unknown"}),
    ("severity", "pretty severe", {"allergy_severity": "severe"}),
    ("severity", "skip", {"allergy_severity": "unknown"}),
    ("skin_check", "yes", {"check_skin_for_food_allergens": True}),
    ("skin_check", "yeah sure", {"check_skin_for_food_allergens": True}),
    ("skin_check", "nah", {"check_skin_for_food_allergens": False}),
    ("skin_check", "no skin products please", {"check_skin_for_food_allergens": False}),
    ("skin_check", "skip", {"check_skin_for_food_allergens": True}),   # skipping never means fewer checks
    ("allergies", "none", {"allergies": []}),
    ("allergies", "no I dont", {"allergies": []}),
    ("conditions", "I don't have any skin conditions", {"conditions": []}),
    ("allergies", "I'm allergic to almonds", None),                    # real content goes to the model
])
def test_quick_answer(slot, msg, expected):
    from ingrediwise.agents.profile_agent import quick_answer
    assert quick_answer(slot, msg) == expected


def test_no_allergy_profile_gets_overview(trusted):
    from ingrediwise.schemas import Profile
    from ingrediwise.tools.normalize import normalize_all
    from ingrediwise.tools.rules import overview
    res = normalize_all(["Water", "Prunus Amygdalus Dulcis Oil", "Parfum"], [])
    lines = overview(res, Profile())
    assert any("tree nut" in l for l in lines) and any("fragrance" in l for l in lines)
    assert not any("safe" in l.lower() for l in lines)
    assert overview(res, Profile(allergies=["tree_nut:all"])) == []


@pytest.mark.parametrize("msg,tag", [("almonds", "tree_nut:almond"), ("I'm allergic to tree nuts", "tree_nut:all"),
                                     ("cashews and sesame", "sesame"), ("lactose intolerant", "milk:lactose")])
def test_map_allergies_fallback(msg, tag):
    from ingrediwise.agents.profile_agent import map_allergies
    assert tag in map_allergies(msg)


def test_no_skin_issues_does_not_turn_off_skin_check(ob):
    ob.last_user = "Severe cashew allergy, no skin issues"
    ob.update.invoke({"allergies": ["tree_nut:cashew"], "check_skin_for_food_allergens": False})
    assert "skin_check" in ob.missing()     # code still asks the explicit question


@pytest.mark.parametrize("msg,missing,expected", [
    ("I can't eat cashews, it's pretty serious", ["severity", "skin_check", "conditions"], {"allergy_severity": "severe"}),
    ("peanuts but it's mild", ["severity", "conditions"], {"allergy_severity": "mild"}),
    ("sure, and I get eczema sometimes", ["conditions"], {"conditions": ["eczema"]}),
    ("yes please", ["severity", "conditions"], {}),
])
def test_side_answers(msg, missing, expected):
    from ingrediwise.agents.profile_agent import side_answers
    assert side_answers(msg, missing) == expected


def test_reviewer_suggestions_are_checked_by_code(ob, monkeypatch, trusted):
    """The reviewer may only ADD things the user really said and that map to the KB."""
    from ingrediwise.agents import profile_agent as pa
    ob.user_msgs = ["I'm allergic to cashews", "oh and walnuts too", "no skin conditions"]
    ob.last_user = pa.CODE_ANSWER
    ob.update.invoke({"allergies": ["tree_nut:cashew", "sesame"], "conditions": []})
    fake = pa.ProfileReview(mentioned=[
        pa.Missed(user_quote="oh and walnuts too", field="allergies", term="walnuts"),        # real: applied
        pa.Missed(user_quote="I react to sesame", field="allergies", term="sesame"),          # not said: ignored
    ], doubtful=["sesame", "Severity: unknown"])
    monkeypatch.setattr(pa.llm, "structured", lambda *a, **k: fake)
    lines = pa.review(ob)
    assert "tree_nut:walnut" in ob.profile.allergies
    assert "sesame" in ob.profile.allergies                              # doubtful is never auto-removed
    assert any("walnuts" in l for l in lines)
    assert any("double-check" in l and "sesame" in l for l in lines)     # user never said sesame
    assert not any("Severity" in l for l in lines)                       # a chosen default is not doubtful


@pytest.mark.parametrize("msg,tag,typo", [
    ("alergic to cashws", "tree_nut:cashew", "cashws"), ("i cant eat walnts", "tree_nut:walnut", "walnts"),
    ("lactos intolerent", "milk:lactose", "lactos"), ("shelfish", "shellfish", "shelfish"),
    ("peanutz", "peanut", "peanutz"), ("sesme", "sesame", "sesme"), ("tree nutts", "tree_nut:all", "tree nutts"),
])
def test_allergy_spellcheck(msg, tag, typo):
    from ingrediwise.agents.profile_agent import read_allergies
    tags, fixes, _ = read_allergies(msg)
    assert tag in tags and typo in fixes and len(tags) == len(set(tags))


def test_allergy_reader_family_words_and_unknowns():
    from ingrediwise.agents.profile_agent import read_allergies
    assert read_allergies("dairy and gluten")[0] == ["milk:all", "gluten"]
    assert read_allergies("I'm allergic to mustard") == ([], {}, ["mustard"])   # told it can't be checked
    assert read_allergies("not sure") == ([], {}, [])
    assert read_allergies("nut")[0] == ["tree_nut:all"] and read_allergies("milk")[0] == ["milk:all"]
    assert read_allergies("nutmeg")[0] == []                                    # a seed, not a nut
    assert read_allergies("hey there")[2] == []                                  # chit-chat is not an allergen


@pytest.mark.parametrize("msg", ["Allegies", "Allergies", "I have food allergies", "alergic", "intolerances"])
def test_mentions_allergy_with_typos(msg):
    from ingrediwise.agents.profile_agent import mentions_allergy
    assert mentions_allergy(msg)


def test_reviewer_never_maps_yes_no_to_entries(ob, monkeypatch):
    """Regression: the reviewer turned the user's "no" into "Avoid on skin: dyes, skin irritants"."""
    from ingrediwise.agents import profile_agent as pa
    ob.user_msgs = ["intolerance to nuts", "mild", "yes", "no"]
    ob.last_user = pa.CODE_ANSWER
    ob.update.invoke({"allergies": ["tree_nut:all"], "allergy_severity": "mild", "conditions": []})
    fake = pa.ProfileReview(mentioned=[
        pa.Missed(user_quote="no", field="avoid_on_skin", term="no"),
        pa.Missed(user_quote="yes", field="avoid_on_skin", term="nothing extra"),
        pa.Missed(user_quote="mild", field="severity", term="mild"),
    ])
    monkeypatch.setattr(pa.llm, "structured", lambda *a, **k: fake)
    assert pa.review(ob) == []
    assert ob.profile.sensitivities == [] and ob.profile.allergy_severity == "mild"


def test_tree_oil_is_clarified_not_guessed(ob):
    from ingrediwise.agents import profile_agent as pa
    rx, _, options = pa.CLARIFY[0]
    assert rx.search("Add tree oil allergy also") and not pa.read_allergies("tree oil")[0]
    pa.apply_clarification(ob, options, "the nut one")
    assert "tree_nut:all" in ob.profile.allergies and ob.profile.sensitivities == []
    pa.apply_clarification(ob, options, "tea tree")
    assert "fragrance" in ob.profile.sensitivities


@pytest.mark.parametrize("msg,ok", [("show proifle", True), ("Show", True), ("fetch profile", True),
                                    ("summary", True), ("show me peanuts", False), ("no", False)])
def test_show_profile_command(msg, ok):
    from ingrediwise.agents.profile_agent import SHOW_RE
    assert bool(SHOW_RE.match(msg)) == ok


def test_reviewer_does_not_doubt_what_user_said_in_other_words(ob, monkeypatch):
    from ingrediwise.agents import profile_agent as pa
    ob.user_msgs = ["nut", "milk", "mild"]
    ob.last_user = pa.CODE_ANSWER
    ob.update.invoke({"allergies": ["tree_nut:all", "milk:all"]})
    monkeypatch.setattr(pa.llm, "structured", lambda *a, **k: pa.ProfileReview(doubtful=["tree nuts (all)"]))
    assert pa.review(ob) == []


def test_want_tea_tree_is_a_highlight_not_an_avoid(ob, trusted):
    from ingrediwise.agents import profile_agent as pa
    from ingrediwise.tools.normalize import normalize_all
    from ingrediwise.tools.rules import match_looking_for, match_profile
    assert pa.wants_it("I want tree oil in my skin products")
    assert not pa.wants_it("tree oil makes me itch") and not pa.wants_it("avoid tea tree oil")
    pa.want_tea_tree(ob)
    assert "tea_tree_oil" in ob.profile.wanted_ids and ob.profile.sensitivities == []
    res = normalize_all(["Water", "Melaleuca Alternifolia (Tea Tree) Leaf Oil"], [])
    assert any(h.ingredient.canonical_id == "tea_tree_oil" for h in match_looking_for(res, ob.profile, list_complete=True))
    # but if they also avoid fragrance, the avoid wins: no highlight, and the user is told
    ob.profile.sensitivities = ["fragrance"]
    assert not match_looking_for(res, ob.profile, list_complete=True)
    assert len(pa.want_tea_tree(ob)) == 2


def test_remove_items(ob):
    from ingrediwise.agents import profile_agent as pa
    ob.last_user = pa.CODE_ANSWER
    ob.update.invoke({"allergies": ["coconut", "tree_nut:coconut", "peanut"], "conditions": ["eczema"],
                      "looking_for": ["fragrance-free"]})
    assert "coconut" in pa.summary_text(ob.profile) and "coconut, coconut" not in pa.summary_text(ob.profile)
    assert pa.remove_items(ob, "coconut") == ["coconut"]
    assert ob.profile.allergies == ["peanut"]
    pa.remove_items(ob, "fragrance")
    assert ob.profile.sensitivities == [] and "fragrance_free" not in ob.profile.looking_for
    pa.remove_items(ob, "eczema")
    assert ob.profile.conditions == []

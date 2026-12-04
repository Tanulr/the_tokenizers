from ingrediwise.kb.load_kb import get_kb
from ingrediwise.tools.kb_tools import kb_lookup
from ingrediwise.tools.normalize import normalize


def ids(raw, **kw):
    return [r.canonical_id for r in normalize(raw, **kw)]


def test_acceptance_kb_lookup_almond_oil():
    r = kb_lookup("Prunus Amygdalus Dulcis Oil")["results"][0]
    assert r["canonical_id"] == "sweet_almond_oil" and "tree_nut:almond" in r["tags"]


def test_kb_size_and_fields():
    kb = get_kb()
    assert 150 <= len(kb.entries) <= 250
    assert all(e.source_url.startswith("https://") for e in kb.entries.values())


def test_exact_inci_latin_e_ci():
    assert ids("Parfum") == ["fragrance"]
    assert ids("CI 75470") == ["carmine"]
    assert ids("E120") == ["carmine"]
    assert ids("Sesamum Indicum (Sesame) Seed Oil") == ["sesame"]


def test_fuzzy_ocr_typo_and_threshold_switch():
    assert ids("Prunus Amygdalus Dulcls Oil") == ["sweet_almond_oil"]
    assert ids("Prunus Amygdalus Dulcls Oil", use_fuzzy=False) == [None]


def test_compound_item_gives_each_part():
    assert set(ids("almonds and cashews")) == {"almond", "cashew"}


def test_hidden_inside_parentheses():
    assert "almond" in ids("Natural flavors (contains almond)")


def test_lookalikes_are_not_nuts():
    assert ids("Nutmeg") == ["nutmeg"]
    assert ids("Hamamelis Virginiana (Witch Hazel) Water") == ["witch_hazel"]
    assert ids("Cocoa Butter") == ["cocoa_butter"]
    assert ids("Shea Butter") == ["shea_butter"]          # not milk


def test_unknown_kept_with_candidates():
    r = normalize("Zylophane Extract")
    assert len(r) == 1 and r[0].canonical_id is None and r[0].method == "unknown"

"""Photo reading outside agent mode: reader order, fallback, and how AI-read allergen statements are treated."""
import pytest

from ingrediwise import backup_pipeline as bp
from ingrediwise import config, llm
from ingrediwise.agents import extraction_agent
from ingrediwise.schemas import ExtractedLabel, Profile
from ingrediwise.tools import barcode, extract

NUTS = Profile(allergies=["tree_nut:all"])


@pytest.fixture
def readers(monkeypatch):
    """Fake readers. `results[name]` is a label to return or an exception to raise; `calls` records the order."""
    results, calls = {}, []

    def use(name):
        calls.append(name)
        if isinstance(results[name], Exception):
            raise results[name]
        return results[name]
    monkeypatch.setattr(config, "PHOTO_READERS", ["openai", "tesseract", "ollama"])
    monkeypatch.setattr(barcode, "decode_barcode", lambda image: None)
    monkeypatch.setattr(llm, "check_available", lambda kind="text", prov=None: None)
    monkeypatch.setattr(extraction_agent, "extract_label", lambda image, log, prov=None, timeout=None: use(prov))
    monkeypatch.setattr(extract, "extract_with_ocr", lambda image: (use("tesseract"), "", []))
    return results, calls


def label(*items, traces=()):
    return ExtractedLabel(ingredients=list(items), traces=list(traces), confidence=0.95)


def nut_levels(r):
    return {f.ingredient.canonical_id: f.level for f in r.report.flags if f.ingredient.canonical_id}


def test_first_reader_wins(readers, trusted):
    results, calls = readers
    results["openai"] = label("Sugar", "Almonds")
    assert nut_levels(bp.run(NUTS, image=b"x"))["almond"] == "confirmed"
    assert calls == ["openai"]


def test_falls_back_to_tesseract_then_ollama(readers):
    results, calls = readers
    results.update(openai=TimeoutError(), tesseract=extract.ExtractionError("blurry"), ollama=label("Sugar", "Salt"))
    r = bp.run(NUTS, image=b"x")
    assert calls == ["openai", "tesseract", "ollama"]
    assert [x.raw for x in r.resolved] == ["Sugar", "Salt"]


def test_missing_key_skips_openai(readers, monkeypatch):
    results, calls = readers
    results["tesseract"] = label("Sugar", "Salt")
    monkeypatch.setattr(llm, "check_available",
                        lambda kind="text", prov=None: (_ for _ in ()).throw(llm.LLMUnavailable("no key")))
    bp.run(NUTS, image=b"x")
    assert calls == ["tesseract"]


def test_all_readers_failing_is_an_input_error(readers):
    results, _ = readers
    results.update(openai=TimeoutError(), tesseract=extract.ExtractionError("blurry"), ollama=TimeoutError())
    with pytest.raises(bp.InputError):
        bp.run(NUTS, image=b"x")


def test_no_ingredient_list_is_final_not_a_fallback(readers):
    """OCR would turn directions or marketing text into 'ingredients' and report no match."""
    results, calls = readers
    results["openai"] = label()
    with pytest.raises(bp.InputError):
        bp.run(NUTS, image=b"x")
    assert calls == ["openai"]


@pytest.mark.parametrize("statement, level", [
    ("Contains: almonds", "confirmed"),
    ("CONTAINS ALMONDS", "confirmed"),
    ("May contain almonds", "uncertain"),
    ("almonds", "uncertain"),
])
def test_statement_levels_survive_ai_reading(readers, trusted, statement, level):
    results, _ = readers
    results["openai"] = label("Sugar", "Salt", traces=[statement])
    assert nut_levels(bp.run(NUTS, image=b"x"))["almond"] == level


def test_one_word_treenuts_in_facility_statement(readers, trusted):
    results, _ = readers
    results["openai"] = label("Wheat flour", "Honey", traces=[
        "This product is manufactured in a facility that processes milk, peanuts, treenuts and sesame."])
    assert nut_levels(bp.run(NUTS, image=b"x"))["tree_nuts_generic"] == "uncertain"


def test_macadamiate_is_macadamia(trusted):
    assert nut_levels(bp.run(NUTS, text="Water, phytosteryl macadamiate, glycerin", category="cosmetic")) \
        == {"macadamia": "confirmed"}


def test_label_beats_database_when_the_photo_also_shows_a_barcode(readers, monkeypatch, trusted):
    """Real case (G027): the database entry lacked the package's tree-nut facility warning."""
    results, _ = readers
    monkeypatch.setattr(barcode, "decode_barcode", lambda image: "8801068408924")
    db = bp.product_from_text("Wheat flour, Honey", "food")
    monkeypatch.setattr(bp, "product_from_barcode", lambda code, log: db)
    results["openai"] = label("Wheat flour", "Honey", traces=["May contain treenuts"])
    assert nut_levels(bp.run(NUTS, image=b"x")) == {"tree_nuts_generic": "uncertain"}
    results["openai"] = label()                       # a barcode-only photo still works
    assert [r.raw for r in bp.run(NUTS, image=b"x").resolved] == ["Wheat flour", "Honey"]


def test_whole_list_returned_as_one_entry_is_accepted(readers, trusted):
    results, _ = readers
    results["openai"] = label("Biscuit dough (wheat flour, sugar), almonds, salt")
    assert nut_levels(bp.run(NUTS, image=b"x"))["almond"] == "confirmed"

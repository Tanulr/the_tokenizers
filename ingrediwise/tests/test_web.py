"""Web-lookup guardrails, fully offline (search, robots.txt and pages are faked)."""
import types

import pytest

from ingrediwise.schemas import ProductMeta
from ingrediwise.tools import web

PAGE = """<html><head><title>Acme Gentle Lotion | Acme</title></head><body>
<h1>Acme Gentle Lotion</h1><p>Ingredients: Water, Glycerin, Prunus Amygdalus Dulcis Oil, Parfum.</p>
<p>Directions: apply daily.</p></body></html>"""


def test_rank_skips_retailers_and_unknown_sites():
    results = [{"url": "https://www.amazon.com/acme-lotion"}, {"url": "https://randomblog.net/acme"},
               {"url": "https://smartlabel.org/product/123"}, {"url": "https://www.acme-beauty.com/lotion"}]
    assert web.rank_results(results, "Acme") == ["https://www.acme-beauty.com/lotion", "https://smartlabel.org/product/123"]


def test_extract_and_grounding():
    _, text = web.page_text(PAGE)
    items, conf = web.extract_deterministic(text)
    assert items == ["Water", "Glycerin", "Prunus Amygdalus Dulcis Oil", "Parfum"] and conf > 0.5
    from ingrediwise.tools.checks import ungrounded_items
    assert ungrounded_items(items + ["Cashew Oil"], text) == ["Cashew Oil"]   # hallucinated item dropped


@pytest.fixture
def fake_web(monkeypatch):
    pages = {"https://www.acme.com/lotion": PAGE}
    monkeypatch.setattr(web, "search", lambda q: [{"url": "https://www.walmart.com/x"}, {"url": "https://www.acme.com/lotion"}])
    monkeypatch.setattr(web, "allowed", lambda url: True)
    fetched = []

    def get(url, **kw):
        fetched.append(url)
        return types.SimpleNamespace(status_code=200, text=pages.get(url, ""), headers={"content-type": "text/html"})
    monkeypatch.setattr(web, "_get", get)
    return fetched


def test_web_lookup_end_to_end(fake_web):
    p = web.web_lookup(["0000000000001"], known=ProductMeta(source="openbeautyfacts", category="cosmetic",
                                                            name="Gentle Lotion", brand="Acme"))
    assert p and p.web_data and p.source == "web" and "Prunus Amygdalus Dulcis Oil" in p.ingredients_text
    assert p.needs_confirmation is None and any("may differ" in w for w in p.warnings)
    assert all("walmart" not in u for u in fake_web)                       # retailer never fetched
    again = web.web_lookup(["0000000000001"])                              # cached with URL + date
    assert again and again.url == "https://www.acme.com/lotion"


def test_wrong_product_asks_for_confirmation(fake_web):
    p = web.web_lookup(["0000000000002"], known=ProductMeta(source="openbeautyfacts", category="cosmetic",
                                                            name="Intense Repair Night Cream", brand="Acme"))
    assert p and p.needs_confirmation and "Is this your product?" in p.needs_confirmation


def test_robots_disallow_respected(monkeypatch, fake_web):
    monkeypatch.setattr(web, "allowed", lambda url: False)
    assert web.web_lookup(["0000000000003"], known=ProductMeta(source="x", name="Gentle Lotion", brand="Acme")) is None


def test_no_search_provider_is_a_clean_miss(monkeypatch):
    monkeypatch.setattr(web.config, "SEARXNG_URL", "")
    log = []
    assert web.web_lookup(["0000000000004"], known=ProductMeta(source="x", name="Lotion", brand="Acme"), log=log) is None
    assert "SEARXNG_URL" in log[-1].detail


def test_web_data_cannot_claim_absence(trusted):
    from ingrediwise import backup_pipeline as bp
    from ingrediwise.profile_store import demo_profiles
    p = ProductMeta(source="web", category="cosmetic", name="Lotion", ingredients_text="Water, Glycerin, Squalane",
                    web_data=True, url="https://www.acme.com/lotion")
    log = []
    res, rep, cat = bp.analyze(p, demo_profiles()["both"], log)
    r = bp.finish(p, demo_profiles()["both"], "both", res, rep, cat, log)
    assert "may differ" in r.explanation.headline

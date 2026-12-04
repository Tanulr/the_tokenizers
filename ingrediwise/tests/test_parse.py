from ingrediwise.tools.parse import item_variants, parse_ingredients, split_top_level


def test_split_keeps_parentheses_with_parent():
    assert split_top_level("Water, Milk chocolate (sugar, cocoa butter, milk), Salt") == [
        "Water", "Milk chocolate (sugar, cocoa butter, milk)", "Salt"]


def test_split_does_not_break_chemical_names_or_no_dot():
    assert split_top_level("1,2-Hexanediol, Red No. 40, Glycerin") == ["1,2-Hexanediol", "Red No. 40", "Glycerin"]


def test_percentages_and_asterisks_stripped():
    assert split_top_level("Sugar 30%, Hazelnuts (13%), Cocoa*") == ["Sugar", "Hazelnuts", "Cocoa"]


def test_traces_extracted():
    items, traces = parse_ingredients("Ingredients: Oats, honey. May contain almonds and cashews.")
    assert items == ["Oats", "honey"]
    assert traces == ["almonds", "cashews"]


def test_facility_statement_is_a_trace():
    items, traces = parse_ingredients("Rice, salt. Made in a facility that also processes tree nuts.")
    assert items == ["Rice", "salt"] and traces == ["tree nuts"]


def test_contains_statement_is_not_downgraded_to_trace():
    items, traces = parse_ingredients("Sugar, flavor. Contains: almonds.")
    assert "almonds (Contains statement)" in items and traces == []


def test_contains_statement_not_duplicated():
    items, _ = parse_ingredients("Sugar, hazelnuts. Contains: hazelnuts.")
    assert items == ["Sugar", "hazelnuts"]


def test_variants():
    v = item_variants("Prunus Amygdalus Dulcis (Sweet Almond) Oil")
    assert "Prunus Amygdalus Dulcis Oil" in v and "Sweet Almond" in v

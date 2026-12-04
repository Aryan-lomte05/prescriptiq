"""
Safety regression tests for the medicine resolver and Jan Aushadhi equivalence.

These encode real failures of the previous resolver (Crocin -> an antibiotic syrup,
Telma H -> an antacid, combination drugs matched on one ingredient, tablet matched
to injection). Requires data/drugs.db: python scripts/build_drug_db.py
"""
import pytest

from lib import drugdb
from lib.druglex import canon_salt, composition_key, strength_key


def resolve(name):
    return drugdb.resolve(name)


def generic_for(r):
    return drugdb.find_generic(r["composition_key"], r.get("form"), r.get("release"))


# --- normalization ---------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ("Amoxycillin Trihydrate", "amoxicillin"),
    ("Potassium Clavulanate", "clavulanic acid"),
    ("Potassium Chloride", "potassium chloride"),
    ("Calcium Carbonate", "calcium carbonate"),
    ("Levothyroxine Sodium", "levothyroxine"),
    ("Olmesartan Medoxomil", "olmesartan"),
    ("Betamethasone Valerate", "betamethasone valerate"),
    ("S(-)Amlodipine", "s-amlodipine"),
    ("S- Amlodipine", "s-amlodipine"),
    ("Ambroxol (30mg/5ml)", "ambroxol"),
])
def test_canon_salt(raw, expected):
    assert canon_salt(raw) == expected


def test_enantiomer_is_not_racemate():
    assert canon_salt("S-Amlodipine") != canon_salt("Amlodipine")


@pytest.mark.parametrize("raw,expected", [
    ("500 mg", "500mg"), ("1g", "1000mg"), ("75mcg", "0.075mg"),
    ("30mg/5ml", "6mg/ml"), ("1% w/w", "1%"), ("625", "625mg"),
])
def test_strength_key(raw, expected):
    assert strength_key(raw) == expected


def test_composition_key_order_independent():
    a = composition_key([("Amoxycillin", "500mg"), ("Clavulanic Acid", "125mg")])
    b = composition_key([("Potassium Clavulanate", "125 mg"), ("Amoxicillin", "500 mg")])
    assert a == b


# --- brand resolution: right medicine, never a confident wrong one ----------
@pytest.mark.parametrize("name,must_contain", [
    ("Augmentin 625 Duo", ["amoxicillin@500mg", "clavulanic acid@125mg"]),
    ("Dolo 650", ["paracetamol@650mg"]),
    ("Azithral 500", ["azithromycin@500mg"]),
    ("Thyronorm 50mcg", ["levothyroxine@0.05mg"]),
    ("Telma H 40", ["telmisartan@40mg", "hydrochlorothiazide@12.5mg"]),
    ("Glycomet GP 1", ["glimepiride@1mg", "metformin@500mg"]),
    ("Pan 40", ["pantoprazole@40mg"]),
])
def test_brand_resolves_to_correct_composition(name, must_contain):
    r = resolve(name)
    assert r["kind"] == "brand", r
    for part in must_contain:
        assert part in r["composition_key"], (name, r["composition_key"])


def test_crocin_is_paracetamol_never_an_antibiotic():
    r = resolve("Crocin")
    assert "paracetamol" in r["composition_key"]
    assert "ofloxacin" not in r["composition_key"]
    # several Crocin products exist -> must ask the patient
    assert r["needs_confirmation"] is True


def test_calpol_is_not_silently_tramadol():
    r = resolve("Calpol")
    assert "tramadol" not in r["composition_key"] or r["needs_confirmation"]


def test_ocr_split_word_rejoined():
    r = resolve("CR Ocien")
    assert "paracetamol" in r["composition_key"]
    assert r["needs_confirmation"] is True


def test_typo_needs_confirmation():
    r = resolve("Augmentn 625")
    assert "amoxicillin@500mg" in r["composition_key"]
    assert r["needs_confirmation"] is True
    assert r["confidence"] != "high"


@pytest.mark.parametrize("name", ["xyzqq brand", "Shelcal 500", "q"])
def test_unknown_is_unmatched_not_guessed(name):
    r = resolve(name)
    assert r["kind"] == "unmatched"
    assert r["match"] is None


def test_brand_beats_fuzzy_salt():
    # Cetzine is a cetirizine brand; must not be treated as a misspelt salt
    r = resolve("Cetzine")
    assert r["kind"] == "brand"
    assert "cetirizine" in r["composition_key"]


@pytest.mark.parametrize("name,key", [
    ("Paracetamol 500mg", "paracetamol@500mg"),
    ("Amlodipine 5", "amlodipine@5mg"),
    ("Tab Metformin 500", "metformin@500mg"),
])
def test_generic_names(name, key):
    r = resolve(name)
    assert r["kind"] == "generic"
    assert r["composition_key"] == key


# --- Jan Aushadhi equivalence ------------------------------------------------
def test_combination_requires_all_ingredients():
    r = resolve("Glycomet GP 1")
    g = generic_for(r)
    if g["status"] == "exact":
        ja_salts = {c[0] for c in g["product"]["components"]}
        assert ja_salts == {"glimepiride", "metformin"}


def test_augmentin_tablet_maps_to_tablet_not_injection():
    r = resolve("Augmentin 625 Duo")
    g = generic_for(r)
    assert g["status"] == "exact"
    assert g["product"]["form"] == "solid"
    assert "Injection" not in g["product"]["name"]


def test_enteric_coating_does_not_block_equivalence():
    r = resolve("Pan 40")
    r = {**r, "composition_key": "pantoprazole@40mg", "form": "solid"}
    assert generic_for(r)["status"] == "exact"


def test_extended_release_must_match():
    r = resolve("Metformin 500 SR")
    g = generic_for(r)
    if g["status"] == "exact":
        assert g["product"]["release"] == "extended"


def test_price_comparison_is_per_unit():
    r = resolve("Augmentin 625 Duo")
    g = generic_for(r)
    cmp_ = drugdb.compare_prices(r["match"], g["product"])
    assert cmp_ is not None and cmp_["unit"] == "unit"
    # brand pack is 10 tablets, JA pack is 6 — per-strip comparison would be wrong
    assert cmp_["brand_per_unit"] == pytest.approx(r["match"]["mrp"] / r["match"]["pack_qty"], abs=0.01)


def test_price_pending_not_shown_as_zero():
    row = drugdb._conn().execute("SELECT * FROM ja WHERE mrp IS NULL LIMIT 1").fetchone()
    view = drugdb._ja_view(row)
    assert view["price_pending"] is True and view["price_per_unit"] is None


def test_truncated_compositions_are_flagged():
    # Source data keeps only 2 ingredients; Zerodol-SP really has 3.
    r = resolve("Zerodol SP")
    assert r["match"]["composition_status"] != "complete"
    r = resolve("Acenac SP 100mg/325mg/15mg")
    assert r["match"]["composition_status"] == "truncated"


def test_single_ingredient_is_complete():
    assert resolve("Dolo 650")["match"]["composition_status"] == "complete"

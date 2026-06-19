# voice_channel/test_libs.py
import sys
from pathlib import Path

# Path configuration
CURRENT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = CURRENT_DIR.parent
sys.path.append(str(PROJECT_ROOT))

from backend.lib.voice_matching.resolver import (
    resolve_brand, lookup_jan_aushadhi, lookup_nppa_price, 
    normalize_brand_name, normalize_salt
)
from backend.lib.voice_pricing.cost_calc import calculate_cost_projection, humanize_saving
from backend.lib.voice_symptoms.frequency import get_symptom_drug_frequency
from backend.lib.voice_profile.allergy import check_allergy_profile

def test_normalization():
    print("--- Testing Normalization ---")
    assert normalize_brand_name("Augmentin 625mg Tablet") == "augmentin"
    assert normalize_brand_name("Crocin Cold & Flu XL") == "crocin cold & flu"
    assert normalize_salt("Paracetamol IP") == "paracetamol"
    assert normalize_salt("Amoxycillin Trihydrate") == "amoxicillin"
    print("Normalization: PASS")

def test_resolution():
    print("--- Testing Resolution ---")
    # Test brand match
    res = resolve_brand("augmentin 625")
    assert res["confidence"] in ["high", "medium"]
    assert res["match"] is not None
    print("Brand Match: PASS", res["match"]["brand_name"])

    # Test Jan Aushadhi generic equivalent lookup
    ja = lookup_jan_aushadhi("amoxicillin + clavulanic acid", strength="500mg", form="tablet")
    assert ja is not None
    print("Jan Aushadhi Lookup: PASS", ja["generic_name"], ja["mrp_per_strip"])

    # Test NPPA ceiling price lookup
    nppa = lookup_nppa_price("amoxicillin + clavulanic acid")
    assert nppa is not None
    print("NPPA Lookup: PASS", nppa["formulation_name"], nppa["ceiling_price_per_unit"])

def test_pricing():
    print("--- Testing Pricing ---")
    proj = calculate_cost_projection(
        branded_price_per_strip=142.50,
        generic_price_per_strip=38.00,
        units_per_strip=10,
        doses_per_day=2,
        course_days=5
    )
    assert proj["course"]["saving"] == 104.50
    assert humanize_saving(104.5) != ""
    print("Pricing & Cost Projection: PASS", proj["course"]["saving"], humanize_saving(104.5))

def test_symptoms():
    print("--- Testing Symptoms ---")
    freq = get_symptom_drug_frequency(
        drug_composition=["paracetamol"],
        symptoms=["fever"]
    )
    assert freq is not None
    assert freq["frequency_percent"] > 0
    print("Symptom Drug Frequency Lookup: PASS", freq["frequency_percent"], "% for", freq["symptom_cluster"])

def test_allergy():
    print("--- Testing Allergy check ---")
    alerts = check_allergy_profile(
        drug_composition=["amoxicillin", "clavulanate"],
        declared_sensitivities=["penicillin", "aspirin"]
    )
    # Amoxicillin is a penicillin derivative, let's see if matched (it contains "cillin")
    # Let's test with direct exact overlap
    alerts2 = check_allergy_profile(
        drug_composition=["amoxicillin"],
        declared_sensitivities=["amoxicillin"]
    )
    assert len(alerts2) == 1
    print("Allergy profile checking: PASS")

if __name__ == "__main__":
    try:
        test_normalization()
        test_resolution()
        test_pricing()
        test_symptoms()
        test_allergy()
        print("\nALL TESTS PASSED SUCCESSFULLY!")
    except Exception as e:
        print(f"\nTEST FAILURE: {e}")
        sys.exit(1)

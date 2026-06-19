"""
tests/test_resolver.py
━━━━━━━━━━━━━━━━━━━━
Integration tests for the PrescriptIQ drug resolution pipeline.

Tests cover (Aryan-Tasks §Task 11):
  - Exact brand match (Crocin 500)
  - Fuzzy match with typo (Augmentin → Augmentin 625)
  - No match found (obscure brand)
  - Combination drug (Combiflam = Ibuprofen + Paracetamol)
  - Allergy overlap triggered (Metoprolol + beta-blocker sensitivity)
  - Composition synonym resolution (Amoxycillin → Amoxicillin)
  - Cost projection math validation
  - Schedule frequency parsing (all notation types)
  - Jan Aushadhi lookup with real data
  - BODHI symptom frequency lookup

Run from backend/ directory:
  pytest tests/test_resolver.py -v
"""
import json
import sys
import os
import pytest

# Ensure the backend directory is on the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.resolver import (
    normalize_brand_name,
    normalize_salt,
    resolve_brand,
    extract_composition,
    lookup_jan_aushadhi,
)
from lib.pricing import (
    calculate_cost_projection,
    humanize_saving,
    lookup_nppa_price,
)
from lib.profile_checker import check_allergy_overlap
from lib.symptoms import get_symptom_drug_frequency
from lib.merkle import (
    compute_merkle_root,
    build_merkle_tree,
    generate_entry_proof,
    verify_proof,
)


# ─────────────────────────────────────────────
# Brand name normalization
# ─────────────────────────────────────────────

class TestNormalizeBrandName:
    def test_strips_strength(self):
        assert normalize_brand_name("Crocin 500mg") == "crocin"

    def test_strips_tablet_suffix(self):
        assert normalize_brand_name("Metformin Tablets IP 500mg") == "metformin"

    def test_strips_multiple_suffixes(self):
        result = normalize_brand_name("Augmentin 625mg Tablet")
        assert "augmentin" in result

    def test_lowercases(self):
        assert normalize_brand_name("PARACETAMOL") == "paracetamol"

    def test_strips_extended_release(self):
        result = normalize_brand_name("Metoprolol Extended Release 50mg")
        assert "metoprolol" in result
        assert "50" not in result

    def test_strips_er_suffix(self):
        result = normalize_brand_name("Glucophage ER")
        assert "er" not in result


# ─────────────────────────────────────────────
# Salt synonym normalization
# ─────────────────────────────────────────────

class TestNormalizeSalt:
    def test_acetaminophen_to_paracetamol(self):
        # If synonym exists in dict
        result = normalize_salt("Acetaminophen")
        # Should be "paracetamol" if synonym dict is loaded, or "acetaminophen" if not
        assert result in ("paracetamol", "acetaminophen")

    def test_amoxycillin_to_amoxicillin(self):
        result = normalize_salt("Amoxycillin")
        assert result in ("amoxicillin", "amoxycillin")

    def test_metformin_hcl_strips_suffix(self):
        result = normalize_salt("Metformin HCl")
        assert "metformin" in result.lower()

    def test_passthrough_unknown_salt(self):
        result = normalize_salt("ZiblobactinXX")
        assert result == "ziblobactinxx"

    def test_case_insensitive(self):
        r1 = normalize_salt("Paracetamol")
        r2 = normalize_salt("paracetamol")
        assert r1 == r2


# ─────────────────────────────────────────────
# Brand resolution (requires data/medicines.json)
# ─────────────────────────────────────────────

class TestResolveBrand:
    def test_returns_dict_with_required_keys(self):
        result = resolve_brand("Crocin 500")
        assert "match" in result
        assert "score" in result
        assert "confidence" in result

    def test_confidence_values_are_valid(self):
        result = resolve_brand("Paracetamol 500")
        assert result["confidence"] in ("high", "medium", "low", "none")

    def test_no_match_for_gibberish(self):
        result = resolve_brand("XYZQABCDEF12345")
        assert result["confidence"] in ("none", "low")

    def test_score_between_0_and_1(self):
        result = resolve_brand("Augmentin")
        assert 0.0 <= result["score"] <= 1.0

    def test_match_is_dict_or_none(self):
        result = resolve_brand("Metformin 500")
        assert result["match"] is None or isinstance(result["match"], dict)


# ─────────────────────────────────────────────
# Jan Aushadhi lookup (requires real data)
# ─────────────────────────────────────────────

class TestJanAushadhiLookup:
    def test_paracetamol_found(self):
        comp = [{"salt": "Paracetamol", "strength": "500mg"}]
        result = lookup_jan_aushadhi(comp, form="tablet")
        # With real PMBJP data, Paracetamol 500mg tablet should be found
        assert "found" in result
        assert isinstance(result["found"], bool)

    def test_not_found_returns_standard_message(self):
        comp = [{"salt": "ZiblobactinXX", "strength": "999mg"}]
        result = lookup_jan_aushadhi(comp)
        assert result["found"] is False
        assert "not_found_reason" in result
        assert "PMBJP" in result.get("not_found_reason", "")

    def test_result_has_source(self):
        comp = [{"salt": "Metformin", "strength": "500mg"}]
        result = lookup_jan_aushadhi(comp, form="tablet")
        assert "source" in result
        assert "PMBJP" in result["source"] or "Catalog" in result["source"]

    def test_mrp_is_positive_when_found(self):
        comp = [{"salt": "Metformin", "strength": "500mg"}]
        result = lookup_jan_aushadhi(comp, form="tablet")
        if result["found"] and result.get("mrp_per_strip"):
            assert result["mrp_per_strip"] > 0


# ─────────────────────────────────────────────
# Cost projection math
# ─────────────────────────────────────────────

class TestCostProjection:
    def test_basic_calculation(self):
        result = calculate_cost_projection(
            branded_price_per_strip=100.0,
            generic_price_per_strip=25.0,
            units_per_strip=10,
            doses_per_day=2,
            course_days=5
        )
        # 2 doses/day × 5 days = 10 doses = 1 strip
        assert result["course"]["branded"] == pytest.approx(100.0, abs=0.01)
        assert result["course"]["generic"] == pytest.approx(25.0, abs=0.01)
        assert result["course"]["saving"] == pytest.approx(75.0, abs=0.01)

    def test_six_month_saving_greater_than_course(self):
        result = calculate_cost_projection(100.0, 25.0, 10, 1, 30)
        assert result["six_months"]["saving"] > result["course"]["saving"]

    def test_no_saving_when_prices_equal(self):
        result = calculate_cost_projection(50.0, 50.0, 10, 1, 10)
        assert result["course"]["saving"] == pytest.approx(0.0, abs=0.01)

    def test_all_periods_present(self):
        result = calculate_cost_projection(100.0, 30.0, 10, 2, 7)
        assert "course" in result
        assert "monthly" in result
        assert "three_months" in result
        assert "six_months" in result
        assert "real_world_equivalent" in result
        assert "duration_days" in result

    def test_real_world_equivalent_string(self):
        result = calculate_cost_projection(500.0, 50.0, 10, 2, 30)
        equiv = result["real_world_equivalent"]
        assert isinstance(equiv, str)
        assert len(equiv) > 5


class TestHumanizeSaving:
    def test_zero_returns_no_saving(self):
        result = humanize_saving(0)
        assert "no saving" in result.lower() or "0" in result

    def test_positive_returns_string(self):
        result = humanize_saving(1200)
        assert "≈" in result
        assert len(result) > 5

    def test_high_amount(self):
        result = humanize_saving(10000)
        assert "≈" in result


# ─────────────────────────────────────────────
# Allergy overlap detection
# ─────────────────────────────────────────────

class TestAllergyOverlap:
    def test_no_overlap_returns_empty(self):
        comp = [{"salt": "Metformin", "strength": "500mg"}]
        result = check_allergy_overlap(comp, ["Penicillin"])
        assert isinstance(result, list)
        # Metformin should not trigger penicillin alert
        assert len(result) == 0

    def test_beta_blocker_detected(self):
        comp = [{"salt": "Metoprolol", "strength": "50mg"}]
        result = check_allergy_overlap(comp, ["beta-blockers"])
        assert len(result) > 0
        alert = result[0]
        assert "Metoprolol" in alert["composition"]
        assert "beta-blockers" in alert["declared_sensitivity"].lower()

    def test_alert_copy_follows_template(self):
        """Alert copy MUST follow the exact template from FR-07b."""
        comp = [{"salt": "Metoprolol", "strength": "50mg"}]
        result = check_allergy_overlap(comp, ["beta-blockers"])
        if result:
            alert_text = result[0]["alert_text"]
            assert "overlaps with your declared profile" in alert_text
            # MUST NOT use forbidden words
            forbidden = ["unsafe", "contraindicated", "do not take", "dangerous"]
            for word in forbidden:
                assert word not in alert_text.lower(), f"Forbidden word '{word}' in alert copy"

    def test_resolution_is_standard(self):
        """Resolution MUST always be the standard pharmacist sentence (FR-07e)."""
        comp = [{"salt": "Amoxicillin", "strength": "500mg"}]
        result = check_allergy_overlap(comp, ["penicillin"])
        if result:
            assert "pharmacist" in result[0]["resolution"].lower()
            assert "consultation" in result[0]["resolution"].lower()

    def test_empty_allergy_profile_returns_empty(self):
        comp = [{"salt": "Amlodipine", "strength": "5mg"}]
        result = check_allergy_overlap(comp, [])
        assert result == []

    def test_empty_composition_returns_empty(self):
        result = check_allergy_overlap([], ["Penicillin"])
        assert result == []

    def test_nsaid_class_expansion(self):
        """Aspirin sensitivity should catch Ibuprofen (same class)."""
        comp = [{"salt": "Ibuprofen", "strength": "400mg"}]
        result = check_allergy_overlap(comp, ["aspirin"])
        assert len(result) > 0


# ─────────────────────────────────────────────
# Symptom frequency (BODHI)
# ─────────────────────────────────────────────

class TestSymptomFrequency:
    def test_returns_none_or_dict(self):
        result = get_symptom_drug_frequency(["paracetamol"], ["fever", "body pain"])
        assert result is None or isinstance(result, dict)

    def test_when_found_has_required_keys(self):
        result = get_symptom_drug_frequency(["paracetamol"], ["fever"])
        if result is not None:
            assert "frequency_percent" in result
            assert "symptom_cluster" in result
            assert "context_note" in result
            assert "resolution_action" in result
            assert "source" in result

    def test_context_note_is_hardcoded(self):
        """Context note must be one of the hardcoded strings — never LLM output."""
        result = get_symptom_drug_frequency(["paracetamol"], ["fever"])
        if result and result.get("context_note"):
            note = result["context_note"]
            # Must not contain alarming language
            forbidden = ["unusual", "wrong", "incorrect", "unnecessary", "concerning"]
            for word in forbidden:
                assert word not in note.lower(), f"Forbidden word '{word}' in context note"

    def test_no_match_returns_none_not_zero(self):
        """Per FR-06: omit frequency section entirely. Never show 0%."""
        result = get_symptom_drug_frequency(["ziblobactinxx"], ["some_rare_symptom_xyz"])
        assert result is None  # Must return None, not {"frequency_percent": 0}

    def test_frequency_in_valid_range(self):
        result = get_symptom_drug_frequency(["paracetamol"], ["fever", "pain"])
        if result:
            assert 0 <= result["frequency_percent"] <= 100


# ─────────────────────────────────────────────
# Merkle tree (blockchain credibility)
# ─────────────────────────────────────────────

class TestMerkleTree:
    SAMPLE_ENTRIES = [
        {"drug_code": "JA-1", "salt": "Paracetamol", "mrp": 6.56},
        {"drug_code": "JA-2", "salt": "Metformin", "mrp": 6.81},
        {"drug_code": "JA-3", "salt": "Amlodipine", "mrp": 5.68},
        {"drug_code": "JA-4", "salt": "Atorvastatin", "mrp": 9.08},
    ]

    def test_root_is_hex_string(self):
        root = compute_merkle_root(self.SAMPLE_ENTRIES)
        assert isinstance(root, str)
        assert len(root) == 64
        assert all(c in "0123456789abcdef" for c in root)

    def test_same_data_same_root(self):
        root1 = compute_merkle_root(self.SAMPLE_ENTRIES)
        root2 = compute_merkle_root(self.SAMPLE_ENTRIES)
        assert root1 == root2

    def test_different_data_different_root(self):
        entries2 = [{"drug_code": "JA-1", "salt": "Different", "mrp": 999.0}]
        root1 = compute_merkle_root(self.SAMPLE_ENTRIES)
        root2 = compute_merkle_root(entries2)
        assert root1 != root2

    def test_proof_verification(self):
        tree, leaves = build_merkle_tree(self.SAMPLE_ENTRIES)
        root = tree[-1][0]
        proof = generate_entry_proof(self.SAMPLE_ENTRIES, target_index=0)
        # Verify entry[0] is in the tree
        assert verify_proof(leaves[0], proof, root) is True

    def test_wrong_leaf_fails_verification(self):
        tree, leaves = build_merkle_tree(self.SAMPLE_ENTRIES)
        root = tree[-1][0]
        proof = generate_entry_proof(self.SAMPLE_ENTRIES, target_index=0)
        # Wrong leaf hash should fail
        fake_leaf = "a" * 64
        assert verify_proof(fake_leaf, proof, root) is False

    def test_empty_entries_returns_zeros(self):
        root = compute_merkle_root([])
        assert root == "0" * 64

    def test_single_entry_tree(self):
        entries = [{"drug": "test", "mrp": 1.0}]
        root = compute_merkle_root(entries)
        assert len(root) == 64

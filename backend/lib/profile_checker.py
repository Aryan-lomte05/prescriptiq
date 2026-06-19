# lib/profile_checker.py
"""
Allergy / Sensitivity Overlap Detection.

Checks each medicine's composition against the patient's declared sensitivity profile.

CRITICAL COMPLIANCE (Requirements.md FR-07, CLAUDE.md §Legal Constraints):
  - Alert copy: "Contains [composition] which overlaps with your declared profile for [sensitivity]"
  - NEVER uses: "unsafe", "contraindicated", "do not take", "dangerous", "harmful"
  - Resolution ALWAYS: "Mention this to your pharmacist or at your next consultation."
  - Patient data is PASSED PER-REQUEST — never stored server-side (FR-07d)
  - Allergy data is patient-declared ONLY — never auto-inferred from prescription history
"""
import logging
from typing import Optional
from rapidfuzz import fuzz

logger = logging.getLogger("prescriptiq.profile_checker")

# ---------------------------------------------------------------------------
# Sensitivity synonym groups
# Enables "Aspirin" declared sensitivity to catch "Ibuprofen" (both NSAIDs)
# Maps a declared sensitivity keyword → list of composition strings it overlaps with
# ---------------------------------------------------------------------------
SENSITIVITY_CLASSES = {
    # NSAIDs
    "aspirin": ["aspirin", "ibuprofen", "diclofenac", "naproxen", "aceclofenac",
                "mefenamic acid", "piroxicam", "ketorolac", "indomethacin"],
    "nsaids": ["ibuprofen", "diclofenac", "naproxen", "aceclofenac", "aspirin",
               "mefenamic acid", "piroxicam", "ketorolac", "celecoxib"],
    "ibuprofen": ["ibuprofen"],

    # Beta-blockers
    "beta-blockers": ["metoprolol", "atenolol", "propranolol", "bisoprolol",
                      "carvedilol", "nebivolol", "labetalol"],
    "beta blockers": ["metoprolol", "atenolol", "propranolol", "bisoprolol",
                      "carvedilol", "nebivolol", "labetalol"],

    # Penicillins / Beta-lactams
    "penicillin": ["amoxicillin", "ampicillin", "flucloxacillin", "cloxacillin",
                   "piperacillin", "clavulanic acid", "tazobactam"],
    "penicillins": ["amoxicillin", "ampicillin", "flucloxacillin", "cloxacillin",
                    "piperacillin", "clavulanic acid"],
    "amoxicillin": ["amoxicillin", "clavulanic acid"],

    # Cephalosporins
    "cephalosporins": ["cephalexin", "cefuroxime", "ceftriaxone", "cefixime",
                       "cefpodoxime", "cefadroxil", "cetirizine"],

    # Sulfa drugs
    "sulfa drugs": ["sulfamethoxazole", "trimethoprim", "co-trimoxazole",
                    "sulfadiazine", "dapsone"],
    "sulfonamides": ["sulfamethoxazole", "trimethoprim", "co-trimoxazole"],

    # ACE inhibitors
    "ace inhibitors": ["enalapril", "lisinopril", "ramipril", "captopril",
                       "perindopril", "trandolapril"],

    # Statins
    "statins": ["atorvastatin", "rosuvastatin", "simvastatin", "pravastatin",
                "lovastatin", "pitavastatin"],

    # Fluoroquinolones
    "fluoroquinolones": ["ciprofloxacin", "levofloxacin", "moxifloxacin",
                         "norfloxacin", "ofloxacin", "gatifloxacin"],

    # Tetracyclines
    "tetracyclines": ["doxycycline", "minocycline", "tetracycline", "oxytetracycline"],

    # Codeine / Opioids
    "codeine": ["codeine", "tramadol", "tapentadol", "morphine"],
    "opioids": ["codeine", "tramadol", "tapentadol", "morphine", "fentanyl"],

    # Iodine
    "iodine": ["povidone-iodine", "iodine"],
    "iodine/contrast dye": ["povidone-iodine", "iodine", "iopamidol", "iohexol"],

    # Latex (not a drug composition — skip in composition check)
    "latex": [],
}


def _normalize_sensitivity(raw: str) -> str:
    """Lowercase and strip a declared sensitivity for matching."""
    return raw.lower().strip()


def _get_overlapping_salts(declared_sensitivity: str, composition_salts: list[str]) -> list[str]:
    """
    Returns the list of composition salts that overlap with the declared sensitivity.

    Algorithm:
    1. Check if the sensitivity is a known drug class → expand to class members
    2. Fuzzy-match each expanded class member against each composition salt
    3. Also direct-match: declared sensitivity string vs. composition salts

    Returns list of composition salt names that trigger the alert.
    """
    norm_sensitivity = _normalize_sensitivity(declared_sensitivity)
    overlapping = []

    # Expand through known classes
    expansion = SENSITIVITY_CLASSES.get(norm_sensitivity, [])
    # Also try partial matches in class keys
    if not expansion:
        for class_key, class_salts in SENSITIVITY_CLASSES.items():
            if (norm_sensitivity in class_key or class_key in norm_sensitivity or
                    fuzz.partial_ratio(norm_sensitivity, class_key) >= 80):
                expansion = class_salts
                break

    # If still no expansion, treat as direct salt name
    if not expansion:
        expansion = [norm_sensitivity]

    for comp_salt in composition_salts:
        comp_lower = comp_salt.lower().strip()
        # Direct match against declared sensitivity
        if (norm_sensitivity in comp_lower or
                comp_lower in norm_sensitivity or
                fuzz.partial_ratio(norm_sensitivity, comp_lower) >= 85):
            if comp_salt not in overlapping:
                overlapping.append(comp_salt)
            continue
        # Class expansion match
        for expanded_salt in expansion:
            if (expanded_salt in comp_lower or
                    comp_lower in expanded_salt or
                    fuzz.partial_ratio(expanded_salt, comp_lower) >= 85):
                if comp_salt not in overlapping:
                    overlapping.append(comp_salt)
                break

    return overlapping


def check_allergy_overlap(
    composition: list[dict],  # [{"salt": str, "strength": str}]
    allergy_profile: list[str],  # patient-declared sensitivities
) -> list[dict]:
    """
    Checks a medicine's composition against the patient's declared allergy profile.

    Per Requirements.md FR-07 + CLAUDE.md §Legal Constraints:
      - Alert copy follows exact template (hardcoded, never generated)
      - Resolution is always the same calm, non-clinical sentence
      - Never uses contraindication or safety language

    Args:
        composition: List of {salt, strength} dicts from the resolved medicine
        allergy_profile: Patient-declared sensitivities (passed per-request, never stored)

    Returns:
        List of alert dicts. Empty list if no overlap.
    """
    if not allergy_profile or not composition:
        return []

    composition_salts = [c.get("salt", "") for c in composition if c.get("salt")]
    alerts = []

    for declared in allergy_profile:
        if not declared or not declared.strip():
            continue

        overlapping_salts = _get_overlapping_salts(declared, composition_salts)

        for overlap_salt in overlapping_salts:
            # Exact copy per FR-07b — hardcoded, never LLM-generated
            alert_text = (
                f"Contains {overlap_salt} which overlaps with your declared profile "
                f"for {declared}."
            )

            alert = {
                "composition": overlap_salt,
                "declared_sensitivity": declared,
                "alert_text": alert_text,
                # Resolution per FR-07e — same sentence always, never clinical
                "resolution": "Mention this to your pharmacist or at your next consultation."
            }

            # Avoid duplicate alerts for the same salt+sensitivity pair
            already_added = any(
                a["composition"] == overlap_salt and a["declared_sensitivity"] == declared
                for a in alerts
            )
            if not already_added:
                alerts.append(alert)
                logger.info(
                    f"[Profile] Allergy alert: '{overlap_salt}' overlaps with declared '{declared}'"
                )

    return alerts

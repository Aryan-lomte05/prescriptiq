# lib/profile_checker.py
"""
Overlap between a medicine's ingredients and the patient's declared sensitivities.

  * The profile is declared by the patient, sent with one request, and never stored.
  * Returns data only. The app words it as "contains an ingredient overlapping with
    what you declared" and points to the pharmacist; it never says "unsafe".
  * A declared class ("penicillin", "NSAIDs") expands to its common members.
"""
from rapidfuzz import fuzz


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
                       "cefpodoxime", "cefadroxil"],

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


def check_allergy_overlap(composition: list[dict], allergy_profile: list[str]) -> list[dict]:
    """[{salt}] x declared sensitivities -> [{composition, declared_sensitivity}], de-duplicated."""
    if not allergy_profile or not composition:
        return []
    salts = [c.get("salt", "") for c in composition if c.get("salt")]
    alerts: list[dict] = []
    for declared in allergy_profile:
        if not declared or not declared.strip():
            continue
        for salt in _get_overlapping_salts(declared, salts):
            alert = {"composition": salt, "declared_sensitivity": declared.strip()}
            if alert not in alerts:
                alerts.append(alert)
    return alerts

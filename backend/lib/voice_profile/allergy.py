# backend/lib/profile/allergy.py
# ==============================================================================
# NOTE: This module was built as part of the PrescriptIQ Voice Intake Channel work.
# It serves as the single, shared implementation for allergy and sensitivity 
# check logic. Do not duplicate.
# ==============================================================================

def check_allergy_profile(drug_composition: list[str], declared_sensitivities: list[str]) -> list[dict]:
    """
    Check if any salt in drug_composition overlaps with declared sensitivities.
    Returns a list of dicts:
    [
      {
        "salt": str,
        "declared_sensitivity": str,
        "alert_text": str,
        "resolution": str
      }
    ]
    """
    alerts = []
    if not declared_sensitivities or not drug_composition:
        return alerts
        
    for salt in drug_composition:
        salt_clean = salt.lower().strip()
        for sensitivity in declared_sensitivities:
            sens_clean = sensitivity.lower().strip()
            if sens_clean in salt_clean:
                alerts.append({
                    "salt": salt,
                    "declared_sensitivity": sensitivity,
                    "alert_text": f"Contains {salt} which overlaps with your declared profile for {sensitivity}.",
                    "resolution": "Mention this to your pharmacist or at your next consultation."
                })
    return alerts

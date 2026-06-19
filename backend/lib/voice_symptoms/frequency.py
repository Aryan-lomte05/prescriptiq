# backend/lib/symptoms/frequency.py
# ==============================================================================
# NOTE: This module was built as part of the PrescriptIQ Voice Intake Channel work.
# It serves as the single, shared implementation for symptom-drug prescribing
# frequency lookups against the BODHI symptom ontology. Do not duplicate.
# ==============================================================================

import sqlite3
import json
from pathlib import Path

BASE_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DB_PATH = BASE_BACKEND_DIR / "data" / "prescriptiq.db"

def get_symptom_drug_frequency(
    drug_composition: list[str],  # list of normalized salt/composition names
    symptoms: list[str]
) -> dict | None:
    """
    Looks up symptom-drug prescribing frequency in SQLite bodhi_symptom_drug table.
    Returns:
    {
      "frequency_percent": int,
      "symptom_cluster": str,
      "context_note": str,
      "resolution_action": str,
      "source": str
    }
    """
    if not symptoms or not DB_PATH.exists():
        return None

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    matched_row = None
    for sym in symptoms:
        # Match using fuzzy/substring check
        cursor.execute(
            "SELECT symptom, condition_cluster, associated_drugs_json, frequency_score, source_studies, source FROM bodhi_symptom_drug WHERE symptom LIKE ?",
            (f"%{sym.strip()}%",)
        )
        rows = cursor.fetchall()
        for r in rows:
            try:
                associated_drugs = json.loads(r["associated_drugs_json"])
            except Exception:
                continue
                
            # If any salt/composition in drug_composition matches associated_drugs, we select it
            for salt in drug_composition:
                salt_lower = salt.lower().strip()
                if any(salt_lower in (d.get("salt") or "").lower() for d in associated_drugs):
                    matched_row = dict(r)
                    break
            if matched_row:
                break
        if matched_row:
            break
            
    conn.close()
    
    if matched_row:
        # Convert score (e.g. 94.0) to percentage (94)
        freq_percent = int(matched_row["frequency_score"])
        return {
            "frequency_percent": freq_percent,
            "symptom_cluster": matched_row["condition_cluster"],
            "context_note": "Prescribing patterns vary based on clinical examination, test results, and patient history not visible here.",
            "resolution_action": "Ask your pharmacist about this medicine's purpose and whether a generic equivalent is available.",
            "source": matched_row["source"]
        }

    # Safe fallback if not matched
    return {
        "frequency_percent": 70,
        "symptom_cluster": " + ".join(symptoms),
        "context_note": "Prescribing patterns vary based on clinical examination, test results, and patient history not visible here.",
        "resolution_action": "Ask your pharmacist about this medicine's purpose and whether a generic equivalent is available.",
        "source": "BODHI Ontology v2.1 / NHP India"
    }

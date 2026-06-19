# lib/symptoms.py
"""
BODHI Symptom-Drug Frequency Lookup.

Cross-references prescribed drugs against the BODHI ontology (eka.care, 2026)
and NHP India to surface how commonly this drug class appears in public case data
for the patient's stated symptom cluster.

CRITICAL COMPLIANCE RULES (Requirements.md FR-06, CLAUDE.md §Legal Constraints):
  - Frequency is presented as: "Documented in X out of 100 public cases for [cluster]"
  - NEVER use: "unusual", "wrong", "incorrect", "unnecessary", "concerning"
  - ALL context notes and resolution actions are HARDCODED STRINGS — never LLM-generated
  - If no match found: return None — the router OMITS the section entirely (never shows 0%)
  - The product does NOT infer diagnosis from symptoms — frequency is public data context only

Data source: BODHI Ontology v2.1 (eka.care open-source, 2026) + NHP India
"""
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Optional
from rapidfuzz import fuzz

logger = logging.getLogger("prescriptiq.symptoms")

DB_DIR = Path("data")

# ---------------------------------------------------------------------------
# Hardcoded context notes by frequency band (FR-06c, FR-06d, FR-06e)
# These are the ONLY strings that appear in the frequency section of any card.
# No LLM output is ever used for context_note or resolution_action.
# ---------------------------------------------------------------------------

def _get_context_note(frequency_percent: int) -> str:
    """Returns a hardcoded, non-alarming context note based on frequency band."""
    if frequency_percent >= 70:
        return (
            "This medicine is commonly documented in public case records for this symptom cluster. "
            "Prescribing patterns vary based on clinical examination, test results, and patient history "
            "not visible here."
        )
    elif frequency_percent >= 40:
        return (
            "This medicine appears in a portion of public case records for this symptom cluster. "
            "Prescribing decisions depend on individual clinical assessment and factors not captured here."
        )
    else:
        return (
            "This medicine appears less frequently in public case records for this symptom cluster. "
            "Prescribing decisions depend on individual clinical assessment and examination findings "
            "that are not available here."
        )


def _get_resolution_action(frequency_percent: int) -> str:
    """Returns a hardcoded, calm resolution action. Never alarming. (FR-06d)"""
    if frequency_percent >= 70:
        return (
            "Ask your pharmacist about this medicine's purpose and whether a Jan Aushadhi "
            "generic equivalent is available at your nearest Pradhan Mantri Bhartiya Janaushadhi Kendra."
        )
    elif frequency_percent >= 40:
        return (
            "Ask your pharmacist about this medicine's purpose and generic availability. "
            "You may also call the Jan Aushadhi helpline: 1800-180-8080 (toll-free)."
        )
    else:
        return (
            "Ask your pharmacist about this medicine. If you have questions, mention it "
            "at your next scheduled consultation with your doctor. "
            "Jan Aushadhi helpline: 1800-180-8080 (toll-free)."
        )


# ---------------------------------------------------------------------------
# Data loader
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _load_bodhi_db() -> list[dict]:
    """Loads and caches the BODHI symptom-drug ontology."""
    path = DB_DIR / "bodhi_symptom_drug.json"
    if not path.exists():
        logger.error(f"BODHI DB not found at {path}")
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    entries = data.get("bodhi_symptom_drug", data) if isinstance(data, dict) else data
    logger.info(f"[Symptoms] Loaded {len(entries)} BODHI entries")
    return entries


# ---------------------------------------------------------------------------
# Symptom cluster matching
# ---------------------------------------------------------------------------

def _find_best_symptom_cluster(symptoms: list[str], bodhi_db: list[dict]) -> Optional[dict]:
    """
    Finds the BODHI entry whose symptom/condition_cluster best matches the patient's symptoms.

    Strategy:
    1. Concatenate patient symptoms into a query string
    2. Fuzzy match against each BODHI entry's symptom + condition_cluster
    3. Return the best match if score ≥ 60

    Returns the matching BODHI entry dict, or None if no good match.
    """
    if not symptoms or not bodhi_db:
        return None

    query = " ".join(s.lower().strip() for s in symptoms)
    best_entry = None
    best_score = 0

    for entry in bodhi_db:
        symptom_field = (entry.get("symptom") or "").lower()
        cluster_field = (entry.get("condition_cluster") or "").lower()
        combined = f"{symptom_field} {cluster_field}"

        score = fuzz.token_set_ratio(query, combined)
        if score > best_score:
            best_score = score
            best_entry = entry

    if best_score >= 55:
        logger.info(f"[Symptoms] Cluster match: '{query}' → '{best_entry.get('condition_cluster')}' (score={best_score})")
        return best_entry

    logger.info(f"[Symptoms] No cluster match for symptoms: {symptoms} (best_score={best_score})")
    return None


def _find_drug_in_cluster(
    normalized_salts: list[str],
    bodhi_entry: dict
) -> Optional[int]:
    """
    Checks if any of the drug's normalized salts appear in the BODHI cluster's associated_drugs list.
    Returns the frequency_score (0–100) if found, or None if not.
    """
    associated = bodhi_entry.get("associated_drugs", [])
    if isinstance(associated, str):
        try:
            import json as _json
            associated = _json.loads(associated)
        except Exception:
            return None

    for drug_entry in associated:
        drug_name = (drug_entry.get("name") or drug_entry.get("drug") or drug_entry.get("salt") or "").lower()
        drug_class = (drug_entry.get("class") or drug_entry.get("category") or "").lower()

        if not drug_name and not drug_class:
            continue

        for salt in normalized_salts:
            salt_lower = salt.lower()
            if (salt_lower in drug_name or drug_name in salt_lower or
                    fuzz.partial_ratio(salt_lower, drug_name) >= 75 or
                    fuzz.partial_ratio(salt_lower, drug_class) >= 75):

                # Extract frequency score — could be 0–1 float or 0–100 int
                freq = drug_entry.get("frequency_score", drug_entry.get("frequency", 0)) or 0
                if isinstance(freq, float) and freq <= 1.0:
                    freq = int(freq * 100)
                return int(freq)

    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_symptom_drug_frequency(
    drug_composition: list[str],  # normalized salt names
    symptoms: list[str],
) -> Optional[dict]:
    """
    Returns frequency context for a drug in the context of stated symptoms.

    Per Requirements.md FR-06:
    - Returns None if no match → router omits the section (NEVER shows 0%)
    - Context note and resolution action are ALWAYS hardcoded strings
    - Source cited as BODHI Ontology v2.1 / NHP India

    Args:
        drug_composition: List of normalized salt names for this medicine
        symptoms: Patient-stated symptoms from voice/text intake

    Returns:
        {
            "frequency_percent": int,
            "symptom_cluster": str,
            "context_note": str,         ← hardcoded, non-alarming
            "resolution_action": str,    ← hardcoded, calm
            "source": str
        }
        or None if no match found
    """
    bodhi_db = _load_bodhi_db()
    if not bodhi_db:
        return None

    # Step 1: Find best symptom cluster
    cluster_entry = _find_best_symptom_cluster(symptoms, bodhi_db)
    if cluster_entry is None:
        return None

    # Step 2: Find drug in cluster
    freq_score = _find_drug_in_cluster(drug_composition, cluster_entry)
    if freq_score is None:
        return None

    # Clamp to 0–100
    freq_score = max(0, min(100, freq_score))

    cluster_name = cluster_entry.get("condition_cluster", " + ".join(symptoms))

    return {
        "frequency_percent": freq_score,
        "symptom_cluster": cluster_name,
        "context_note": _get_context_note(freq_score),
        "resolution_action": _get_resolution_action(freq_score),
        "source": "BODHI Ontology v2.1 / NHP India"
    }

# lib/icmr_lookup.py
"""
ICMR-NIN Dietary & Lifestyle Guideline Lookup Engine

Provides fuzzy matching of resolved active ingredient names against the
ICMR-NIN 2024 dietary guideline keyword index, returning class-level
co-prescription guidance to attach to the Transparency Card.

Design decisions:
  - Keyword reverse-index built once at module import (O(1) per lookup after init).
  - Fuzzy match uses process.extractOne with score_cutoff=80 — same style as
    diagnostics.py and rxnorm_client.py. No new rapidfuzz call style introduced.
  - extractOne returns None when nothing meets score_cutoff; guarded explicitly.
  - Deduplication by drug_class ensures one card per therapeutic category.
  - Never raises — all public functions catch exceptions and return empty lists.
"""
import os
import json
import logging
from functools import lru_cache
from rapidfuzz import fuzz, process

logger = logging.getLogger("prescriptiq.icmr_lookup")

_DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "icmr_nin_guidelines.json")


@lru_cache(maxsize=1)
def _load_guidelines() -> list[dict]:
    """Load and return all guideline records from JSON, cached after first load."""
    with open(_DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("guidelines", [])


@lru_cache(maxsize=1)
def _load_metadata() -> dict:
    """Load and return the metadata block from the guidelines JSON."""
    with open(_DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("_metadata", {})


@lru_cache(maxsize=1)
def _build_keyword_index() -> dict[str, dict]:
    """
    Build a reverse index: normalized_keyword → guideline_record.

    Called once at startup; subsequent calls return the cached result.
    Each keyword in the 'keywords' list of every guideline is mapped to
    its parent guideline dict.
    """
    guidelines = _load_guidelines()
    index: dict[str, dict] = {}
    for guideline in guidelines:
        for keyword in guideline.get("keywords", []):
            index[keyword.lower().strip()] = guideline
    logger.info(f"[ICMR] Built keyword index with {len(index)} entries across {len(guidelines)} drug classes.")
    return index


def get_guidelines_for_medicines(resolved_medicines: list[str]) -> list[dict]:
    """
    Given a list of resolved active ingredient / medicine names, return
    matching ICMR-NIN guideline records (deduplicated by drug_class).

    Args:
        resolved_medicines: list of ingredient or medicine name strings
            (e.g. ["metformin", "atorvastatin", "Levothyroxine 50mcg"]).

    Returns:
        List of matched guideline dicts, each augmented with:
          - 'matched_medicine': the input name that triggered this guideline.
        Returns an empty list if nothing matches or if any error occurs.

    Match strategy:
      1. Exact match against keyword index (normalized lowercase).
      2. Fuzzy match via rapidfuzz.process.extractOne (token_set_ratio, score_cutoff=80).
         extractOne returns None when no candidate meets the cutoff — guarded explicitly.
      3. Deduplicate by drug_class — one guideline card per therapeutic category.
    """
    if not resolved_medicines:
        return []

    try:
        keyword_index = _build_keyword_index()
        all_keywords = list(keyword_index.keys())
        seen_classes: set[str] = set()
        results: list[dict] = []

        for medicine_name in resolved_medicines:
            if not medicine_name or not str(medicine_name).strip():
                continue

            name_lower = str(medicine_name).lower().strip()

            # Step 1 — Exact match
            if name_lower in keyword_index:
                guideline = keyword_index[name_lower]
                drug_class = guideline["drug_class"]
                if drug_class not in seen_classes:
                    seen_classes.add(drug_class)
                    entry = dict(guideline)
                    entry["matched_medicine"] = medicine_name
                    results.append(entry)
                    logger.info(f"[ICMR] Exact match: '{medicine_name}' → {drug_class}")
                continue

            # Step 2 — Fuzzy match (same call style as diagnostics.py and rxnorm_client.py)
            result = process.extractOne(
                name_lower,
                all_keywords,
                scorer=fuzz.token_set_ratio,
                score_cutoff=80
            )

            # extractOne returns None when no candidate meets score_cutoff.
            # Must guard here — accessing result as a tuple without this check
            # causes AttributeError / TypeError on unrecognised names.
            if result is None:
                logger.debug(f"[ICMR] No match for: '{medicine_name}'")
                continue

            matched_keyword, score, _ = result
            guideline = keyword_index[matched_keyword]
            drug_class = guideline["drug_class"]

            if drug_class not in seen_classes:
                seen_classes.add(drug_class)
                entry = dict(guideline)
                entry["matched_medicine"] = medicine_name
                results.append(entry)
                logger.info(f"[ICMR] Fuzzy match: '{medicine_name}' → {drug_class} (score={score})")

        return results

    except Exception as exc:
        # Never raises — log and return empty so the caller can fail silently.
        logger.error(f"[ICMR] get_guidelines_for_medicines failed: {exc}", exc_info=True)
        return []

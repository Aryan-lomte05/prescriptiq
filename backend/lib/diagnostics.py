# lib/diagnostics.py
"""
CGHS Diagnostic Test Rate Lookup

Provides fuzzy matching of OCR-extracted diagnostic test names against the
official CGHS (Central Government Health Scheme) rate list for empanelled labs.

This is public government data — CGHS rate lists are published by
Ministry of Health and Family Welfare, Govt. of India.

Key design decisions:
  - Index built once at import time (O(1) per lookup)
  - Returns CGHS ceiling rate as the government benchmark
  - Clearly labels 'cghs_ceiling' so frontend cannot confuse it with retail
  - Uses alias list for common abbreviations (CBC, LFT, KFT, etc.)
  - Returns not_found_reason verbatim when no match — never hallucinates
"""
import os
import json
import logging
from functools import lru_cache
from rapidfuzz import fuzz, process

logger = logging.getLogger("prescriptiq.diagnostics")

_DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "cghs_diagnostics.json")


@lru_cache(maxsize=1)
def _load_cghs_db() -> list[dict]:
    """Load and return the CGHS diagnostic rate list, cached after first load."""
    with open(_DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("tests", [])


@lru_cache(maxsize=1)
def _load_metadata() -> dict:
    with open(_DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("_metadata", {})


def _build_alias_index(tests: list[dict]) -> dict[str, dict]:
    """Build a flat alias → test entry map for O(1) exact lookups."""
    index = {}
    for test in tests:
        # Index by primary name
        index[test["name"].lower().strip()] = test
        # Index by all aliases
        for alias in test.get("aliases", []):
            index[alias.lower().strip()] = test
    return index


def lookup_diagnostic_test(name: str) -> dict:
    """
    Lookup a diagnostic test name against the CGHS rate list.

    Strategy:
      1. Exact / alias match (O(1))
      2. Fuzzy match using RapidFuzz (threshold=70)

    Returns:
      {
        "found": bool,
        "code": str | None,
        "name": str,             # canonical CGHS test name
        "cghs_ceiling_rate": float | None,    # govt ceiling rate
        "unit": str | None,      # "per test" | "per panel" | etc.
        "category": str | None,  # "Haematology" | "Biochemistry" | etc.
        "match_score": float,
        "source": "CGHS Rate List 2023-24",
        "source_url": str,
        "not_found_reason": str | None
      }
    """
    tests = _load_cghs_db()
    meta = _load_metadata()
    source_str = f"CGHS Rate List {meta.get('version', '2023-24')}"
    source_url = meta.get("url", "https://cghs.gov.in")

    if not name or not name.strip():
        return {
            "found": False,
            "code": None,
            "name": name,
            "cghs_ceiling_rate": None,
            "unit": None,
            "category": None,
            "match_score": 0.0,
            "source": source_str,
            "source_url": source_url,
            "not_found_reason": "No test name provided."
        }

    name_lower = name.lower().strip()
    alias_index = _build_alias_index(tuple(tests))

    # Step 1 — Exact alias match
    if name_lower in alias_index:
        test = alias_index[name_lower]
        logger.info(f"[Diagnostics] Exact alias match: '{name}' → {test['name']}")
        return {
            "found": True,
            "code": test["code"],
            "name": test["name"],
            "cghs_ceiling_rate": test.get("cghs_rate"),
            "unit": test.get("unit"),
            "category": test.get("category"),
            "match_score": 1.0,
            "source": source_str,
            "source_url": source_url,
            "not_found_reason": None
        }

    # Step 2 — Fuzzy match over all aliases
    all_aliases = list(alias_index.keys())
    result = process.extractOne(
        name_lower,
        all_aliases,
        scorer=fuzz.token_set_ratio,
        score_cutoff=70
    )

    if result:
        matched_alias, score, _ = result
        test = alias_index[matched_alias]
        logger.info(f"[Diagnostics] Fuzzy match: '{name}' → {test['name']} (score={score})")
        return {
            "found": True,
            "code": test["code"],
            "name": test["name"],
            "cghs_ceiling_rate": test.get("cghs_rate"),
            "unit": test.get("unit"),
            "category": test.get("category"),
            "match_score": round(score / 100, 3),
            "source": source_str,
            "source_url": source_url,
            "not_found_reason": None
        }

    logger.info(f"[Diagnostics] No match found for: '{name}'")
    return {
        "found": False,
        "code": None,
        "name": name,
        "cghs_ceiling_rate": None,
        "unit": None,
        "category": None,
        "match_score": 0.0,
        "source": source_str,
        "source_url": source_url,
        "not_found_reason": "Not found in CGHS rate list. Government ceiling not available for this test."
    }


def lookup_multiple_tests(test_names: list[str]) -> list[dict]:
    """Batch lookup for multiple diagnostic test names."""
    return [lookup_diagnostic_test(name) for name in test_names]

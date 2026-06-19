# backend/lib/matching/resolver.py
# ==============================================================================
# NOTE: This module was built as part of the PrescriptIQ Voice Intake Channel work.
# It serves as the single, shared implementation for brand-to-composition resolution,
# Jan Aushadhi generic equivalent lookups, and NPPA ceiling price lookups.
# Do not duplicate or rewrite this matching logic elsewhere in the codebase.
# ==============================================================================

import sqlite3
import json
import re
from rapidfuzz import process, fuzz
from pathlib import Path

# Paths resolved relative to this file to work reliably across uvicorn and voice_channel contexts
BASE_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DB_PATH = BASE_BACKEND_DIR / "data" / "prescriptiq.db"
SYNONYMS_PATH = BASE_BACKEND_DIR / "data" / "salt_synonyms.json"

BRAND_SUFFIXES = [
    r'\s+\d+\s*mg', r'\s+\d+\s*mcg', r'\s+tablet[s]?',
    r'\s+capsule[s]?', r'\s+syrup', r'\s+injection',
    r'\s+xl$', r'\s+er$', r'\s+sr$', r'\s+od$', r'\s+plus$'
]

def normalize_brand_name(name: str) -> str:
    """Normalize a brand name by lowercasing, stripping whitespace, and removing standard suffixes."""
    name = name.lower().strip()
    for suffix in BRAND_SUFFIXES:
        name = re.sub(suffix, '', name)
    return name.strip()

def normalize_salt(salt: str) -> str:
    """Normalize salt name variants using the shared synonyms dictionary."""
    key = salt.lower().strip()
    if not SYNONYMS_PATH.exists():
        return key
    try:
        with open(SYNONYMS_PATH, "r") as f:
            data = json.load(f)
        synonyms = data.get("synonyms", {})
        return synonyms.get(key, key)
    except Exception:
        return key

def resolve_brand(extracted_name: str) -> dict:
    """
    Fuzzy match extracted brand name against local medicines table.
    Returns:
    {
      "match": dict or None,
      "score": float (0.0 to 1.0),
      "confidence": "high" | "medium" | "low" | "none"
    }
    """
    if not DB_PATH.exists():
        return { "match": None, "score": 0.0, "confidence": "none", "error": "Database file not found" }

    normalized = normalize_brand_name(extracted_name)
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, brand_name, brand_name_normalized, composition_json, form, manufacturer, price_per_strip, units_per_strip, source FROM medicines")
    rows = cursor.fetchall()
    conn.close()

    db_medicines = [dict(row) for row in rows]
    if not db_medicines:
        return { "match": None, "score": 0.0, "confidence": "none" }
        
    db_names = [m['brand_name_normalized'] for m in db_medicines]

    # Try exact match first
    exact_idx = next((i for i, n in enumerate(db_names) if n == normalized), None)
    if exact_idx is not None:
        match = db_medicines[exact_idx]
        match["resolved_composition"] = json.loads(match["composition_json"])
        return { "match": match, "score": 1.0, "confidence": "high" }

    # Fuzzy match using RapidFuzz
    result = process.extractOne(normalized, db_names, scorer=fuzz.token_sort_ratio)
    if result:
        match_str, score, idx = result
        # Score ranges from 0 to 100 in rapidfuzz. Surface as 0.0 to 1.0.
        score_norm = score / 100.0
        confidence = "high" if score >= 80 else "medium" if score >= 60 else "low"
        match = db_medicines[idx]
        match["resolved_composition"] = json.loads(match["composition_json"])
        return { "match": match, "score": score_norm, "confidence": confidence }

    return { "match": None, "score": 0.0, "confidence": "none" }

def lookup_jan_aushadhi(salt_normalized: str, strength: str = None, form: str = None) -> dict | None:
    """
    Look up Jan Aushadhi generic equivalents based on normalized salt, strength and form.
    Returns matched row as a dict, or None.
    """
    if not DB_PATH.exists():
        return None

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Select all rows matching salt_normalized
    cursor.execute(
        "SELECT drug_code, generic_name, salt_name, salt_normalized, strength, form, mrp_per_strip, units_per_strip, availability_status, source FROM jan_aushadhi WHERE salt_normalized = ?",
        (salt_normalized,)
    )
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return None

    # Try to find best fit matching form and strength
    form_clean = (form or "").lower().strip()
    strength_clean = (strength or "").lower().strip()

    # Exact match on strength and form
    for r in rows:
        db_form = (r["form"] or "").lower()
        db_strength = (r["strength"] or "").lower()
        if form_clean and form_clean in db_form and strength_clean and strength_clean in db_strength:
            return dict(r)

    # Match strength only
    for r in rows:
        db_strength = (r["strength"] or "").lower()
        if strength_clean and strength_clean in db_strength:
            return dict(r)

    # Fallback to the first match
    return dict(rows[0])

def lookup_nppa_price(salt_normalized: str, strength: str = None, form: str = None) -> dict | None:
    """
    Look up NPPA ceiling price from nppa_prices table.
    Returns matched row as a dict, or None.
    """
    if not DB_PATH.exists():
        return None

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT formulation_name, salt_name, salt_normalized, strength, form, ceiling_price_per_unit, notification_number, effective_date, source FROM nppa_prices WHERE salt_normalized = ?",
        (salt_normalized,)
    )
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return None

    form_clean = (form or "").lower().strip()
    strength_clean = (strength or "").lower().strip()

    for r in rows:
        db_form = (r["form"] or "").lower()
        db_strength = (r["strength"] or "").lower()
        if form_clean and form_clean in db_form and strength_clean and strength_clean in db_strength:
            return dict(r)

    for r in rows:
        db_strength = (r["strength"] or "").lower()
        if strength_clean and strength_clean in db_strength:
            return dict(r)

    return dict(rows[0])

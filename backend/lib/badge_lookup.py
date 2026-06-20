"""
WHO-GMP / CDSCO Bio-Equivalence Trust Badge lookup.
Joins against jan_aushadhi records by salt_normalized.
"""
import sqlite3
import logging
from pathlib import Path

DB_PATH = Path("data/prescriptiq.db")
logger = logging.getLogger("prescriptiq.badge_lookup")

def get_badge_for_salt(salt_normalized: str) -> dict | None:
    """
    Returns the trust badge record for a given normalized salt name.
    
    Return format:
    {
        "salt_normalized": str,
        "who_gmp_certified": bool,
        "cdsco_be_exempt": bool,
        "cdsco_be_status": str,
        "badge_tier": str,
        "trust_copy": str,
        "source": str,
        "version": str
    }
    
    Returns None if no badge exists for this salt (never raises).
    """
    if not salt_normalized:
        return None
        
    normalized = salt_normalized.lower().strip()
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT salt_normalized, who_gmp_certified, cdsco_be_exempt, cdsco_be_status,
                   manufacturer_certification_basis, badge_tier, trust_copy, source, version
            FROM bioequivalence_badges
            WHERE salt_normalized = ?
        """, (normalized,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                "salt_normalized": row["salt_normalized"],
                "who_gmp_certified": bool(row["who_gmp_certified"]),
                "cdsco_be_exempt": bool(row["cdsco_be_exempt"]),
                "cdsco_be_status": row["cdsco_be_status"],
                "manufacturer_certification_basis": row["manufacturer_certification_basis"],
                "badge_tier": row["badge_tier"],
                "trust_copy": row["trust_copy"],
                "source": row["source"],
                "version": row["version"]
            }
        return None
    except sqlite3.Error as e:
        logger.error(f"Database error in get_badge_for_salt for '{salt_normalized}': {e}")
        return None

def get_badges_for_salts(salt_list: list[str]) -> dict[str, dict]:
    """
    Batch lookup. Returns a dict keyed by salt_normalized.
    Salts with no badge are simply omitted from the returned dict (not included as None).
    Used by the card generator and resolver response enrichment — avoids N separate
    DB round-trips when a prescription has multiple medicines.
    """
    if not salt_list:
        return {}
        
    cleaned_salts = [s.lower().strip() for s in salt_list if s]
    if not cleaned_salts:
        return {}
        
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Build query placeholders
        placeholders = ",".join(["?"] * len(cleaned_salts))
        query = f"""
            SELECT salt_normalized, who_gmp_certified, cdsco_be_exempt, cdsco_be_status,
                   manufacturer_certification_basis, badge_tier, trust_copy, source, version
            FROM bioequivalence_badges
            WHERE salt_normalized IN ({placeholders})
        """
        
        cursor.execute(query, cleaned_salts)
        rows = cursor.fetchall()
        conn.close()
        
        results = {}
        for row in rows:
            salt = row["salt_normalized"]
            results[salt] = {
                "salt_normalized": salt,
                "who_gmp_certified": bool(row["who_gmp_certified"]),
                "cdsco_be_exempt": bool(row["cdsco_be_exempt"]),
                "cdsco_be_status": row["cdsco_be_status"],
                "manufacturer_certification_basis": row["manufacturer_certification_basis"],
                "badge_tier": row["badge_tier"],
                "trust_copy": row["trust_copy"],
                "source": row["source"],
                "version": row["version"]
            }
        return results
    except sqlite3.Error as e:
        logger.error(f"Database error in get_badges_for_salts: {e}")
        return {}

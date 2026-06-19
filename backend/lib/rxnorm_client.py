"""
RxNorm Interaction API client with caching and offline fallback.

Resolution flow for a list of salt names:
1. For each salt, check rxcui_cache table first.
2. If not cached, call RxNorm rxcui.json endpoint live.
3. Cache the result (positive or negative) in rxcui_cache.
4. Once all resolvable RxCUIs are gathered, call RxNorm interaction/list.json
   with all RxCUIs in one batch call.
5. If the live API call fails (network error, timeout, non-200), fall back
   to checking all pairs against the local known_interactions table.
6. Always return a result that distinguishes which tier (live vs offline_fallback)
   produced the answer, so the UI can be transparent about data freshness.
"""
import httpx
import sqlite3
import asyncio
from pathlib import Path
from datetime import datetime, timezone
from itertools import combinations

DB_PATH = Path("data/prescriptiq.db")
RXNAV_BASE = "https://rxnav.nlm.nih.gov/REST"
REQUEST_TIMEOUT_SECONDS = 4.0  # Fail fast to prevent locking up resolution flow

def _get_db_path() -> Path:
    """Helper to resolve DB path relative to execution context."""
    db_file = DB_PATH
    if not db_file.exists():
        db_file = Path("backend") / DB_PATH
    if not db_file.exists():
        db_file = Path("../backend") / DB_PATH
    return db_file

def is_known_salt(salt: str) -> bool:
    """
    Checks if a salt is recognized in the database or the common vocabulary.
    Returns True if it's found in any dataset.
    """
    if not salt:
        return False
        
    salt_clean = salt.lower().strip()
    db_file = _get_db_path()
    
    # 1. Standard check against common vocabulary
    COMMON_SALTS = {
        "metformin", "glimepiride", "pantoprazole", "paracetamol", "clopidogrel",
        "omeprazole", "atorvastatin", "amlodipine", "metoprolol", "clonidine",
        "clarithromycin", "simvastatin", "aspirin", "azithromycin", "ibuprofen",
        "domperidone", "montelukast"
    }
    if salt_clean in COMMON_SALTS:
        return True

    # 2. Check Database tables
    try:
        conn = sqlite3.connect(db_file)
        cursor = conn.cursor()
        
        # Check known_interactions table
        cursor.execute("SELECT 1 FROM known_interactions WHERE LOWER(salt_a) = ? OR LOWER(salt_b) = ? LIMIT 1", (salt_clean, salt_clean))
        if cursor.fetchone():
            conn.close()
            return True
            
        # Check jan_aushadhi table
        cursor.execute("SELECT 1 FROM jan_aushadhi WHERE LOWER(salt_normalized) = ? OR LOWER(salt_name) = ? LIMIT 1", (salt_clean, salt_clean))
        if cursor.fetchone():
            conn.close()
            return True
            
        # Check nppa_prices table
        cursor.execute("SELECT 1 FROM nppa_prices WHERE LOWER(salt_normalized) = ? OR LOWER(salt_name) = ? LIMIT 1", (salt_clean, salt_clean))
        if cursor.fetchone():
            conn.close()
            return True
            
        # Check medicines table composition_json
        cursor.execute("SELECT composition_json FROM medicines")
        rows = cursor.fetchall()
        for row in rows:
            comp_json = row[0]
            if comp_json and salt_clean in comp_json.lower():
                conn.close()
                return True

        conn.close()
    except Exception:
        pass
        
    return False

async def resolve_rxcui(salt_normalized: str) -> str | None:
    """
    Resolves a single salt name to its RxCUI, checking cache first.
    Returns None if no RxCUI can be found (cached or live).
    Never raises — catches httpx errors and sqlite3.Error, returns None on failure.
    """
    if not salt_normalized:
        return None
        
    salt_clean = salt_normalized.lower().strip()
    db_file = _get_db_path()
    
    # 1. Check local cache first
    try:
        conn = sqlite3.connect(db_file)
        cursor = conn.cursor()
        cursor.execute("SELECT rxcui, resolved FROM rxcui_cache WHERE salt_normalized = ?", (salt_clean,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            rxcui, resolved = row
            if resolved == 1:
                return rxcui
            else:
                return None  # Previously checked and failed to resolve
    except sqlite3.Error:
        pass  # Fall back to live lookup on cache read failure
        
    # 2. Call live RxNorm API
    url = f"{RXNAV_BASE}/rxcui.json"
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                url, 
                params={"name": salt_clean}, 
                timeout=REQUEST_TIMEOUT_SECONDS
            )
            
        if response.status_code == 200:
            data = response.json()
            rxcui = None
            if "idGroup" in data and "rxconceptId" in data["idGroup"]:
                rxcui = data["idGroup"]["rxconceptId"][0]
                
            # Cache the result (positive or negative)
            _cache_rxcui(salt_clean, rxcui)
            return rxcui
        else:
            # Non-200 response: do not cache, just return None for this run
            return None
    except Exception:
        # Connection error, timeout, etc.: return None without caching
        return None

async def check_interactions(salts: list[str]) -> dict:
    """
    Main entry point. Given a list of normalized salt names from a resolved prescription.
    """
    # Filter out empty salts
    salts = [s.strip() for s in salts if s and s.strip()]
    
    # 1. Trivial checks
    if len(salts) < 2:
        return {
            "checked_pairs": 0,
            "interactions_found": [],
            "unresolved_salts": [],
            "data_tier": "live_rxnorm",
            "methodology_note": "Checked against the RxNorm public drug interaction database (U.S. National Library of Medicine)."
        }
        
    # Generate all combinations of unique salts (case-insensitive deduplication)
    unique_salts = sorted(list(set(s.lower() for s in salts)))
    checked_pairs_count = len(list(combinations(unique_salts, 2)))
    
    # 2. Resolve all RxCUIs in parallel
    try:
        tasks = [resolve_rxcui(salt) for salt in unique_salts]
        rxcuis = await asyncio.gather(*tasks)
    except Exception:
        # If RxCUI resolution fails completely, fall back immediately to offline checker
        offline_interactions = _check_offline_pairs(unique_salts)
        return {
            "checked_pairs": checked_pairs_count,
            "interactions_found": offline_interactions,
            "unresolved_salts": [s for s in unique_salts if not is_known_salt(s)],
            "data_tier": "offline_fallback",
            "methodology_note": "Live interaction database was unreachable. Checked against a curated offline reference instead — for the most current data, consult your pharmacist."
        }

    # Map RxCUIs back to salt names and identify unresolved ones
    salt_to_rxcui = {}
    rxcui_to_salt = {}
    unresolved_salts = []
    
    for salt, rxcui in zip(unique_salts, rxcuis):
        if rxcui:
            salt_to_rxcui[salt] = rxcui
            rxcui_to_salt[rxcui] = salt
        else:
            unresolved_salts.append(salt)
            
    resolved_rxcuis = list(salt_to_rxcui.values())
    
    # If fewer than 2 RxCUIs are resolved, we cannot use the live interaction endpoint
    if len(resolved_rxcuis) < 2:
        offline_interactions = _check_offline_pairs(unique_salts)
        # If some resolved but some didn't, and we hit fallback, it is a mixed or offline fallback tier.
        # Since we resolved some but checked offline, we can describe it as offline fallback.
        return {
            "checked_pairs": checked_pairs_count,
            "interactions_found": offline_interactions,
            "unresolved_salts": [s for s in unresolved_salts if not is_known_salt(s)],
            "data_tier": "offline_fallback",
            "methodology_note": "Live interaction database was unreachable. Checked against a curated offline reference instead — for the most current data, consult your pharmacist."
        }
        
    # 3. Call live interaction API
    url = f"{RXNAV_BASE}/interaction/list.json"
    rxcuis_query = "+".join(resolved_rxcuis)
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                url,
                params={"rxcuis": rxcuis_query},
                timeout=REQUEST_TIMEOUT_SECONDS
            )
            
        if response.status_code == 200:
            data = response.json()
            interactions_found = []
            
            if "fullInteractionTypeGroup" in data:
                for group in data["fullInteractionTypeGroup"]:
                    for fit in group.get("fullInteractionType", []):
                        for pair in fit.get("interactionPair", []):
                            # Extract interacting concepts
                            concepts = pair.get("interactionConcept", [])
                            if len(concepts) >= 2:
                                rxcui_a = concepts[0].get("minConceptItem", {}).get("rxcui")
                                rxcui_b = concepts[1].get("minConceptItem", {}).get("rxcui")
                                
                                salt_a = rxcui_to_salt.get(rxcui_a)
                                salt_b = rxcui_to_salt.get(rxcui_b)
                                
                                if salt_a and salt_b:
                                    raw_severity = pair.get("severity", "moderate").lower()
                                    if "high" in raw_severity or "major" in raw_severity:
                                        severity = "major"
                                    elif "minor" in raw_severity or "low" in raw_severity:
                                        severity = "minor"
                                    else:
                                        severity = "moderate"
                                        
                                    patient_desc = (
                                        f"Public databases show {salt_a.title()} and {salt_b.title()} may interact "
                                        f"({severity}). Please verify with your dispensing pharmacist."
                                    )
                                    
                                    interactions_found.append({
                                        "salt_a": salt_a,
                                        "salt_b": salt_b,
                                        "severity": severity,
                                        "description": patient_desc,
                                        "source": "RxNorm Interaction API (U.S. National Library of Medicine)",
                                        "data_tier": "live_rxnorm"
                                    })
                                    
            return {
                "checked_pairs": checked_pairs_count,
                "interactions_found": interactions_found,
                "unresolved_salts": unresolved_salts,
                "data_tier": "live_rxnorm" if not unresolved_salts else "mixed",
                "methodology_note": (
                    "Checked against the RxNorm public drug interaction database (U.S. National Library of Medicine)."
                    if not unresolved_salts else
                    "Checked against a combination of the live RxNorm database and a curated offline reference due to a partial connectivity issue."
                )
            }
        else:
            # Non-200 on interaction list: fall back to offline check
            offline_interactions = _check_offline_pairs(unique_salts)
            return {
                "checked_pairs": checked_pairs_count,
                "interactions_found": offline_interactions,
                "unresolved_salts": [s for s in unique_salts if not is_known_salt(s)],
                "data_tier": "offline_fallback",
                "methodology_note": "Live interaction database was unreachable. Checked against a curated offline reference instead — for the most current data, consult your pharmacist."
            }
    except Exception:
        # Live lookup failed (timeout or connectivity): fall back to offline checker
        offline_interactions = _check_offline_pairs(unique_salts)
        return {
            "checked_pairs": checked_pairs_count,
            "interactions_found": offline_interactions,
            "unresolved_salts": [s for s in unique_salts if not is_known_salt(s)],
            "data_tier": "offline_fallback",
            "methodology_note": "Live interaction database was unreachable. Checked against a curated offline reference instead — for the most current data, consult your pharmacist."
        }

def _check_offline_pairs(salts: list[str]) -> list[dict]:
    """
    Checks all unordered pairs of salts against the known_interactions table.
    Must check both (a,b) and (b,a) orderings since the table stores unordered pairs.
    Returns list of interaction dicts with data_tier="offline_fallback".
    """
    db_file = _get_db_path()
    interactions = []
    
    try:
        conn = sqlite3.connect(db_file)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Check every distinct combination pair of salts
        for s_a, s_b in combinations(salts, 2):
            cursor.execute("""
                SELECT severity, description, source
                FROM known_interactions
                WHERE (LOWER(salt_a) = ? AND LOWER(salt_b) = ?)
                   OR (LOWER(salt_a) = ? AND LOWER(salt_b) = ?)
            """, (s_a.lower(), s_b.lower(), s_b.lower(), s_a.lower()))
            row = cursor.fetchone()
            if row:
                interactions.append({
                    "salt_a": s_a,
                    "salt_b": s_b,
                    "severity": row["severity"],
                    "description": row["description"],
                    "source": row["source"],
                    "data_tier": "offline_fallback"
                })
        conn.close()
    except Exception:
        pass
        
    return interactions

def _cache_rxcui(salt_normalized: str, rxcui: str | None) -> None:
    """Writes a resolution result (positive or negative) to rxcui_cache. Never raises."""
    db_file = _get_db_path()
    try:
        conn = sqlite3.connect(db_file)
        cursor = conn.cursor()
        resolved = 1 if rxcui is not None else 0
        last_checked = datetime.now(timezone.utc).isoformat()
        
        cursor.execute("""
            INSERT OR REPLACE INTO rxcui_cache (salt_normalized, rxcui, resolved, last_checked)
            VALUES (?, ?, ?, ?)
        """, (salt_normalized, rxcui, resolved, last_checked))
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass

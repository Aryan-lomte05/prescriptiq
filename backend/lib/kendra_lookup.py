# lib/kendra_lookup.py
"""
Haversine-based Jan Aushadhi Kendra lookup.
Finds the N nearest kendras to a given pincode.
"""
import math
import sqlite3
import json
import logging
from pathlib import Path

LIB_DIR = Path(__file__).resolve().parent
DB_PATH = LIB_DIR.parent / "data" / "prescriptiq.db"
PINCODE_DATA_PATH = LIB_DIR.parent / "data" / "pincode_coordinates.json"

logger = logging.getLogger("prescriptiq.kendra_lookup")

def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Returns distance in kilometers between two lat/lng coordinates."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))

def get_pincode_coordinates(pincode: str) -> dict | None:
    """Returns {"lat": float, "lng": float, "city": str} for a given pincode, or None if not found."""
    if not PINCODE_DATA_PATH.exists():
        logger.error(f"Pincode coordinates database file not found at {PINCODE_DATA_PATH}")
        return None
    try:
        with open(PINCODE_DATA_PATH, "r") as f:
            data = json.load(f)
        pincode_str = str(pincode).strip()
        if pincode_str in data:
            entry = data[pincode_str]
            return {
                "lat": float(entry["lat"]),
                "lng": float(entry["lng"]),
                "city": entry.get("city", ""),
                "state": entry.get("state", "")
            }
    except Exception as e:
        logger.exception(f"Error loading coordinates for pincode {pincode}: {e}")
    return None

def find_nearest_kendras(pincode: str, n: int = 3) -> list[dict]:
    """
    Returns the N nearest Jan Aushadhi Kendras to the given pincode.
    
    Return format for each kendra:
    {
        "kendra_id": str,
        "name": str,
        "address": str,
        "pincode": str,
        "district": str,
        "state": str,
        "lat": float,
        "lng": float,
        "distance_km": float  (rounded to 1 decimal place)
    }
    
    If pincode is not found in the coordinates dataset, returns an empty list.
    If the database has no kendras, returns an empty list.
    Never raises an exception — log errors and return empty list.
    """
    try:
        pincode_coords = get_pincode_coordinates(pincode)
        if not pincode_coords:
            logger.warning(f"Coordinates not found for pincode: {pincode}")
            return []
        
        lat_ref = pincode_coords["lat"]
        lng_ref = pincode_coords["lng"]
        
        if not DB_PATH.exists():
            logger.error(f"Database file not found at {DB_PATH}")
            return []
            
        conn = sqlite3.connect(DB_PATH)
        # Configure connection to return rows as dictionaries
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT kendra_id, name, address, pincode, district, state, lat, lng FROM kendra_locations")
        rows = cursor.fetchall()
        conn.close()
        
        if not rows:
            logger.warning("No kendra locations found in the database.")
            return []
            
        results = []
        for row in rows:
            try:
                lat_k = float(row["lat"])
                lng_k = float(row["lng"])
                dist = _haversine_km(lat_ref, lng_ref, lat_k, lng_k)
                results.append({
                    "kendra_id": row["kendra_id"],
                    "name": row["name"],
                    "address": row["address"],
                    "pincode": row["pincode"],
                    "district": row["district"],
                    "state": row["state"],
                    "lat": lat_k,
                    "lng": lng_k,
                    "distance_km": round(dist, 1)
                })
            except (ValueError, TypeError) as e:
                logger.error(f"Invalid coordinate format for kendra {row['kendra_id']}: {e}")
                
        # Sort ascending by distance
        results.sort(key=lambda x: x["distance_km"])
        return results[:n]
        
    except Exception as e:
        logger.exception(f"Error finding nearest kendras for pincode {pincode}: {e}")
        return []

"""
Market Outlier Kickback Flag computation.

Computes how a prescribed brand's price compares to the typical (weighted average)
price of all branded medicines sharing the same composition, using the existing
medicines table and its synthetic regional_popularity_weight field.

This is a PRICE outlier signal based on listed brand pricing, not a real-world
prescribing volume signal. UI and API copy must reflect this distinction honestly.
"""
import sqlite3
import statistics
import json
from pathlib import Path
from lib.resolver import normalize_salt

DB_PATH = Path("data/prescriptiq.db")

# Threshold above which a price is flagged as a market outlier.
# A prescribed brand costing 3x (300%) or more than the weighted average
# for its composition triggers the flag. This threshold is configurable.
OUTLIER_THRESHOLD_MULTIPLIER = 3.0

def get_market_context(salt_normalized: str, prescribed_brand_price: float) -> dict | None:
    """
    Args:
        salt_normalized: normalized salt name to compare against
        prescribed_brand_price: price_per_strip of the brand the patient was prescribed

    Returns:
        {
            "salt_normalized": str,
            "weighted_average_price": float,   # rounded to 2 decimals
            "median_price": float,
            "sample_size": int,                 # how many branded medicines were compared
            "prescribed_price": float,
            "price_ratio": float,               # prescribed_price / weighted_average_price, rounded to 2 decimals
            "is_outlier": bool,
            "outlier_severity": str,            # "none" | "moderate" | "high"
            "context_copy": str,                # patient-facing explanation
            "methodology_note": str,            # always present, explains this is listing-price based
            "sample_brands": list[str]          # up to 5 brand names used in the comparison, for transparency
        }

        Returns None if fewer than 2 branded medicines exist for this composition
        (cannot compute a meaningful average/outlier from a single data point).
        Never raises — catch sqlite3.Error and return None.
    """
    try:
        if not salt_normalized or prescribed_brand_price is None or prescribed_brand_price <= 0:
            return None

        # Resolve relative DB path if necessary
        db_file = DB_PATH
        if not db_file.exists():
            # Try path relative to backend root
            db_file = Path("backend") / DB_PATH
        if not db_file.exists():
            db_file = Path("../backend") / DB_PATH

        conn = sqlite3.connect(db_file)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT brand_name, composition_json, price_per_strip, regional_popularity_weight FROM medicines")
        rows = cursor.fetchall()
        conn.close()

        target_salt = salt_normalized.lower().strip()
        matching_brands = []

        for row in rows:
            price = row["price_per_strip"]
            if price is None or price <= 0:
                continue
            
            comp_str = row["composition_json"]
            if not comp_str:
                continue
                
            try:
                comp_list = json.loads(comp_str)
            except Exception:
                continue

            # Normalize all salts in this brand's composition
            brand_salts = [normalize_salt(c["salt"]).lower().strip() for c in comp_list if "salt" in c]
            if target_salt in brand_salts:
                weight = row["regional_popularity_weight"]
                if weight is None or weight <= 0:
                    weight = 0.5
                matching_brands.append({
                    "brand_name": row["brand_name"],
                    "price": price,
                    "weight": weight
                })

        if len(matching_brands) < 2:
            return None

        weighted_average = _compute_weighted_average(matching_brands)
        prices = [b["price"] for b in matching_brands]
        median_val = statistics.median(prices)

        weighted_average_price = round(weighted_average, 2)
        median_price = round(median_val, 2)
        sample_size = len(matching_brands)

        price_ratio = round(prescribed_brand_price / weighted_average_price, 2)
        is_outlier = price_ratio >= OUTLIER_THRESHOLD_MULTIPLIER
        severity = _severity_from_ratio(price_ratio) if is_outlier else "none"

        # Build context copy following exact constraints
        if not is_outlier:
            context_copy = "This brand's price is in line with typically priced brands for this composition."
        elif severity == "moderate":
            context_copy = f"This brand costs {price_ratio}x more than typically priced brands for this composition. A lower-cost option may be worth asking about."
        else:
            context_copy = f"This brand costs {price_ratio}x more than typically priced brands for this composition — a notably large gap. A lower-cost option may be worth discussing with your pharmacist."

        methodology_note = "Based on comparison of listed retail prices across branded medicines for this composition. Not based on real prescribing volume data."
        sample_brands = [b["brand_name"] for b in matching_brands[:5]]

        return {
            "salt_normalized": salt_normalized,
            "weighted_average_price": weighted_average_price,
            "median_price": median_price,
            "sample_size": sample_size,
            "prescribed_price": round(prescribed_brand_price, 2),
            "price_ratio": price_ratio,
            "is_outlier": is_outlier,
            "outlier_severity": severity,
            "context_copy": context_copy,
            "methodology_note": methodology_note,
            "sample_brands": sample_brands
        }

    except Exception:
        return None

def _compute_weighted_average(rows: list[dict]) -> float:
    """
    Weighted average price using regional_popularity_weight as the weight.
    weighted_average = sum(price * weight) / sum(weight)
    """
    total_weighted_price = sum(r["price"] * r["weight"] for r in rows)
    total_weight = sum(r["weight"] for r in rows)
    if total_weight <= 0:
        return sum(r["price"] for r in rows) / len(rows)
    return total_weighted_price / total_weight

def _severity_from_ratio(ratio: float) -> str:
    """
    ratio < 3.0  -> "none"      (not flagged as outlier)
    3.0 <= ratio < 5.0 -> "moderate"
    ratio >= 5.0 -> "high"
    """
    if ratio < 3.0:
        return "none"
    elif ratio < 5.0:
        return "moderate"
    else:
        return "high"

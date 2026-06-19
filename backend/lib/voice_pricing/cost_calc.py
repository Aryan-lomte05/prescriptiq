# backend/lib/pricing/cost_calc.py
# ==============================================================================
# NOTE: This module was built as part of the PrescriptIQ Voice Intake Channel work.
# It serves as the single, shared implementation for calculating cost projections 
# and humanized savings equivalents. Do not duplicate this code.
# ==============================================================================

REAL_WORLD_EQUIVALENTS = [
    (500, "one month of school fees"),
    (1200, "one LPG cylinder refill"),
    (3000, "three months of a child's school bus pass"),
    (5000, "a family's monthly grocery budget"),
    (10000, "six months of electricity bills for a small home"),
]

def calculate_cost_projection(
    branded_price_per_strip: float,
    generic_price_per_strip: float,
    units_per_strip: int,
    doses_per_day: int,
    course_days: int
) -> dict:
    """
    Calculate the branded vs generic cost projections across:
    - course duration
    - 30 days
    - 90 days
    - 180 days
    """
    if not units_per_strip:
        units_per_strip = 10
    if not course_days:
        course_days = 30  # Default fallback if unspecified

    total_doses = doses_per_day * course_days
    strips_needed = total_doses / units_per_strip

    branded_course = round(strips_needed * branded_price_per_strip, 2)
    generic_course = round(strips_needed * generic_price_per_strip, 2)

    daily_branded = branded_course / course_days
    daily_generic = generic_course / course_days

    return {
        "course": {
            "branded": branded_course,
            "generic": generic_course,
            "saving": round(branded_course - generic_course, 2)
        },
        "monthly": {
            "branded": round(daily_branded * 30, 2),
            "generic": round(daily_generic * 30, 2),
            "saving": round((daily_branded - daily_generic) * 30, 2)
        },
        "three_months": {
            "branded": round(daily_branded * 90, 2),
            "generic": round(daily_generic * 90, 2),
            "saving": round((daily_branded - daily_generic) * 90, 2)
        },
        "six_months": {
            "branded": round(daily_branded * 180, 2),
            "generic": round(daily_generic * 180, 2),
            "saving": round((daily_branded - daily_generic) * 180, 2)
        }
    }

def humanize_saving(amount: float) -> str:
    """Returns a real-world commodity equivalent for the given savings amount."""
    if not amount or amount <= 0:
        return ""
    # Find the element with the closest value by absolute difference
    closest = min(REAL_WORLD_EQUIVALENTS, key=lambda x: abs(x[0] - amount))
    return f"≈ {closest[1]}"

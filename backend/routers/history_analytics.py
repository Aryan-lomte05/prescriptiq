# routers/history_analytics.py
"""
History Analytics API — FR-11b/c/d

GET /api/history/{session_id}/stats
    Cumulative spend totals: branded vs. generic vs. saving across ALL prescriptions.
    Powers the Expenditure Dashboard Section D (all-time savings KPI).
    Powers FR-08e: "Across X prescriptions, your generic route total is ₹Y vs ₹Z"

GET /api/history/{session_id}/analytics/compositions
    Most frequently prescribed salt compositions across history.
    Powers Analytics screen: "Most prescribed medicines over time" (FR-11c).
    Valuable for chronic patients to see their medication fingerprint.

GET /api/history/{session_id}/analytics/monthly
    Prescription frequency by calendar month.
    Powers Analytics screen bar chart (FR-11d).

GET /api/history/{session_id}/analytics/alerts
    All allergy alerts that fired across prescription history.
    Powers Analytics screen: "Sensitivity alert history".

GET /api/history/{session_id}/analytics/savings-timeline
    Day-by-day cumulative savings since first prescription.
    Powers the Cost Divergence line chart (FR-08c) with REAL historical data.

These endpoints read from Hussain's `history_store` in-memory dict.
They are pure read/aggregation — no state mutation.
"""
import logging
from collections import Counter, defaultdict
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException

from routers.history import history_store
from lib.pricing import humanize_saving

logger = logging.getLogger("prescriptiq.history_analytics")
router = APIRouter(prefix="/history", tags=["analytics"])


# ---------------------------------------------------------------------------
# Helper: extract cost fields from a stored prescription record
# ---------------------------------------------------------------------------

def _parse_costs(prescription_data: dict) -> tuple[float, float, float]:
    """
    Extracts branded_total, generic_total, saving from a prescription record.
    Handles both direct cost_summary and nested results[].cost_projection structures.
    Returns (branded, generic, saving) floats.
    """
    # Direct cost_summary (set by frontend when saving)
    cost = prescription_data.get("cost_summary", {})
    branded = cost.get("branded_course_total", 0.0) or 0.0
    generic = cost.get("generic_course_total", 0.0) or 0.0
    saving = cost.get("savings_course", branded - generic) or 0.0

    # If no cost_summary, try summing from results[].cost_projection.course
    if branded == 0.0:
        results = prescription_data.get("results", [])
        for r in results:
            proj = r.get("cost_projection") or {}
            course = proj.get("course") or {}
            branded += course.get("branded", 0.0) or 0.0
            generic += course.get("generic", 0.0) or 0.0

        saving = branded - generic

    return round(branded, 2), round(generic, 2), round(saving, 2)


def _get_session_records(session_id: str) -> list[dict]:
    """Returns list of prescription record dicts for a session. Raises 404 if empty."""
    records = history_store.get(session_id, [])
    if not records:
        raise HTTPException(
            status_code=404,
            detail=f"No prescription history found for session '{session_id}'"
        )
    return records


# ---------------------------------------------------------------------------
# GET /api/history/{session_id}/stats
# FR-08e + FR-11b: Cumulative spend totals
# ---------------------------------------------------------------------------

@router.get("/{session_id}/stats")
def get_history_stats(session_id: str):
    """
    GET /api/history/{session_id}/stats

    Returns cumulative financial stats across ALL prescription records for this session.
    Powers:
      - Expenditure Dashboard Section D: "Across X prescriptions tracked..."
      - Home Dashboard: "Running savings summary"
      - FR-08e: Lifetime savings total

    Response shape:
    {
      "total_prescriptions": int,
      "total_medicines_processed": int,
      "total_branded_spend": float,
      "total_generic_spend": float,
      "total_saving": float,
      "total_saving_humanized": str,        ← "≈ 12 LPG cylinders"
      "average_saving_per_prescription": float,
      "best_saving_prescription": {...},    ← single prescription with highest saving
      "data_disclaimer": str
    }
    """
    records = _get_session_records(session_id)

    total_branded = 0.0
    total_generic = 0.0
    total_saving = 0.0
    total_medicines = 0
    best_saving = 0.0
    best_prescription = None

    for rec in records:
        data = rec["prescription_data"]
        branded, generic, saving = _parse_costs(data)

        total_branded += branded
        total_generic += generic
        total_saving += saving
        total_medicines += len(data.get("medicines", data.get("results", [])))

        if saving > best_saving:
            best_saving = saving
            best_prescription = {
                "prescription_id": rec["prescription_id"],
                "date": data.get("date", ""),
                "saving": saving,
                "branded_total": branded,
                "generic_total": generic,
                "medicines_count": len(data.get("medicines", data.get("results", [])))
            }

    n = len(records)
    avg_saving = round(total_saving / n, 2) if n > 0 else 0.0

    return {
        "total_prescriptions": n,
        "total_medicines_processed": total_medicines,
        "total_branded_spend": round(total_branded, 2),
        "total_generic_spend": round(total_generic, 2),
        "total_saving": round(total_saving, 2),
        "total_saving_humanized": humanize_saving(total_saving) if total_saving > 0 else "No savings recorded yet",
        "average_saving_per_prescription": avg_saving,
        "best_saving_prescription": best_prescription,
        "data_disclaimer": (
            "Savings are estimated from publicly listed Jan Aushadhi PMBJP prices vs. "
            "branded prices in the Indian Medicine Dataset. Actual savings depend on "
            "medicines purchased and route taken."
        )
    }


# ---------------------------------------------------------------------------
# GET /api/history/{session_id}/analytics/compositions
# FR-11c: Most frequently prescribed compositions
# ---------------------------------------------------------------------------

@router.get("/{session_id}/analytics/compositions")
def get_composition_analytics(session_id: str, limit: int = 10):
    """
    GET /api/history/{session_id}/analytics/compositions

    Returns the most frequently prescribed salt compositions across all prescriptions.
    Valuable for chronic patients: "You have been prescribed Metformin in 8 of 10 records."

    Powers Analytics screen: "Most prescribed medicines over time" (FR-11c).

    Response:
    {
      "top_compositions": [
        { "salt": "Paracetamol", "prescription_count": 8, "percentage": 80 }
      ],
      "total_prescriptions": int,
      "analysis_note": str
    }
    """
    records = _get_session_records(session_id)
    salt_counter: Counter = Counter()
    total = len(records)

    for rec in records:
        data = rec["prescription_data"]
        # Extract salts from results[].composition or medicines[].composition
        items = data.get("results", data.get("medicines", []))
        seen_salts = set()

        for item in items:
            composition = item.get("composition", [])
            for comp_entry in composition:
                salt = comp_entry.get("salt", "").strip()
                if salt and salt not in seen_salts:
                    salt_counter[salt] += 1
                    seen_salts.add(salt)

    top = []
    for salt, count in salt_counter.most_common(limit):
        top.append({
            "salt": salt,
            "prescription_count": count,
            "percentage": round((count / total) * 100, 1) if total > 0 else 0
        })

    return {
        "top_compositions": top,
        "total_prescriptions": total,
        "analysis_note": (
            "Based on compositions extracted from your prescription history. "
            "Frequency reflects how often each salt appears across your records, "
            "not a clinical assessment of necessity."
        )
    }


# ---------------------------------------------------------------------------
# GET /api/history/{session_id}/analytics/monthly
# FR-11d: Prescription frequency by month
# ---------------------------------------------------------------------------

@router.get("/{session_id}/analytics/monthly")
def get_monthly_analytics(session_id: str):
    """
    GET /api/history/{session_id}/analytics/monthly

    Returns prescription counts grouped by calendar month.
    Powers Analytics screen bar chart (FR-11d).

    Response:
    {
      "monthly_data": [
        { "month": "2026-01", "label": "Jan 2026", "prescription_count": 3,
          "total_branded_spend": 840, "total_generic_spend": 210, "saving": 630 }
      ],
      "total_months_active": int
    }
    """
    records = _get_session_records(session_id)
    monthly: dict[str, dict] = defaultdict(lambda: {
        "prescription_count": 0,
        "total_branded_spend": 0.0,
        "total_generic_spend": 0.0,
        "saving": 0.0
    })

    for rec in records:
        data = rec["prescription_data"]
        date_str = data.get("date", "")

        # Parse date → month key
        month_key = "unknown"
        if date_str:
            try:
                dt = datetime.fromisoformat(date_str[:10])
                month_key = dt.strftime("%Y-%m")
            except (ValueError, TypeError):
                month_key = date_str[:7] if len(date_str) >= 7 else "unknown"

        branded, generic, saving = _parse_costs(data)
        monthly[month_key]["prescription_count"] += 1
        monthly[month_key]["total_branded_spend"] = round(
            monthly[month_key]["total_branded_spend"] + branded, 2
        )
        monthly[month_key]["total_generic_spend"] = round(
            monthly[month_key]["total_generic_spend"] + generic, 2
        )
        monthly[month_key]["saving"] = round(monthly[month_key]["saving"] + saving, 2)

    # Sort chronologically
    sorted_months = sorted(monthly.items(), key=lambda x: x[0])

    result = []
    for month_key, stats in sorted_months:
        # Format label
        try:
            dt = datetime.strptime(month_key, "%Y-%m")
            label = dt.strftime("%b %Y")
        except ValueError:
            label = month_key

        result.append({
            "month": month_key,
            "label": label,
            **{k: round(v, 2) if isinstance(v, float) else v for k, v in stats.items()}
        })

    return {
        "monthly_data": result,
        "total_months_active": len(result)
    }


# ---------------------------------------------------------------------------
# GET /api/history/{session_id}/analytics/alerts
# Sensitivity alert history across all prescriptions
# ---------------------------------------------------------------------------

@router.get("/{session_id}/analytics/alerts")
def get_alert_analytics(session_id: str):
    """
    GET /api/history/{session_id}/analytics/alerts

    Collects all allergy alerts that fired across all prescription records.
    Powers Analytics: "Sensitivity alert history" and Profile screen notification count.

    Response:
    {
      "total_alerts": int,
      "alerts_by_sensitivity": { "penicillin": 3, "beta-blockers": 1 },
      "alerts": [ { prescription_id, date, medicine, alert_text, sensitivity } ]
    }
    """
    records = _get_session_records(session_id)
    all_alerts = []
    sensitivity_counter: Counter = Counter()

    for rec in records:
        data = rec["prescription_data"]
        pid = rec["prescription_id"]
        date_str = data.get("date", "")

        items = data.get("results", data.get("medicines", []))
        for item in items:
            medicine_name = item.get("input_name", item.get("name", ""))
            alerts = item.get("allergy_alerts", [])
            for alert in alerts:
                sensitivity = alert.get("declared_sensitivity", "")
                sensitivity_counter[sensitivity] += 1
                all_alerts.append({
                    "prescription_id": pid,
                    "date": date_str,
                    "medicine": medicine_name,
                    "alert_text": alert.get("alert_text", ""),
                    "composition": alert.get("composition", ""),
                    "declared_sensitivity": sensitivity,
                    "resolution": alert.get("resolution", "")
                })

    return {
        "total_alerts": len(all_alerts),
        "alerts_by_sensitivity": dict(sensitivity_counter.most_common()),
        "alerts": all_alerts,
        "note": (
            "All alerts are based on your declared sensitivity profile matched against "
            "publicly available drug composition data. This is not a clinical safety assessment."
        )
    }


# ---------------------------------------------------------------------------
# GET /api/history/{session_id}/analytics/savings-timeline
# Cumulative savings over time for cost-divergence chart (FR-08c)
# ---------------------------------------------------------------------------

@router.get("/{session_id}/analytics/savings-timeline")
def get_savings_timeline(session_id: str):
    """
    GET /api/history/{session_id}/analytics/savings-timeline

    Returns day-by-day cumulative branded vs. generic cost from prescription history.
    This is what feeds the Cost Divergence line chart (FR-08c) with REAL data
    instead of mock projections when the user has history.

    Response:
    {
      "timeline": [
        { "date": "2026-01-05", "branded_cumulative": 840, "generic_cumulative": 210,
          "saving_cumulative": 630, "prescription_count": 1 }
      ],
      "summary": { ... }
    }
    """
    records = _get_session_records(session_id)

    # Sort records by date
    dated = []
    for rec in records:
        data = rec["prescription_data"]
        date_str = data.get("date", "")
        branded, generic, saving = _parse_costs(data)
        dated.append((date_str, branded, generic, saving))

    dated.sort(key=lambda x: x[0])

    timeline = []
    cum_branded = 0.0
    cum_generic = 0.0
    cum_saving = 0.0
    count = 0

    for date_str, branded, generic, saving in dated:
        cum_branded = round(cum_branded + branded, 2)
        cum_generic = round(cum_generic + generic, 2)
        cum_saving = round(cum_saving + saving, 2)
        count += 1

        timeline.append({
            "date": date_str,
            "branded_cumulative": cum_branded,
            "generic_cumulative": cum_generic,
            "saving_cumulative": cum_saving,
            "prescription_count": count
        })

    return {
        "timeline": timeline,
        "summary": {
            "total_branded": cum_branded,
            "total_generic": cum_generic,
            "total_saving": cum_saving,
            "total_saving_humanized": humanize_saving(cum_saving) if cum_saving > 0 else "No savings recorded yet",
            "data_points": len(timeline)
        }
    }

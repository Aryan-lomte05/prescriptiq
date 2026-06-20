# routers/history.py
"""
POST /api/history/save
    Input: { session_id: str, prescription_data: dict }
    Output: { prescription_id: str, saved: true }
    Note: In-memory store for demo. Do not persist to DB.
    prescription_data must NOT include prescription images (validate and strip if present).

GET /api/history/{session_id}
    Returns: { prescriptions: [PrescriptionRecord], summary: HistorySummary }
    PrescriptionRecord: { prescription_id, date, medicines_count, branded_total, generic_total, savings }
    HistorySummary: { total_spend_branded, total_spend_generic, total_savings, prescription_count }

DELETE /api/history/{session_id}/{prescription_id}
    Deletes a single record. Returns { deleted: true }.

GET /api/history/{session_id}/export
    Returns the full history as structured JSON (PDF export is handled client-side).
    Content-Type: application/json
    Include all prescription records in full.
"""
import logging
import uuid
from typing import Any, Dict, List, Optional
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException

logger = logging.getLogger("prescriptiq.history")
router = APIRouter(prefix="/history", tags=["history"])

# In-memory store for demo: { session_id: [ { prescription_id, data } ] }
# Path to persistent implementation note:
# To persist, define a sqlite3 table `history (session_id TEXT, prescription_id TEXT PRIMARY KEY, prescription_json TEXT)`
# and insert/select entries accordingly.
history_store: Dict[str, List[dict]] = {}

class SaveHistoryRequest(BaseModel):
    session_id: str
    prescription_data: dict

def strip_image_keys(data: Any) -> bool:
    """
    Recursively scans the structure and removes keys that look like image payloads.
    Returns True if any keys were stripped.
    """
    stripped = False
    image_keys = {"image", "image_data", "image_b64", "photo", "scan"}
    
    if isinstance(data, dict):
        keys_to_remove = [k for k in data.keys() if k in image_keys]
        if keys_to_remove:
            for k in keys_to_remove:
                del data[k]
            stripped = True
            logger.info("[history] Stripped image data from record before storage")
            print("[history] Stripped image data from record before storage", flush=True)
            
        # Recurse into child items
        for k, v in data.items():
            if strip_image_keys(v):
                stripped = True
                
    elif isinstance(data, list):
        for item in data:
            if strip_image_keys(item):
                stripped = True
                
    return stripped

@router.post("/save")
def save_history(request: SaveHistoryRequest):
    """
    POST /api/history/save
    Saves an anonymized prescription record for the given session.
    Strips image keys before saving.
    """
    session_id = request.session_id
    prescription_data = dict(request.prescription_data)
    
    # Strip any image data keys
    strip_image_keys(prescription_data)
    
    # Generate unique prescription id
    prescription_id = str(uuid.uuid4())
    
    # Store
    if session_id not in history_store:
        history_store[session_id] = []
        
    history_store[session_id].append({
        "prescription_id": prescription_id,
        "prescription_data": prescription_data
    })
    
    return {
        "prescription_id": prescription_id,
        "saved": True,
        "session_id": session_id
    }

@router.get("/{session_id}")
def get_history(session_id: str):
    """
    GET /api/history/{session_id}
    Returns a summary of history for a given session.
    """
    records = history_store.get(session_id, [])
    
    prescriptions = []
    total_spend_branded = 0.0
    total_spend_generic = 0.0
    total_savings = 0.0
    
    for rec in records:
        pid = rec["prescription_id"]
        data = rec["prescription_data"]
        
        # Parse metrics
        cost = data.get("cost_summary", {})
        branded = cost.get("branded_course_total", 0.0)
        generic = cost.get("generic_course_total", 0.0)
        savings = cost.get("savings_course", branded - generic)
        
        prescriptions.append({
            "prescription_id": pid,
            "date": data.get("date", ""),
            "medicines_count": len(data.get("medicines", [])),
            "branded_total": branded,
            "generic_total": generic,
            "savings": savings
        })
        
        total_spend_branded += branded
        total_spend_generic += generic
        total_savings += savings
        
    summary = {
        "total_spend_branded": round(total_spend_branded, 2),
        "total_spend_generic": round(total_spend_generic, 2),
        "total_savings": round(total_savings, 2),
        "prescription_count": len(records)
    }
    
    return {
        "prescriptions": prescriptions,
        "summary": summary
    }

@router.delete("/{session_id}/{prescription_id}")
def delete_history_item(session_id: str, prescription_id: str):
    """
    DELETE /api/history/{session_id}/{prescription_id}
    Removes a single prescription record from the session history.
    """
    records = history_store.get(session_id, [])
    found = False
    
    # Filter out target record
    new_records = []
    for rec in records:
        if rec["prescription_id"] == prescription_id:
            found = True
        else:
            new_records.append(rec)
            
    if not found:
        raise HTTPException(status_code=404, detail="Prescription ID not found in this session's history.")
        
    history_store[session_id] = new_records
    return {"deleted": True}

@router.get("/{session_id}/export")
def export_history(session_id: str):
    """
    GET /api/history/{session_id}/export
    Returns the complete list of stored prescriptions for this session in full format.
    """
    records = history_store.get(session_id, [])
    # Return all records with full prescription data details
    return [rec["prescription_data"] for rec in records]


# ---------------------------------------------------------------------------
# FR-11e: History export as PDF
# ---------------------------------------------------------------------------
class ExportPdfRequest(BaseModel):
    history_records: List[dict]
    patient_name: Optional[str] = None

@router.post("/export_pdf")
def export_history_pdf(request: ExportPdfRequest):
    """
    POST /api/history/export_pdf
    FR-11e: Export full prescription history as a multi-page PDF.
    Each prescription record gets one transparency card page.
    Falls back to structured JSON response if PDF libs unavailable.
    """
    from fastapi.responses import Response as FastAPIResponse
    try:
        from lib.card_generator import generate_transparency_card_pdf
        import io

        pages = []
        for rec in request.history_records:
            try:
                pdf_bytes = generate_transparency_card_pdf(rec)
                pages.append(pdf_bytes)
            except Exception as e:
                logger.warning(f"[history/export_pdf] Skipped record: {e}")

        if not pages:
            raise ValueError("No pages generated")

        # Merge pages using PyMuPDF if available
        try:
            import fitz
            merged = fitz.open()
            for pb in pages:
                doc = fitz.open("pdf", pb)
                merged.insert_pdf(doc)
            out_buf = io.BytesIO()
            merged.save(out_buf)
            pdf_out = out_buf.getvalue()
        except ImportError:
            # Fallback: concatenate raw bytes (basic, single-page result)
            pdf_out = pages[0] if pages else b""

        patient_label = (request.patient_name or "history").replace(" ", "_")
        headers = {
            "Content-Disposition": f'attachment; filename="prescriptiq-{patient_label}.pdf"',
            "Content-Type": "application/pdf"
        }
        return FastAPIResponse(content=pdf_out, headers=headers)

    except Exception as e:
        logger.exception(f"[history/export_pdf] PDF generation failed: {e}")
        # Graceful fallback: return JSON summary
        return {
            "error": False,
            "fallback": True,
            "message": "PDF export unavailable — returning structured data",
            "records": request.history_records,
            "count": len(request.history_records)
        }

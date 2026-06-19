# routers/schedule.py
"""
POST /api/schedule/create
    Input: { medicines: [{ name, frequency, duration_days, food_instruction, dosage }] }
    Output: { schedule: [ScheduleEntry], refill_alert_date: "YYYY-MM-DD" }

GET /api/schedule/{prescription_id}
    Returns saved schedule for a prescription ID (in-memory store for demo, no DB persistence required)
"""
import logging
from datetime import date, timedelta
from typing import Optional, List, Dict
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException

logger = logging.getLogger("prescriptiq.schedule")
router = APIRouter(prefix="/schedule", tags=["schedule"])

# In-memory store for demo
schedules_store: Dict[str, dict] = {}

class MedicineInput(BaseModel):
    name: str
    dosage: str
    frequency: str
    duration_days: int
    food_instruction: Optional[str] = None

class ScheduleCreateRequest(BaseModel):
    session_id: Optional[str] = None
    start_date: Optional[str] = None
    medicines: List[MedicineInput]

class ScheduleEntry(BaseModel):
    medicine_name: str
    dosage: str
    time_of_day: str  # "morning" | "afternoon" | "evening" | "bedtime" | "as_needed"
    food_instruction: Optional[str] = None
    start_date: str   # ISO date
    end_date: str     # ISO date

class ScheduleResponse(BaseModel):
    schedule: List[ScheduleEntry]
    refill_alert_date: str
    medicines_count: int

def parse_frequency(notation: str) -> dict:
    """
    Parses prescription frequency notation case-insensitively.
    OD -> morning
    BD -> morning, evening
    TDS -> morning, afternoon, evening
    QID -> morning, afternoon, evening, bedtime
    SOS -> as_needed
    HS, NOCTE -> bedtime
    OW -> morning (once weekly)
    X-Y-Z -> morning, afternoon, evening based on parts
    """
    cleaned = notation.strip().upper()
    
    # Standard mappings
    mappings = {
        "OD": {"morning": True, "times": 1},
        "BD": {"morning": True, "evening": True, "times": 2},
        "TDS": {"morning": True, "afternoon": True, "evening": True, "times": 3},
        "QID": {"morning": True, "afternoon": True, "evening": True, "bedtime": True, "times": 4},
        "SOS": {"as_needed": True, "times": 0},
        "HS": {"bedtime": True, "times": 1},
        "NOCTE": {"bedtime": True, "times": 1},
        "OW": {"morning": True, "times": 1}
    }
    
    if cleaned in mappings:
        result = {
            "morning": False,
            "afternoon": False,
            "evening": False,
            "bedtime": False,
            "as_needed": False,
            "times": 0
        }
        result.update(mappings[cleaned])
        return result
        
    # Check X-Y-Z notation (e.g. 1-0-1, 1-1-1, 0-0-1)
    parts = cleaned.split("-")
    if len(parts) == 3:
        try:
            m_val = parts[0].strip() != '0'
            a_val = parts[1].strip() != '0'
            e_val = parts[2].strip() != '0'
            times = sum(1 for p in parts if p.strip() != '0')
            return {
                "morning": m_val,
                "afternoon": a_val,
                "evening": e_val,
                "bedtime": False,
                "as_needed": False,
                "times": times
            }
        except Exception as e:
            logger.warning(f"Error parsing X-Y-Z frequency: {e}")
            
    # Unrecognized fallbacks
    logger.warning(f"Unrecognized frequency notation: '{notation}'. Falling back to morning, times=1.")
    print(f"Warning: Unrecognized frequency notation '{notation}'.", flush=True)
    return {
        "morning": True,
        "afternoon": False,
        "evening": False,
        "bedtime": False,
        "as_needed": False,
        "times": 1,
        "unrecognized": True
    }

@router.post("/create", response_model=ScheduleResponse)
def create_schedule(request: ScheduleCreateRequest):
    """
    POST /api/schedule/create
    Creates and stores schedule entries from list of medicines.
    Calculates refill alert date based on earliest course end.
    """
    # Parse start_date
    start_date_str = request.start_date
    if start_date_str:
        try:
            start_dt = date.fromisoformat(start_date_str)
        except ValueError:
            start_dt = date.today()
    else:
        start_dt = date.today()
        
    schedule_entries = []
    earliest_refill_dt = None
    
    for med in request.medicines:
        freq_parsed = parse_frequency(med.frequency)
        duration = med.duration_days
        end_dt = start_dt + timedelta(days=duration)
        
        # Calculate refill date for this medicine: start_dt + duration - 2
        refill_dt = start_dt + timedelta(days=duration - 2)
        if earliest_refill_dt is None or refill_dt < earliest_refill_dt:
            earliest_refill_dt = refill_dt
            
        time_slots = []
        if freq_parsed.get("morning"):
            time_slots.append("morning")
        if freq_parsed.get("afternoon"):
            time_slots.append("afternoon")
        if freq_parsed.get("evening"):
            time_slots.append("evening")
        if freq_parsed.get("bedtime"):
            time_slots.append("bedtime")
        if freq_parsed.get("as_needed") or freq_parsed.get("times") == 0:
            time_slots.append("as_needed")
            
        # If no slot was somehow activated, default to morning
        if not time_slots:
            time_slots.append("morning")
            
        for slot in time_slots:
            schedule_entries.append(ScheduleEntry(
                medicine_name=med.name,
                dosage=med.dosage,
                time_of_day=slot,
                food_instruction=med.food_instruction,
                start_date=start_dt.isoformat(),
                end_date=end_dt.isoformat()
            ))
            
    # Default refill alert date if no medicines
    if earliest_refill_dt is None:
        earliest_refill_dt = start_dt
        
    response_data = {
        "schedule": schedule_entries,
        "refill_alert_date": earliest_refill_dt.isoformat(),
        "medicines_count": len(request.medicines)
    }
    
    # Store in-memory
    id_key = request.session_id or "default"
    schedules_store[id_key] = response_data
    
    return response_data

@router.get("/{prescription_id}")
def get_schedule(prescription_id: str):
    """
    GET /api/schedule/{prescription_id}
    Retrieves a stored schedule from memory.
    """
    if prescription_id in schedules_store:
        return schedules_store[prescription_id]
    
    # If not found under prescription_id, try "default"
    if "default" in schedules_store:
        return schedules_store["default"]
        
    raise HTTPException(status_code=404, detail=f"Schedule for prescription/session ID {prescription_id} not found.")

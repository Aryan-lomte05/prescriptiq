# Hussain — Backend Support
> PrescriptIQ | Kleos 2026

## Role Overview

Hussain owns the data infrastructure, API integration layer, and all supporting backend systems that Aryan's core pipeline depends on. While Aryan builds the AI/matching logic, Hussain ensures the data is clean, the APIs are wired to the frontend, and the non-AI backend services (schedule, profile, history) work reliably.

---

## Sprint Plan (24 Hours)

### Hour 0–3: Data Pipeline & Database Setup

**Task 1: SQLite database setup**

Set up all data tables Aryan's resolver will query:

```python
# scripts/setup_db.py
import sqlite3, json

def setup_medicines_db():
    conn = sqlite3.connect('data/prescriptiq.db')
    conn.execute('''CREATE TABLE IF NOT EXISTS medicines (
        id TEXT PRIMARY KEY,
        brand_name TEXT NOT NULL,
        brand_name_normalized TEXT NOT NULL,
        composition_json TEXT NOT NULL,  -- JSON array of {salt, strength}
        form TEXT,
        manufacturer TEXT,
        price_per_strip REAL,
        units_per_strip INTEGER,
        source TEXT DEFAULT 'Indian Medicine Dataset v2.1'
    )''')

    conn.execute('''CREATE TABLE IF NOT EXISTS jan_aushadhi (
        drug_code TEXT PRIMARY KEY,
        generic_name TEXT NOT NULL,
        salt_name TEXT NOT NULL,
        salt_normalized TEXT NOT NULL,
        strength TEXT,
        form TEXT,
        mrp_per_strip REAL,
        units_per_strip INTEGER,
        source TEXT DEFAULT 'PMBJP Catalog 2025'
    )''')

    conn.execute('''CREATE TABLE IF NOT EXISTS nppa_prices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        formulation_name TEXT,
        salt_name TEXT,
        salt_normalized TEXT NOT NULL,
        strength TEXT,
        form TEXT,
        ceiling_price_per_unit REAL NOT NULL,
        notification_number TEXT,
        effective_date TEXT,
        source TEXT DEFAULT 'NPPA IPDMS Schedule-I March 2025'
    )''')

    conn.execute('''CREATE TABLE IF NOT EXISTS kendra_locations (
        kendra_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        address TEXT,
        pincode TEXT,
        district TEXT,
        state TEXT,
        lat REAL,
        lng REAL
    )''')

    # Create indexes for fast lookup
    conn.execute('CREATE INDEX IF NOT EXISTS idx_medicines_normalized ON medicines(brand_name_normalized)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_ja_salt ON jan_aushadhi(salt_normalized)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_nppa_salt ON nppa_prices(salt_normalized)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_kendra_pincode ON kendra_locations(pincode)')
    conn.commit()
```

**Task 2: Seed database from normalized JSON files** (coordinate with Aryan — he produces the JSON, Hussain loads it into SQLite)

**Task 3: Pincode → coordinate lookup**
- Download India pincode-to-coordinate dataset (public, Kaggle)
- Build haversine distance function for kendra lookup:

```python
import math

def haversine(lat1, lon1, lat2, lon2) -> float:
    R = 6371  # Earth radius km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return R * 2 * math.asin(math.sqrt(a))

def find_nearest_kendra(pincode: str, db, n=3) -> list:
    # Get pincode centroid coordinates
    # Query all kendras
    # Return n nearest by haversine distance
```

---

### Hour 3–7: Non-AI Backend Services

**Task 4: Schedule Service**
```python
# routers/schedule.py
# Manages medicine reminders parsed from prescriptions

# POST /api/schedule/create
# Input: resolved medicines with frequency/duration
# Returns: schedule entries (date, time, medicine, dosage, food_instruction)

def parse_frequency(notation: str) -> dict:
    """
    Parses Indian prescription frequency notation:
    "1-0-1" → {morning: true, afternoon: false, evening: true, times: 2}
    "OD" → {morning: true, afternoon: false, evening: false, times: 1}
    "BD" → {morning: true, afternoon: false, evening: true, times: 2}
    "TDS" → {morning: true, afternoon: true, evening: true, times: 3}
    "QID" → 4 times daily
    """
    notation = notation.upper().strip()

    frequency_map = {
        "OD": {"morning": True, "afternoon": False, "evening": False, "times": 1},
        "BD": {"morning": True, "afternoon": False, "evening": True, "times": 2},
        "TDS": {"morning": True, "afternoon": True, "evening": True, "times": 3},
        "QID": {"morning": True, "afternoon": True, "evening": True, "night": True, "times": 4},
        "SOS": {"as_needed": True, "times": 0},
        "HS": {"morning": False, "afternoon": False, "evening": False, "bedtime": True, "times": 1},
    }

    if notation in frequency_map:
        return frequency_map[notation]

    # Parse "X-X-X" format
    parts = notation.split('-')
    if len(parts) == 3:
        return {
            "morning": parts[0] != '0',
            "afternoon": parts[1] != '0',
            "evening": parts[2] != '0',
            "times": sum(1 for p in parts if p != '0')
        }

    return {"morning": True, "times": 1}  # safe fallback
```

**Task 5: Prescription History Service**
```python
# routers/history.py

# POST /api/history/save
# Saves anonymized prescription record (no image, no patient PII)
# Input: resolved card data + patient-provided symptom context
# Returns: prescription_id (UUID)

# GET /api/history/{patient_session_id}
# Returns: list of prescription records for this session
# Note: History is primarily stored client-side (IndexedDB)
# This endpoint is optional cloud backup
```

**Task 6: PDF Card Generation**
```python
# lib/card_generator.py
# Uses ReportLab to generate the shareable transparency card PDF

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, Paragraph
from reportlab.lib.styles import getSampleStyleSheet

def generate_transparency_card_pdf(card_data: dict) -> bytes:
    """
    Generates a clean, patient-readable PDF with:
    - Header: date, symptoms, total cost summary
    - Per-medicine table: composition, NPPA ceiling, JA equivalent, saving
    - Nearest kendra per medicine
    - Allergy alerts section
    - Footer: disclaimer + data sources + version dates
    """
```

---

### Hour 7–12: API Integration Layer

**Task 7: Frontend ↔ Backend integration**
This is Hussain's primary coordination task. As Divyanshi/Atharva build screens, Hussain ensures:

- All API responses match the TypeScript interfaces exactly
- CORS is configured for the Antigravity dev server origin
- Error responses are structured (never raw Python tracebacks)
- Loading states are short enough to not feel laggy

```python
# Standard error response structure
{
    "error": true,
    "code": "DRUG_NOT_FOUND | OCR_FAILED | PARTIAL_MATCH",
    "message": "Human-readable explanation",
    "recoverable": true,
    "fallback_action": "manual_entry"
}
```

**Task 8: API response caching**
```python
# lib/cache.py
# In-memory cache for Groq responses during demo
# Prevents rate limit hits and speeds up repeated identical scans

import hashlib, time
from functools import wraps

_cache = {}

def cached_groq_call(ttl_seconds=3600):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            cache_key = hashlib.md5(str(args + tuple(sorted(kwargs.items()))).encode()).hexdigest()
            if cache_key in _cache:
                entry = _cache[cache_key]
                if time.time() - entry['timestamp'] < ttl_seconds:
                    return entry['result']
            result = await func(*args, **kwargs)
            _cache[cache_key] = {'result': result, 'timestamp': time.time()}
            return result
        return wrapper
    return decorator
```

---

### Hour 12–17: Testing & Mock Data

**Task 9: Integration tests**
```python
# tests/test_integration.py
# End-to-end tests for:
# - Full resolve pipeline (5 common medicines)
# - Cost projection accuracy
# - Nearest kendra lookup (test with Pune pincode 411001)
# - Schedule parsing (all frequency notations)
# - Allergy overlap detection
```

**Task 10: Mock data quality validation**
Run Aryan's 15-prescription validation suite and document:
- Brand-to-composition match rate: X%
- Jan Aushadhi coverage rate: Y%
- NPPA pricing coverage: Z%
- Average fuzzy match confidence for top 50 drugs

These numbers are presented to judges. Make them credible.

**Task 11: Demo data seed**
Seed 3 complete demo prescription records into the DB:
1. `demo_fever.json` — Paracetamol + Amoxicillin + Domperidone
2. `demo_hypertension.json` — Amlodipine + Atorvastatin + Metoprolol (allergy alert triggered)
3. `demo_diabetes.json` — Metformin + Glimepiride + Pantoprazole (long-term, 6-month cost demo)

---

### Hour 17–22: Deployment

**Task 12: Railway deployment**
```
# railway.toml
[build]
builder = "nixpacks"

[deploy]
startCommand = "uvicorn main:app --host 0.0.0.0 --port $PORT"
healthcheckPath = "/health"
restartPolicyType = "on_failure"
```

Ensure:
- `.env` with GROQ_API_KEY set in Railway dashboard
- SQLite database file included in deployment (it's small, fine for demo)
- `/health` endpoint returns 200 with version info
- API base URL shared with frontend team immediately after deployment

**Task 13: ngrok fallback**
Have ngrok ready as backup if Railway has issues during demo:
```bash
ngrok http 8000 --domain=prescriptiq.ngrok-free.app
```

---

### Hour 22–24: Demo Support

- Run the full demo flow end-to-end 3 times before presentation
- Time the OCR call — if > 5 seconds, pre-warm with a dummy request
- Cache the 3 demo prescriptions so live demo never hits cold API
- Have backup screenshots of each screen in case of network issues

---

## Key Files Hussain Owns

| File | Description |
|------|-------------|
| `backend/scripts/setup_db.py` | Database initialization |
| `backend/scripts/seed_data.py` | Load JSON datasets into SQLite |
| `backend/lib/kendra_lookup.py` | Haversine nearest kendra |
| `backend/lib/cache.py` | Groq response cache |
| `backend/lib/card_generator.py` | ReportLab PDF generation |
| `backend/routers/schedule.py` | Frequency parser + schedule service |
| `backend/routers/history.py` | Prescription history service |
| `data/pincode_coordinates.csv` | India pincode geocoding |

---

## Hussain's Judge Questions

1. "How do you handle no internet?" → Reference data is cached; OCR requires network (Groq). Graceful offline fallback for matching against cached data.
2. "Where is patient data stored?" → Profile in device IndexedDB only. Prescription images never persisted. History stored locally with optional backend sync.
3. "How fast is the API?" → Show response time logs. OCR < 4s, resolve < 2s.

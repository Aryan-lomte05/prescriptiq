# System.md — PrescriptIQ
> Architecture, Data Flow, API Design & Pipeline Specification | Kleos 2026

---

## 1. System Overview

PrescriptIQ is a three-tier system: a PWA frontend (Antigravity), a FastAPI backend (Python), and a normalized local data layer (SQLite + JSON). All AI inference runs through the Groq API. Patient data never leaves the device except for the prescription OCR image, which is sent to the backend once for processing and immediately discarded.

```
┌────────────────────────────────────────────────────────────────┐
│                    PATIENT DEVICE (PWA)                        │
│                                                                │
│  Antigravity PWA                                               │
│  ├── Intake (OCR / Voice / Manual)                             │
│  ├── Transparency Card                                         │
│  ├── Expenditure Dashboard                                     │
│  ├── Medicine Schedule + Reminders                             │
│  ├── Health Profile Vault (local IndexedDB)                    │
│  └── Prescription History (local IndexedDB)                    │
│                          │                                     │
│                          │ HTTPS                               │
└──────────────────────────┼─────────────────────────────────────┘
                           │
┌──────────────────────────▼─────────────────────────────────────┐
│                    FASTAPI BACKEND                             │
│                                                                │
│  /api/ocr          — Groq Vision → structured JSON             │
│  /api/voice        — Groq Whisper → symptoms JSON              │
│  /api/resolve      — Brand → Composition → Generic             │
│  /api/price        — NPPA ceiling lookup                       │
│  /api/frequency    — Symptom-drug pattern check                │
│  /api/card         — Assemble transparency card data           │
│                          │                                     │
│  ┌───────────────────────▼──────────────────────────────────┐  │
│  │              LOCAL DATA LAYER (SQLite)                   │  │
│  │  medicines.db       Jan Aushadhi catalog                 │  │
│  │  nppa_prices.db     Ceiling prices (935 formulations)    │  │
│  │  bodhi_symptoms.db  Symptom-drug ontology                │  │
│  │  kendra_locations.db Kendra directory (200 locations)    │  │
│  └──────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────┘
                           │
┌──────────────────────────▼─────────────────────────────────────┐
│                    GROQ API                                    │
│  whisper-large-v3-turbo    (voice transcription)               │
│  llama-4-scout-17b-16e     (OCR printed, symptom extraction)   │
│  llama-4-maverick          (OCR handwritten, complex RAG)      │
└────────────────────────────────────────────────────────────────┘
```

---

## 2. Core Pipeline

### 2.1 Prescription Processing Pipeline

```
INPUT: Image (camera) or Audio (voice) or Text (manual)
         │
         ├─ Image ──► /api/ocr
         │              └─ Preprocessing (OpenCV: CLAHE, deskew, denoise)
         │              └─ Groq Vision (strict JSON schema)
         │              └─ Confidence classification
         │
         ├─ Audio ──► /api/voice
         │              └─ Whisper Large v3 Turbo transcription
         │              └─ Symptom entity extraction (Llama JSON)
         │
         └─ Text ───► Direct parse

         ▼
    [Patient Correction UI]
    Low/medium confidence items shown for confirmation
    Illegible tokens: show image crop + text entry
         │
         ▼
    Confirmed medicine list + symptom context
         │
         ▼
    /api/resolve  (for each medicine)
         │
         ├─ Normalize brand name (lowercase, strip suffixes)
         ├─ Fuzzy match → Indian Medicine Dataset (RapidFuzz token_sort_ratio)
         ├─ Extract composition(s) + strength
         ├─ Normalize salt synonyms
         ├─ Lookup Jan Aushadhi catalog
         ├─ Lookup NPPA ceiling price
         ├─ Lookup symptom-drug frequency (BODHI/NHP)
         └─ Check patient allergy profile (passed as payload, never stored)
         │
         ▼
    /api/card
    Assemble full transparency card data object
    Return to frontend for rendering + PDF generation
```

---

## 3. API Specification

### POST /api/ocr
**Purpose**: Extract structured medicine list from prescription image

**Request**:
```json
{
  "image_base64": "string",
  "prescription_type": "printed | handwritten | mixed | unknown"
}
```

**Response**:
```json
{
  "medicines": [
    {
      "name": "Augmentin 625",
      "strength": "625mg",
      "form": "tablet",
      "frequency": "1-0-1",
      "duration": "5 days",
      "confidence": "high",
      "illegible": false,
      "raw_text": null
    }
  ],
  "prescription_type_detected": "printed",
  "overall_confidence": "high",
  "diagnostic_tests": [
    {
      "name": "CBC",
      "confidence": "high"
    }
  ]
}
```

**Error cases**:
- `prescription_not_detected`: Image does not appear to be a prescription
- `all_illegible`: No medicine names could be extracted with any confidence

---

### POST /api/voice
**Purpose**: Transcribe patient voice and extract symptom entities

**Request**:
```json
{
  "audio_base64": "string",
  "language": "hi | en | mr | auto"
}
```

**Response**:
```json
{
  "transcript": "मुझे बुखार और शरीर में दर्द है",
  "transcript_en": "I have fever and body pain",
  "symptoms": ["fever", "body pain"],
  "duration_mentioned": "2 days",
  "severity_mentioned": null,
  "confidence": "high"
}
```

---

### POST /api/resolve
**Purpose**: Full resolution pipeline for one or more medicines

**Request**:
```json
{
  "medicines": [
    {
      "name": "Augmentin 625",
      "strength": "625mg",
      "form": "tablet",
      "frequency": "1-0-1",
      "duration": "5 days"
    }
  ],
  "symptoms": ["fever", "body pain"],
  "patient_pincode": "411001",
  "allergy_profile": ["sulfa drugs", "aspirin"]
}
```

**Response**:
```json
{
  "results": [
    {
      "input_name": "Augmentin 625",
      "brand_match": {
        "matched_name": "Augmentin 625mg",
        "match_score": 0.97,
        "confidence": "high",
        "source": "Indian Medicine Dataset v2.1"
      },
      "composition": [
        { "salt": "Amoxicillin", "strength": "500mg" },
        { "salt": "Clavulanic Acid", "strength": "125mg" }
      ],
      "nppa": {
        "ceiling_price_per_strip": 142.50,
        "notification": "S.O. 1249(E)",
        "effective_date": "2025-03-25",
        "source": "NPPA IPDMS Schedule-I"
      },
      "jan_aushadhi": {
        "found": true,
        "generic_name": "Amoxicillin + Clavulanate 500+125mg",
        "drug_code": "JA-2847",
        "mrp_per_strip": 38.00,
        "source": "PMBJP Catalog v2025"
      },
      "nearest_kendra": {
        "name": "Jan Aushadhi Kendra, Deccan Gymkhana",
        "address": "Shop 4, FC Road, Pune 411004",
        "distance_km": 2.3,
        "pincode": "411004"
      },
      "cost_projection": {
        "course": { "branded": 285.00, "generic": 76.00, "saving": 209.00 },
        "monthly": { "branded": 855.00, "generic": 228.00, "saving": 627.00 },
        "six_months": { "branded": 5130.00, "generic": 1368.00, "saving": 3762.00 }
      },
      "symptom_frequency": {
        "frequency_percent": 72,
        "symptom_cluster": "fever + body pain",
        "context_note": "Prescribing patterns vary based on clinical examination, test results, and patient history not visible here.",
        "resolution_action": "Ask your pharmacist about this medicine's purpose and whether a generic equivalent is available.",
        "source": "BODHI Ontology v2.1 / NHP India"
      },
      "allergy_alerts": [],
      "schedule": {
        "times_per_day": 2,
        "morning": true,
        "afternoon": false,
        "evening": true,
        "duration_days": 5,
        "food_instruction": "Take with food"
      }
    }
  ],
  "data_disclaimer": "This information is derived from publicly available government data sources. It does not constitute medical advice or a recommendation to substitute any prescribed medicine."
}
```

---

### POST /api/card
**Purpose**: Generate PDF transparency card data

**Request**:
```json
{
  "prescription_id": "uuid",
  "resolved_medicines": [...],
  "patient_name": "optional",
  "date": "2026-06-18"
}
```

**Response**: PDF binary or base64 encoded card

---

## 4. Drug Matching Algorithm

```python
# Resolution pipeline (lib/matching/resolver.py)

from rapidfuzz import process, fuzz
import json, re

SALT_SYNONYMS = {
    "acetaminophen": "paracetamol",
    "paracetamol ip": "paracetamol",
    "amoxycillin": "amoxicillin",
    "amoxycillin trihydrate": "amoxicillin",
    "ibuprofen ip": "ibuprofen",
    "metformin hcl": "metformin",
    "metformin hydrochloride": "metformin",
    "atorvastatin calcium": "atorvastatin",
    "omeprazole magnesium": "omeprazole",
    # ... full dict in data/salt_synonyms.json
}

BRAND_SUFFIXES = [
    r'\s+\d+\s*mg', r'\s+\d+\s*mcg', r'\s+tablet[s]?',
    r'\s+capsule[s]?', r'\s+syrup', r'\s+injection',
    r'\s+xl$', r'\s+er$', r'\s+sr$', r'\s+od$', r'\s+plus$'
]

def normalize_brand_name(name: str) -> str:
    name = name.lower().strip()
    for suffix in BRAND_SUFFIXES:
        name = re.sub(suffix, '', name)
    return name.strip()

def normalize_salt(salt: str) -> str:
    key = salt.lower().strip()
    return SALT_SYNONYMS.get(key, key)

def resolve_brand(extracted_name: str, medicine_db: list) -> dict:
    normalized = normalize_brand_name(extracted_name)
    db_names = [m['name'].lower() for m in medicine_db]

    # Try exact match first
    exact_idx = next((i for i, n in enumerate(db_names) if n == normalized), None)
    if exact_idx is not None:
        return { "match": medicine_db[exact_idx], "score": 1.0, "confidence": "high" }

    # Fuzzy match
    result = process.extractOne(normalized, db_names, scorer=fuzz.token_sort_ratio)
    if result:
        match_str, score, idx = result
        confidence = "high" if score >= 80 else "medium" if score >= 60 else "low"
        return { "match": medicine_db[idx], "score": score/100, "confidence": confidence }

    return { "match": None, "score": 0, "confidence": "none" }
```

---

## 5. Cost Projection Algorithm

```python
# lib/pricing/cost_calc.py

def calculate_cost_projection(
    branded_price_per_strip: float,
    generic_price_per_strip: float,
    units_per_strip: int,
    doses_per_day: int,
    course_days: int
) -> dict:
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

REAL_WORLD_EQUIVALENTS = [
    (500, "one month of school fees"),
    (1200, "one LPG cylinder refill"),
    (3000, "three months of a child's school bus pass"),
    (5000, "a family's monthly grocery budget"),
    (10000, "six months of electricity bills for a small home"),
]

def humanize_saving(amount: float) -> str:
    closest = min(REAL_WORLD_EQUIVALENTS, key=lambda x: abs(x[0] - amount))
    return f"≈ {closest[1]}"
```

---

## 6. Groq Prompt Templates

### OCR Extraction Prompt
```
System: You are a prescription parsing assistant. Extract ONLY what is
written on the prescription. Return strict JSON matching this schema:
{
  "medicines": [{
    "name": "exact text as written",
    "strength": "e.g. 500mg or null",
    "form": "tablet|capsule|syrup|injection|drops|cream|null",
    "frequency": "e.g. 1-0-1 or OD or BD or TDS",
    "duration": "e.g. 5 days or null",
    "confidence": "high|medium|low",
    "illegible": false,
    "raw_text": null
  }],
  "diagnostic_tests": [{"name": "string", "confidence": "high|medium|low"}],
  "prescription_type": "printed|handwritten|mixed"
}
Rules:
- Set illegible:true and raw_text to what you see if a name cannot be read
- NEVER infer or add medicines not visibly present
- NEVER add diagnoses, recommendations, or clinical commentary
- Confidence: high=clearly readable brand name, medium=partial, low=guessed
```

### Symptom Extraction Prompt
```
System: Extract ONLY symptom and complaint mentions from the patient's
spoken description. Return strict JSON:
{
  "symptoms": ["string"],
  "duration_mentioned": "string or null",
  "severity_mentioned": "mild|moderate|severe or null",
  "body_parts_mentioned": ["string"]
}
Rules:
- Extract symptoms only — no diagnoses, no drug names, no recommendations
- If patient mentions a diagnosis (e.g. "the doctor said typhoid"),
  do NOT include it in symptoms — include only the patient's own complaints
```

---

## 7. Service Worker Strategy

```javascript
// public/sw.js
const CACHE_VERSION = 'v1.0.0';
const APP_SHELL = ['/','/_next/static/**','/manifest.json','/icons/**'];

const DATA_CACHE = [
  '/data/medicines.json',        // ~3MB — brand→composition DB
  '/data/jan-aushadhi.json',     // ~500KB
  '/data/nppa-prices.json',      // ~200KB
  '/data/kendra-locations.json', // ~150KB
  '/data/bodhi-symptom-drug.json' // ~300KB
];

// Strategy by resource type:
// App shell: Cache-first
// Medicine data: Cache-first (pre-cached on install, background update weekly)
// OCR API: Network-only (requires Groq)
// Voice API: Network-only (requires Groq)
// Resolve/Price API: Network-first with cache fallback
```

---

## 8. Frontend State Architecture

```typescript
// Global app state (no localStorage — PWA sandboxed)
interface AppState {
  // Current session
  currentPrescription: Prescription | null;
  currentSymptoms: string[];
  resolutionResults: ResolutionResult[];

  // Persisted (IndexedDB via idb-keyval)
  healthProfile: HealthProfile;
  prescriptionHistory: PrescriptionRecord[];
  medicineSchedule: ScheduleEntry[];

  // UI state
  isProcessing: boolean;
  ocrConfidence: 'high' | 'medium' | 'low' | null;
  correctionMode: boolean;
}

interface ResolutionResult {
  inputName: string;
  composition: Composition[];
  brandMatchScore: number;
  brandMatchConfidence: 'high' | 'medium' | 'low' | 'none';
  nppa: NPPAResult | null;
  janAushadhi: JanAushadhiResult | null;
  nearestKendra: KendraResult | null;
  costProjection: CostProjection;
  symptomFrequency: FrequencyResult | null;
  allergyAlerts: AllergyAlert[];
  schedule: ScheduleResult;
}
```

---

## 9. Sequence Diagrams

### Prescription Scan Flow
```
Patient      PWA          FastAPI       Groq API     Data Layer
   │          │               │              │             │
   │ [photo]  │               │              │             │
   ├─────────►│               │              │             │
   │          │ POST /api/ocr │              │             │
   │          ├──────────────►│              │             │
   │          │               │ vision call  │             │
   │          │               ├─────────────►│             │
   │          │               │◄─────────────┤             │
   │          │               │  JSON result │             │
   │          │◄──────────────┤              │             │
   │ [confirm medicines]       │              │             │
   │◄─────────┤               │              │             │
   │ [confirms/corrects]       │              │             │
   ├─────────►│               │              │             │
   │          │ POST /api/resolve             │             │
   │          ├──────────────►│              │             │
   │          │               ├──────────────────────────►│
   │          │               │◄──────────────────────────┤
   │          │               │  resolution + pricing      │
   │          │◄──────────────┤              │             │
   │ [transparency card]       │              │             │
   │◄─────────┤               │              │             │
```

---

## 10. Mock Data Coverage

All mock datasets include real-world supporting evidence:

| Dataset | Mock Size | Real Source | Coverage |
|---------|-----------|-------------|----------|
| Medicines DB | 2,000 brands | Indian Medicine Dataset (GitHub) | Top 20 therapeutic categories |
| Jan Aushadhi | 890 generics | PMBJP Catalog PDF (janaushadhi.gov.in) | All scheduled categories |
| NPPA Prices | 935 formulations | NPPA IPDMS (nppaipdms.gov.in, March 2025) | All Schedule-I formulations |
| Kendra Directory | 200 locations | PMBI kendra list | 10 major Indian cities |
| BODHI Symptoms | 50 clusters | eka.care BODHI ontology (open-source 2026) | Top 50 symptom presentations |
| Salt Synonyms | 150 entries | CDSCO formulations + manual curation | Common Indian brand/generic variants |

# CLAUDE.md — PrescriptIQ
> AI Collaboration Context for Kleos 2026 | Team: QuadCopters (Aryan, Divyanshi, Hussain, Atharva)

---

## Product Identity

**PrescriptIQ** is a post-consultation prescription transparency PWA built on the Antigravity framework. It translates publicly available drug pricing, generic availability, and prescribing frequency data into a patient-readable, actionable format — in the window between leaving the doctor and reaching the pharmacy.

It is **not** a diagnostic tool. It is **not** a doctor replacement. It is a public information layer that gives patients the vocabulary and context to make informed decisions about their prescription costs and medication adherence.

---

## What This Product Does (Strictly)

1. **OCR / Voice intake** of prescription (post-consultation, patient-initiated)
2. **Brand → Composition resolution** against Indian Medicine Dataset + CDSCO formulations
3. **Generic equivalent lookup** via Jan Aushadhi PMBJP catalog
4. **Price transparency** via NPPA IPDMS ceiling price registry
5. **Prescribing frequency context** — how commonly this drug/test appears for stated symptoms in public literature (BODHI ontology, NHP data)
6. **Allergy/sensitivity overlap check** against patient-declared profile (never auto-inferred)
7. **Cost projection** for prescribed vs. generic route across course duration, 30/90/180 days
8. **Medicine schedule + reminders** derived from parsed frequency/duration
9. **Prescription history & expenditure analytics** over time
10. **Shareable prescription transparency card** (PDF/image)

---

## What This Product NEVER Does

- Does NOT diagnose any condition
- Does NOT recommend taking or switching any medicine
- Does NOT tell the patient the doctor is wrong
- Does NOT generate clinical recommendations of any kind
- Does NOT use patient health data for any purpose other than local profile matching
- Does NOT call any third-party API with patient health data
- Does NOT store prescription images on any server

Every output is traceable to a public government data source. Every number carries a source citation.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Framework | Antigravity (PWA) |
| AI/ML | Groq API (Llama-4-Scout Vision + Whisper Large v3 Turbo) |
| Backend | FastAPI (Python) |
| Database | PostgreSQL (profiles, history) + SQLite (local medicine DB) |
| Drug Data | Indian Medicine Dataset (brand→composition) |
| Pricing Data | NPPA IPDMS Schedule-I (mock, versioned) |
| Generic Data | PMBJP Jan Aushadhi catalog (mock, versioned) |
| Symptom Data | BODHI ontology (eka.care, open-sourced 2026) + NHP India |
| Fuzzy Match | RapidFuzz (Python) |
| Notifications | Web Push API (PWA) |
| Reminders | Service Worker background sync |

---

## Groq Models in Use

| Task | Model | Notes |
|------|-------|-------|
| Prescription OCR (printed) | `llama-4-scout-17b-16e-instruct` (vision) | Structured JSON output only |
| Prescription OCR (handwritten) | `llama-4-maverick` (vision) | Higher capacity for ambiguous input |
| Symptom extraction from voice | `llama-4-scout-17b-16e-instruct` | JSON entity extraction |
| Voice transcription | `whisper-large-v3-turbo` | 216x realtime, multilingual |
| Combination pattern check | `llama-4-scout-17b-16e-instruct` | RAG over BODHI + NHP context |

---

## Core Legal & Ethical Constraints (Non-Negotiable)

These are hardcoded into the product narrative, the UI copy, and the API response format.

1. Every statistic surfaces with its source, data version date, and a grounding note explaining why it may not apply to this patient's specific clinical situation
2. Low-frequency or "unusual" signals are ALWAYS paired with a calm, non-confrontational resolution action (pharmacist, Jan Aushadhi helpline, next scheduled visit)
3. The allergy alert copy reads: "Contains composition overlapping with your declared profile" — never "unsafe for you" or "contraindicated"
4. No prescription image is retained server-side. OCR happens via API call; the image is not stored
5. Patient profile data is declared by the patient and stored locally by default
6. The product must never be described as a "doctor-checking" tool in any UI label, onboarding copy, or marketing material

---

## Prompt Engineering Standards

All Groq LLM calls use `response_format: { type: "json_object" }` and a strict system prompt defining the exact schema. Free-text fields are never permitted in extraction outputs. Confidence levels (`high`/`medium`/`low`) are mandatory fields. Illegible tokens return `{ "illegible": true, "raw_text": "..." }` rather than hallucinated names.

---

## Data Versioning Convention

All mock datasets carry:
```json
{
  "source": "NPPA IPDMS Schedule-I",
  "version": "March 2025",
  "url": "https://nppaipdms.gov.in",
  "last_updated": "2025-03-25",
  "formulations_covered": 935
}
```
This metadata is surfaced to the user on every price figure displayed.

---

## Narrative Tone (UI Copy Standard)

> "Your informed companion — not a second opinion, not a challenge. Just the public information that should have been readable all along."

- Plain language, maximum 10th-grade reading level
- No medical jargon unless immediately explained
- No alarmist language — statistics are presented with context
- Every low/odd signal has an explicit resolution action
- The doctor is never framed as wrong or adversarial

---

## Folder Structure (Antigravity PWA)

```
prescriptiq/
├── app/
│   ├── (auth)/
│   │   └── onboarding/
│   ├── dashboard/
│   ├── scan/
│   ├── profile/
│   ├── history/
│   ├── schedule/
│   └── transparency-card/
├── components/
│   ├── ui/              # Design system atoms
│   ├── prescription/    # OCR, correction, card
│   ├── medicine/        # Rows, matching, alerts
│   ├── charts/          # Expenditure, history
│   └── reminders/       # Schedule, push
├── lib/
│   ├── groq/            # All Groq API calls
│   ├── matching/        # Brand→composition→generic
│   ├── pricing/         # NPPA lookups, cost calc
│   ├── symptoms/        # BODHI/NHP ontology queries
│   └── profile/         # Allergy checks
├── data/
│   ├── medicines.json   # Indian Medicine Dataset (normalized)
│   ├── jan-aushadhi.json
│   ├── nppa-prices.json
│   ├── bodhi-symptom-drug.json
│   └── kendra-locations.json
├── public/
│   ├── manifest.json
│   ├── sw.js
│   └── icons/
└── docs/                # This folder
```

---

## Demo Flow (Hackathon Submission)

1. Open PWA installed on mobile
2. Voice intake: patient speaks symptoms in Hindi/English
3. Scan prescription (printed sample for demo)
4. Confirm OCR results — one item manually corrected to show correction flow
5. Transparency card loads — show composition, NPPA price, Jan Aushadhi match, symptom frequency
6. Navigate to Expenditure Dashboard — 6-month cost divergence chart
7. Activate medicine schedule — reminders set
8. Open Health Profile — show allergy alert triggered for one medicine
9. Show shareable PDF card

Total demo time: 4–5 minutes.

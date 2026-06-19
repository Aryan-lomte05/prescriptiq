# Requirements.md — PrescriptIQ
> Functional, Non-Functional, and Data Requirements | Kleos 2026

---

## 1. Problem Scope

Patients across India leave consultations with prescriptions they cannot evaluate. The gap between a doctor's authority and a patient's information access costs families thousands of rupees per episode and creates a systemic information asymmetry. PrescriptIQ fills this gap strictly as a publicly available information layer — not a clinical tool.

---

## 2. User Personas

### Primary: The Patient (Post-Consultation)
- Just received a prescription from a private practitioner or hospital OPD
- Is in the window between leaving the doctor and reaching the pharmacy
- May have limited health literacy; likely uses a smartphone, possibly in vernacular language
- Core need: understand what they were prescribed, what it costs, and whether a cheaper equivalent exists

### Secondary: The Caregiver
- Managing prescriptions for a family member (elderly parent, child)
- Needs the same transparency layer plus multi-profile management
- Core need: track expenditure and medication schedules across family members

### Tertiary: The Chronically Ill Patient
- On long-term medication (diabetes, hypertension, thyroid)
- Sees multiple doctors across time
- Core need: longitudinal prescription history, expenditure tracking, refill reminders

---

## 3. Functional Requirements

### FR-01: Prescription Intake
- **FR-01a**: System SHALL accept prescription input via camera capture (OCR)
- **FR-01b**: System SHALL accept prescription input via voice narration (Whisper transcription)
- **FR-01c**: System SHALL accept prescription input via manual text entry (fallback)
- **FR-01d**: System SHALL return structured JSON from OCR/voice: `{name, strength, form, frequency, duration, confidence, illegible}`
- **FR-01e**: System SHALL display a side-by-side correction UI for low-confidence or illegible tokens
- **FR-01f**: System SHALL never retain prescription images server-side
- **FR-01g**: System SHALL support printed AND handwritten prescriptions with differentiated model routing

### FR-02: Symptom Intake
- **FR-02a**: System SHALL accept symptom description via voice (Whisper) or text input
- **FR-02b**: System SHALL extract symptom entities from input via LLM with strict JSON schema
- **FR-02c**: System SHALL support symptom input in English, Hindi, and Marathi minimum
- **FR-02d**: System SHALL store symptom context per prescription session for frequency checks
- **FR-02e**: System SHALL NOT infer diagnosis from symptoms under any circumstances

### FR-03: Brand → Composition Resolution
- **FR-03a**: System SHALL resolve brand drug names to their salt/composition using Indian Medicine Dataset
- **FR-03b**: System SHALL use fuzzy matching (RapidFuzz, token_sort_ratio) with a minimum 80% threshold for high confidence
- **FR-03c**: System SHALL flag matches below 80% as low confidence, requiring user confirmation
- **FR-03d**: System SHALL normalize salt name variants using a curated synonym dictionary
- **FR-03e**: System SHALL handle multi-composition drugs (combination formulations) correctly
- **FR-03f**: System SHALL return match confidence, source, and data version on every resolution

### FR-04: Generic Equivalent Lookup
- **FR-04a**: System SHALL look up Jan Aushadhi PMBJP catalog for each resolved composition
- **FR-04b**: System SHALL match by normalized salt name, strength, and dosage form
- **FR-04c**: System SHALL display: generic name, Jan Aushadhi price, drug code, availability status
- **FR-04d**: System SHALL display nearest Jan Aushadhi Kendra using patient's pincode (no silent GPS)
- **FR-04e**: System SHALL explicitly state "No public generic found" when no match exists — never hide the row

### FR-05: NPPA Price Transparency
- **FR-05a**: System SHALL look up NPPA Schedule-I ceiling price for each prescribed drug
- **FR-05b**: System SHALL display ceiling price with source document date and NPPA notification reference
- **FR-05c**: System SHALL calculate price delta between prescribed branded price and NPPA ceiling
- **FR-05d**: System SHALL display data version and last-refresh date on every price figure

### FR-06: Prescribing Frequency Context
- **FR-06a**: System SHALL cross-reference each prescribed drug/test against BODHI ontology + NHP India for the session's symptom cluster
- **FR-06b**: System SHALL display frequency as: "Documented in X out of 100 public cases for [symptom cluster]"
- **FR-06c**: System SHALL immediately follow every frequency figure with a grounding note explaining clinical variability
- **FR-06d**: System SHALL provide a calm resolution action for every low-frequency signal (pharmacist, Jan Aushadhi helpline, next visit)
- **FR-06e**: System SHALL NOT use the words "unusual," "wrong," "incorrect," "unnecessary," or "concerning" in any user-facing output

### FR-07: Allergy / Sensitivity Alert
- **FR-07a**: System SHALL check each prescription composition against patient-declared sensitivities
- **FR-07b**: Alert copy SHALL read: "Contains [composition] which overlaps with your declared profile for [declared sensitivity]"
- **FR-07c**: Alert SHALL never read: "unsafe," "contraindicated," "do not take," or any clinical recommendation
- **FR-07d**: Allergy data SHALL be patient-declared only — never auto-inferred from prescription history
- **FR-07e**: Alert SHALL include resolution: "Mention this to your pharmacist or at your next consultation"

### FR-08: Cost Projection Dashboard
- **FR-08a**: System SHALL calculate total cost for prescribed route vs. generic route for: course duration, 30 days, 90 days, 180 days
- **FR-08b**: System SHALL display savings in rupees AND in real-world equivalent (e.g., "≈ 3 months of school fees")
- **FR-08c**: System SHALL display a line chart showing cumulative cost divergence over time
- **FR-08d**: System SHALL break down cost per medicine in a sortable table
- **FR-08e**: System SHALL show running lifetime savings total across all historical prescriptions

### FR-09: Medicine Schedule & Reminders
- **FR-09a**: System SHALL parse prescription frequency notation (1-0-1, OD, BD, TDS) into a daily schedule
- **FR-09b**: System SHALL parse prescription duration into end date
- **FR-09c**: System SHALL allow patient to activate push notifications for each medicine
- **FR-09d**: Each reminder notification SHALL include: medicine name, dosage, food instruction if present
- **FR-09e**: System SHALL send a refill alert 2 days before course completion, linking to Jan Aushadhi Kendra map
- **FR-09f**: System SHALL respect notification permission gracefully — never prompt more than once without user action

### FR-10: Health Profile Vault
- **FR-10a**: System SHALL allow patient to declare: allergies/sensitivities, chronic conditions, current long-term medications, blood group, age, weight
- **FR-10b**: Profile data SHALL be stored locally on device by default
- **FR-10c**: System SHALL display a shareable profile card suitable for showing at a new consultation
- **FR-10d**: Profile SHALL never be used for purposes other than local composition overlap checks
- **FR-10e**: System SHALL clearly state data storage location and usage on the profile screen

### FR-11: Prescription History & Analytics
- **FR-11a**: System SHALL maintain a timeline of all processed prescriptions with full transparency card data
- **FR-11b**: System SHALL display total documented spend vs. estimated generic equivalent spend across history
- **FR-11c**: System SHALL display most frequently prescribed compositions for this patient
- **FR-11d**: System SHALL display prescription frequency by month
- **FR-11e**: System SHALL allow export of full prescription history as PDF

### FR-12: Shareable Transparency Card
- **FR-12a**: System SHALL generate a single-page transparency card per prescription
- **FR-12b**: Card SHALL be exportable as PDF and shareable as image
- **FR-12c**: Card SHALL include for each medicine: name, composition, NPPA ceiling, Jan Aushadhi equivalent, nearest kendra, symptom frequency context, allergy flag if applicable
- **FR-12d**: Card SHALL include a permanent disclaimer: "This card presents public information only. It does not constitute medical advice or a recommendation to substitute any medicine."
- **FR-12e**: Every figure on the card SHALL carry its data source and version date

---

## 4. Non-Functional Requirements

### NFR-01: Performance
- Prescription OCR response: < 4 seconds for printed, < 7 seconds for handwritten
- Voice transcription: < 500ms for 30-second audio (Whisper Large v3 Turbo)
- Drug matching and card generation: < 2 seconds after OCR confirmation
- Dashboard load: < 1.5 seconds

### NFR-02: Accessibility
- Minimum WCAG AA compliance on all screens
- Minimum 4.5:1 contrast ratio on all body text
- Touch targets minimum 44×44px
- Voice input as primary alternative to touch/type

### NFR-03: Language Support
- English (default)
- Hindi (Devanagari)
- Marathi
- UI labels pre-translated; real-time translation not required for v1

### NFR-04: Legal & Ethical
- Zero clinical recommendations in any API response or UI surface
- Every factual claim traceable to a named public data source
- Prescription images never persisted server-side
- Patient health data never sent to third-party APIs
- Product must not be positioned as a diagnostic, therapeutic, or substitution tool

### NFR-05: Data Integrity
- All mock datasets must have supporting evidence cited to actual government sources
- Data version metadata mandatory on every drug price and generic availability figure
- Fuzzy match confidence score surfaced to user on all drug resolution outputs

### NFR-06: PWA Standards
- Installable on Android and iOS (manifest + service worker)
- Offline access to medicine/composition/pricing data after first load
- Push notification support via Web Push API
- App shell cached for < 1 second cold start on 4G

---

## 5. Data Requirements

### DR-01: Indian Medicine Dataset
- Source: junioralive/Indian-Medicine-Dataset (GitHub, scraped MedPlus)
- Fields required: `name`, `short_composition1`, `short_composition2`, `price`, `manufacturer`, `pack_size`
- Normalization: lowercase, stripped brand suffixes, composition synonym mapping

### DR-02: Jan Aushadhi PMBJP Catalog
- Source: janaushadhi.gov.in / PMBI catalog PDF
- Fields required: `drug_code`, `generic_name`, `salt_name`, `strength`, `form`, `mrp`
- Mock: Curated 500-drug CSV covering top 20 therapeutic categories

### DR-03: NPPA Schedule-I Ceiling Prices
- Source: nppaipdms.gov.in (935 formulations as of March 2025)
- Fields required: `formulation_name`, `salt_name`, `strength`, `form`, `ceiling_price_per_unit`, `notification_number`, `effective_date`
- Mock: 300-formulation CSV covering cardiovascular, antibiotics, analgesics, antidiabetics, GI

### DR-04: Jan Aushadhi Kendra Directory
- Source: PMBI kendra list (address + pincode)
- Fields required: `kendra_id`, `name`, `address`, `pincode`, `district`, `state`, `lat`, `lng`
- Mock: 200 kendras across 10 major cities with real geocoordinates

### DR-05: BODHI Symptom-Drug Ontology
- Source: eka.care BODHI open-source (2026)
- Fields required: `symptom`, `condition_cluster`, `associated_drugs`, `frequency_score`, `source_studies`
- Mock: Top 50 symptom clusters mapped to associated drug categories with frequency scores

### DR-06: Salt Synonym Dictionary
- Hand-curated: ~150 common Indian brand/generic salt name variants
- Examples: Paracetamol IP → Paracetamol, Amoxycillin → Amoxicillin, Metformin HCl → Metformin

---

## 6. Out of Scope (v1 Hackathon Build)

- Real-time doctor lookup or appointment booking
- Pharmacy inventory integration
- Insurance claim processing
- Telemedicine or doctor chat
- Blockchain anchoring (architecture designed for it, not implemented in v1)
- Full offline-first PWA (OCR requires connectivity; reference data cached)
- iOS push notifications (Web Push limited on iOS Safari in v1)

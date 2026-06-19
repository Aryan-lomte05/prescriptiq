# MASTER PROMPT — PrescriptIQ Full Build (Backend Run + World-Class Frontend)

Paste this entire prompt into Antigravity inside your actual project codebase (NOT a fresh/blank project — use the existing repo with the backend already in it).

---

## ⚠️ READ THIS FIRST — CRITICAL INSTRUCTIONS

1. **Do NOT scaffold a new/blank project.** Use the existing codebase as-is. If a `backend/` folder with FastAPI code already exists, work inside it — do not reinitialize, do not replace it with a starter template (e.g. do not give me a default Vite/Next.js starter page).
2. **Actually implement everything described below in full** — every screen, every component, every animation. Do not produce a thin/minimal/placeholder version and call it done. If something would normally take real effort (a chart, an animation, a multi-step flow), build the real thing, not a stub.
3. **Use real libraries for real problems**: Chart.js for all charts, GSAP for all animations and transitions. Do not hand-roll chart rendering or janky CSS-only animations when these libraries are already loaded.
4. **Before finishing, verify your own output**: re-read every requirement below and confirm it's actually present in what you built. If you skipped something due to time/scope, say so explicitly at the end rather than silently omitting it.

---

## PART 1 — Get the backend running

1. Locate the FastAPI backend in this codebase (likely in a `backend/` folder, containing `main.py`, `routers/`, `lib/`, `data/`, and a `requirements.txt`). If you can't find `requirements.txt`, search the repo for it before assuming it's missing.
2. Install all Python dependencies from `requirements.txt` (use a virtual environment if one isn't already active: `python -m venv venv && source venv/bin/activate` on Unix or `venv\Scripts\activate` on Windows, then `pip install -r requirements.txt`).
3. Check for a `.env` file or `.env.example` — if `GROQ_API_KEY` is required and missing, tell me explicitly what env vars need to be set rather than silently failing or faking responses.
4. Start the backend: `uvicorn main:app --reload --host 0.0.0.0 --port 8000` (adjust if `main.py` is in a subfolder, e.g. `uvicorn backend.main:app`).
5. Confirm it's actually running by hitting `/docs` (FastAPI auto-generated OpenAPI UI) and/or a `/health` endpoint if one exists. Report back the working base URL (e.g. `http://localhost:8000`).
6. If `requirements.txt` is missing entries that the code actually imports (check `main.py` and all `routers/`/`lib/` files for imports like `fastapi`, `uvicorn`, `groq`, `rapidfuzz`, `opencv-python-headless`, `Pillow`, `sqlalchemy`, `aiosqlite`, `reportlab`, `httpx`, `python-jose`, `python-multipart`), add the missing ones to `requirements.txt` and reinstall, rather than letting imports fail.
7. Configure CORS on the FastAPI app to allow requests from the frontend's dev origin (e.g. `http://localhost:3000` or `http://localhost:5173` depending on the frontend tooling) if this isn't already set up — check `main.py` for a `CORSMiddleware` block and add one if missing.

Confirm the backend is live and reachable before moving to Part 2. The frontend you build must call this real running backend — never fake/mock the API responses if the real backend is reachable.

---

## PART 2 — Build the world-class frontend

### Product context

PrescriptIQ is a post-consultation prescription transparency PWA. A patient leaves a doctor's consultation, scans or reads aloud their prescription, and the app shows them — using only public government data (NPPA price registry, Jan Aushadhi generic catalog, BODHI prescribing-frequency ontology) — what their medicines actually cost, whether a government-listed generic exists nearby, and calm contextual information about how commonly that medicine is documented for their symptoms. It is explicitly **not** a diagnostic tool, never tells the patient the doctor was wrong, and never recommends switching medicines — it only surfaces public information.

### Design quality bar

This must look and feel **better than well-funded consumer apps** — Flo Health, Revolut, Practo, Zepto-tier polish, genuinely competitive with products built by huge funded companies. Calm, trustworthy, warm, never clinical-cold, never alarming. Reference for tone (generous whitespace, large serif headline moments, soft confident motion) — study then exceed: https://quant-ai-health-bot.vercel.app — that reference is a marketing page with placeholder stats; you're building a real data-driven product, so make the functional depth *visible* through real motion and craft (charts that actually draw themselves, numbers that count up with proper easing, micro-haptics, tappable source citations) rather than more decoration.

### Design system (non-negotiable — implement as real CSS custom properties, actually load the fonts, do not substitute system fonts)

```css
:root {
  --color-primary: #01696f;
  --color-primary-light: #e8f4f4;
  --color-amber: #d97706;
  --color-amber-light: #fef3c7;
  --color-alert: #dc2626;
  --color-alert-light: #fef2f2;
  --color-success: #059669;
  --color-bg: #f7f6f2;
  --color-surface: #ffffff;
  --color-surface-2: #f9f8f6;
  --font-display: 'Instrument Serif', Georgia, serif;
  --font-body: 'Satoshi', 'Inter', sans-serif;
  --radius-card: 20px;
  --radius-button: 14px;
  --radius-chip: 9999px;
  --radius-input: 12px;
}
```
Set up a full parallel dark-mode token set (same variable names, dark-appropriate values, deep teal stays as accent, background goes warm near-black, never pure black). Load Instrument Serif from Google Fonts and Satoshi from Fontshare's CDN (`https://api.fontshare.com/v2/css?f[]=satoshi@400,500,700&display=swap`) via real `<link>` tags. Include Chart.js and GSAP via CDN (cdnjs.cloudflare.com).

- Deep teal = brand. Warm off-white background, never sterile hospital white.
- Amber = money/savings, always framed positively. Red reserved strictly for true system errors (network failure, total OCR failure) — never for allergy overlaps or low-frequency stats, which use amber/teal.
- Instrument Serif for headline moments only (card titles, big rupee figures, onboarding headlines). Satoshi/Inter everywhere else. Body text never below 16px, nothing anywhere below 12px.
- Generous spacing, 20px card radius, pill-shaped chips. Full dark-mode parity on every single screen.
- Build these atom components first and compose every screen from them — no ad-hoc one-off styling anywhere: `Button` (primary/secondary/ghost/destructive), `Card`, `Badge`/`Chip`, `Input` (with label + error state), `MedicineRow`, `ConfidenceTag` (HIGH/MEDIUM/LOW with icon), `SourceTag` (tappable, shows source + version date), `AlertBanner`.

### Confidence/state visual language (use this exact mapping everywhere a match result appears)

| State | Visual | Copy |
|---|---|---|
| High confidence, matched | Green check | "Matched to public database" |
| Medium confidence, matched | Teal magnifier | "Approximate match — please verify" |
| Low / unmatched | Amber warning | "Not found in current dataset — manual entry suggested" |
| Declared-profile overlap | Amber dot (never red) | "Composition overlaps with your declared profile" |
| No generic listed | Grey info | "No Jan Aushadhi equivalent listed for this composition" |

### Tone of voice (enforce in every screen, including empty/error/loading states)

Calm. Empowering. The doctor is never wrong, never adversarial. No diagnosis language, ever.

| Never write | Write instead |
|---|---|
| "Unusual prescription" | "Documented in X/100 public cases" |
| "Your doctor may have overcharged" | "NPPA-listed ceiling: ₹X" |
| "Take this generic instead" | "Publicly listed equivalent found" |
| "This drug is unsafe for you" | "Overlaps with your declared profile" |
| "Warning: concerning combination" | "Note: combination context available" |
| "Cheaper option available" | "Generic equivalent listed in Jan Aushadhi catalog" |

Permanent disclaimer (footer of every transparency card, profile export, and PDF — use verbatim):
> "PrescriptIQ presents publicly available information from NPPA, PMBJP, and published healthcare literature. It does not provide diagnosis, clinical recommendations, or medicine substitution guidance. Always consult a licensed medical practitioner for healthcare decisions."

Resolution actions always point to a pharmacist or the Jan Aushadhi helpline (**1800-180-8080**) — never frame anything as confronting the doctor.

### API contract — wire the frontend to the real backend from Part 1, do not mock these unless the backend call genuinely fails

```
POST /api/ocr      { image_base64, prescription_type } → { medicines[], overall_confidence, diagnostic_tests[] }
POST /api/voice     { audio_base64, language: hi|en|mr|auto } → { transcript, transcript_en, symptoms[], duration_mentioned, severity_mentioned, confidence }
POST /api/resolve   { medicines[], symptoms[], patient_pincode, allergy_profile[] } →
                     { results[]: { input_name, brand_match, composition[], nppa, jan_aushadhi,
                       nearest_kendra, cost_projection{course,monthly,three_months,six_months},
                       symptom_frequency{frequency_percent, context_note, resolution_action},
                       allergy_alerts[] }, data_disclaimer }
POST /api/card      { prescription_id, resolved_medicines, patient_name?, date } → PDF binary/base64
POST /api/schedule/create, GET/POST /api/history
```
All app state besides the active intake session lives in IndexedDB (`idb-keyval`) — health profile, prescription history, medicine schedule. No localStorage. Prescription images are never persisted client- or server-side, even temporarily.

### Full screen map — build every one of these completely

**1. Onboarding (3 slides, skippable)** — Custom SVG illustrations (no stock photos, no emoji-as-art). Slide 1: "Your prescription, explained." Slide 2: "Save thousands a year." Slide 3: "Your data, your device." A confidently designed (not small-print) beat on what the tool does NOT do, before the CTA. Smooth GSAP slide transitions, dot pagination.

**2. Home Dashboard** — Greeting + active prescription count. **Next Dose** widget (most prominent element, Taken/Skip actions). **Savings this month** (amber, animated Chart.js mini sparkline). Primary CTA "+ Scan Prescription." Recent prescriptions (last 2-3). Bottom nav: Home / Scan / Schedule / Profile / History, Scan tab elevated/floating as the primary action.

**3. Symptom Intake** (its own screen, runs before every new scan) — "Tell us what brought you to the doctor today — in your own words." Voice (breathing-animation mic, live transcript) or text. Symptom chips appear and animate in as extracted, editable. Never asks for a diagnosis.

**4. Prescription Scan** — Three tabs: Photo (camera viewfinder mockup + guide-frame overlay, teal pulse "Reading your prescription…" processing state), Voice (mic + live transcript), Manual (autocomplete medicine entry, always available, surfaced prominently on any failure).

**5. Correction Screen** (mandatory trust checkpoint) — Per-medicine card: extracted fields, ConfidenceTag. LOW/illegible items show an image-crop placeholder beside an editable text field. Step counter. Should feel meticulous and reassuring.

**6. Transparency Card — the hero screen.** Must feel like a beautifully designed personal document. Header with date/symptom context/medicine count and the big saving figure in Instrument Serif. Per-medicine expandable cards: composition + SourceTag, branded vs generic price side by side with their own SourceTags, nearest kendra + distance, symptom-frequency line with a tappable "What does this mean?" expansion using this exact copy:
> "Based on publicly available prescribing data, this medicine is commonly documented for [symptom cluster]. Prescribing decisions depend on examination findings, test results, and your full medical history — information only your doctor has. If you have questions, ask your pharmacist or note it for your next visit."

Allergy banner (amber, never red), exact pattern: "[Medicine] contains [composition]. This overlaps with your declared profile for [sensitivity]. Mention this to your pharmacist or note it for your next consultation." Unmatched medicines shown explicitly, never hidden. Bottom actions: View Cost Breakdown / Set Reminders / Share Card (PDF + WhatsApp-shareable image, both ending in the disclaimer).

**7. Cost Expenditure Dashboard** — KPI row (Prescribed/Generic/You Could Save across course/30d/3mo/6mo). Chart.js cost-divergence line chart: branded coral `#f87171` vs generic teal `#01696f`, both starting at 0, animated draw-on-load, hover tooltips. Time-period tabs trigger a GSAP ease-out-cubic count-up/down on the headline saving number — this is the single most important delight moment in the app. Real-world-equivalent muted subtext. Sortable per-medicine breakdown table.

**8. Prescription History** — Month-grouped timeline, teal dot = generic match found, amber = none. Sticky running-savings banner. Tap → full transparency card. Analytics: Chart.js monthly spend stacked bar, most-prescribed compositions as pill chips.

**9. Medicine Schedule** — Horizontal 7-day calendar strip, today highlighted teal. Time-grouped dose list; tap circle → fills + strikethrough via GSAP + `navigator.vibrate(50)`. Streak counter chip ("4-day streak 🔥"). Per-medicine settings drawer: reminder toggle, time picker, snooze options, refill-alert toggle linked to nearest kendra.

**10. Health Profile Vault** — Collapsible sections (Sensitivities & Allergies first/open by default — drives every alert in the app), Current Long-term Medicines, Chronic Conditions, Basic Info, Emergency Contact. Permanent on-screen privacy note verbatim:
> "All profile data is stored on your device. It is used only to check your declared sensitivities against publicly available composition data. Nothing is shared without your explicit action."

"Share Profile Card" generates a one-page doctor-facing summary, exportable as PDF/image, footed with "Generated by PrescriptIQ from patient-declared information only. This is not a clinical document."

### PWA requirements (build alongside every screen, not as an afterthought)

- `manifest.json`: name PrescriptIQ, theme `#01696f`, background `#f7f6f2`, standalone display, portrait orientation, maskable 512 icon, health/medical category.
- Service worker: cache-first for app shell + reference JSON datasets, network-only for `/api/ocr` and `/api/voice`, network-first-with-fallback for resolve/price.
- Web Push for dose reminders + refill alerts (2 days before course end). Permission requested exactly once, only after the first successful scan — never on first open.
- Capture `beforeinstallprompt`, custom non-intrusive install banner shown after that same first-scan milestone.
- Skeleton loaders everywhere, never spinners. Every empty state illustrated with calm specific copy. Every error state fully designed with a recoverable next action, never a raw message.
- Multilingual UI labels: English default, Hindi + Marathi minimum.
- Test and ship at 375px viewport, 44×44px minimum touch targets, 4.5:1 minimum contrast, full dark-mode parity across all 10 screens.

### Final self-check before you finish

Go back through every section above and confirm: real fonts loaded (not system fallback), real Chart.js charts (not hand-drawn), real GSAP animations (not instant/CSS-only), all 10 screens actually built (not stubbed), dark mode works everywhere, backend from Part 1 is actually being called (not mocked), and the disclaimer/copy rules are followed exactly as written. List anything you weren't able to fully complete, with the reason, instead of silently leaving it out.

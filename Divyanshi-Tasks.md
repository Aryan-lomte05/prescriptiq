# Divyanshi — Team Lead, UI/UX Design
> PrescriptIQ | Kleos 2026

---

## Role Overview

Divyanshi leads the product vision and owns the UI/UX layer end-to-end. The design quality of PrescriptIQ is a primary differentiator — this product must feel like Flo meets a serious health transparency tool. Award-winning does not mean flashy; it means every micro-interaction, every empty state, every loading state, and every piece of copy has been deliberately designed.

The product's entire ethical argument is also a design argument: the way information is framed, the tone of copy, and the anxiety-resolution pattern are all UI/UX decisions with legal and ethical weight.

---

## Design Philosophy for PrescriptIQ

**Reference apps**: Flo Health (calm, personal, trustworthy), Practo (clean medical UI), Zepto (instant micro-interactions), Revolut (financial data made beautiful)

**Tone keywords**: Calm. Empowering. Trustworthy. Personal. Never clinical. Never alarming.

**Design system**:
- **Primary color**: Deep teal (`#01696f`) — health, calm, trust
- **Background**: Warm off-white (`#f7f6f2`) — not sterile hospital white
- **Accent**: Soft amber for cost savings callouts (money = warm, positive)
- **Typography**: `Satoshi` (Fontshare) — clean, modern, warm body; `Instrument Serif` for headline moments (Prescription Card title, large saving amounts)
- **Spacing**: Generous — this is personal health data, it should breathe
- **Radius**: Generous (16px cards) — approachable, not rigid
- **Dark mode**: Full support — many users in low-light clinic waiting areas

---

## Sprint Plan (24 Hours)

### Hour 0–2: Design System + Component Library

**Task 1: Design Token Setup**
Set up design tokens in Antigravity. These must be defined first — everything else derives from them.

```css
:root {
  /* Brand colors */
  --color-primary: #01696f;         /* Deep teal */
  --color-primary-light: #e8f4f4;   /* Teal wash — for card backgrounds */
  --color-amber: #d97706;           /* Savings callouts */
  --color-amber-light: #fef3c7;     /* Amber wash */
  --color-alert: #dc2626;           /* Allergy alerts (use sparingly) */
  --color-alert-light: #fef2f2;     /* Alert wash */
  --color-success: #059669;         /* Confirmed match, found */

  /* Surfaces */
  --color-bg: #f7f6f2;
  --color-surface: #ffffff;
  --color-surface-2: #f9f8f6;
  --color-border: oklch(from var(--color-text) l c h / 0.10);

  /* Typography */
  --font-display: 'Instrument Serif', Georgia, serif;
  --font-body: 'Satoshi', 'Inter', sans-serif;

  /* Radius */
  --radius-card: 20px;
  --radius-button: 14px;
  --radius-chip: 9999px;
  --radius-input: 12px;
}
```

**Task 2: Atom Components**
Build these first. All other screens compose from these:
- `<Button>` — primary (teal fill), secondary (teal outline), ghost, destructive
- `<Card>` — with and without shadow variant
- `<Badge>` / `<Chip>` — success, warning, alert, neutral, confidence levels
- `<Input>` — text, with label, with error state, with leading icon
- `<MedicineRow>` — the core repeating unit (see screen 3)
- `<ConfidenceTag>` — HIGH / MEDIUM / LOW with color + icon
- `<SourceTag>` — small, tappable, shows data source + version date
- `<AlertBanner>` — allergy alert, styled distinctly from error states

---

### Hour 2–5: Core Screens (Intake Flow)

**Screen 1: Onboarding (3 slides)**

Slide 1:
- Large illustration (prescription with magnifying glass)
- Headline: "Your prescription, explained"
- Body: "Scan your prescription after your consultation. We'll tell you what's in it, what it costs, and where to find affordable alternatives."

Slide 2:
- Illustration: price tags with rupee signs
- Headline: "Save thousands a year"
- Body: "Government-listed generic equivalents exist for most branded medicines. We'll show you the difference."

Slide 3:
- Illustration: shield icon with person
- Headline: "Your data, your device"
- Body: "Your health profile never leaves your phone unless you choose to share it."

**CTA**: "Let's start" → Health Profile setup (optional, can skip)

---

**Screen 2: Home / Dashboard**

This is the hub screen. Layout:

```
┌─────────────────────────────────────┐
│  Good morning, Priya  🌿            │
│  [Active prescriptions: 2]          │
├─────────────────────────────────────┤
│  NEXT DOSE                          │
│  ┌──────────────────────────────┐   │
│  │ Metformin 500mg              │   │
│  │ Tonight at 9:00 PM           │   │
│  │ [✓ Taken] [Skip]             │   │
│  └──────────────────────────────┘   │
├─────────────────────────────────────┤
│  YOUR SAVINGS THIS MONTH            │
│  ₹1,240  ┌─────────────────────┐   │
│  saved   │ [mini line chart]   │   │
│           └─────────────────────┘   │
├─────────────────────────────────────┤
│  [+ Scan Prescription]  ← Primary CTA│
├─────────────────────────────────────┤
│  RECENT                              │
│  [Prescription from 14 Jun]         │
│  [Prescription from 02 Jun]         │
└─────────────────────────────────────┘
```

Key UX decisions:
- Next dose widget is the most prominent element after greeting
- Savings callout uses amber color — money, positive
- Single primary CTA: scan prescription
- Bottom navigation: Home / Scan / Schedule / Profile / History

---

**Screen 3: Scan & Intake**

Three entry modes selectable via tab:
```
[📷 Photo]  [🎤 Voice]  [✏️ Manual]
```

**Photo tab**:
- Full-width camera viewfinder with overlay guide frame
- "Place prescription within the frame" helper text
- Auto-capture on edge detection or manual shutter button
- Processing state: animated teal pulse with "Reading your prescription..."

**Voice tab**:
- Large animated microphone button (breathing animation while recording)
- Live transcript appears below in real-time as Whisper processes
- Symptom chips appear as extracted: "Fever" ✕  "Body pain" ✕
- Toggle: "Also describe what brought you to the doctor today" — optional but encouraged

**Manual tab**:
- Add medicine rows manually with auto-complete from medicines.json
- For patients who want to type it out or correct an illegible prescription

**Correction Screen** (post-OCR):
This is a critical trust screen. Show:
```
┌──────────────────────────────────────┐
│ ← Back    Confirm medicines     (1/3)│
├──────────────────────────────────────┤
│ We extracted these from your         │
│ prescription. Please verify.         │
├──────────────────────────────────────┤
│ [Photo crop of this medicine line]   │
│                                      │
│ ✏️  Augmentin 625mg                  │
│    Tablet · 1-0-1 · 5 days          │
│    Confidence: HIGH ●                │
│                           [✓ Correct]│
├──────────────────────────────────────┤
│ ✏️  ??? (illegible)                  │
│    [image crop]                      │
│    Type medicine name: [_________]   │
│                           [→ Next]   │
└──────────────────────────────────────┘
```

Illegible items show the actual image crop so the patient can read it and type the name. This is the safety net for handwriting failures.

---

### Hour 5–10: Transparency Card (The Hero Screen)

This is THE product. It should feel like receiving a beautifully designed personal document.

**Screen 4: Prescription Transparency Card**

```
┌──────────────────────────────────────┐
│ ← Back     Prescription Card   [PDF]│
├──────────────────────────────────────┤
│ June 18, 2026 · Fever + Body pain    │
│ 3 medicines · Est. ₹840 this course  │
│ Generic route: ₹210 · Save ₹630 💚  │
├──────────────────────────────────────┤
│ MEDICINES (3)                        │
│                                      │
│ ┌──────────────────────────────────┐ │
│ │ Augmentin 625mg      ● HIGH      │ │
│ │ Amoxicillin 500mg +             │ │
│ │ Clavulanic Acid 125mg           │ │
│ │                                  │ │
│ │ BRANDED          GENERIC         │ │
│ │ ₹142.50/strip    ₹38/strip       │ │
│ │ [NPPA ↗]         [Jan Aushadhi ↗]│ │
│ │                                  │ │
│ │ 📍 JA Kendra, FC Road  2.3 km    │ │
│ │                                  │ │
│ │ ℹ️ Seen in 72/100 public cases    │ │
│ │    for fever + body pain         │ │
│ │    [What does this mean? ▼]      │ │
│ └──────────────────────────────────┘ │
│                                      │
│ ⚠️ PROFILE ALERT (if applicable)     │
│ [Allergy banner]                     │
├──────────────────────────────────────┤
│ [View Cost Breakdown]                │
│ [Set Reminders]                      │
│ [Share Card]                         │
└──────────────────────────────────────┘
```

**The "What does this mean?" expansion** is how you handle the anxiety-resolution pattern. When tapped:
```
"Based on publicly available prescribing data, this medicine
is commonly documented for fever and body pain.

Prescribing decisions depend on examination findings,
test results, and your full medical history — information
only your doctor has.

If you have questions, ask your pharmacist or note it
for your next visit."
```

Tone: calm, explanatory, no drama. Every frequency number has this expansion available.

**Allergy Banner**:
```
┌──────────────────────────────────────────┐
│ ⚠️  PROFILE NOTE                         │
│ Augmentin 625mg contains Amoxicillin.    │
│ This overlaps with your declared profile │
│ for Penicillin sensitivity.              │
│                                          │
│ Mention this to your pharmacist or note  │
│ it for your next consultation.           │
└──────────────────────────────────────────┘
```

Style: amber background, not red. Red implies danger/emergency. Amber says "pay attention."

---

### Hour 10–14: Cost Dashboard + History

**Screen 5: Cost Breakdown**

The visual centerpiece. Two line charts:
1. **Cumulative cost over time** — two lines diverging (branded in coral, generic in teal)
2. **Per-medicine cost bar** — grouped bars, branded vs generic

Summary card at top:
```
┌────────────────────────────────┐
│  If generic route followed     │
│  ₹10,560   saved over 6 months │
│  ≈ 3 months of school fees     │
└────────────────────────────────┘
```

Time selector: [Course] [30 Days] [3 Months] [6 Months]

When time period changes, animate the numbers counting up/down. This is the Flo "delight in the details" moment.

**Screen 6: Prescription History**

Timeline layout (like Flo's cycle history):
```
JUNE 2026
  ● Fever + Body pain · 14 Jun · ₹840 branded / ₹210 generic

MAY 2026
  ● Hypertension check · 28 May · ₹1,200 / ₹340
  ● Gastric · 03 May · ₹560 / ₹120

TOTAL SAVED (If generic): ₹3,890
```

Each entry taps to full transparency card.
Analytics section below timeline: bar chart of monthly spend, most prescribed compositions.

---

### Hour 14–18: Schedule + Reminders (Flo-style)

**Screen 7: Medicine Schedule**

Calendar strip at top (horizontal scroll), below it today's schedule:

```
[Mon] [Tue] [Wed] [Thu✓] [Fri] [Sat] [Sun]
                    18

TODAY — JUNE 18

8:00 AM
  ○ Metformin 500mg    with food
  ○ Pantoprazole 40mg  30 min before food

2:00 PM
  ○ Metformin 500mg    with food

9:00 PM
  ○ Metformin 500mg    with food
  ○ Amlodipine 5mg
```

Tap to mark taken. Taken state: filled circle + strikethrough.
Missed state: hollow red circle (not alarm red — muted).
Streak counter: "4-day streak 🔥" — dopamine mechanic.

**Reminder Settings per medicine**:
- Toggle on/off
- Time adjustment
- Snooze options (5 min, 15 min, 1 hour)
- Refill alert toggle

---

### Hour 18–22: Health Profile Vault

**Screen 8: Health Profile**

Flo-style personal data entry. Sections:

**Sensitivities & Allergies** (most important — drives alerts)
- Add as chips: [+ Penicillin] [+ Aspirin] [+ Sulfa drugs]
- Each chip tappable to add detail notes

**Current Long-term Medicines**
- Running medications (beyond current prescription)
- Used for combination context in future scans

**Conditions**
- Declared conditions: Diabetes, Hypertension, Thyroid, etc.
- Provides context for symptom-drug frequency checks

**Basic Info**
- Age, blood group (optional but useful for doctor sharing)

**Share Profile Card** button → generates a one-page summary the patient can show a new doctor. This is the "doctor companion" mode — completely opt-in.

At top of screen, permanent note:
> "This information stays on your device. It's used only to check prescribed medicines against your declared profile."

---

### Hour 22–24: Polish Pass

**Critical polish items** (in priority order):

1. **Loading states** — every screen that fetches data has a skeleton loader, not a spinner
2. **Empty states** — no history? Show: "Scan your first prescription to start tracking" with illustration
3. **Transition animations** — screen transitions via CSS view transitions, card expand animations
4. **Error states** — OCR failure, network timeout, no match found — all designed, never raw error text
5. **Haptic feedback** — on medicine marked as taken, on successful scan
6. **Typography consistency audit** — no text smaller than 12px, body always 16px
7. **Dark mode pass** — verify all screens in dark mode
8. **Mobile-only test** — tap every interactive element on 375px viewport

---

## Copy Standards Divyanshi Enforces

Every piece of UI copy must be reviewed against these rules before ship:

| ❌ Never write | ✅ Write instead |
|----------------|-----------------|
| "Unusual prescription" | "Documented in X/100 public cases" |
| "Your doctor may have overcharged" | "NPPA-listed ceiling: ₹X" |
| "Take this generic instead" | "Publicly listed equivalent found" |
| "This drug is unsafe for you" | "Overlaps with your declared profile" |
| "Warning: concerning combination" | "ℹ️ Note: combination context available" |
| "Cheaper option available" | "Generic equivalent listed in Jan Aushadhi catalog" |

---

## Handoff to Atharva

Divyanshi and Atharva split screens by complexity:

**Divyanshi owns**: Onboarding, Home, Scan (all 3 modes), Correction screen, Transparency Card, Allergy Banner component

**Atharva owns**: Cost Dashboard + charts, History timeline, Schedule, Profile Vault, Settings

The component library (Task 2) is shared. Both implement against the same token file. All copy passes through Divyanshi's review before ship.

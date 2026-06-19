# Atharva — UI/UX Frontend
> PrescriptIQ | Kleos 2026

## Role Overview

Atharva owns the data-heavy frontend screens: the Expenditure Dashboard with charts, Prescription History timeline, Medicine Schedule, and Health Profile Vault. He also owns the Antigravity PWA setup, manifest, service worker, and push notification implementation. His screens must match the design system Divyanshi establishes in the first two hours.

---

## Critical First Step (Hour 0–1): Sync with Divyanshi

Before writing any screen code, get from Divyanshi:
- Token CSS file (colors, fonts, spacing, radius)
- Component library (Button, Card, Badge, Input, MedicineRow, ConfidenceTag, SourceTag, AlertBanner)
- Figma/Excalidraw screen specs

Every screen Atharva builds must use the shared tokens. No hardcoded colors, no ad-hoc font sizes.

---

## Sprint Plan (24 Hours)

### Hour 0–2: PWA Foundation

**Task 1: Antigravity PWA setup**
```json
// public/manifest.json
{
  "name": "PrescriptIQ",
  "short_name": "PrescriptIQ",
  "description": "Your prescription, explained. Public information layer for post-consultation transparency.",
  "start_url": "/",
  "display": "standalone",
  "orientation": "portrait",
  "theme_color": "#01696f",
  "background_color": "#f7f6f2",
  "icons": [
    { "src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png" },
    { "src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
  ],
  "categories": ["health", "medical"],
  "screenshots": [
    { "src": "/screenshots/transparency-card.png", "sizes": "390x844", "type": "image/png" }
  ]
}
```

**Task 2: Service Worker (next-pwa or custom)**
```javascript
// public/sw.js - Cache strategy
const MEDICINE_DATA = [
  '/data/medicines.json',
  '/data/jan-aushadhi.json',
  '/data/nppa-prices.json',
  '/data/kendra-locations.json',
  '/data/bodhi-symptom-drug.json'
];

// Pre-cache medicine data on install
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open('medicine-data-v1').then(cache => cache.addAll(MEDICINE_DATA))
  );
});
```

**Task 3: Push Notification Setup (Web Push API)**
```typescript
// lib/notifications/push.ts

export async function requestNotificationPermission(): Promise<boolean> {
  if (!('Notification' in window)) return false;
  if (Notification.permission === 'granted') return true;
  if (Notification.permission === 'denied') return false;

  // Only ask once — critical UX rule
  const permission = await Notification.requestPermission();
  return permission === 'granted';
}

export function scheduleReminder(
  medicineName: string,
  dosage: string,
  foodInstruction: string | null,
  scheduledTime: Date
) {
  const now = new Date();
  const delay = scheduledTime.getTime() - now.getTime();
  if (delay <= 0) return;

  setTimeout(() => {
    if (Notification.permission !== 'granted') return;
    new Notification(`Time for ${medicineName}`, {
      body: `${dosage}${foodInstruction ? ' · ' + foodInstruction : ''}`,
      icon: '/icons/icon-192.png',
      badge: '/icons/badge-72.png',
      tag: `med-${medicineName}-${scheduledTime.getTime()}`,
      renotify: false
    });
  }, delay);
}

export function scheduleRefillAlert(
  medicineName: string,
  courseEndDate: Date,
  janAushadhiKendra: string
) {
  const alertDate = new Date(courseEndDate);
  alertDate.setDate(alertDate.getDate() - 2);  // 2 days before end

  const delay = alertDate.getTime() - Date.now();
  if (delay <= 0) return;

  setTimeout(() => {
    new Notification(`${medicineName} — refill in 2 days`, {
      body: `Generic equivalent available at ${janAushadhiKendra}`,
      icon: '/icons/icon-192.png',
      tag: `refill-${medicineName}`
    });
  }, delay);
}
```

---

### Hour 2–7: Cost Expenditure Dashboard

This is Atharva's showcase screen. It must be visually excellent.

**Task 4: Cost comparison chart**

Use Chart.js or Recharts. The chart must:
- Show two lines: Branded (coral `#f87171`) and Generic (teal `#01696f`)
- X-axis: time (days 0 → 180)
- Y-axis: cumulative cost in rupees
- The two lines start at 0, diverge visibly — the gap is the savings
- Animate on load (draw from left to right)
- Tooltip on hover: "Day 30: Branded ₹855 / Generic ₹228 / Saving ₹627"

```typescript
// components/charts/CostDivergenceChart.tsx

const chartData = {
  labels: [0, 5, 30, 90, 180],  // days
  datasets: [
    {
      label: 'Branded Route',
      data: [0, branded_course, branded_30, branded_90, branded_180],
      borderColor: '#f87171',
      backgroundColor: 'rgba(248, 113, 113, 0.1)',
      fill: true,
      tension: 0.4
    },
    {
      label: 'Generic Route',
      data: [0, generic_course, generic_30, generic_90, generic_180],
      borderColor: '#01696f',
      backgroundColor: 'rgba(1, 105, 111, 0.1)',
      fill: true,
      tension: 0.4
    }
  ]
};
```

**Savings Summary Card** (above the chart):
```
┌─────────────────────────────────────────┐
│  Over 6 months, generic route saves:    │
│                                         │
│  ₹10,560                                │  ← Instrument Serif, 48px, teal
│  ≈ 3 months of school fees              │  ← Muted, 14px
│                                         │
│  [Course] [30 Days] [3 Months] [6 Months]│  ← Tab selector
└─────────────────────────────────────────┘
```

When tab changes, animate the number with a count-up effect:
```typescript
function animateNumber(from: number, to: number, duration: number, onUpdate: (val: number) => void) {
  const start = performance.now();
  const update = (time: number) => {
    const progress = Math.min((time - start) / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 3);  // ease-out cubic
    onUpdate(Math.round(from + (to - from) * eased));
    if (progress < 1) requestAnimationFrame(update);
  };
  requestAnimationFrame(update);
}
```

**Per-medicine breakdown table** (below chart):
Sortable columns: Medicine | Branded/strip | Generic/strip | Course saving | 6M saving

---

### Hour 7–11: History Timeline

**Task 5: Prescription history screen**

Flo-style timeline grouped by month:
```typescript
// Group prescriptions by month
const grouped = prescriptions.reduce((acc, rx) => {
  const monthKey = format(rx.date, 'MMMM yyyy');
  if (!acc[monthKey]) acc[monthKey] = [];
  acc[monthKey].push(rx);
  return acc;
}, {});
```

Each prescription entry:
```
[●] Fever + Body pain                    14 Jun
    Branded: ₹840   Generic: ₹210
    Saved: ₹630  →   [View Card]
```

The `●` dot is teal for "generic available" and amber for "no match found." This creates instant visual pattern recognition over time.

Running total banner (sticky at top of screen):
```
If generic route: total saved ₹3,890 across 5 prescriptions
```

Analytics section below timeline:
- Monthly spend bar chart (branded vs generic, stacked)
- Most prescribed compositions (top 5, pill-shaped chips)

---

### Hour 11–15: Medicine Schedule

**Task 6: Schedule screen**

**Calendar strip** (horizontal scroll, 7 days visible):
```typescript
// Show Mon-Sun, current day highlighted in teal
// Days with all doses taken: checkmark
// Days with missed doses: dot (muted, not alarming)
// Past days: muted; today: full teal; future: outlined
```

**Today's schedule** (sorted by time):
```
8:00 AM
├── [○] Metformin 500mg · with food
└── [○] Pantoprazole 40mg · 30 min before food

2:00 PM
└── [○] Metformin 500mg · with food

9:00 PM
├── [○] Metformin 500mg · with food
└── [○] Amlodipine 5mg
```

Tap circle → animate to filled ✓ → haptic feedback (`navigator.vibrate(50)`)

Streak counter component:
```typescript
// lib/schedule/streak.ts
export function calculateStreak(history: DoseRecord[]): number {
  // Count consecutive days where all scheduled doses were taken
  // Returns streak count for display
}
// Displayed as: "4-day streak 🔥" in an amber chip
```

**Medicine settings drawer** (tap medicine name):
- Toggle reminder on/off
- Adjust time (time picker)
- Snooze default (5 min / 15 min / 1 hour)
- Refill alert toggle with kendra link

---

### Hour 15–19: Health Profile Vault

**Task 7: Profile screen**

Structured in collapsible sections (like Flo's health data entry):

**Sensitivities & Allergies** (drives allergy alerts — most important):
```typescript
// Chip input: type to add, tap ✕ to remove
// Options suggest from common sensitivities:
const COMMON_SENSITIVITIES = [
  "Penicillin", "Sulfa drugs", "Aspirin/NSAIDs", "Codeine",
  "Tetracyclines", "Fluoroquinolones", "ACE inhibitors",
  "Iodine/Contrast dye", "Latex"
];
```

**Share Profile Card** (tap to generate):
One-page summary card for showing to a new doctor:
```
HEALTH PROFILE — [Patient Name]
Date: June 18, 2026

Declared Sensitivities: Penicillin, Aspirin
Chronic Conditions: Type 2 Diabetes, Hypertension
Current Medications: Metformin 500mg BD, Amlodipine 5mg OD
Blood Group: O+
Age: 52 | Weight: 68kg

Generated by PrescriptIQ from patient-declared information only.
This is not a clinical document.
```

The card can be shared as image or PDF.

---

### Hour 19–22: Home Dashboard + Navigation

**Task 8: Home screen** (coordinate with Divyanshi — she may partially own this)

Bottom navigation bar:
```
[🏠 Home] [📷 Scan] [📅 Schedule] [👤 Profile] [📜 History]
```

Scan tab is center, slightly elevated — primary action.

Home screen widgets (Atharva implements logic, Divyanshi reviews layout):
- Next dose card (pulls from schedule service)
- Monthly savings counter (animated, amber color)
- Recent prescriptions (last 2, with quick-view)

---

### Hour 22–24: PWA Polish + QA

**Task 9: Install prompt handling**
```typescript
// Capture the beforeinstallprompt event
let deferredPrompt: BeforeInstallPromptEvent | null = null;

window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  deferredPrompt = e;
  showInstallBanner(); // Show non-intrusive "Add to Home Screen" banner
});
```

Show install banner after the patient completes their first scan — not on first visit. This is the natural "oh I want this again" moment.

**Task 10: Final QA checklist**
- [ ] All screens work at 375px (iPhone SE)
- [ ] All touch targets ≥ 44px
- [ ] Dark mode verified on all screens
- [ ] No screen has a spinner where a skeleton loader should be
- [ ] Notification permission asked only once, gracefully
- [ ] Chart animations work on mobile
- [ ] Number count-up animation works on cost dashboard
- [ ] Install prompt appears after first scan completion
- [ ] PDF export works on mobile
- [ ] Voice input works on mobile Chrome + Safari

---

## Key Files Atharva Owns

| File | Description |
|------|-------------|
| `public/manifest.json` | PWA manifest |
| `public/sw.js` | Service worker + cache strategy |
| `app/dashboard/` | Home screen |
| `app/history/` | Timeline + analytics |
| `app/(costs)/` | Expenditure dashboard + charts |
| `app/schedule/` | Medicine schedule + reminders |
| `app/profile/` | Health profile vault |
| `components/charts/` | Chart.js/Recharts components |
| `lib/notifications/` | Push notification + reminder service |
| `lib/schedule/` | Frequency parser, streak calculator |

---

## Atharva's Judge Questions

1. "Why PWA and not a native app?" → Installable, no App Store friction, works on both Android and iOS, shareable via link, zero install barrier for low-digital-literacy users — critical for the target demographic
2. "How do reminders work offline?" → setTimeout-based reminders set at schedule creation time; they persist through browser sessions as long as the PWA is installed
3. "How does the cost chart help?" → It translates abstract rupee figures into a visual — the two diverging lines make the lifetime cost of branded vs generic immediately legible to any patient

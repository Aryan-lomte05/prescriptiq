# Adherence Timeline Component Specification (History/Recent Prescriptions)

To maintain design continuity between the Home Dashboard and the History screens in PrescriptIQ, this document outlines the styling and structural visual pattern for past prescriptions (courses).

## Component Structure

Each past prescription row is divided into two distinct vertical parts:

```
+-----------------------------------------------------------+
| [Row Header]                                              |
| Medicine Name(s) · Date Range (Duration)               ➔ |
|                                                           |
| [Adherence Dot-Strip]                                     |
| ●  ○  ●  ●  ●  ○  ●  ●  ●                                  |
+-----------------------------------------------------------+
```

1. **Header (Top Part):**
   * Displays medicine names, followed by the formatted start/end dates and the course duration in parentheses.
   * Example: `Amoxicillin 500mg · May 27 – Jun 5 (10 days)`
   * Layout: Flex row aligning title to the left and a trailing icon (e.g. `ChevronRight` size 18, color `var(--color-text-light)`) to the right.
   * Action: Tapping the row navigates to that prescription's corresponding `/card` Transparency Card.

2. **Adherence Dot-Strip (Bottom Part):**
   * Displays a horizontal array of status dots (exactly one dot for each day of the course duration).
   * Spacing: Small padding, flex wrap enabled to handle longer durations cleanly on 320px screens.

## Design Tokens & Status Mappings

Please strictly use the following color variables:

* **Teal Dot (Marked Taken):**
  * CSS Class: `.adherence-dot--teal`
  * Styling: `background: var(--color-primary);`
  * Meaning: The patient successfully marked their dose as taken on this course day.

* **Hollow/Grey Dot (Missed / Not Marked):**
  * CSS Class: `.adherence-dot--grey`
  * Styling: `background: transparent; border: 1.5px solid var(--color-border);`
  * Meaning: The dose was missed or not marked as taken by the patient. (Calm visual styling to prevent alarmist framing).

* **Amber Dot (Refill Reminder Alert Triggered):**
  * CSS Class: `.adherence-dot--amber`
  * Styling: `background: var(--color-amber);`
  * Meaning: The day the system triggered an automated refill notification helper.

## Component CSS

```css
.recent-card {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: 16px;
  padding: 16px;
  cursor: pointer;
  transition: all var(--transition-base);
  gap: 12px;
}

.recent-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  width: 100%;
}

.recent-card-title {
  font-size: 0.9rem;
  font-weight: 700;
  color: var(--color-text-main);
  line-height: 1.4;
  font-family: var(--font-body);
}

.adherence-timeline {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  align-items: center;
}

.adherence-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex-shrink: 0;
}

.adherence-dot--teal {
  background: var(--color-primary);
}

.adherence-dot--grey {
  background: transparent;
  border: 1.5px solid var(--color-border);
}

.adherence-dot--amber {
  background: var(--color-amber);
}
```

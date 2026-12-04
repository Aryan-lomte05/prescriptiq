# CLAUDE.md — PrescriptIQ

Context for AI assistants working in this repo. The README covers setup and deployment.

## Product

A free web app (PWA) for patients in India, used between the doctor's room and the pharmacy counter. From a photo, voice note or typed names it shows:
- the salt (composition) of each medicine;
- the Jan Aushadhi product with exactly the same composition;
- per-tablet prices, and the cost of the course when the dose is written;
- other brands with the same composition;
- overlaps with sensitivities the patient has declared.

It is a public-information layer, not a clinical tool.

## Hard rules

- Never diagnose, never recommend taking, stopping or switching a medicine, and never frame the doctor as wrong. The app states facts and points to the pharmacist or doctor.
- Never present a guess as fact. When a name is ambiguous, misspelt, or the source may be missing a salt, the API sets `needs_confirmation` with a `confirm_reason`, and the app asks a one-tap question.
- Jan Aushadhi "equivalent" means every salt and strength match, in the same form group and release class (`drugdb.find_generic`). A different strength is never called a match.
- Compare prices per unit (tablet / ml / g), never per strip. Never show a missing price as ₹0.
- Project cost only when frequency is written (`doses_per_day`); never assume a dose.
- Sensitivity wording: "contains X, which overlaps with the sensitivity you declared". Never "unsafe" or "contraindicated".
- Privacy: no prescription images or audio are stored; checks and sensitivities stay on the device; no analytics.
- Zero cost: free tiers only (Vercel Hobby, Groq free API). No paid services.

## Architecture

- `backend/` FastAPI, sync `def` endpoints for CPU work, async for Groq calls.
  - `lib/drugdb.py`: resolver over a read-only SQLite DB (`data/drugs.db`, built by `scripts/build_drug_db.py` from `data/medicines.json` and `data/jan_aushadhi.json`).
  - `lib/druglex.py`: pure normalisation (brand split, salt synonyms, strength keys, pack parsing).
  - `lib/groq_client.py`: one vision call per photo, Whisper for audio, JSON mode for every structured call. Default model `qwen/qwen3.8-27b`. The free tier allows about 1000 output tokens a minute, so keep `max_tokens` under 900.
  - The API returns **codes, not sentences** (`confirm_reason`, `match_status`, `composition_status`, source `id`s).
- `frontend/` React 19 + Vite.
  - All wording lives in `src/i18n/en.js` and `hi.js`; Hindi is lazy-loaded.
  - Screens other than Home are lazy routes (`src/screens/load.js`).
  - Storage is local (`src/lib/store.js`).
- `api/index.py` + `vercel.json`: one Vercel project serving the static app and the API on the same origin.

## Design language

The back of a medicine strip: brushed-foil background (`--foil`), navy ink, teal (`--action`) only for actions, perforation dots as the only divider. Status colours carry meaning and are used for nothing else: `--save` green, `--check` amber, `--overlap` red. The font is Anek Latin/Devanagari (variable width). Motion is limited to the hero strip flip, the savings count-up, and responses to taps. Respect `prefers-reduced-motion`.

## Commands

```bash
cd backend && python -m pytest -q     # API + resolver tests (Groq mocked)
cd frontend && npm run lint && npm run build
vercel deploy --prod                  # from the repo root, needs backend/data/drugs.db
```

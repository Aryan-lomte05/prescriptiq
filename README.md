# PrescriptIQ

**Know your medicine before you reach the counter.**

Photograph a prescription, read it aloud, or type the names. PrescriptIQ shows the salt in each medicine, the Jan Aushadhi product with exactly the same composition, and what each costs per tablet. It's free, needs no sign-up, and works in English and Hindi.

Live: **https://prescriptiq-chi.vercel.app**

## What it does

1. **Reads the names.** From a photo or a voice note (Groq: a Qwen vision model and Whisper), or typed with suggestions from 2.4 lakh brands. Every line is shown for review before anything is looked up.
2. **Finds the salt.** Each brand is matched to its composition. If a name could mean several products, looks misspelt, or the source data may be missing a salt, the app asks the patient instead of guessing.
3. **Compares the price.**
   - A Jan Aushadhi product counts as the same only when every salt and strength match, in the same form and release type.
   - Prices are compared per tablet, ml or gram, never per strip.
   - The cost of the course is shown only when the dose is written on the prescription.
   - Other brands with the same composition are listed with their price range.
4. **Points out overlaps** with sensitivities the patient has declared, plus a short list of well-known combinations to mention to a pharmacist.

## What it does not do

It never diagnoses, never tells anyone to change a medicine, and never frames the doctor as wrong. Every number comes from a public list and is labelled with its source.

## Privacy

- Photos and audio are sent to Groq to be read, then discarded. They are never stored.
- Past checks and declared sensitivities stay in the browser (IndexedDB and localStorage).
- Sensitivities are sent with each lookup and never stored on the server.
- No accounts, no analytics, no ads.

## Data

| Source | What | Notes |
|---|---|---|
| [A–Z Medicine Dataset of India](https://www.kaggle.com/datasets/shudhanshusingh/az-medicine-dataset-of-india) | 2,42,392 brands with salts, MRP and pack size | Community-compiled from pharmacy listings. Lists at most two salts per brand, so the app asks the patient to check the strip when a third may exist. |
| [PMBJP product list](https://janaushadhi.gov.in) | 2,089 Jan Aushadhi products and MRPs | Fetched June 2026. |
| `backend/data/known_interactions.json` | A short curated list of well-known combinations | Labelled as incomplete in the app. |

## Project layout

```
frontend/   React 19 + Vite PWA (screens, i18n in src/i18n/en.js and hi.js)
backend/    FastAPI: /api/ocr, /api/voice/prescribe, /api/resolve, /api/resolve/search, /api/health
  lib/        drugdb.py (resolver), druglex.py (name/strength normalisation), groq_client.py
  scripts/    build_drug_db.py (raw data -> data/drugs.db)
  tests/      pytest, Groq mocked
api/index.py  Vercel entry point for the backend
```

## Run locally

Needs Python 3.12+, Node 22+ and a free [Groq API key](https://console.groq.com).

```bash
pip install -r backend/requirements-dev.txt
cp backend/.env.example backend/.env           # add GROQ_API_KEY
cd backend && python scripts/build_drug_db.py  # ~12 s, writes data/drugs.db
python -m uvicorn main:app --port 8000

cd ../frontend && npm ci && npm run dev        # http://localhost:5173 (proxies /api)
```

Tests: `cd backend && python -m pytest -q`. Lint: `cd frontend && npm run lint`.

Without a Groq key, typed lookup still works and the photo and voice options are hidden.

## Deploy

One Vercel project serves the static app and the API function from the same origin (see `vercel.json`). The medicine database is built locally and uploaded with the CLI:

```bash
vercel env add GROQ_API_KEY production
vercel env add ENV production        # value: production
vercel deploy --prod
```

Everything runs on free tiers: Vercel Hobby and Groq's free API.

WhatsApp intake (`backend/routers/whatsapp.py`) is optional. It turns on only when `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `PUBLIC_BASE_URL` are set; otherwise the endpoint returns 404.

## Licence

MIT. See [LICENSE](LICENSE).

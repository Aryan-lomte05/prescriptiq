# PrescriptIQ Voice Intake Channel Summary

This document summarizes the architecture, design choices, deliverables, and metrics for the **PrescriptIQ Voice Intake Channel**.

## 1. Deliverables Summary
- **Flask Webhook Server (`voice_channel/voice_app.py`)**: A production-ready webhook application exposing Twilio-compliant endpoints:
  - `/voice`: The greeting entry point that welcomes the caller in Hindi/English and starts recording prescription audio.
  - `/handle-recording`: Downloads the audio clip from Twilio in-memory, calls the Gemini 2.5 Flash API to transcribe and parse prescription details into structured JSON, and Gathers a 6-digit postal pincode.
  - `/handle-pincode`: Runs the medical resolution pipeline (brand lookup, generic equivalence, NPPA price caps, nearby Kendra lookup, and BODHI symptom frequency), formats a comprehensive Hindi/English spoken response, filters it through a strict compliance filter, and generates natural-sounding TTS audio.
  - `/serve-audio`: Serves synthesized audio bytes directly from memory.
- **SQLite Database (`voice_channel/database.py` & `voice_channel/voice_intake.db`)**: Local transactional database schemas containing:
  - `call_sessions`: Tracks Caller IDs, verbatim and translated transcripts, overall confidence, body parts/symptoms, and raw/parsed medicine listings.
  - `resolution_log`: Audits completed resolutions including input names, matched brand names, NPPA ceiling prices, Jan Aushadhi equivalents/MRPs, course projections/savings, and the nearest Kendra's name.
- **Verification Suites**:
  - `voice_channel/test_libs.py`: Verifies shared algorithms including phonetic normalization, database matching, cost calculators, symptom cluster mapping, and local allergy helper checks.
  - `voice_channel/test_voice_app.py`: Standardizes Flask endpoint routing, database inputs, low-confidence skipping, compliance-gate fallbacks, and TTS mocks.

---

## 2. Compliance and Safety Boundaries

We strictly adhere to all constraints defined by the system requirements:

1. **NO WhatsApp Integration**:
   - The WhatsApp message and visual prescription card delivery mechanism has been completely excised.
   - The user receives a voice-only experience. Spoken output answers the inquiry directly, and the call terminates gracefully.
   
2. **NO Mock Allergy Checking**:
   - We do not run check comparisons against fabricated allergy profiles.
   - Instead, the voice app bypasses the allergy lookup and explicitly says: *"Allergy checks need your saved profile in the app"* to instruct the caller to refer to the PWA for allergy screening.

3. **NO Outbound Dialer / Bargaining Engines**:
   - PrescriptIQ remains an inbound-only information lookup channel.
   - There is no bargaining or discount negotiation logic (which is present in Logistey but omitted here).

4. **NO Silent Low-Confidence Guessing**:
   - If Gemini reports a medicine with `confidence: "low"` or `illegible: true`, the system bypasses database queries for that medicine.
   - Instead, it appends a prompt asking the patient to repeat the drug name slowly: *"Hum dawa [Medicine Name] ko thik se nahi samajh sake. Kripya is dawa ka naam dobara dhire bolkar koshish karein."*

5. **Strict Banned Phrase Compliance Gate**:
   - Before passing the synthesized response block to ElevenLabs, the final combined text is validated against a list of banned medical-advice phrases (e.g. `switch to`, `contraindicated`, `you should`, `unsafe`, `dangerous`).
   - If any banned phrase is found, the system halts TTS generation, logs a warning, and falls back to a safe, static legal disclaimer: *"Hum aapki prescription ka vivaran taiyar nahi kar sake. Kripya app me check kijiye. This card presents public information only. It does not constitute medical advice."*

---

## 3. In-Memory Security and Privacy

- **Zero-Disk Audio Buffer Policy**:
  - Twilio audio files are downloaded directly into a memory buffer (`bytes` objects).
  - No temporary `.wav` or `.mp3` files are ever written to the local disk.
  - As soon as the Gemini multimodal call returns, the audio buffer is explicitly garbage-collected (`del audio_bytes`).
  - Synthesized ElevenLabs speech is cached in-memory and popped (`audio_cache.pop(session_id)`) as soon as Twilio downloads the audio stream, ensuring transient data is destroyed immediately.

---

## 4. Latency Analysis

The execution pipeline runs sequentially with the following expected latency breakdown:

| Step | Operation | Description | Latency (Est.) |
|:---|:---|:---|:---|
| **1** | **Twilio Download** | Fetches the recorded `.wav` file from Twilio CDN over HTTP. | 0.2s – 0.5s |
| **2** | **Gemini 2.5 Parse** | Passes the audio bytes to Gemini 2.5 Flash for JSON transcription. | 1.5s – 3.0s |
| **3** | **SQLite Lookups** | Performs lookups across multiple database tables (Jan Aushadhi, NPPA, Kendras). | 0.02s – 0.05s |
| **4** | **ElevenLabs TTS** | Synthesizes the final hindi/english response to natural speech. | 0.8s – 1.5s |
| **Total**| **End-to-End Latency**| **Total response latency before speech begins on Twilio.** | **2.5s – 5.0s** |

*Note: In the event of a timeout or ElevenLabs API failure, the app immediately falls back to Twilio's native TTS (`resp.say()`), ensuring zero downtime.*

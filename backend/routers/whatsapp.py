# routers/whatsapp.py
"""
Optional WhatsApp bot (Twilio). Disabled unless TWILIO_* env vars are set.

Twilio's WhatsApp sandbox is free for testing; production messaging is paid,
so the web app never depends on this.

Flow
  photo / voice note -> OCR or Whisper -> resolve -> reply with a text card
  medicines that need confirmation are listed with numbers; the patient can
  reply "1 Dolo 650" to correct, "remove 2", or "done".

Security
  * Every request must carry a valid X-Twilio-Signature (set
    PUBLIC_BASE_URL to the exact public URL Twilio calls).
  * Phone numbers are never logged in clear text.
  * Media is downloaded into memory, processed, and discarded.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import os
import time

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response

from lib import drugdb
from lib.groq_client import call_ocr, extract_prescription_from_transcript, transcribe_audio
from lib.ocr_utils import BadImage, prepare_image_base64
from lib.reference import JA_HELPLINE, kendra_search_url

logger = logging.getLogger("prescriptiq.whatsapp")
router = APIRouter(prefix="/webhook/whatsapp", tags=["whatsapp"])

SESSION_TTL = 30 * 60
_sessions: dict[str, tuple[float, dict]] = {}
NUM = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]


def _enabled() -> bool:
    return bool(os.getenv("TWILIO_ACCOUNT_SID") and os.getenv("TWILIO_AUTH_TOKEN"))


def _who(number: str) -> str:
    return hashlib.sha256(number.encode()).hexdigest()[:10]


def _twiml(text: str) -> Response:
    from twilio.twiml.messaging_response import MessagingResponse
    r = MessagingResponse()
    r.message(text)
    return Response(content=str(r), media_type="application/xml")


def _session(number: str, data: dict | None = None) -> dict | None:
    now = time.time()
    for k in [k for k, (t, _) in _sessions.items() if now - t > SESSION_TTL]:
        _sessions.pop(k, None)
    if data is not None:
        _sessions[number] = (now, data)
        return data
    hit = _sessions.get(number)
    return hit[1] if hit else None


async def _send(to: str, text: str) -> None:
    def _do():
        from twilio.rest import Client
        client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
        sender = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
        for i in range(0, len(text), 1500):
            client.messages.create(from_=sender, to=to, body=text[i:i + 1500])
    try:
        await asyncio.to_thread(_do)
    except Exception as e:
        logger.error(f"[WA] send failed for {_who(to)}: {type(e).__name__}")


# ---------------------------------------------------------------------------
# Card
# ---------------------------------------------------------------------------
def _resolve(meds: list[dict]) -> list[dict]:
    out = []
    for m in meds:
        if m.get("illegible") and not m.get("name"):
            out.append({"input": m.get("raw_text") or "?", "res": None})
            continue
        res = drugdb.resolve(m.get("name", ""), m.get("strength"), m.get("form"))
        gen = None
        brand = res["match"]
        status = (brand or {}).get("composition_status", "complete")
        if res["kind"] != "unmatched" and status != "truncated":
            gen = drugdb.find_generic(res["composition_key"], res.get("form"), res.get("release"))
        out.append({"input": m.get("name"), "res": res, "gen": gen, "status": status})
    return out


def _card(items: list[dict]) -> str:
    lines = ["🩺 *PrescriptIQ — your medicines, explained*", ""]
    total_note = False
    for i, it in enumerate(items):
        tag = NUM[i] if i < len(NUM) else f"{i + 1}."
        res = it.get("res")
        if not res or res["kind"] == "unmatched":
            lines += [f"{tag} *{it['input']}* — not found in our list. Please check the spelling on the strip.", ""]
            continue
        brand = res["match"]
        title = brand["name"] if brand else it["input"]
        comp = " + ".join(f"{c['salt'].title()} {c.get('strength') or ''}".strip() for c in res["components"])
        lines.append(f"{tag} *{title}*{'  _(please confirm)_' if res['needs_confirmation'] else ''}")
        lines.append(f"   Contains: {comp}")
        if it["status"] == "check":
            lines.append("   _Check the strip lists only these ingredients._")
        gen = it.get("gen") or {}
        p = gen.get("product")
        if gen.get("status") == "exact" and p:
            if p["price_pending"]:
                lines.append(f"   Jan Aushadhi: {p['name']} — price not yet listed")
            else:
                lines.append(f"   Jan Aushadhi: {p['name']} — ₹{p['mrp']:.2f} for {p['pack']}")
                cmp_ = drugdb.compare_prices(brand, p) if it["status"] == "complete" else None
                if cmp_ and cmp_["saving_per_unit"] > 0:
                    unit = "tablet" if cmp_["unit"] == "unit" else cmp_["unit"]
                    lines.append(f"   💰 About {cmp_['saving_percent']}% less per {unit}")
                    total_note = True
        else:
            lines.append("   Jan Aushadhi: no exact match listed")
        lines.append("")
    lines += [
        f"📍 Find a Jan Aushadhi Kendra: {kendra_search_url()}",
        f"☎️ Jan Aushadhi helpline: {JA_HELPLINE}",
        "",
        "ℹ️ _Public information only, not medical advice. Ask your pharmacist or doctor before changing any medicine._",
    ]
    if total_note:
        lines.append("_Prices: MRP from public lists; actual shop prices can differ._")
    return "\n".join(lines)


async def _process(to: str, meds: list[dict]) -> None:
    items = await asyncio.to_thread(_resolve, meds)
    _session(to, {"meds": meds})
    await _send(to, _card(items))
    if any(it.get("res") is None or it["res"]["needs_confirmation"] for it in items):
        await _send(to, "To correct a line, reply e.g. *1 Dolo 650*. Reply *remove 2* to drop one, *add Pan 40* to add.")


async def _handle_media(to: str, url: str, ctype: str) -> None:
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as c:
            r = await c.get(url, auth=(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]))
        r.raise_for_status()
        b64 = base64.b64encode(r.content).decode()
    except Exception:
        await _send(to, "I couldn't download that. Please send it again as a photo or voice note.")
        return

    if ctype.startswith("audio/"):
        t = await transcribe_audio(b64, "auto", "voice.ogg")
        if t.get("error") or not t.get("transcript"):
            await _send(to, "🎤 I couldn't hear the medicines clearly. Please try again or type them.")
            return
        result = await extract_prescription_from_transcript(t["transcript"])
    else:
        try:
            result = await call_ocr(prepare_image_base64(b64))
        except BadImage:
            await _send(to, "That file didn't open as a photo. Please send a clear photo of the prescription.")
            return
    meds = [] if result.get("error") else result.get("medicines", [])
    if not meds:
        await _send(to, "📷 I couldn't find medicines in that. Tips: good light, whole page in view, "
                        "send as a photo (not a document). You can also just type the medicine names.")
        return
    await _process(to, meds)


async def _handle_text(to: str, body: str) -> None:
    sess = _session(to)
    text = body.strip()
    if not sess:
        # Treat a plain message as a list of medicines, one per line or comma-separated.
        names = [n.strip() for n in text.replace(",", "\n").splitlines() if n.strip()]
        if names and len(names) <= 15 and len(text) < 600:
            await _process(to, [{"name": n} for n in names])
        return
    meds = sess["meds"]
    for line in [ln.strip() for ln in text.splitlines() if ln.strip()]:
        head, _, rest = line.partition(" ")
        if head.lower() == "remove" and rest.strip().isdigit():
            idx = int(rest) - 1
            if 0 <= idx < len(meds):
                meds.pop(idx)
        elif head.lower() == "add" and rest.strip():
            meds.append({"name": rest.strip()})
        elif head.rstrip(".").isdigit() and rest.strip():
            idx = int(head.rstrip(".")) - 1
            if 0 <= idx < len(meds):
                meds[idx] = {"name": rest.strip()}
        elif head.lower() not in ("done", "ok"):
            meds.append({"name": line})
    await _process(to, meds)


WELCOME = ("👋 *Welcome to PrescriptIQ*\n\nSend a *photo of your prescription*, a *voice note* reading "
           "the medicines, or just *type the medicine names*.\n\nI'll reply with what each medicine "
           "contains and the Jan Aushadhi (government generic) option and price.\n\n"
           "_Public information only, not medical advice._")


@router.post("")
async def whatsapp_webhook(request: Request, background: BackgroundTasks):
    if not _enabled():
        raise HTTPException(status_code=404, detail="WhatsApp channel is not configured")
    form = dict(await request.form())

    from twilio.request_validator import RequestValidator
    public_url = os.getenv("PUBLIC_BASE_URL", "").rstrip("/") + request.url.path
    sig = request.headers.get("X-Twilio-Signature", "")
    if not RequestValidator(os.environ["TWILIO_AUTH_TOKEN"]).validate(public_url, form, sig):
        raise HTTPException(status_code=403, detail="Invalid signature")

    sender = form.get("From", "")
    body = form.get("Body", "") or ""
    n_media = int(form.get("NumMedia", 0) or 0)
    logger.info(f"[WA] message from {_who(sender)} media={n_media}")

    if n_media and form.get("MediaUrl0"):
        background.add_task(_handle_media, sender, form["MediaUrl0"], form.get("MediaContentType0") or "")
        return _twiml("⏳ Got it — reading your prescription. This takes about 10–20 seconds.")
    if body.strip().lower() in ("", "hi", "hello", "hey", "start", "help", "namaste"):
        return _twiml(WELCOME)
    background.add_task(_handle_text, sender, body)
    return _twiml("⏳ Checking those medicines…")

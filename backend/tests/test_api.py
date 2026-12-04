"""
End-to-end API tests. Groq is mocked, so these run offline and spend no quota.
Requires data/drugs.db (python scripts/build_drug_db.py).
"""
import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import main
from lib import ratelimit


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        main._prepare_data()
        yield c


@pytest.fixture(autouse=True)
def _reset_limits():
    ratelimit._hits.clear()


def _jpeg_b64(w=800, h=600) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, format="JPEG")
    return base64.b64encode(buf.getvalue()).decode()


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert int(body["brands"]) > 200_000


def test_resolve_full_shape(client):
    r = client.post("/api/resolve", json={
        "medicines": [
            {"name": "Dolo 650", "frequency": "1-0-1", "duration": "5 days"},
            {"name": "Augmentin 625 Duo", "composition_confirmed": True},
            {"name": "nonexistentmed"},
        ],
        "allergy_profile": ["penicillin"],
    })
    assert r.status_code == 200
    res = r.json()["results"]
    dolo, aug, unknown = res

    assert dolo["resolution"]["confidence"] == "high"
    assert dolo["jan_aushadhi"]["match_status"] == "exact"
    assert dolo["price_comparison"]["unit"] == "unit"
    # 2 tablets/day * 5 days, per-unit maths
    pc = dolo["price_comparison"]
    assert dolo["cost_projection"]["course"]["branded"] == pytest.approx(pc["brand_per_unit"] * 10, abs=0.05)

    assert aug["jan_aushadhi"]["match_status"] == "exact"   # confirmed by patient
    assert {a["composition"].lower() for a in aug["allergy_alerts"]} >= {"amoxicillin"}
    assert aug["allergy_alerts"][0]["declared_sensitivity"] == "penicillin"

    assert unknown["resolution"]["kind"] == "unmatched"
    assert unknown["resolution"]["confirm_reason"] == "not_found"
    assert unknown["jan_aushadhi"]["match_status"] == "not_checked"
    assert unknown["price_comparison"] is None and unknown["cost_projection"] is None

    body = r.json()
    assert {s["id"] for s in body["sources"]} == {"brands", "jan_aushadhi"}
    assert all(s["count"] > 0 for s in body["sources"])
    assert body["interactions"]["checked_pairs"] >= 1


def test_no_projection_without_written_dose(client):
    r = client.post("/api/resolve", json={"medicines": [{"name": "Dolo 650"}]}).json()["results"][0]
    assert r["price_comparison"] is not None
    assert r["cost_projection"] is None


def test_dose_parsing():
    from routers.resolve import course_days, doses_per_day
    assert doses_per_day("1-0-1") == 2 and doses_per_day("0.5-0-0.5") == 1
    assert doses_per_day("1-1-1-1") == 4 and doses_per_day("B.D.") == 2
    assert doses_per_day("SOS") is None and doses_per_day(None) is None
    assert course_days("5 days") == 5 and course_days("2 weeks") == 14 and course_days("1 month") == 30


def test_two_ingredient_needs_strip_check_until_confirmed(client):
    r = client.post("/api/resolve", json={"medicines": [{"name": "Telma H 40"}]}).json()["results"][0]
    assert r["resolution"]["composition_status"] == "check"
    assert r["resolution"]["needs_confirmation"] is True
    assert r["price_comparison"] is None


def test_pick_alternative_by_id(client):
    first = client.post("/api/resolve", json={"medicines": [{"name": "Crocin"}]}).json()["results"][0]
    alt = first["resolution"]["alternatives"][0]
    picked = client.post("/api/resolve", json={"medicines": [{"name": "Crocin", "brand_id": alt["id"]}]}).json()
    res = picked["results"][0]["resolution"]
    assert res["matched_name"] == alt["name"] and res["confirm_reason"] == "picked"


def test_resolve_validation(client):
    assert client.post("/api/resolve", json={"medicines": []}).status_code == 400
    assert client.post("/api/resolve", json={"medicines": [{"name": "x"}] * 26}).status_code == 400
    assert client.post("/api/resolve", json={"nope": 1}).status_code == 422


def test_search(client):
    items = client.get("/api/resolve/search?q=dolo 6").json()["results"]
    assert items and items[0]["name"].lower().startswith("dolo 6")


def test_ocr_happy_path(client, monkeypatch):
    async def fake_ocr(img, mime="image/jpeg"):
        assert base64.b64decode(img)[:2] == b"\xff\xd8"   # resized JPEG reaches the model
        return {"is_prescription": True, "prescription_type": "printed", "model": "fake",
                "diagnostic_tests": [{"name": "CBC", "confidence": "high"}],
                "medicines": [{"name": "Dolo 650", "strength": None, "form": "tablet", "frequency": "BD",
                               "duration": "3 days", "confidence": "high", "illegible": False, "raw_text": None}]}
    monkeypatch.setattr("routers.ocr.call_ocr", fake_ocr)
    r = client.post("/api/ocr", json={"image_base64": _jpeg_b64(4000, 3000)})
    assert r.status_code == 200, r.text
    assert r.json()["medicines"][0]["name"] == "Dolo 650"


def test_ocr_bad_image(client):
    r = client.post("/api/ocr", json={"image_base64": base64.b64encode(b"not an image").decode()})
    assert r.status_code == 400 and r.json()["fallback_action"] == "manual_entry"


def test_ocr_not_prescription(client, monkeypatch):
    async def fake_ocr(img, mime="image/jpeg"):
        return {"is_prescription": False, "medicines": [], "diagnostic_tests": [],
                "prescription_type": "printed", "model": "fake"}
    monkeypatch.setattr("routers.ocr.call_ocr", fake_ocr)
    r = client.post("/api/ocr", json={"image_base64": _jpeg_b64()})
    assert r.status_code == 422 and r.json()["code"] == "prescription_not_detected"


def test_ocr_rate_limited(client, monkeypatch):
    async def fake_ocr(img, mime="image/jpeg"):
        return {"error": True, "code": "OCR_FAILED", "message": "x"}
    monkeypatch.setattr("routers.ocr.call_ocr", fake_ocr)
    codes = [client.post("/api/ocr", json={"image_base64": _jpeg_b64(10, 10)}).status_code for _ in range(32)]
    assert codes[-1] == 429


def test_whatsapp_rejects_unsigned(client, monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    r = client.post("/api/webhook/whatsapp", data={"From": "whatsapp:+910000000000", "Body": "hi"})
    assert r.status_code == 403


def test_whatsapp_disabled_without_config(client, monkeypatch):
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    assert client.post("/api/webhook/whatsapp", data={"From": "x"}).status_code == 404


def test_security_headers(client):
    h = client.get("/health").headers
    assert h["x-content-type-options"] == "nosniff"

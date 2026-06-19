# tests/test_integration.py
"""
Integration tests for PrescriptIQ FastAPI backend.
All tests are runnable from the backend/ directory with: pytest tests/
"""
import os
import sys
import json
import time
import pytest
import pytest_asyncio
from pathlib import Path
from datetime import date, timedelta
from httpx import AsyncClient, ASGITransport

# Ensure backend root is in sys.path
sys.path.insert(0, str(Path(__file__).parent.parent.resolve()))

from main import app
from routers.schedule import parse_frequency
from lib.kendra_lookup import _haversine_km, find_nearest_kendras, DB_PATH
from lib.cache import cached_response, clear_cache, get_cache_stats
from lib.card_generator import generate_transparency_card_pdf
from routers.history import strip_image_keys, history_store

# Test 1: test_frequency_parser_all_notations
def test_frequency_parser_all_notations():
    # Test OD
    r_od = parse_frequency("OD")
    assert r_od["morning"] is True
    assert r_od["times"] == 1
    
    # Test BD
    r_bd = parse_frequency("bd")
    assert r_bd["morning"] is True
    assert r_bd["evening"] is True
    assert r_bd["times"] == 2
    
    # Test TDS
    r_tds = parse_frequency(" TDS ")
    assert r_tds["morning"] is True
    assert r_tds["afternoon"] is True
    assert r_tds["evening"] is True
    assert r_tds["times"] == 3
    
    # Test QID
    r_qid = parse_frequency("qid")
    assert r_qid["morning"] is True
    assert r_qid["bedtime"] is True
    assert r_qid["times"] == 4
    
    # Test SOS
    r_sos = parse_frequency("SOS")
    assert r_sos["as_needed"] is True
    assert r_sos["times"] == 0
    
    # Test HS
    r_hs = parse_frequency("HS")
    assert r_hs["bedtime"] is True
    assert r_hs["times"] == 1
    
    # Test 1-0-1
    r_xyz1 = parse_frequency("1-0-1")
    assert r_xyz1["morning"] is True
    assert r_xyz1["afternoon"] is False
    assert r_xyz1["evening"] is True
    assert r_xyz1["times"] == 2
    
    # Test 1-1-1
    r_xyz2 = parse_frequency("1-1-1")
    assert r_xyz2["morning"] is True
    assert r_xyz2["afternoon"] is True
    assert r_xyz2["evening"] is True
    assert r_xyz2["times"] == 3
    
    # Test 0-0-1
    r_xyz3 = parse_frequency("0-0-1")
    assert r_xyz3["morning"] is False
    assert r_xyz3["afternoon"] is False
    assert r_xyz3["evening"] is True
    assert r_xyz3["times"] == 1
    
    # Test unrecognized fallback
    r_fallback = parse_frequency("UNKNOWN_FREQ")
    assert r_fallback["morning"] is True
    assert r_fallback["times"] == 1
    assert r_fallback.get("unrecognized") is True

# Test 2: test_haversine_accuracy
def test_haversine_accuracy():
    # Mumbai to Pune should be roughly 120-150 km
    mumbai_lat, mumbai_lng = 19.0760, 72.8777
    pune_lat, pune_lng = 18.5204, 73.8567
    
    dist = _haversine_km(mumbai_lat, mumbai_lng, pune_lat, pune_lng)
    assert 120.0 <= dist <= 150.0
    
    # Same point to same point distance is 0 km
    dist_zero = _haversine_km(mumbai_lat, mumbai_lng, mumbai_lat, mumbai_lng)
    assert dist_zero == 0.0

# Test 3: test_find_nearest_kendras
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
def test_find_nearest_kendras():
    results = find_nearest_kendras("400028", n=3)
    assert len(results) == 3
    
    # Check fields
    for k in results:
        assert "kendra_id" in k
        assert "name" in k
        assert "pincode" in k
        assert "lat" in k
        assert "lng" in k
        assert "distance_km" in k
        
    # Check sorting order (ascending by distance_km)
    distances = [k["distance_km"] for k in results]
    assert distances == sorted(distances)

# Test 4: test_cache_ttl
@pytest.mark.asyncio
async def test_cache_ttl():
    clear_cache()
    call_count = 0
    
    @cached_response(ttl_seconds=1)
    async def fetch_groq_mock(query: str):
        nonlocal call_count
        call_count += 1
        return {"query": query, "count": call_count}
        
    # First call - cache miss
    res1 = await fetch_groq_mock("hello")
    assert res1["count"] == 1
    assert call_count == 1
    
    # Second call - cache hit
    res2 = await fetch_groq_mock("hello")
    assert res2["count"] == 1
    assert call_count == 1
    
    # Sleep to trigger cache expiry
    time.sleep(1.1)
    
    # Third call - cache expired
    res3 = await fetch_groq_mock("hello")
    assert res3["count"] == 2
    assert call_count == 2

# Test 5: test_pdf_card_generation
def test_pdf_card_generation():
    fever_json_path = Path("data/demo/demo_fever.json")
    if not fever_json_path.exists():
        pytest.skip("demo_fever.json not found on disk")
        
    with open(fever_json_path, "r") as f:
        demo_fever_data = json.load(f)
        
    # Appending mock nearest kendras
    demo_fever_data["nearest_kendras"] = [
        {
            "kendra_id": "KENDRA-MUM-001",
            "name": "Jan Aushadhi Kendra - Dadar West",
            "address": "Dadar West",
            "pincode": "400028",
            "district": "Mumbai",
            "state": "Maharashtra",
            "lat": 19.0178,
            "lng": 72.8478,
            "distance_km": 0.5
        }
    ]
    
    pdf_bytes = generate_transparency_card_pdf(demo_fever_data)
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 1000
    # A valid PDF must start with PDF signature bytes
    assert pdf_bytes.startswith(b"%PDF")

# Test 6: test_history_save_strips_images
def test_history_save_strips_images():
    prescription_data = {
        "date": "2026-06-15",
        "symptoms": ["fever"],
        "image": "base64_encoded_image_data_here...",
        "image_data": "raw_binary_stuff",
        "photo": "binary",
        "scan": "scan_link",
        "medicines": [
            {
                "name": "Crocin",
                "image_b64": "should_be_removed..."
            }
        ],
        "cost_summary": {
            "branded_course_total": 100.0,
            "generic_course_total": 20.0
        }
    }
    
    # Run strip utility
    stripped = strip_image_keys(prescription_data)
    assert stripped is True
    
    # Validate keys are removed
    assert "image" not in prescription_data
    assert "image_data" not in prescription_data
    assert "photo" not in prescription_data
    assert "scan" not in prescription_data
    assert "image_b64" not in prescription_data["medicines"][0]

# Test 7: test_schedule_refill_date
@pytest.mark.asyncio
async def test_schedule_refill_date():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        today_iso = date.today().isoformat()
        payload = {
            "session_id": "test_session_refill",
            "start_date": today_iso,
            "medicines": [
                {
                    "name": "Crocin 500",
                    "dosage": "1 tablet",
                    "frequency": "OD",
                    "duration_days": 5,
                    "food_instruction": "After food"
                }
            ]
        }
        
        response = await client.post("/api/schedule/create", json=payload)
        assert response.status_code == 200
        
        resp_data = response.json()
        expected_refill_date = (date.today() + timedelta(days=3)).isoformat()
        assert resp_data["refill_alert_date"] == expected_refill_date

# Test 8: test_health_endpoint
@pytest.mark.asyncio
async def test_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data
        assert "env" in data
        assert "db_ready" in data

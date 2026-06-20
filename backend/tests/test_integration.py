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

# Test 9: test_badge_lookup_known_salt
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
def test_badge_lookup_known_salt():
    from lib.badge_lookup import get_badge_for_salt
    badge = get_badge_for_salt("paracetamol")
    assert badge is not None
    assert badge["who_gmp_certified"] is True
    assert len(badge["trust_copy"]) > 0

# Test 10: test_badge_lookup_unknown_salt
def test_badge_lookup_unknown_salt():
    from lib.badge_lookup import get_badge_for_salt
    badge = get_badge_for_salt("nonexistent_salt_xyz")
    assert badge is None

# Test 11: test_batch_badge_lookup
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
def test_batch_badge_lookup():
    from lib.badge_lookup import get_badges_for_salts
    badges = get_badges_for_salts(["paracetamol", "metformin", "nonexistent_salt_xyz"])
    assert len(badges) == 2
    assert "paracetamol" in badges
    assert "metformin" in badges
    assert "nonexistent_salt_xyz" not in badges


# Test 12: test_market_context_normal_price
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
def test_market_context_normal_price():
    from lib.market_outlier import get_market_context
    # Let's query paracetamol. Weighted average price should be around 31-32.
    # Crocin is 30, Dolo is 34, Calpol is 28.
    # If we pass price = 30.0, it should not be an outlier.
    res = get_market_context("paracetamol", 30.0)
    assert res is not None
    assert res["is_outlier"] is False
    assert res["outlier_severity"] == "none"


# Test 13: test_market_context_outlier_price
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
def test_market_context_outlier_price():
    from lib.market_outlier import get_market_context
    # If we pass a 5x price (e.g. 180.0), it should be a high outlier.
    res = get_market_context("paracetamol", 180.0)
    assert res is not None
    assert res["is_outlier"] is True
    assert res["outlier_severity"] == "high"


# Test 14: test_market_context_insufficient_data
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
def test_market_context_insufficient_data():
    from lib.market_outlier import get_market_context
    # Pick a salt that has 0 or 1 branded medicine, e.g. glimepiride (has only Amaryl 2).
    res = get_market_context("glimepiride", 115.0)
    assert res is None


# Test 15: test_no_kickback_language_in_output
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
def test_no_kickback_language_in_output():
    from lib.market_outlier import get_market_context
    # Generate high severity outlier case
    res = get_market_context("paracetamol", 180.0)
    assert res is not None
    
    # Assert that no banned words are in context_copy or methodology_note
    banned_words = ["kickback", "bribe", "incentive", "commission", "corrupt"]
    for text in [res["context_copy"], res["methodology_note"]]:
        for word in banned_words:
            assert word not in text.lower(), f"Banned word '{word}' found in user-facing copy: '{text}'"


# Test 16: test_market_context_null_serialization
@pytest.mark.asyncio
async def test_market_context_null_serialization():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Check endpoint GET /api/market-context/{salt} for insufficient data (glimepiride)
        response = await client.get("/api/market-context/glimepiride?price=115.0")
        assert response.status_code == 200
        data = response.json()
        assert "market_context" in data
        assert data["market_context"] is None


# Test 17: test_resolve_market_context_null_serialization
@pytest.mark.asyncio
async def test_resolve_market_context_null_serialization():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Send a resolve request for Amaryl 2 (Glimepiride 2mg), which has insufficient outlier data
        payload = {
            "medicines": [
                {
                    "name": "Amaryl 2",
                    "strength": "2mg",
                    "form": "tablet",
                    "frequency": "OD",
                    "duration": "5 days"
                }
            ],
            "symptoms": [],
            "patient_pincode": "400028",
            "allergy_profile": []
        }
        response = await client.post("/api/resolve", json=payload)
        assert response.status_code == 200
        res_data = response.json()
        
        # Verify first result's market_context is null (serialized explicitly)
        first_med = res_data["results"][0]
        assert "market_context" in first_med
        assert first_med["market_context"] is None


# Test 18: test_offline_pair_check_both_orderings
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
def test_offline_pair_check_both_orderings():
    from lib.rxnorm_client import _check_offline_pairs
    # Check forward order
    res1 = _check_offline_pairs(["metformin", "glimepiride"])
    assert len(res1) == 1
    assert res1[0]["salt_a"] == "metformin" or res1[0]["salt_b"] == "metformin"
    assert res1[0]["severity"] == "moderate"
    assert "low blood sugar" in res1[0]["description"]

    # Check reverse order
    res2 = _check_offline_pairs(["glimepiride", "metformin"])
    assert len(res2) == 1
    assert res2[0]["salt_a"] == "glimepiride" or res2[0]["salt_b"] == "glimepiride"
    assert res2[0]["severity"] == "moderate"
    assert "low blood sugar" in res2[0]["description"]

# Test 19: test_check_interactions_trivial_case
@pytest.mark.asyncio
async def test_check_interactions_trivial_case(monkeypatch):
    from lib.rxnorm_client import check_interactions
    import httpx

    # Mock the AsyncClient to verify no live call is made
    called = False
    class MockClient:
        async def get(self, *args, **kwargs):
            nonlocal called
            called = True
            raise Exception("Should not call API for single salt")
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass

    monkeypatch.setattr(httpx, "AsyncClient", MockClient)

    res = await check_interactions(["paracetamol"])
    assert res["checked_pairs"] == 0
    assert len(res["interactions_found"]) == 0
    assert called is False

# Test 20: test_check_interactions_empty_list
@pytest.mark.asyncio
async def test_check_interactions_empty_list():
    from lib.rxnorm_client import check_interactions
    res = await check_interactions([])
    assert res["checked_pairs"] == 0
    assert len(res["interactions_found"]) == 0
    assert res["data_tier"] == "live_rxnorm"

# Test 21: test_live_api_failure_triggers_fallback
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
@pytest.mark.asyncio
async def test_live_api_failure_triggers_fallback(monkeypatch):
    from lib.rxnorm_client import check_interactions
    import httpx

    # Mock AsyncClient to throw connection error
    class MockClient:
        async def get(self, *args, **kwargs):
            raise httpx.ConnectError("Connection refused")
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass

    monkeypatch.setattr(httpx, "AsyncClient", MockClient)

    res = await check_interactions(["metformin", "glimepiride"])
    assert res["checked_pairs"] == 1
    assert len(res["interactions_found"]) == 1
    assert res["interactions_found"][0]["data_tier"] == "offline_fallback"
    assert res["data_tier"] == "offline_fallback"

# Test 22: test_no_unsafe_language_in_interaction_output
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
@pytest.mark.asyncio
async def test_no_unsafe_language_in_interaction_output():
    from lib.rxnorm_client import check_interactions
    res = await check_interactions(["metformin", "glimepiride"])
    assert len(res["interactions_found"]) > 0
    
    banned_words = ["dangerous", "do not take", "stop taking", "unsafe", "contraindicated"]
    for item in res["interactions_found"]:
        for word in banned_words:
            assert word not in item["description"].lower()
            assert word not in item["source"].lower()
    
    for word in banned_words:
        assert word not in res["methodology_note"].lower()

# Test 23: test_rxcui_cache_negative_result_caching
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
@pytest.mark.asyncio
async def test_rxcui_cache_negative_result_caching(monkeypatch):
    import sqlite3
    from lib.rxnorm_client import resolve_rxcui, _get_db_path
    import httpx

    nonsense_salt = "nonsense_salt_abc123"

    # Make sure cache doesn't have it first
    db_file = _get_db_path()
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM rxcui_cache WHERE salt_normalized = ?", (nonsense_salt,))
    conn.commit()
    conn.close()

    # Mock AsyncClient to return empty/None
    call_count = 0
    class MockClient:
        async def get(self, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            return httpx.Response(200, json={"idGroup": {}})
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass

    monkeypatch.setattr(httpx, "AsyncClient", MockClient)

    # First call - should invoke live API
    res1 = await resolve_rxcui(nonsense_salt)
    assert res1 is None
    assert call_count == 1

    # Check cache table has resolved = 0 row
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute("SELECT resolved FROM rxcui_cache WHERE salt_normalized = ?", (nonsense_salt,))
    row = cursor.fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 0

    # Second call - should hit cache (resolved = 0) and NOT invoke live API
    res2 = await resolve_rxcui(nonsense_salt)
    assert res2 is None
    assert call_count == 1

# Test 24: test_interaction_check_null_serialization
@pytest.mark.asyncio
async def test_interaction_check_null_serialization():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Check endpoint POST /api/interactions/check with empty list
        response = await client.post("/api/interactions/check", json={"salts": []})
        assert response.status_code == 200
        data = response.json()
        assert data["checked_pairs"] == 0
        assert data["interactions_found"] == []
        assert data["unresolved_salts"] == []
        assert data["data_tier"] == "live_rxnorm"
        assert "US National Library" in data["methodology_note"] or "U.S. National Library" in data["methodology_note"]

        # Validate with actual list of salts
        response2 = await client.post("/api/interactions/check", json={"salts": ["metformin", "glimepiride"]})
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["checked_pairs"] == 1
        assert len(data2["interactions_found"]) == 1
        assert data2["interactions_found"][0]["severity"] == "moderate"
        assert "metformin" in data2["interactions_found"][0]["salt_a"].lower() or "metformin" in data2["interactions_found"][0]["salt_b"].lower()


# Test 25: test_unresolved_salts_excludes_known_salts_with_no_pairing
@pytest.mark.skipif(not DB_PATH.exists(), reason="Database not seeded — run setup_db.py and seed_data.py first")
@pytest.mark.asyncio
async def test_unresolved_salts_excludes_known_salts_with_no_pairing(monkeypatch):
    from lib.rxnorm_client import check_interactions
    import httpx

    # Mock AsyncClient to fail so we fall back to offline checker
    class MockClient:
        async def get(self, *args, **kwargs):
            raise httpx.ConnectError("Forced offline")
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass

    monkeypatch.setattr(httpx, "AsyncClient", MockClient)

    # Paracetamol is a known/valid salt, but has no documented pairing with pantoprazole in known_interactions
    res = await check_interactions(["paracetamol", "pantoprazole"])
    
    # Assert checked_pairs is 1, no interactions found, and unresolved_salts is empty!
    assert res["checked_pairs"] == 1
    assert len(res["interactions_found"]) == 0
    assert res["unresolved_salts"] == []
    assert res["data_tier"] == "offline_fallback"




# Test 26: test_icmr_guidelines_known_medicines_returns_cards
@pytest.mark.asyncio
async def test_icmr_guidelines_known_medicines_returns_cards():
    """
    Sending well-known medicines returns a non-empty guidelines list.
    Metformin should trigger the Anti-Diabetic card; atorvastatin triggers
    the Lipid-Lowering / Statin card.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/icmr/guidelines",
            json={"medicines": ["metformin", "atorvastatin"]}
        )
        assert response.status_code == 200
        data = response.json()

        assert "guidelines" in data
        assert len(data["guidelines"]) == 2

        drug_classes = {g["drug_class"] for g in data["guidelines"]}
        assert "Anti-Diabetic" in drug_classes
        assert "Lipid-Lowering / Statin" in drug_classes


# Test 27: test_icmr_guidelines_fuzzy_match_triggers_correct_class
@pytest.mark.asyncio
async def test_icmr_guidelines_fuzzy_match_triggers_correct_class():
    """
    Fuzzy match: 'Metformin HCl 500mg' (a brand-style name containing 'metformin')
    should still trigger the Anti-Diabetic guideline via fuzzy matching.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/icmr/guidelines",
            json={"medicines": ["Metformin HCl 500mg"]}
        )
        assert response.status_code == 200
        data = response.json()

        assert len(data["guidelines"]) >= 1
        drug_classes = {g["drug_class"] for g in data["guidelines"]}
        assert "Anti-Diabetic" in drug_classes


# Test 28: test_icmr_guidelines_unrecognised_medicines_returns_empty
@pytest.mark.asyncio
async def test_icmr_guidelines_unrecognised_medicines_returns_empty():
    """
    Completely unrecognised medicine names should return an empty guidelines list.
    The endpoint must not raise — it must return 200 with an empty list.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/icmr/guidelines",
            json={"medicines": ["fictional_salt_xyz_12345", "nonexistent_compound_abc"]}
        )
        assert response.status_code == 200
        data = response.json()

        assert "guidelines" in data
        assert data["guidelines"] == []


# Test 29: test_icmr_guidelines_disclaimer_and_source_always_present
@pytest.mark.asyncio
async def test_icmr_guidelines_disclaimer_and_source_always_present():
    """
    The disclaimer, source, and source_url fields must be present in every
    response — even when the guidelines list is empty.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Empty medicines list
        response = await client.post("/api/icmr/guidelines", json={"medicines": []})
        assert response.status_code == 200
        data = response.json()
        assert "disclaimer" in data
        assert len(data["disclaimer"]) > 20
        assert "source" in data
        assert "source_url" in data
        assert "nin.res.in" in data["source_url"]

        # Non-matching medicines list
        response2 = await client.post(
            "/api/icmr/guidelines",
            json={"medicines": ["fictional_salt_xyz"]}
        )
        assert response2.status_code == 200
        data2 = response2.json()
        assert "disclaimer" in data2
        assert "source" in data2
        assert "source_url" in data2


# Test 30: test_icmr_guidelines_deduplication_same_class_two_medicines
@pytest.mark.asyncio
async def test_icmr_guidelines_deduplication_same_class_two_medicines():
    """
    Two medicines from the same drug class (e.g. metformin + glimepiride — both
    Anti-Diabetic) should return exactly ONE guideline card, not two.
    Deduplication by drug_class must be enforced.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/icmr/guidelines",
            json={"medicines": ["metformin", "glimepiride"]}
        )
        assert response.status_code == 200
        data = response.json()

        assert "guidelines" in data
        drug_classes = [g["drug_class"] for g in data["guidelines"]]
        # Both metformin and glimepiride are Anti-Diabetic — deduplication must yield only 1
        assert drug_classes.count("Anti-Diabetic") == 1

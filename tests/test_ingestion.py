# PROMPT: "Write pytest tests for POST /events/ingest covering: happy path,
#          duplicate event_id idempotency, batch > 500 events, malformed schema,
#          empty store, all-staff events returning 0 in metrics"
# CHANGES MADE: Added assertion for partial success response,
#               fixed async client setup for newer httpx version

import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.fixture
def sample_event():
    return {
        "event_id": "test-evt-001",
        "store_id": "STORE_TEST_001",
        "camera_id": "CAM_ENTRY_01",
        "visitor_id": "VIS_test01",
        "event_type": "ENTRY",
        "timestamp": "2026-03-03T14:22:10Z",
        "zone_id": None,
        "dwell_ms": 0,
        "is_staff": False,
        "confidence": 0.91,
        "metadata": {"queue_depth": None, "sku_zone": None, "session_seq": 1}
    }


@pytest.mark.asyncio
async def test_ingest_happy_path(sample_event):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/events/ingest", json={"events": [sample_event]})
        assert response.status_code == 200
        data = response.json()
        assert data["accepted"] == 1
        assert data["rejected"] == 0


@pytest.mark.asyncio
async def test_ingest_idempotent(sample_event):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Send same event twice
        await client.post("/events/ingest", json={"events": [sample_event]})
        response = await client.post("/events/ingest", json={"events": [sample_event]})
        assert response.status_code == 200
        data = response.json()
        # Should still accept — idempotent
        assert data["accepted"] == 1
        assert data["rejected"] == 0


@pytest.mark.asyncio
async def test_ingest_batch_too_large():
    events = [
        {
            "event_id": f"evt-{i}",
            "store_id": "STORE_TEST_001",
            "camera_id": "CAM_01",
            "visitor_id": f"VIS_{i}",
            "event_type": "ENTRY",
            "timestamp": "2026-03-03T14:22:10Z",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {}
        }
        for i in range(501)
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/events/ingest", json={"events": events})
        assert response.status_code == 400


@pytest.mark.asyncio
async def test_ingest_invalid_event_type():
    event = {
        "event_id": "test-bad-001",
        "store_id": "STORE_TEST_001",
        "camera_id": "CAM_01",
        "visitor_id": "VIS_bad01",
        "event_type": "INVALID_TYPE",
        "timestamp": "2026-03-03T14:22:10Z",
        "dwell_ms": 0,
        "is_staff": False,
        "confidence": 0.9,
        "metadata": {}
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/events/ingest", json={"events": [event]})
        assert response.status_code == 200
        data = response.json()
        assert data["rejected"] == 1


@pytest.mark.asyncio
async def test_metrics_empty_store():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/stores/STORE_EMPTY_999/metrics")
        assert response.status_code == 200
        data = response.json()
        assert data["unique_visitors"] == 0
        assert data["conversion_rate"] == 0.0


@pytest.mark.asyncio
async def test_health_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
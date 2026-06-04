# PROMPT: "Write pytest tests for GET /stores/{id}/anomalies covering:
#          queue spike detection, high abandonment, no traffic, dead zone"
# CHANGES MADE: Added severity level assertions, fixed queue_depth metadata field

import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


async def ingest(client, events):
    return await client.post("/events/ingest", json={"events": events})


@pytest.mark.asyncio
async def test_no_traffic_anomaly():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/stores/STORE_EMPTY_ANOMALY/anomalies")
        assert response.status_code == 200
        data = response.json()
        types = [a["type"] for a in data["anomalies"]]
        assert "NO_TRAFFIC" in types


@pytest.mark.asyncio
async def test_queue_spike_anomaly():
    events = [
        {
            "event_id": f"q-evt-{i:03d}",
            "store_id": "STORE_QUEUE_001",
            "camera_id": "CAM_01",
            "visitor_id": f"VIS_q{i:03d}",
            "event_type": "BILLING_QUEUE_JOIN",
            "timestamp": "2026-03-03T14:00:00Z",
            "zone_id": "BILLING",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {"queue_depth": 12}
        }
        for i in range(5)
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await ingest(client, events)
        response = await client.get("/stores/STORE_QUEUE_001/anomalies")
        data = response.json()
        types = [a["type"] for a in data["anomalies"]]
        assert "BILLING_QUEUE_SPIKE" in types
        for a in data["anomalies"]:
            if a["type"] == "BILLING_QUEUE_SPIKE":
                assert a["severity"] == "CRITICAL"


@pytest.mark.asyncio
async def test_high_abandonment_anomaly():
    events = [
        {
            "event_id": "ab-evt-001",
            "store_id": "STORE_ABANDON_001",
            "camera_id": "CAM_01",
            "visitor_id": "VIS_ab001",
            "event_type": "BILLING_QUEUE_JOIN",
            "timestamp": "2026-03-03T14:00:00Z",
            "zone_id": "BILLING",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {"queue_depth": 3}
        },
        {
            "event_id": "ab-evt-002",
            "store_id": "STORE_ABANDON_001",
            "camera_id": "CAM_01",
            "visitor_id": "VIS_ab001",
            "event_type": "BILLING_QUEUE_ABANDON",
            "timestamp": "2026-03-03T14:05:00Z",
            "zone_id": "BILLING",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {}
        }
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await ingest(client, events)
        response = await client.get("/stores/STORE_ABANDON_001/anomalies")
        data = response.json()
        types = [a["type"] for a in data["anomalies"]]
        assert "HIGH_ABANDONMENT" in types
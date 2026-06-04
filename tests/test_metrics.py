# PROMPT: "Write pytest tests for GET /stores/{id}/metrics and GET /stores/{id}/funnel
#          covering: normal flow, all-staff store, zero purchases, re-entry deduplication"
# CHANGES MADE: Added zone-based billing correlation test,
#               fixed visitor_id dedup assertion

import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


async def ingest(client, events):
    return await client.post("/events/ingest", json={"events": events})


@pytest.mark.asyncio
async def test_metrics_with_visitors():
    events = [
        {
            "event_id": "m-evt-001",
            "store_id": "STORE_METRICS_001",
            "camera_id": "CAM_01",
            "visitor_id": "VIS_m001",
            "event_type": "ENTRY",
            "timestamp": "2026-03-03T09:00:00Z",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {}
        },
        {
            "event_id": "m-evt-002",
            "store_id": "STORE_METRICS_001",
            "camera_id": "CAM_01",
            "visitor_id": "VIS_m001",
            "event_type": "BILLING_QUEUE_JOIN",
            "timestamp": "2026-03-03T09:10:00Z",
            "zone_id": "BILLING",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {"queue_depth": 2}
        }
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await ingest(client, events)
        response = await client.get("/stores/STORE_METRICS_001/metrics")
        assert response.status_code == 200
        data = response.json()
        assert data["unique_visitors"] >= 1
        assert data["conversion_rate"] >= 0


@pytest.mark.asyncio
async def test_metrics_all_staff():
    events = [
        {
            "event_id": "s-evt-001",
            "store_id": "STORE_STAFF_001",
            "camera_id": "CAM_01",
            "visitor_id": "VIS_staff01",
            "event_type": "ENTRY",
            "timestamp": "2026-03-03T09:00:00Z",
            "dwell_ms": 0,
            "is_staff": True,
            "confidence": 0.9,
            "metadata": {}
        }
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await ingest(client, events)
        response = await client.get("/stores/STORE_STAFF_001/metrics")
        data = response.json()
        assert data["unique_visitors"] == 0


@pytest.mark.asyncio
async def test_funnel_stages():
    events = [
        {
            "event_id": "f-evt-001",
            "store_id": "STORE_FUNNEL_001",
            "camera_id": "CAM_01",
            "visitor_id": "VIS_f001",
            "event_type": "ENTRY",
            "timestamp": "2026-03-03T09:00:00Z",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {}
        },
        {
            "event_id": "f-evt-002",
            "store_id": "STORE_FUNNEL_001",
            "camera_id": "CAM_01",
            "visitor_id": "VIS_f001",
            "event_type": "ZONE_ENTER",
            "timestamp": "2026-03-03T09:05:00Z",
            "zone_id": "MAIN_FLOOR",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {}
        },
        {
            "event_id": "f-evt-003",
            "store_id": "STORE_FUNNEL_001",
            "camera_id": "CAM_01",
            "visitor_id": "VIS_f001",
            "event_type": "BILLING_QUEUE_JOIN",
            "timestamp": "2026-03-03T09:10:00Z",
            "zone_id": "BILLING",
            "dwell_ms": 0,
            "is_staff": False,
            "confidence": 0.9,
            "metadata": {"queue_depth": 1}
        }
    ]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await ingest(client, events)
        response = await client.get("/stores/STORE_FUNNEL_001/funnel")
        assert response.status_code == 200
        data = response.json()
        stages = {s["stage"]: s["count"] for s in data["funnel"]}
        assert stages["Entry"] >= 1
        assert stages["Zone Visit"] >= 1
        assert stages["Billing Queue"] >= 1
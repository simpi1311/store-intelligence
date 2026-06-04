from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import EventModel
from datetime import datetime, timezone, timedelta
from collections import defaultdict


async def get_anomalies(store_id: str, db: AsyncSession):
    result = await db.execute(
        select(EventModel).where(
            EventModel.store_id == store_id,
            EventModel.is_staff == False
        )
    )
    events = result.scalars().all()
    anomalies = []
    now = datetime.now(timezone.utc)

    # Anomaly 1 — Queue spike
    queue_events = [e for e in events if e.event_type == "BILLING_QUEUE_JOIN" and e.queue_depth]
    if queue_events:
        max_queue = max(e.queue_depth for e in queue_events)
        if max_queue > 5:
            anomalies.append({
                "type": "BILLING_QUEUE_SPIKE",
                "severity": "CRITICAL" if max_queue > 10 else "WARN",
                "message": f"Queue depth reached {max_queue}",
                "suggested_action": "Deploy additional billing staff immediately"
            })

    # Anomaly 2 — Dead zone (no zone visits in last 30 minutes)
    zone_events = [e for e in events if e.event_type == "ZONE_ENTER"]
    if zone_events:
        latest_zone = max(zone_events, key=lambda e: e.timestamp)
        try:
            latest_time = datetime.fromisoformat(latest_zone.timestamp.replace("Z", "+00:00"))
            if (now - latest_time).seconds > 1800:
                anomalies.append({
                    "type": "DEAD_ZONE",
                    "severity": "WARN",
                    "message": "No zone visits in the last 30 minutes",
                    "suggested_action": "Check if camera feed is active or store traffic is zero"
                })
        except Exception:
            pass

    # Anomaly 3 — High abandonment rate
    billing_count = len([e for e in events if e.event_type == "BILLING_QUEUE_JOIN"])
    abandon_count = len([e for e in events if e.event_type == "BILLING_QUEUE_ABANDON"])
    if billing_count > 0 and abandon_count / billing_count > 0.5:
        anomalies.append({
            "type": "HIGH_ABANDONMENT",
            "severity": "WARN",
            "message": f"Abandonment rate is {round(abandon_count / billing_count * 100)}%",
            "suggested_action": "Reduce billing queue wait time or add more counters"
        })

    # Anomaly 4 — Conversion drop vs 7-day average
    # Get today's events vs older events
    today = now.date()
    today_entries = [
        e for e in events
        if e.event_type == "ENTRY"
        and datetime.fromisoformat(e.timestamp.replace("Z", "+00:00")).date() == today
    ]
    today_billing = [
        e for e in events
        if e.event_type == "BILLING_QUEUE_JOIN"
        and datetime.fromisoformat(e.timestamp.replace("Z", "+00:00")).date() == today
    ]

    # Older events (7 day average)
    old_entries = [
        e for e in events
        if e.event_type == "ENTRY"
        and datetime.fromisoformat(e.timestamp.replace("Z", "+00:00")).date() < today
    ]
    old_billing = [
        e for e in events
        if e.event_type == "BILLING_QUEUE_JOIN"
        and datetime.fromisoformat(e.timestamp.replace("Z", "+00:00")).date() < today
    ]

    if len(today_entries) > 0 and len(old_entries) > 0:
        today_rate = len(today_billing) / len(today_entries)
        avg_rate = len(old_billing) / len(old_entries)
        if avg_rate > 0 and today_rate < avg_rate * 0.8:
            anomalies.append({
                "type": "CONVERSION_DROP",
                "severity": "WARN",
                "message": f"Today conversion {round(today_rate*100)}% vs 7-day avg {round(avg_rate*100)}%",
                "suggested_action": "Investigate store floor layout or staff availability"
            })

    # Anomaly 5 — No traffic at all
    if not events:
        anomalies.append({
            "type": "NO_TRAFFIC",
            "severity": "INFO",
            "message": "No visitor events recorded for this store",
            "suggested_action": "Verify camera feed and detection pipeline are running"
        })

    return {"store_id": store_id, "anomalies": anomalies}
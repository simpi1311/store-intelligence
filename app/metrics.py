from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import EventModel
from app.pos_loader import get_conversion_rate
from collections import defaultdict


async def get_metrics(store_id: str, db: AsyncSession):
    result = await db.execute(
        select(EventModel).where(
            EventModel.store_id == store_id,
            EventModel.is_staff == False
        )
    )
    events = result.scalars().all()

    if not events:
        return {
            "store_id": store_id,
            "unique_visitors": 0,
            "conversion_rate": 0.0,
            "avg_dwell_ms": 0,
            "avg_dwell_per_zone": {},
            "queue_depth": 0,
            "abandonment_rate": 0.0
        }

    # Unique visitors
    unique_visitors = len(set(e.visitor_id for e in events))

    # Real conversion rate using POS correlation
    conversion_rate = await get_conversion_rate(store_id, db)

    # Average dwell per zone
    zone_dwells = defaultdict(list)
    for e in events:
        if e.event_type in ["ZONE_DWELL", "ZONE_EXIT"] and e.zone_id and e.dwell_ms > 0:
            zone_dwells[e.zone_id].append(e.dwell_ms)

    avg_dwell_per_zone = {
        zone: round(sum(dwells) / len(dwells), 2)
        for zone, dwells in zone_dwells.items()
    }

    # Overall average dwell
    all_dwells = [e.dwell_ms for e in events if e.dwell_ms > 0]
    avg_dwell_ms = round(sum(all_dwells) / len(all_dwells), 2) if all_dwells else 0

    # Current queue depth
    queue_events = [
        e for e in events
        if e.event_type == "BILLING_QUEUE_JOIN" and e.queue_depth
    ]
    queue_depth = max((e.queue_depth for e in queue_events), default=0)

    # Abandonment rate
    billing_visitors = set(
        e.visitor_id for e in events
        if e.event_type == "BILLING_QUEUE_JOIN"
    )
    abandon_count = len([
        e for e in events
        if e.event_type == "BILLING_QUEUE_ABANDON"
    ])
    abandonment_rate = round(
        abandon_count / len(billing_visitors), 3
    ) if billing_visitors else 0.0

    return {
        "store_id": store_id,
        "unique_visitors": unique_visitors,
        "conversion_rate": conversion_rate,
        "avg_dwell_ms": avg_dwell_ms,
        "avg_dwell_per_zone": avg_dwell_per_zone,
        "queue_depth": queue_depth,
        "abandonment_rate": abandonment_rate
    }
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import EventModel


async def get_funnel(store_id: str, db: AsyncSession):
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
            "funnel": [
                {"stage": "Entry", "count": 0, "dropoff_pct": 0},
                {"stage": "Zone Visit", "count": 0, "dropoff_pct": 0},
                {"stage": "Billing Queue", "count": 0, "dropoff_pct": 0},
                {"stage": "Purchase", "count": 0, "dropoff_pct": 0},
            ]
        }

    # Stage 1 — Entry (unique visitors)
    entry_visitors = set(
        e.visitor_id for e in events if e.event_type in ["ENTRY", "REENTRY"]
    )

    # Stage 2 — Zone visit
    zone_visitors = set(
        e.visitor_id for e in events if e.event_type == "ZONE_ENTER"
    )

    # Stage 3 — Billing queue
    billing_visitors = set(
        e.visitor_id for e in events if e.event_type == "BILLING_QUEUE_JOIN"
    )

    # Stage 4 — Purchase (visitors who did NOT abandon)
    abandoned = set(
        e.visitor_id for e in events if e.event_type == "BILLING_QUEUE_ABANDON"
    )
    purchase_visitors = billing_visitors - abandoned

    total = len(entry_visitors) or 1

    def dropoff(current, previous):
        if previous == 0:
            return 0.0
        return round((1 - current / previous) * 100, 1)

    return {
        "store_id": store_id,
        "funnel": [
            {
                "stage": "Entry",
                "count": len(entry_visitors),
                "dropoff_pct": 0.0
            },
            {
                "stage": "Zone Visit",
                "count": len(zone_visitors),
                "dropoff_pct": dropoff(len(zone_visitors), len(entry_visitors))
            },
            {
                "stage": "Billing Queue",
                "count": len(billing_visitors),
                "dropoff_pct": dropoff(len(billing_visitors), len(zone_visitors))
            },
            {
                "stage": "Purchase",
                "count": len(purchase_visitors),
                "dropoff_pct": dropoff(len(purchase_visitors), len(billing_visitors))
            },
        ]
    }
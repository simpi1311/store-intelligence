import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import POSTransaction
import structlog

log = structlog.get_logger()


async def load_pos_csv(filepath: str, db: AsyncSession):
    """Load POS transactions from CSV into database"""
    try:
        df = pd.read_csv(filepath)
        df.columns = df.columns.str.strip()
        loaded = 0

        for _, row in df.iterrows():
            # Check if already exists
            result = await db.execute(
                select(POSTransaction).where(
                    POSTransaction.order_id == str(row["order_id"])
                )
            )
            existing = result.scalar_one_or_none()
            if existing:
                continue

            tx = POSTransaction(
                order_id=str(row["order_id"]),
                order_date=str(row["order_date"]),
                order_time=str(row["order_time"]),
                store_id=str(row["store_id"]),
                product_id=str(row["product_id"]),
                brand_name=str(row["brand_name"]),
                total_amount=float(row["total_amount"])
            )
            db.add(tx)
            loaded += 1

        await db.commit()
        log.info("pos_loaded", count=loaded)
        return loaded

    except Exception as e:
        log.error("pos_load_failed", error=str(e))
        return 0


async def get_conversion_rate(store_id: str, db: AsyncSession):
    """
    Correlate POS transactions with visitor sessions.
    A visitor who was in billing zone in 5-minute window
    before a transaction = converted visitor.
    """
    from sqlalchemy import select
    from app.database import EventModel
    from datetime import datetime, timezone, timedelta

    # Get all billing events for this store
    result = await db.execute(
        select(EventModel).where(
            EventModel.store_id == store_id,
            EventModel.is_staff == False,
            EventModel.event_type.in_([
                "BILLING_QUEUE_JOIN", "ZONE_ENTER"
            ])
        )
    )
    billing_events = result.scalars().all()

    # Get all POS transactions for this store
    result = await db.execute(
        select(POSTransaction).where(
            POSTransaction.store_id == store_id
        )
    )
    transactions = result.scalars().all()

    if not billing_events or not transactions:
        return 0.0

    converted_visitors = set()

    for tx in transactions:
        try:
            tx_time = datetime.strptime(
                f"{tx.order_date} {tx.order_time}",
                "%d-%m-%Y %H:%M:%S"
            ).replace(tzinfo=timezone.utc)
        except Exception:
            continue

        # Find visitors in billing zone within 5 minutes before transaction
        for event in billing_events:
            try:
                event_time = datetime.fromisoformat(
                    event.timestamp.replace("Z", "+00:00")
                )
                diff = (tx_time - event_time).total_seconds()
                if 0 <= diff <= 300:  # 5 minute window
                    converted_visitors.add(event.visitor_id)
            except Exception:
                continue

    # Get total unique visitors
    result = await db.execute(
        select(EventModel).where(
            EventModel.store_id == store_id,
            EventModel.is_staff == False,
            EventModel.event_type == "ENTRY"
        )
    )
    entry_events = result.scalars().all()
    total_visitors = len(set(e.visitor_id for e in entry_events))

    if total_visitors == 0:
        return 0.0

    return round(len(converted_visitors) / total_visitors, 3)
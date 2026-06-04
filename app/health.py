from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import EventModel
from datetime import datetime, timezone


async def get_health(db: AsyncSession):
    try:
        result = await db.execute(
            select(EventModel.store_id, func.max(EventModel.timestamp))
            .group_by(EventModel.store_id)
        )
        rows = result.all()

        store_feeds = {}
        now = datetime.now(timezone.utc)

        for store_id, last_ts in rows:
            try:
                last_time = datetime.fromisoformat(last_ts.replace("Z", "+00:00"))
                lag_minutes = (now - last_time).seconds // 60
                store_feeds[store_id] = {
                    "last_event_timestamp": last_ts,
                    "lag_minutes": lag_minutes,
                    "status": "STALE_FEED" if lag_minutes > 10 else "OK"
                }
            except Exception:
                store_feeds[store_id] = {"status": "UNKNOWN"}

        return {
            "status": "ok",
            "timestamp": now.isoformat(),
            "stores": store_feeds
        }

    except Exception as e:
        return {
            "status": "error",
            "message": str(e)
        }
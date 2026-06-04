from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import EventModel
from app.models import Event
import structlog

log = structlog.get_logger()


async def ingest_events(events: list[Event], db: AsyncSession):
    accepted = 0
    rejected = 0
    errors = []

    for event in events:
        try:
            # Check if event already exists (idempotency)
            result = await db.execute(
                select(EventModel).where(EventModel.event_id == event.event_id)
            )
            existing = result.scalar_one_or_none()

            if existing:
                # Already exists — skip silently (idempotent)
                accepted += 1
                continue

            # Validate event type
            valid_types = [
                "ENTRY", "EXIT", "ZONE_ENTER", "ZONE_EXIT",
                "ZONE_DWELL", "BILLING_QUEUE_JOIN",
                "BILLING_QUEUE_ABANDON", "REENTRY"
            ]
            if event.event_type not in valid_types:
                rejected += 1
                errors.append(f"Invalid event_type '{event.event_type}' for event_id {event.event_id}")
                continue

            # Save to database
            db_event = EventModel(
                event_id=event.event_id,
                store_id=event.store_id,
                camera_id=event.camera_id,
                visitor_id=event.visitor_id,
                event_type=event.event_type,
                timestamp=event.timestamp,
                zone_id=event.zone_id,
                dwell_ms=event.dwell_ms,
                is_staff=event.is_staff,
                confidence=event.confidence,
                queue_depth=event.metadata.queue_depth if event.metadata else None,
                sku_zone=event.metadata.sku_zone if event.metadata else None,
                session_seq=event.metadata.session_seq if event.metadata else None,
            )
            db.add(db_event)
            accepted += 1

        except Exception as e:
            rejected += 1
            errors.append(f"Error processing event {event.event_id}: {str(e)}")

    await db.commit()
    log.info("events_ingested", accepted=accepted, rejected=rejected)
    return accepted, rejected, errors
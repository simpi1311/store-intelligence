from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import init_db, get_db, EventModel
from app.models import IngestRequest, IngestResponse
from app.ingestion import ingest_events
from app.metrics import get_metrics
from app.funnel import get_funnel
from app.anomalies import get_anomalies
from app.health import get_health
import structlog
import time
import uuid

log = structlog.get_logger()
app = FastAPI(title="Store Intelligence API", version="1.0.0")


@app.on_event("startup")
async def startup():
    await init_db()
    log.info("database_initialized")


# Graceful degradation — catch all unhandled errors
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    log.error("unhandled_error", error=str(exc), path=request.url.path)
    return JSONResponse(
        status_code=503,
        content={
            "error": "service_unavailable",
            "message": "An internal error occurred. Please try again later.",
            "path": str(request.url.path)
        }
    )


@app.middleware("http")
async def log_requests(request: Request, call_next):
    trace_id = str(uuid.uuid4())[:8]
    start = time.time()
    
    # Extract store_id from path if present
    path_parts = request.url.path.split("/")
    store_id = None
    if "stores" in path_parts:
        idx = path_parts.index("stores")
        if idx + 1 < len(path_parts):
            store_id = path_parts[idx + 1]

    try:
        response = await call_next(request)
        latency = round((time.time() - start) * 1000, 2)
        log.info("request",
                 trace_id=trace_id,
                 store_id=store_id,
                 endpoint=str(request.url.path),
                 method=request.method,
                 status_code=response.status_code,
                 latency_ms=latency)
        return response
    except Exception as e:
        latency = round((time.time() - start) * 1000, 2)
        log.error("request_failed",
                  trace_id=trace_id,
                  store_id=store_id,
                  endpoint=str(request.url.path),
                  latency_ms=latency,
                  error=str(e))
        return JSONResponse(
            status_code=503,
            content={
                "error": "service_unavailable",
                "message": "Database or service error",
            }
        )


@app.post("/events/ingest", response_model=IngestResponse)
async def ingest(payload: IngestRequest, db: AsyncSession = Depends(get_db)):
    if len(payload.events) > 500:
        raise HTTPException(status_code=400, detail="Batch size exceeds 500 events")
    try:
        accepted, rejected, errors = await ingest_events(payload.events, db)
        log.info("ingest_complete",
                 event_count=len(payload.events),
                 accepted=accepted,
                 rejected=rejected)
        return IngestResponse(accepted=accepted, rejected=rejected, errors=errors)
    except Exception as e:
        log.error("ingest_failed", error=str(e))
        raise HTTPException(status_code=503, detail="Database unavailable")


@app.get("/stores/{store_id}/metrics")
async def metrics(store_id: str, db: AsyncSession = Depends(get_db)):
    try:
        return await get_metrics(store_id, db)
    except Exception as e:
        log.error("metrics_failed", store_id=store_id, error=str(e))
        raise HTTPException(status_code=503, detail="Database unavailable")


@app.get("/stores/{store_id}/funnel")
async def funnel(store_id: str, db: AsyncSession = Depends(get_db)):
    try:
        return await get_funnel(store_id, db)
    except Exception as e:
        log.error("funnel_failed", store_id=store_id, error=str(e))
        raise HTTPException(status_code=503, detail="Database unavailable")


@app.get("/stores/{store_id}/heatmap")
async def heatmap(store_id: str, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(
            select(
                EventModel.zone_id,
                func.count(EventModel.visitor_id),
                func.avg(EventModel.dwell_ms)
            )
            .where(
                EventModel.store_id == store_id,
                EventModel.is_staff == False,
                EventModel.zone_id != None
            )
            .group_by(EventModel.zone_id)
        )
        rows = result.all()

        if not rows:
            return {
                "store_id": store_id,
                "heatmap": [],
                "data_confidence": "LOW"
            }

        max_count = max(r[1] for r in rows) or 1
        heatmap_data = [
            {
                "zone_id": row[0],
                "visit_count": row[1],
                "avg_dwell_ms": round(row[2] or 0, 2),
                "normalized_score": round((row[1] / max_count) * 100, 1)
            }
            for row in rows
        ]

        total_sessions = sum(r[1] for r in rows)
        confidence = "LOW" if total_sessions < 20 else "HIGH"

        return {
            "store_id": store_id,
            "heatmap": heatmap_data,
            "data_confidence": confidence
        }
    except Exception as e:
        log.error("heatmap_failed", store_id=store_id, error=str(e))
        raise HTTPException(status_code=503, detail="Database unavailable")


@app.get("/stores/{store_id}/anomalies")
async def anomalies(store_id: str, db: AsyncSession = Depends(get_db)):
    try:
        return await get_anomalies(store_id, db)
    except Exception as e:
        log.error("anomalies_failed", store_id=store_id, error=str(e))
        raise HTTPException(status_code=503, detail="Database unavailable")

@app.post("/pos/upload")
async def upload_pos(file_path: str, db: AsyncSession = Depends(get_db)):
    """Load POS transactions from a CSV file path"""
    try:
        from app.pos_loader import load_pos_csv
        count = await load_pos_csv(file_path, db)
        return {"loaded": count, "file": file_path}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
@app.get("/health")
async def health(db: AsyncSession = Depends(get_db)):
    try:
        return await get_health(db)
    except Exception as e:
        log.error("health_failed", error=str(e))
        return JSONResponse(
            status_code=503,
            content={"status": "error", "message": "Database unavailable"}
        )
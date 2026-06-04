# Architecture Decisions

## Decision 1 — Detection Model

**Options considered:**
- YOLOv8n (nano) — fastest, least accurate
- YOLOv8s (small) — balanced speed and accuracy
- RT-DETR — most accurate, slowest
- MediaPipe — lightweight but less accurate on crowds

**What AI suggested:**
Claude suggested YOLOv8s for a good balance of speed and accuracy, noting that
the nano model might struggle with partially occluded people in the billing queue.

**What I chose:** YOLOv8n (nano)

**Why:**
For a hackathon submission running on a laptop CPU, speed matters more than
perfect accuracy. YOLOv8n processes frames fast enough to handle 15fps video
in near real-time. The confidence threshold (0.3) ensures low-confidence
detections are still emitted with their confidence score rather than silently
dropped, which satisfies the schema requirement.

---

## Decision 2 — Event Schema Design

**Options considered:**
- Flat schema — all fields at top level
- Nested schema — metadata object for optional fields
- Separate tables per event type

**What AI suggested:**
Claude suggested a nested schema with a metadata object for optional fields like
queue_depth and sku_zone. This keeps the core schema clean while allowing
event-type-specific data.

**What I chose:** Nested schema with metadata object

**Why:**
The nested approach matches the sample_events.jsonl format provided in the
challenge. It also makes the schema extensible — new metadata fields can be
added without changing the core schema. The database flattens the metadata
fields for easier querying.

---

## Decision 3 — API Storage Engine

**Options considered:**
- SQLite — simple, file-based, no separate process
- PostgreSQL — production-grade, concurrent writes, separate container
- Redis — in-memory, fast reads, data lost on restart

**What AI suggested:**
Claude suggested PostgreSQL for production readiness and noted that SQLite has
limitations with concurrent writes which could cause issues at scale (40 stores
sending events simultaneously).

**What I chose:** SQLite

**Why:**
For the hackathon scope (single machine, batch event ingestion, not true
real-time concurrent writes), SQLite is sufficient and much simpler to set up.
The Docker setup requires only one container instead of two. I documented this
trade-off clearly: in a real production deployment with 40 stores sending live
events, I would switch to PostgreSQL with a connection pool. The async SQLAlchemy
setup I used makes this switch easy — only the DATABASE_URL needs to change.
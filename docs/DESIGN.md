# Store Intelligence System — Design Document

## Architecture Overview

The Store Intelligence System is an end-to-end pipeline that processes raw CCTV
footage and converts it into real-time retail analytics. The system is divided
into four stages:

### Stage 1 — Detection Pipeline
The detection pipeline reads raw video files using OpenCV and runs each frame
through YOLOv8 (nano model) to detect people. Detected bounding boxes are passed
to a custom SimpleTracker that uses IoU (Intersection over Union) matching to
track people across frames. Each tracked person gets a unique visitor_id. The
pipeline detects entry/exit by monitoring when a tracked person crosses a virtual
line at the top of the frame. Zone assignment is done by dividing the frame into
three horizontal bands: Entry Zone, Main Floor, and Billing Area.

### Stage 2 — Event Stream
The pipeline emits structured JSON events for every meaningful action: ENTRY,
EXIT, ZONE_ENTER, ZONE_EXIT, ZONE_DWELL, BILLING_QUEUE_JOIN,
BILLING_QUEUE_ABANDON, and REENTRY. Events are written to a .jsonl file (one
JSON object per line) which is then ingested into the API.

### Stage 3 — Intelligence API
Built with FastAPI and SQLite. The API accepts batches of events via POST
/events/ingest and stores them in a local SQLite database. Six endpoints expose
real-time analytics: metrics, funnel, heatmap, anomalies, and health. All
metrics exclude is_staff=true events. The API uses async SQLAlchemy for
non-blocking database access.

### Stage 4 — Live Dashboard
A terminal dashboard built with the Rich library shows live metrics updating
as events flow in from the detection pipeline.

## Tech Stack
- Python 3.14
- FastAPI — REST API framework
- SQLite + SQLAlchemy (async) — storage
- YOLOv8 (ultralytics) — person detection
- OpenCV — video processing
- Rich — terminal dashboard
- pytest — testing

## AI-Assisted Decisions

### 1. Tracker Design
I asked Claude to compare ByteTrack vs a simple IoU tracker for this use case.
Claude suggested ByteTrack for production but noted that a simple IoU tracker
would be sufficient for a hackathon with fixed camera angles. I agreed and
implemented the simpler approach since the cameras are static and occlusion is
limited.

### 2. Storage Choice
Claude suggested PostgreSQL for production readiness. I overrode this and chose
SQLite because the challenge runs on a single machine, Docker setup is simpler
with SQLite (no separate DB container needed), and the data volume from 5 stores
is well within SQLite limits.

### 3. Zone Classification
Claude suggested using a VLM (GPT-4V) to classify zones from video frames. I
evaluated this but chose a rule-based approach using bounding box position
(dividing the frame into horizontal bands) because it is faster, free, and
accurate enough for fixed camera angles where zone boundaries are predictable.
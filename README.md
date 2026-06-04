# Store Intelligence System
AI-powered retail analytics from raw CCTV footage.

## Setup (5 commands)
git clone https://github.com/YOURUSERNAME/store-intelligence
cd store-intelligence
docker compose up --build
# API running at http://localhost:8000
# Swagger docs at http://localhost:8000/docs

## Run Without Docker
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

## Run Detection Pipeline
python -m pipeline.detect \
  --video data/CAM_ENTRY_01.mp4 \
  --store STORE_BLR_002 \
  --camera CAM_ENTRY_01 \
  --output events/store_blr_002.jsonl \
  --start-time 2026-03-03T09:00:00Z

## Ingest Events into API
python -m pipeline.ingest_events \
  --file events/store_blr_002.jsonl \
  --api http://localhost:8000

## Run Tests
pytest tests/ -v

## API Endpoints
| Endpoint | Description |
|---|---|
| POST /events/ingest | Ingest up to 500 events |
| GET /stores/{id}/metrics | Visitors, conversion rate, dwell |
| GET /stores/{id}/funnel | Entry to purchase funnel |
| GET /stores/{id}/heatmap | Zone visit frequency |
| GET /stores/{id}/anomalies | Active anomalies |
| GET /health | Service health status |

## Project Structure
store-intelligence/
├── pipeline/        # Detection + tracking scripts
├── app/             # FastAPI application
├── tests/           # pytest test suite
├── docs/            # DESIGN.md and CHOICES.md
├── docker-compose.yml
└── README.md
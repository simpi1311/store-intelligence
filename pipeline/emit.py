import uuid
import json
from datetime import datetime, timezone


def generate_event_id():
    return str(uuid.uuid4())


def generate_visitor_id(track_id: int):
    return f"VIS_{hex(track_id)[2:].zfill(6)}"


def get_timestamp(clip_start_time: str, frame_number: int, fps: float):
    start = datetime.fromisoformat(clip_start_time.replace("Z", "+00:00"))
    offset_seconds = frame_number / fps
    event_time = start.timestamp() + offset_seconds
    return datetime.fromtimestamp(event_time, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_event(
    store_id: str,
    camera_id: str,
    visitor_id: str,
    event_type: str,
    timestamp: str,
    zone_id=None,
    dwell_ms=0,
    is_staff=False,
    confidence=1.0,
    queue_depth=None,
    sku_zone=None,
    session_seq=0
):
    return {
        "event_id": generate_event_id(),
        "store_id": store_id,
        "camera_id": camera_id,
        "visitor_id": visitor_id,
        "event_type": event_type,
        "timestamp": timestamp,
        "zone_id": zone_id,
        "dwell_ms": dwell_ms,
        "is_staff": is_staff,
        "confidence": confidence,
        "metadata": {
            "queue_depth": queue_depth,
            "sku_zone": sku_zone,
            "session_seq": session_seq
        }
    }


def write_event(event: dict, output_file: str):
    with open(output_file, "a") as f:
        f.write(json.dumps(event) + "\n")
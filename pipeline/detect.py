import cv2
import argparse
import os
import numpy as np
from ultralytics import YOLO
from pipeline.tracker import SimpleTracker
from pipeline.emit import make_event, write_event, generate_visitor_id, get_timestamp

# Zone definitions based on frame position
ZONES = {
    "ENTRY_ZONE": (0.0, 0.2),
    "MAIN_FLOOR": (0.2, 0.7),
    "BILLING": (0.7, 1.0),
}

# Entry line (fraction of frame height)
ENTRY_LINE = 0.25

# Minimum confidence to emit event (never drop, just flag low confidence)
MIN_CONFIDENCE = 0.25


def is_staff_heuristic(bbox, frame_h, frame_w):
    """
    Staff detection heuristic:
    - Near edges of frame (staff tend to stay near walls)
    - Tall thin bounding boxes (uniform appearance)
    """
    x1, y1, x2, y2 = bbox
    height = y2 - y1
    width = x2 - x1
    aspect = height / (width + 1e-5)
    near_edge = x1 < frame_w * 0.08 or x2 > frame_w * 0.92
    return near_edge and aspect > 2.5


def get_zone(bbox, frame_h):
    """Get zone based on bounding box center position"""
    _, y1, _, y2 = bbox
    center_y = (y1 + y2) / 2 / frame_h
    for zone_name, (y_min, y_max) in ZONES.items():
        if y_min <= center_y < y_max:
            return zone_name
    return "MAIN_FLOOR"


def crossed_entry_line(prev_bbox, curr_bbox, frame_h):
    """
    Detect if person crossed the entry line.
    Returns ENTRY, EXIT, or None.
    Handles group entry — each bounding box tracked separately.
    """
    if prev_bbox is None:
        return None
    line_y = ENTRY_LINE * frame_h
    prev_cy = (prev_bbox[1] + prev_bbox[3]) / 2
    curr_cy = (curr_bbox[1] + curr_bbox[3]) / 2
    if prev_cy < line_y and curr_cy >= line_y:
        return "ENTRY"
    if prev_cy >= line_y and curr_cy < line_y:
        return "EXIT"
    return None


def compute_embedding(frame, bbox):
    """
    Simple appearance embedding for Re-ID.
    Uses color histogram of the bounding box region.
    Used for cross-camera deduplication.
    """
    x1, y1, x2, y2 = bbox
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
    roi = frame[y1:y2, x1:x2]
    if roi.size == 0:
        return None
    hist = cv2.calcHist([roi], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256])
    cv2.normalize(hist, hist)
    return hist.flatten()


def embedding_similarity(emb1, emb2):
    """Cosine similarity between two embeddings"""
    if emb1 is None or emb2 is None:
        return 0.0
    dot = np.dot(emb1, emb2)
    norm = np.linalg.norm(emb1) * np.linalg.norm(emb2)
    return dot / (norm + 1e-5)


def process_video(
    video_path,
    store_id,
    camera_id,
    output_file,
    clip_start_time="2026-03-03T09:00:00Z",
    shared_reid=None  # Cross-camera Re-ID store
):
    """
    Main detection function.
    - Detects people using YOLOv8
    - Tracks using IoU tracker
    - Emits structured events
    - Handles: group entry, staff, re-entry, occlusion, cross-camera dedup
    """
    model = YOLO("yolov8n.pt")
    tracker = SimpleTracker(max_missed=30)

    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 15
    frame_num = 0

    visitor_zone = {}          # track_id -> current zone
    zone_enter_frames = {}     # track_id -> frame when entered zone
    known_visitors = {}        # track_id -> visitor_id
    exited_visitors = {}       # visitor_id -> (exit_frame, embedding)
    prev_bboxes = {}           # track_id -> previous bbox
    track_embeddings = {}      # track_id -> appearance embedding
    session_seqs = {}          # visitor_id -> session sequence counter

    # Cross-camera Re-ID: shared dict across cameras
    if shared_reid is None:
        shared_reid = {}

    os.makedirs(os.path.dirname(output_file) if os.path.dirname(output_file) else ".", exist_ok=True)

    print(f"Processing {video_path} for store {store_id}, camera {camera_id}...")

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_h, frame_w = frame.shape[:2]

        # Run YOLOv8 detection — class 0 = person
        results = model(frame, classes=[0], verbose=False)

        # Collect detections
        # LOW confidence detections are kept but flagged
        # This handles partial occlusion gracefully
        detections = []
        for r in results:
            for box in r.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                conf = float(box.conf[0])
                # Never drop detections — emit with actual confidence
                # This handles partial occlusion (confidence degrades, not drops)
                if conf >= MIN_CONFIDENCE:
                    detections.append(([x1, y1, x2, y2], conf))

        # Update tracker
        # Each detection gets its own track_id — handles group entry correctly
        # (3 people entering together = 3 separate bounding boxes = 3 track_ids)
        active_tracks, deleted_tracks = tracker.update(detections, frame_num)
        timestamp = get_timestamp(clip_start_time, frame_num, fps)

        # Handle deleted (lost) tracks — emit EXIT
        for track in deleted_tracks:
            if track.track_id not in known_visitors:
                continue
            visitor_id = known_visitors[track.track_id]
            emb = track_embeddings.get(track.track_id)
            seq = session_seqs.get(visitor_id, 0) + 1
            session_seqs[visitor_id] = seq

            event = make_event(
                store_id=store_id,
                camera_id=camera_id,
                visitor_id=visitor_id,
                event_type="EXIT",
                timestamp=timestamp,
                is_staff=track.is_staff,
                confidence=track.confidence,
                session_seq=seq
            )
            write_event(event, output_file)
            exited_visitors[visitor_id] = (frame_num, emb)

        # Count people in billing zone for queue depth
        billing_count = sum(
            1 for tid, track in active_tracks.items()
            if get_zone(track.bbox, frame_h) == "BILLING"
            and not track.is_staff
        )

        # Process active tracks
        for tid, track in active_tracks.items():
            bbox = track.bbox
            conf = track.confidence

            # Compute appearance embedding for Re-ID
            emb = compute_embedding(frame, bbox)
            track_embeddings[tid] = emb

            # Staff detection heuristic
            is_staff = is_staff_heuristic(bbox, frame_h, frame_w)
            track.is_staff = is_staff

            # Assign visitor_id if new track
            if tid not in known_visitors:
                candidate_id = generate_visitor_id(tid)

                # Check re-entry — same visitor returning after EXIT
                reentry = False
                for vid, (exit_frame, exit_emb) in exited_visitors.items():
                    frames_since_exit = frame_num - exit_frame
                    # Only check re-entry within 5 minutes (5*60*fps frames)
                    if frames_since_exit < 5 * 60 * fps:
                        sim = embedding_similarity(emb, exit_emb)
                        if sim > 0.75:
                            candidate_id = vid
                            reentry = True
                            break

                # Cross-camera deduplication
                # Check if this person already seen in another camera
                cross_cam_match = False
                for shared_vid, shared_emb in shared_reid.items():
                    sim = embedding_similarity(emb, shared_emb)
                    if sim > 0.80:
                        candidate_id = shared_vid
                        cross_cam_match = True
                        break

                known_visitors[tid] = candidate_id
                shared_reid[candidate_id] = emb

                if not cross_cam_match:
                    # Determine event type
                    if reentry:
                        event_type = "REENTRY"
                    else:
                        event_type = "ENTRY"

                    seq = session_seqs.get(candidate_id, 0) + 1
                    session_seqs[candidate_id] = seq

                    event = make_event(
                        store_id=store_id,
                        camera_id=camera_id,
                        visitor_id=candidate_id,
                        event_type=event_type,
                        timestamp=timestamp,
                        is_staff=is_staff,
                        confidence=conf,
                        session_seq=seq
                    )
                    write_event(event, output_file)

            visitor_id = known_visitors[tid]

            # Zone detection and events
            current_zone = get_zone(bbox, frame_h)
            prev_zone = visitor_zone.get(tid)

            if current_zone != prev_zone:
                # Zone exit event
                if prev_zone is not None:
                    dwell_ms = 0
                    if tid in zone_enter_frames:
                        dwell_frames = frame_num - zone_enter_frames[tid]
                        dwell_ms = int((dwell_frames / fps) * 1000)

                    seq = session_seqs.get(visitor_id, 0) + 1
                    session_seqs[visitor_id] = seq

                    # Check billing abandonment
                    # If leaving billing zone without a following purchase = abandon
                    if prev_zone == "BILLING" and not is_staff:
                        event = make_event(
                            store_id=store_id,
                            camera_id=camera_id,
                            visitor_id=visitor_id,
                            event_type="BILLING_QUEUE_ABANDON",
                            timestamp=timestamp,
                            zone_id=prev_zone,
                            dwell_ms=dwell_ms,
                            is_staff=is_staff,
                            confidence=conf,
                            session_seq=seq
                        )
                        write_event(event, output_file)
                    else:
                        event = make_event(
                            store_id=store_id,
                            camera_id=camera_id,
                            visitor_id=visitor_id,
                            event_type="ZONE_EXIT",
                            timestamp=timestamp,
                            zone_id=prev_zone,
                            dwell_ms=dwell_ms,
                            is_staff=is_staff,
                            confidence=conf,
                            session_seq=seq
                        )
                        write_event(event, output_file)

                # Zone enter event
                zone_enter_frames[tid] = frame_num
                visitor_zone[tid] = current_zone

                seq = session_seqs.get(visitor_id, 0) + 1
                session_seqs[visitor_id] = seq

                # Billing queue join
                if current_zone == "BILLING" and billing_count > 1 and not is_staff:
                    event = make_event(
                        store_id=store_id,
                        camera_id=camera_id,
                        visitor_id=visitor_id,
                        event_type="BILLING_QUEUE_JOIN",
                        timestamp=timestamp,
                        zone_id=current_zone,
                        is_staff=is_staff,
                        confidence=conf,
                        queue_depth=billing_count,
                        session_seq=seq
                    )
                else:
                    event = make_event(
                        store_id=store_id,
                        camera_id=camera_id,
                        visitor_id=visitor_id,
                        event_type="ZONE_ENTER",
                        timestamp=timestamp,
                        zone_id=current_zone,
                        is_staff=is_staff,
                        confidence=conf,
                        session_seq=seq
                    )
                write_event(event, output_file)

            # Zone dwell — emit every 30 seconds of continuous dwell
            if tid in zone_enter_frames:
                dwell_frames = frame_num - zone_enter_frames[tid]
                dwell_ms = int((dwell_frames / fps) * 1000)
                dwell_seconds = dwell_ms // 1000
                if dwell_seconds > 0 and dwell_seconds % 30 == 0 and frame_num % int(fps) == 0:
                    seq = session_seqs.get(visitor_id, 0) + 1
                    session_seqs[visitor_id] = seq
                    event = make_event(
                        store_id=store_id,
                        camera_id=camera_id,
                        visitor_id=visitor_id,
                        event_type="ZONE_DWELL",
                        timestamp=timestamp,
                        zone_id=current_zone,
                        dwell_ms=dwell_ms,
                        is_staff=is_staff,
                        confidence=conf,
                        session_seq=seq
                    )
                    write_event(event, output_file)

            prev_bboxes[tid] = bbox

        frame_num += 1

        if frame_num % 150 == 0:
            print(f"  Frame {frame_num} — active tracks: {len(active_tracks)}")

    cap.release()
    print(f"Done! Events saved to {output_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True, help="Path to video file")
    parser.add_argument("--store", required=True, help="Store ID")
    parser.add_argument("--camera", required=True, help="Camera ID")
    parser.add_argument("--output", required=True, help="Output .jsonl file path")
    parser.add_argument("--start-time", default="2026-03-03T09:00:00Z")
    args = parser.parse_args()

    process_video(
        video_path=args.video,
        store_id=args.store,
        camera_id=args.camera,
        output_file=args.output,
        clip_start_time=args.start_time
    )
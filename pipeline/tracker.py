import numpy as np


class Track:
    def __init__(self, track_id, bbox, confidence, frame_num):
        self.track_id = track_id
        self.bbox = bbox
        self.confidence = confidence
        self.frame_num = frame_num
        self.missed_frames = 0
        self.is_staff = False
        self.zone_id = None
        self.entry_frame = frame_num
        self.zone_enter_frame = None
        self.session_seq = 0
        self.exited = False


class SimpleTracker:
    def __init__(self, max_missed=30):
        self.tracks = {}
        self.next_id = 1
        self.max_missed = max_missed

    def iou(self, box1, box2):
        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])
        inter = max(0, x2 - x1) * max(0, y2 - y1)
        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
        union = area1 + area2 - inter
        return inter / union if union > 0 else 0

    def update(self, detections, frame_num):
        # Match detections to existing tracks
        matched = set()
        for det_bbox, det_conf in detections:
            best_iou = 0.3
            best_id = None
            for tid, track in self.tracks.items():
                if tid in matched:
                    continue
                score = self.iou(track.bbox, det_bbox)
                if score > best_iou:
                    best_iou = score
                    best_id = tid

            if best_id is not None:
                self.tracks[best_id].bbox = det_bbox
                self.tracks[best_id].confidence = det_conf
                self.tracks[best_id].frame_num = frame_num
                self.tracks[best_id].missed_frames = 0
                matched.add(best_id)
            else:
                # New track
                self.tracks[self.next_id] = Track(
                    self.next_id, det_bbox, det_conf, frame_num
                )
                matched.add(self.next_id)
                self.next_id += 1

        # Increment missed frames for unmatched tracks
        to_delete = []
        for tid in self.tracks:
            if tid not in matched:
                self.tracks[tid].missed_frames += 1
                if self.tracks[tid].missed_frames > self.max_missed:
                    to_delete.append(tid)

        deleted = [self.tracks.pop(tid) for tid in to_delete]
        return self.tracks, deleted
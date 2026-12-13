"""Scratch: check the fused threshold**2 pruning returns identical detections at 0.30 and time it.

Compares, on every E0 fixture (9 web, 3 synthetic) and their 4 rotations (48 frames):
- old: _rank(image, False) with the fixed 0.02 floor, then filtered at 0.30 (the committed behaviour);
- new: detect(image) at the default 0.30, which now prunes YOLO boxes below 0.09 before CLIP.
Timing uses interleaved rounds (laptop power limits drift) and counts CLIP crops per path.
"""

import json
import statistics
import sys
import time

import cv2

sys.path[:0] = ["src", "."]  # Working-tree package and eval helpers.

from eval.eval_mode1_detect import _read_image, load_annotations  # noqa: E402
from findsee.config import DEFAULT_DETECTION_SCORE_THRESHOLD as T, REPO_ROOT  # noqa: E402
from findsee.mode1.detect import Detector  # noqa: E402

fixtures = REPO_ROOT / "tests" / "fixtures" / "mode1"
rows = (load_annotations(fixtures / "web" / "annotations.json", image_root=REPO_ROOT)
        + load_annotations(fixtures / "annotations.json", image_root=REPO_ROOT))
base = [_read_image(r) for r in rows]
# Upright plus three quarter turns: 48 frames with different proposal sets.
frames = [img if k == 0 else cv2.rotate(img, k - 1) for img in base for k in range(4)]
detector = Detector(rescue=True, fused=True)
crops = {"old": 0, "new": 0}  # CLIP crops classified per path (one round).
original = detector.rescue.score_crops
mode = ["old"]


def counting(image, boxes):
    """Count the crops each path sends to CLIP, then classify them as before."""
    crops[mode[0]] += len(boxes)
    return original(image, boxes)


detector.rescue.score_crops = counting


def old(img):
    """Committed behaviour: fixed floor, filter afterwards."""
    return [d for d in detector._rank(img, False) if d.score >= T]


def new(img):
    """Pruned path through the public API."""
    return detector.detect(img)


mismatch = 0
for img in frames:
    mode[0] = "old"
    a = old(img)
    mode[0] = "new"
    b = new(img)
    mismatch += a != b  # Detection is a NamedTuple: label, exact float score and box must all match.
print(json.dumps(dict(frames=len(frames), mismatched_frames=mismatch, clip_crops=crops)))
times = {"old": [], "new": []}  # Per-frame ms, all rounds.
for _ in range(3):
    for name, fn in (("old", old), ("new", new)):
        for img in frames[::4]:  # Upright frames only for timing (12 frames).
            start = time.perf_counter()
            fn(img)
            times[name].append((time.perf_counter() - start) * 1000)
print(json.dumps({k: dict(median_ms=round(statistics.median(v), 1), total_ms=round(sum(v) / 3, 1))
                  for k, v in times.items()}))

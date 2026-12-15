"""Scratch E0 probe: raw YOLO-World boxes on desk_overlap.png with and without class-agnostic NMS.

Purpose: find out whether the occluding remote is never proposed, or proposed and then suppressed by
the agnostic NMS (IoU 0.8) that Detector.detect applies. Prints ASCII only; writes nothing.
"""

from pathlib import Path  # Fixture path.

import cv2  # PNG decoding.
import numpy as np  # Byte buffer for imdecode.

from findsee.config import TARGET_ITEMS  # Canonical items, index-aligned with the prompts.
from findsee.mode1.detect import Detector  # Real local detector (loads YOLO-World + CLIP).
from eval.eval_mode1_detect import ITEM_KEYS, box_iou  # ASCII names and the harness IoU.

# Fixture under test and the ground truth from tests/fixtures/mode1/annotations.json.
SCENE = Path("tests/fixtures/mode1/desk_overlap.png")
GT = {"phone": (169, 89, 382, 513), "remote": (311, 79, 426, 515)}

detector = Detector()  # Seven project prompts.
frame = cv2.imdecode(np.frombuffer(SCENE.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
for agnostic in (True, False):
    # Same call as Detector.detect, but a very low floor and both NMS modes.
    result, = detector.model.predict(source=frame, conf=0.01, device="cpu", verbose=False,
                                     agnostic_nms=agnostic, iou=0.8)
    print(f"agnostic_nms={agnostic}")
    for xyxy, score, cls in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), result.boxes.cls.tolist()):
        box = tuple(int(round(v)) for v in xyxy)  # Rounded pixel box for display.
        name = ITEM_KEYS[TARGET_ITEMS[int(cls)]]  # ASCII class name.
        ious = {k: round(box_iou(box, g), 2) for k, g in GT.items()}  # IoU with each ground-truth box.
        print(f"  {name:16s} {score:.3f} {box} iou={ious}")

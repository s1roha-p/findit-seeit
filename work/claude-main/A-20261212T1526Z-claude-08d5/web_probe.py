"""Scratch E0 probe: draw ground truth (green) and detections at 0.30 (red, label + score) on the web photos.

Writes one contact sheet PNG in this scratch folder and prints each detection in ASCII. Not a result record.
"""

import json  # Annotation file.
from pathlib import Path  # Portable paths.

import cv2  # Decode, draw, encode.
import numpy as np  # Byte buffers and tile canvas.

from eval.eval_mode1_detect import ITEM_KEYS, load_annotations  # ASCII names and validated annotations.
from findsee.mode1.detect import Detector  # Real local detector.

HERE = Path("work/tmp/A-20261212T1526Z-claude-08d5/L")  # Scratch output folder.
images = load_annotations("tests/fixtures/mode1/web/annotations.json", image_root=".")
detector = Detector()  # Seven project prompts, operating threshold 0.30 by default.
tiles = []  # 600x600 tiles for the contact sheet.
for image in images:
    frame = cv2.imdecode(np.fromfile(image["path"], dtype=np.uint8), cv2.IMREAD_COLOR)
    detections = detector.detect(frame)  # Default threshold 0.30 (app operating point).
    for label, (x1, y1, x2, y2) in image["objects"]:
        cv2.rectangle(frame, (x1, y1), (x2 - 1, y2 - 1), (0, 200, 0), 4)  # Ground truth in green.
    for det in detections:
        x1, y1, x2, y2 = det.box
        name = ITEM_KEYS[det.label]  # ASCII class name for drawing and printing.
        cv2.rectangle(frame, (x1, y1), (x2 - 1, y2 - 1), (0, 0, 255), 3)  # Detection in red.
        cv2.putText(frame, f"{name} {det.score:.2f}", (x1 + 4, y1 + 30), cv2.FONT_HERSHEY_SIMPLEX, 1.0,
                    (0, 0, 255), 3)
        print(image["file"].rsplit("/", 1)[1], name, f"{det.score:.3f}", det.box)
    h, w = frame.shape[:2]  # Fixture size in pixels.
    s = 600 / max(h, w)  # Fit into a 600 px tile.
    small = cv2.resize(frame, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    tile = np.full((600, 600, 3), 255, np.uint8)
    tile[:small.shape[0], :small.shape[1]] = small
    cv2.putText(tile, image["file"].rsplit("/", 1)[1], (5, 590), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 0, 255), 2)
    tiles.append(tile)
rows = [np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]
cv2.imwrite(str(HERE / "web_detections.png"), np.vstack(rows))

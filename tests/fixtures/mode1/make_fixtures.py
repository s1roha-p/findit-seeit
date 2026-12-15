"""Regenerate the synthetic Mode 1 detection fixtures and their ground-truth annotations.

Run from the repository root in the project environment:

    conda run -n findsee --no-capture-output python -B tests/fixtures/mode1/make_fixtures.py

Inputs: ``tests/fixtures/mode1/desk.png`` (a synthetic drawing of a phone on the left and a TV remote on the
right on a flat beige background; no people, no personal data).

Outputs (all in this folder, overwritten deterministically):

- ``desk_overlap.png``: the same scene with the remote pasted so that it covers the phone's right third, to
  check that class-agnostic NMS at IoU 0.8 keeps two overlapping objects of different kinds.
- ``empty.png``: background only, a negative image on which every detection is a false positive.
- ``annotations.json``: ``eval/eval_mode1_detect.py`` annotation file (split ``synthetic``) with boxes measured
  from the pixels (connected regions that differ from the background), never from detector output.

Box convention: half-open integer pixel boxes ``[x1, y1, x2, y2]`` covering the full object extent, including
the part of the phone hidden behind the remote in ``desk_overlap.png`` (amodal box).
"""

from __future__ import annotations

import hashlib  # SHA-256 of each written image for the annotation file.
import json  # Write the annotation file as strict, ASCII-only JSON.
from pathlib import Path  # Portable paths relative to this file.

import cv2  # PNG decoding/encoding and connected-component labelling.
import numpy as np  # Pixel arithmetic on uint8 BGR arrays.

# Folder that holds this script and every fixture it reads or writes.
HERE = Path(__file__).resolve().parent
# Repository root, used to express fixture paths relative to the repository in the annotation file.
REPO_ROOT = HERE.parents[2]
# Per-channel absolute difference (0-255) above which a pixel counts as "not background".
BACKGROUND_TOLERANCE = 12
# Connected regions smaller than this many pixels are anti-aliasing noise, not objects.
MIN_REGION_PIXELS = 1000


def read_png(path: Path) -> np.ndarray:
    """Decode a PNG from bytes (works for non-ASCII Windows paths) into a uint8 BGR (H, W, 3) array."""
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"cannot decode {path}")
    return image


def write_png(path: Path, image: np.ndarray) -> str:
    """Encode ``image`` losslessly to PNG at ``path`` and return the lowercase SHA-256 of the bytes."""
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError(f"cannot encode {path}")
    data = encoded.tobytes()  # Exact bytes on disk; the digest is computed from these.
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def object_mask(image: np.ndarray, background: np.ndarray) -> np.ndarray:
    """Return a bool (H, W) mask of pixels whose colour differs from the flat background colour."""
    # int16 avoids uint8 wrap-around when subtracting; max over channels gives one distance per pixel.
    distance = np.abs(image.astype(np.int16) - background.astype(np.int16)).max(axis=2)
    return distance > BACKGROUND_TOLERANCE


def region_boxes(mask: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Return half-open boxes of the large connected regions of ``mask``, sorted left to right."""
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    boxes = []
    # Label 0 is the background component; every other label is one candidate object.
    for label in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[label])
        if area >= MIN_REGION_PIXELS:
            boxes.append((x, y, x + w, y + h))  # stats give inclusive start and size -> half-open end.
    return sorted(boxes)


def main() -> int:
    """Measure the desk objects, build the overlap and empty scenes, and write ``annotations.json``."""
    desk_path = HERE / "desk.png"
    desk = read_png(desk_path)
    # The top-left pixel is plain background in the drawing; use it as the reference colour (BGR uint8).
    background = desk[0, 0].copy()
    mask = object_mask(desk, background)
    boxes = region_boxes(mask)
    if len(boxes) != 2:
        raise RuntimeError(f"expected two objects in desk.png, found {boxes}")
    phone, remote = boxes  # Sorted by x1: the phone is drawn on the left, the remote on the right.

    # Overlap scene: move the remote left so it covers the right third of the phone, remote in front.
    overlap = desk.copy()
    rx1, ry1, rx2, ry2 = remote
    remote_pixels = desk[ry1:ry2, rx1:rx2]  # (h, w, 3) crop of the remote and its background corners.
    remote_mask = mask[ry1:ry2, rx1:rx2]  # Paste only the remote's own pixels, not the beige corners.
    # Erase the whole old box (remote plus beige corners), so faint anti-aliased edge pixels below the
    # tolerance do not leave a ghost outline at the old position.
    overlap[ry1:ry2, rx1:rx2] = background
    new_x1 = phone[2] - (phone[2] - phone[0]) // 3  # Left edge lands one third inside the phone.
    width = rx2 - rx1  # Remote width in pixels, unchanged by the move.
    target = overlap[ry1:ry2, new_x1:new_x1 + width]  # View into the destination region.
    target[remote_mask] = remote_pixels[remote_mask]
    moved_remote = (new_x1, ry1, new_x1 + width, ry2)

    # Negative scene: the background colour everywhere (same size as the desk drawing).
    empty = np.empty_like(desk)
    empty[:] = background

    # Write the derived images and keep the digest of every fixture for the annotation file.
    digests = {
        "desk.png": hashlib.sha256(desk_path.read_bytes()).hexdigest(),
        "desk_overlap.png": write_png(HERE / "desk_overlap.png", overlap),
        "empty.png": write_png(HERE / "empty.png", empty),
    }
    # Annotation objects per file: English aliases resolve to the canonical zh-TW items in the harness.
    objects = {
        "desk.png": [("phone", phone), ("remote", remote)],
        "desk_overlap.png": [("phone", phone), ("remote", moved_remote)],
        "empty.png": [],
    }
    # Fixture path prefix relative to the repository root, in POSIX form as the harness requires.
    prefix = HERE.relative_to(REPO_ROOT).as_posix()
    annotations = {
        "version": 1,
        "images": [
            {
                "file": f"{prefix}/{name}",
                "split": "synthetic",
                "session": "synth01",
                "sha256": digests[name],
                "objects": [{"label": label, "box": list(box)} for label, box in objects[name]],
            }
            for name in ("desk.png", "desk_overlap.png", "empty.png")
        ],
    }
    text = json.dumps(annotations, indent=2, ensure_ascii=True) + "\n"
    (HERE / "annotations.json").write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

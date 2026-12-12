"""E0 probe (round A4 item 3): why YOLO-World misses the reading glasses at the right edge of phone_08.jpg.

One change per variant against the app's detector settings (CPU, class-agnostic NMS IoU 0.8, the seven
project prompts, default input size 640). For every variant it prints, ASCII only, the best-scoring box that
overlaps the hand-drawn glasses box (IoU with it, label, score) and whether it would pass the app's 0.30
threshold. Nothing is written; no record (exploratory E0 on one public web photo, not a tuning claim).

Variants:
- base         : the full photo as the app sees it.
- pad10        : 10 % mid-grey border on every side, so the glasses no longer touch the frame edge.
- imgsz1280    : model input 1280 instead of 640 (more pixels for a small object).
- crop_right   : the right half of the photo only (a tile), boxes mapped back.
- prompt_glass : prompt "glasses" instead of "reading glasses" (one wording change).
- prompt_eye   : prompt "eyeglasses" instead of "reading glasses".

Run: conda run -n findsee --no-capture-output python -B work/claude-main/A-20261212T1526Z-claude-08d5/glasses_probe.py
"""

from __future__ import annotations  # Forward references in annotations.

import sys  # sys.path bootstrap for src/.
import time  # perf_counter timing per variant.
from pathlib import Path  # Portable paths.

ROOT = Path(__file__).resolve().parents[3]  # Repository root (work/claude-main/<session>/this file).
sys.path.insert(0, str(ROOT / "src"))

import cv2  # noqa: E402  # Image read, padding and cropping.
import numpy as np  # noqa: E402  # Box arithmetic.

from findsee.config import TARGET_ITEMS  # noqa: E402  # Canonical item order (glasses first).
from findsee.mode1 import detect as detect_module  # noqa: E402  # _PROMPTS and the model loader.

PHOTO = ROOT / "tests/fixtures/mode1/web/phone_08.jpg"  # Public Commons photo (SOURCES.md).
GT = (1035, 462, 1280, 700)  # Hand-drawn glasses box (x1, y1, x2, y2), from annotations.json.
APP_THRESHOLD = 0.30  # Operating threshold of the app (config.DEFAULT_DETECTION_SCORE_THRESHOLD).


def iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    """Intersection over union of two (x1, y1, x2, y2) boxes in pixels."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))  # Overlap width.
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))  # Overlap height.
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def run(model, image: np.ndarray, prompts: list[str], *, imgsz: int = 640) -> list[tuple[str, float, tuple]]:
    """Predict with the app's settings at a very low threshold; return (prompt, score, box) per detection."""
    model.set_classes(prompts)
    result = model.predict(source=image, conf=0.01, device="cpu", verbose=False, agnostic_nms=True,
                           iou=0.8, imgsz=imgsz)[0]
    out = []  # One tuple per kept box.
    for box, score, cls in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist(),
                               result.boxes.cls.tolist(), strict=True):
        out.append((prompts[int(cls)], float(score), tuple(box)))
    return out


def report(name: str, dets: list[tuple[str, float, tuple]], seconds: float) -> None:
    """Print the best detection overlapping the glasses box and the best glasses-prompt detection."""
    overlapping = [d for d in dets if iou(d[2], GT) > 0.1]  # Anything on the glasses at all.
    best_any = max(overlapping, key=lambda d: d[1], default=None)
    glasses = [d for d in dets if "glass" in d[0]]  # Detections carrying a glasses prompt.
    best_g = max(glasses, key=lambda d: (iou(d[2], GT), d[1]), default=None)
    def fmt(d):
        """Format one detection compactly."""
        if d is None:
            return "none"
        return f"{d[0]!r} score={d[1]:.3f} iou={iou(d[2], GT):.2f} pass={d[1] >= APP_THRESHOLD}"
    print(f"{name:13s} {seconds*1000:7.1f} ms | best on box: {fmt(best_any)} | best glasses: {fmt(best_g)}")


def main() -> None:
    """Load the model once and run every variant."""
    model = detect_module._load_world()  # Local YOLO-World (sha-checked loader of the app).
    base_prompts = [detect_module._PROMPTS[i] for i in TARGET_ITEMS]  # App prompts, glasses first.
    image = cv2.imread(str(PHOTO))  # BGR uint8, the app's colour order.
    h, w = image.shape[:2]
    print(f"photo {PHOTO.name} {w}x{h}, glasses box {GT}")
    run(model, image, base_prompts)  # Warm-up, not reported.

    t = time.perf_counter(); d = run(model, image, base_prompts); report("base", d, time.perf_counter() - t)

    pad = int(round(0.10 * max(w, h)))  # Border width in pixels.
    padded = cv2.copyMakeBorder(image, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(114, 114, 114))
    t = time.perf_counter(); d = run(model, padded, base_prompts)
    d = [(p, s, (b[0] - pad, b[1] - pad, b[2] - pad, b[3] - pad)) for p, s, b in d]  # Back to photo pixels.
    report("pad10", d, time.perf_counter() - t)

    t = time.perf_counter(); d = run(model, image, base_prompts, imgsz=1280)
    report("imgsz1280", d, time.perf_counter() - t)

    x0 = w // 2  # Left edge of the right-half tile.
    t = time.perf_counter(); d = run(model, np.ascontiguousarray(image[:, x0:]), base_prompts)
    d = [(p, s, (b[0] + x0, b[1], b[2] + x0, b[3])) for p, s, b in d]
    report("crop_right", d, time.perf_counter() - t)

    for name, word in (("prompt_glass", "glasses"), ("prompt_eye", "eyeglasses")):
        prompts = [word] + base_prompts[1:]  # Only the glasses wording changes.
        t = time.perf_counter(); d = run(model, image, prompts); report(name, d, time.perf_counter() - t)


if __name__ == "__main__":
    main()

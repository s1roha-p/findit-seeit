"""Convert YOLO-World open-vocabulary predictions to FindSee detections."""

from collections.abc import Sequence
import math
import os

import numpy as np

from findsee.config import CACHE_DIR, DEFAULT_DETECTION_SCORE_THRESHOLD, MODELS_DIR, TARGET_ITEMS
from findsee.mode2.pipeline import _validate_image
from findsee.types import Detection

# Map shared zh-TW labels to English prompts while keeping model class indices stable.
_PROMPTS = dict(zip(TARGET_ITEMS, (
    "reading glasses", "prescription medicine bag", "remote control",
    "keys", "wallet", "cell phone", "cup",
), strict=True))


def _load_world():
    """Load the local detector only when requested, before opening the camera."""
    weights = MODELS_DIR / "yolov8s-worldv2.pt"
    clip_weights = MODELS_DIR / "clip" / "ViT-B-32.pt"
    for path in (weights, clip_weights):
        if not path.is_file():
            raise FileNotFoundError(f"Mode 1 requires local weights at {path}")

    # Keep framework caches inside the project and disable dependency auto-install.
    os.environ.setdefault("YOLO_CONFIG_DIR", str(CACHE_DIR / "ultralytics"))
    os.environ.setdefault("YOLO_AUTOINSTALL", "False")
    os.environ.setdefault("YOLO_OFFLINE", "True")
    from ultralytics import YOLOWorld, settings

    # Ultralytics looks for its text encoder in weights_dir/clip.
    settings.update({"weights_dir": str(MODELS_DIR)})
    return YOLOWorld(str(weights))


class Detector:
    """Configure prompts once and run CPU inference on one BGR frame at a time."""

    def __init__(self, items: Sequence[str] = TARGET_ITEMS, *, model=None) -> None:
        """Use project prompts for known labels and literal text for custom items."""
        if isinstance(items, (str, bytes)) or not items:
            raise ValueError("items must be a non-empty sequence of labels")
        if any(not isinstance(item, str) or not item.strip() for item in items):
            raise ValueError("each item must be a non-empty string")
        self.items = tuple(item.strip() for item in items)
        prompts = [_PROMPTS.get(item, item) for item in self.items]
        if len(set(prompts)) != len(prompts):
            raise ValueError("duplicate detector prompts")
        self.model = _load_world() if model is None else model
        self.model.set_classes(prompts)

    def detect(self, image: np.ndarray, *, score_threshold: float | None = None) -> list[Detection]:
        """Clip continuous pixel predictions to half-open integer boxes in the source image.

        Args:
            image: uint8 BGR array of shape (H, W, 3), validated by the Mode 2 pipeline check.
            score_threshold: minimum confidence in (0, 1]; ``None`` uses the app default
                ``DEFAULT_DETECTION_SCORE_THRESHOLD`` (0.30). The evaluation harness passes a lower
                floor once per image and filters the result per threshold afterwards.

        Returns:
            Detections with ``score >= score_threshold``, labelled with this detector's items.

        Raises:
            ValueError: invalid image, a threshold that is bool, non-numeric, non-finite or outside
                (0, 1], or an unknown class index from the model.
        """
        _validate_image(image)
        height, width = image.shape[:2]
        # None keeps the app's operating point; any explicit value is checked before inference.
        threshold = DEFAULT_DETECTION_SCORE_THRESHOLD if score_threshold is None else score_threshold
        # bool is an int subclass, so reject it explicitly before the numeric range check.
        if (isinstance(threshold, bool) or not isinstance(threshold, (int, float))
                or not math.isfinite(threshold) or not 0 < threshold <= 1):
            raise ValueError("score_threshold must be a finite number in (0, 1]")
        # Open-vocabulary prompts can assign two labels to the very same object.
        # Keep the best-scoring label at high overlap, retaining separate nearby objects.
        result, = self.model.predict(
            source=image, conf=threshold, device="cpu", verbose=False, agnostic_nms=True, iou=0.8,
        )
        detections = []
        # Each row is one independent box. Round outward to retain edge pixels.
        boxes = result.boxes
        for coords, score, index in zip(
            boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist(), strict=True
        ):
            if score < threshold:
                continue
            if not 0 <= index < len(self.items) or int(index) != index:
                raise ValueError("detector returned an unknown class index")
            left, top, right, bottom = coords
            x1, y1 = max(0, math.floor(left)), max(0, math.floor(top))
            x2, y2 = min(width, math.ceil(right)), min(height, math.ceil(bottom))
            if x1 < x2 and y1 < y2:
                detections.append(Detection(self.items[int(index)], score, (x1, y1, x2, y2)))
        return detections

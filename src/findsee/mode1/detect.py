"""Convert YOLO-World open-vocabulary predictions to FindSee detections."""

from collections.abc import Callable, Sequence  # Callable: injected CLIP classifier type.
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


def _load_world(*, download: bool = False):
    """Load the local detector only when requested, before opening the camera.

    Args:
        download: fetch missing weight files first (verified; see ``findsee.mode1.weights``). A failed or
            mismatched download is reported as ``FileNotFoundError`` naming the file, like a missing one.
    """
    weights = MODELS_DIR / "yolov8s-worldv2.pt"
    clip_weights = MODELS_DIR / "clip" / "ViT-B-32.pt"
    if download:
        from findsee.mode1 import weights as weight_files  # Network code only when asked for.

        try:
            weight_files.download_missing(MODELS_DIR)
        except (OSError, ValueError) as exc:  # URLError and FileExistsError are OSErrors.
            first = weight_files.missing(MODELS_DIR)  # What is still absent after the attempt.
            name = first[0].relative if first else "a weight file"
            raise FileNotFoundError(
                f"Mode 1 requires local weights at {MODELS_DIR / name}; automatic download failed: {exc}"
            ) from exc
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


# Minimum CLIP probability (in [0, 1], softmax over this detector's item prompts) needed to overrule the
# detector's label. Chosen on the nine public web reference photos only (E0, change log 2026-12-12_15-26):
# it relabelled two remotes the detector called "phone" (CLIP 1.00, 0.94) and left a tiny distant phone alone
# (CLIP said glasses at 0.78). Off by default until B-01 dev photos decide.
CLIP_RELABEL_MIN_PROB: float = 0.9


def _clip_classifier(prompts: Sequence[str]) -> Callable[[np.ndarray], np.ndarray]:
    """Build a CPU CLIP ViT-B/32 zero-shot classifier over ``prompts`` from the local weights only.

    Args:
        prompts: English prompt per item, in the detector's item order.

    Returns:
        ``classify(crop_bgr) -> probabilities`` mapping one uint8 BGR crop (h, w, 3) to a float array of
        shape ``(len(prompts),)`` that sums to 1.

    Raises:
        FileNotFoundError: ``models/clip/ViT-B-32.pt`` is missing (nothing is downloaded).
    """
    weights = MODELS_DIR / "clip" / "ViT-B-32.pt"
    if not weights.is_file():
        raise FileNotFoundError(f"CLIP re-check requires local weights at {weights}")
    # Heavy imports only when the optional re-check is requested.
    import clip
    import cv2
    from PIL import Image
    import torch

    # Pass the checked file itself, not the registry name, so a damaged cache can never trigger a download
    # (Codex review C-A3 #5); clip.load reads a path directly.
    model, preprocess = clip.load(str(weights), device="cpu")
    tokens = clip.tokenize([f"a photo of a {prompt}" for prompt in prompts])
    with torch.no_grad():
        text = model.encode_text(tokens).float()
        text /= text.norm(dim=-1, keepdim=True)  # (n_items, 512) unit vectors.

    def classify(crop_bgr: np.ndarray) -> np.ndarray:
        """Return CLIP's softmax probabilities over the item prompts for one BGR crop."""
        rgb = Image.fromarray(cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB))  # CLIP expects PIL RGB.
        with torch.no_grad():
            feature = model.encode_image(preprocess(rgb).unsqueeze(0)).float()
            feature /= feature.norm(dim=-1, keepdim=True)  # (1, 512) unit vector.
            # CLIP's logit scale of 100 turns cosine similarities into a sharp softmax.
            return (100.0 * feature @ text.T).softmax(dim=-1)[0].numpy()

    return classify


class ClipVerifier:
    """Optionally overrule a detector label when CLIP confidently names a different item for the box crop."""

    def __init__(self, items: Sequence[str], *, classify: Callable[[np.ndarray], np.ndarray] | None = None,
                 min_prob: float = CLIP_RELABEL_MIN_PROB) -> None:
        """Prepare one classifier for ``items`` (canonical labels in detector order).

        Args:
            items: labels in the same order as the probabilities returned by ``classify``.
            classify: injected ``crop_bgr -> probabilities`` for tests; ``None`` loads local CLIP.
            min_prob: probability in (0, 1] CLIP's top item needs to replace a different detector label.
        """
        self.items = tuple(items)  # Label per probability index.
        if not 0 < min_prob <= 1:
            raise ValueError("min_prob must be in (0, 1]")
        self.min_prob = float(min_prob)
        self.classify = _clip_classifier([_PROMPTS.get(i, i) for i in self.items]) if classify is None else classify

    def relabel(self, image: np.ndarray, detections: Sequence[Detection]) -> list[Detection]:
        """Return detections with the same boxes and scores, relabelled where CLIP disagrees confidently."""
        result = []
        for det in detections:
            x1, y1, x2, y2 = det.box
            probs = np.asarray(self.classify(image[y1:y2, x1:x2]), dtype=float)  # (n_items,) probabilities.
            if probs.shape != (len(self.items),):
                raise ValueError("classifier returned the wrong number of probabilities")
            best = int(probs.argmax())  # CLIP's preferred item index.
            label = self.items[best]
            # Keep the detector's label unless CLIP names another item with high confidence.
            if label != det.label and probs[best] >= self.min_prob:
                det = Detection(label, det.score, det.box)
            result.append(det)
        return result


class Detector:
    """Configure prompts once and run CPU inference on one BGR frame at a time."""

    def __init__(self, items: Sequence[str] = TARGET_ITEMS, *, model=None, verifier=None,
                 download_weights: bool = False) -> None:
        """Use project prompts for known labels and literal text for custom items.

        Args:
            items: canonical labels to detect.
            model: injected YOLO-World-like model for tests; ``None`` loads the local weights.
            verifier: optional object with ``relabel(image, detections)``, e.g. ``ClipVerifier`` (off by default).
            download_weights: fetch missing weight files (SHA-256 verified, ``findsee.mode1.weights``) before
                loading; only the web app's startup asks for this. ``False`` keeps the offline rule: a
                missing file is a ``FileNotFoundError`` (camera CLI, evaluations, tests).
        """
        if isinstance(items, (str, bytes)) or not items:
            raise ValueError("items must be a non-empty sequence of labels")
        if any(not isinstance(item, str) or not item.strip() for item in items):
            raise ValueError("each item must be a non-empty string")
        self.items = tuple(item.strip() for item in items)
        prompts = [_PROMPTS.get(item, item) for item in self.items]
        if len(set(prompts)) != len(prompts):
            raise ValueError("duplicate detector prompts")
        self.model = _load_world(download=download_weights) if model is None else model
        self.model.set_classes(prompts)
        self.verifier = verifier  # None keeps the detector's own labels (app default).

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
        # Optional second opinion on each box's label; boxes and scores never change.
        if self.verifier is not None:
            detections = self.verifier.relabel(image, detections)
        return detections

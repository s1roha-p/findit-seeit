"""Per-item Mode 1 detection report: recall and precision at IoU >= 0.5 over annotated snapshots.

Backlog item B-01 (Part A). Frozen interface: ``work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md``
section 1.2; protocol: ``docs/project/EVALUATION_PROTOCOL.md`` (Mode 1: recall and precision per item on
snapshots, IoU >= 0.5 counts as found, reported with the detector name, model file and score threshold).

Pipeline:

1. ``load_annotations`` validates a UTF-8 JSON annotation file (images, splits, sessions, boxes) without
   opening any image.
2. ``evaluate`` decodes each image once, verifies its optional SHA-256 and box bounds, calls the detector
   exactly once per image at the lowest requested score threshold, then re-filters those detections for
   every threshold and matches them to the ground truth per label (``match_image``).
3. ``summarize`` turns TP/FP/FN counts into recall and precision (``None`` when undefined, never zero).
4. ``main`` is the CLI: it selects one split, enforces the split/tier rules, prints one ASCII JSON object
   and optionally writes one immutable record through ``eval.records.write_record``.

The real YOLO-World model is only built by the default detector factory inside ``main``; every other
function accepts any object with a ``detect(image, *, score_threshold=...)`` method, so tests can use fakes.
"""

from __future__ import annotations  # Defer annotation evaluation (PEP 563) for forward references.

import argparse  # CLI parsing for the standalone script.
from collections.abc import Callable, Mapping, Sequence  # Abstract container types for validation.
import hashlib  # SHA-256 of image bytes to verify annotated digests.
import importlib.metadata  # Read installed package versions for the record without importing them.
import json  # Annotation parsing and ASCII JSON output.
import math  # math.isfinite for threshold validation.
from pathlib import Path, PurePosixPath, PureWindowsPath  # Portable path handling and absolute checks.
import platform  # OS, CPU architecture and Python version strings for the record.
import re  # Session and SHA-256 syntax checks.
import shlex  # Reproducible command string for the record.
import sys  # sys.path bootstrap, stdout/stderr, interpreter prefix.

# Repository root inferred from this file's location (``<repo_root>/eval/eval_mode1_detect.py``).
_REPO_ROOT: Path = Path(__file__).resolve().parent.parent
# Prepend src/ and the repository root once so local packages shadow any installed copies (as in
# eval/dev_pilot.py); the loop keeps sys.path free of duplicates under pytest.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

import cv2  # noqa: E402  # Image decoding (imdecode supports non-ASCII paths via np.fromfile).
import numpy as np  # noqa: E402  # Raw byte buffers for cv2.imdecode.

from eval.records import (  # noqa: E402  # Immutable record helpers shared by every part.
    file_sha256,  # Streaming SHA-256 of the annotation file.
    get_git_revision,  # "<sha>", "<sha>+dirty" or "unknown" for the record's git_commit.
    make_record_id,  # "<UTC stamp>_<part>_<slug>" record identifiers.
    write_record,  # Validate + exclusive-create the JSON record.
)
from findsee.config import (  # noqa: E402  # Shared Mode 1 vocabulary and operating threshold.
    DEFAULT_DETECTION_SCORE_THRESHOLD,  # App operating score threshold (0.30), always evaluated.
    ITEM_SYNONYMS,  # Read-only alias -> canonical item mapping (zh-TW and lowercase English keys).
    MODELS_DIR,  # <repo>/models, where the local YOLO-World weights live (never loaded here).
    TARGET_ITEMS,  # The seven canonical zh-TW items, in project order.
)
from findsee.types import Detection  # noqa: E402  # Frozen detection dataclass (label, score, box).

# Public API exported by ``from eval.eval_mode1_detect import *``.
__all__ = [
    "DEFAULT_THRESHOLDS",
    "IOU_THRESHOLD",
    "ITEM_KEYS",
    "VALID_SPLITS",
    "box_iou",
    "evaluate",
    "load_annotations",
    "main",
    "match_image",
    "summarize",
]

# Minimum intersection-over-union (unitless, in [0, 1]) for a detection to count as finding an object.
IOU_THRESHOLD: float = 0.5

# Canonical zh-TW item -> ASCII report key, in TARGET_ITEMS order (keeps stdout and records ASCII-only).
ITEM_KEYS: dict[str, str] = dict(
    zip(
        TARGET_ITEMS,
        ("reading_glasses", "drug_bag", "remote", "keys", "wallet", "phone", "cup"),
        strict=True,  # Fails at import if TARGET_ITEMS ever changes length without this table.
    )
)

# Score thresholds swept by default (unitless confidences in (0, 1]); the operating 0.30 is always added.
DEFAULT_THRESHOLDS: tuple[float, ...] = (0.05, 0.10, 0.20, 0.30)

# Dataset splits an annotated image may belong to (EVALUATION_PROTOCOL.md: synthetic E0, dev E1, test E2).
# "web" (LANES 1S): openly licensed public photos with no people, E0 only; never mixed with dev or test,
# because the protocol's dev and test sets are the team's own consented sessions.
VALID_SPLITS: tuple[str, ...] = ("synthetic", "dev", "test", "web")

# Session tag syntax: ASCII alphanumeric start, then up to 63 alphanumerics, underscores or hyphens.
_SESSION_RE: re.Pattern[str] = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")

# Annotated image digest syntax: exactly 64 lowercase hexadecimal characters.
_SHA256_RE: re.Pattern[str] = re.compile(r"[0-9a-f]{64}")

# Keys every image entry must carry (``sha256`` is optional).
_IMAGE_REQUIRED_KEYS: tuple[str, ...] = ("file", "split", "session", "objects")

# Exact key set of one annotated object.
_OBJECT_KEYS: frozenset[str] = frozenset({"label", "box"})

# Evidence tiers allowed per split (EVALUATION_PROTOCOL.md tiers; LANES.md section 1.2).
_ALLOWED_TIERS: dict[str, tuple[str, ...]] = {
    "synthetic": ("E0",),  # Synthetic fixtures only prove the harness runs.
    "dev": ("E0", "E1"),  # Dev snapshots support development numbers.
    "test": ("E2",),  # Frozen test snapshots are only ever a confirmatory E2 run.
    "web": ("E0",),  # Public reference photos only show that the model works on real images.
}

# Default tier per split when --tier is omitted.
_DEFAULT_TIER: dict[str, str] = {"synthetic": "E0", "dev": "E1", "test": "E2", "web": "E0"}

# Class-agnostic NMS IoU used inside findsee.mode1.detect.Detector.detect (recorded, not applied here).
_AGNOSTIC_NMS_IOU: float = 0.8

# Local YOLO-World weight file used by the default detector (hashed for the record, never loaded here).
_MODEL_FILE: Path = MODELS_DIR / "yolov8s-worldv2.pt"


# ---------------------------------------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------------------------------------


def _is_int(value: object) -> bool:
    """Return True when ``value`` is an ``int`` but not a ``bool`` (bool is an int subclass).

    Args:
        value: any candidate value from parsed JSON or a caller.

    Returns:
        ``True`` only for genuine integers.
    """
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_threshold(value: object, *, name: str) -> float:
    """Check one score or IoU threshold: a finite non-bool real number in ``(0, 1]``.

    Args:
        value: candidate threshold.
        name: label used in the error message.

    Returns:
        ``float(value)``.

    Raises:
        ValueError: ``value`` is a bool, not an int/float, NaN/inf, or outside ``(0, 1]``.
    """
    # bool must be rejected before the numeric check because True == 1 would otherwise pass.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a real number in (0, 1]; got {value!r}")
    # Reject NaN and +/-inf, then enforce the half-open range (0, 1].
    if not math.isfinite(value) or not 0 < value <= 1:
        raise ValueError(f"{name} must be a finite number in (0, 1]; got {value!r}")
    return float(value)


def _normalize_thresholds(thresholds: object) -> tuple[float, ...]:
    """Validate a threshold sequence, add the operating threshold, de-duplicate and sort ascending.

    Args:
        thresholds: non-empty sequence of finite numbers in ``(0, 1]`` (not a str/bytes).

    Returns:
        Sorted tuple of distinct floats that always contains ``DEFAULT_DETECTION_SCORE_THRESHOLD``.

    Raises:
        ValueError: not a non-empty sequence, an invalid element, or two distinct values that would
            share one ``f"{t:.2f}"`` report key (they would silently overwrite each other).
    """
    # Strings are sequences too; reject them and any non-sequence (e.g. a bare float or a set).
    if isinstance(thresholds, (str, bytes)) or not isinstance(thresholds, Sequence) or not thresholds:
        raise ValueError(f"thresholds must be a non-empty sequence of numbers; got {thresholds!r}")
    # Validate each element, then union with the operating threshold so the app's point is always reported.
    values = {_validate_threshold(t, name="threshold") for t in thresholds}
    values.add(float(DEFAULT_DETECTION_SCORE_THRESHOLD))
    # Ascending order: the first element is the detector floor passed to detect().
    ordered = tuple(sorted(values))
    # Report keys use two decimals; refuse inputs like 0.301 that would collide with 0.30.
    keys = [f"{t:.2f}" for t in ordered]
    if len(set(keys)) != len(keys):
        raise ValueError(f"thresholds {ordered} collide when formatted to two decimals")
    return ordered


def _validate_file_field(file: object, *, where: str) -> str:
    """Check an annotation ``file`` value: a relative POSIX path with no ``.``/``..``/empty segments.

    Args:
        file: candidate value of an image entry's ``file`` key.
        where: location label for the error message (e.g. ``"images[3]"``).

    Returns:
        The unchanged string.

    Raises:
        ValueError: not a non-empty str, absolute (POSIX root, Windows drive or UNC), contains a
            backslash, or has a ``..``, ``.`` or empty segment.
    """
    # Must be a non-empty string.
    if not isinstance(file, str) or not file:
        raise ValueError(f"{where}.file must be a non-empty string; got {file!r}")
    # Backslashes are Windows separators; annotations use forward slashes only so they are portable.
    if "\\" in file:
        raise ValueError(f"{where}.file must use forward slashes; got {file!r}")
    # Absolute on either platform: "/x", "//server/x", "C:/x" or a bare drive prefix "C:x".
    if PurePosixPath(file).is_absolute() or PureWindowsPath(file).drive or PureWindowsPath(file).is_absolute():
        raise ValueError(f"{where}.file must be relative to the image root; got {file!r}")
    # Raw split keeps empty segments ("a//b", "a/") visible, unlike PurePosixPath normalization.
    for segment in file.split("/"):
        if segment in ("", ".", ".."):
            raise ValueError(f"{where}.file has an empty, '.' or '..' segment; got {file!r}")
    return file


def _validate_box(box: object, *, where: str) -> tuple[int, int, int, int]:
    """Check one annotated box: a JSON list of four non-bool ints with ``0 <= x1 < x2`` and ``0 <= y1 < y2``.

    Args:
        box: candidate ``box`` value (pixel coordinates, half-open).
        where: location label for the error message.

    Returns:
        ``(x1, y1, x2, y2)`` as a tuple of ints.

    Raises:
        ValueError: wrong type, length, element type or ordering.
    """
    # JSON arrays parse to list; anything else (dict, str, tuple from a caller) is rejected.
    if not isinstance(box, list) or len(box) != 4 or not all(_is_int(v) for v in box):
        raise ValueError(f"{where}.box must be a list of four ints; got {box!r}")
    x1, y1, x2, y2 = box  # Left, top (inclusive) and right, bottom (exclusive) pixel coordinates.
    # Non-negative origin and strictly positive width and height.
    if not (0 <= x1 < x2 and 0 <= y1 < y2):
        raise ValueError(f"{where}.box must satisfy 0 <= x1 < x2 and 0 <= y1 < y2; got {box!r}")
    return (x1, y1, x2, y2)


# ---------------------------------------------------------------------------------------------------------
# Annotation loading
# ---------------------------------------------------------------------------------------------------------


def load_annotations(path: Path | str, *, image_root: Path | str) -> list[dict]:
    """Read and validate a Mode 1 annotation file without opening any image.

    Args:
        path: UTF-8 JSON file ``{"version": 1, "images": [...]}`` (format in LANES.md section 1.2).
        image_root: directory that every image ``file`` is relative to.

    Returns:
        One dict per image in file order with keys ``file`` (str as given), ``path``
        (``Path(image_root) / file``), ``split``, ``session``, ``sha256`` (str or ``None``) and
        ``objects`` (list of ``(canonical_label, (x1, y1, x2, y2))`` tuples in file order).

    Raises:
        FileNotFoundError: ``path`` does not exist.
        ValueError: invalid JSON or any violation listed in LANES.md section 1.2.
    """
    # Explicit UTF-8 so zh-TW labels parse identically on every OS; JSONDecodeError is a ValueError.
    with Path(path).open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Top level: an object with the int version 1 (bool True == 1 is rejected by _is_int).
    if not isinstance(data, dict):
        raise ValueError("annotation file must contain a JSON object")
    if not _is_int(data.get("version")) or data["version"] != 1:
        raise ValueError(f"annotation version must be the int 1; got {data.get('version')!r}")
    images = data.get("images")  # Raw list of image entries.
    if not isinstance(images, list) or not images:
        raise ValueError("annotation 'images' must be a non-empty list")

    root = Path(image_root)  # Base directory joined with each relative file path.
    seen_files: set[str] = set()  # File strings already listed, to reject duplicates.
    result: list[dict] = []  # Validated per-image dicts in file order.
    for index, entry in enumerate(images):
        where = f"images[{index}]"  # Location label for error messages.
        if not isinstance(entry, dict):
            raise ValueError(f"{where} must be a JSON object")
        missing = [key for key in _IMAGE_REQUIRED_KEYS if key not in entry]
        if missing:
            raise ValueError(f"{where} lacks required keys {missing}")

        # Relative, normalized, unique file path.
        file = _validate_file_field(entry["file"], where=where)
        if file in seen_files:
            raise ValueError(f"{where}.file {file!r} appears more than once")
        seen_files.add(file)

        # Split must be one of the protocol's three splits.
        split = entry["split"]
        if not isinstance(split, str) or split not in VALID_SPLITS:
            raise ValueError(f"{where}.split must be one of {VALID_SPLITS}; got {split!r}")

        # Session tag: short ASCII identifier (fullmatch rejects trailing newlines).
        session = entry["session"]
        if not isinstance(session, str) or _SESSION_RE.fullmatch(session) is None:
            raise ValueError(f"{where}.session must match [A-Za-z0-9][A-Za-z0-9_-]{{0,63}}; got {session!r}")

        # Optional digest: absent or null -> None; otherwise 64 lowercase hex characters.
        sha256 = entry.get("sha256")
        if sha256 is not None and (not isinstance(sha256, str) or _SHA256_RE.fullmatch(sha256) is None):
            raise ValueError(f"{where}.sha256 must be 64 lowercase hex characters or null; got {sha256!r}")

        # Objects: a list (empty = negative image) of {"label", "box"} objects.
        raw_objects = entry["objects"]
        if not isinstance(raw_objects, list):
            raise ValueError(f"{where}.objects must be a list")
        objects: list[tuple[str, tuple[int, int, int, int]]] = []  # (canonical label, box) pairs.
        for obj_index, obj in enumerate(raw_objects):
            obj_where = f"{where}.objects[{obj_index}]"  # Location label for this object.
            if not isinstance(obj, dict) or set(obj) != _OBJECT_KEYS:
                raise ValueError(f"{obj_where} must be an object with exactly the keys 'label' and 'box'")
            label = obj["label"]  # Alias or canonical item name as annotated.
            if not isinstance(label, str) or label not in ITEM_SYNONYMS:
                raise ValueError(f"{obj_where}.label is not a known item or synonym; got {label!r}")
            # Store the canonical zh-TW item so matching compares like with like.
            objects.append((ITEM_SYNONYMS[label], _validate_box(obj["box"], where=obj_where)))

        result.append(
            {
                "file": file,  # Relative POSIX path exactly as annotated.
                "path": root / file,  # Resolved location on this machine (not opened here).
                "split": split,  # synthetic / dev / test.
                "session": session,  # Capture session tag (independence unit for reporting).
                "sha256": sha256,  # Expected digest of the image bytes, or None.
                "objects": objects,  # Ground-truth (canonical label, box) tuples.
            }
        )
    return result


# ---------------------------------------------------------------------------------------------------------
# Matching and summaries
# ---------------------------------------------------------------------------------------------------------


def box_iou(a: Sequence[int], b: Sequence[int]) -> float:
    """Intersection-over-union of two half-open integer boxes ``(x1, y1, x2, y2)``.

    Args:
        a: first box in pixels.
        b: second box in pixels.

    Returns:
        IoU in ``[0, 1]``; ``0.0`` when the boxes do not overlap, only touch, or the union is empty.
    """
    # Overlap extents (pixels); non-positive means no shared pixel (touching edges give exactly 0).
    inter_w = min(a[2], b[2]) - max(a[0], b[0])
    inter_h = min(a[3], b[3]) - max(a[1], b[1])
    if inter_w <= 0 or inter_h <= 0:
        return 0.0
    intersection = inter_w * inter_h  # Shared area in square pixels.
    area_a = (a[2] - a[0]) * (a[3] - a[1])  # Area of box a in square pixels.
    area_b = (b[2] - b[0]) * (b[3] - b[1])  # Area of box b in square pixels.
    union = area_a + area_b - intersection  # Inclusion-exclusion union area.
    if union <= 0:
        return 0.0
    return float(intersection) / float(union)


def match_image(
    objects: Sequence[tuple[str, Sequence[int]]],
    detections: Sequence[Detection],
    *,
    iou_threshold: float = IOU_THRESHOLD,
) -> dict:
    """Greedily match one image's detections to its ground truth, per label, and count confusions.

    Args:
        objects: ground-truth ``(canonical_label, box)`` tuples.
        detections: ``Detection`` instances (label, score, box) for the same image.
        iou_threshold: minimum IoU for a same-label match (and for counting a cross-label confusion).

    Returns:
        ``{"counts": {label: {"tp", "fp", "fn"}}, "confusions": {(gt_label, predicted_label): count}}``.
        ``counts`` has a key for every label present in ``objects`` or ``detections``; confusions with a
        zero count are absent.
    """
    # Every label seen on either side gets a zero-initialized counter.
    labels = [label for label, _ in objects] + [det.label for det in detections]
    counts: dict[str, dict[str, int]] = {label: {"tp": 0, "fp": 0, "fn": 0} for label in labels}
    confusions: dict[tuple[str, str], int] = {}  # (gt label, detection label) -> FP count.
    matched = [False] * len(objects)  # matched[i]: ground-truth object i already claimed by a TP.
    false_positives: list[Detection] = []  # Unmatched detections, checked for confusions afterwards.

    # Python's sort is stable, so equal scores keep their input order.
    ordered = sorted(detections, key=lambda det: -det.score)
    for det in ordered:
        best_index = -1  # Index of the best unmatched same-label object so far (-1 = none).
        best_iou = -1.0  # Its IoU; strict ">" below keeps the earlier object on ties.
        for index, (label, box) in enumerate(objects):
            if matched[index] or label != det.label:
                continue
            iou = box_iou(box, det.box)
            if iou > best_iou:
                best_index, best_iou = index, iou
        if best_index >= 0 and best_iou >= iou_threshold:
            matched[best_index] = True  # The object is found; it cannot be matched again.
            counts[det.label]["tp"] += 1
        else:
            counts[det.label]["fp"] += 1
            false_positives.append(det)

    # Unclaimed ground truth objects are misses.
    for index, (label, _) in enumerate(objects):
        if not matched[index]:
            counts[label]["fn"] += 1

    # A false positive overlapping an object of another label is a label confusion, not just clutter.
    for det in false_positives:
        best_label: str | None = None  # Label of the best different-label object so far.
        best_iou = -1.0  # Its IoU; strict ">" keeps the earlier object on ties.
        for label, box in objects:
            if label == det.label:
                continue
            iou = box_iou(box, det.box)
            if iou > best_iou:
                best_label, best_iou = label, iou
        if best_label is not None and best_iou >= iou_threshold:
            key = (best_label, det.label)  # (what was there, what the detector called it).
            confusions[key] = confusions.get(key, 0) + 1
    return {"counts": counts, "confusions": confusions}


def _ratio(numerator: int, denominator: int) -> float | None:
    """Return ``numerator / denominator`` or ``None`` when the denominator is zero (undefined, not 0).

    Args:
        numerator: count of successes.
        denominator: count of trials.

    Returns:
        A float in ``[0, 1]`` or ``None``.
    """
    return None if denominator == 0 else numerator / denominator


def _summary_entry(tp: int, fp: int, fn: int) -> dict:
    """Build one summary row from raw counts.

    Args:
        tp: true positives (matched detections).
        fp: false positives (unmatched detections).
        fn: false negatives (missed objects).

    Returns:
        ``{"gt", "tp", "fp", "fn", "recall", "precision"}`` with ``None`` ratios when undefined.
    """
    return {
        "gt": tp + fn,  # Number of annotated objects.
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "recall": _ratio(tp, tp + fn),  # Share of objects found; None without objects.
        "precision": _ratio(tp, tp + fp),  # Share of detections that were right; None without detections.
    }


def summarize(counts: Mapping[str, Mapping[str, int]]) -> dict:
    """Turn per-label TP/FP/FN counts into recall/precision rows plus an ``"all"`` row.

    Args:
        counts: ``{label: {"tp": int, "fp": int, "fn": int}}``.

    Returns:
        ``{label: row, ..., "all": row}`` where each row comes from ``_summary_entry``; ``"all"`` sums
        the counts over every label (micro-average).
    """
    result: dict = {}  # Output rows keyed by label, then "all".
    totals = {"tp": 0, "fp": 0, "fn": 0}  # Running sums for the micro-averaged row.
    for label, row in counts.items():
        result[label] = _summary_entry(row["tp"], row["fp"], row["fn"])
        for key in totals:
            totals[key] += row[key]
    result["all"] = _summary_entry(totals["tp"], totals["fp"], totals["fn"])
    return result


# ---------------------------------------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------------------------------------


def _read_image(image: Mapping) -> np.ndarray:
    """Read, verify and decode one annotated image.

    Args:
        image: one ``load_annotations`` dict (uses ``path``, ``file``, ``sha256``, ``objects``).

    Returns:
        BGR uint8 array of shape ``(H, W, 3)``.

    Raises:
        FileNotFoundError: the file does not exist.
        ValueError: SHA-256 mismatch, undecodable bytes, or an object box beyond the image bounds.
    """
    path = Path(image["path"])  # Location on this machine.
    if not path.is_file():
        raise FileNotFoundError(f"annotated image not found: {image['file']}")
    # np.fromfile + imdecode instead of cv2.imread so non-ASCII Windows paths work.
    raw = np.fromfile(path, dtype=np.uint8)  # 1-D uint8 array of the file's bytes.
    expected = image.get("sha256")  # Annotated digest or None.
    if expected is not None and hashlib.sha256(raw.tobytes()).hexdigest() != expected:
        raise ValueError(f"sha256 mismatch for {image['file']}")
    # cv2.imdecode cannot take an empty buffer; an empty file is simply undecodable.
    decoded = cv2.imdecode(raw, cv2.IMREAD_COLOR) if raw.size else None
    if decoded is None:
        raise ValueError(f"cannot decode image {image['file']}")
    height, width = decoded.shape[:2]  # Pixel dimensions for the box bounds check.
    for label, box in image["objects"]:
        # Half-open boxes may end exactly at the image edge, never beyond it.
        if box[2] > width or box[3] > height:
            raise ValueError(f"box {tuple(box)} exceeds image {width}x{height} in {image['file']}")
    return decoded


def evaluate(
    images: Sequence[Mapping],
    detector: object,
    *,
    thresholds: Sequence[float] = DEFAULT_THRESHOLDS,
    iou_threshold: float = IOU_THRESHOLD,
    items: Sequence[str] = TARGET_ITEMS,
) -> dict:
    """Run the detector once per image and report per-item recall/precision at each score threshold.

    Args:
        images: ``load_annotations`` dicts (already filtered to one split by the caller).
        detector: object with ``detect(image, *, score_threshold) -> list[Detection]``.
        thresholds: score thresholds to report; the operating threshold is always added.
        iou_threshold: IoU needed to count an object as found.
        items: canonical labels to evaluate (each must have an ``ITEM_KEYS`` entry).

    Returns:
        ``{"n_images", "n_sessions", "operating_threshold", "iou_threshold", "thresholds", "per_image"}``
        as specified in LANES.md section 1.2.

    Raises:
        FileNotFoundError: an image is missing.
        ValueError: invalid thresholds/items, a bad image (see ``_read_image``), or a detection whose
            label is not in ``items``.
    """
    ordered = _normalize_thresholds(thresholds)  # Sorted distinct thresholds incl. the operating one.
    iou_threshold = _validate_threshold(iou_threshold, name="iou_threshold")
    item_list = tuple(items)  # Evaluated labels in caller order.
    unknown = [item for item in item_list if item not in ITEM_KEYS]
    if not item_list or unknown:
        raise ValueError(f"items must be a non-empty subset of TARGET_ITEMS; unknown {unknown!r}")
    item_set = frozenset(item_list)  # Fast membership tests.
    floor = ordered[0]  # Lowest threshold: the only one passed to the detector.
    operating = float(DEFAULT_DETECTION_SCORE_THRESHOLD)  # App operating point (0.30).

    # Per-threshold accumulators: label -> counts, and (gt, predicted) -> confusion count.
    totals = {t: {item: {"tp": 0, "fp": 0, "fn": 0} for item in item_list} for t in ordered}
    confusions = {t: {} for t in ordered}
    per_image: list[dict] = []  # Operating-threshold counts per image, input order.
    sessions: set[str] = set()  # Distinct capture sessions.

    for image in images:
        frame = _read_image(image)  # Verified BGR frame.
        sessions.add(image["session"])
        # Ground truth restricted to evaluated items (others are ignored, not counted as misses).
        objects = [(label, box) for label, box in image["objects"] if label in item_set]
        # Single inference per image at the floor; higher thresholds are subsets of this result.
        detections = list(detector.detect(frame, score_threshold=floor))
        for det in detections:
            if det.label not in item_set:
                raise ValueError(f"detector returned label outside items: {det.label!r} in {image['file']}")
        for t in ordered:
            kept = [det for det in detections if det.score >= t]  # Detections reported at threshold t.
            outcome = match_image(objects, kept, iou_threshold=iou_threshold)
            for label, row in outcome["counts"].items():
                for key in ("tp", "fp", "fn"):
                    totals[t][label][key] += row[key]
            for pair, count in outcome["confusions"].items():
                confusions[t][pair] = confusions[t].get(pair, 0) + count
            if t == operating:
                # Per-image row at the operating threshold only.
                image_counts = outcome["counts"].values()
                per_image.append(
                    {
                        "file": image["file"],
                        "gt": len(objects),
                        "tp": sum(row["tp"] for row in image_counts),
                        "fp": sum(row["fp"] for row in image_counts),
                        "fn": sum(row["fn"] for row in image_counts),
                    }
                )

    report: dict = {}  # f"{t:.2f}" -> per-threshold summary.
    for t in ordered:
        summary = summarize(totals[t])  # Rows keyed by canonical label plus "all".
        report[f"{t:.2f}"] = {
            # Every evaluated item appears, keyed by its ASCII name (zero counts, None ratios if absent).
            "items": {ITEM_KEYS[item]: summary[item] for item in item_list},
            "all": summary["all"],
            # Sorted ASCII confusion list; both labels are in items by construction.
            "confusions": sorted(
                (
                    {"gt": ITEM_KEYS[gt], "predicted": ITEM_KEYS[pred], "count": count}
                    for (gt, pred), count in confusions[t].items()
                ),
                key=lambda row: (row["gt"], row["predicted"]),
            ),
        }
    return {
        "n_images": len(images),
        "n_sessions": len(sessions),
        "operating_threshold": operating,
        "iou_threshold": iou_threshold,
        "thresholds": report,
        "per_image": per_image,
    }


# ---------------------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------------------


class _UsageError(Exception):
    """Raised by ``_Parser.error`` so ``main`` returns 2 instead of argparse calling ``sys.exit``."""


class _Parser(argparse.ArgumentParser):
    """ArgumentParser that raises ``_UsageError`` on bad arguments (``main`` must return, not exit)."""

    def error(self, message: str) -> None:  # type: ignore[override]
        """Convert an argparse usage error into ``_UsageError``.

        Args:
            message: argparse's description of the problem.

        Raises:
            _UsageError: always.
        """
        raise _UsageError(f"{self.prog}: error: {message}")


def _build_parser() -> _Parser:
    """Build the CLI parser (LANES.md section 1.2).

    Returns:
        Configured ``_Parser``.
    """
    # Fixed description string (not __doc__, which is None under python -OO).
    parser = _Parser(prog="eval_mode1_detect.py", description="Per-item Mode 1 detection report (B-01).")
    parser.add_argument("--annotations", required=True, help="UTF-8 JSON annotation file")
    parser.add_argument(
        "--image-root", default=None, help="directory image paths are relative to (default: repo root)"
    )
    parser.add_argument("--split", required=True, choices=VALID_SPLITS, help="split to evaluate")
    parser.add_argument("--thresholds", default=None, help="comma-separated score thresholds in (0, 1]")
    parser.add_argument("--tier", default=None, choices=("E0", "E1", "E2"), help="evidence tier")
    parser.add_argument("--write-record", action="store_true", help="also write one record to --results-dir")
    parser.add_argument("--results-dir", default=None, help="record directory (default: work/results/)")
    # LANES 3.3: optional CLIP re-check of each detection's label (off by default, as in the app).
    # "rescue": low-score boxes confirmed by CLIP (round A4); "clip+rescue": both (one CLIP model shared).
    parser.add_argument("--verify", default="none", choices=("none", "clip", "rescue", "clip+rescue"),
                        help="optional CLIP label re-check and/or low-score rescue")
    return parser


def _parse_threshold_list(text: str) -> tuple[float, ...]:
    """Parse ``"0.05,0.10"`` into floats; validation of range happens in ``_normalize_thresholds``.

    Args:
        text: comma-separated numbers.

    Returns:
        Tuple of floats.

    Raises:
        ValueError: an empty or non-numeric element.
    """
    parts = [part.strip() for part in text.split(",")]  # Raw tokens.
    if not parts or any(not part for part in parts):
        raise ValueError(f"--thresholds has an empty element: {text!r}")
    return tuple(float(part) for part in parts)  # float() raises ValueError on junk.


def _display_path(path: Path) -> str:
    """Repo-relative POSIX path when inside the repository, else only the file name (no home paths).

    Args:
        path: file path to describe in a record.

    Returns:
        A short, privacy-safe path string.
    """
    resolved = path.resolve()  # Absolute path for the containment check.
    if resolved.is_relative_to(_REPO_ROOT):
        return resolved.relative_to(_REPO_ROOT).as_posix()
    return resolved.name


def _package_version(name: str) -> str:
    """Installed distribution version from metadata, without importing the package.

    Args:
        name: distribution name (e.g. ``"ultralytics"``).

    Returns:
        Version string or ``"not installed"``.
    """
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "not installed"


def _default_detector_factory(items: Sequence[str], verify: str = "none") -> object:
    """Build the real local YOLO-World detector (imported lazily so tests never touch it).

    Args:
        items: canonical labels to prompt for.
        verify: ``"none"``, ``"clip"`` (``ClipVerifier``), ``"rescue"`` (``ClipRescue``) or
            ``"clip+rescue"`` (both, sharing one local CLIP model).

    Returns:
        ``findsee.mode1.detect.Detector(items)``, optionally with a CLIP verifier and/or rescue.
    """
    from findsee.mode1.detect import ClipRescue, ClipVerifier, Detector  # Lazy: loads weights.

    parts = set(verify.split("+")) - {"none"}  # Requested CLIP components.
    verifier = ClipVerifier(items) if "clip" in parts else None  # None = detector labels only.
    # Reuse the verifier's classifier so CLIP is loaded once.
    rescue = (ClipRescue(items, classify=verifier.classify if verifier else None)
              if "rescue" in parts else None)
    return Detector(items, verifier=verifier, rescue=rescue)


def _detector_description(detector: object, *, default: bool) -> dict:
    """Describe the detector and model file for the record (EVALUATION_PROTOCOL.md Mode 1 fields).

    Args:
        detector: the detector instance used.
        default: whether it came from the default (real YOLO-World) factory.

    Returns:
        ``{"detector", "model_file", "model_sha256"}``; model fields are ``None`` for injected detectors.
    """
    if not default:
        # Injected detector (tests, alternatives): name its class; no model file is known.
        kind = type(detector)
        return {"detector": f"{kind.__module__}.{kind.__qualname__}", "model_file": None, "model_sha256": None}
    # Hash the weights for provenance only (reading bytes; nothing is deserialized here).
    digest = file_sha256(_MODEL_FILE) if _MODEL_FILE.is_file() else None
    return {
        "detector": f"YOLO-World (ultralytics {_package_version('ultralytics')}), CPU",
        "model_file": _display_path(_MODEL_FILE),
        "model_sha256": digest,
    }


def main(
    argv: Sequence[str] | None = None,
    *,
    detector_factory: Callable[[Sequence[str]], object] | None = None,
) -> int:
    """CLI entry point: evaluate one split, print one ASCII JSON object, optionally write a record.

    Args:
        argv: arguments without the program name (``None`` = ``sys.argv[1:]``).
        detector_factory: ``factory(items) -> detector``; ``None`` builds the real local detector.

    Returns:
        0 on success; 2 on usage errors, invalid annotations/images, missing files or a failed record
        write (message on stderr, nothing on stdout, no record).
    """
    arguments = list(sys.argv[1:] if argv is None else argv)  # Kept for the record's command string.
    try:
        args = _build_parser().parse_args(arguments)
    except _UsageError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except SystemExit as exc:  # --help prints and exits 0 via argparse; pass its code through.
        return int(exc.code or 0)

    try:
        # Tier: default per split, then enforce the split/tier table.
        tier = args.tier or _DEFAULT_TIER[args.split]
        if tier not in _ALLOWED_TIERS[args.split]:
            raise _UsageError(f"--tier {tier} is not allowed for split {args.split}")
        if args.split == "test" and (not args.write_record or args.thresholds is not None):
            # The frozen test set is evaluated once, at the operating point, and always recorded.
            raise _UsageError("split test requires --write-record and no --thresholds")
        # Thresholds: test uses the operating point only; otherwise the given or default sweep.
        if args.split == "test":
            thresholds = (float(DEFAULT_DETECTION_SCORE_THRESHOLD),)
        elif args.thresholds is not None:
            thresholds = _parse_threshold_list(args.thresholds)
        else:
            thresholds = DEFAULT_THRESHOLDS
        thresholds = _normalize_thresholds(thresholds)  # Fail on bad values before any loading.

        annotations_path = Path(args.annotations)  # Annotation file given on the command line.
        image_root = _REPO_ROOT if args.image_root is None else Path(args.image_root)
        all_images = load_annotations(annotations_path, image_root=image_root)
        images = [image for image in all_images if image["split"] == args.split]  # Selected split only.
        if not images:
            raise _UsageError(f"no images with split {args.split!r} in {args.annotations}")
        if args.split in ("dev", "test", "web"):
            # Real photos must be pinned by digest so a record always refers to the same bytes.
            unpinned = [image["file"] for image in images if image["sha256"] is None]
            if unpinned:
                raise _UsageError(f"split {args.split} requires sha256 on every image; missing for {unpinned}")

        git_commit: str | None = None  # Resolved once, only when a record is written.
        if args.write_record:
            git_commit = get_git_revision()
            if tier == "E2" and (git_commit == "unknown" or git_commit.endswith("+dirty")):
                # validate_record would refuse later; fail before spending time on inference.
                raise _UsageError(f"E2 requires a clean committed tree; git_commit is {git_commit!r}")

        # Build the detector once, after every cheap check passed.
        use_default = detector_factory is None  # True -> real YOLO-World from local weights.
        if use_default:
            detector = _default_detector_factory(TARGET_ITEMS, args.verify)
        else:
            # Injected factories (tests) build their own detector; --verify is only recorded.
            detector = detector_factory(TARGET_ITEMS)
        metrics = evaluate(images, detector, thresholds=thresholds, items=TARGET_ITEMS)
    except (_UsageError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.write_record:
        assert git_commit is not None  # Set above whenever --write-record is given.
        sessions = sorted({image["session"] for image in images})  # Distinct session tags (ASCII).
        record = {
            "id": make_record_id("A", f"mode1-detect-{args.split}"),
            "part": "A",  # Mode 1 detection is Part A.
            "tier": tier,
            "git_commit": git_commit,
            "machine": f"{platform.system()} {platform.machine()}, CPU inference",
            "environment": (
                f"{Path(sys.prefix).name}, Python {platform.python_version()}, NumPy {np.__version__}, "
                f"OpenCV {cv2.__version__}, ultralytics {_package_version('ultralytics')}"
            ),
            "dataset": {
                "annotations": _display_path(annotations_path),
                "annotations_sha256": file_sha256(annotations_path),
                "split": args.split,
                "n": len(images),  # Images evaluated.
                "sessions": len(sessions),  # Distinct capture sessions (count).
                "session_ids": sessions,  # The session tags themselves (no personal data by syntax).
                "n_objects": sum(len(image["objects"]) for image in images),  # Annotated objects.
            },
            "config": {
                **_detector_description(detector, default=use_default),
                "score_threshold": float(DEFAULT_DETECTION_SCORE_THRESHOLD),  # Operating point.
                "thresholds": list(thresholds),  # All reported thresholds, ascending.
                "detector_score_floor": thresholds[0],  # Value passed to detect() once per image.
                "iou_threshold": IOU_THRESHOLD,
                "agnostic_nms_iou": _AGNOSTIC_NMS_IOU,
                # Requested vs effective re-check: an injected detector may ignore --verify (Codex C-A3 #6).
                "verify_requested": args.verify,
                "verify": "+".join(
                    name for name, attr in (("clip", "verifier"), ("rescue", "rescue"))
                    if getattr(detector, attr, None) is not None
                ) or "none",
                # The verifier's actual relabel threshold, or None when no verifier was attached.
                "clip_relabel_min_prob": getattr(getattr(detector, "verifier", None), "min_prob", None),
                # Rescue band and confirmation threshold actually used, or None without a rescue.
                "rescue": (
                    {
                        "floor": detector.rescue.floor,
                        "below": detector.rescue.below,
                        "min_prob": detector.rescue.min_prob,
                        "max_candidates": detector.rescue.max_candidates,
                    }
                    if getattr(detector, "rescue", None) is not None else None
                ),
                "items": [ITEM_KEYS[item] for item in TARGET_ITEMS],
            },
            "metrics": metrics,
            "runs": 1,
            "limitations": (
                f"{len(images)} {args.split} images from {len(sessions)} sessions; one deterministic CPU run; "
                "recall/precision are micro-counts at IoU >= 0.5 with greedy per-label matching; "
                "ratios are null where undefined."
            ),
            "command": shlex.join(["python", "eval/eval_mode1_detect.py", *arguments]),
        }
        try:
            record_path = write_record(record, results_dir=args.results_dir)
        except (ValueError, OSError) as exc:
            # Keep the measured numbers on stderr so a failed write never loses a run (A-002 practice).
            print(f"error: record not written: {exc}", file=sys.stderr)
            print(json.dumps({"metrics": metrics}, ensure_ascii=True, allow_nan=False), file=sys.stderr)
            return 2
        print(f"record: {record_path}", file=sys.stderr)

    print(json.dumps(metrics, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Zero-PII binary_dark deficit and paper-vs-stroke separability probe (Part C/D, T-5 / A-007).

Contract (frozen): ``work/gemini-main/C-20261130T1553Z-gemini-25c7/LANES.md`` section 1.2.

Measures exact integer adaptive-threshold deficits ``d = M - y`` on the pre-threshold Mode 2
grayscale plane ``y`` (where ``M`` is OpenCV's rounded Gaussian-weighted local mean) so that
``(deficits >= C)`` matches ``cv2.adaptiveThreshold(..., ADAPTIVE_THRESH_GAUSSIAN_C,
THRESH_BINARY_INV, effective_block, C) == 255`` bit-for-bit.

Public API:
- ``DEFAULT_BLOCK_SIZES``: canonical odd block-size sweep tuple ``(21, 31, 45)`` from T-5.
- ``compute_adaptive_deficits``: compute exact ``int16`` adaptive-threshold deficits and clamped
  odd block size for a 2-D ``uint8`` grayscale plane.
- ``probe_paper_and_strokes``: evaluate paper-region vs stroke-region deficit distributions,
  linear separability, and full-frame foreground counts for one BGR image and preset.
- ``main``: zero-file-write CLI accepting ``--image PATH`` or ``--synthetic-card`` plus repeatable
  ``--paper-box`` and ``--stroke-box`` regions, printing strict ASCII JSON to stdout.
"""

from __future__ import annotations

import argparse  # CLI argument parsing for binary-dark deficit probes.
from collections.abc import Sequence  # Abstract sequence checks for box coordinate collections.
import dataclasses  # dataclasses.asdict and dataclasses.replace for Preset inspection and sweeps.
import json  # Strict ASCII JSON stdout serialization (ensure_ascii=True, allow_nan=False).
from pathlib import Path  # Cross-platform filesystem path handling.
import sys  # Standalone sys.path bootstrap and argv handling.

# Resolve repository root from this file's location (<repo_root>/eval/binary_probe.py).
_REPO_ROOT: Path = Path(__file__).resolve().parent.parent
# Prepend src/ and repo root once so standalone execution finds findsee and eval packages.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

import cv2  # OpenCV Gaussian blur, color conversion, and image decoding.
import numpy as np  # Array arithmetic, rounding, clipping, masking, and summary statistics.

from eval.mode2_visuals import render_synthetic_card  # Deterministic synthetic text-card generator.
from findsee.mode2.cli import build_preset_from_args  # Preset builder with validated CLI overrides.
from findsee.mode2.pipeline import (  # Shared Mode 2 constants, validators, and enhancement pipeline.
    ADAPTIVE_BLOCK_SIZE,
    MIN_SIDE,
    _resolve_preset,
    _validate_image,
    enhance,
)
from findsee.types import DENOISE_METHODS, Preset, _is_real_number  # Allowed denoisers and validators.

# Public API exported by ``from eval.binary_probe import *``.
__all__ = [
    "DEFAULT_BLOCK_SIZES",
    "compute_adaptive_deficits",
    "probe_paper_and_strokes",
    "main",
]

# Canonical odd adaptive-threshold block sizes from T-5 (21 narrower, 31 baseline, 45 wider).
DEFAULT_BLOCK_SIZES: tuple[int, ...] = (21, 31, 45)

# Default Traditional Chinese synthetic card lines (pure ASCII \uXXXX escapes in source):
# Line 1: medicine-bag sample title; Line 2: dosage mock-up; Line 3: medication safety disclaimer.
DEFAULT_DIAGNOSTIC_LINES: tuple[str, ...] = (
    "\u85e5\u888b\u6e2c\u8a66\u7bc4\u4f8b",
    "\u6bcf\u65e5\u4e09\u6b21 \u98ef\u5f8c\u670d\u7528",
    "\u50c5\u4f9b\u53c3\u8003 \u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96",
)

# Default margin ratio passed to render_synthetic_card so 3.0x AMD zoom retains all card text.
_SYNTHETIC_MARGIN_RATIO: float = 0.34


# ---------------------------------------------------------------------------------------------------------------
# Validation and parsing helpers.
# ---------------------------------------------------------------------------------------------------------------


def _validate_non_bool_int(value: object, name: str) -> int:
    """Validate that ``value`` is a Python ``int`` (excluding ``bool``).

    Args:
        value: caller-supplied integer value to validate.
        name: parameter name included in error messages.

    Returns:
        The validated ``int`` value.

    Raises:
        ValueError: ``value`` is a ``bool`` or not an ``int``.
    """
    # Reject bool explicitly because bool subclasses int in Python.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an int (not bool); got {value!r}")
    return value


def _validate_block_size(block_size: object) -> int:
    """Validate that ``block_size`` is an odd non-``bool`` integer ``>= 3``.

    Args:
        block_size: requested adaptive-threshold Gaussian kernel width in pixels.

    Returns:
        The validated odd ``int`` block size ``>= 3``.

    Raises:
        ValueError: ``block_size`` is not an odd non-``bool`` ``int >= 3``.
    """
    # Ensure block_size is a plain Python int (not bool, float, or None).
    checked: int = _validate_non_bool_int(block_size, "block_size")
    # OpenCV Gaussian adaptive threshold requires an odd kernel size of at least 3.
    if checked < 3 or checked % 2 == 0:
        raise ValueError(f"block_size must be an odd int >= 3; got {checked!r}")
    return checked


def _validate_thresholds(c_low: object, c_base: object, c_high: object) -> tuple[int, int, int]:
    """Validate integer adaptive-threshold offsets with strict ordering ``c_low < c_base < c_high``.

    Args:
        c_low: lower sensitivity threshold offset ``C`` (non-``bool`` ``int``).
        c_base: baseline threshold offset ``C`` (non-``bool`` ``int``).
        c_high: stricter threshold offset ``C`` (non-``bool`` ``int``).

    Returns:
        Tuple ``(c_low, c_base, c_high)`` of validated ``int`` values.

    Raises:
        ValueError: any threshold is not a non-``bool`` ``int`` or ``c_low < c_base < c_high`` fails.
    """
    # Validate each threshold as a non-bool integer.
    low_i: int = _validate_non_bool_int(c_low, "c_low")
    base_i: int = _validate_non_bool_int(c_base, "c_base")
    high_i: int = _validate_non_bool_int(c_high, "c_high")
    # Require strict ascending order so [c_low, c_base) and [c_base, c_high) are non-empty intervals.
    if not (low_i < base_i < high_i):
        raise ValueError(
            f"thresholds must satisfy c_low < c_base < c_high; got ({low_i}, {base_i}, {high_i})"
        )
    return low_i, base_i, high_i


def _validate_gray_image(gray: object) -> None:
    """Validate that ``gray`` is a 2-D ``uint8`` NumPy array with ``H, W >= MIN_SIDE``.

    Args:
        gray: candidate grayscale plane passed to ``compute_adaptive_deficits``.

    Raises:
        ValueError: ``gray`` is not a ``np.ndarray``, dtype is not ``uint8``, ``ndim != 2``,
            or either side is smaller than ``MIN_SIDE`` (8 px).
    """
    # Require a NumPy ndarray (reject lists, PIL images, None, etc.).
    if not isinstance(gray, np.ndarray):
        raise ValueError(f"gray must be a numpy.ndarray; got {type(gray).__name__}")
    # Require 8-bit unsigned integer grayscale intensities matching OpenCV adaptiveThreshold.
    if gray.dtype != np.uint8:
        raise ValueError(f"gray dtype must be uint8; got {gray.dtype}")
    # Require strictly 2-D shape (H, W); reject 3-channel BGR or 1-D arrays.
    if gray.ndim != 2:
        raise ValueError(f"gray must have 2 dimensions (H, W); got shape {gray.shape}")
    # Enforce Mode 2 minimum spatial extent on both height and width.
    if gray.shape[0] < MIN_SIDE or gray.shape[1] < MIN_SIDE:
        raise ValueError(f"gray height and width must be >= {MIN_SIDE}; got shape {gray.shape}")


def _validate_boxes(
    boxes: object,
    name: str,
    *,
    height: int,
    width: int,
) -> tuple[tuple[int, int, int, int], ...]:
    """Validate a non-empty sequence of ``(x1, y1, x2, y2)`` integer bounding boxes.

    Args:
        boxes: caller-supplied sequence of 4-element integer bounding boxes.
        name: parameter name used in error messages (``"paper_boxes"`` or ``"stroke_boxes"``).
        height: image height ``H`` in pixels (exclusive upper bound for ``y2``).
        width: image width ``W`` in pixels (exclusive upper bound for ``x2``).

    Returns:
        Normalized tuple of ``(x1, y1, x2, y2)`` integer tuples.

    Raises:
        ValueError: ``boxes`` is not a non-empty sequence of 4-int boxes within image bounds.
    """
    # Reject str/bytes/bytearray even though they implement Sequence.
    if isinstance(boxes, (str, bytes, bytearray)) or not isinstance(boxes, Sequence):
        raise ValueError(f"{name} must be a non-empty sequence of (x1, y1, x2, y2) boxes")
    # At least one region box is required so region statistics are well-defined.
    if len(boxes) == 0:
        raise ValueError(f"{name} must not be empty")

    # Validate each individual box and collect normalized 4-tuples.
    normalized: list[tuple[int, int, int, int]] = []
    for idx, box in enumerate(boxes):
        # Reject string/bytes elements or non-sequences of length != 4.
        if isinstance(box, (str, bytes, bytearray)) or not isinstance(box, Sequence) or len(box) != 4:
            raise ValueError(
                f"{name}[{idx}] must be a 4-element sequence (x1, y1, x2, y2); got {box!r}"
            )
        # Validate each coordinate as a non-bool Python int.
        x1: int = _validate_non_bool_int(box[0], f"{name}[{idx}][0] (x1)")
        y1: int = _validate_non_bool_int(box[1], f"{name}[{idx}][1] (y1)")
        x2: int = _validate_non_bool_int(box[2], f"{name}[{idx}][2] (x2)")
        y2: int = _validate_non_bool_int(box[3], f"{name}[{idx}][3] (y2)")
        # Enforce non-empty half-open bounds 0 <= x1 < x2 <= W and 0 <= y1 < y2 <= H.
        if not (0 <= x1 < x2 <= width) or not (0 <= y1 < y2 <= height):
            raise ValueError(
                f"{name}[{idx}]={(x1, y1, x2, y2)} out of bounds for image size (H={height}, W={width})"
            )
        normalized.append((x1, y1, x2, y2))
    return tuple(normalized)


def _build_union_mask(
    boxes: Sequence[tuple[int, int, int, int]],
    *,
    height: int,
    width: int,
) -> np.ndarray:
    """Rasterize a sequence of validated ``(x1, y1, x2, y2)`` boxes into a boolean union mask.

    Overlapping boxes within the same group set the same mask entries to ``True`` so no pixel
    is ever double-counted.

    Args:
        boxes: validated sequence of ``(x1, y1, x2, y2)`` integer box tuples.
        height: image height ``H`` in pixels.
        width: image width ``W`` in pixels.

    Returns:
        Boolean NumPy array of shape ``(H, W)`` where ``True`` marks pixels inside at least one box.
    """
    # Start with an all-False boolean mask matching the image dimensions.
    mask: np.ndarray = np.zeros((height, width), dtype=bool)
    # Paint each half-open rectangle [y1:y2, x1:x2] into the union mask.
    for x1, y1, x2, y2 in boxes:
        mask[y1:y2, x1:x2] = True
    return mask


def _summarize_region_deficits(
    deficits: np.ndarray,
    mask: np.ndarray,
    *,
    c_low: int,
    c_base: int,
    c_high: int,
) -> dict[str, object]:
    """Compute deficit distribution and threshold-band statistics over a non-empty boolean mask.

    Args:
        deficits: 2-D ``int16`` deficit array ``M - y`` of shape ``(H, W)``.
        mask: 2-D boolean mask of shape ``(H, W)`` containing at least one ``True`` pixel.
        c_low: lower threshold offset ``C``.
        c_base: baseline threshold offset ``C``.
        c_high: higher threshold offset ``C``.

    Returns:
        Dictionary of integer counts, min/max/median deficits, and float pixel shares.
    """
    # Extract 1-D int16 vector of deficit values inside the union region mask.
    vals: np.ndarray = deficits[mask]
    # Total unique pixels covered by the region union (guaranteed >= 1 by box validation).
    n: int = int(vals.size)

    # Counts of pixels admitted as foreground at c_low, c_base, and c_high (rule: d >= C).
    count_ge_low: int = int(np.count_nonzero(vals >= c_low))
    count_ge_base: int = int(np.count_nonzero(vals >= c_base))
    count_ge_high: int = int(np.count_nonzero(vals >= c_high))

    # Counts of pixels inside the half-open transition bands [c_base, c_high) and [c_low, c_base).
    count_base_to_high: int = int(np.count_nonzero((vals >= c_base) & (vals < c_high)))
    count_low_to_base: int = int(np.count_nonzero((vals >= c_low) & (vals < c_base)))

    # Return JSON-serializable summary matching LANES.md section 1.2.
    return {
        "pixel_count": n,
        "min_deficit": int(vals.min()),
        "max_deficit": int(vals.max()),
        "median_deficit": float(np.median(vals)),
        "count_ge_c_low": count_ge_low,
        "count_ge_c_base": count_ge_base,
        "count_ge_c_high": count_ge_high,
        "share_ge_c_low": float(count_ge_low / n),
        "share_ge_c_base": float(count_ge_base / n),
        "share_ge_c_high": float(count_ge_high / n),
        "count_in_base_to_high": count_base_to_high,
        "share_in_base_to_high": float(count_base_to_high / n),
        "count_in_low_to_base": count_low_to_base,
        "share_in_low_to_base": float(count_low_to_base / n),
    }


def _load_bgr_image(image_path: Path) -> np.ndarray:
    """Read and decode a BGR ``uint8`` image file using Unicode-safe byte I/O.

    Args:
        image_path: filesystem path to an existing image file.

    Returns:
        Validated BGR ``uint8`` NumPy array of shape ``(H, W, 3)`` with ``H, W >= MIN_SIDE``.

    Raises:
        ValueError: file is missing, empty, unreadable, undecodable, or fails ``_validate_image``.
    """
    # Fail fast with a clear message if the path does not point to an existing file.
    if not image_path.is_file():
        raise ValueError(f"input image file not found: {image_path}")
    # Read raw bytes via np.fromfile so non-ASCII Windows paths work reliably with OpenCV.
    try:
        raw_bytes: np.ndarray = np.fromfile(str(image_path), dtype=np.uint8)
        if raw_bytes.size == 0:
            raise ValueError(f"input image file is empty: {image_path}")
        # Decode raw bytes into a 3-channel BGR uint8 array.
        decoded: np.ndarray | None = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
    except (OSError, cv2.error) as exc:
        raise ValueError(f"could not read or decode input image {image_path}: {exc}") from exc
    # Reject corrupt or unsupported image files where cv2.imdecode returns None.
    if decoded is None or decoded.size == 0:
        raise ValueError(f"could not decode input image: {image_path}")
    # Enforce Mode 2 image contract (BGR uint8, shape (H, W, 3), H and W >= 8).
    _validate_image(decoded)
    return decoded


def _parse_box_spec(raw: str, flag_name: str) -> tuple[int, int, int, int]:
    """Parse one CLI box specification ``"X1,Y1,X2,Y2"`` into a 4-int tuple.

    Args:
        raw: raw CLI string argument passed to ``--paper-box`` or ``--stroke-box``.
        flag_name: CLI flag name included in error messages.

    Returns:
        Tuple ``(x1, y1, x2, y2)`` of parsed Python integers.

    Raises:
        ValueError: ``raw`` does not contain exactly four comma-separated integers.
    """
    # Split on commas and strip surrounding whitespace from each coordinate token.
    parts: list[str] = [part.strip() for part in raw.split(",")]
    # Require exactly four non-empty tokens.
    if len(parts) != 4 or any(part == "" for part in parts):
        raise ValueError(f"{flag_name} must have format X1,Y1,X2,Y2; got {raw!r}")
    # Parse each token strictly as a base-10 integer.
    coords: list[int] = []
    for part in parts:
        try:
            coords.append(int(part, 10))
        except ValueError as exc:
            raise ValueError(f"{flag_name} coordinates must be integers; got {raw!r}") from exc
    return (coords[0], coords[1], coords[2], coords[3])


def _parse_denoisers(raw: str) -> tuple[str, ...]:
    """Parse and validate a comma-separated list of unique denoiser names from ``DENOISE_METHODS``.

    Args:
        raw: comma-separated string supplied to ``--denoisers``.

    Returns:
        Ordered tuple of unique validated denoiser names.

    Raises:
        ValueError: ``raw`` is empty, contains blank entries, duplicates, or unknown denoiser names.
    """
    # Split on commas and strip surrounding whitespace from each token.
    tokens: list[str] = [token.strip() for token in raw.split(",")]
    # Reject empty input or blank entries such as "" or "none,,median".
    if not tokens or any(token == "" for token in tokens):
        raise ValueError("--denoisers must be a non-empty comma-separated list of denoiser names")
    # Track already-seen denoiser names to reject duplicates while preserving caller order.
    seen: set[str] = set()
    validated: list[str] = []
    for token in tokens:
        # Reject any denoiser name not present in findsee.types.DENOISE_METHODS.
        if token not in DENOISE_METHODS:
            raise ValueError(
                f"unknown denoiser {token!r}; allowed denoisers: {DENOISE_METHODS}"
            )
        # Reject duplicate entries so sweep entries stay unambiguous.
        if token in seen:
            raise ValueError(f"duplicate denoiser {token!r} in --denoisers")
        seen.add(token)
        validated.append(token)
    return tuple(validated)


def _parse_sharpens(raw: str) -> tuple[float, ...]:
    """Parse and validate a comma-separated list of unique finite sharpen amounts ``>= 0.0``.

    Args:
        raw: comma-separated string supplied to ``--sharpens``.

    Returns:
        Ordered tuple of unique validated finite ``float`` sharpen amounts ``>= 0.0``.

    Raises:
        ValueError: ``raw`` is empty, contains blank entries, non-finite/negative values, or duplicates.
    """
    # Split on commas and strip surrounding whitespace from each token.
    tokens: list[str] = [token.strip() for token in raw.split(",")]
    # Reject empty input or blank entries.
    if not tokens or any(token == "" for token in tokens):
        raise ValueError("--sharpens must be a non-empty comma-separated list of floats >= 0.0")
    # Track parsed float values to reject duplicates while preserving caller order.
    seen: set[float] = set()
    validated: list[float] = []
    for token in tokens:
        try:
            value: float = float(token)
        except ValueError as exc:
            raise ValueError(f"invalid sharpen value {token!r} in --sharpens") from exc
        # Reject NaN, +/-inf, and negative sharpen amounts.
        if not _is_real_number(value) or value < 0.0:
            raise ValueError(f"sharpen amount must be a finite float >= 0.0; got {token!r}")
        # Normalize -0.0 to 0.0 so duplicate checks treat them identically.
        norm_val: float = 0.0 if value == 0.0 else value
        if norm_val in seen:
            raise ValueError(f"duplicate sharpen amount {norm_val!r} in --sharpens")
        seen.add(norm_val)
        validated.append(norm_val)
    return tuple(validated)


def _parse_blocks(raw: str) -> tuple[int, ...]:
    """Parse and validate a comma-separated list of unique odd block sizes ``>= 3``.

    Args:
        raw: comma-separated string supplied to ``--blocks``.

    Returns:
        Ordered tuple of unique validated odd integer block sizes ``>= 3``.

    Raises:
        ValueError: ``raw`` is empty, contains blank entries, invalid block sizes, or duplicates.
    """
    # Split on commas and strip surrounding whitespace from each token.
    tokens: list[str] = [token.strip() for token in raw.split(",")]
    # Reject empty input or blank entries.
    if not tokens or any(token == "" for token in tokens):
        raise ValueError("--blocks must be a non-empty comma-separated list of odd ints >= 3")
    # Track parsed block sizes to reject duplicates while preserving caller order.
    seen: set[int] = set()
    validated: list[int] = []
    for token in tokens:
        try:
            parsed: int = int(token, 10)
        except ValueError as exc:
            raise ValueError(f"invalid block size {token!r} in --blocks") from exc
        # Reuse shared odd-int >= 3 validation rule.
        checked: int = _validate_block_size(parsed)
        if checked in seen:
            raise ValueError(f"duplicate block size {checked!r} in --blocks")
        seen.add(checked)
        validated.append(checked)
    return tuple(validated)


# ---------------------------------------------------------------------------------------------------------------
# Public functions.
# ---------------------------------------------------------------------------------------------------------------


def compute_adaptive_deficits(
    gray: np.ndarray,
    *,
    block_size: int = ADAPTIVE_BLOCK_SIZE,
) -> tuple[np.ndarray, int]:
    """Compute exact OpenCV adaptive-threshold deficits ``d = M - y`` for a grayscale image.

    Computes the local Gaussian mean ``M`` in ``float32`` with
    ``borderType=cv2.BORDER_REPLICATE | cv2.BORDER_ISOLATED``, rounds half-to-even and clips
    to ``[0, 255]`` as ``int16``, and subtracts ``gray.astype(np.int16)``. This matches
    ``cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV,
    effective_block, C) == 255`` bit-for-bit via ``(deficits >= C)``.

    Args:
        gray: 2-D ``uint8`` NumPy array of shape ``(H, W)`` with ``H, W >= MIN_SIDE`` (8).
            Never mutated.
        block_size: requested odd adaptive-threshold block size ``>= 3`` (default ``31``).

    Returns:
        Tuple ``(deficits, effective_block)`` where ``deficits`` is an ``int16`` NumPy array of
        shape ``(H, W)`` and ``effective_block`` is the clamped odd ``int`` block size actually
        applied (matching ``findsee.mode2.pipeline._adaptive_block_size``).

    Raises:
        ValueError: ``gray`` is not a 2-D ``uint8`` array with ``H, W >= 8``, or ``block_size``
            is not an odd non-``bool`` ``int >= 3``.
    """
    # Validate grayscale input plane and requested odd block size up front.
    _validate_gray_image(gray)
    req_block: int = _validate_block_size(block_size)

    # Compute effective odd block size clamped to image extent, matching pipeline._adaptive_block_size.
    h: int = int(gray.shape[0])
    w: int = int(gray.shape[1])
    shorter_side: int = min(h, w)
    largest_odd: int = shorter_side if shorter_side % 2 == 1 else shorter_side - 1
    effective_block: int = max(3, min(req_block, largest_odd))

    # Compute Gaussian-weighted local mean in float32 with OpenCV's exact adaptiveThreshold border mode.
    local_mean_f32: np.ndarray = cv2.GaussianBlur(
        gray.astype(np.float32),
        (effective_block, effective_block),
        0,
        borderType=cv2.BORDER_REPLICATE | cv2.BORDER_ISOLATED,
    )
    # Round half-to-even and saturate to [0, 255] as int16 so .5 ties match OpenCV saturate_cast<uchar>.
    local_mean_i16: np.ndarray = np.clip(np.rint(local_mean_f32), 0, 255).astype(np.int16)
    # Integer deficit d = M - y in [-255, 255]; foreground at integer offset C is exactly (deficits >= C).
    deficits: np.ndarray = local_mean_i16 - gray.astype(np.int16)
    return deficits, effective_block


def probe_paper_and_strokes(
    image: np.ndarray,
    preset: Preset | str,
    *,
    paper_boxes: Sequence[Sequence[int]],
    stroke_boxes: Sequence[Sequence[int]],
    block_size: int = ADAPTIVE_BLOCK_SIZE,
    c_low: int = 6,
    c_base: int = 10,
    c_high: int = 14,
) -> dict[str, object]:
    """Probe pre-threshold adaptive deficits on marked paper and stroke boxes for one preset.

    Reconstructs the exact pre-threshold grayscale plane ``y`` via
    ``enhance(image, dataclasses.replace(resolved, display="plain"))`` followed by
    ``cv2.cvtColor(..., cv2.COLOR_BGR2GRAY)``, so deficit measurements are independent of
    ``resolved.display``. Unions overlapping boxes within ``paper_boxes`` and within
    ``stroke_boxes`` and rejects any overlap between paper and stroke masks.

    Args:
        image: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        preset: ``Preset`` instance or registered preset name string.
        paper_boxes: non-empty sequence of ``(x1, y1, x2, y2)`` integer boxes marking blank paper.
        stroke_boxes: non-empty sequence of ``(x1, y1, x2, y2)`` integer boxes marking ink strokes.
        block_size: requested odd adaptive-threshold block size ``>= 3`` (default ``31``).
        c_low: lower threshold offset ``C`` (default ``6``).
        c_base: baseline threshold offset ``C`` (default ``10``).
        c_high: higher threshold offset ``C`` (default ``14``).

    Returns:
        JSON-serializable dictionary with preset metadata, effective block size, thresholds,
        normalized boxes, paper/stroke deficit summaries, linear separability diagnostics, and
        full-frame foreground pixel count/share at ``c_base``.

    Raises:
        ValueError: invalid image, block size, threshold ordering, box coordinates, or paper/stroke
            mask overlap.
        KeyError: ``preset`` is an unknown preset name string.
        TypeError: ``preset`` is neither a ``Preset`` nor a ``str``.
    """
    # Validate image, resolve preset, and check scalar parameters before any computation.
    _validate_image(image)
    resolved: Preset = _resolve_preset(preset)
    req_block: int = _validate_block_size(block_size)
    c_lo, c_mid, c_hi = _validate_thresholds(c_low, c_base, c_high)

    # Extract input spatial dimensions for box bounds validation and output metadata.
    in_h: int = int(image.shape[0])
    in_w: int = int(image.shape[1])

    # Validate paper and stroke box sequences strictly against image bounds.
    norm_paper: tuple[tuple[int, int, int, int], ...] = _validate_boxes(
        paper_boxes,
        "paper_boxes",
        height=in_h,
        width=in_w,
    )
    norm_stroke: tuple[tuple[int, int, int, int], ...] = _validate_boxes(
        stroke_boxes,
        "stroke_boxes",
        height=in_h,
        width=in_w,
    )

    # Rasterize union masks within each group so intra-group overlap never double-counts pixels.
    paper_mask: np.ndarray = _build_union_mask(norm_paper, height=in_h, width=in_w)
    stroke_mask: np.ndarray = _build_union_mask(norm_stroke, height=in_h, width=in_w)
    # Reject any pixel belonging to both paper and stroke masks.
    if bool(np.any(paper_mask & stroke_mask)):
        raise ValueError("paper_boxes and stroke_boxes must not overlap")

    # Reconstruct exact pre-threshold grayscale plane regardless of resolved.display.
    plain_preset: Preset = dataclasses.replace(resolved, display="plain")
    plain_bgr: np.ndarray = enhance(image, plain_preset)
    gray: np.ndarray = cv2.cvtColor(plain_bgr, cv2.COLOR_BGR2GRAY)

    # Compute exact int16 adaptive deficits and effective clamped odd block size.
    deficits, effective_block = compute_adaptive_deficits(gray, block_size=req_block)

    # Summarize paper and stroke deficit distributions over their union masks.
    paper_stats: dict[str, object] = _summarize_region_deficits(
        deficits,
        paper_mask,
        c_low=c_lo,
        c_base=c_mid,
        c_high=c_hi,
    )
    stroke_stats: dict[str, object] = _summarize_region_deficits(
        deficits,
        stroke_mask,
        c_low=c_lo,
        c_base=c_mid,
        c_high=c_hi,
    )

    # Evaluate T-5 linear separability: integer C exists with P < C <= I iff max_paper < min_stroke.
    max_paper_deficit: int = int(paper_stats["max_deficit"])
    min_stroke_deficit: int = int(stroke_stats["min_deficit"])
    is_separable: bool = bool(max_paper_deficit < min_stroke_deficit)
    separating_c_range: list[int] | None = (
        [max_paper_deficit + 1, min_stroke_deficit] if is_separable else None
    )
    separability: dict[str, object] = {
        "max_paper_deficit": max_paper_deficit,
        "min_stroke_deficit": min_stroke_deficit,
        "is_linearly_separable": is_separable,
        "separating_c_range": separating_c_range,
    }

    # Measure full-frame binary foreground pixel count and share at baseline offset c_base.
    full_fg: int = int(np.count_nonzero(deficits >= c_mid))
    full_fg_share: float = float(full_fg / deficits.size)

    # Return JSON-serializable probe report matching LANES.md section 1.2.
    return {
        "preset": resolved.name,
        "preset_config": dataclasses.asdict(resolved),
        "input_shape": [in_h, in_w, 3],
        "requested_block_size": int(req_block),
        "effective_block_size": int(effective_block),
        "thresholds": {
            "c_low": int(c_lo),
            "c_base": int(c_mid),
            "c_high": int(c_hi),
        },
        "paper_boxes": [[int(x) for x in box] for box in norm_paper],
        "stroke_boxes": [[int(x) for x in box] for box in norm_stroke],
        "paper": paper_stats,
        "strokes": stroke_stats,
        "separability": separability,
        "full_frame_foreground_pixels_at_base": full_fg,
        "full_frame_foreground_share_at_base": full_fg_share,
    }


# ---------------------------------------------------------------------------------------------------------------
# CLI entry point.
# ---------------------------------------------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for ``eval/binary_probe.py``.

    Returns:
        Configured ``argparse.ArgumentParser`` instance.
    """
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        prog="eval.binary_probe",
        description=(
            "Zero-PII binary_dark adaptive-deficit and paper-vs-stroke separability probe "
            "(prints ASCII JSON, writes zero files)."
        ),
    )

    # Require exactly one input source: an image file on disk OR an in-memory synthetic card.
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "--image",
        type=Path,
        default=None,
        help="Path to an input BGR/color image file to probe.",
    )
    source_group.add_argument(
        "--synthetic-card",
        action="store_true",
        default=False,
        help="Render an in-memory synthetic Traditional Chinese test card to probe.",
    )

    # Synthetic card rendering options.
    parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="PRNG seed for --synthetic-card Gaussian noise (default: 0).",
    )
    parser.add_argument(
        "--font-size",
        type=int,
        default=24,
        help="Requested font size in pixels for --synthetic-card (default: 24).",
    )

    # Repeatable required box options marking blank paper and ink stroke regions.
    parser.add_argument(
        "--paper-box",
        action="append",
        required=True,
        type=str,
        help="Paper-only box X1,Y1,X2,Y2 in output pixel coordinates (repeatable, required).",
    )
    parser.add_argument(
        "--stroke-box",
        action="append",
        required=True,
        type=str,
        help="Stroke-only box X1,Y1,X2,Y2 in output pixel coordinates (repeatable, required).",
    )

    # Preset selection and single/sweep override flags.
    parser.add_argument(
        "--preset",
        type=str,
        default="amd",
        help="Base Mode 2 preset name (default: amd).",
    )
    parser.add_argument(
        "--zoom",
        type=float,
        default=None,
        help="Magnification override (>= 1.0).",
    )
    parser.add_argument(
        "--clahe-clip",
        type=float,
        default=None,
        help="CLAHE clip limit override (> 0).",
    )
    parser.add_argument(
        "--blue-gain",
        type=float,
        default=None,
        help="Blue-channel gain override (>= 1.0).",
    )
    parser.add_argument(
        "--denoise",
        type=str,
        default=None,
        help="Single denoiser override (mutually exclusive with --denoisers).",
    )
    parser.add_argument(
        "--denoisers",
        type=str,
        default=None,
        help="Comma-separated unique denoiser names from DENOISE_METHODS to sweep.",
    )
    parser.add_argument(
        "--sharpen",
        type=float,
        default=None,
        help="Single unsharp-mask amount override >= 0.0 (mutually exclusive with --sharpens).",
    )
    parser.add_argument(
        "--sharpens",
        type=str,
        default=None,
        help="Comma-separated unique finite sharpen amounts >= 0.0 to sweep.",
    )

    # Block-size sweep and threshold offset options.
    parser.add_argument(
        "--blocks",
        type=str,
        default=str(ADAPTIVE_BLOCK_SIZE),
        help=f"Comma-separated unique odd block sizes >= 3 to sweep (default: {ADAPTIVE_BLOCK_SIZE}).",
    )
    parser.add_argument(
        "--c-low",
        type=int,
        default=6,
        help="Lower deficit threshold offset C (default: 6).",
    )
    parser.add_argument(
        "--c-base",
        type=int,
        default=10,
        help="Baseline deficit threshold offset C (default: 10).",
    )
    parser.add_argument(
        "--c-high",
        type=int,
        default=14,
        help="Higher deficit threshold offset C (default: 14).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the binary_dark deficit and separability probe CLI and print strict ASCII JSON.

    Writes zero files to disk. Exits with a nonzero ``SystemExit`` via ``parser.error``
    whenever CLI arguments, preset overrides, sweep lists, box coordinates/overlaps, or
    input images are invalid.

    Args:
        argv: optional list of CLI arguments (excluding program name); ``None`` reads ``sys.argv[1:]``.

    Returns:
        Exit code ``0`` on success.
    """
    # Parse raw CLI arguments.
    parser: argparse.ArgumentParser = _build_parser()
    args: argparse.Namespace = parser.parse_args(argv)

    # Reject conflicting single-vs-sweep override flags immediately.
    if args.denoise is not None and args.denoisers is not None:
        parser.error("cannot combine --denoise with --denoisers")
    if args.sharpen is not None and args.sharpens is not None:
        parser.error("cannot combine --sharpen with --sharpens")

    # Validate threshold ordering, sweep lists, and box syntax before touching disk or rendering.
    try:
        c_lo, c_mid, c_hi = _validate_thresholds(args.c_low, args.c_base, args.c_high)
        parsed_blocks: tuple[int, ...] = _parse_blocks(args.blocks)
        parsed_denoisers: tuple[str, ...] | None = (
            _parse_denoisers(args.denoisers) if args.denoisers is not None else None
        )
        parsed_sharpens: tuple[float, ...] | None = (
            _parse_sharpens(args.sharpens) if args.sharpens is not None else None
        )
        parsed_paper_boxes: list[tuple[int, int, int, int]] = [
            _parse_box_spec(spec, "--paper-box") for spec in args.paper_box
        ]
        parsed_stroke_boxes: list[tuple[int, int, int, int]] = [
            _parse_box_spec(spec, "--stroke-box") for spec in args.stroke_box
        ]
        # Build and validate the base Preset from CLI overrides.
        base_preset: Preset = build_preset_from_args(
            args.preset,
            zoom=args.zoom,
            clahe_clip=args.clahe_clip,
            sharpen_amount=args.sharpen,
            denoise=args.denoise,
            blue_gain=args.blue_gain,
        )
    except (ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))

    # Resolve ordered sweep lists, defaulting to the resolved base_preset fields when omitted.
    denoisers: tuple[str, ...] = (
        parsed_denoisers if parsed_denoisers is not None else (base_preset.denoise,)
    )
    sharpens: tuple[float, ...] = (
        parsed_sharpens if parsed_sharpens is not None else (float(base_preset.sharpen_amount),)
    )

    # Load input image from disk or synthesize an in-memory test card.
    try:
        if args.synthetic_card:
            source_label: str = "synthetic_card"
            image: np.ndarray = render_synthetic_card(
                DEFAULT_DIAGNOSTIC_LINES,
                seed=args.seed,
                font_size=args.font_size,
                margin_ratio=_SYNTHETIC_MARGIN_RATIO,
            )
        else:
            source_label = str(args.image)
            image = _load_bgr_image(args.image)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

    # Run ordered nested sweep: denoisers -> sharpens -> blocks.
    probes: list[dict[str, object]] = []
    try:
        for denoiser_name in denoisers:
            for sharpen_val in sharpens:
                variant_preset: Preset = dataclasses.replace(
                    base_preset,
                    denoise=denoiser_name,
                    sharpen_amount=sharpen_val,
                )
                for block_val in parsed_blocks:
                    probes.append(
                        probe_paper_and_strokes(
                            image,
                            variant_preset,
                            paper_boxes=parsed_paper_boxes,
                            stroke_boxes=parsed_stroke_boxes,
                            block_size=block_val,
                            c_low=c_lo,
                            c_base=c_mid,
                            c_high=c_hi,
                        )
                    )
    except (ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))

    # Assemble and print strict ASCII JSON payload (no NaN/Infinity, zero files written).
    payload: dict[str, object] = {
        "source": source_label,
        "n_probes": len(probes),
        "probes": probes,
    }
    print(json.dumps(payload, indent=2, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

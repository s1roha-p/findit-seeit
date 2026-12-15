"""Mode 2 sighting-box ROI handoff helpers (Part C): ``crop_box`` and ``enhance_roi``.

Interface (frozen): ``work/gemini-main/C-20261129T2327Z-gemini-e722/LANES.md`` section 1.1.

Purpose:
    Bridge Mode 1 sighting bounding boxes (x1, y1, x2, y2) into Mode 2 low-vision enhancement
    without mutating the caller's full-frame BGR image. ``crop_box`` clamps, pads, and enforces
    a minimum spatial span so small detections near frame edges remain valid Mode 2 inputs;
    ``enhance_roi`` crops the ROI, runs ``findsee.mode2.pipeline.enhance``, and optionally
    resizes the enhanced ROI to a target display size.

Libraries: ``numpy`` and ``opencv-python`` (``cv2``) only (plus Python stdlib).
"""

from __future__ import annotations

import dataclasses  # dataclasses.replace: constructs an updated Preset when zoom_override is given
import math  # math.isfinite: guards against float overflow when scaling box dimensions by pad_ratio
from collections.abc import Sequence  # runtime validation of box and output_size sequences

import cv2  # OpenCV: cv2.resize and interpolation constants for optional output_size scaling
import numpy as np  # array type, contiguous copy handling, shape/dtype checks

from findsee.mode2.pipeline import (  # shared validation, minimum side constant, and pipeline entry point
    MIN_SIDE,
    _resolve_preset,
    _validate_image,
    enhance,
)
from findsee.types import Preset, _is_real_number  # Preset dataclass and finite real-number validator

# Names exported by ``from findsee.mode2.roi import *``.
__all__ = ["crop_box", "enhance_roi"]


# ---------------------------------------------------------------------------------------------------------------
# Internal validation and geometry helpers.
# ---------------------------------------------------------------------------------------------------------------


def _is_strict_int(value: object) -> bool:
    """Return True when ``value`` is a Python ``int`` and not a ``bool``.

    Args:
        value: any object to check.

    Returns:
        True for ``int`` instances excluding ``bool``; False otherwise.
    """
    # bool subclasses int in Python; exclude it so True/False are never silently treated as 1/0 pixels.
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_box(box: object, frame_w: int, frame_h: int) -> tuple[int, int, int, int]:
    """Validate a 4-element integer bounding box ``(x1, y1, x2, y2)`` against frame dimensions.

    Args:
        box: candidate sequence of four integer pixel coordinates ``(x1, y1, x2, y2)``.
        frame_w: source frame width in pixels (``>= MIN_SIDE``).
        frame_h: source frame height in pixels (``>= MIN_SIDE``).

    Returns:
        Validated ``(x1, y1, x2, y2)`` tuple of Python ``int`` values.

    Raises:
        ValueError: ``box`` is not a non-string/bytes ``Sequence`` of length 4, any coordinate is not a
            strict ``int``, ``x1 >= x2`` or ``y1 >= y2``, or the box does not intersect ``[0, W) x [0, H)``.
    """
    # Reject strings/bytes/bytearray even though they implement Sequence, and reject non-sequences.
    if isinstance(box, (str, bytes, bytearray)) or not isinstance(box, Sequence):
        raise ValueError(f"box must be a 4-element Sequence of int; got {type(box).__name__}")
    # Exactly four coordinates (x1, y1, x2, y2) are required.
    if len(box) != 4:
        raise ValueError(f"box must have length 4 (x1, y1, x2, y2); got length {len(box)}")
    # Verify every coordinate is a strict Python int (no bool, float, numpy scalar, or None).
    for idx, coord in enumerate(box):
        if not _is_strict_int(coord):
            raise ValueError(f"box[{idx}] must be an int (not bool); got {coord!r}")
    # Unpack validated integer pixel coordinates.
    x1: int = int(box[0])
    y1: int = int(box[1])
    x2: int = int(box[2])
    y2: int = int(box[3])
    # Require positive width and height in coordinate order.
    if x1 >= x2 or y1 >= y2:
        raise ValueError(f"box must satisfy x1 < x2 and y1 < y2; got ({x1}, {y1}, {x2}, {y2})")
    # Require non-empty intersection with the valid frame rectangle [0, frame_w) x [0, frame_h).
    if not (x2 > 0 and y2 > 0 and x1 < frame_w and y1 < frame_h):
        raise ValueError(
            f"box ({x1}, {y1}, {x2}, {y2}) does not intersect frame bounds [0, {frame_w}) x [0, {frame_h})"
        )
    return (x1, y1, x2, y2)


def _validate_pad_ratio(pad_ratio: object) -> float:
    """Validate ``pad_ratio`` as a finite non-negative real number (excluding ``bool``).

    Args:
        pad_ratio: fractional padding ratio applied to each side of the clamped box.

    Returns:
        Validated ``float`` value ``>= 0.0``.

    Raises:
        ValueError: ``pad_ratio`` is not a finite real number or is negative.
    """
    # Reuse _is_real_number to reject bool, non-numeric objects, NaN, +/-inf, and overflowing ints.
    if not _is_real_number(pad_ratio) or pad_ratio < 0.0:
        raise ValueError(f"pad_ratio must be a finite number >= 0.0; got {pad_ratio!r}")
    # Convert to Python float for subsequent padding arithmetic.
    return float(pad_ratio)


def _validate_min_side(min_side: object, frame_w: int, frame_h: int) -> int:
    """Validate ``min_side`` as a strict ``int`` in ``[MIN_SIDE, min(frame_h, frame_w)]``.

    Args:
        min_side: minimum required cropped width and height in pixels.
        frame_w: source frame width in pixels.
        frame_h: source frame height in pixels.

    Returns:
        Validated ``int`` minimum side length in pixels.

    Raises:
        ValueError: ``min_side`` is not a strict ``int``, is ``< MIN_SIDE``, or exceeds ``min(frame_h, frame_w)``.
    """
    # Minimum side must be a strict int (not bool or float).
    if not _is_strict_int(min_side):
        raise ValueError(f"min_side must be an int (not bool); got {min_side!r}")
    # Upper bound is the shorter frame dimension so the requested minimum span can always fit in the frame.
    max_allowed: int = min(frame_h, frame_w)
    # Check both the Mode 2 pipeline floor (MIN_SIDE == 8) and the frame size ceiling.
    if min_side < MIN_SIDE or min_side > max_allowed:
        raise ValueError(
            f"min_side must be in [{MIN_SIDE}, {max_allowed}] for frame ({frame_h}, {frame_w}); got {min_side!r}"
        )
    return int(min_side)


def _validate_output_size(output_size: object) -> tuple[int, int] | None:
    """Validate ``output_size`` as ``None`` or a 2-element integer sequence ``(out_w, out_h) >= (8, 8)``.

    Args:
        output_size: optional target ``(width, height)`` in pixels.

    Returns:
        ``None`` if ``output_size is None``, else ``(out_w, out_h)`` as a tuple of Python ``int``.

    Raises:
        ValueError: ``output_size`` is not ``None`` and not a valid 2-element Sequence of strict ``int >= MIN_SIDE``.
    """
    # None means keep the enhanced crop at its natural cropped dimensions.
    if output_size is None:
        return None
    # Reject strings/bytes/bytearray and non-sequences.
    if isinstance(output_size, (str, bytes, bytearray)) or not isinstance(output_size, Sequence):
        raise ValueError(f"output_size must be None or a 2-element Sequence of int; got {type(output_size).__name__}")
    # Exactly (out_w, out_h) is required.
    if len(output_size) != 2:
        raise ValueError(f"output_size must have length 2 (out_w, out_h); got length {len(output_size)}")
    # Both width and height must be strict ints >= MIN_SIDE (8 px).
    out_w_raw: object = output_size[0]
    out_h_raw: object = output_size[1]
    if not _is_strict_int(out_w_raw) or not _is_strict_int(out_h_raw):
        raise ValueError(f"output_size elements must be int (not bool); got ({out_w_raw!r}, {out_h_raw!r})")
    # Convert to int and enforce the minimum side floor.
    out_w: int = int(out_w_raw)
    out_h: int = int(out_h_raw)
    if out_w < MIN_SIDE or out_h < MIN_SIDE:
        raise ValueError(f"output_size dimensions must be >= {MIN_SIDE}; got ({out_w}, {out_h})")
    return (out_w, out_h)


def _compute_pad_pixels(span: int, pad_ratio: float, frame_limit: int) -> int:
    """Compute integer padding pixels ``round(span * pad_ratio)``, guarding against float overflow.

    Args:
        span: clamped box width or height in pixels (``>= 1``).
        pad_ratio: validated finite non-negative padding ratio.
        frame_limit: frame width or height in pixels (used as saturation cap on float overflow).

    Returns:
        Non-negative integer padding in pixels.
    """
    # Multiply in float; extreme finite pad_ratio values (e.g. 1e308) may overflow to inf.
    raw_pad: float = float(span) * pad_ratio
    # If overflow occurs, saturating at frame_limit yields the exact same clamped frame interval [0, frame_limit].
    if not math.isfinite(raw_pad):
        return frame_limit
    # Standard Python round-to-even converted to int, matching LANES.md section 1.1.
    return int(round(raw_pad))


def _enforce_min_span(start: int, end: int, min_span: int, limit: int) -> tuple[int, int]:
    """Expand ``[start, end)`` symmetrically to at least ``min_span`` pixels, shifting off frame borders.

    Args:
        start: current inclusive start coordinate in ``[0, limit]``.
        end: current exclusive end coordinate in ``[0, limit]`` with ``start <= end``.
        min_span: required minimum span in pixels (``<= limit``).
        limit: frame bound on this axis (``W`` for x, ``H`` for y).

    Returns:
        Adjusted ``(new_start, new_end)`` within ``[0, limit]`` with ``new_end - new_start >= min_span``.
    """
    # Current span in pixels along this axis.
    cur_span: int = end - start
    # Already wide/tall enough: return unchanged.
    if cur_span >= min_span:
        return (start, end)
    # Deficit in pixels needed to reach min_span.
    need: int = min_span - cur_span
    # Split the deficit symmetrically; when need is odd, the extra pixel goes to the right/bottom side.
    add_before: int = need // 2
    add_after: int = need - add_before
    # Expand outward before shifting back into [0, limit].
    new_start: int = start - add_before
    new_end: int = end + add_after
    # If expansion crossed 0, shift the overshoot to the upper end and pin start to 0.
    if new_start < 0:
        new_end = min(limit, new_end - new_start)
        new_start = 0
    # If expansion crossed limit, shift the overshoot to the lower end and pin end to limit.
    if new_end > limit:
        new_start = max(0, new_start - (new_end - limit))
        new_end = limit
    return (new_start, new_end)


# ---------------------------------------------------------------------------------------------------------------
# Public API.
# ---------------------------------------------------------------------------------------------------------------


def crop_box(
    image: np.ndarray,
    box: Sequence[int],
    *,
    pad_ratio: float = 0.15,
    min_side: int = 8,
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Crop a padded, frame-clamped ROI around a Mode 1 bounding box ``(x1, y1, x2, y2)``.

    Args:
        image: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never modified.
        box: 4-element integer sequence ``(x1, y1, x2, y2)`` with ``x1 < x2``, ``y1 < y2``,
            intersecting ``[0, W) x [0, H)``.
        pad_ratio: finite non-negative fraction of clamped box width/height added to each side
            before clamping to frame bounds (default ``0.15``).
        min_side: minimum cropped width and height in pixels, integer in ``[8, min(H, W)]``
            (default ``8``).

    Returns:
        ``(crop, (rx1, ry1, rx2, ry2))`` where ``crop`` is a newly allocated contiguous BGR
        ``uint8`` array of shape ``(ry2 - ry1, rx2 - rx1, 3)`` and ``(rx1, ry1, rx2, ry2)``
        are the final clamped Python ``int`` coordinates in the source frame.

    Raises:
        ValueError: invalid ``image``, ``box``, ``pad_ratio``, or ``min_side``.
    """
    # Validate the source BGR uint8 image (shape (H, W, 3), H >= 8, W >= 8).
    _validate_image(image)
    # Extract frame height and width as Python ints.
    frame_h: int = int(image.shape[0])
    frame_w: int = int(image.shape[1])

    # Validate bounding box, padding ratio, and minimum side constraints.
    x1, y1, x2, y2 = _validate_box(box, frame_w, frame_h)
    pad_ratio_f: float = _validate_pad_ratio(pad_ratio)
    min_side_i: int = _validate_min_side(min_side, frame_w, frame_h)

    # Clamp the input box to the valid frame rectangle [0, W] x [0, H].
    cx1: int = max(0, x1)
    cy1: int = max(0, y1)
    cx2: int = min(frame_w, x2)
    cy2: int = min(frame_h, y2)

    # Clamped box width and height in pixels (both >= 1 because intersection was validated).
    bw: int = cx2 - cx1
    bh: int = cy2 - cy1

    # Symmetric padding in pixels derived from the clamped box dimensions.
    pad_x: int = _compute_pad_pixels(bw, pad_ratio_f, frame_w)
    pad_y: int = _compute_pad_pixels(bh, pad_ratio_f, frame_h)

    # Expand the clamped box by (pad_x, pad_y) and clamp back to frame bounds.
    rx1: int = max(0, cx1 - pad_x)
    rx2: int = min(frame_w, cx2 + pad_x)
    ry1: int = max(0, cy1 - pad_y)
    ry2: int = min(frame_h, cy2 + pad_y)

    # Enforce min_side on each axis independently, shifting off frame borders when needed.
    rx1, rx2 = _enforce_min_span(rx1, rx2, min_side_i, frame_w)
    ry1, ry2 = _enforce_min_span(ry1, ry2, min_side_i, frame_h)

    # Slice the ROI and force one brand-new C-contiguous copy (C1) so the caller's image never aliases.
    crop: np.ndarray = np.array(image[ry1:ry2, rx1:rx2], dtype=np.uint8, copy=True, order="C")
    # Final clamped ROI rectangle in source-frame pixel coordinates.
    clamped_box: tuple[int, int, int, int] = (int(rx1), int(ry1), int(rx2), int(ry2))
    return (crop, clamped_box)


def enhance_roi(
    image: np.ndarray,
    box: Sequence[int],
    preset: Preset | str,
    *,
    pad_ratio: float = 0.15,
    zoom_override: float | None = None,
    output_size: tuple[int, int] | None = None,
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Crop a Mode 1 sighting ROI and apply Mode 2 low-vision enhancement.

    Args:
        image: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never modified.
        box: 4-element integer sequence ``(x1, y1, x2, y2)`` intersecting ``[0, W) x [0, H)``.
        preset: a ``Preset`` instance or a preset name (``str`` key in ``PRESETS``).
        pad_ratio: finite non-negative padding fraction passed to ``crop_box`` (default ``0.15``).
        zoom_override: optional magnification override ``>= 1.0`` applied via ``dataclasses.replace``
            (default ``None``, keeping ``preset.zoom``).
        output_size: optional target ``(out_w, out_h)`` in pixels (each ``int >= 8``) to resize the
            enhanced ROI to after enhancement (default ``None``, keeping cropped ROI dimensions).

    Returns:
        ``(enhanced, clamped_box)`` where ``enhanced`` is a contiguous BGR ``uint8`` array
        (shape ``(out_h, out_w, 3)`` when ``output_size`` is given, else the cropped ROI shape)
        and ``clamped_box`` is the ``(rx1, ry1, rx2, ry2)`` tuple returned by ``crop_box``.

    Raises:
        KeyError: ``preset`` is an unknown preset name.
        TypeError: ``preset`` is neither a ``Preset`` nor a ``str``.
        ValueError: invalid ``zoom_override``, ``output_size``, ``image``, ``box``, or ``pad_ratio``.
    """
    # Resolve preset first (KeyError for unknown name, TypeError for wrong type).
    resolved: Preset = _resolve_preset(preset)

    # Apply optional zoom_override; Preset.__post_init__ raises ValueError for invalid zoom values.
    if zoom_override is not None:
        effective_preset: Preset = dataclasses.replace(resolved, zoom=zoom_override)
    else:
        effective_preset = resolved

    # Validate output_size before cropping so bad target dimensions fail fast.
    parsed_output_size: tuple[int, int] | None = _validate_output_size(output_size)

    # Crop the ROI with Mode 2's minimum side guarantee (MIN_SIDE == 8).
    crop, clamped_box = crop_box(image, box, pad_ratio=pad_ratio, min_side=MIN_SIDE)

    # Run the Mode 2 enhancement pipeline on the cropped ROI.
    enhanced: np.ndarray = enhance(crop, effective_preset)

    # Resize to output_size only when requested and dimensions differ from the enhanced crop.
    if parsed_output_size is not None:
        out_w, out_h = parsed_output_size
        # Current enhanced height and width in pixels.
        cur_h: int = int(enhanced.shape[0])
        cur_w: int = int(enhanced.shape[1])
        if (cur_w, cur_h) != (out_w, out_h):
            # Use bicubic interpolation when upscaling either axis, area interpolation when downscaling.
            interp: int = cv2.INTER_CUBIC if (out_w > cur_w or out_h > cur_h) else cv2.INTER_AREA
            # Resize and ensure contiguous BGR uint8 layout of shape (out_h, out_w, 3).
            enhanced = np.ascontiguousarray(cv2.resize(enhanced, (out_w, out_h), interpolation=interp))

    return (enhanced, clamped_box)

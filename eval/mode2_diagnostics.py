"""Zero-PII Mode 2 image and pipeline diagnostics for FindSee (Part C/D).

Contract (frozen): ``work/gemini-main/C-20261129T2327Z-gemini-e722/LANES.md`` section 1.2.

Provides pure-NumPy/OpenCV diagnostic measurements for Mode 2 enhancement presets:
- ``compute_crop_box``: exact centre-crop geometry matching ``findsee.mode2.pipeline._crop_center``.
- ``measure_blue_clipping``: exact blue-channel saturation metrics matching
  ``findsee.mode2.pipeline._display_color_precomp``.
- ``measure_binary_speckle``: strict ``binary_dark`` palette verification and 8-connected
  foreground speckle component statistics.
- ``diagnose_preset``: end-to-end luminance, crop geometry, blue clipping (when
  ``display == "color_precomp"``), and binary speckle (when ``display == "binary_dark"``)
  diagnostics for one BGR ``uint8`` image and preset.
- ``main``: zero-file-write CLI accepting either ``--image PATH`` or ``--synthetic-card`` and
  printing strict ASCII JSON to stdout.
"""

from __future__ import annotations

import argparse  # CLI argument parsing for diagnostic runs.
import dataclasses  # dataclasses.asdict and dataclasses.replace for Preset inspection and sweeps.
import json  # Strict ASCII JSON stdout serialization (ensure_ascii=True, allow_nan=False).
from pathlib import Path  # Cross-platform filesystem path handling.
import sys  # Standalone sys.path bootstrap and argv handling.

# Resolve repository root from this file's location (<repo_root>/eval/mode2_diagnostics.py).
_REPO_ROOT: Path = Path(__file__).resolve().parent.parent
# Prepend src/ and repo root once so standalone execution finds findsee and eval packages.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

import cv2  # OpenCV color conversion, image decoding, and connected-components analysis.
import numpy as np  # Array arithmetic, clipping, masking, and summary statistics.

from eval.mode2_visuals import render_synthetic_card  # Deterministic synthetic text-card generator.
from findsee.mode2.cli import build_preset_from_args  # Preset builder with validated CLI overrides.
from findsee.mode2.pipeline import (  # Shared Mode 2 validation, constants, and enhancement pipeline.
    BINARY_BACKGROUND_BGR,
    BINARY_FOREGROUND_BGR,
    MIN_SIDE,
    _resolve_preset,
    _validate_image,
    enhance,
)
from findsee.types import DENOISE_METHODS, Preset, _is_real_number  # Allowed denoisers and validators.

# Public API exported by ``from eval.mode2_diagnostics import *``.
__all__ = [
    "compute_crop_box",
    "measure_blue_clipping",
    "measure_binary_speckle",
    "diagnose_preset",
    "main",
]

# Default Traditional Chinese synthetic card lines (pure ASCII \uXXXX escapes in source):
# Line 1: medicine-bag sample title; Line 2: dosage mock-up; Line 3: medication safety disclaimer.
DEFAULT_DIAGNOSTIC_LINES: tuple[str, ...] = (
    "\u85e5\u888b\u6e2c\u8a66\u7bc4\u4f8b",
    "\u6bcf\u65e5\u4e09\u6b21 \u98ef\u5f8c\u670d\u7528",
    "\u50c5\u4f9b\u53c3\u8003 \u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96",
)

# Default margin ratio passed to render_synthetic_card so 3.0x AMD zoom retains all card text.
_SYNTHETIC_MARGIN_RATIO: float = 0.34


def _validate_non_bool_int(value: object, name: str, minimum: int) -> int:
    """Validate that ``value`` is a Python ``int`` (excluding ``bool``) and ``>= minimum``.

    Args:
        value: caller-supplied integer value to validate.
        name: parameter name included in error messages.
        minimum: inclusive lower bound.

    Returns:
        The validated ``int`` value.

    Raises:
        ValueError: ``value`` is a ``bool``, not an ``int``, or smaller than ``minimum``.
    """
    # Reject bool explicitly because bool subclasses int in Python.
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an int >= {minimum}; got {value!r}")
    return value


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
        # Reject duplicate entries so output dictionary keys stay unambiguous.
        if token in seen:
            raise ValueError(f"duplicate denoiser {token!r} in --denoisers")
        seen.add(token)
        validated.append(token)
    return tuple(validated)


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


def compute_crop_box(height: int, width: int, zoom: float) -> dict[str, object]:
    """Compute the exact Mode 2 centre-crop bounding box matching ``pipeline._crop_center``.

    Args:
        height: input image height in pixels (non-``bool`` ``int >= 8``).
        width: input image width in pixels (non-``bool`` ``int >= 8``).
        zoom: magnification factor (finite real ``>= 1.0``, ``bool`` excluded).

    Returns:
        Dictionary with keys ``"top"``, ``"left"``, ``"bottom"``, ``"right"``,
        ``"crop_height"``, ``"crop_width"``, and ``"area_fraction"``.

    Raises:
        ValueError: ``height`` or ``width`` is not a non-``bool`` ``int >= 8``, or ``zoom`` is
            not a finite real number ``>= 1.0``.
    """
    # Validate frame dimensions against Mode 2 minimum side length (8 px).
    h: int = _validate_non_bool_int(height, "height", MIN_SIDE)
    w: int = _validate_non_bool_int(width, "width", MIN_SIDE)
    # Validate zoom is a finite real number >= 1.0 (excludes bool, NaN, and inf).
    if not _is_real_number(zoom) or float(zoom) < 1.0:
        raise ValueError(f"zoom must be a finite number >= 1.0; got {zoom!r}")

    # Mirror findsee.mode2.pipeline._crop_center arithmetic exactly.
    if zoom == 1.0:
        # zoom == 1.0 keeps the entire frame without cropping.
        crop_h: int = h
        crop_w: int = w
        top: int = 0
        left: int = 0
    else:
        # Crop dimensions are Python round(side / zoom), clamped to at least 1 pixel.
        crop_h = max(1, round(h / zoom))
        crop_w = max(1, round(w / zoom))
        # Centred top-left offset (integer floor sends any odd leftover pixel to bottom/right).
        top = (h - crop_h) // 2
        left = (w - crop_w) // 2

    # Compute exclusive bottom/right coordinates and retained frame area fraction.
    bottom: int = top + crop_h
    right: int = left + crop_w
    area_fraction: float = float((crop_h * crop_w) / (h * w))

    # Return JSON-serializable crop geometry summary.
    return {
        "top": int(top),
        "left": int(left),
        "bottom": int(bottom),
        "right": int(right),
        "crop_height": int(crop_h),
        "crop_width": int(crop_w),
        "area_fraction": area_fraction,
    }


def measure_blue_clipping(image: np.ndarray, blue_gain: float) -> dict[str, object]:
    """Measure blue-channel saturation under ``pipeline._display_color_precomp`` arithmetic.

    Args:
        image: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        blue_gain: blue-channel gain multiplier (finite real ``>= 1.0``, ``bool`` excluded).

    Returns:
        Dictionary with keys ``"blue_gain"``, ``"clip_threshold_input"``,
        ``"input_at_or_above_threshold_share"``, ``"output_saturated_255_share"``,
        ``"mean_blue_before"``, and ``"mean_blue_after"``.

    Raises:
        ValueError: ``image`` fails ``_validate_image`` or ``blue_gain`` is not a finite real ``>= 1.0``.
    """
    # Validate input image contract before indexing channel 0.
    _validate_image(image)
    # Validate blue_gain matches Preset.blue_gain rules (finite real >= 1.0, not bool).
    if not _is_real_number(blue_gain) or float(blue_gain) < 1.0:
        raise ValueError(f"blue_gain must be a finite number >= 1.0; got {blue_gain!r}")

    # Convert gain to Python float for threshold and JSON output.
    gain_f: float = float(blue_gain)
    # Extract blue channel plane (channel 0 in BGR order, shape (H, W), uint8, read-only view).
    blue_in: np.ndarray = image[..., 0]
    # Cap effective gain at 255.0 exactly as pipeline._display_color_precomp does to avoid float32 overflow.
    effective_gain: float = float(min(gain_f, 255.0))
    # Compute exact float32 scaled, round-half-to-even, clipped uint8 blue output plane.
    blue_out: np.ndarray = np.clip(
        np.rint(blue_in.astype(np.float32) * np.float32(effective_gain)),
        0,
        255,
    ).astype(np.uint8)
    # Theoretical input intensity threshold at or above which blue_in * blue_gain reaches 255.
    threshold: float = 255.0 / gain_f

    # Compute fraction of pixels at/above threshold, fraction saturated to 255, and mean intensities.
    input_above_share: float = float(np.mean(blue_in >= threshold))
    output_sat_share: float = float(np.mean(blue_out == 255))
    mean_before: float = float(np.mean(blue_in))
    mean_after: float = float(np.mean(blue_out))

    # Return JSON-serializable blue clipping diagnostics.
    return {
        "blue_gain": gain_f,
        "clip_threshold_input": threshold,
        "input_at_or_above_threshold_share": input_above_share,
        "output_saturated_255_share": output_sat_share,
        "mean_blue_before": mean_before,
        "mean_blue_after": mean_after,
    }


def measure_binary_speckle(
    binary_bgr: np.ndarray,
    *,
    max_speckle_area_px: int = 16,
) -> dict[str, object]:
    """Verify strict ``binary_dark`` palette compliance and measure small foreground speckle.

    Args:
        binary_bgr: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        max_speckle_area_px: maximum 8-connected component area (in pixels) counted as speckle
            (non-``bool`` ``int >= 1``, default ``16``).

    Returns:
        Dictionary with keys ``"is_strict_binary_dark"``, ``"foreground_share"``,
        ``"foreground_pixels"``, ``"total_components"``, ``"speckle_components"``,
        ``"speckle_pixels"``, ``"speckle_pixel_share_of_fg"``, and ``"max_speckle_area_px"``.

    Raises:
        ValueError: ``binary_bgr`` fails ``_validate_image`` or ``max_speckle_area_px`` is not a
            non-``bool`` ``int >= 1``.
    """
    # Validate image shape/dtype and speckle area threshold up front.
    _validate_image(binary_bgr)
    max_area: int = _validate_non_bool_int(max_speckle_area_px, "max_speckle_area_px", 1)

    # Build uint8 BGR reference arrays for exact yellow foreground and black background pixels.
    fg_bgr: np.ndarray = np.array(BINARY_FOREGROUND_BGR, dtype=np.uint8)
    bg_bgr: np.ndarray = np.array(BINARY_BACKGROUND_BGR, dtype=np.uint8)

    # Boolean masks of shape (H, W) marking exact foreground and background pixels.
    fg_mask: np.ndarray = np.all(binary_bgr == fg_bgr, axis=2)
    bg_mask: np.ndarray = np.all(binary_bgr == bg_bgr, axis=2)
    # True only when every pixel in the frame is strictly foreground or background.
    is_strict_binary_dark: bool = bool(np.all(fg_mask | bg_mask))

    # Total pixel count and foreground pixel count.
    total_pixels: int = int(binary_bgr.shape[0] * binary_bgr.shape[1])
    fg_pixels: int = int(np.count_nonzero(fg_mask))
    foreground_share: float = float(fg_pixels / total_pixels)

    # Label 8-connected foreground components; label 0 is always the background.
    num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
        fg_mask.astype(np.uint8),
        connectivity=8,
    )
    # Exclude background label 0 from the foreground component count.
    total_components: int = max(0, int(num_labels - 1))

    if total_components > 0:
        # Extract per-component pixel areas for labels 1..num_labels-1.
        areas: np.ndarray = stats[1:, cv2.CC_STAT_AREA]
        # Identify components whose area does not exceed max_speckle_area_px.
        speckle_mask: np.ndarray = areas <= max_area
        speckle_components: int = int(np.count_nonzero(speckle_mask))
        speckle_pixels: int = int(np.sum(areas[speckle_mask]))
    else:
        # No foreground components exist in an all-background frame.
        speckle_components = 0
        speckle_pixels = 0

    # Share of foreground pixels belonging to speckle components (None when foreground is empty).
    speckle_pixel_share_of_fg: float | None = (
        float(speckle_pixels / fg_pixels) if fg_pixels > 0 else None
    )

    # Return JSON-serializable binary speckle diagnostics.
    return {
        "is_strict_binary_dark": is_strict_binary_dark,
        "foreground_share": foreground_share,
        "foreground_pixels": fg_pixels,
        "total_components": total_components,
        "speckle_components": speckle_components,
        "speckle_pixels": speckle_pixels,
        "speckle_pixel_share_of_fg": speckle_pixel_share_of_fg,
        "max_speckle_area_px": max_area,
    }


def diagnose_preset(
    image: np.ndarray,
    preset: Preset | str,
    *,
    max_speckle_area_px: int = 16,
) -> dict[str, object]:
    """Run Mode 2 image and pipeline diagnostics for one BGR image and preset.

    Args:
        image: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        preset: ``Preset`` instance or registered preset name string.
        max_speckle_area_px: maximum 8-connected component area (px) counted as speckle when
            ``resolved.display == "binary_dark"`` (non-``bool`` ``int >= 1``, default ``16``).

    Returns:
        Dictionary with keys ``"preset"``, ``"preset_config"``, ``"input_shape"``,
        ``"crop_box"``, ``"luma_mean_in"``, ``"luma_std_in"``, ``"luma_mean_out"``,
        ``"luma_std_out"``, ``"blue_clipping"``, and ``"binary_speckle"``.

    Raises:
        ValueError: ``image`` fails ``_validate_image`` or ``max_speckle_area_px`` is invalid.
        KeyError: ``preset`` is an unknown preset name string.
        TypeError: ``preset`` is neither a ``Preset`` nor a ``str``.
    """
    # Validate image, resolve preset, and validate speckle area threshold up front.
    _validate_image(image)
    resolved: Preset = _resolve_preset(preset)
    max_area: int = _validate_non_bool_int(max_speckle_area_px, "max_speckle_area_px", 1)

    # Run deterministic Mode 2 enhancement pipeline (never mutates input image).
    enhanced: np.ndarray = enhance(image, resolved)

    # Compute 8-bit grayscale luminance mean and standard deviation before and after enhancement.
    gray_in: np.ndarray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray_out: np.ndarray = cv2.cvtColor(enhanced, cv2.COLOR_BGR2GRAY)
    luma_mean_in: float = float(np.mean(gray_in))
    luma_std_in: float = float(np.std(gray_in))
    luma_mean_out: float = float(np.mean(gray_out))
    luma_std_out: float = float(np.std(gray_out))

    # Measure blue clipping on the pre-gain "plain" output only when display == "color_precomp".
    blue_clipping: dict[str, object] | None
    if resolved.display == "color_precomp":
        plain_preset: Preset = dataclasses.replace(resolved, display="plain")
        plain_out: np.ndarray = enhance(image, plain_preset)
        blue_clipping = measure_blue_clipping(plain_out, resolved.blue_gain)
    else:
        blue_clipping = None

    # Measure connected-component speckle only when display == "binary_dark".
    binary_speckle: dict[str, object] | None
    if resolved.display == "binary_dark":
        binary_speckle = measure_binary_speckle(enhanced, max_speckle_area_px=max_area)
    else:
        binary_speckle = None

    # Extract input height and width in pixels for shape and crop box summaries.
    in_h: int = int(image.shape[0])
    in_w: int = int(image.shape[1])

    # Return JSON-serializable diagnostic summary matching LANES.md section 1.2.
    return {
        "preset": resolved.name,
        "preset_config": dataclasses.asdict(resolved),
        "input_shape": [in_h, in_w, 3],
        "crop_box": compute_crop_box(in_h, in_w, float(resolved.zoom)),
        "luma_mean_in": luma_mean_in,
        "luma_std_in": luma_std_in,
        "luma_mean_out": luma_mean_out,
        "luma_std_out": luma_std_out,
        "blue_clipping": blue_clipping,
        "binary_speckle": binary_speckle,
    }


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for ``eval/mode2_diagnostics.py``.

    Returns:
        Configured ``argparse.ArgumentParser`` instance.
    """
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        prog="eval.mode2_diagnostics",
        description="Zero-PII Mode 2 image and pipeline diagnostics (prints ASCII JSON, writes zero files).",
    )
    # Require exactly one input source: an image file on disk OR an in-memory synthetic card.
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument(
        "--image",
        type=Path,
        default=None,
        help="Path to an input BGR/color image file to diagnose.",
    )
    source_group.add_argument(
        "--synthetic-card",
        action="store_true",
        default=False,
        help="Render an in-memory synthetic Traditional Chinese test card to diagnose.",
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

    # Preset selection and one-factor override flags.
    parser.add_argument(
        "--preset",
        type=str,
        default="amd",
        help="Base Mode 2 preset name (default: amd).",
    )
    parser.add_argument(
        "--denoisers",
        type=str,
        default=None,
        help="Comma-separated unique denoiser names from DENOISE_METHODS to sweep.",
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
        "--sharpen",
        type=float,
        default=None,
        help="Unsharp-mask amount override (>= 0).",
    )
    parser.add_argument(
        "--display",
        type=str,
        default=None,
        help="Display mode override (plain, binary_dark, color_precomp).",
    )
    parser.add_argument(
        "--denoise",
        type=str,
        default=None,
        help="Single denoiser override (cannot be combined with --denoisers).",
    )
    parser.add_argument(
        "--blue-gain",
        type=float,
        default=None,
        help="Blue-channel gain override (>= 1.0).",
    )
    parser.add_argument(
        "--max-speckle-area",
        type=int,
        default=16,
        help="Maximum connected-component pixel area counted as speckle (>= 1, default: 16).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run Mode 2 diagnostics from the CLI and print strict ASCII JSON to stdout.

    Writes zero files to disk. Exits with a nonzero ``SystemExit`` via ``parser.error``
    whenever CLI arguments, preset overrides, denoiser lists, or input images are invalid.

    Args:
        argv: optional list of CLI arguments (excluding program name); ``None`` reads ``sys.argv[1:]``.

    Returns:
        Exit code ``0`` on success.
    """
    # Parse raw CLI arguments.
    parser: argparse.ArgumentParser = _build_parser()
    args: argparse.Namespace = parser.parse_args(argv)

    # Reject conflicting --denoise and --denoisers flags immediately.
    if args.denoise is not None and args.denoisers is not None:
        parser.error("cannot combine --denoise with --denoisers")

    # Validate --max-speckle-area >= 1 before loading any image.
    if args.max_speckle_area < 1:
        parser.error(f"--max-speckle-area must be >= 1; got {args.max_speckle_area}")

    # Parse and validate optional --denoisers comma-separated sweep list.
    parsed_denoisers: tuple[str, ...] | None = None
    if args.denoisers is not None:
        try:
            parsed_denoisers = _parse_denoisers(args.denoisers)
        except ValueError as exc:
            parser.error(str(exc))

    # Build and validate the effective Preset before touching the filesystem or rendering.
    try:
        built: Preset = build_preset_from_args(
            args.preset,
            zoom=args.zoom,
            clahe_clip=args.clahe_clip,
            sharpen_amount=args.sharpen,
            display=args.display,
            denoise=args.denoise,
            blue_gain=args.blue_gain,
        )
    except (ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))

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

    # Assemble JSON output payload for either a single preset or a denoiser sweep.
    payload: dict[str, object]
    if parsed_denoisers is None:
        payload = {
            "source": source_label,
            "diagnostics": diagnose_preset(
                image,
                built,
                max_speckle_area_px=args.max_speckle_area,
            ),
        }
    else:
        payload = {
            "source": source_label,
            "denoisers": list(parsed_denoisers),
            "diagnostics": {
                denoiser_name: diagnose_preset(
                    image,
                    dataclasses.replace(built, denoise=denoiser_name),
                    max_speckle_area_px=args.max_speckle_area,
                )
                for denoiser_name in parsed_denoisers
            },
        }

    # Print strict ASCII JSON (no NaN/Infinity, zero files written).
    print(json.dumps(payload, indent=2, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

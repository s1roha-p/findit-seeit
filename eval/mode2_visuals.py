"""Mode 2 visual comparison grids and synthetic Traditional Chinese card renderer (Part C/D).

Interface (frozen): ``work/gemini-main/C-20261129T1720Z-gemini-9a4e/LANES.md`` section 1.4.

Provides:
- ``render_synthetic_card``: deterministic BGR ``uint8`` text card renderer (using Pillow) that
  places text cleanly inside a central ``margin_ratio`` safe box so high-zoom presets (such as
  AMD at 3.0x zoom) never clip characters.
- ``make_comparison_grid``: 2x2 visual grid comparing Original, Sim(condition), Enhanced(preset),
  and Sim(Enhanced).
- ``make_denoiser_grid``: 1xK horizontal strip comparing ``simulate(enhance(image, denoiser))``
  across multiple Mode 2 denoisers.
- ``main``: CLI tool writing PNG grids via ``cv2.imencode`` + ``Path.write_bytes`` (Unicode-safe
  on Windows) and printing pure-ASCII JSON output metadata.
"""

from __future__ import annotations

import argparse  # CLI argument parsing for grid and denoiser-strip generation
from collections.abc import Sequence  # abstract sequence checks for text lines and denoiser lists
import dataclasses  # dataclasses.replace for building validated denoiser Preset variants
import json  # pure-ASCII JSON output in CLI main()
import math  # math.floor for font size downscaling inside the safe margin box
import pathlib  # cross-platform filesystem paths
import sys  # allow standalone execution via `python eval/mode2_visuals.py` without editable install

import cv2  # OpenCV color conversion (RGB -> BGR) and PNG encoding/decoding
import numpy as np  # array buffers, deterministic Gaussian noise, and grid tiling
from PIL import Image, ImageDraw, ImageFont  # Pillow text layout and TrueType font rendering

# Repository root inferred from this file's location (<repo_root>/eval/mode2_visuals.py).
_REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parent.parent
# Register src/ and repo root ahead of third-party site-packages when invoked as a script.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

from eval.simulate import (  # versioned low-vision degradation filters and parameter validator
    DEFAULT_PARAMS_VERSION,
    get_simulation_params,
    simulate,
)
from findsee.config import ensure_safe_derived_output  # guard non-ignored derived raw outputs (A-007)
from findsee.mode2.live import _ascii_label, draw_status  # shared ASCII sanitizer and status overlay
from findsee.mode2.pipeline import _validate_image, enhance  # shared image validator and Mode 2 pipeline
from findsee.mode2.presets import get_preset  # preset name -> Preset lookup
from findsee.types import Preset, _is_real_number  # validated Preset dataclass and finite-real check

# Public API exported by ``from eval.mode2_visuals import *``.
__all__ = [
    "DEFAULT_CJK_FONT_CANDIDATES",
    "make_comparison_grid",
    "make_denoiser_grid",
    "main",
    "render_synthetic_card",
]

# Ordered TrueType font candidates probed when font_name is None (Windows, Linux, macOS, fallback).
DEFAULT_CJK_FONT_CANDIDATES: tuple[str, ...] = (
    "msjh.ttc",
    "mingliu.ttc",
    "NotoSansCJK-Regular.ttc",
    "PingFang.ttc",
    "DejaVuSans.ttf",
)

# Minimum allowed synthetic card width and height in pixels.
_MIN_CARD_SIDE: int = 64

# Minimum allowed font size in points/pixels for synthetic card rendering.
_MIN_FONT_SIZE: int = 8

# Exclusive upper bound on margin_ratio so the central box always retains > 10% of each axis.
_MAX_MARGIN_RATIO: float = 0.45

# Light neutral RGB background color for synthetic text cards (avoids harsh pure-white clipping).
_CARD_BG_RGB: tuple[int, int, int] = (235, 235, 235)

# Dark neutral RGB foreground color for synthetic text glyphs.
_CARD_TEXT_RGB: tuple[int, int, int] = (20, 20, 20)

# Default synthetic card lines in Traditional Chinese (ASCII-only \uXXXX escapes in source):
# Line 1: medicine-bag sample title (Traditional Chinese)
# Line 2: dosage mock-up text (Traditional Chinese)
# Line 3: medication safety disclaimer (Traditional Chinese, DATA_POLICY.md)
_DEFAULT_SYNTHETIC_LINES: tuple[str, ...] = (
    "\u85e5\u888b\u6e2c\u8a66\u7bc4\u4f8b",
    "\u6bcf\u65e5\u4e09\u6b21 \u98ef\u5f8c\u670d\u7528",
    "\u50c5\u4f9b\u53c3\u8003 \u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96",
)


def _resolve_preset(preset: Preset | str) -> Preset:
    """Resolve a ``Preset`` instance or preset name into a validated ``Preset``.

    Args:
        preset: ``Preset`` instance or preset name string.

    Returns:
        Validated ``Preset`` instance.

    Raises:
        KeyError: ``preset`` is an unknown preset name string.
        TypeError: ``preset`` is neither a ``Preset`` nor a ``str``.
    """
    # Return an already-validated Preset unchanged.
    if isinstance(preset, Preset):
        return preset
    # Look up a named preset via findsee.mode2.presets.get_preset (unknown -> KeyError).
    if isinstance(preset, str):
        return get_preset(preset)
    # Reject any other type as a programming error.
    raise TypeError(f"preset must be a Preset or a preset name (str); got {type(preset).__name__}")


def _load_font(
    font_name: str | None,
    font_size: int,
) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, str | None]:
    """Load a Pillow font object and return ``(font, resolved_truetype_name_or_none)``.

    Args:
        font_name: explicit font filename/path, or ``None`` to probe ``DEFAULT_CJK_FONT_CANDIDATES``.
        font_size: font size in pixels/points (``>= _MIN_FONT_SIZE``).

    Returns:
        Tuple ``(font_obj, loaded_font_name)`` where ``loaded_font_name`` is the TrueType font name
        if a TrueType font was loaded, or ``None`` when Pillow's bitmap ``load_default()`` was used.

    Raises:
        ValueError: ``font_name`` is explicitly provided as a non-str or empty string, or rejected
            by ``ImageFont.truetype``.
        OSError: ``font_name`` is explicitly provided and cannot be opened by ``ImageFont.truetype``.
    """
    # Explicit font requested: load directly so missing/unreadable fonts raise OSError/ValueError.
    if font_name is not None:
        if not isinstance(font_name, str) or not font_name.strip():
            raise ValueError(f"font_name must be a non-empty str or None; got {font_name!r}")
        return ImageFont.truetype(font_name, font_size), font_name

    # Auto-probe CJK and fallback TrueType fonts in priority order.
    for candidate in DEFAULT_CJK_FONT_CANDIDATES:
        try:
            return ImageFont.truetype(candidate, font_size), candidate
        except OSError:
            continue

    # Last-resort fallback: Pillow's built-in bitmap font (always available, ASCII-only).
    return ImageFont.load_default(), None


def _measure_lines(
    draw: ImageDraw.ImageDraw,
    lines: Sequence[str],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    line_gap: int,
    fallback_line_height: int,
) -> tuple[list[tuple[str, int, int, int, int]], int, int]:
    """Measure pixel bounding boxes for each line of text.

    Args:
        draw: Pillow ``ImageDraw`` handle bound to the canvas.
        lines: sequence of text lines to measure.
        font: loaded Pillow font.
        line_gap: vertical spacing in pixels inserted between consecutive lines.
        fallback_line_height: height in pixels reserved for blank lines.

    Returns:
        Tuple ``(metrics, max_width, total_height)`` where ``metrics`` is a list of
        ``(text, bbox_left, bbox_top, width_px, height_px)`` tuples.
    """
    # Per-line ink metrics collected in render order.
    metrics: list[tuple[str, int, int, int, int]] = []
    max_width = 0
    total_height = 0

    for idx, line in enumerate(lines):
        if line == "":
            # Preserve blank-line vertical spacing without calling textbbox on empty text.
            x0, y0, line_w, line_h = 0, 0, 0, fallback_line_height
        else:
            # Compute exact ink bounding box relative to origin (0, 0).
            x0, y0, x1, y1 = draw.textbbox((0, 0), line, font=font)
            line_w = max(0, int(x1 - x0))
            line_h = max(1, int(y1 - y0))
        metrics.append((line, int(x0), int(y0), line_w, line_h))
        if line_w > max_width:
            max_width = line_w
        total_height += line_h
        if idx > 0:
            total_height += line_gap

    return metrics, max_width, total_height


def _wrap_lines_to_width(
    draw: ImageDraw.ImageDraw,
    lines: Sequence[str],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    """Wrap any line wider than ``max_width`` pixels by character so ink stays inside the safe box.

    Args:
        draw: Pillow ``ImageDraw`` handle.
        lines: input text lines.
        font: loaded Pillow font.
        max_width: maximum allowed rendered width in pixels (``>= 1``).

    Returns:
        List of wrapped text lines, each fitting within ``max_width`` when possible (at least one
        character per segment to guarantee termination).
    """
    wrapped: list[str] = []
    for line in lines:
        if line == "":
            wrapped.append("")
            continue
        # Fast path: line already fits inside max_width.
        x0, _, x1, _ = draw.textbbox((0, 0), line, font=font)
        if int(x1 - x0) <= max_width:
            wrapped.append(line)
            continue

        # Character-by-character greedy wrap (works cleanly for CJK text without spaces).
        current = ""
        for char in line:
            candidate = current + char
            cx0, _, cx1, _ = draw.textbbox((0, 0), candidate, font=font)
            if current and int(cx1 - cx0) > max_width:
                wrapped.append(current)
                current = char
            else:
                current = candidate
        if current:
            wrapped.append(current)
    return wrapped


def render_synthetic_card(
    lines: Sequence[str],
    *,
    width: int = 960,
    height: int = 540,
    font_size: int = 28,
    noise_sigma: float = 4.0,
    seed: int = 0,
    font_name: str | None = None,
    margin_ratio: float = 0.25,
) -> np.ndarray:
    """Render a deterministic synthetic text card as a contiguous BGR ``uint8`` image.

    Dark text ``(20, 20, 20)`` is centered horizontally and vertically within the inner rectangle
    defined by ``margin_ratio`` on a light ``(235, 235, 235)`` card, followed by optional seeded
    Gaussian noise.

    Args:
        lines: non-empty sequence of strings containing at least one non-blank line.
        width: output image width in pixels (``int >= 64``, not ``bool``).
        height: output image height in pixels (``int >= 64``, not ``bool``).
        font_size: requested font size in pixels/points (``int >= 8``, not ``bool``).
        noise_sigma: standard deviation of additive Gaussian noise in 8-bit intensity units
            (finite real ``>= 0.0``, not ``bool``).
        seed: integer PRNG seed for ``np.random.default_rng(seed)`` (not ``bool``).
        font_name: explicit TrueType font name/path, or ``None`` to probe
            ``DEFAULT_CJK_FONT_CANDIDATES`` with fallback to ``ImageFont.load_default()``.
        margin_ratio: fractional margin kept empty on all four sides (finite real in ``[0.0, 0.45)``).

    Returns:
        Contiguous BGR ``uint8`` NumPy array of shape ``(height, width, 3)``.

    Raises:
        ValueError: any argument fails type, range, or emptiness validation.
        OSError: an explicitly supplied ``font_name`` cannot be loaded by Pillow.
    """
    # Validate lines is a non-empty Sequence of strings (reject bare str/bytes/bytearray).
    if isinstance(lines, (str, bytes, bytearray)) or not isinstance(lines, Sequence):
        raise ValueError(f"lines must be a non-empty Sequence of str; got {type(lines).__name__}")
    if len(lines) == 0:
        raise ValueError("lines must not be empty")
    for idx, line in enumerate(lines):
        if not isinstance(line, str):
            raise ValueError(f"lines[{idx}] must be a str; got {type(line).__name__}")
    if not any(line.strip() for line in lines):
        raise ValueError("lines must contain at least one non-empty line")

    # Validate integer geometry and font-size bounds (excluding bool).
    if isinstance(width, bool) or not isinstance(width, int) or width < _MIN_CARD_SIDE:
        raise ValueError(f"width must be an int >= {_MIN_CARD_SIDE}; got {width!r}")
    if isinstance(height, bool) or not isinstance(height, int) or height < _MIN_CARD_SIDE:
        raise ValueError(f"height must be an int >= {_MIN_CARD_SIDE}; got {height!r}")
    if isinstance(font_size, bool) or not isinstance(font_size, int) or font_size < _MIN_FONT_SIZE:
        raise ValueError(f"font_size must be an int >= {_MIN_FONT_SIZE}; got {font_size!r}")

    # Validate noise_sigma (finite real >= 0.0), seed (int, not bool), and margin_ratio in [0.0, 0.45).
    if not _is_real_number(noise_sigma) or float(noise_sigma) < 0.0:
        raise ValueError(f"noise_sigma must be a finite real >= 0.0; got {noise_sigma!r}")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"seed must be an int (not bool); got {seed!r}")
    if not _is_real_number(margin_ratio) or not (0.0 <= float(margin_ratio) < _MAX_MARGIN_RATIO):
        raise ValueError(
            f"margin_ratio must be a finite real in [0.0, {_MAX_MARGIN_RATIO}); got {margin_ratio!r}"
        )

    # Load requested or fallback Pillow font.
    current_size = int(font_size)
    font, truetype_name = _load_font(font_name, current_size)

    # Allocate light RGB canvas and drawing context.
    canvas = Image.new("RGB", (width, height), _CARD_BG_RGB)
    draw = ImageDraw.Draw(canvas)

    # Compute inner safe rectangle [inner_left..inner_right] x [inner_top..inner_bottom].
    inner_left = int(round(width * float(margin_ratio)))
    inner_top = int(round(height * float(margin_ratio)))
    inner_right = width - inner_left
    inner_bottom = height - inner_top
    inner_w = max(1, inner_right - inner_left)
    inner_h = max(1, inner_bottom - inner_top)

    # Inter-line gap proportional to font size; measure initial layout.
    render_lines: list[str] = list(lines)
    line_gap = max(2, int(round(current_size * 0.25)))
    fallback_line_h = max(1, current_size // 2)
    metrics, max_w, total_h = _measure_lines(draw, render_lines, font, line_gap, fallback_line_h)

    # If a TrueType font overflows the safe box, downscale cleanly (down to _MIN_FONT_SIZE) so
    # high-zoom presets never crop characters.
    if truetype_name is not None and (max_w > inner_w or total_h > inner_h) and current_size > _MIN_FONT_SIZE:
        for _ in range(3):
            if max_w <= inner_w and total_h <= inner_h:
                break
            scale_w = inner_w / max(1, max_w)
            scale_h = inner_h / max(1, total_h)
            scale = min(scale_w, scale_h)
            next_size = max(_MIN_FONT_SIZE, min(current_size - 1, int(math.floor(current_size * scale))))
            if next_size == current_size:
                break
            current_size = next_size
            font = ImageFont.truetype(truetype_name, current_size)
            line_gap = max(2, int(round(current_size * 0.25)))
            fallback_line_h = max(1, current_size // 2)
            metrics, max_w, total_h = _measure_lines(
                draw, render_lines, font, line_gap, fallback_line_h
            )

    # If any line is still wider than inner_w (e.g. at minimum font size or default bitmap font),
    # wrap by character to keep all glyphs inside the horizontal safe bounds.
    if max_w > inner_w:
        render_lines = _wrap_lines_to_width(draw, render_lines, font, inner_w)
        metrics, max_w, total_h = _measure_lines(draw, render_lines, font, line_gap, fallback_line_h)

    # Center the measured text block vertically inside the inner rectangle.
    cursor_y = inner_top + max(0, (inner_h - total_h) // 2)
    for line_text, x0, y0, line_w, line_h in metrics:
        if line_text:
            # Center each line horizontally inside [inner_left, inner_right] and compensate for bbox offset.
            draw_x = inner_left + max(0, (inner_w - line_w) // 2) - x0
            draw_y = cursor_y - y0
            draw.text((draw_x, draw_y), line_text, fill=_CARD_TEXT_RGB, font=font)
        cursor_y += line_h + line_gap

    # Convert Pillow RGB canvas to float32 array (height, width, 3) for optional Gaussian noise.
    rgb_work = np.asarray(canvas, dtype=np.float32)
    if float(noise_sigma) > 0.0:
        # Local seeded Generator guarantees byte-identical output for the same inputs and font.
        rng = np.random.default_rng(seed)
        noise = rng.normal(loc=0.0, scale=float(noise_sigma), size=rgb_work.shape).astype(np.float32)
        rgb_work = rgb_work + noise

    # Round to nearest integer, clip to valid uint8 range [0, 255], and convert RGB -> BGR.
    rgb_u8 = np.clip(np.rint(rgb_work), 0.0, 255.0).astype(np.uint8)
    bgr_u8 = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2BGR)
    return np.ascontiguousarray(bgr_u8)


def make_comparison_grid(
    image: np.ndarray,
    *,
    condition: str,
    preset: Preset | str,
    simulate_version: str = DEFAULT_PARAMS_VERSION,
) -> np.ndarray:
    """Build a 2x2 BGR ``uint8`` comparison grid for one condition and Mode 2 preset.

    Panels (each shape ``(H, W, 3)``, labeled via ``draw_status``):
    - Top-left: ``Original``
    - Top-right: ``Sim(<condition>)``
    - Bottom-left: ``Enhanced(<preset.name>)``
    - Bottom-right: ``Sim(Enhanced)``

    Args:
        image: BGR ``uint8`` input array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        condition: simulation condition name (e.g. ``"cataract"`` or ``"amd"``).
        preset: ``Preset`` instance or registered preset name string.
        simulate_version: parameter version key in ``eval.simulate.SIMULATION_PARAMS``.

    Returns:
        Contiguous BGR ``uint8`` array of shape ``(2 * H, 2 * W, 3)``.

    Raises:
        ValueError: ``image`` fails ``_validate_image``.
        KeyError: ``preset`` name, ``condition``, or ``simulate_version`` is unknown.
        TypeError: ``preset`` is neither a ``Preset`` nor a ``str``.
    """
    # Validate input image, preset, and simulation parameters up front before any heavy work.
    _validate_image(image)
    resolved_preset = _resolve_preset(preset)
    get_simulation_params(condition, simulate_version)

    # Sanitize labels to printable ASCII so draw_status never rejects custom names.
    safe_condition = _ascii_label(condition)
    safe_preset_name = _ascii_label(resolved_preset.name)

    # Compute the enhanced image once and reuse it for both bottom panels (input never mutated).
    enhanced = enhance(image, resolved_preset)

    # Build the four labeled BGR uint8 panels of shape (H, W, 3).
    top_left = draw_status(image, "Original")
    top_right = draw_status(simulate(image, condition, simulate_version), f"Sim({safe_condition})")
    bottom_left = draw_status(enhanced, f"Enhanced({safe_preset_name})")
    bottom_right = draw_status(simulate(enhanced, condition, simulate_version), "Sim(Enhanced)")

    # Tile into a contiguous 2x2 grid of shape (2 * H, 2 * W, 3).
    top_row = np.hstack((top_left, top_right))
    bottom_row = np.hstack((bottom_left, bottom_right))
    return np.ascontiguousarray(np.vstack((top_row, bottom_row)))


def make_denoiser_grid(
    image: np.ndarray,
    *,
    condition: str,
    base_preset: Preset | str,
    denoisers: Sequence[str] = ("none", "median", "bilateral", "nlm"),
    simulate_version: str = DEFAULT_PARAMS_VERSION,
) -> np.ndarray:
    """Build a 1xK horizontal comparison strip across Mode 2 denoisers under a simulation filter.

    Args:
        image: BGR ``uint8`` input array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        condition: simulation condition name (e.g. ``"cataract"`` or ``"amd"``).
        base_preset: ``Preset`` instance or registered preset name string whose ``denoise`` field is
            replaced for each denoiser in ``denoisers``.
        denoisers: non-empty sequence of denoiser names from ``findsee.types.DENOISE_METHODS``.
        simulate_version: parameter version key in ``eval.simulate.SIMULATION_PARAMS``.

    Returns:
        Contiguous BGR ``uint8`` array of shape ``(H, len(denoisers) * W, 3)``.

    Raises:
        ValueError: ``image`` fails ``_validate_image``, ``denoisers`` is bare ``str``/``bytes`` or
            empty, or any denoiser name is invalid for ``Preset``.
        KeyError: ``base_preset`` name, ``condition``, or ``simulate_version`` is unknown.
        TypeError: ``base_preset`` is neither a ``Preset`` nor a ``str``.
    """
    # Validate input image first.
    _validate_image(image)
    # Reject bare string/bytes/bytearray, non-Sequence, or empty denoiser sequences.
    if isinstance(denoisers, (str, bytes, bytearray)) or not isinstance(denoisers, Sequence):
        raise ValueError(
            f"denoisers must be a non-empty Sequence of str; got {type(denoisers).__name__}"
        )
    if len(denoisers) == 0:
        raise ValueError("denoisers must not be empty")

    # Resolve base preset and validate simulation condition/version up front.
    resolved_base = _resolve_preset(base_preset)
    get_simulation_params(condition, simulate_version)

    # Validate every denoiser name by building all Preset variants before running any filters.
    variant_presets: list[tuple[str, Preset]] = []
    for idx, denoiser_name in enumerate(denoisers):
        if not isinstance(denoiser_name, str):
            raise ValueError(
                f"denoisers[{idx}] must be a str; got {type(denoiser_name).__name__}"
            )
        variant_presets.append((denoiser_name, dataclasses.replace(resolved_base, denoise=denoiser_name)))

    # Sanitize condition label once for draw_status.
    safe_condition = _ascii_label(condition)

    # Render one simulated+enhanced panel per denoiser variant.
    panels: list[np.ndarray] = []
    for denoiser_name, variant in variant_presets:
        enhanced = enhance(image, variant)
        simulated = simulate(enhanced, condition, simulate_version)
        label = f"{_ascii_label(denoiser_name)} ({safe_condition})"
        panels.append(draw_status(simulated, label))

    # Concatenate horizontally into a contiguous (H, K * W, 3) BGR uint8 array.
    return np.ascontiguousarray(np.hstack(panels))


def _load_bgr_image(image_path: pathlib.Path | str) -> np.ndarray:
    """Read an image file from disk into a BGR ``uint8`` array using Unicode-safe byte I/O.

    Args:
        image_path: path to an existing image file.

    Returns:
        Decoded BGR ``uint8`` NumPy array of shape ``(H, W, 3)``.

    Raises:
        FileNotFoundError: ``image_path`` does not exist.
        ValueError: the file cannot be decoded as a BGR color image.
    """
    path = pathlib.Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"input image not found: {path}")
    # Read raw bytes via pathlib so non-ASCII Windows paths work reliably with OpenCV.
    raw_bytes = path.read_bytes()
    buf = np.frombuffer(raw_bytes, dtype=np.uint8)
    decoded = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if decoded is None:
        raise ValueError(f"failed to decode image file as BGR color image: {path}")
    return decoded


def _build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser for ``eval/mode2_visuals.py``."""
    parser = argparse.ArgumentParser(
        prog="eval.mode2_visuals",
        description="Render Mode 2 visual comparison grids or denoiser strips as PNG files.",
    )
    parser.add_argument(
        "--mode",
        choices=("grid", "denoisers"),
        default="grid",
        help="Visual layout to generate: 2x2 'grid' or 1xK 'denoisers' strip (default: grid).",
    )
    parser.add_argument(
        "--condition",
        required=True,
        help="Low-vision simulation condition name (e.g. cataract, amd).",
    )
    parser.add_argument(
        "--preset",
        required=True,
        help="Mode 2 preset name (e.g. cataract, amd).",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output PNG file path.",
    )
    parser.add_argument(
        "--denoisers",
        default=None,
        help="Comma-separated denoiser list for --mode denoisers (default: none,median,bilateral,nlm).",
    )
    parser.add_argument(
        "--simulate-version",
        default=DEFAULT_PARAMS_VERSION,
        help=f"Simulation parameter version (default: {DEFAULT_PARAMS_VERSION}).",
    )
    parser.add_argument(
        "--image",
        default=None,
        help="Path to an input image file (mutually exclusive with --synthetic).",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        default=False,
        help="Render an in-memory synthetic text card instead of reading --image.",
    )
    parser.add_argument(
        "--text",
        default=None,
        help="Pipe-separated lines ('line1|line2') used when --synthetic is set.",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=960,
        help="Synthetic card width in pixels when --synthetic is set (default: 960).",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=540,
        help="Synthetic card height in pixels when --synthetic is set (default: 540).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for generating Mode 2 visual comparison PNGs.

    Args:
        argv: optional argument vector (defaults to ``sys.argv[1:]`` when ``None``).

    Returns:
        Exit code ``0`` on success; invalid arguments or runtime validation errors exit via
        ``parser.error`` (non-zero ``SystemExit``).
    """
    # Parse CLI arguments.
    parser = _build_parser()
    args = parser.parse_args(argv)

    # Require exactly one of --image or --synthetic.
    has_image = args.image is not None
    if has_image == bool(args.synthetic):
        parser.error("specify exactly one of --image PATH or --synthetic")

    # Enforce write-once protection, same-path refusal, and raw-derived output containment before I/O.
    out_path = pathlib.Path(args.output)
    if has_image:
        in_path = pathlib.Path(args.image)
        if in_path.resolve() == out_path.resolve():
            raise ValueError(f"output path must differ from input path: {out_path}")
        ensure_safe_derived_output(in_path, out_path)
    if out_path.exists() or out_path.is_symlink():
        raise FileExistsError(f"output image already exists: {out_path}")

    # Obtain the source BGR uint8 image (either synthetic card or decoded file).
    try:
        if args.synthetic:
            lines: Sequence[str] = (
                args.text.split("|") if args.text is not None else _DEFAULT_SYNTHETIC_LINES
            )
            source_image = render_synthetic_card(lines, width=args.width, height=args.height)
        else:
            source_image = _load_bgr_image(args.image)

        # Generate the requested visual grid.
        if args.mode == "grid":
            grid = make_comparison_grid(
                source_image,
                condition=args.condition,
                preset=args.preset,
                simulate_version=args.simulate_version,
            )
        else:
            if args.denoisers is not None:
                denoiser_list = [token.strip() for token in args.denoisers.split(",")]
                grid = make_denoiser_grid(
                    source_image,
                    condition=args.condition,
                    base_preset=args.preset,
                    denoisers=denoiser_list,
                    simulate_version=args.simulate_version,
                )
            else:
                grid = make_denoiser_grid(
                    source_image,
                    condition=args.condition,
                    base_preset=args.preset,
                    simulate_version=args.simulate_version,
                )
    except (FileNotFoundError, KeyError, OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))

    # Encode to PNG bytes in memory and write exclusively (A-016).
    ok, encoded = cv2.imencode(".png", grid)
    if not ok:
        raise RuntimeError("cv2.imencode('.png', grid) failed")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("xb") as out_fh:
        out_fh.write(encoded.tobytes())

    # Emit compact pure-ASCII JSON summary to stdout.
    out_h, out_w, out_c = grid.shape
    print(json.dumps({"output": str(out_path), "shape": [int(out_h), int(out_w), int(out_c)]}, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

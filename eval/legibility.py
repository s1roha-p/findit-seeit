"""Human legibility eye-chart generator and score aggregator for Mode 2 (Part D, B-14).

Interface (frozen): ``work/gemini-main/C-20261129T1900Z-gemini-9e4b/LANES.md`` section 1.3.
Protocol reference: ``docs/project/EVALUATION_PROTOCOL.md`` lines 36-37 and ``docs/project/DATA_POLICY.md``.

Provides:
- ``DEFAULT_FONT_SIZES``: canonical descending 6-line eye-chart font-size ladder in points.
- ``DEFAULT_FORM_A_LINES`` and ``DEFAULT_FORM_B_LINES``: two disjoint 6-line sets of synthetic
  Traditional Chinese phrases (stored as ASCII ``\\uXXXX`` escapes, zero personal information)
  so readers never see the same text twice across the simulated-only and enhanced+simulated arms.
- ``make_reader_schedule``: counterbalanced reader presentation schedule alternating arm order and
  form assignment across consecutive readers.
- ``render_legibility_chart``: deterministic BGR ``uint8`` eye-chart renderer that places descending
  text lines inside a central ``margin_ratio`` safe box with optional seeded Gaussian noise.
- ``summarize_legibility_scores``: strict validator and statistical aggregator reporting overall and
  per-condition medians, gains, improvement share, and unreadable counts (never substituting ``0``
  for missing numeric medians).
- ``audit_legibility_scores``: audit-grade validator and win/tie/loss/missing aggregator keeping
  unreadable and missing arms strictly distinct, stratifying by condition and presentation order,
  and emitting normalized deidentified records.
- ``main``: CLI tool with ``generate`` (writes all four counterbalanced Form A/B simulated and
  enhanced+simulated PNG charts plus ``answer_key.json``) and ``score`` (computes both summary and
  audit aggregates over a UTF-8 JSON array of reader observations and optionally writes an immutable
  Part D evaluation record via ``eval.records.write_record``).
"""

from __future__ import annotations

import argparse  # CLI subcommand parsing for generate and score workflows
from collections.abc import Mapping, Sequence  # abstract container checks for public API validation
import json  # strict ASCII JSON serialization and UTF-8 JSON loading
import math  # math.floor for proportional font-size downscaling inside the safe box
import pathlib  # cross-platform filesystem paths
import platform  # host OS, CPU architecture, and Python version for immutable result records
import re  # strict coded reader identifier validation (A-006)
import shlex  # shell-quoted command string recorded in evaluation records
import statistics  # exact median computation over numeric legibility thresholds
import sys  # standalone sys.path bootstrap and CLI argv fallback

import cv2  # OpenCV RGB -> BGR conversion and PNG encoding
import numpy as np  # array buffers, deterministic Gaussian noise, and rounding/clipping
from PIL import Image, ImageDraw, ImageFont  # Pillow canvas drawing and TrueType font rendering

# Repository root inferred from this file's location (<repo_root>/eval/legibility.py).
_REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parent.parent
# Register src/ and repo root ahead of third-party site-packages for standalone script execution.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

from eval.mode2_visuals import (  # shared CJK TrueType font candidates and loader helper
    DEFAULT_CJK_FONT_CANDIDATES,
    _load_font,
)
from eval.records import (  # immutable evaluation record helpers, provenance, and file SHA-256 digest
    file_sha256,
    get_git_revision,
    make_record_id,
    write_record,
)
from eval.simulate import (  # versioned low-vision degradation filters and condition list
    DEFAULT_PARAMS_VERSION,
    SUPPORTED_CONDITIONS,
    get_simulation_params,
    simulate,
)
from findsee.mode2.pipeline import enhance  # Mode 2 enhancement pipeline
from findsee.mode2.presets import get_preset  # named Mode 2 preset lookup
from findsee.types import _is_real_number  # finite real-number check (bool excluded)

# Strict coded reader ID pattern prohibiting names or free text in deidentified records (A-006).
READER_ID_PATTERN: str = r"^R[0-9]{2}$"
# Fixed coded missingness vocabulary prohibiting medical/identifying notes in persisted records (A-006).
VALID_MISSING_REASONS: tuple[str, ...] = (
    "not_yet_administered",
    "not_administered",
    "fatigue",
    "equipment_issue",
    "aborted_by_reader",
    "protocol_error",
    "other",
)
# Whitelisted numeric-only display/viewing setup metadata keys (A-006).
ALLOWED_DISPLAY_SETUP_KEYS: tuple[str, ...] = (
    "viewing_distance_cm",
    "screen_dpi",
    "zoom_percent",
    "ambient_lux",
    "screen_width_px",
    "screen_height_px",
    "display_diagonal_in",
)
# Compiled matcher for coded reader IDs.
_READER_ID_RE: re.Pattern[str] = re.compile(READER_ID_PATTERN)

# Public API exported by ``from eval.legibility import *`` (11 symbols).
__all__ = [
    "ALLOWED_DISPLAY_SETUP_KEYS",
    "DEFAULT_FONT_SIZES",
    "DEFAULT_FORM_A_LINES",
    "DEFAULT_FORM_B_LINES",
    "READER_ID_PATTERN",
    "VALID_MISSING_REASONS",
    "audit_legibility_scores",
    "make_reader_schedule",
    "main",
    "render_legibility_chart",
    "summarize_legibility_scores",
]

# Canonical 6-row descending eye-chart font-size ladder in points/pixels (strictly non-increasing, >= 8).
DEFAULT_FONT_SIZES: tuple[int, ...] = (28, 24, 20, 16, 13, 10)

# Form A synthetic Traditional Chinese eye-chart phrases (6 distinct lines, zero personal info, ASCII \uXXXX):
# 1: take after breakfast; 2: three times daily with warm water; 3: 9 AM clinic visit;
# 4: clinic room number two; 5: hot tea 50 NTD; 6: sunny south mountain white clouds.
DEFAULT_FORM_A_LINES: tuple[str, ...] = (
    "\u65e9\u9910\u5f8c\u670d\u7528",
    "\u6bcf\u65e5\u4e09\u6b21\u6eab\u6c34",
    "\u4e0a\u5348\u4e5d\u6642\u9580\u8a3a",
    "\u4e8c\u865f\u9580\u8a3a\u5ba4",
    "\u71b1\u8336\u4e94\u5341\u5143",
    "\u6674\u5929\u5357\u5c71\u767d\u96f2",
)

# Form B synthetic Traditional Chinese eye-chart phrases (6 distinct lines, zero overlap with Form A, zero personal info):
# 1: take before dinner; 2: twice daily after meals; 3: 4 PM clinic visit;
# 4: hospital room number eight; 5: hot noodles 60 NTD; 6: rainy east sea north wind.
DEFAULT_FORM_B_LINES: tuple[str, ...] = (
    "\u665a\u9910\u524d\u670d\u7528",
    "\u6bcf\u65e5\u4e8c\u6b21\u98ef\u5f8c",
    "\u4e0b\u5348\u56db\u6642\u9580\u8a3a",
    "\u516b\u865f\u91ab\u9662\u8a3a\u5ba4",
    "\u71b1\u9eb5\u516d\u5341\u5143",
    "\u96e8\u5929\u6771\u6d77\u5317\u98a8",
)

# Allowed arm-presentation orders for counterbalanced human legibility testing.
_VALID_ORDERS: tuple[str, ...] = ("sim_first", "enhanced_first")

# Allowed per-arm reading status values for audit-grade legibility scoring (missing != unreadable).
_VALID_ARM_STATUSES: tuple[str, ...] = ("read", "unreadable", "missing")

# Allowed eye-chart form labels for counterbalanced Form A / Form B assignment.
_VALID_FORMS: tuple[str, ...] = ("A", "B")

# Minimum allowed chart width and height in pixels (matches mode2_visuals card floor).
_MIN_CHART_SIDE: int = 64

# Minimum allowed eye-chart font size in points/pixels.
_MIN_FONT_SIZE: int = 8

# Exclusive upper bound on margin_ratio so the central box retains > 10% of each axis.
_MAX_MARGIN_RATIO: float = 0.45

# Safe central margin ratio used by CLI generate so 3.0x AMD zoom keeps all chart lines unclipped.
_GENERATE_MARGIN_RATIO: float = 0.34

# Light neutral RGB background color for eye charts (avoids harsh pure-white saturation).
_CHART_BG_RGB: tuple[int, int, int] = (235, 235, 235)

# Dark neutral RGB foreground color for eye-chart text glyphs.
_CHART_TEXT_RGB: tuple[int, int, int] = (20, 20, 20)

# Maximum iterative downscaling passes when a requested TrueType font ladder overflows the safe box.
_MAX_FIT_PASSES: int = 3


def _validate_reader_id(raw_value: object, context: str) -> str:
    """Validate and return a coded reader identifier matching ``READER_ID_PATTERN`` (A-006)."""
    if not isinstance(raw_value, str) or not raw_value.strip():
        raise ValueError(f"{context} must be a coded reader_id matching {READER_ID_PATTERN}; got {raw_value!r}")
    stripped = raw_value.strip()
    if _READER_ID_RE.fullmatch(stripped) is None:
        raise ValueError(
            f"{context} must match {READER_ID_PATTERN} (coded ID only, no names); got {raw_value!r}"
        )
    return stripped


def make_reader_schedule(
    reader_ids: Sequence[str],
    *,
    conditions: Sequence[str] = ("cataract", "amd"),
) -> list[dict[str, object]]:
    """Build a counterbalanced human legibility test schedule across readers and conditions.

    Consecutive readers alternate presentation order and Form A/B assignment so learning effects
    and form difficulty balance across the reader cohort:
    - even reader index (0, 2, ...): ``order="sim_first"``, ``sim_form="A"``, ``enhanced_form="B"``
    - odd reader index (1, 3, ...): ``order="enhanced_first"``, ``sim_form="B"``, ``enhanced_form="A"``

    Args:
        reader_ids: non-empty sequence of unique coded reader IDs matching ``READER_ID_PATTERN``.
        conditions: non-empty sequence of simulation conditions from ``SUPPORTED_CONDITIONS``.

    Returns:
        List of schedule entry dicts (length ``len(reader_ids) * len(conditions)``), each with keys
        ``"reader_id"``, ``"condition"``, ``"order"``, ``"sim_form"``, and ``"enhanced_form"``.

    Raises:
        ValueError: ``reader_ids`` or ``conditions`` is not a non-empty sequence, is a bare
            ``str``/``bytes``/``bytearray``, contains blank/duplicate/non-coded reader IDs,
            or contains an unsupported condition name.
    """
    # Reject bare string/bytes/bytearray or non-Sequence reader_ids.
    if isinstance(reader_ids, (str, bytes, bytearray)) or not isinstance(reader_ids, Sequence):
        raise ValueError(
            f"reader_ids must be a non-empty Sequence of str; got {type(reader_ids).__name__}"
        )
    if len(reader_ids) == 0:
        raise ValueError("reader_ids must not be empty")

    # Validate each reader_id matches ^R[0-9]{2}$ with no duplicates.
    normalized_readers: list[str] = []
    seen_readers: set[str] = set()
    for idx, raw_reader in enumerate(reader_ids):
        reader_id = _validate_reader_id(raw_reader, f"reader_ids[{idx}]")
        if reader_id in seen_readers:
            raise ValueError(f"duplicate reader_id {reader_id!r} in reader_ids")
        seen_readers.add(reader_id)
        normalized_readers.append(reader_id)

    # Reject bare string/bytes/bytearray or non-Sequence conditions.
    if isinstance(conditions, (str, bytes, bytearray)) or not isinstance(conditions, Sequence):
        raise ValueError(
            f"conditions must be a non-empty Sequence of str; got {type(conditions).__name__}"
        )
    if len(conditions) == 0:
        raise ValueError("conditions must not be empty")

    # Validate every requested condition against SUPPORTED_CONDITIONS.
    validated_conditions: list[str] = []
    for idx, cond in enumerate(conditions):
        if not isinstance(cond, str) or cond not in SUPPORTED_CONDITIONS:
            raise ValueError(
                f"conditions[{idx}] must be one of {SUPPORTED_CONDITIONS}; got {cond!r}"
            )
        validated_conditions.append(cond)

    # Assemble counterbalanced schedule rows in reader-major, condition-minor order.
    schedule: list[dict[str, object]] = []
    for idx, reader_id in enumerate(normalized_readers):
        if idx % 2 == 0:
            # Even reader index starts with simulated-only Form A, then enhanced Form B.
            order = "sim_first"
            sim_form = "A"
            enhanced_form = "B"
        else:
            # Odd reader index starts with enhanced Form A, then simulated-only Form B.
            order = "enhanced_first"
            sim_form = "B"
            enhanced_form = "A"
        for condition in validated_conditions:
            schedule.append(
                {
                    "reader_id": reader_id,
                    "condition": condition,
                    "order": order,
                    "sim_form": sim_form,
                    "enhanced_form": enhanced_form,
                }
            )
    return schedule


def _measure_chart_rows(
    draw: ImageDraw.ImageDraw,
    lines: Sequence[str],
    fonts: Sequence[ImageFont.FreeTypeFont | ImageFont.ImageFont],
    sizes: Sequence[int],
) -> tuple[list[tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont, int, int, int, int, int]], int, int]:
    """Measure pixel bounding boxes and inter-line gaps for every row of an eye chart.

    Args:
        draw: Pillow ``ImageDraw`` context bound to the chart canvas.
        lines: validated non-empty text lines.
        fonts: Pillow font object loaded for each line (same length as ``lines``).
        sizes: effective integer font size in points/pixels for each line (same length as ``lines``).

    Returns:
        Tuple ``(row_metrics, max_width, total_height)`` where each item of ``row_metrics`` is
        ``(text, font, bbox_left, bbox_top, width_px, height_px, gap_after_px)``.
    """
    # Collect per-row ink geometry in top-to-bottom chart order.
    row_metrics: list[
        tuple[str, ImageFont.FreeTypeFont | ImageFont.ImageFont, int, int, int, int, int]
    ] = []
    max_width = 0
    total_height = 0
    last_idx = len(lines) - 1

    for idx, (line, font, size) in enumerate(zip(lines, fonts, sizes)):
        # Compute exact ink bounding box relative to (0, 0) in pixels.
        x0, y0, x1, y1 = draw.textbbox((0, 0), line, font=font)
        line_w = max(0, int(x1 - x0))
        line_h = max(1, int(y1 - y0))
        # Proportional gap below each line except the final row (at least 2 px for separation).
        gap_after = max(2, int(round(size * 0.2))) if idx < last_idx else 0
        row_metrics.append((line, font, int(x0), int(y0), line_w, line_h, gap_after))
        if line_w > max_width:
            max_width = line_w
        total_height += line_h + gap_after

    return row_metrics, max_width, total_height


def render_legibility_chart(
    lines: Sequence[str],
    *,
    font_sizes: Sequence[int] = DEFAULT_FONT_SIZES,
    width: int = 960,
    height: int = 540,
    noise_sigma: float = 4.0,
    seed: int = 0,
    font_name: str | None = None,
    margin_ratio: float = 0.25,
) -> np.ndarray:
    """Render a deterministic descending eye-chart image as a contiguous BGR ``uint8`` array.

    Each line is drawn in dark neutral ink ``(20, 20, 20)`` at its paired size from ``font_sizes``
    on a light ``(235, 235, 235)`` background, centered horizontally and vertically within the
    central safe rectangle defined by ``margin_ratio``, with optional seeded Gaussian noise.

    Args:
        lines: non-empty sequence of non-empty stripped strings (same length as ``font_sizes``).
        font_sizes: non-empty non-increasing sequence of integers ``>= 8`` (``bool`` excluded).
        width: output image width in pixels (``int >= 64``, not ``bool``).
        height: output image height in pixels (``int >= 64``, not ``bool``).
        noise_sigma: standard deviation of additive Gaussian noise in 8-bit intensity units
            (finite real ``>= 0.0``, not ``bool``).
        seed: integer PRNG seed for ``np.random.default_rng(seed)`` (not ``bool``).
        font_name: explicit TrueType font filename/path, or ``None`` to probe
            ``DEFAULT_CJK_FONT_CANDIDATES`` with fallback to ``ImageFont.load_default()``.
        margin_ratio: fractional margin kept clear on all four sides (finite real in ``[0.0, 0.45)``).

    Returns:
        Contiguous BGR ``uint8`` NumPy array of shape ``(height, width, 3)``.

    Raises:
        ValueError: any argument fails type, emptiness, length, monotonicity, or range validation.
        OSError: an explicitly supplied ``font_name`` cannot be opened by Pillow.
    """
    # Validate lines is a non-empty Sequence of non-empty stripped strings.
    if isinstance(lines, (str, bytes, bytearray)) or not isinstance(lines, Sequence):
        raise ValueError(f"lines must be a non-empty Sequence of str; got {type(lines).__name__}")
    if len(lines) == 0:
        raise ValueError("lines must not be empty")
    for idx, line in enumerate(lines):
        if not isinstance(line, str) or not line.strip():
            raise ValueError(f"lines[{idx}] must be a non-empty stripped str; got {line!r}")

    # Validate font_sizes is a non-empty Sequence of ints >= 8 in non-increasing order.
    if isinstance(font_sizes, (str, bytes, bytearray)) or not isinstance(font_sizes, Sequence):
        raise ValueError(
            f"font_sizes must be a non-empty Sequence of int; got {type(font_sizes).__name__}"
        )
    if len(font_sizes) == 0:
        raise ValueError("font_sizes must not be empty")
    if len(lines) != len(font_sizes):
        raise ValueError(
            f"lines and font_sizes must have equal length; got {len(lines)} and {len(font_sizes)}"
        )

    validated_sizes: list[int] = []
    for idx, raw_size in enumerate(font_sizes):
        if isinstance(raw_size, bool) or not isinstance(raw_size, int) or raw_size < _MIN_FONT_SIZE:
            raise ValueError(
                f"font_sizes[{idx}] must be an int >= {_MIN_FONT_SIZE} (not bool); got {raw_size!r}"
            )
        if idx > 0 and raw_size > validated_sizes[idx - 1]:
            raise ValueError(
                f"font_sizes must be non-increasing; font_sizes[{idx - 1}]={validated_sizes[idx - 1]} "
                f"< font_sizes[{idx}]={raw_size}"
            )
        validated_sizes.append(int(raw_size))

    # Validate output geometry (integers >= _MIN_CHART_SIDE, excluding bool).
    if isinstance(width, bool) or not isinstance(width, int) or width < _MIN_CHART_SIDE:
        raise ValueError(f"width must be an int >= {_MIN_CHART_SIDE} (not bool); got {width!r}")
    if isinstance(height, bool) or not isinstance(height, int) or height < _MIN_CHART_SIDE:
        raise ValueError(f"height must be an int >= {_MIN_CHART_SIDE} (not bool); got {height!r}")

    # Validate noise_sigma (finite real >= 0.0), seed (int, not bool), and margin_ratio in [0.0, 0.45).
    if not _is_real_number(noise_sigma) or float(noise_sigma) < 0.0:
        raise ValueError(f"noise_sigma must be a finite real >= 0.0; got {noise_sigma!r}")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"seed must be an int (not bool); got {seed!r}")
    if not _is_real_number(margin_ratio) or not (0.0 <= float(margin_ratio) < _MAX_MARGIN_RATIO):
        raise ValueError(
            f"margin_ratio must be a finite real in [0.0, {_MAX_MARGIN_RATIO}); got {margin_ratio!r}"
        )

    # Resolve the requested or probed TrueType font once using the top row's size.
    # Explicit missing/invalid font_name raises OSError/ValueError here via _load_font.
    first_font, truetype_name = _load_font(font_name, validated_sizes[0])
    # Reference DEFAULT_CJK_FONT_CANDIDATES explicitly so the shared probe table stays documented.
    _ = DEFAULT_CJK_FONT_CANDIDATES

    # Allocate per-row font handles matching the requested descending size ladder.
    effective_sizes: list[int] = list(validated_sizes)
    if truetype_name is not None:
        fonts: list[ImageFont.FreeTypeFont | ImageFont.ImageFont] = [
            first_font if idx == 0 else ImageFont.truetype(truetype_name, sz)
            for idx, sz in enumerate(effective_sizes)
        ]
    else:
        # Bitmap fallback font has fixed glyph metrics; reuse it for every row.
        fonts = [first_font for _ in effective_sizes]

    # Allocate light neutral RGB canvas and Pillow drawing handle.
    canvas = Image.new("RGB", (width, height), _CHART_BG_RGB)
    draw = ImageDraw.Draw(canvas)

    # Compute central safe rectangle [inner_left..inner_right] x [inner_top..inner_bottom].
    inner_left = int(round(width * float(margin_ratio)))
    inner_top = int(round(height * float(margin_ratio)))
    inner_right = width - inner_left
    inner_bottom = height - inner_top
    inner_w = max(1, inner_right - inner_left)
    inner_h = max(1, inner_bottom - inner_top)

    # Measure initial chart layout and proportionally downscale TrueType sizes if needed to fit.
    row_metrics, max_w, total_h = _measure_chart_rows(draw, lines, fonts, effective_sizes)
    if truetype_name is not None and (max_w > inner_w or total_h > inner_h):
        for _ in range(_MAX_FIT_PASSES):
            if max_w <= inner_w and total_h <= inner_h:
                break
            # Uniform scale factor preserves relative point-size ratios across all rows.
            scale = min(inner_w / max(1, max_w), inner_h / max(1, total_h))
            next_sizes: list[int] = []
            for idx, sz in enumerate(effective_sizes):
                scaled = max(_MIN_FONT_SIZE, int(math.floor(sz * scale)))
                # Guarantee strict non-increasing monotonicity after flooring.
                if idx > 0 and scaled > next_sizes[idx - 1]:
                    scaled = next_sizes[idx - 1]
                next_sizes.append(scaled)
            if next_sizes == effective_sizes:
                break
            effective_sizes = next_sizes
            fonts = [ImageFont.truetype(truetype_name, sz) for sz in effective_sizes]
            row_metrics, max_w, total_h = _measure_chart_rows(draw, lines, fonts, effective_sizes)

    # Center the measured eye-chart block vertically and each line horizontally inside the safe box.
    cursor_y = inner_top + max(0, (inner_h - total_h) // 2)
    for line_text, font, x0, y0, line_w, line_h, gap_after in row_metrics:
        draw_x = inner_left + max(0, (inner_w - line_w) // 2) - x0
        draw_y = cursor_y - y0
        draw.text((draw_x, draw_y), line_text, fill=_CHART_TEXT_RGB, font=font)
        cursor_y += line_h + gap_after

    # Convert Pillow RGB canvas to float32 (height, width, 3) for optional seeded Gaussian noise.
    rgb_work = np.asarray(canvas, dtype=np.float32)
    if float(noise_sigma) > 0.0:
        # Local seeded Generator guarantees byte-identical output for identical inputs and font.
        rng = np.random.default_rng(seed)
        noise = rng.normal(loc=0.0, scale=float(noise_sigma), size=rgb_work.shape).astype(np.float32)
        rgb_work = rgb_work + noise

    # Round to nearest integer, clip to valid uint8 range [0, 255], and convert RGB -> BGR.
    rgb_u8 = np.clip(np.rint(rgb_work), 0.0, 255.0).astype(np.uint8)
    bgr_u8 = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2BGR)
    return np.ascontiguousarray(bgr_u8)


def _validate_optional_pt(value: object, field_name: str, entry_idx: int) -> float | None:
    """Validate an optional positive finite point-size threshold (``None`` means unreadable).

    Args:
        value: raw value from a legibility score entry.
        field_name: key name for diagnostic error messages.
        entry_idx: zero-based entry index for diagnostic error messages.

    Returns:
        ``None`` when ``value is None``, otherwise ``float(value)`` strictly greater than ``0.0``.

    Raises:
        ValueError: ``value`` is neither ``None`` nor a finite real number ``> 0`` (``bool`` excluded).
    """
    if value is None:
        return None
    if not _is_real_number(value) or float(value) <= 0.0:
        raise ValueError(
            f"entries[{entry_idx}][{field_name!r}] must be None or a finite real > 0; got {value!r}"
        )
    return float(value)


def _summarize_slice(
    rows: Sequence[tuple[float | None, float | None]],
) -> dict[str, object]:
    """Compute legibility summary statistics for a validated slice of ``(sim_pt, enhanced_pt)`` pairs.

    Args:
        rows: sequence of ``(smallest_sim_pt, smallest_enhanced_pt)`` tuples where ``None`` marks
            an unreadable chart arm.

    Returns:
        Summary dictionary with keys ``n``, ``n_paired``, ``median_sim_pt``, ``median_enhanced_pt``,
        ``median_gain_pt``, ``improved_share``, ``unreadable_sim``, and ``unreadable_enhanced``.
        Missing numeric aggregates are always ``None``, never ``0``.
    """
    # Collect numeric observations per arm and paired differences (sim_pt - enhanced_pt).
    sim_vals: list[float] = []
    enh_vals: list[float] = []
    paired_gains: list[float] = []
    improved_count = 0
    unreadable_sim = 0
    unreadable_enhanced = 0

    for sim_pt, enh_pt in rows:
        if sim_pt is None:
            unreadable_sim += 1
        else:
            sim_vals.append(sim_pt)

        if enh_pt is None:
            unreadable_enhanced += 1
        else:
            enh_vals.append(enh_pt)

        # Paired gain and improvement require numeric readings on both arms.
        if sim_pt is not None and enh_pt is not None:
            paired_gains.append(sim_pt - enh_pt)
            if enh_pt < sim_pt:
                improved_count += 1

    # Number of paired observations with numeric thresholds on both arms.
    n_paired = len(paired_gains)

    return {
        "n": len(rows),
        "n_paired": n_paired,
        "median_sim_pt": float(statistics.median(sim_vals)) if sim_vals else None,
        "median_enhanced_pt": float(statistics.median(enh_vals)) if enh_vals else None,
        "median_gain_pt": float(statistics.median(paired_gains)) if paired_gains else None,
        "improved_share": (improved_count / n_paired) if n_paired > 0 else None,
        "unreadable_sim": unreadable_sim,
        "unreadable_enhanced": unreadable_enhanced,
    }


def summarize_legibility_scores(
    entries: Sequence[Mapping[str, object]],
) -> dict[str, object]:
    """Validate and aggregate human legibility score observations overall and per condition.

    Each observation records the smallest point size a reader read correctly through the simulation
    without enhancement (``smallest_sim_pt``) and with Mode 2 enhancement (``smallest_enhanced_pt``).
    A value of ``None`` indicates the reader could not read even the largest line on that chart.
    Gain is ``smallest_sim_pt - smallest_enhanced_pt`` (positive means the reader read smaller text
    with enhancement); an observation counts as improved iff ``smallest_enhanced_pt < smallest_sim_pt``.

    Args:
        entries: sequence of mapping entries (may be empty), each containing ``reader_id``,
            ``condition``, ``order``, ``smallest_sim_pt``, and ``smallest_enhanced_pt``.

    Returns:
        Dictionary ``{"overall": summary_block, "by_condition": {cond: block_or_none, ...}}``
        where ``by_condition[cond]`` is ``None`` if zero entries match ``cond``.

    Raises:
        ValueError: ``entries`` is not a sequence (or is a bare ``str``/``bytes``/``bytearray``),
            or any entry fails schema, type, enum, or positive-number validation.
    """
    # Reject bare string/bytes/bytearray or non-Sequence containers.
    if isinstance(entries, (str, bytes, bytearray)) or not isinstance(entries, Sequence):
        raise ValueError(
            f"entries must be a Sequence of Mapping; got {type(entries).__name__}"
        )

    # Validate every entry upfront and bucket (sim_pt, enhanced_pt) pairs by condition.
    all_pairs: list[tuple[float | None, float | None]] = []
    by_cond_pairs: dict[str, list[tuple[float | None, float | None]]] = {
        cond: [] for cond in SUPPORTED_CONDITIONS
    }
    # Enforce at most one observation per (reader_id, condition) to prevent double-counting.
    seen_reader_conditions: set[tuple[str, str]] = set()

    for idx, entry in enumerate(entries):
        if not isinstance(entry, Mapping):
            raise ValueError(f"entries[{idx}] must be a Mapping; got {type(entry).__name__}")

        # Validate coded reader_id matching ^R[0-9]{2}$ (A-006).
        if "reader_id" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'reader_id'")
        reader_id = _validate_reader_id(entry["reader_id"], f"entries[{idx}]['reader_id']")

        # Validate condition against SUPPORTED_CONDITIONS.
        if "condition" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'condition'")
        condition = entry["condition"]
        if not isinstance(condition, str) or condition not in SUPPORTED_CONDITIONS:
            raise ValueError(
                f"entries[{idx}]['condition'] must be one of {SUPPORTED_CONDITIONS}; got {condition!r}"
            )
        if (reader_id, condition) in seen_reader_conditions:
            raise ValueError(
                f"duplicate observation for (reader_id={reader_id!r}, condition={condition!r}) at entries[{idx}]"
            )
        seen_reader_conditions.add((reader_id, condition))

        # Validate counterbalanced arm order.
        if "order" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'order'")
        order = entry["order"]
        if not isinstance(order, str) or order not in _VALID_ORDERS:
            raise ValueError(
                f"entries[{idx}]['order'] must be one of {_VALID_ORDERS}; got {order!r}"
            )

        # Validate required threshold keys (None for unreadable, or finite real > 0).
        if "smallest_sim_pt" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'smallest_sim_pt'")
        if "smallest_enhanced_pt" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'smallest_enhanced_pt'")
        sim_pt = _validate_optional_pt(entry["smallest_sim_pt"], "smallest_sim_pt", idx)
        enh_pt = _validate_optional_pt(entry["smallest_enhanced_pt"], "smallest_enhanced_pt", idx)

        pair = (sim_pt, enh_pt)
        all_pairs.append(pair)
        by_cond_pairs[condition].append(pair)

    # Summarize overall cohort (always a dict, even when empty) and each supported condition.
    overall_summary = _summarize_slice(all_pairs)
    by_condition_summary: dict[str, dict[str, object] | None] = {
        cond: (_summarize_slice(cond_pairs) if cond_pairs else None)
        for cond, cond_pairs in by_cond_pairs.items()
    }
    return {
        "overall": overall_summary,
        "by_condition": by_condition_summary,
    }


def _validate_arm_status(
    raw_status: object,
    pt: float | None,
    field_name: str,
    entry_idx: int,
) -> str:
    """Validate or infer one arm's audit reading status and enforce consistency with its threshold.

    When ``raw_status`` is omitted or ``None``, status is inferred from ``pt`` (``"read"`` if
    numeric, ``"unreadable"`` if ``None``). Explicit statuses must belong to
    ``_VALID_ARM_STATUSES`` and agree with ``pt`` (``"read"`` requires numeric ``pt``;
    ``"unreadable"`` and ``"missing"`` require ``pt is None``).

    Args:
        raw_status: raw value from ``entry.get(field_name)``.
        pt: validated optional positive float point-size threshold for the same arm.
        field_name: key name (``"sim_status"`` or ``"enhanced_status"``) for error messages.
        entry_idx: zero-based entry index for diagnostic error messages.

    Returns:
        Validated status string in ``("read", "unreadable", "missing")``.

    Raises:
        ValueError: ``raw_status`` is not a supported status or contradicts ``pt``.
    """
    # Infer reading status when caller omits the optional status key or supplies None.
    if raw_status is None:
        return "read" if pt is not None else "unreadable"

    # Reject non-string or unknown status labels.
    if not isinstance(raw_status, str) or raw_status not in _VALID_ARM_STATUSES:
        raise ValueError(
            f"entries[{entry_idx}][{field_name!r}] must be one of {_VALID_ARM_STATUSES}; "
            f"got {raw_status!r}"
        )

    # Enforce strict consistency between reading status and numeric point-size threshold.
    if raw_status == "read" and pt is None:
        raise ValueError(
            f"entries[{entry_idx}][{field_name!r}] is 'read' but the paired threshold is None"
        )
    if raw_status in ("unreadable", "missing") and pt is not None:
        raise ValueError(
            f"entries[{entry_idx}][{field_name!r}] is {raw_status!r} but the paired threshold "
            f"is {pt!r} (must be None)"
        )
    return raw_status


def _validate_optional_form(
    raw_form: object,
    field_name: str,
    entry_idx: int,
) -> str | None:
    """Validate an optional eye-chart form label (``None``, ``"A"``, or ``"B"``).

    Args:
        raw_form: raw value from ``entry.get(field_name)``.
        field_name: key name (``"sim_form"`` or ``"enhanced_form"``) for error messages.
        entry_idx: zero-based entry index for diagnostic error messages.

    Returns:
        ``None`` or validated form string ``"A"`` / ``"B"``.

    Raises:
        ValueError: ``raw_form`` is neither ``None`` nor in ``("A", "B")``.
    """
    if raw_form is None:
        return None
    if not isinstance(raw_form, str) or raw_form not in _VALID_FORMS:
        raise ValueError(
            f"entries[{entry_idx}][{field_name!r}] must be None or one of {_VALID_FORMS}; "
            f"got {raw_form!r}"
        )
    return raw_form


def _validate_chart_sha256(
    raw_value: object,
    entry_idx: int,
) -> str | dict[str, str] | None:
    """Validate an optional chart SHA-256 audit field (single string or non-empty string mapping).

    Args:
        raw_value: raw value from ``entry.get("chart_sha256")``.
        entry_idx: zero-based entry index for diagnostic error messages.

    Returns:
        ``None``, stripped non-empty ``str``, or plain ``dict[str, str]`` with stripped non-empty
        keys and values.

    Raises:
        ValueError: ``raw_value`` is not ``None``, a non-empty stripped ``str``, or a non-empty
            ``Mapping`` whose keys and values are all non-empty stripped strings.
    """
    if raw_value is None:
        return None

    # Accept a single non-empty digest string.
    if isinstance(raw_value, str):
        stripped_digest = raw_value.strip()
        if not stripped_digest:
            raise ValueError(
                f"entries[{entry_idx}]['chart_sha256'] must be a non-empty stripped str; "
                f"got {raw_value!r}"
            )
        return stripped_digest

    # Accept a non-empty mapping of arm/sheet names to SHA-256 hex strings.
    if isinstance(raw_value, Mapping):
        if len(raw_value) == 0:
            raise ValueError(
                f"entries[{entry_idx}]['chart_sha256'] mapping must not be empty"
            )
        normalized_map: dict[str, str] = {}
        for raw_key, raw_digest in raw_value.items():
            if not isinstance(raw_key, str) or not raw_key.strip():
                raise ValueError(
                    f"entries[{entry_idx}]['chart_sha256'] keys must be non-empty stripped str; "
                    f"got {raw_key!r}"
                )
            if not isinstance(raw_digest, str) or not raw_digest.strip():
                raise ValueError(
                    f"entries[{entry_idx}]['chart_sha256'][{raw_key!r}] must be a non-empty "
                    f"stripped str; got {raw_digest!r}"
                )
            normalized_map[raw_key.strip()] = raw_digest.strip()
        return normalized_map

    raise ValueError(
        f"entries[{entry_idx}]['chart_sha256'] must be None, str, or Mapping[str, str]; "
        f"got {type(raw_value).__name__}"
    )


def _classify_audit_outcome(
    sim_status: str,
    enhanced_status: str,
    sim_pt: float | None,
    enh_pt: float | None,
) -> str:
    """Classify one paired human legibility observation under the T-1 section 1 outcome rule.

    Missing arms always yield ``"missing"`` (never conflated with unreadable). Unreadable arms
    participate in completed-pair win/tie/loss comparisons:
    - unreadable vs unreadable -> ``"tie"``
    - unreadable sim vs read enhanced -> ``"win"``
    - read sim vs unreadable enhanced -> ``"loss"``
    - both read -> ``"win"`` if ``enh_pt < sim_pt``, ``"tie"`` if equal, else ``"loss"``

    Args:
        sim_status: validated simulated-only arm status.
        enhanced_status: validated enhanced+simulated arm status.
        sim_pt: validated optional float threshold for the simulated-only arm.
        enh_pt: validated optional float threshold for the enhanced+simulated arm.

    Returns:
        Outcome string in ``("win", "tie", "loss", "missing")``.
    """
    # Any missing arm excludes the pair from completed win/tie/loss scoring.
    if sim_status == "missing" or enhanced_status == "missing":
        return "missing"

    # Handle pairs involving at least one unreadable chart arm.
    if sim_status == "unreadable" and enhanced_status == "unreadable":
        return "tie"
    if sim_status == "unreadable" and enhanced_status == "read":
        return "win"
    if sim_status == "read" and enhanced_status == "unreadable":
        return "loss"

    # Both arms were read numerically; smaller point size indicates better legibility.
    assert sim_pt is not None and enh_pt is not None
    if enh_pt < sim_pt:
        return "win"
    if enh_pt == sim_pt:
        return "tie"
    return "loss"


def _summarize_audit_slice(
    records: Sequence[Mapping[str, object]],
) -> dict[str, object]:
    """Aggregate audit win/tie/loss/missing counts over a slice of normalized audit records.

    Args:
        records: sequence of normalized audit record dicts produced by ``audit_legibility_scores``.

    Returns:
        Audit summary dict with keys ``n``, ``completed_pairs``, ``wins``, ``ties``, ``losses``,
        ``missing_pairs``, ``unreadable_sim``, ``unreadable_enhanced``, ``missing_sim``,
        ``missing_enhanced``, and ``win_share_completed`` (``None`` when ``completed_pairs == 0``).
    """
    # Initialize mutually exclusive outcome counters and per-arm status counters.
    wins = 0
    ties = 0
    losses = 0
    missing_pairs = 0
    unreadable_sim = 0
    unreadable_enhanced = 0
    missing_sim = 0
    missing_enhanced = 0

    for rec in records:
        outcome = rec["outcome"]
        if outcome == "win":
            wins += 1
        elif outcome == "tie":
            ties += 1
        elif outcome == "loss":
            losses += 1
        elif outcome == "missing":
            missing_pairs += 1

        # Track unreadable and missing arm counts strictly separately for both arms.
        sim_status = rec["sim_status"]
        if sim_status == "unreadable":
            unreadable_sim += 1
        elif sim_status == "missing":
            missing_sim += 1

        enhanced_status = rec["enhanced_status"]
        if enhanced_status == "unreadable":
            unreadable_enhanced += 1
        elif enhanced_status == "missing":
            missing_enhanced += 1

    # Completed pairs exclude missing pairs; win_share_completed is None when denominator is zero.
    completed_pairs = wins + ties + losses
    win_share_completed = (wins / completed_pairs) if completed_pairs > 0 else None

    return {
        "n": len(records),
        "completed_pairs": completed_pairs,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "missing_pairs": missing_pairs,
        "unreadable_sim": unreadable_sim,
        "unreadable_enhanced": unreadable_enhanced,
        "missing_sim": missing_sim,
        "missing_enhanced": missing_enhanced,
        "win_share_completed": win_share_completed,
    }


def _validate_entry_against_answer_keys(
    *,
    condition: str,
    order: str,
    sim_form: str | None,
    enhanced_form: str | None,
    chart_sha256: str | dict[str, str] | None,
    answer_keys: Mapping[str, Mapping[str, object]],
    entry_idx: int,
) -> None:
    """Verify counterbalanced forms and sheet SHA-256 digests against ``answer_key.json`` (A-006)."""
    if condition not in answer_keys:
        raise ValueError(f"entries[{entry_idx}]: missing answer_key for condition {condition!r}")
    key_obj = answer_keys[condition]
    schedules = key_obj.get("schedules")
    sheets = key_obj.get("sheets")
    if not isinstance(schedules, Mapping) or not isinstance(sheets, Mapping):
        raise ValueError(f"answer_key for {condition!r} must contain 'schedules' and 'sheets' mappings")
    schedule = schedules.get(order)
    if not isinstance(schedule, Mapping):
        raise ValueError(f"answer_key for {condition!r} is missing schedule {order!r}")
    if sim_form is not None and sim_form != schedule.get("sim_form"):
        raise ValueError(
            f"entries[{entry_idx}]: sim_form {sim_form!r} disagrees with answer_key {schedule.get('sim_form')!r}"
        )
    if enhanced_form is not None and enhanced_form != schedule.get("enhanced_form"):
        raise ValueError(
            f"entries[{entry_idx}]: enhanced_form {enhanced_form!r} disagrees with answer_key "
            f"{schedule.get('enhanced_form')!r}"
        )
    digest_by_file: dict[str, str] = {}
    for sheet_info in sheets.values():
        if isinstance(sheet_info, Mapping) and isinstance(sheet_info.get("file"), str) and isinstance(sheet_info.get("sha256"), str):
            digest_by_file[sheet_info["file"]] = sheet_info["sha256"]
    if isinstance(chart_sha256, Mapping):
        expected_sim_file = str(schedule.get("sim_sheet", ""))
        expected_enh_file = str(schedule.get("enhanced_sheet", ""))
        if expected_sim_file not in digest_by_file or expected_enh_file not in digest_by_file:
            raise ValueError(f"answer_key for {condition!r} is missing sheet hashes for order {order!r}")
        if chart_sha256.get("sim") != digest_by_file[expected_sim_file]:
            raise ValueError(
                f"entries[{entry_idx}]: chart_sha256['sim'] does not match answer_key {expected_sim_file!r}"
            )
        if chart_sha256.get("enhanced") != digest_by_file[expected_enh_file]:
            raise ValueError(
                f"entries[{entry_idx}]: chart_sha256['enhanced'] does not match answer_key {expected_enh_file!r}"
            )
    elif isinstance(chart_sha256, str):
        if chart_sha256 not in digest_by_file.values():
            raise ValueError(
                f"entries[{entry_idx}]: chart_sha256 {chart_sha256!r} is not listed in answer_key for {condition!r}"
            )


def audit_legibility_scores(
    entries: Sequence[Mapping[str, object]],
    *,
    answer_keys: Mapping[str, Mapping[str, object]] | None = None,
) -> dict[str, object]:
    """Validate optional audit metadata and compute win/tie/loss/missing legibility aggregates.

    Enforces coded reader IDs (``READER_ID_PATTERN``), unique ``(reader_id, condition)`` pairs,
    enumerated ``missing_reason`` codes, numeric-only whitelisted ``display_setup`` keys, optional
    answer-key verification, and separate tracking of ``"unreadable"`` vs ``"missing"`` arms.

    Args:
        entries: sequence of mapping entries (may be empty), each containing the base legibility
            score keys and optional audit metadata keys.
        answer_keys: optional mapping ``{condition: answer_key_dict}`` against which forms and
            sheet SHA-256 digests are cross-checked.

    Returns:
        Dictionary with keys ``"overall"``, ``"by_condition"``, ``"by_order"``, and ``"records"``.

    Raises:
        ValueError: ``entries`` is not a sequence (or is a bare ``str``/``bytes``/``bytearray``),
            or any entry violates base, privacy, uniqueness, or answer-key validation rules.
    """
    # Reject bare string/bytes/bytearray or non-Sequence containers.
    if isinstance(entries, (str, bytes, bytearray)) or not isinstance(entries, Sequence):
        raise ValueError(
            f"entries must be a Sequence of Mapping; got {type(entries).__name__}"
        )

    # Collect normalized deidentified audit records overall and bucketed by condition and order.
    records: list[dict[str, object]] = []
    by_cond_records: dict[str, list[dict[str, object]]] = {
        cond: [] for cond in SUPPORTED_CONDITIONS
    }
    by_order_records: dict[str, list[dict[str, object]]] = {
        order_name: [] for order_name in _VALID_ORDERS
    }
    # Prevent duplicate observations for the same coded reader and condition (A-006).
    seen_reader_conditions: set[tuple[str, str]] = set()

    for idx, entry in enumerate(entries):
        if not isinstance(entry, Mapping):
            raise ValueError(f"entries[{idx}] must be a Mapping; got {type(entry).__name__}")

        # Validate required base key: coded reader_id matching ^R[0-9]{2}$ (A-006).
        if "reader_id" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'reader_id'")
        reader_id = _validate_reader_id(entry["reader_id"], f"entries[{idx}]['reader_id']")

        # Validate required base key: condition against SUPPORTED_CONDITIONS.
        if "condition" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'condition'")
        condition = entry["condition"]
        if not isinstance(condition, str) or condition not in SUPPORTED_CONDITIONS:
            raise ValueError(
                f"entries[{idx}]['condition'] must be one of {SUPPORTED_CONDITIONS}; "
                f"got {condition!r}"
            )
        if (reader_id, condition) in seen_reader_conditions:
            raise ValueError(
                f"duplicate observation for (reader_id={reader_id!r}, condition={condition!r}) at entries[{idx}]"
            )
        seen_reader_conditions.add((reader_id, condition))

        # Validate required base key: counterbalanced presentation order.
        if "order" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'order'")
        order = entry["order"]
        if not isinstance(order, str) or order not in _VALID_ORDERS:
            raise ValueError(
                f"entries[{idx}]['order'] must be one of {_VALID_ORDERS}; got {order!r}"
            )

        # Validate required threshold keys (None for unreadable/missing, or finite real > 0).
        if "smallest_sim_pt" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'smallest_sim_pt'")
        if "smallest_enhanced_pt" not in entry:
            raise ValueError(f"entries[{idx}] is missing required key 'smallest_enhanced_pt'")
        sim_pt = _validate_optional_pt(entry["smallest_sim_pt"], "smallest_sim_pt", idx)
        enh_pt = _validate_optional_pt(entry["smallest_enhanced_pt"], "smallest_enhanced_pt", idx)

        # Validate or infer per-arm statuses and check consistency with thresholds.
        sim_status = _validate_arm_status(entry.get("sim_status"), sim_pt, "sim_status", idx)
        enhanced_status = _validate_arm_status(
            entry.get("enhanced_status"), enh_pt, "enhanced_status", idx
        )

        # Validate missing_reason: must belong to fixed coded vocabulary when an arm is "missing" (A-006).
        raw_missing_reason = entry.get("missing_reason")
        has_missing_arm = (sim_status == "missing") or (enhanced_status == "missing")
        if has_missing_arm:
            if not isinstance(raw_missing_reason, str) or raw_missing_reason.strip() not in VALID_MISSING_REASONS:
                raise ValueError(
                    f"entries[{idx}]['missing_reason'] must be one of {VALID_MISSING_REASONS} when "
                    f"an arm status is 'missing'; got {raw_missing_reason!r}"
                )
            missing_reason: str | None = raw_missing_reason.strip()
        else:
            if raw_missing_reason is not None:
                raise ValueError(
                    f"entries[{idx}]['missing_reason'] must be omitted or None when neither arm "
                    f"is 'missing'; got {raw_missing_reason!r}"
                )
            missing_reason = None

        # Validate optional counterbalanced form labels (must differ when both are supplied).
        sim_form = _validate_optional_form(entry.get("sim_form"), "sim_form", idx)
        enhanced_form = _validate_optional_form(entry.get("enhanced_form"), "enhanced_form", idx)
        if sim_form is not None and enhanced_form is not None and sim_form == enhanced_form:
            raise ValueError(
                f"entries[{idx}] sim_form and enhanced_form must differ when both are provided; "
                f"both are {sim_form!r}"
            )

        # Validate optional condition_order (None or non-empty stripped str).
        raw_condition_order = entry.get("condition_order")
        if raw_condition_order is None:
            condition_order: str | None = None
        else:
            if not isinstance(raw_condition_order, str) or not raw_condition_order.strip():
                raise ValueError(
                    f"entries[{idx}]['condition_order'] must be None or a non-empty stripped str; "
                    f"got {raw_condition_order!r}"
                )
            condition_order = raw_condition_order.strip()

        # Validate optional target_in_crop (None or strict bool, rejecting ints).
        raw_target_in_crop = entry.get("target_in_crop")
        if raw_target_in_crop is None:
            target_in_crop: bool | None = None
        elif isinstance(raw_target_in_crop, bool):
            target_in_crop = raw_target_in_crop
        else:
            raise ValueError(
                f"entries[{idx}]['target_in_crop'] must be None or bool; "
                f"got {raw_target_in_crop!r}"
            )

        # Validate optional chart_sha256 (None, non-empty str, or non-empty str->str mapping).
        chart_sha256 = _validate_chart_sha256(entry.get("chart_sha256"), idx)

        # Cross-check assigned forms and SHA-256 hashes when answer keys are supplied.
        if answer_keys is not None:
            _validate_entry_against_answer_keys(
                condition=condition,
                order=order,
                sim_form=sim_form,
                enhanced_form=enhanced_form,
                chart_sha256=chart_sha256,
                answer_keys=answer_keys,
                entry_idx=idx,
            )

        # Validate optional display_setup: whitelisted numeric-only keys (or None values), zero free text (A-006).
        raw_display_setup = entry.get("display_setup")
        if raw_display_setup is None:
            display_setup: dict[str, float | int | None] | None = None
        elif isinstance(raw_display_setup, Mapping):
            display_setup = {}
            for setup_key, setup_val in raw_display_setup.items():
                if not isinstance(setup_key, str) or setup_key not in ALLOWED_DISPLAY_SETUP_KEYS:
                    raise ValueError(
                        f"entries[{idx}]['display_setup'] keys must be in {ALLOWED_DISPLAY_SETUP_KEYS}; "
                        f"got {setup_key!r}"
                    )
                if setup_val is not None:
                    if isinstance(setup_val, bool) or not _is_real_number(setup_val) or float(setup_val) <= 0.0:
                        raise ValueError(
                            f"entries[{idx}]['display_setup'][{setup_key!r}] must be None or a positive finite number; "
                            f"got {setup_val!r}"
                        )
                display_setup[setup_key] = setup_val
        else:
            raise ValueError(
                f"entries[{idx}]['display_setup'] must be None or Mapping[str, object]; "
                f"got {type(raw_display_setup).__name__}"
            )

        # Compute T-1 section 1 paired outcome and build normalized deidentified record.
        outcome = _classify_audit_outcome(sim_status, enhanced_status, sim_pt, enh_pt)
        normalized_record: dict[str, object] = {
            "reader_id": reader_id,
            "condition": condition,
            "order": order,
            "sim_form": sim_form,
            "enhanced_form": enhanced_form,
            "smallest_sim_pt": sim_pt,
            "smallest_enhanced_pt": enh_pt,
            "sim_status": sim_status,
            "enhanced_status": enhanced_status,
            "missing_reason": missing_reason,
            "outcome": outcome,
            "condition_order": condition_order,
            "target_in_crop": target_in_crop,
            "chart_sha256": chart_sha256,
            "display_setup": display_setup,
        }
        records.append(normalized_record)
        by_cond_records[condition].append(normalized_record)
        by_order_records[order].append(normalized_record)

    # Aggregate overall (always a dict), per-condition, and per-order audit summaries.
    overall_audit = _summarize_audit_slice(records)
    by_condition_audit: dict[str, dict[str, object] | None] = {
        cond: (_summarize_audit_slice(cond_records) if cond_records else None)
        for cond, cond_records in by_cond_records.items()
    }
    by_order_audit: dict[str, dict[str, object] | None] = {
        order_name: (_summarize_audit_slice(order_records) if order_records else None)
        for order_name, order_records in by_order_records.items()
    }

    return {
        "overall": overall_audit,
        "by_condition": by_condition_audit,
        "by_order": by_order_audit,
        "records": records,
    }


def _git_revision() -> str:
    """Read the checked-out Git HEAD commit SHA with '+dirty' suffix via shared helper (A-003)."""
    return get_git_revision(_REPO_ROOT)


def _write_png(image: np.ndarray, out_path: pathlib.Path) -> None:
    """Encode a BGR ``uint8`` image to PNG bytes and exclusively create ``out_path`` (A-016)."""
    if out_path.exists() or out_path.is_symlink():
        raise FileExistsError(f"refusing to overwrite existing chart PNG: {out_path}")
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError(f"cv2.imencode('.png', ...) failed for {out_path}")
    with out_path.open("xb") as fh:
        fh.write(encoded.tobytes())


def _build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser for ``eval/legibility.py``."""
    parser = argparse.ArgumentParser(
        prog="eval.legibility",
        description="Generate Mode 2 human legibility eye-chart test sheets or aggregate reader scores.",
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # Subcommand 1: generate all four counterbalanced Form A/B simulated and enhanced+simulated sheets.
    gen_parser = subparsers.add_parser(
        "generate",
        help=(
            "Generate all four counterbalanced Form A/B simulated and enhanced+simulated "
            "eye-chart PNGs plus answer_key.json."
        ),
    )
    gen_parser.add_argument(
        "--condition",
        required=True,
        choices=SUPPORTED_CONDITIONS,
        help="Low-vision simulation condition (cataract or amd).",
    )
    gen_parser.add_argument(
        "--preset",
        required=True,
        help="Registered Mode 2 preset name (e.g. cataract or amd).",
    )
    gen_parser.add_argument(
        "--out-dir",
        required=True,
        help=(
            "Destination directory for form_a_sim.png, form_b_enhanced_sim.png, form_b_sim.png, "
            "form_a_enhanced_sim.png, and answer_key.json."
        ),
    )
    gen_parser.add_argument(
        "--simulate-version",
        default=DEFAULT_PARAMS_VERSION,
        help=f"Simulation parameter version (default: {DEFAULT_PARAMS_VERSION}).",
    )
    gen_parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="Deterministic PRNG seed for chart Gaussian noise (default: 0).",
    )

    # Subcommand 2: validate and aggregate a UTF-8 JSON array of human legibility score observations.
    score_parser = subparsers.add_parser(
        "score",
        help=(
            "Summarize and audit a UTF-8 JSON array of legibility scores and optionally write "
            "an evaluation record."
        ),
    )
    score_parser.add_argument(
        "--input",
        required=True,
        help="Path to a UTF-8 JSON file containing an array of reader legibility score objects.",
    )
    score_parser.add_argument(
        "--answer-key",
        action="append",
        default=None,
        help="Optional answer_key.json path to verify forms and sheet SHA-256 digests (repeatable).",
    )
    score_parser.add_argument(
        "--tier",
        choices=("E0", "E1", "E2"),
        default="E1",
        help="Evaluation evidence tier for --write-record (default: E1).",
    )
    score_parser.add_argument(
        "--write-record",
        action="store_true",
        default=False,
        help="Write an immutable Part D evaluation record via eval.records.write_record.",
    )

    return parser


def _run_generate(args: argparse.Namespace) -> int:
    """Execute the ``generate`` subcommand, writing all four sheets and ``answer_key.json`` exclusively."""
    # Pre-check all five target files before rendering, directory creation, or writing (A-016).
    out_dir = pathlib.Path(args.out_dir)
    if out_dir.exists() and not out_dir.is_dir():
        raise FileExistsError(f"output directory path is occupied by a non-directory: {out_dir}")
    form_a_sim_path = out_dir / "form_a_sim.png"
    form_b_enhanced_sim_path = out_dir / "form_b_enhanced_sim.png"
    form_b_sim_path = out_dir / "form_b_sim.png"
    form_a_enhanced_sim_path = out_dir / "form_a_enhanced_sim.png"
    answer_key_path = out_dir / "answer_key.json"
    for target in (
        form_a_sim_path,
        form_b_enhanced_sim_path,
        form_b_sim_path,
        form_a_enhanced_sim_path,
        answer_key_path,
    ):
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"generate output already exists (write-once guard): {target}")

    # Validate preset and simulation version before creating any directories or files.
    resolved_preset = get_preset(args.preset)
    get_simulation_params(args.condition, args.simulate_version)

    # Render Form A and Form B base eye charts with 0.34 safe margins (prevents 3.0x AMD clipping).
    form_a_chart = render_legibility_chart(
        DEFAULT_FORM_A_LINES,
        font_sizes=DEFAULT_FONT_SIZES,
        seed=args.seed,
        margin_ratio=_GENERATE_MARGIN_RATIO,
    )
    form_b_chart = render_legibility_chart(
        DEFAULT_FORM_B_LINES,
        font_sizes=DEFAULT_FONT_SIZES,
        seed=args.seed,
        margin_ratio=_GENERATE_MARGIN_RATIO,
    )

    # Produce forward pair (sim_first: Form A sim, Form B enhanced+sim) and reverse pair
    # (enhanced_first: Form A enhanced+sim, Form B sim) for full counterbalancing (A-003).
    form_a_sim = simulate(form_a_chart, args.condition, args.simulate_version)
    form_b_enhanced = enhance(form_b_chart, resolved_preset)
    form_b_enhanced_sim = simulate(form_b_enhanced, args.condition, args.simulate_version)

    form_b_sim = simulate(form_b_chart, args.condition, args.simulate_version)
    form_a_enhanced = enhance(form_a_chart, resolved_preset)
    form_a_enhanced_sim = simulate(form_a_enhanced, args.condition, args.simulate_version)

    # Create output directory and write all four PNG images exclusively.
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_png(form_a_sim, form_a_sim_path)
    _write_png(form_b_enhanced_sim, form_b_enhanced_sim_path)
    _write_png(form_b_sim, form_b_sim_path)
    _write_png(form_a_enhanced_sim, form_a_enhanced_sim_path)

    # Store backward-compatible form_a/form_b entries alongside full 4-sheet hashes and schedules.
    answer_key: dict[str, object] = {
        "condition": args.condition,
        "preset": resolved_preset.name,
        "simulate_version": args.simulate_version,
        "seed": int(args.seed),
        "margin_ratio": _GENERATE_MARGIN_RATIO,
        "font_sizes": list(DEFAULT_FONT_SIZES),
        "form_a": {
            "file": form_a_sim_path.name,
            "arm": "simulated_only",
            "lines": list(DEFAULT_FORM_A_LINES),
        },
        "form_b": {
            "file": form_b_enhanced_sim_path.name,
            "arm": "enhanced_then_simulated",
            "lines": list(DEFAULT_FORM_B_LINES),
        },
        "sheets": {
            "form_a_sim": {
                "file": form_a_sim_path.name,
                "sha256": file_sha256(form_a_sim_path),
                "form": "A",
                "arm": "simulated_only",
                "lines": list(DEFAULT_FORM_A_LINES),
            },
            "form_b_enhanced_sim": {
                "file": form_b_enhanced_sim_path.name,
                "sha256": file_sha256(form_b_enhanced_sim_path),
                "form": "B",
                "arm": "enhanced_then_simulated",
                "lines": list(DEFAULT_FORM_B_LINES),
            },
            "form_b_sim": {
                "file": form_b_sim_path.name,
                "sha256": file_sha256(form_b_sim_path),
                "form": "B",
                "arm": "simulated_only",
                "lines": list(DEFAULT_FORM_B_LINES),
            },
            "form_a_enhanced_sim": {
                "file": form_a_enhanced_sim_path.name,
                "sha256": file_sha256(form_a_enhanced_sim_path),
                "form": "A",
                "arm": "enhanced_then_simulated",
                "lines": list(DEFAULT_FORM_A_LINES),
            },
        },
        "schedules": {
            "sim_first": {
                "order": "sim_first",
                "first_sheet": form_a_sim_path.name,
                "second_sheet": form_b_enhanced_sim_path.name,
                "sim_form": "A",
                "sim_sheet": form_a_sim_path.name,
                "enhanced_form": "B",
                "enhanced_sheet": form_b_enhanced_sim_path.name,
            },
            "enhanced_first": {
                "order": "enhanced_first",
                "first_sheet": form_a_enhanced_sim_path.name,
                "second_sheet": form_b_sim_path.name,
                "sim_form": "B",
                "sim_sheet": form_b_sim_path.name,
                "enhanced_form": "A",
                "enhanced_sheet": form_a_enhanced_sim_path.name,
            },
        },
    }
    with answer_key_path.open("x", encoding="utf-8") as ak_fh:
        ak_fh.write(json.dumps(answer_key, indent=2, ensure_ascii=True, allow_nan=False) + "\n")

    # Print pure-ASCII JSON summary including all four generated PNG paths to stdout.
    payload: dict[str, object] = {
        "condition": args.condition,
        "preset": resolved_preset.name,
        "simulate_version": args.simulate_version,
        "seed": int(args.seed),
        "out_dir": str(out_dir),
        "form_a_sim": str(form_a_sim_path),
        "form_b_enhanced_sim": str(form_b_enhanced_sim_path),
        "form_b_sim": str(form_b_sim_path),
        "form_a_enhanced_sim": str(form_a_enhanced_sim_path),
        "answer_key": str(answer_key_path),
    }
    print(json.dumps(payload, ensure_ascii=True, allow_nan=False))
    return 0


def _load_answer_keys(paths: Sequence[str] | None) -> dict[str, dict[str, object]] | None:
    """Load repeatable ``--answer-key`` JSON payloads keyed by condition."""
    if not paths:
        return None
    loaded_keys: dict[str, dict[str, object]] = {}
    for raw_path in paths:
        key_path = pathlib.Path(raw_path)
        if not key_path.is_file():
            raise FileNotFoundError(f"answer_key.json not found: {key_path}")
        payload = json.loads(key_path.read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping) or not isinstance(payload.get("condition"), str):
            raise ValueError(f"invalid answer_key.json structure at {key_path}")
        condition = str(payload["condition"])
        if condition in loaded_keys:
            raise ValueError(f"duplicate --answer-key supplied for condition {condition!r}")
        loaded_keys[condition] = dict(payload)
    return loaded_keys


def _format_score_input_path(input_path: pathlib.Path) -> str:
    """Format score input path relative to ``_REPO_ROOT`` when inside repo (A-004)."""
    resolved_root = _REPO_ROOT.resolve()
    resolved_input = input_path.resolve()
    if resolved_input.is_relative_to(resolved_root):
        return resolved_input.relative_to(resolved_root).as_posix()
    return str(input_path)


def _run_score(
    args: argparse.Namespace,
    raw_argv: list[str],
    results_dir: pathlib.Path | str | None,
    *,
    git_commit: str | None = None,
) -> int:
    """Execute the ``score`` subcommand, optionally write a Part D record, and print ASCII JSON."""
    # Read and parse UTF-8 JSON input array.
    input_path = pathlib.Path(args.input)
    raw_text = input_path.read_text(encoding="utf-8")
    loaded = json.loads(raw_text)
    if not isinstance(loaded, list):
        raise ValueError(
            f"legibility score input at {input_path} must be a JSON array; got {type(loaded).__name__}"
        )

    answer_keys = _load_answer_keys(args.answer_key)

    # Validate entries and compute both backward-compatible summary and audit aggregates.
    summary = summarize_legibility_scores(loaded)
    audit = audit_legibility_scores(loaded, answer_keys=answer_keys)
    output: dict[str, object] = {
        "summary": summary,
        "audit": audit,
        "record_id": None,
    }

    # Write an immutable Part D evaluation record only when explicitly requested via --write-record.
    if args.write_record:
        record_id = make_record_id("D", "mode2-legibility")
        overall = summary["overall"]
        assert isinstance(overall, dict)
        # Preserve top-level overall/by_condition keys alongside the audit block in record metrics.
        record_metrics: dict[str, object] = {
            **summary,
            "audit": audit,
        }
        record: dict[str, object] = {
            "id": record_id,
            "part": "D",
            "tier": args.tier,
            "git_commit": git_commit if git_commit is not None else _git_revision(),
            "machine": f"{platform.system()} {platform.machine()}, CPU only",
            "environment": (
                f"{pathlib.Path(sys.prefix).name}, Python {platform.python_version()}, "
                f"NumPy {np.__version__}, OpenCV {cv2.__version__}"
            ),
            "dataset": {
                "input": _format_score_input_path(input_path),
                "input_sha256": file_sha256(input_path),
                "n": overall["n"],
                "n_paired": overall["n_paired"],
            },
            "config": {
                "conditions": list(SUPPORTED_CONDITIONS),
                "font_sizes": list(DEFAULT_FONT_SIZES),
                "answer_keys_checked": sorted(answer_keys) if answer_keys else [],
            },
            "metrics": record_metrics,
            "runs": 1,
            "limitations": (
                f"Human legibility check under simulated vision; {overall['n']} observations "
                f"({overall['n_paired']} paired). Unreadable charts are recorded as null and "
                "excluded from numeric medians; missing pairs are excluded from completed-pair "
                "audit win-share denominators."
            ),
            "command": shlex.join(["python", "eval/legibility.py", *raw_argv]),
        }
        record_path = write_record(record, results_dir=results_dir)
        output["record_id"] = record_id
        output["record_path"] = str(record_path)

    # Print pure-ASCII JSON summary and audit output to stdout.
    print(json.dumps(output, ensure_ascii=True, allow_nan=False))
    return 0


def main(
    argv: list[str] | None = None,
    *,
    results_dir: pathlib.Path | str | None = None,
) -> int:
    """CLI entry point for generating legibility eye charts and scoring reader responses.

    Args:
        argv: optional argument vector excluding the script name (defaults to ``sys.argv[1:]``).
        results_dir: optional directory override passed to ``eval.records.write_record`` when
            ``score --write-record`` is used.

    Returns:
        Exit code ``0`` on success.
    """
    # Parse CLI arguments using a fresh parser per invocation.
    parser = _build_parser()
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    args = parser.parse_args(raw_argv)

    # Dispatch to the selected subcommand handler.
    if args.subcommand == "generate":
        return _run_generate(args)
    if args.subcommand == "score":
        git_commit: str | None = None
        if args.tier == "E2" and args.write_record:
            git_commit = _git_revision()
            if git_commit == "unknown" or git_commit.endswith("+dirty"):
                parser.error(f"E2 --write-record requires a clean committed git tree; got {git_commit!r}")
        return _run_score(args, raw_argv, results_dir, git_commit=git_commit)
    parser.error(f"unknown subcommand: {args.subcommand!r}")


if __name__ == "__main__":
    raise SystemExit(main())

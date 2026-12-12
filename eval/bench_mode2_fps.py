"""Mode 2 synthetic CPU frame-rate (FPS) microbenchmark for FindSee (Part C).

This script implements a CPU microbenchmark for backlog item B-10
(Mode 2 live-path throughput at 1280x720). It synthesizes an in-memory BGR
uint8 document-like test card with seeded Gaussian noise, runs warm-up and
timed calls to ``findsee.mode2.pipeline.enhance`` for one or all registered
presets, and prints an ASCII-safe JSON summary to stdout.

Constraints enforced by this script:
- Writes benchmark records only when ``--write-record`` is passed.
- Never opens a camera (``cv2.VideoCapture``) and never reads or writes image
  files or personal data.
- Defaults to E0. E2 enforces 1280x720, at least 300 timed frames and at
  least 30 warm-up frames. The operator must use the demo machine for E2.
"""

import argparse
import dataclasses
import json
import os
import pathlib
import platform
import shlex  # Quote arguments for the replay command stored in each record.
import sys
import time

import cv2
import numpy as np

# Resolve the repository root (parent of eval/) as an absolute pathlib.Path.
_REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parent.parent

# Expose local findsee and eval packages to direct script invocation.
for search_path in (str(_REPO_ROOT), str(_REPO_ROOT / "src")):
    # The test runner or module entry point may already expose this path.
    if search_path not in sys.path:
        sys.path.insert(0, search_path)

# Use the shared result schema and immutable writer for opt-in records.
from eval import records

# Import the frozen Mode 2 interface defined in LANES.md section 1.
from findsee.mode2.pipeline import (  # Current Mode 2 pipeline and internal stages for optional breakdown.
    _clahe_lab_l,
    _crop_center,
    _denoise,
    _display_binary_dark,
    _display_color_precomp,
    _unsharp_mask,
    _upscale_to,
    _validate_image,
    enhance,
)
from findsee.mode2.presets import PRESETS, get_preset
from findsee.types import DENOISE_METHODS, Preset  # Allowed denoisers and validated Preset type.

# Constant BGR uint8 color (235, 235, 235) for the light paper-like card background.
_CARD_BG_BGR: tuple[int, int, int] = (235, 235, 235)

# Constant BGR uint8 color (20, 20, 20) for dark border marks and synthetic text.
_CARD_FG_BGR: tuple[int, int, int] = (20, 20, 20)

# Constant standard deviation (in 8-bit intensity levels) for synthetic sensor noise.
_NOISE_SIGMA: float = 4.0

# Constant minimum spatial dimension (pixels) accepted by Mode 2 enhance().
_MIN_DIM_PX: int = 8

# Constant minimum width (pixels) required before attempting OpenCV text rendering.
_MIN_TEXT_WIDTH_PX: int = 32

# Constant minimum height (pixels) required before attempting OpenCV text rendering.
_MIN_TEXT_HEIGHT_PX: int = 24

# Constant ASCII-only placeholder text lines drawn onto the synthetic test card.
_CARD_TEXT_LINES: tuple[str, ...] = (
    "FINDSEE MODE2 BENCH",
    "SYNTHETIC TEXT CARD",
    "0123456789 ABCDEFGH",
)

# Explain the absent identifier in stdout-only runs.
_RECORD_ID_REASON: str = "--write-record not passed"

# Scope applies to all tiers. E2 eligibility still depends on the demo machine.
_LIMITATIONS_TEXT: str = (
    "Synthetic CPU enhance() timing only; excludes capture, display, and disk I/O. "
    "E2 requires a recorded run on the demo machine."
)


def _parse_denoisers(raw: str) -> tuple[str, ...]:
    """Parse and validate a comma-separated list of unique denoiser names from ``DENOISE_METHODS``.

    Args:
        raw: Comma-separated denoiser list passed to ``--denoisers``.

    Returns:
        Ordered tuple of unique validated denoiser name strings.

    Raises:
        ValueError: If ``raw`` is empty, has blank entries, duplicates, or unknown denoiser names.
    """
    # Split on commas and strip surrounding whitespace from each token.
    tokens: list[str] = [token.strip() for token in raw.split(",")]
    # Reject empty input or blank tokens such as "" or "none,,median".
    if not tokens or any(token == "" for token in tokens):
        raise ValueError("--denoisers must be a non-empty comma-separated list of denoiser names")
    # Track already-seen denoiser names to reject duplicates while preserving caller order.
    seen: set[str] = set()
    validated: list[str] = []
    for token in tokens:
        # Reject any denoiser name not in findsee.types.DENOISE_METHODS.
        if token not in DENOISE_METHODS:
            raise ValueError(f"unknown denoiser {token!r}; allowed: {DENOISE_METHODS}")
        # Reject duplicates so per-denoiser result keys remain unambiguous.
        if token in seen:
            raise ValueError(f"duplicate denoiser {token!r} in --denoisers")
        seen.add(token)
        validated.append(token)
    return tuple(validated)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse and validate command-line arguments for the Mode 2 FPS benchmark.

    Args:
        argv: Optional list of CLI argument strings (excluding program name).
            When ``None``, ``argparse`` reads from ``sys.argv[1:]``.

    Returns:
        Validated ``argparse.Namespace`` containing ``preset`` (str),
        ``frames`` (int >= 1), ``warmup`` (int >= 0), ``width`` (int >= 8),
        ``height`` (int >= 8), ``tier`` (E0, E1, or E2), and ``write_record``
        (bool). E2 applies the protocol's stricter frame counts and size.

    Raises:
        SystemExit: Raised by ``parser.error()`` when any argument is invalid.
    """
    # Build the deterministic sorted list of allowed --preset values.
    preset_choices: tuple[str, ...] = ("both", *sorted(PRESETS.keys()))

    # Create the CLI parser with a concise ASCII description.
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description=(
            "Synthetic CPU FPS benchmark for FindSee Mode 2 enhance() "
            "(backlog B-10; prints JSON and optionally writes a record)."
        )
    )

    # Register --preset to select one registered preset or all ("both").
    parser.add_argument(
        "--preset",
        default="both",
        choices=preset_choices,
        help="Mode 2 preset name to benchmark, or 'both' for all presets.",
    )

    # Register --frames for the number of timed enhance() iterations (>= 1).
    parser.add_argument(
        "--frames",
        type=int,
        default=60,
        help="Number of timed frames per preset (default: 60, minimum: 1).",
    )

    # Register --warmup for the number of untimed warm-up iterations (>= 0).
    parser.add_argument(
        "--warmup",
        type=int,
        default=5,
        help="Number of untimed warm-up frames per preset (default: 5, minimum: 0).",
    )

    # Register --width for the synthetic BGR frame width in pixels (>= 8).
    parser.add_argument(
        "--width",
        type=int,
        default=1280,
        help="Synthetic frame width in pixels (default: 1280, minimum: 8).",
    )

    # Register --height for the synthetic BGR frame height in pixels (>= 8).
    parser.add_argument(
        "--height",
        type=int,
        default=720,
        help="Synthetic frame height in pixels (default: 720, minimum: 8).",
    )

    # Keep immutable result creation opt-in for routine synthetic runs.
    parser.add_argument(
        "--write-record",
        action="store_true",
        help="Write an immutable result record in addition to printing JSON.",
    )

    # Accept only protocol tier labels, with E0 as the smoke-test default.
    parser.add_argument(
        "--tier",
        choices=records.VALID_TIERS,
        default="E0",
        help="Evaluation tier (default: E0). E2 requires the protocol frame counts and size.",
    )

    # Optional comma-separated denoiser sweep list (omitted preserves default behavior).
    parser.add_argument(
        "--denoisers",
        type=str,
        default=None,
        help="Optional comma-separated denoiser names from DENOISE_METHODS to benchmark per preset.",
    )

    # Opt-in per-stage timing breakdown inside enhance() (default False preserves standard metrics).
    parser.add_argument(
        "--stage-breakdown",
        action="store_true",
        help="Record per-stage median_ms, p90_ms, and share breakdown in a second pass after whole-pipeline timing.",
    )

    # Parse raw CLI arguments into a Namespace.
    args: argparse.Namespace = parser.parse_args(argv)

    # Reject non-positive timed frame counts because median/p90 need >= 1 sample.
    if args.frames < 1:
        parser.error(f"--frames must be >= 1, got {args.frames}")

    # Reject negative warm-up counts.
    if args.warmup < 0:
        parser.error(f"--warmup must be >= 0, got {args.warmup}")

    # Reject widths below the Mode 2 pipeline minimum of 8 pixels.
    if args.width < _MIN_DIM_PX:
        parser.error(f"--width must be >= {_MIN_DIM_PX}, got {args.width}")

    # Reject heights below the Mode 2 pipeline minimum of 8 pixels.
    if args.height < _MIN_DIM_PX:
        parser.error(f"--height must be >= {_MIN_DIM_PX}, got {args.height}")

    # Enforce the speed protocol before frame creation, even in stdout-only mode.
    if args.tier == "E2" and (
        args.frames < 300 or args.warmup < 30 or (args.width, args.height) != (1280, 720)
    ):
        parser.error("E2 requires --frames >= 300, --warmup >= 30, --width 1280, --height 720")

    # Validate --denoisers before synthetic frame construction so invalid inputs fail fast.
    if args.denoisers is not None:
        try:
            args.parsed_denoisers = _parse_denoisers(args.denoisers)
        except ValueError as exc:
            parser.error(str(exc))
    else:
        args.parsed_denoisers = None

    # Return the validated CLI arguments.
    return args


def build_synthetic_frame(width: int, height: int, seed: int = 0) -> np.ndarray:
    """Build a deterministic in-memory BGR uint8 synthetic text-card frame.

    The card has a light gray background ``(235, 235, 235)``, dark corner
    registration marks ``(20, 20, 20)``, centered dark ASCII text rendered via
    ``cv2.putText`` (when the frame is large enough to host text safely), and
    seeded zero-mean Gaussian noise (sigma = 4.0 intensity levels) clipped to
    ``[0, 255]``. Border marks and text rendering are guarded so even the
    minimum valid size ``8x8`` succeeds without out-of-bounds indexing or
    OpenCV errors.

    Args:
        width: Frame width in pixels; must be an integer >= 8.
        height: Frame height in pixels; must be an integer >= 8.
        seed: Non-negative integer seed for ``np.random.default_rng``.

    Returns:
        Contiguous ``np.ndarray`` of shape ``(height, width, 3)``, BGR channel
        order, dtype ``np.uint8``, pixel values in ``[0, 255]``.

    Raises:
        ValueError: If ``width < 8`` or ``height < 8``.
    """
    # Enforce the Mode 2 minimum frame dimensions when called programmatically.
    if width < _MIN_DIM_PX or height < _MIN_DIM_PX:
        raise ValueError(
            f"width and height must be >= {_MIN_DIM_PX}, got width={width}, height={height}"
        )

    # Allocate the base (height, width, 3) uint8 BGR canvas filled with light gray.
    canvas: np.ndarray = np.full(
        shape=(height, width, 3),
        fill_value=_CARD_BG_BGR,
        dtype=np.uint8,
    )

    # Compute the shorter side in pixels to scale margins, marks, and strokes.
    min_dim: int = min(width, height)

    # Compute an inward border margin clamped to at least 1 pixel.
    margin: int = max(1, min_dim // 20)

    # Compute the inner bounding box coordinates inside [0, width - 1] and [0, height - 1].
    left_x: int = margin
    right_x: int = width - 1 - margin
    top_y: int = margin
    bottom_y: int = height - 1 - margin

    # Draw dark L-shaped corner registration marks only when an inner box exists.
    if left_x < right_x and top_y < bottom_y:
        # Compute interior span along x and y to prevent corner arms from overlapping.
        span_x: int = right_x - left_x
        span_y: int = bottom_y - top_y

        # Compute corner arm length bounded by one-third of each interior span.
        arm_len: int = max(1, min(min_dim // 12, span_x // 3, span_y // 3))

        # Compute line thickness in pixels (>= 1) scaled gently with frame size.
        mark_thickness: int = max(1, min_dim // 180)

        # Draw top-left corner horizontal and vertical dark marks.
        cv2.line(canvas, (left_x, top_y), (left_x + arm_len, top_y), _CARD_FG_BGR, mark_thickness)
        cv2.line(canvas, (left_x, top_y), (left_x, top_y + arm_len), _CARD_FG_BGR, mark_thickness)

        # Draw top-right corner horizontal and vertical dark marks.
        cv2.line(canvas, (right_x, top_y), (right_x - arm_len, top_y), _CARD_FG_BGR, mark_thickness)
        cv2.line(canvas, (right_x, top_y), (right_x, top_y + arm_len), _CARD_FG_BGR, mark_thickness)

        # Draw bottom-left corner horizontal and vertical dark marks.
        cv2.line(canvas, (left_x, bottom_y), (left_x + arm_len, bottom_y), _CARD_FG_BGR, mark_thickness)
        cv2.line(canvas, (left_x, bottom_y), (left_x, bottom_y - arm_len), _CARD_FG_BGR, mark_thickness)

        # Draw bottom-right corner horizontal and vertical dark marks.
        cv2.line(canvas, (right_x, bottom_y), (right_x - arm_len, bottom_y), _CARD_FG_BGR, mark_thickness)
        cv2.line(canvas, (right_x, bottom_y), (right_x, bottom_y - arm_len), _CARD_FG_BGR, mark_thickness)

    # Render centered dark ASCII text only when the frame can fit readable glyphs.
    if width >= _MIN_TEXT_WIDTH_PX and height >= _MIN_TEXT_HEIGHT_PX:
        # Select a clean built-in Hershey sans-serif font face.
        font_face: int = cv2.FONT_HERSHEY_SIMPLEX

        # Compute a proportional initial font scale from the shorter frame side.
        font_scale: float = max(0.3, min_dim / 600.0)

        # Compute stroke thickness in pixels (>= 1) proportional to font scale.
        text_thickness: int = max(1, int(round(font_scale * 2.0)))

        # Measure the widest text line at the initial scale to fit inside the card.
        max_line_width: int = 1
        for text_line in _CARD_TEXT_LINES:
            # Query (width_px, height_px) and baseline_px for this ASCII string.
            (line_w, _line_h), _baseline = cv2.getTextSize(
                text_line, font_face, font_scale, text_thickness
            )
            # Track the widest rendered line in pixels.
            if line_w > max_line_width:
                max_line_width = line_w

        # Compute available horizontal text budget (80% of frame width).
        target_text_width: float = max(1.0, width * 0.8)

        # Shrink font_scale when the widest line would overflow the card width.
        if max_line_width > target_text_width:
            font_scale = max(0.25, font_scale * (target_text_width / float(max_line_width)))
            text_thickness = max(1, int(round(font_scale * 2.0)))

        # Measure final glyph metrics for all lines to compute vertical centering.
        measured_lines: list[tuple[str, int, int, int]] = []
        total_block_height: int = 0
        line_gap_px: int = max(4, int(round(12.0 * font_scale)))
        for idx, text_line in enumerate(_CARD_TEXT_LINES):
            # Query final (line_w, line_h) and baseline for each text line.
            (line_w, line_h), baseline = cv2.getTextSize(
                text_line, font_face, font_scale, text_thickness
            )
            # Store tuple of (text, width_px, height_px, baseline_px).
            measured_lines.append((text_line, line_w, line_h, baseline))
            # Accumulate vertical height including inter-line spacing.
            total_block_height += line_h + baseline
            if idx + 1 < len(_CARD_TEXT_LINES):
                total_block_height += line_gap_px

        # Compute the top y-coordinate of the centered multi-line text block.
        cursor_y: int = max(0, (height - total_block_height) // 2)

        # Draw each ASCII text line horizontally centered on the canvas.
        for text_line, line_w, line_h, baseline in measured_lines:
            # Advance cursor_y from top of line to the OpenCV text baseline.
            baseline_y: int = cursor_y + line_h

            # Stop drawing remaining lines if baseline_y would fall outside the frame.
            if baseline_y >= height:
                break

            # Compute horizontally centered origin x clamped to [0, width - 1].
            origin_x: int = max(0, min(width - 1, (width - line_w) // 2))

            # Render the dark ASCII text line with anti-aliased strokes.
            cv2.putText(
                canvas,
                text_line,
                (origin_x, baseline_y),
                font_face,
                font_scale,
                _CARD_FG_BGR,
                text_thickness,
                cv2.LINE_AA,
            )

            # Advance cursor_y past the descender baseline and inter-line gap.
            cursor_y = baseline_y + baseline + line_gap_px

    # Instantiate an isolated deterministic NumPy RNG with the requested seed.
    rng: np.random.Generator = np.random.default_rng(seed)

    # Sample zero-mean Gaussian noise (float64, shape (height, width, 3), sigma=4.0).
    noise: np.ndarray = rng.normal(loc=0.0, scale=_NOISE_SIGMA, size=canvas.shape)

    # Add noise in float64, round to nearest integer, clip to [0, 255], cast to uint8.
    noisy_frame: np.ndarray = np.clip(
        np.rint(canvas.astype(np.float64) + noise),
        0.0,
        255.0,
    ).astype(np.uint8)

    # Return a guaranteed C-contiguous (height, width, 3) BGR uint8 array.
    return np.ascontiguousarray(noisy_frame, dtype=np.uint8)


def _measure_stage_breakdown(
    frame: np.ndarray,
    preset: Preset,
    frames: int,
) -> dict[str, object]:
    """Time individual Mode 2 pipeline stages over ``frames`` iterations in a dedicated pass."""
    # Track per-stage durations in milliseconds without polluting whole-enhance() loop timings.
    stage_names: tuple[str, ...] = (
        "validate_copy",
        "crop",
        "denoise",
        "clahe",
        "upscale",
        "unsharp",
        "display",
    )
    stage_samples: dict[str, list[float]] = {name: [] for name in stage_names}
    total_samples: list[float] = []
    in_h, in_w = frame.shape[:2]

    for _ in range(frames):
        iter_start: float = time.perf_counter()

        # Stage 1: input contract validation.
        t0: float = time.perf_counter()
        _validate_image(frame)
        t1: float = time.perf_counter()
        stage_samples["validate_copy"].append((t1 - t0) * 1000.0)

        # Stage 2: center crop (allocates private contiguous working copy).
        t2: float = time.perf_counter()
        img: np.ndarray = _crop_center(frame, preset.zoom)
        t3: float = time.perf_counter()
        stage_samples["crop"].append((t3 - t2) * 1000.0)

        # Stage 3: denoiser on crop.
        t4: float = time.perf_counter()
        img = _denoise(img, preset.denoise)
        t5: float = time.perf_counter()
        stage_samples["denoise"].append((t5 - t4) * 1000.0)

        # Stage 4: CLAHE on Lab L channel.
        t6: float = time.perf_counter()
        img = _clahe_lab_l(img, preset.clahe_clip, preset.clahe_tile)
        t7: float = time.perf_counter()
        stage_samples["clahe"].append((t7 - t6) * 1000.0)

        # Stage 5: bicubic upscale back to input shape when zoom != 1.0.
        t8: float = time.perf_counter()
        if preset.zoom != 1.0:
            img = _upscale_to(img, in_h, in_w)
        t9: float = time.perf_counter()
        stage_samples["upscale"].append((t9 - t8) * 1000.0)

        # Stage 6: unsharp mask sharpening.
        t10: float = time.perf_counter()
        img = _unsharp_mask(img, preset.sharpen_amount)
        t11: float = time.perf_counter()
        stage_samples["unsharp"].append((t11 - t10) * 1000.0)

        # Stage 7: display transform.
        t12: float = time.perf_counter()
        if preset.display == "binary_dark":
            img = _display_binary_dark(img)
        elif preset.display == "color_precomp":
            img = _display_color_precomp(img, preset.blue_gain)
        t13: float = time.perf_counter()
        stage_samples["display"].append((t13 - t12) * 1000.0)

        iter_end: float = time.perf_counter()
        total_samples.append((iter_end - iter_start) * 1000.0)

    # Aggregate medians first so shares divide cleanly by sum of stage medians.
    stage_medians: dict[str, float] = {
        name: float(np.median(stage_samples[name])) for name in stage_names
    }
    sum_stage_medians_ms: float = float(sum(stage_medians.values()))
    stages_summary: dict[str, dict[str, float]] = {}
    for name in stage_names:
        med_ms = stage_medians[name]
        p90_ms = float(np.percentile(stage_samples[name], 90))
        share = (med_ms / sum_stage_medians_ms) if sum_stage_medians_ms > 0.0 else 0.0
        stages_summary[name] = {
            "median_ms": med_ms,
            "p90_ms": p90_ms,
            "share": float(share),
        }

    return {
        "stages": stages_summary,
        "sum_stage_medians_ms": sum_stage_medians_ms,
        "instrumented_median_ms": float(np.median(total_samples)),
    }


def benchmark_preset(
    frame: np.ndarray,
    preset_name: str,
    warmup: int,
    frames: int,
    *,
    preset_override: Preset | None = None,
    stage_breakdown: bool = False,
) -> dict[str, object]:
    """Benchmark ``enhance(frame, preset)`` latency and throughput for one preset.

    Args:
        frame: Input BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``.
        preset_name: Registered preset key in ``findsee.mode2.presets.PRESETS``, or a
            non-empty label string when ``preset_override`` is provided.
        warmup: Number of untimed warm-up calls before measurement (>= 0).
        frames: Number of timed calls to collect latency samples (>= 1).
        preset_override: Optional explicit ``Preset`` instance to time instead of looking up
            ``preset_name`` via ``get_preset``.

    Returns:
        Dictionary containing ``preset`` (str), ``preset_config`` (dict),
        ``median_ms`` (float), ``p90_ms`` (float), and ``fps`` (float or None
        if ``median_ms <= 0.0``).

    Raises:
        ValueError: If ``frames < 1``, ``warmup < 0``, or ``preset_override`` is given with an
            invalid/empty ``preset_name``.
        TypeError: If ``preset_override`` is neither ``None`` nor a ``Preset``.
        KeyError: If ``preset_override`` is ``None`` and ``preset_name`` is not in ``PRESETS``.
        RuntimeError: If the returned enhanced frame violates the output
            contract (shape equal to ``frame.shape`` and dtype ``np.uint8``).
    """
    # Guard against non-bool stage_breakdown or invalid iteration counts when called programmatically.
    if not isinstance(stage_breakdown, bool):
        raise TypeError(f"stage_breakdown must be a bool; got {type(stage_breakdown).__name__}")
    if frames < 1:
        raise ValueError(f"frames must be >= 1, got {frames}")
    if warmup < 0:
        raise ValueError(f"warmup must be >= 0, got {warmup}")

    # Resolve either the caller-supplied Preset override or the registered named preset.
    if preset_override is not None:
        # Reject non-Preset override objects as a programming TypeError.
        if not isinstance(preset_override, Preset):
            raise TypeError(
                f"preset_override must be a Preset or None; got {type(preset_override).__name__}"
            )
        # Require a non-empty label string for the result entry when using an override.
        if not isinstance(preset_name, str) or not preset_name.strip():
            raise ValueError(
                f"preset_name must be a non-empty str when preset_override is provided; got {preset_name!r}"
            )
        preset: Preset = preset_override
    else:
        # Resolve the frozen Preset dataclass by name (raises KeyError if unknown).
        preset = get_preset(preset_name)

    # Run untimed warm-up calls so CPU caches and OpenCV internals stabilize.
    for _ in range(warmup):
        _ = enhance(frame, preset)

    # Allocate list to record per-frame elapsed durations in milliseconds.
    timings_ms: list[float] = []

    # Hold the most recent output array for post-loop contract validation.
    last_out: np.ndarray | None = None

    # Execute timed iterations using monotonic high-resolution time.perf_counter().
    for _ in range(frames):
        # Capture start timestamp in seconds.
        t_start: float = time.perf_counter()

        # Execute the Mode 2 enhancement pipeline on the synthetic frame.
        last_out = enhance(frame, preset)

        # Capture end timestamp in seconds.
        t_end: float = time.perf_counter()

        # Convert elapsed duration from seconds to milliseconds and record it.
        elapsed_ms: float = (t_end - t_start) * 1000.0
        timings_ms.append(elapsed_ms)

    # Validate output shape and dtype outside the timed loop (never use assert,
    # because `python -O` strips assertions).
    if last_out is None or last_out.shape != frame.shape or last_out.dtype != np.uint8:
        actual_desc: str = (
            "None"
            if last_out is None
            else f"shape={last_out.shape}, dtype={last_out.dtype}"
        )
        raise RuntimeError(
            f"enhance() contract violation for preset {preset_name!r}: "
            f"expected shape={frame.shape}, dtype=uint8; got {actual_desc}"
        )

    # Compute the median frame latency in milliseconds across all timed runs.
    median_ms: float = float(np.median(timings_ms))

    # Compute the 90th-percentile frame latency in milliseconds.
    p90_ms: float = float(np.percentile(timings_ms, 90))

    # Derive throughput in frames per second from median latency (None if zero).
    fps: float | None = (1000.0 / median_ms) if median_ms > 0.0 else None

    # Return the structured per-preset timing record (preserving default 5-key schema unless opted in).
    result: dict[str, object] = {
        "preset": preset_name,
        "preset_config": dataclasses.asdict(preset),
        "median_ms": median_ms,
        "p90_ms": p90_ms,
        "fps": fps,
    }
    if stage_breakdown:
        result["stage_breakdown"] = _measure_stage_breakdown(frame, preset, frames)
    return result


def _git_revision() -> str:
    """Read the checkout revision with '+dirty' status via shared provenance helper (A-003)."""
    # Delegate to eval.records.get_git_revision so E2 clean-tree rules apply consistently.
    return records.get_git_revision(_REPO_ROOT)


def main(
    argv: list[str] | None = None,  # Arguments excluding the script name.
    *,
    results_dir: pathlib.Path | str | None = None,  # Override the writer destination.
) -> int:
    """Benchmark Mode 2, optionally save a result record, and print ASCII JSON.

    Args:
        argv: Optional CLI argument list for programmatic testing; ``None``
            reads ``sys.argv[1:]``.
        results_dir: Directory for an opted-in record. ``None`` uses the
            shared writer's default directory.

    Returns:
        Process exit status code ``0`` on success.
    """
    # Reuse the same arguments for validation and the record's replay command.
    arguments = sys.argv[1:] if argv is None else argv
    args: argparse.Namespace = parse_args(arguments)

    # Gate E2 persisted runs on a clean committed tree before synthesizing frames (A-003).
    git_commit: str | None = None
    if args.tier == "E2" and args.write_record:
        git_commit = _git_revision()
        if git_commit == "unknown" or git_commit.endswith("+dirty"):
            raise SystemExit(
                f"error: E2 --write-record requires a clean committed tree; got {git_commit!r}"
            )

    # The documented fixed seed makes the input repeatable across tier selections.
    seed = 0

    # Construct the deterministic in-memory (height, width, 3) BGR uint8 frame.
    frame: np.ndarray = build_synthetic_frame(
        width=args.width,
        height=args.height,
        seed=seed,
    )

    # Resolve the ordered list of preset names to benchmark.
    target_presets: list[str] = (
        list(sorted(PRESETS.keys())) if args.preset == "both" else [args.preset]
    )

    # Retrieve the optional validated denoiser sweep tuple (None preserves default behavior).
    parsed_denoisers: tuple[str, ...] | None = getattr(args, "parsed_denoisers", None)

    # Benchmark each requested preset (and optional denoiser sweep) and collect results.
    results_by_preset: dict[str, dict[str, object]] = {}
    bench_extra: dict[str, object] = {"stage_breakdown": True} if args.stage_breakdown else {}
    if parsed_denoisers is None:
        for preset_name in target_presets:
            results_by_preset[preset_name] = benchmark_preset(
                frame=frame,
                preset_name=preset_name,
                warmup=args.warmup,
                frames=args.frames,
                **bench_extra,
            )
    else:
        for preset_name in target_presets:
            # Look up the base registered preset once per preset name.
            base_preset: Preset = get_preset(preset_name)
            for denoiser_name in parsed_denoisers:
                # Key each preset-denoiser combination as "<preset>:<denoiser>".
                result_key: str = f"{preset_name}:{denoiser_name}"
                # Build a validated Preset variant overriding only the denoiser field.
                variant_preset: Preset = dataclasses.replace(base_preset, denoise=denoiser_name)
                results_by_preset[result_key] = benchmark_preset(
                    frame=frame,
                    preset_name=result_key,
                    warmup=args.warmup,
                    frames=args.frames,
                    preset_override=variant_preset,
                    **bench_extra,
                )

    # Preserve the stdout summary and report the selected tier.
    summary: dict[str, object] = {
        "backlog_id": "B-10",
        "tier": args.tier,
        "synthetic": True,
        "frame_shape": [args.height, args.width, 3],
        "frames": args.frames,
        "warmup": args.warmup,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "cv2_version": cv2.__version__,
        "cv2_num_threads": int(cv2.getNumThreads()),
        "results": results_by_preset,
        "limitations": _LIMITATIONS_TEXT,
    }
    # Attach denoiser sweep list to stdout summary only when --denoisers was provided.
    if parsed_denoisers is not None:
        summary["denoisers"] = list(parsed_denoisers)

    # Only an explicit opt-in resolves Git metadata and writes a result file.
    if args.write_record:
        # Use dedicated record slug for denoiser sweeps while keeping default slug unchanged.
        record_slug: str = (
            "mode2-fps-denoisers" if parsed_denoisers is not None else "mode2-fps-synthetic"
        )
        record_id = records.make_record_id("C", record_slug)  # UTC record ID.
        # Assemble record config dictionary, attaching denoisers only for sweep runs.
        record_config: dict[str, object] = {
            "preset": args.preset,  # CLI selection, including the all-presets option.
            "frames": args.frames,  # Timed calls per preset.
            "warmup": args.warmup,  # Untimed calls per preset.
            "cv2_num_threads": summary["cv2_num_threads"],  # OpenCV's configured thread count.
        }
        if parsed_denoisers is not None:
            record_config["denoisers"] = list(parsed_denoisers)
        if args.stage_breakdown:
            record_config["stage_breakdown"] = True
        record = {
            "id": record_id,  # Also determines the immutable JSON filename.
            "part": "C",  # Mode 2 owns the reported metrics.
            "tier": args.tier,  # Tier selected by the operator.
            "git_commit": git_commit if git_commit is not None else _git_revision(),  # Checked-out commit ID.
            "machine": (
                f"{summary['platform']}; CPU {summary['machine']}, "
                f"{summary['cpu_count']} logical CPUs; GPU unused"
            ),  # Match the CPU execution path without storing a hostname.
            "environment": (
                f"{pathlib.Path(sys.prefix).name}; Python {summary['python_version']}, "
                f"NumPy {summary['numpy_version']}, OpenCV {summary['cv2_version']}"
            ),  # Identify the environment label and versions without exposing its absolute path.
            "dataset": {
                "synthetic": True,  # No collected images or split were used.
                "width": args.width,  # Input width in pixels.
                "height": args.height,  # Input height in pixels.
                "seed": seed,  # NumPy input noise seed.
            },
            "config": record_config,
            "metrics": results_by_preset,  # Same throughput and timing metrics as stdout.
            "runs": 1,  # One invocation across the selected presets.
            "limitations": _LIMITATIONS_TEXT,  # State what the timing covers.
            "command": shlex.join(["python", "eval/bench_mode2_fps.py", *arguments]),  # Replay CLI.
        }
        record_path = records.write_record(record, results_dir=results_dir)  # Validate and save once.
        summary["record_id"] = record_id  # Link stdout to the saved evidence.
        summary["record_path"] = str(record_path)  # Report the writer's actual destination.
    else:
        summary["record_id"] = None  # Stdout-only runs have no persistent record.
        summary["record_id_reason"] = _RECORD_ID_REASON  # Explain why the ID is absent.

    # Serialize the summary as strictly ASCII JSON and emit it to stdout only.
    print(json.dumps(summary, indent=2, ensure_ascii=True))

    # Report success only after any requested write and the summary finish.
    return 0


# Standard module entry point delegating to main() and propagating its exit code.
if __name__ == "__main__":
    raise SystemExit(main())

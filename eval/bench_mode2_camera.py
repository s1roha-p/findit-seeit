"""Automated real-camera throughput benchmark for Mode 2 (Part C, Backlog B-10).

Contract: ``work/gemini-main/C-20261129T1830Z-gemini-4c2a/LANES.md`` section 1.1.

Measures end-to-end camera read + optional resolution cap + ``enhance()`` + optional in-memory status overlay
latency across selected Mode 2 modes (default ``("raw", "cataract", "amd")``).

Privacy (``docs/project/DATA_POLICY.md``): frames stay strictly in memory and are discarded immediately after
processing. Zero frames, crops, or videos are ever written to disk. Default CLI execution writes zero files;
passing ``--write-record`` writes only an immutable JSON metrics record via ``eval.records.write_record``.
"""

from __future__ import annotations

import argparse  # Parse and validate benchmark CLI arguments.
from collections.abc import Callable, Collection, Mapping, Sequence  # Type hints and runtime checks.
import dataclasses  # dataclasses.replace for validated CLI denoiser overrides.
import json  # Serialize strict ASCII JSON output to stdout.
from pathlib import Path  # Cross-platform filesystem path handling.
import platform  # Host OS and CPU architecture metadata for evaluation records.
import shlex  # Format the exact CLI invocation string for evaluation records.
import sys  # Standalone sys.path bootstrap and argv capture.
import time  # Default monotonic high-resolution clock (time.perf_counter).

# Anchor standalone imports at the repository root (<repo_root>/eval/bench_mode2_camera.py).
_REPO_ROOT: Path = Path(__file__).resolve().parent.parent
# Prepend src/ and repo root once so standalone execution finds findsee and eval packages.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

import cv2  # OpenCV version metadata for evaluation records.
import numpy as np  # Median/percentile latency statistics and frame arrays.

from eval.records import get_git_revision, make_record_id, write_record  # Immutable evaluation record helpers.
from findsee.mode2.live import (  # Camera open, resolution cap, status overlay, and label helpers.
    MIN_FRAME_SIDE,
    RAW_LABEL,
    _ascii_label,
    _status_text,
    draw_status,
    fit_frame_size,
    open_camera,
)
from findsee.mode2.pipeline import _validate_image, enhance  # Frame contract check and enhancement pipeline.
from findsee.mode2.presets import PRESETS, get_preset  # Known Mode 2 presets and lookup.
from findsee.types import DENOISE_METHODS, Preset  # Allowed denoiser names and frozen validated preset dataclass.

# Public API exported by ``from eval.bench_mode2_camera import *``.
__all__ = ["DEFAULT_MODES", "benchmark_camera_stream", "main"]

# Default benchmark modes in protocol order: raw baseline, cataract preset, AMD preset.
DEFAULT_MODES: tuple[str, ...] = ("raw", "cataract", "amd")

# Minimum E2 protocol requirements for real-camera 720p throughput claims.
_E2_MIN_FRAMES: int = 300
_E2_MIN_WARMUP: int = 30
_E2_WIDTH: int = 1280
_E2_HEIGHT: int = 720


def _validate_non_bool_int(value: object, name: str, minimum: int) -> int:
    """Validate that ``value`` is an ``int`` (excluding ``bool``) and ``>= minimum``.

    Args:
        value: caller-supplied integer parameter to validate.
        name: parameter name included in the error message.
        minimum: inclusive lower bound.

    Returns:
        The validated ``int`` value.

    Raises:
        ValueError: ``value`` is a ``bool``, not an ``int``, or smaller than ``minimum``.
    """
    # bool subclasses int in Python; reject it explicitly so True/False are never treated as 1/0.
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an int >= {minimum}; got {value!r}")
    return value


def _validate_preset_overrides(preset_overrides: object) -> dict[str, Preset]:
    """Validate optional ``preset_overrides`` mapping before touching camera capture.

    Args:
        preset_overrides: ``None`` or a ``Mapping[str, Preset]`` supplying explicit ``Preset``
            instances keyed by non-empty stripped mode names (excluding ``"raw"``).

    Returns:
        Validated dictionary copy mapping mode name strings to ``Preset`` instances (empty dict
        when ``preset_overrides`` is ``None``).

    Raises:
        TypeError: ``preset_overrides`` is neither ``None`` nor a ``Mapping``, or any mapped value
            is not a ``Preset``.
        ValueError: any key is not a non-empty stripped ``str`` or equals ``"raw"``.
    """
    # None indicates no overrides; return an empty dict for uniform lookup logic.
    if preset_overrides is None:
        return {}
    # Reject non-Mapping containers as a TypeError.
    if not isinstance(preset_overrides, Mapping):
        raise TypeError(
            f"preset_overrides must be a Mapping[str, Preset] or None; got {type(preset_overrides).__name__}"
        )
    # Validate every (mode_key, preset_value) pair and copy into a plain dict.
    validated: dict[str, Preset] = {}
    for key, value in preset_overrides.items():
        # Keys must be non-empty stripped strings and must not shadow the raw baseline mode.
        if not isinstance(key, str) or not key.strip() or key != key.strip() or key == RAW_LABEL:
            raise ValueError(
                f"preset_overrides keys must be non-empty stripped str != {RAW_LABEL!r}; got {key!r}"
            )
        # Values must be validated Preset instances.
        if not isinstance(value, Preset):
            raise TypeError(
                f"preset_overrides[{key!r}] must be a Preset; got {type(value).__name__}"
            )
        validated[key] = value
    return validated


def _validate_modes(
    modes: object,
    *,
    extra_modes: Collection[str] = (),
) -> tuple[str, ...]:
    """Validate ``modes`` as a non-empty sequence of unique allowed mode names.

    Args:
        modes: caller-provided sequence of mode names.
        extra_modes: additional custom mode names permitted via ``preset_overrides``.

    Returns:
        Validated tuple of mode name strings preserving caller order.

    Raises:
        ValueError: ``modes`` is a bare ``str``/``bytes``/``bytearray``, not a ``Sequence``, empty,
            contains duplicates, or contains any entry that is neither ``"raw"``, a key in
            ``PRESETS``, nor a key in ``extra_modes``.
    """
    # Reject bare strings/bytes (which are Sequences of characters/ints) and non-sequence objects.
    if isinstance(modes, (str, bytes, bytearray)) or not isinstance(modes, Sequence):
        raise ValueError(f"modes must be a non-empty sequence of mode names; got {type(modes).__name__}")
    # Convert to tuple once so we can iterate multiple times safely.
    mode_list = tuple(modes)
    # Require at least one mode to benchmark.
    if len(mode_list) == 0:
        raise ValueError("modes must not be empty")
    # Track seen mode names to reject duplicates while validating each entry.
    seen: set[str] = set()
    # Build allowed mode lookup set: "raw", registered preset keys, and any extra override keys.
    extra_set: set[str] = set(extra_modes)
    allowed_modes = (RAW_LABEL, *sorted(set(PRESETS) | extra_set))
    for entry in mode_list:
        if not isinstance(entry, str) or (
            entry != RAW_LABEL and entry not in PRESETS and entry not in extra_set
        ):
            raise ValueError(f"unknown mode {entry!r}; allowed modes: {allowed_modes}")
        if entry in seen:
            raise ValueError(f"duplicate mode {entry!r} in modes")
        seen.add(entry)
    return mode_list


def benchmark_camera_stream(
    capture: object,
    *,
    modes: Sequence[str] = DEFAULT_MODES,
    warmup: int = 10,
    frames: int = 60,
    max_width: int = 1280,
    max_height: int = 720,
    cap_to_requested: bool = True,
    draw_overlay: bool = True,
    clock: Callable[[], float] = time.perf_counter,
    preset_overrides: Mapping[str, Preset] | None = None,
    stage_breakdown: bool = False,
) -> dict[str, object]:
    """Benchmark Mode 2 processing latency on a live or fake camera capture stream.

    Validates all arguments before reading from ``capture``. For each mode, runs ``warmup`` untimed
    iterations followed by ``frames`` timed iterations. Within each timed iteration, ``clock()`` is called
    strictly at ``t0``, ``(e0, e1)`` for non-``"raw"`` modes around ``enhance()``, and ``t1`` at iteration
    end (zero extra ``clock()`` calls). Frames stay strictly in memory and are never written to disk.

    Args:
        capture: object exposing ``read() -> (ok: bool, frame: np.ndarray | None)`` (e.g. ``cv2.VideoCapture``).
        modes: ordered sequence of unique mode names (``"raw"``, keys in ``PRESETS``, or keys in
            ``preset_overrides``).
        warmup: number of untimed warmup frames per mode (``int >= 0``, not ``bool``).
        frames: number of timed frames per mode (``int >= 1``, not ``bool``).
        max_width: maximum processed frame width in pixels when capping (``int >= 8``, not ``bool``).
        max_height: maximum processed frame height in pixels when capping (``int >= 8``, not ``bool``).
        cap_to_requested: whether to downscale frames exceeding ``max_width x max_height`` via
            ``fit_frame_size`` before enhancement (strictly ``bool``).
        draw_overlay: whether to render the in-memory status overlay via ``draw_status`` (strictly ``bool``).
        clock: monotonic clock callable returning seconds as ``float`` (default ``time.perf_counter``).
        preset_overrides: optional mapping from non-``"raw"`` mode names to explicit ``Preset``
            instances overriding or extending ``PRESETS``.

    Returns:
        Dictionary with keys ``"modes"`` (per-mode latency/FPS metrics), ``"total_frames"``,
        ``"cap_to_requested"``, ``"draw_overlay"``, ``"capture_size"`` (``[w, h]``), and
        ``"process_size"`` (``[w, h]``).

    Raises:
        ValueError: invalid ``modes``, ``preset_overrides`` keys, ``warmup``, ``frames``, ``max_width``,
            ``max_height``, or invalid frame shape/dtype returned by ``capture.read()``.
        TypeError: ``cap_to_requested`` or ``draw_overlay`` is not a ``bool``, ``clock`` is not callable,
            ``preset_overrides`` is not a ``Mapping``/``None``, or a mapped value is not a ``Preset``.
        RuntimeError: ``capture.read()`` fails (returns ``ok=False`` or ``frame=None``) during warmup or
            timed execution (no silent retry or fallback).
    """
    # Validate boolean flags strictly before touching the capture handle.
    if not isinstance(cap_to_requested, bool):
        raise TypeError(f"cap_to_requested must be a bool; got {type(cap_to_requested).__name__}")
    if not isinstance(draw_overlay, bool):
        raise TypeError(f"draw_overlay must be a bool; got {type(draw_overlay).__name__}")
    if not isinstance(stage_breakdown, bool):
        raise TypeError(f"stage_breakdown must be a bool; got {type(stage_breakdown).__name__}")
    # Ensure the injected or default clock is callable before any capture reads.
    if not callable(clock):
        raise TypeError(f"clock must be callable; got {type(clock).__name__}")

    # Validate optional preset_overrides before validating modes or touching capture.
    validated_overrides: dict[str, Preset] = _validate_preset_overrides(preset_overrides)

    # Validate mode names, iteration counts, and resolution bounds before touching capture.
    validated_modes = _validate_modes(modes, extra_modes=validated_overrides.keys())
    _validate_non_bool_int(warmup, "warmup", 0)
    _validate_non_bool_int(frames, "frames", 1)
    _validate_non_bool_int(max_width, "max_width", MIN_FRAME_SIDE)
    _validate_non_bool_int(max_height, "max_height", MIN_FRAME_SIDE)

    # Per-mode metric dictionaries keyed by mode name in caller order.
    per_mode: dict[str, dict[str, object]] = {}
    # Last observed raw capture dimensions (pixels) across all timed frames.
    last_cap_w: int = 0
    last_cap_h: int = 0
    # Last observed processed frame dimensions (pixels) across all timed frames.
    last_proc_w: int = 0
    last_proc_h: int = 0

    for mode in validated_modes:
        # Resolve Preset once for enhanced modes (overrides take precedence over PRESETS); None for raw.
        if mode == RAW_LABEL:
            preset: Preset | None = None
        elif mode in validated_overrides:
            preset = validated_overrides[mode]
        else:
            preset = get_preset(mode)
        # Printable-ASCII status label used when draw_overlay is enabled.
        overlay_label: str = RAW_LABEL if preset is None else _ascii_label(preset.name)

        # Warmup iterations exercise the exact same capture + processing path without calling clock().
        for warmup_idx in range(warmup):
            ok, frame = capture.read()
            if not ok or frame is None:
                raise RuntimeError(
                    f"camera read() failed during warmup for mode {mode!r} at iteration {warmup_idx}"
                )
            # Validate frame is BGR uint8 (H, W, 3) with H, W >= 8.
            _validate_image(frame)
            raw_h, raw_w = int(frame.shape[0]), int(frame.shape[1])
            # Downscale oversized frames when capping is enabled; otherwise process at capture size.
            if cap_to_requested and (raw_w > max_width or raw_h > max_height):
                proc = fit_frame_size(frame, max_width, max_height)
            else:
                proc = frame
            # Run enhancement for preset modes; pass through for raw mode.
            out = proc if preset is None else enhance(proc, preset)
            # Render status overlay in memory without reading clock().
            if draw_overlay:
                draw_status(out, _status_text(overlay_label, None))

        # Timed loop latency samples (milliseconds per frame) for this mode.
        loop_ms_samples: list[float] = []
        # Timed enhance() latency samples (milliseconds per frame; empty for "raw").
        enhance_ms_samples: list[float] = []
        # Optional per-stage loop breakdown samples (populated only when stage_breakdown is True).
        read_ms_samples: list[float] = []
        fit_ms_samples: list[float] = []
        overlay_ms_samples: list[float] = []
        # Capture and processed dimensions observed during timed iterations for this mode.
        mode_cap_w: int = 0
        mode_cap_h: int = 0
        mode_proc_w: int = 0
        mode_proc_h: int = 0

        for frame_idx in range(frames):
            # Start end-to-end iteration timer (seconds).
            t0 = clock()
            # Grab one frame; fail fast with RuntimeError if the stream drops or returns None.
            if stage_breakdown:
                r0 = clock()
                ok, frame = capture.read()
                r1 = clock()
                read_ms_samples.append((r1 - r0) * 1000.0)
            else:
                ok, frame = capture.read()
            if not ok or frame is None:
                raise RuntimeError(
                    f"camera read() failed during timed run for mode {mode!r} at frame {frame_idx}"
                )
            # Validate BGR uint8 (H, W, 3) with H, W >= 8.
            _validate_image(frame)
            # Raw capture dimensions in pixels (shape is (H, W, 3)).
            raw_h, raw_w = int(frame.shape[0]), int(frame.shape[1])
            # Apply aspect-preserving downscale cap only when enabled and capture exceeds requested bounds.
            if stage_breakdown:
                if cap_to_requested and (raw_w > max_width or raw_h > max_height):
                    f0 = clock()
                    proc = fit_frame_size(frame, max_width, max_height)
                    f1 = clock()
                    fit_ms_samples.append((f1 - f0) * 1000.0)
                else:
                    proc = frame
                    fit_ms_samples.append(0.0)
            else:
                if cap_to_requested and (raw_w > max_width or raw_h > max_height):
                    proc = fit_frame_size(frame, max_width, max_height)
                else:
                    proc = frame
            # Effective processed dimensions in pixels (shape is (proc_h, proc_w, 3)).
            proc_h, proc_w = int(proc.shape[0]), int(proc.shape[1])

            if preset is not None:
                # Measure enhance() compute time in isolation (seconds -> milliseconds).
                e0 = clock()
                out = enhance(proc, preset)
                e1 = clock()
                enhance_ms_samples.append((e1 - e0) * 1000.0)
            else:
                # Raw mode skips enhancement and records no enhance() clock calls.
                out = proc

            if draw_overlay:
                # Derive overlay FPS strictly from the previous recorded loop_ms (zero extra clock() calls).
                prev_fps = (
                    (1000.0 / loop_ms_samples[-1])
                    if (loop_ms_samples and loop_ms_samples[-1] > 0.0)
                    else None
                )
                # Draw ASCII status box onto an in-memory copy; output is discarded after the loop.
                if stage_breakdown:
                    o0 = clock()
                    draw_status(out, _status_text(overlay_label, prev_fps))
                    o1 = clock()
                    overlay_ms_samples.append((o1 - o0) * 1000.0)
                else:
                    draw_status(out, _status_text(overlay_label, prev_fps))

            # End end-to-end iteration timer and record duration in milliseconds.
            t1 = clock()
            loop_ms_samples.append((t1 - t0) * 1000.0)
            # Record latest frame dimensions for this mode and overall summary.
            mode_cap_w, mode_cap_h = raw_w, raw_h
            mode_proc_w, mode_proc_h = proc_w, proc_h

        # Aggregate end-to-end loop latency statistics (milliseconds) as Python floats.
        loop_median_ms = float(np.median(loop_ms_samples))
        loop_p90_ms = float(np.percentile(loop_ms_samples, 90))
        # Convert median loop latency (ms) to implied steady-state FPS; None if median <= 0.
        loop_fps: float | None = (1000.0 / loop_median_ms) if loop_median_ms > 0.0 else None

        # Aggregate enhance() latency statistics for preset modes; None for "raw".
        if preset is None:
            enhance_median_ms: float | None = None
            enhance_p90_ms: float | None = None
        else:
            enhance_median_ms = float(np.median(enhance_ms_samples))
            enhance_p90_ms = float(np.percentile(enhance_ms_samples, 90))

        # Store per-mode summary entry matching LANES.md section 1.1 schema.
        mode_entry: dict[str, object] = {
            "mode": mode,
            "frames": frames,
            "loop_n": frames,
            "loop_median_ms": loop_median_ms,
            "loop_p90_ms": loop_p90_ms,
            "loop_fps": loop_fps,
            "enhance_median_ms": enhance_median_ms,
            "enhance_p90_ms": enhance_p90_ms,
            "capture_size": [mode_cap_w, mode_cap_h],
            "process_size": [mode_proc_w, mode_proc_h],
        }
        if stage_breakdown:
            # Include exact read, fit, enhance, and overlay medians/p90s when explicitly enabled (A-001).
            mode_entry["stage_breakdown"] = {
                "read_ms": {
                    "median_ms": float(np.median(read_ms_samples)),
                    "p90_ms": float(np.percentile(read_ms_samples, 90)),
                },
                "fit_ms": {
                    "median_ms": float(np.median(fit_ms_samples)),
                    "p90_ms": float(np.percentile(fit_ms_samples, 90)),
                },
                "enhance_ms": (
                    {"median_ms": enhance_median_ms, "p90_ms": enhance_p90_ms}
                    if preset is not None and enhance_median_ms is not None and enhance_p90_ms is not None
                    else None
                ),
                "overlay_ms": (
                    {
                        "median_ms": float(np.median(overlay_ms_samples)),
                        "p90_ms": float(np.percentile(overlay_ms_samples, 90)),
                    }
                    if draw_overlay
                    else None
                ),
            }
        per_mode[mode] = mode_entry
        # Update overall observed capture and process sizes.
        last_cap_w, last_cap_h = mode_cap_w, mode_cap_h
        last_proc_w, last_proc_h = mode_proc_w, mode_proc_h

    # Return overall benchmark summary across all requested modes.
    return {
        "modes": per_mode,
        "total_frames": len(validated_modes) * frames,
        "cap_to_requested": cap_to_requested,
        "draw_overlay": draw_overlay,
        "capture_size": [last_cap_w, last_cap_h],
        "process_size": [last_proc_w, last_proc_h],
    }


def _git_revision() -> str:
    """Read the current git commit SHA with '+dirty' detection via shared helper (A-003).

    Returns:
        Full commit SHA string (with ``"+dirty"`` if uncommitted changes exist), or ``"unknown"``.
    """
    return get_git_revision(_REPO_ROOT)


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for ``eval/bench_mode2_camera.py``.

    Returns:
        Configured ``argparse.ArgumentParser`` instance.
    """
    # Define all benchmark CLI options per LANES.md section 1.1.
    parser = argparse.ArgumentParser(
        description="Benchmark Mode 2 live camera throughput in memory (zero frames written)."
    )
    parser.add_argument("--camera-index", type=int, default=0, help="OpenCV camera index (default: 0).")
    parser.add_argument(
        "--width", type=int, default=1280, help="Requested capture/cap width in pixels (>= 8, default: 1280)."
    )
    parser.add_argument(
        "--height", type=int, default=720, help="Requested capture/cap height in pixels (>= 8, default: 720)."
    )
    parser.add_argument(
        "--frames", type=int, default=60, help="Timed frames per mode (>= 1, default: 60)."
    )
    parser.add_argument(
        "--warmup", type=int, default=10, help="Untimed warmup frames per mode (>= 0, default: 10)."
    )
    parser.add_argument(
        "--modes",
        type=str,
        default=",".join(DEFAULT_MODES),
        help="Comma-separated modes to benchmark (default: raw,cataract,amd).",
    )
    parser.add_argument(
        "--denoise",
        choices=DENOISE_METHODS,
        default=None,
        help="Optional denoiser override applied to all non-raw modes.",
    )
    parser.add_argument(
        "--no-cap",
        action="store_true",
        help="Disable resolution capping to --width x --height when camera delivers larger frames.",
    )
    parser.add_argument(
        "--no-overlay",
        action="store_true",
        help="Disable in-memory status overlay drawing during the benchmark.",
    )
    parser.add_argument(
        "--stage-breakdown",
        action="store_true",
        help="Opt in to per-stage read/fit/enhance/overlay timing breakdown in mode summaries.",
    )
    parser.add_argument(
        "--tier",
        choices=("E0", "E1", "E2"),
        default="E1",
        help="Evidence tier label for optional --write-record (default: E1).",
    )
    parser.add_argument(
        "--write-record",
        action="store_true",
        help="Write an immutable JSON evaluation record to work/results/.",
    )
    return parser


def main(argv: list[str] | None = None, *, results_dir: Path | str | None = None) -> int:
    """Run the real-camera throughput benchmark CLI and print ASCII JSON summary.

    Args:
        argv: optional argument list (excluding program name); defaults to ``sys.argv[1:]``.
        results_dir: optional override directory for ``--write-record`` (used by tests).

    Returns:
        Exit code ``0`` on success.
    """
    # Capture CLI arguments for parsing and optional record command provenance.
    arguments = sys.argv[1:] if argv is None else list(argv)
    parser = _build_parser()
    args = parser.parse_args(arguments)

    # Validate integer range constraints before opening any camera hardware.
    if args.width < MIN_FRAME_SIDE:
        parser.error(f"--width must be >= {MIN_FRAME_SIDE}; got {args.width}")
    if args.height < MIN_FRAME_SIDE:
        parser.error(f"--height must be >= {MIN_FRAME_SIDE}; got {args.height}")
    if args.frames < 1:
        parser.error(f"--frames must be >= 1; got {args.frames}")
    if args.warmup < 0:
        parser.error(f"--warmup must be >= 0; got {args.warmup}")

    # Enforce stricter E2 evidence protocol bounds before opening any camera hardware.
    if args.tier == "E2" and (
        args.frames < _E2_MIN_FRAMES
        or args.warmup < _E2_MIN_WARMUP
        or args.width != _E2_WIDTH
        or args.height != _E2_HEIGHT
    ):
        parser.error(
            f"E2 requires --frames >= {_E2_MIN_FRAMES}, --warmup >= {_E2_MIN_WARMUP}, "
            f"--width == {_E2_WIDTH}, and --height == {_E2_HEIGHT}"
        )

    # Parse and validate comma-separated mode list before opening the camera.
    parsed_modes = _validate_modes([entry.strip() for entry in args.modes.split(",")])

    # Reject --denoise when only "raw" mode is selected, before touching camera hardware.
    if args.denoise is not None and parsed_modes == (RAW_LABEL,):
        parser.error("--denoise requires at least one non-raw mode")

    # Enforce clean committed tree on E2 persisted runs before opening camera hardware (A-003).
    git_commit: str | None = None
    if args.tier == "E2" and args.write_record:
        git_commit = _git_revision()
        if git_commit == "unknown" or git_commit.endswith("+dirty"):
            parser.error(
                f"E2 --write-record requires a clean committed git tree; got {git_commit!r}"
            )

    # Build per-mode Preset overrides when --denoise is provided; None keeps default behavior.
    preset_overrides: dict[str, Preset] | None = (
        {
            mode: dataclasses.replace(get_preset(mode), denoise=args.denoise)
            for mode in parsed_modes
            if mode != RAW_LABEL
        }
        if args.denoise is not None
        else None
    )

    # Open camera device and guarantee capture.release() in finally regardless of errors.
    capture, (effective_w, effective_h) = open_camera(args.camera_index, args.width, args.height)
    try:
        # Pass preset_overrides only when --denoise was requested so default call signature stays identical.
        bench_kwargs: dict[str, object] = {
            "modes": parsed_modes,
            "warmup": args.warmup,
            "frames": args.frames,
            "max_width": args.width,
            "max_height": args.height,
            "cap_to_requested": not args.no_cap,
            "draw_overlay": not args.no_overlay,
        }
        if preset_overrides is not None:
            bench_kwargs["preset_overrides"] = preset_overrides
        if args.stage_breakdown:
            bench_kwargs["stage_breakdown"] = True
        summary = benchmark_camera_stream(capture, **bench_kwargs)
    finally:
        # Always release the camera handle even if benchmark_camera_stream raises.
        capture.release()

    # Build ASCII-safe JSON stdout payload; default writes zero files to disk.
    output: dict[str, object] = {
        "camera_index": args.camera_index,
        "requested_size": [args.width, args.height],
        "effective_size": [effective_w, effective_h],
        "summary": summary,
        "modes": summary["modes"],
        "total_frames": summary["total_frames"],
        "cap_to_requested": summary["cap_to_requested"],
        "draw_overlay": summary["draw_overlay"],
        "capture_size": summary["capture_size"],
        "process_size": summary["process_size"],
        "record_id": None,
        "record_id_reason": "--write-record not passed",
    }
    # Attach denoise_override metadata to stdout only when --denoise was explicitly provided.
    if args.denoise is not None:
        output["denoise_override"] = args.denoise

    if args.write_record:
        # Generate collision-safe UTC record ID (denoiser-specific slug only when --denoise is set).
        record_slug: str = (
            f"mode2-camera-bench-{args.denoise}"
            if args.denoise is not None
            else "mode2-camera-bench"
        )
        record_id = make_record_id("C", record_slug)
        # Assemble record config dictionary, adding denoise_override only when --denoise is set.
        record_config: dict[str, object] = {
            "camera_index": args.camera_index,
            "modes": list(parsed_modes),
            "frames": args.frames,
            "warmup": args.warmup,
            "max_width": args.width,
            "max_height": args.height,
            "cap_to_requested": not args.no_cap,
            "draw_overlay": not args.no_overlay,
        }
        if args.denoise is not None:
            record_config["denoise_override"] = args.denoise
        if args.stage_breakdown:
            record_config["stage_breakdown"] = True
        # Construct protocol-compliant immutable evaluation record (EVALUATION_PROTOCOL.md section 4).
        record: dict[str, object] = {
            "id": record_id,
            "part": "C",
            "tier": args.tier,
            "git_commit": git_commit if git_commit is not None else _git_revision(),
            "machine": f"{platform.system()} {platform.machine()}, camera_index={args.camera_index}",
            "environment": (
                f"{Path(sys.prefix).name}, Python {platform.python_version()}, "
                f"NumPy {np.__version__}, OpenCV {cv2.__version__}"
            ),
            "dataset": {
                "source": f"camera_index={args.camera_index}",
                "requested_size": [args.width, args.height],
                "effective_size": [effective_w, effective_h],
                "capture_size": summary["capture_size"],
                "process_size": summary["process_size"],
                "frames_per_mode": args.frames,
                "warmup_per_mode": args.warmup,
                "total_frames": summary["total_frames"],
            },
            "config": record_config,
            "metrics": summary["modes"],
            "runs": 1,
            "limitations": (
                "In-memory camera stream benchmark without HighGUI imshow/waitKey display overhead; "
                "zero frames written to disk."
            ),
            "command": shlex.join(["python", "eval/bench_mode2_camera.py", *arguments]),
        }
        # Persist immutable JSON record and attach its ID and filesystem path to stdout output.
        record_path = write_record(record, results_dir=results_dir)
        output.pop("record_id_reason", None)
        output["record_id"] = record_id
        output["record_path"] = str(record_path)

    # Emit strict ASCII JSON (no NaN/Infinity, safe on legacy Windows console encodings).
    print(json.dumps(output, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

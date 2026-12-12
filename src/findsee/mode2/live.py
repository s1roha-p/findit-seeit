"""Mode 2 live magnifier path (Part C): camera capture, fps meter, status overlay and the interactive loop.

Interface (frozen): ``work/claude-main/C-20261122T1606Z-claude-0984/LANES.md`` section 2R and
``work/gemini-main/C-20261129T1720Z-gemini-9a4e/LANES.md`` section 1.2.

- ``FpsMeter(window=30, clock=time.perf_counter)``: frames per second over the newest ``window`` ticks.
- ``draw_status(frame, text)``: a NEW copy of ``frame`` with ASCII ``text`` drawn top-left on a filled black box.
- ``fit_frame_size(frame, max_width, max_height)``: aspect-preserving downscale cap (``cv2.INTER_AREA``) returning a
  NEW contiguous BGR ``uint8`` array bounded by ``max_width x max_height``.
- ``open_camera(index=0, width=1280, height=720)``: open one camera, request a size, return the capture and the
  EFFECTIVE ``(width, height)`` (CLAUDE.md rule 8: report requested and effective; no fallback to another camera).
- ``run_live(camera_index=0, preset="cataract", width=1280, height=720, *, cap_to_requested=True)``: the interactive
  loop with optional processing-resolution cap when the camera delivers a larger frame than requested.

Privacy (``docs/project/DATA_POLICY.md``): camera frames stay in memory only. Nothing in this module writes a frame,
a crop or a video to disk, and nothing is uploaded; each frame is dropped once it has been shown.

Hardware: ``run_live`` needs a real camera and a display (an OpenCV HighGUI window), so live hardware runs are
separate from unit tests. The helpers (``FpsMeter``, ``draw_status``, ``fit_frame_size``, ``open_camera``) and
``run_live`` with fake capture/GUI hooks are testable without hardware. ``findsee.mode2.__init__`` does not import
this module, so importing the package needs no GUI backend.

Libraries: ``numpy`` and ``opencv-python`` (``cv2``) only, plus the standard library.
"""

from __future__ import annotations

import collections  # collections.deque(maxlen=window): bounded FIFO of tick timestamps
import logging  # package code logs through logging (CLAUDE.md rule 5.9), never print
import time  # time.perf_counter: the default monotonic, high-resolution clock for FpsMeter
from typing import Callable  # type of the injectable clock (no-argument function returning seconds)

import cv2  # OpenCV: VideoCapture, text drawing, HighGUI window and keyboard
import numpy as np  # ndarray type of frames

from findsee.mode2.pipeline import _validate_image, enhance  # frame check shared with enhance(); the pipeline
from findsee.mode2.presets import get_preset  # preset name -> Preset (unknown name -> KeyError)
from findsee.types import Preset  # the validated parameter dataclass

# Names exported by ``from findsee.mode2.live import *``.
__all__ = ["FpsMeter", "draw_status", "fit_frame_size", "open_camera", "run_live"]

# Module logger ("findsee.mode2.live"); the application configures handlers and levels.
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------------------------------------------
# Constants (named so tests, the report and the demo can cite them).
# ---------------------------------------------------------------------------------------------------------------

# Smallest accepted FpsMeter window in ticks: fps needs at least two timestamps to measure one interval.
MIN_FPS_WINDOW: int = 2

# Smallest accepted frame side and cap dimension in pixels (matches pipeline.MIN_SIDE / _validate_image).
MIN_FRAME_SIDE: int = 8

# Printable-ASCII code-point range accepted by draw_status (space 0x20 to tilde 0x7E, inclusive). OpenCV's Hershey
# fonts cannot draw Chinese or other non-ASCII glyphs; the app shows Chinese text in its UI, not on the frame.
STATUS_MIN_CODEPOINT: int = 0x20
STATUS_MAX_CODEPOINT: int = 0x7E

# Hershey font used for the status line (plain sans-serif, the most legible built-in OpenCV font).
STATUS_FONT: int = cv2.FONT_HERSHEY_SIMPLEX
# Font scale (unitless multiplier of the font's base size, about 22 px cap height at 1.0); 0.7 keeps a 1280 x 720
# status line readable without covering much of the magnified image.
STATUS_FONT_SCALE: float = 0.7
# Stroke thickness of the text in pixels.
STATUS_THICKNESS: int = 2
# Padding in pixels between the frame's top-left corner / the box edges and the text.
STATUS_PADDING: int = 6
# Text colour, BGR uint8 values: white.
STATUS_TEXT_BGR: tuple[int, int, int] = (255, 255, 255)
# Box colour, BGR uint8 values: black (white on black = maximum contrast for low-vision users).
STATUS_BOX_BGR: tuple[int, int, int] = (0, 0, 0)

# Title of the HighGUI window opened by run_live (ASCII so every OpenCV backend can show it).
WINDOW_NAME: str = "FindSee Mode 2 - live magnifier"

# Key codes returned by cv2.waitKey(1) & 0xFF (low byte of the key code).
KEY_ESC: int = 27  # Esc: quit
KEY_QUIT: int = ord("q")  # q: quit
KEY_CATARACT: int = ord("1")  # 1: switch to the "cataract" preset
KEY_AMD: int = ord("2")  # 2: switch to the "amd" preset
KEY_RAW: int = ord("0")  # 0: show the raw (unenhanced) camera frame

# Label shown in the status line while the raw frame is displayed.
RAW_LABEL: str = "raw"


# ---------------------------------------------------------------------------------------------------------------
# FpsMeter.
# ---------------------------------------------------------------------------------------------------------------


class FpsMeter:
    """Sliding-window frames-per-second meter.

    Call ``tick()`` once per displayed frame; ``fps()`` returns ``(n - 1) / (t_newest - t_oldest)`` over the ``n``
    newest kept ticks (``2 <= n <= window``), i.e. intervals per second across the window.

    Args:
        window: number of newest ticks kept, ``int >= 2`` (default 30, about one second at 30 fps).
        clock: no-argument function returning the current time in seconds as a ``float`` (default
            ``time.perf_counter``); injectable so tests can use a fake clock.

    Raises:
        ValueError: ``window`` is not an ``int`` (``bool`` excluded) or is ``< 2``.
    """

    def __init__(self, window: int = 30, clock: Callable[[], float] = time.perf_counter) -> None:
        """Create an empty meter; see the class docstring for the arguments."""
        # window must be a real int (bool is an int subclass and would mean 0 / 1) and at least MIN_FPS_WINDOW.
        if isinstance(window, bool) or not isinstance(window, int) or window < MIN_FPS_WINDOW:
            raise ValueError(f"FpsMeter window must be an int >= {MIN_FPS_WINDOW}; got {window!r}")
        # Number of newest ticks kept (int >= 2).
        self.window: int = window
        # Time source: seconds as float; only differences between its values are used, so any origin works.
        self._clock: Callable[[], float] = clock
        # Tick timestamps in seconds, oldest first; maxlen drops the oldest automatically once window is reached.
        self._ticks: collections.deque[float] = collections.deque(maxlen=window)

    def tick(self) -> None:
        """Record one frame at the current ``clock()`` time (only the newest ``window`` ticks are kept)."""
        # Append the current timestamp (seconds); the deque discards the oldest when full.
        self._ticks.append(self._clock())

    def fps(self) -> float | None:
        """Return the frame rate over the kept ticks, in frames per second.

        Returns:
            ``(n - 1) / (t_newest - t_oldest)`` as a ``float`` when ``n >= 2`` ticks are kept and the span is
            ``> 0`` seconds; ``None`` with fewer than 2 ticks or a span ``<= 0`` (e.g. a clock that did not advance).
        """
        # Number of kept ticks (0 .. window).
        n = len(self._ticks)
        # One tick or none: no interval to measure.
        if n < 2:
            return None
        # Time span in seconds from the oldest to the newest kept tick.
        span = self._ticks[-1] - self._ticks[0]
        # A zero or negative span (clock not advancing / going backwards) has no meaningful rate.
        if span <= 0:
            return None
        # n ticks bound n - 1 intervals; intervals per second = frames per second.
        return (n - 1) / span


# ---------------------------------------------------------------------------------------------------------------
# Status overlay.
# ---------------------------------------------------------------------------------------------------------------


def _draw_status_inplace(frame: np.ndarray, text: str) -> np.ndarray:
    """Validate and paint the top-left status overlay directly onto a private ``frame``."""
    # Enforce frame and printable-ASCII text validation before mutating frame pixels.
    _validate_image(frame)
    if not isinstance(text, str):
        raise ValueError(f"text must be a str; got {type(text).__name__}")
    for position, char in enumerate(text):
        if not STATUS_MIN_CODEPOINT <= ord(char) <= STATUS_MAX_CODEPOINT:
            raise ValueError(
                f"text must be printable ASCII (0x20-0x7E); character {position} is U+{ord(char):04X}"
            )
    if text == "":
        return frame
    # Frame height and width in pixels.
    frame_h, frame_w = frame.shape[:2]
    # Rendered text size in pixels: (width, height above the baseline) and the descender depth below the baseline.
    (text_w, text_h), baseline = cv2.getTextSize(text, STATUS_FONT, STATUS_FONT_SCALE, STATUS_THICKNESS)
    # Box bottom-right corner (inclusive pixel coordinates), clipped to the last column / row of the frame.
    box_right = min(frame_w - 1, text_w + 2 * STATUS_PADDING)
    box_bottom = min(frame_h - 1, text_h + baseline + 2 * STATUS_PADDING)
    # Filled black box from the top-left corner (thickness cv2.FILLED = -1 fills the rectangle).
    cv2.rectangle(frame, (0, 0), (box_right, box_bottom), STATUS_BOX_BGR, thickness=cv2.FILLED)
    # Text origin = bottom-left of the text's baseline, in pixels: padding from the left, padding + cap height down.
    origin = (STATUS_PADDING, STATUS_PADDING + text_h)
    # White anti-aliased text; OpenCV clips anything outside the frame.
    cv2.putText(
        frame, text, origin, STATUS_FONT, STATUS_FONT_SCALE, STATUS_TEXT_BGR, STATUS_THICKNESS, cv2.LINE_AA
    )
    return frame


def draw_status(frame: np.ndarray, text: str) -> np.ndarray:
    """Return a copy of ``frame`` with ``text`` drawn at the top-left in white on a filled black box.

    Args:
        frame: BGR ``uint8`` array, shape ``(H, W, 3)``, ``H, W >= 8`` (validated exactly like ``enhance``'s input).
            Never modified.
        text: a ``str`` whose every character is printable ASCII (code points ``0x20``-``0x7E``); may be empty.

    Returns:
        A NEW BGR ``uint8`` array of shape ``(H, W, 3)``. For ``text == ""`` it is an unchanged copy of ``frame``.
        Otherwise the box spans from ``(0, 0)`` to the text size plus ``STATUS_PADDING`` on each side, clipped to the
        frame; text longer than the frame is simply cut off at the right / bottom edge.

    Raises:
        ValueError: ``frame`` is not a BGR ``uint8`` ``(H, W, 3)`` array with ``H, W >= 8``; ``text`` is not a
            ``str``; or ``text`` contains a character outside ``0x20``-``0x7E`` (e.g. Chinese, tab, newline).
    """
    # Validate inputs before copying so invalid calls fail without allocating a full frame buffer.
    _validate_image(frame)
    if not isinstance(text, str):
        raise ValueError(f"text must be a str; got {type(text).__name__}")
    for position, char in enumerate(text):
        if not STATUS_MIN_CODEPOINT <= ord(char) <= STATUS_MAX_CODEPOINT:
            raise ValueError(
                f"text must be printable ASCII (0x20-0x7E); character {position} is U+{ord(char):04X}"
            )
    # Private C-contiguous copy (ndarray.copy defaults to C order), so drawing never touches the caller's frame.
    out = frame.copy()
    return _draw_status_inplace(out, text)


# ---------------------------------------------------------------------------------------------------------------
# Frame size capping (Backlog B-10: keep live processing bounded at 720p or caller-requested bounds).
# ---------------------------------------------------------------------------------------------------------------


def _validate_dimension(value: object, name: str) -> int:
    """Validate that a pixel dimension bound is an ``int`` (not ``bool``) and ``>= MIN_FRAME_SIDE``.

    Args:
        value: caller-provided dimension value to check.
        name: parameter name reported in the ``ValueError`` message.

    Returns:
        The validated ``int`` pixel dimension.

    Raises:
        ValueError: ``value`` is a ``bool``, not an ``int``, or smaller than ``MIN_FRAME_SIDE`` (8).
    """
    # Reject bool explicitly (bool subclasses int in Python) and require a positive dimension >= 8 pixels.
    if isinstance(value, bool) or not isinstance(value, int) or value < MIN_FRAME_SIDE:
        raise ValueError(f"{name} must be an int >= {MIN_FRAME_SIDE}; got {value!r}")
    return value


def fit_frame_size(frame: np.ndarray, max_width: int, max_height: int) -> np.ndarray:
    """Return a BGR ``uint8`` frame downscaled (if needed) to fit within ``max_width x max_height``.

    Preserves the aspect ratio when downscaling with ``cv2.INTER_AREA`` and clamps output sides to at least
    ``MIN_FRAME_SIDE`` (8) and at most ``(max_width, max_height)``. Frames that already fit are not upscaled.
    The caller's ``frame`` is never mutated.

    Args:
        frame: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8`` (validated via ``_validate_image``).
        max_width: maximum allowed output width in pixels (``int``, not ``bool``, ``>= 8``).
        max_height: maximum allowed output height in pixels (``int``, not ``bool``, ``>= 8``).

    Returns:
        A NEW C-contiguous BGR ``uint8`` array of shape ``(new_h, new_w, 3)`` with
        ``8 <= new_w <= max_width`` and ``8 <= new_h <= max_height``.

    Raises:
        ValueError: ``frame`` fails ``_validate_image``, or ``max_width`` / ``max_height`` is not an ``int``
            (``bool`` excluded) ``>= 8``.
    """
    # Same frame contract as enhance() and draw_status(): ndarray, uint8, (H, W, 3), H and W >= 8.
    _validate_image(frame)
    # Validate both dimension bounds as real ints >= MIN_FRAME_SIDE (8).
    _validate_dimension(max_width, "max_width")
    _validate_dimension(max_height, "max_height")
    # Current frame height and width in pixels.
    frame_h, frame_w = frame.shape[:2]
    # Frame already fits inside the requested bounds: return a new C-contiguous copy without upscaling.
    if frame_w <= max_width and frame_h <= max_height:
        return frame.copy()
    # Aspect-preserving downscale factor strictly in (0, 1).
    scale = min(max_width / frame_w, max_height / frame_h)
    # Compute rounded target width/height, clamped into [MIN_FRAME_SIDE, max_*] to guard extreme aspect ratios.
    new_w = max(MIN_FRAME_SIDE, min(max_width, int(round(frame_w * scale))))
    new_h = max(MIN_FRAME_SIDE, min(max_height, int(round(frame_h * scale))))
    # Downscale with area resampling (INTER_AREA minimizes aliasing on fine text strokes); input is untouched.
    resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
    # Guarantee a C-contiguous BGR uint8 array for downstream OpenCV / NumPy pipeline steps.
    return np.ascontiguousarray(resized, dtype=np.uint8)


# ---------------------------------------------------------------------------------------------------------------
# Camera.
# ---------------------------------------------------------------------------------------------------------------


def open_camera(index: int = 0, width: int = 1280, height: int = 720) -> tuple[cv2.VideoCapture, tuple[int, int]]:
    """Open camera ``index``, request ``width x height`` and return the capture with its EFFECTIVE size.

    The driver may ignore or round the requested size, so the size actually delivered is read back with ``get()``
    and returned (CLAUDE.md rule 8: report requested and effective). There is no fallback to another camera index
    or another backend.

    Args:
        index: OpenCV camera index (``int``, 0 = the system's default camera).
        width: requested frame width in pixels.
        height: requested frame height in pixels.

    Returns:
        ``(capture, (effective_width, effective_height))``: the open ``cv2.VideoCapture`` (the caller must
        ``release()`` it) and the effective size in pixels as Python ``int``s.

    Raises:
        RuntimeError: the camera could not be opened (``isOpened()`` is false); the capture has been released and
            the message names the index.
    """
    # Create the capture through the module attribute cv2.VideoCapture (tests monkeypatch exactly this name).
    capture = cv2.VideoCapture(index)
    # A camera that did not open is released (frees any partial backend handle) and reported; no other index tried.
    if not capture.isOpened():
        capture.release()
        raise RuntimeError(f"camera index {index} could not be opened (cv2.VideoCapture({index}).isOpened() is False)")
    # Request the frame size in pixels; the return value of set() is not trusted (drivers differ), get() is.
    capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    # Read back the effective size; get() returns a float, rounded to the nearest int pixel count.
    effective_width = int(round(capture.get(cv2.CAP_PROP_FRAME_WIDTH)))
    effective_height = int(round(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    return capture, (effective_width, effective_height)


# ---------------------------------------------------------------------------------------------------------------
# Interactive loop.
# ---------------------------------------------------------------------------------------------------------------


def _ascii_label(name: str) -> str:
    """Return ``name`` with every character outside printable ASCII replaced by ``"?"``.

    Args:
        name: a preset name (any non-empty ``str``; a custom preset may carry a Chinese name).

    Returns:
        A ``str`` that ``draw_status`` accepts (code points ``0x20``-``0x7E`` only), same length as ``name``.
    """
    # Keep printable ASCII characters; replace anything else so the overlay never raises on a custom name.
    return "".join(
        char if STATUS_MIN_CODEPOINT <= ord(char) <= STATUS_MAX_CODEPOINT else "?" for char in name
    )


def _status_text(label: str, fps: float | None) -> str:
    """Build the status line, e.g. ``"cataract | 24.8 fps"`` or ``"raw | -- fps"`` before fps is known.

    Args:
        label: printable-ASCII preset label (or ``RAW_LABEL``).
        fps: frames per second from ``FpsMeter.fps()``, or ``None`` when not yet measurable.

    Returns:
        A printable-ASCII ``str`` for ``draw_status``.
    """
    # Unknown rate (fewer than two ticks): show a placeholder instead of a number.
    if fps is None:
        return f"{label} | -- fps"
    # One decimal is enough to judge smoothness on screen.
    return f"{label} | {fps:.1f} fps"


def _log_live_summary(
    total_frames: int,
    effective_width: int,
    effective_height: int,
    mode_order: list[str],
    mode_frames: dict[str, int],
    mode_loop_ms: dict[str, list[float]],
    mode_enhance_ms: dict[str, list[float]],
    process_width: int | None = None,
    process_height: int | None = None,
) -> None:
    """Log an in-memory ASCII INFO summary of per-mode live-loop timing on exit.

    Args:
        total_frames: total number of rendered frames displayed during the session (``> 0``).
        effective_width: effective capture width in pixels reported by ``open_camera``.
        effective_height: effective capture height in pixels reported by ``open_camera``.
        mode_order: list of mode keys (``"raw"`` or preset names) in first-visited order.
        mode_frames: mapping from mode key to total frames displayed in that mode.
        mode_loop_ms: mapping from mode key to same-mode inter-frame loop durations in ms.
        mode_enhance_ms: mapping from mode key to ``enhance()`` durations in ms (omitted/empty for ``"raw"``).
        process_width: width in pixels actually processed and displayed (defaults to ``effective_width``).
        process_height: height in pixels actually processed and displayed (defaults to ``effective_height``).

    Returns:
        None. Writes only ASCII ``logging.INFO`` lines; performs zero disk I/O.
    """
    # Fall back to effective capture dimensions when caller omits explicit process_width / process_height.
    resolved_process_width = effective_width if process_width is None else process_width
    resolved_process_height = effective_height if process_height is None else process_height
    # Log the session-wide frame count, effective capture resolution, and processed resolution first.
    logger.info(
        "live summary total_frames=%d effective_size=%dx%d process_size=%dx%d",
        total_frames,
        effective_width,
        effective_height,
        resolved_process_width,
        resolved_process_height,
    )
    # Emit one deterministic ASCII INFO line per visited mode in first-seen order.
    for mode_key in mode_order:
        # Total rendered frames shown while this mode was active.
        frames = mode_frames[mode_key]
        # Same-mode inter-frame loop intervals in milliseconds (empty if only 1 consecutive frame was shown).
        loop_samples = mode_loop_ms.get(mode_key, [])
        # Number of valid same-mode inter-frame intervals recorded.
        loop_n = len(loop_samples)
        if loop_samples:
            # Median inter-frame loop latency in ms (robust to occasional OS/HighGUI spikes).
            loop_median = float(np.median(loop_samples))
            # 90th-percentile inter-frame loop latency in ms for tail-latency visibility.
            loop_p90 = float(np.percentile(loop_samples, 90))
            # Format measured loop latencies to two decimal places.
            loop_median_str = f"{loop_median:.2f}"
            loop_p90_str = f"{loop_p90:.2f}"
            # Convert median loop latency (ms) to implied steady-state FPS; guard against zero span.
            loop_fps_str = f"{1000.0 / loop_median:.2f}" if loop_median > 0.0 else "none"
        else:
            # Unmeasured loop statistics are reported as "none", never 0.
            loop_median_str = "none"
            loop_p90_str = "none"
            loop_fps_str = "none"
        # enhance() call durations in milliseconds (empty for "raw" mode where enhance is skipped).
        enhance_samples = mode_enhance_ms.get(mode_key, [])
        if enhance_samples:
            # Median enhance() compute time in ms across all frames rendered in this mode.
            enhance_median_str = f"{float(np.median(enhance_samples)):.2f}"
        else:
            # Raw mode (or unmeasured enhance): report "none", never 0.
            enhance_median_str = "none"
        # Emit the ASCII summary line; _ascii_label ensures custom preset names stay ASCII-safe.
        logger.info(
            "live summary mode=%s frames=%d loop_n=%d loop_median_ms=%s loop_p90_ms=%s loop_fps=%s enhance_median_ms=%s",
            _ascii_label(mode_key),
            frames,
            loop_n,
            loop_median_str,
            loop_p90_str,
            loop_fps_str,
            enhance_median_str,
        )


def run_live(
    camera_index: int = 0,
    preset: Preset | str = "cataract",
    width: int = 1280,
    height: int = 720,
    *,
    cap_to_requested: bool = True,
) -> None:
    """Run the interactive live magnifier: camera -> (optional cap) -> ``enhance`` -> status overlay -> window.

    Keys (read with ``cv2.waitKey(1) & 0xFF`` once per frame): ``q`` or Esc quit; ``1`` switches to the
    ``"cataract"`` preset; ``2`` to ``"amd"``; ``0`` shows the raw camera frame (any preset key leaves raw mode).
    The status line shows the active preset name (or ``"raw"``) and the display rate from ``FpsMeter``.

    Needs a real camera and a display for hardware runs; frames stay in memory and are never written to disk.
    Logs the requested, effective capture, and processing sizes at INFO, and logs an in-memory per-mode timing
    summary (including ``process_size``) at INFO on exit when at least one frame was displayed. A failed ``read()``
    logs a WARNING and ends the loop (no silent retry). The capture is always released and all OpenCV windows
    destroyed on exit, also on an error.

    Args:
        camera_index: OpenCV camera index passed to ``open_camera`` (no fallback to another index).
        preset: the starting preset, a preset name (default ``"cataract"``, resolved with ``get_preset``) or a
            ``Preset`` (e.g. one built by ``make_custom``).
        width: requested capture width in pixels (``int``, not ``bool``, ``>= 8``).
        height: requested capture height in pixels (``int``, not ``bool``, ``>= 8``).
        cap_to_requested: keyword-only ``bool`` (default ``True``). When ``True`` and the camera's effective size
            exceeds ``width x height``, each frame is downscaled via ``fit_frame_size(frame, width, height)`` before
            enhancement and display. When ``False``, frames are processed at full captured resolution.

    Raises:
        KeyError: ``preset`` is an unknown preset name (raised before the camera is opened).
        TypeError: ``cap_to_requested`` is not a ``bool``, or ``preset`` is neither a ``Preset`` nor a ``str``
            (raised before the camera is opened).
        ValueError: ``width`` or ``height`` is not an ``int`` (``bool`` excluded) ``>= 8`` (raised before the camera
            is opened), or a camera frame fails ``_validate_image`` (from ``fit_frame_size`` / ``enhance`` /
            ``draw_status``).
        RuntimeError: the camera could not be opened (from ``open_camera``).
    """
    # Validate cap_to_requested strictly as bool BEFORE opening any camera device.
    if not isinstance(cap_to_requested, bool):
        raise TypeError(f"cap_to_requested must be a bool; got {type(cap_to_requested).__name__}")
    # Validate requested width and height as ints >= 8 pixels BEFORE opening any camera device.
    _validate_dimension(width, "width")
    _validate_dimension(height, "height")
    # Resolve the starting preset BEFORE touching the camera, so a typo fails fast without opening a device.
    if isinstance(preset, str):
        active = get_preset(preset)
    elif isinstance(preset, Preset):
        active = preset
    else:
        raise TypeError(f"preset must be a Preset or a preset name (str); got {type(preset).__name__}")
    # Open the camera (RuntimeError if it cannot be opened; open_camera releases it itself in that case).
    capture, (effective_width, effective_height) = open_camera(camera_index, width, height)
    # Cap frames only when enabled and the camera's effective capture exceeds the requested width or height.
    should_cap: bool = cap_to_requested and (effective_width > width or effective_height > height)
    # Compute expected processing dimensions matching fit_frame_size() for startup logging and summary defaults.
    if should_cap and effective_width > 0 and effective_height > 0:
        cap_scale = min(width / effective_width, height / effective_height)
        process_width: int = max(MIN_FRAME_SIDE, min(width, int(round(effective_width * cap_scale))))
        process_height: int = max(MIN_FRAME_SIDE, min(height, int(round(effective_height * cap_scale))))
    elif should_cap:
        # Degenerate driver metadata (a reported side <= 0): fall back to requested cap bounds until first frame.
        process_width = width
        process_height = height
    else:
        # No capping active: process at the camera's full effective capture resolution.
        process_width = effective_width
        process_height = effective_height
    # Report requested, effective, and processing sizes at INFO (CLAUDE.md rule 5.8).
    if should_cap:
        logger.info(
            "camera %d opened: requested %dx%d, effective %dx%d, capping to process_size=%dx%d",
            camera_index,
            width,
            height,
            effective_width,
            effective_height,
            process_width,
            process_height,
        )
    else:
        logger.info(
            "camera %d opened: requested %dx%d, effective %dx%d, process_size=%dx%d (cap_to_requested=%s)",
            camera_index,
            width,
            height,
            effective_width,
            effective_height,
            process_width,
            process_height,
            cap_to_requested,
        )
    # Display-rate meter over the newest 30 frames (default window).
    meter = FpsMeter()
    # True while the raw (unenhanced) frame is shown (key 0); a preset key sets it back to False.
    show_raw = False
    # In-memory session counters and timing lists (milliseconds); never written to disk.
    total_frames: int = 0
    # Total frames displayed per mode key ("raw" or active.name).
    mode_frames: dict[str, int] = {}
    # Same-mode inter-frame loop intervals in milliseconds per mode key.
    mode_loop_ms: dict[str, list[float]] = {}
    # enhance() call durations in milliseconds per enhanced mode key (omitted for "raw").
    mode_enhance_ms: dict[str, list[float]] = {}
    # First-seen order of visited mode keys for deterministic summary logging.
    mode_order: list[str] = []
    # Mode key of the immediately preceding rendered frame (None before the first frame).
    prev_mode_key: str | None = None
    # Monotonic timestamp (seconds, time.perf_counter) when the previous frame finished rendering.
    prev_frame_time: float | None = None
    try:
        while True:
            # Grab one frame: ok is a bool, frame a BGR uint8 (H, W, 3) array or None.
            ok, frame = capture.read()
            # A failed read ends the loop with a warning; no silent retry and no switch to another camera.
            if not ok or frame is None:
                logger.warning("camera %d: read() failed; stopping the live loop", camera_index)
                break
            # Downscale oversized frames before enhance() / raw status overlay when capping is active.
            if should_cap:
                frame = fit_frame_size(frame, width, height)
            # Count this frame for the display rate.
            meter.tick()
            if show_raw:
                # Raw mode key used for per-mode counters and summary logging.
                mode_key = RAW_LABEL
                # Raw mode: show the camera frame as captured/capped (draw_status copies it, never alters it).
                shown = frame
                label = RAW_LABEL
            else:
                # Enhanced mode key is the active preset's name.
                mode_key = active.name
                # Time enhance() in isolation using the monotonic high-resolution clock (seconds -> ms).
                enhance_start = time.perf_counter()
                # Enhanced mode: a new uint8 array of the frame's shape.
                shown = enhance(frame, active)
                # Record elapsed enhance() time in milliseconds for this preset.
                enhance_ms = (time.perf_counter() - enhance_start) * 1000.0
                mode_enhance_ms.setdefault(mode_key, []).append(enhance_ms)
                # Overlay label: the preset name restricted to printable ASCII.
                label = _ascii_label(active.name)
            # Draw "label | fps" top-left: paint in-place onto enhance()'s fresh output (L3-opt), copy on raw.
            status_str = _status_text(label, meter.fps())
            if show_raw:
                shown = draw_status(shown, status_str)
            else:
                shown = _draw_status_inplace(shown, status_str)
            # Record the actual processed/displayed frame dimensions for the exit summary log.
            process_height, process_width = int(shown.shape[0]), int(shown.shape[1])
            # Show the frame in the HighGUI window (created on first use).
            cv2.imshow(WINDOW_NAME, shown)
            # Timestamp immediately after the frame is submitted for display (seconds).
            now = time.perf_counter()
            # Increment total displayed frame counter.
            total_frames += 1
            # Register mode on first visit so summary lines follow visit order.
            if mode_key not in mode_frames:
                mode_order.append(mode_key)
                mode_frames[mode_key] = 0
            # Increment displayed frame count for the active mode.
            mode_frames[mode_key] += 1
            # Record inter-frame loop interval only when staying in the same mode (skip cross-mode transitions).
            if prev_mode_key == mode_key and prev_frame_time is not None:
                loop_ms = (now - prev_frame_time) * 1000.0
                mode_loop_ms.setdefault(mode_key, []).append(loop_ms)
            # Advance previous-frame state for the next iteration.
            prev_mode_key = mode_key
            prev_frame_time = now
            # Wait 1 ms for a key (this also lets HighGUI repaint); keep the low byte of the key code.
            key = cv2.waitKey(1) & 0xFF
            if key in (KEY_QUIT, KEY_ESC):
                # Quit requested.
                logger.info("live loop: quit key pressed")
                break
            if key == KEY_CATARACT:
                # Switch to the cataract preset and leave raw mode.
                active = get_preset("cataract")
                show_raw = False
                logger.info("live loop: preset -> cataract")
            elif key == KEY_AMD:
                # Switch to the amd preset and leave raw mode.
                active = get_preset("amd")
                show_raw = False
                logger.info("live loop: preset -> amd")
            elif key == KEY_RAW:
                # Show the unenhanced frame; the active preset is kept for when a preset key is pressed again.
                show_raw = True
                logger.info("live loop: raw frame")
    finally:
        # Always free the camera and close the windows, also after an exception (e.g. a malformed frame).
        capture.release()
        cv2.destroyAllWindows()
        # Log in-memory per-mode timing summary when at least one frame was displayed.
        if total_frames > 0:
            _log_live_summary(
                total_frames=total_frames,
                effective_width=effective_width,
                effective_height=effective_height,
                mode_order=mode_order,
                mode_frames=mode_frames,
                mode_loop_ms=mode_loop_ms,
                mode_enhance_ms=mode_enhance_ms,
                process_width=process_width,
                process_height=process_height,
            )

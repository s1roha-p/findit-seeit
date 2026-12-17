"""UI-agnostic Part D application controller and offline demo backend for FindSee.

Contract: ``work/gemini-main/D-20261201T0951Z-gemini-c68b/LANES.md`` section 1.3.

Design rules:
- Zero ``gradio`` imports: the controller operates strictly on BGR ``uint8`` NumPy arrays and shared
  dataclasses from ``findsee.types`` so it can be unit-tested headlessly and reused across UIs.
- No top-level OCR imports. An explicit magnifier visit may prepare its existing local weights.
  Only an OCR request runs prediction. Injected readers always own their own initialization.
- Medication safety (``B-17``, ``docs/project/DATA_POLICY.md``): every OCR read-out is formatted
  through ``format_ocr_output(..., include_disclaimer=True)`` and every Mode 2 / handoff result
  carries ``MEDICATION_DISCLAIMER``.
- Source encoding: strictly pure 7-bit ASCII (all bytes < 128), with ``\\uXXXX`` escapes for zh-TW.
"""

from __future__ import annotations

from collections.abc import Callable  # Type annotation for optional injected OCR callable.
from dataclasses import dataclass  # Frozen result records exchanged between controller and UI.
from datetime import datetime, timezone  # Timezone-aware UTC timestamps for deterministic demo sightings.
from pathlib import Path  # Cross-platform paths for demo fixture lookup and audio path typing.

import cv2  # OpenCV drawing, decoding, and BGR image operations.
import numpy as np  # Contiguous BGR/RGB uint8 image buffers.

from findsee.config import ITEM_SYNONYMS, REPO_ROOT  # Canonical item aliases and repository root path.
from findsee.mode2 import (  # Mode 2 enhancement, ROI handoff, presets, and medication safety helpers.
    MEDICATION_DISCLAIMER,
    PRESETS,
    crop_box,
    enhance,
    enhance_roi,
    format_ocr_output,
    get_preset,
)
from findsee.mode2.cli import build_preset_from_args  # Unified preset + 6-override builder.
from findsee.mode2.pipeline import MIN_SIDE, _crop_center, _validate_image  # Crop and size invariants.
from findsee.types import (  # Frozen shared dataclasses across Parts A, B, C, and D.
    Detection,
    Preset,
    Query,
    Sighting,
    Snapshot,
    Transcript,
)

# Public API exported by ``from findsee.app.controller import *`` (frozen in LANES.md section 1.3).
__all__ = [
    "AppController",
    "DemoBackend",
    "HandoffResult",
    "Mode1Answer",
    "Mode2Result",
    "bgr_to_rgb",
    "create_demo_controller",
    "draw_sighting_box",
    "rgb_to_bgr",
]

# ---------------------------------------------------------------------------------------------------------------
# Constants for offline demo items, synthetic scene rendering, and bounding-box overlays.
# ---------------------------------------------------------------------------------------------------------------

# Canonical zh-TW item names present in the offline DemoBackend memory (medicine bag, reading glasses, remote).
_ITEM_MEDICINE_BAG: str = "\u85e5\u888b"
_ITEM_READING_GLASSES: str = "\u8001\u82b1\u773c\u93e1"
_ITEM_REMOTE_CONTROL: str = "\u9059\u63a7\u5668"

# Ordered tuple of demo items exposed by DemoBackend.known_demo_items().
_DEMO_ITEMS: tuple[str, ...] = (
    _ITEM_MEDICINE_BAG,
    _ITEM_READING_GLASSES,
    _ITEM_REMOTE_CONTROL,
)

# Relative path to the committed synthetic medicine-bag fixture used when present on disk.
_MEDICINE_FIXTURE_PATH: Path = REPO_ROOT / "tests" / "fixtures" / "mode2_zh_synth" / "small_01.png"

# Default synthetic scene dimensions (height, width) for offline desk scenes.
_DEMO_SCENE_HEIGHT: int = 480
_DEMO_SCENE_WIDTH: int = 640

# High-contrast BGR colors for Mode 1 sighting bounding box and score tag badge.
_BOX_COLOR_BGR: tuple[int, int, int] = (0, 215, 255)  # Bright amber-yellow border in BGR.
_TAG_BG_BGR: tuple[int, int, int] = (20, 20, 20)  # Dark charcoal badge background in BGR.
_TAG_TEXT_BGR: tuple[int, int, int] = (255, 255, 255)  # Crisp white ASCII score text in BGR.

# OpenCV font parameters for the ASCII confidence score badge drawn by draw_sighting_box.
_TAG_FONT: int = cv2.FONT_HERSHEY_SIMPLEX
_TAG_FONT_SCALE: float = 0.6
_TAG_FONT_THICKNESS: int = 2
_TAG_PADDING_PX: int = 4


# ---------------------------------------------------------------------------------------------------------------
# Color-channel conversion and sighting overlay helpers.
# ---------------------------------------------------------------------------------------------------------------


def _swap_red_blue(image: np.ndarray) -> np.ndarray:
    """Swap RGB and BGR in a fresh packed uint8 buffer, preserving the caller's pixels."""
    # Validate both conversion directions before passing a three-channel frame to OpenCV.
    _validate_image(image)
    if image.flags.c_contiguous:
        # OpenCV swaps bytes directly into a new destination. The operation is its own
        # inverse, so the same conversion code handles uploads and display frames.
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    # OpenCV can pack unusual strides into a temporary frame before converting. Copy
    # the reversed view directly instead, even when reversing makes it contiguous.
    return np.array(image[..., ::-1], dtype=np.uint8, copy=True, order="C")


def rgb_to_bgr(image: np.ndarray) -> np.ndarray:
    """Convert a validated RGB ``uint8`` image ``(H, W, 3)`` into a new contiguous BGR ``uint8`` copy.

    Args:
        image: RGB ``uint8`` NumPy array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.

    Returns:
        Newly allocated contiguous BGR ``uint8`` array of identical shape with channels 0 and 2 swapped.

    Raises:
        ValueError: ``image`` fails ``_validate_image`` (wrong type, dtype, rank, channel count, or size).
    """
    # Convert UI pixels to the backend's BGR channel order.
    return _swap_red_blue(image)


def bgr_to_rgb(image: np.ndarray) -> np.ndarray:
    """Convert a validated BGR ``uint8`` image ``(H, W, 3)`` into a new contiguous RGB ``uint8`` copy.

    Args:
        image: BGR ``uint8`` NumPy array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.

    Returns:
        Newly allocated contiguous RGB ``uint8`` array of identical shape with channels 0 and 2 swapped.

    Raises:
        ValueError: ``image`` fails ``_validate_image`` (wrong type, dtype, rank, channel count, or size).
    """
    # Convert backend pixels to the UI's RGB channel order.
    return _swap_red_blue(image)


def draw_sighting_box(image_bgr: np.ndarray, detection: Detection) -> np.ndarray:
    """Draw a clamped bounding rectangle and ASCII confidence score badge onto a BGR image copy.

    Args:
        image_bgr: BGR ``uint8`` NumPy array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        detection: validated ``Detection`` whose ``box`` intersects ``[0, W) x [0, H)``.

    Returns:
        Newly allocated contiguous BGR ``uint8`` image of the same shape with the sighting box and
        two-decimal ASCII score tag (e.g. ``"0.94"``) drawn on top.

    Raises:
        ValueError: ``image_bgr`` fails ``_validate_image``, ``detection`` is not a ``Detection``, or
            ``detection.box`` does not intersect ``[0, W) x [0, H)``.
    """
    # Validate the source BGR frame before inspecting coordinates.
    _validate_image(image_bgr)
    # Reject non-Detection objects cleanly as ValueError per LANES.md section 1.3.
    if not isinstance(detection, Detection):
        raise ValueError(f"detection must be a Detection; got {type(detection).__name__}")

    # Extract frame height and width as Python ints.
    frame_h: int = int(image_bgr.shape[0])
    frame_w: int = int(image_bgr.shape[1])

    # Unpack half-open bounding box coordinates (x1, y1, x2, y2).
    x1, y1, x2, y2 = detection.box
    # Verify non-empty intersection with [0, W) x [0, H).
    if not (x2 > 0 and y2 > 0 and x1 < frame_w and y1 < frame_h):
        raise ValueError(
            f"detection.box {detection.box} does not intersect frame bounds [0, {frame_w}) x [0, {frame_h})"
        )

    # Copy input frame so the caller's array is never modified.
    out: np.ndarray = np.ascontiguousarray(image_bgr).copy()

    # Clamp inclusive drawing corners strictly inside [0, W - 1] x [0, H - 1].
    rx1: int = max(0, min(frame_w - 1, x1))
    ry1: int = max(0, min(frame_h - 1, y1))
    rx2: int = max(rx1, min(frame_w - 1, x2 - 1))
    ry2: int = max(ry1, min(frame_h - 1, y2 - 1))

    # Draw a crisp 2 px rectangle around the detected item.
    cv2.rectangle(out, (rx1, ry1), (rx2, ry2), _BOX_COLOR_BGR, thickness=2)

    # Format short pure-ASCII score badge text (e.g. "0.94").
    score_tag: str = f"{detection.score:.2f}"
    # Measure text dimensions so the background badge fits cleanly inside the frame.
    (text_w, text_h), baseline = cv2.getTextSize(
        score_tag,
        _TAG_FONT,
        _TAG_FONT_SCALE,
        _TAG_FONT_THICKNESS,
    )
    # Total badge height and width including padding.
    badge_w: int = text_w + 2 * _TAG_PADDING_PX
    badge_h: int = text_h + baseline + 2 * _TAG_PADDING_PX

    # Position badge above the box when space permits; otherwise place it inside the top-left corner.
    badge_x1: int = max(0, min(rx1, frame_w - badge_w)) if frame_w > badge_w else 0
    if ry1 >= badge_h:
        badge_y1: int = ry1 - badge_h
    else:
        badge_y1 = min(ry1, max(0, frame_h - badge_h))
    badge_x2: int = min(frame_w - 1, badge_x1 + badge_w)
    badge_y2: int = min(frame_h - 1, badge_y1 + badge_h)

    # Paint solid dark badge background and white anti-aliased ASCII score text.
    cv2.rectangle(out, (badge_x1, badge_y1), (badge_x2, badge_y2), _TAG_BG_BGR, thickness=-1)
    text_org_x: int = min(frame_w - 1, badge_x1 + _TAG_PADDING_PX)
    text_org_y: int = min(frame_h - 1, badge_y1 + _TAG_PADDING_PX + text_h)
    cv2.putText(
        out,
        score_tag,
        (text_org_x, text_org_y),
        _TAG_FONT,
        _TAG_FONT_SCALE,
        _TAG_TEXT_BGR,
        _TAG_FONT_THICKNESS,
        cv2.LINE_AA,
    )
    return out


# ---------------------------------------------------------------------------------------------------------------
# Frozen result dataclasses exchanged between AppController and UI layers.
# ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Mode1Answer:
    """Immutable result of a Mode 1 item-finding query.

    Attributes:
        query: parsed ``Query`` containing canonical item name (or ``None``) and raw text.
        sighting: matched ``Sighting`` when found, else ``None``.
        answer_text: user-facing zh-TW response string (with demo notice when ``is_stub`` is ``True``).
        annotated_bgr: BGR ``uint8`` frame with bounding box drawn when found, else ``None``.
        source_bgr: clean un-annotated BGR ``uint8`` frame copy for Mode 2 handoff when found, else ``None``.
        is_stub: ``True`` when produced by an offline demo/stub backend rather than live Part A/B models.
    """

    query: Query
    sighting: Sighting | None
    answer_text: str
    annotated_bgr: np.ndarray | None
    source_bgr: np.ndarray | None
    is_stub: bool

    @property
    def spoken_text(self) -> str:
        """Speak only the item and recorded place for a hit, preserving uncertainty and no-hit guidance."""
        if self.sighting is None:
            return self.answer_text  # A missing result has no location to announce.
        # Derive this from the matched record, never by splitting text or reading the optional description.
        detection = self.sighting.detection
        location = self.sighting.snapshot.location
        # Use Part A's existing confidence boundary. A weak prediction must sound uncertain, too.
        verb = "\u6700\u5f8c\u53ef\u80fd\u51fa\u73fe\u5728" if detection.score < 0.5 else "\u6700\u5f8c\u51fa\u73fe\u5728"
        return f"{detection.label}{verb}{location}\u3002"

    @property
    def display_text(self) -> str:
        """Show the short answer and the original dated sentence only on a latest-sighting lookup."""
        if self.sighting is None:
            return self.answer_text
        return f"{self.spoken_text}\n{self.answer_text}"


@dataclass(frozen=True)
class HandoffResult:
    """Immutable result of handing a Mode 1 sighting off to Mode 2 ROI enhancement.

    Attributes:
        sighting: the ``Sighting`` whose bounding box was cropped and enhanced.
        clamped_box: final padded and frame-clamped ``(rx1, ry1, rx2, ry2)`` coordinates from ``crop_box``.
        cropped_bgr: un-enhanced BGR ``uint8`` ROI crop around the sighting box.
        enhanced_bgr: Mode 2 enhanced BGR ``uint8`` ROI image.
        preset: effective ``Preset`` used for enhancement.
        disclaimer: mandatory medication safety disclaimer string (``MEDICATION_DISCLAIMER``).
    """

    sighting: Sighting
    clamped_box: tuple[int, int, int, int]
    cropped_bgr: np.ndarray
    enhanced_bgr: np.ndarray
    preset: Preset
    disclaimer: str


@dataclass(frozen=True)
class Mode2Result:
    """Immutable result of enhancing an arbitrary BGR image in Mode 2 (with optional OCR).

    Attributes:
        enhanced_bgr: Mode 2 enhanced BGR ``uint8`` image matching input dimensions.
        preset: effective ``Preset`` applied to the image.
        ocr_text: disclaimer-formatted OCR text when ``run_ocr=True``, else ``None``.
        disclaimer: mandatory medication safety disclaimer string (``MEDICATION_DISCLAIMER``).
    """

    enhanced_bgr: np.ndarray
    preset: Preset
    ocr_text: str | None
    disclaimer: str


# ---------------------------------------------------------------------------------------------------------------
# Offline synthetic scene builders for DemoBackend.
# ---------------------------------------------------------------------------------------------------------------


def _load_bgr_fixture_or_fallback(fixture_path: Path) -> tuple[np.ndarray, bool]:
    """Load a committed BGR fixture via ``np.fromfile`` + ``cv2.imdecode``, or synthesize a fallback card.

    Args:
        fixture_path: candidate PNG file path on disk.

    Returns:
        Tuple ``(image_bgr, loaded_from_disk)`` where ``image_bgr`` is a valid contiguous BGR ``uint8``
        array of shape ``(H, W, 3)`` with ``H, W >= 8``.
    """
    # Attempt Unicode-safe disk decode when the committed fixture file is present.
    if fixture_path.is_file():
        try:
            raw_bytes: np.ndarray = np.fromfile(str(fixture_path), dtype=np.uint8)
            if raw_bytes.size > 0:
                decoded: np.ndarray | None = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
                if decoded is not None:
                    _validate_image(decoded)
                    return (np.ascontiguousarray(decoded), True)
        except (OSError, ValueError, cv2.error):
            # Fall through cleanly to the deterministic in-memory fallback scene.
            pass

    # Deterministic in-memory medicine-bag card fallback (480x640x3 BGR uint8).
    canvas: np.ndarray = np.full(
        (_DEMO_SCENE_HEIGHT, _DEMO_SCENE_WIDTH, 3),
        (232, 236, 240),
        dtype=np.uint8,
    )
    # Draw a light paper bag rectangle with high-contrast header bar and ASCII mock dosage lines.
    cv2.rectangle(canvas, (90, 70), (550, 410), (245, 245, 245), thickness=-1)
    cv2.rectangle(canvas, (90, 70), (550, 410), (70, 90, 120), thickness=3)
    cv2.rectangle(canvas, (90, 70), (550, 130), (150, 110, 40), thickness=-1)
    cv2.putText(canvas, "FINDSEE MEDICINE BAG DEMO", (125, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(canvas, "Take 1 tablet after meals (3x/day)", (125, 210), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (30, 30, 30), 2, cv2.LINE_AA)
    cv2.putText(canvas, "For reference only; ask pharmacist", (125, 275), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (50, 50, 50), 2, cv2.LINE_AA)
    return (np.ascontiguousarray(canvas), False)


def _compute_proportional_box(frame_h: int, frame_w: int) -> tuple[int, int, int, int]:
    """Compute a valid interior bounding box ``(x1, y1, x2, y2)`` intersecting ``[0, W) x [0, H)``.

    Args:
        frame_h: frame height in pixels (``>= 8``).
        frame_w: frame width in pixels (``>= 8``).

    Returns:
        Tuple ``(x1, y1, x2, y2)`` with ``0 <= x1 < x2 <= frame_w`` and ``0 <= y1 < y2 <= frame_h``.
    """
    # Place the box over the central 76% x 70% of the frame, clamping safely for tiny images.
    x1: int = max(0, int(round(frame_w * 0.12)))
    y1: int = max(0, int(round(frame_h * 0.15)))
    x2: int = min(frame_w, int(round(frame_w * 0.88)))
    y2: int = min(frame_h, int(round(frame_h * 0.85)))
    # Guarantee positive width and height even on minimal 8x8 frames.
    if x2 <= x1:
        x1, x2 = 0, frame_w
    if y2 <= y1:
        y1, y2 = 0, frame_h
    return (x1, y1, x2, y2)


def _render_glasses_scene() -> np.ndarray:
    """Synthesize a deterministic 480x640x3 BGR desk scene containing reading glasses.

    Returns:
        Contiguous BGR ``uint8`` array of shape ``(480, 640, 3)``.
    """
    # Warm wooden desk backdrop in BGR.
    scene: np.ndarray = np.full(
        (_DEMO_SCENE_HEIGHT, _DEMO_SCENE_WIDTH, 3),
        (165, 195, 220),
        dtype=np.uint8,
    )
    # Draw subtle notebook sheet under the glasses for realistic desk contrast.
    cv2.rectangle(scene, (120, 120), (500, 360), (242, 242, 240), thickness=-1)
    cv2.rectangle(scene, (120, 120), (500, 360), (190, 190, 190), thickness=2)
    # Draw left and right elliptical lenses, bridge, and temple arms inside box (160, 170, 420, 310).
    cv2.ellipse(scene, (230, 245), (52, 34), 0, 0, 360, (225, 235, 240), thickness=-1)
    cv2.ellipse(scene, (350, 245), (52, 34), 0, 0, 360, (225, 235, 240), thickness=-1)
    cv2.ellipse(scene, (230, 245), (52, 34), 0, 0, 360, (40, 45, 55), thickness=4)
    cv2.ellipse(scene, (350, 245), (52, 34), 0, 0, 360, (40, 45, 55), thickness=4)
    cv2.line(scene, (282, 240), (298, 240), (40, 45, 55), thickness=4)
    cv2.line(scene, (178, 235), (168, 195), (40, 45, 55), thickness=4)
    cv2.line(scene, (402, 235), (412, 195), (40, 45, 55), thickness=4)
    cv2.putText(scene, "DESK DEMO: GLASSES", (20, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (50, 50, 60), 2, cv2.LINE_AA)
    return np.ascontiguousarray(scene)


def _render_remote_scene() -> np.ndarray:
    """Synthesize a deterministic 480x640x3 BGR coffee-table scene containing a TV remote control.

    Returns:
        Contiguous BGR ``uint8`` array of shape ``(480, 640, 3)``.
    """
    # Cool neutral coffee-table surface in BGR.
    scene: np.ndarray = np.full(
        (_DEMO_SCENE_HEIGHT, _DEMO_SCENE_WIDTH, 3),
        (200, 205, 210),
        dtype=np.uint8,
    )
    # Draw matte dark remote body inside box (240, 140, 400, 380).
    cv2.rectangle(scene, (275, 155), (365, 365), (45, 45, 50), thickness=-1)
    cv2.rectangle(scene, (275, 155), (365, 365), (90, 90, 100), thickness=2)
    # Draw red power button at top-left of remote.
    cv2.circle(scene, (295, 180), 9, (50, 50, 220), thickness=-1)
    # Draw a 3x4 keypad grid of light-gray buttons.
    for row in range(4):
        for col in range(3):
            btn_x: int = 295 + col * 25
            btn_y: int = 215 + row * 28
            cv2.circle(scene, (btn_x, btn_y), 7, (195, 195, 200), thickness=-1)
    cv2.putText(scene, "TABLE DEMO: REMOTE", (20, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (50, 50, 60), 2, cv2.LINE_AA)
    return np.ascontiguousarray(scene)


# ---------------------------------------------------------------------------------------------------------------
# Offline deterministic DemoBackend.
# ---------------------------------------------------------------------------------------------------------------


class DemoBackend:
    """Deterministic offline Mode 1 + voice stub backend holding three pre-populated sightings.

    Provides the Part A / Part B contract methods (``parse_query``, ``last_seen``, ``describe_location``,
    ``transcribe_audio``) without requiring live cameras, VLM API keys, or Whisper weights.
    """

    # Explicit stub flag inspected by AppController and UI notices.
    is_stub: bool = True

    def __init__(self) -> None:
        """Initialize the three deterministic offline sightings and alias lookup table."""
        # Keep instance attribute aligned with class flag.
        self.is_stub: bool = True

        # Pre-sort ITEM_SYNONYMS by descending alias length so longer phrases match before substrings.
        self._sorted_aliases: tuple[tuple[str, str], ...] = tuple(
            sorted(ITEM_SYNONYMS.items(), key=lambda pair: (-len(pair[0]), pair[0]))
        )

        # Build sighting 1: medicine bag (fixture on disk if present, else synthetic in-memory card).
        med_bgr, med_from_disk = _load_bgr_fixture_or_fallback(_MEDICINE_FIXTURE_PATH)
        med_h: int = int(med_bgr.shape[0])
        med_w: int = int(med_bgr.shape[1])
        med_path: Path = (
            _MEDICINE_FIXTURE_PATH
            if med_from_disk
            else (REPO_ROOT / "data" / "runtime" / "snapshots" / "demo_medicine_bag.png")
        )
        med_sighting = Sighting(
            snapshot=Snapshot(
                path=med_path,
                taken_at=datetime(2026, 12, 1, 9, 0, 0, tzinfo=timezone.utc),
                location="\u5ba2\u5ef3\u9910\u684c",  # Living room dining table (zh-TW).
                camera_id="demo-cam-01",
            ),
            detection=Detection(
                label=_ITEM_MEDICINE_BAG,
                score=0.94,
                box=_compute_proportional_box(med_h, med_w),
            ),
        )

        # Build sighting 2: reading glasses on a synthetic 480x640 study desk scene.
        glasses_bgr: np.ndarray = _render_glasses_scene()
        glasses_sighting = Sighting(
            snapshot=Snapshot(
                path=REPO_ROOT / "data" / "runtime" / "snapshots" / "demo_reading_glasses.png",
                taken_at=datetime(2026, 12, 1, 8, 45, 0, tzinfo=timezone.utc),
                location="\u66f8\u623f\u66f8\u684c",  # Study desk (zh-TW).
                camera_id="demo-cam-02",
            ),
            detection=Detection(
                label=_ITEM_READING_GLASSES,
                score=0.91,
                box=(160, 170, 420, 310),
            ),
        )

        # Build sighting 3: remote control on a synthetic 480x640 living-room table scene.
        remote_bgr: np.ndarray = _render_remote_scene()
        remote_sighting = Sighting(
            snapshot=Snapshot(
                path=REPO_ROOT / "data" / "runtime" / "snapshots" / "demo_remote_control.png",
                taken_at=datetime(2026, 12, 1, 8, 30, 0, tzinfo=timezone.utc),
                location="\u5ba2\u5ef3\u6c99\u767c\u65c1\u8336\u51e0",  # Living room sofa side table (zh-TW).
                camera_id="demo-cam-01",
            ),
            detection=Detection(
                label=_ITEM_REMOTE_CONTROL,
                score=0.89,
                box=(240, 140, 400, 380),
            ),
        )

        # In-memory lookup table mapping canonical item name -> (Sighting, BGR frame).
        self._memory: dict[str, tuple[Sighting, np.ndarray]] = {
            _ITEM_MEDICINE_BAG: (med_sighting, med_bgr),
            _ITEM_READING_GLASSES: (glasses_sighting, glasses_bgr),
            _ITEM_REMOTE_CONTROL: (remote_sighting, remote_bgr),
        }

    def known_demo_items(self) -> tuple[str, ...]:
        """Return the ordered tuple of canonical zh-TW item names stored in demo memory."""
        return _DEMO_ITEMS

    def parse_query(self, text: str) -> Query:
        """Resolve a free-form zh-TW or English question string into a canonical ``Query``.

        Matches the longest alias in ``findsee.config.ITEM_SYNONYMS`` (case-insensitive for ASCII).

        Args:
            text: raw user question text.

        Returns:
            ``Query(item=<canonical or None>, raw_text=text)``.

        Raises:
            TypeError: ``text`` is not a ``str``.
        """
        # Reject non-string inputs cleanly as TypeError per LANES.md section 1.3.
        if not isinstance(text, str):
            raise TypeError(f"text must be a str; got {type(text).__name__}")

        # Lowercase copy for case-insensitive matching of ASCII aliases.
        lowered: str = text.lower()
        # Scan longest-first so multi-character phrases take precedence over short substrings.
        for alias, canonical in self._sorted_aliases:
            if alias.lower() in lowered:
                return Query(item=canonical, raw_text=text)
        # No known synonym matched: return Query with item=None.
        return Query(item=None, raw_text=text)

    def last_seen(self, item: str) -> tuple[Sighting, np.ndarray] | None:
        """Look up the latest sighting and a fresh BGR frame copy for a canonical item name.

        Args:
            item: canonical item name string.

        Returns:
            ``(sighting, frame_bgr.copy())`` if ``item`` is in demo memory, else ``None``.
        """
        # Guard against non-string keys and return a private copy of the stored frame.
        if not isinstance(item, str):
            return None
        entry = self._memory.get(item)
        if entry is None:
            return None
        sighting, frame_bgr = entry
        return (sighting, frame_bgr.copy())

    def describe_location(self, sighting: Sighting) -> str:
        """Format a zh-TW location summary for ``sighting`` including an offline-demo notice.

        Args:
            sighting: validated ``Sighting`` instance.

        Returns:
            Non-empty zh-TW sentence naming ``sighting.detection.label``, ``sighting.snapshot.location``,
            and an explicit offline-demo notice (the full-width bracketed tag at the start).

        Raises:
            ValueError: ``sighting`` is not a ``Sighting``.
        """
        # Validate sighting type strictly as ValueError per LANES.md section 1.3.
        if not isinstance(sighting, Sighting):
            raise ValueError(f"sighting must be a Sighting; got {type(sighting).__name__}")
        # Compose concise zh-TW answer containing label, location, and offline demo-stub notice.
        return (
            f"\u3010\u96e2\u7dda\u793a\u7bc4\u3011"
            f"\u6700\u5f8c\u770b\u5230\u300c{sighting.detection.label}\u300d"
            f"\u7684\u4f4d\u7f6e\u5728\u300c{sighting.snapshot.location}\u300d\u3002"
        )

    def transcribe_audio(self, audio_path: Path | str | None) -> Transcript:
        """Return an empty offline ``Transcript`` stub without running ASR models.

        Args:
            audio_path: optional audio file path (``Path``, ``str``, or ``None``).

        Returns:
            ``Transcript(text="", language="zh", audio_seconds=0.0, asr_seconds=0.0)``.

        Raises:
            TypeError: ``audio_path`` is neither ``None``, ``Path``, nor ``str``.
        """
        # Validate audio_path type strictly as TypeError per LANES.md section 1.3.
        if audio_path is not None and not isinstance(audio_path, (Path, str)):
            raise TypeError(f"audio_path must be Path, str, or None; got {type(audio_path).__name__}")
        return Transcript(text="", language="zh", audio_seconds=0.0, asr_seconds=0.0)

    def load_sample_mode2_image(self) -> np.ndarray:
        """Return a fresh BGR ``uint8`` copy of the medicine-bag sample image for Mode 2."""
        # Return a newly copied array so UI or pipeline callers cannot mutate demo memory.
        _, med_bgr = self._memory[_ITEM_MEDICINE_BAG]
        return med_bgr.copy()


# ---------------------------------------------------------------------------------------------------------------
# Unified UI-agnostic AppController.
# ---------------------------------------------------------------------------------------------------------------


class AppController:
    """Unified controller orchestrating Mode 1 queries, Mode 1 -> Mode 2 handoff, and Mode 2 enhancement.

    Delegates Mode 1 / voice calls to an injectable ``backend`` (defaulting to ``DemoBackend``) and
    routes Mode 2 image enhancement through ``findsee.mode2``.
    """

    def __init__(
        self,
        *,
        backend: object | None = None,
        ocr_fn: Callable[[np.ndarray], str] | None = None,
        ocr_device: str = "cpu",
    ) -> None:
        """Create an ``AppController`` with an optional backend and optional OCR callable.

        Args:
            backend: Mode 1/voice backend implementing ``parse_query``, ``last_seen``,
                ``describe_location``, ``transcribe_audio``, and ``is_stub``. Defaults to ``DemoBackend()``.
            ocr_fn: optional callable ``(image_bgr: np.ndarray) -> str`` used when ``run_ocr=True``.
                When ``None``, ``eval.ocr.read_text`` is imported lazily on first OCR call.
            ocr_device: device preference for the built-in OCR engine. Injected readers own their runtime.

        Raises:
            TypeError: ``ocr_fn`` is provided and is not callable.
        """
        # Validate injected OCR callable up front.
        if ocr_fn is not None and not callable(ocr_fn):
            raise TypeError(f"ocr_fn must be callable or None; got {type(ocr_fn).__name__}")
        # Default to the deterministic offline DemoBackend when no live backend is supplied.
        self._backend: object = DemoBackend() if backend is None else backend
        # Store optional injected OCR function (None triggers lazy eval.ocr.read_text import).
        self._ocr_fn: Callable[[np.ndarray], str] | None = ocr_fn
        self._ocr_device = ocr_device  # Keep Paddle imports and accelerator probing deferred until OCR.

    @property
    def backend(self) -> object:
        """Return the active Mode 1 / voice backend instance."""
        return self._backend

    @property
    def is_stub(self) -> bool:
        """Return ``True`` when the active backend is an offline demo/stub backend."""
        return bool(getattr(self._backend, "is_stub", False))

    def known_demo_items(self) -> tuple[str, ...]:
        """Return quick-query item labels exposed by the backend (or default demo items)."""
        # Use backend.known_demo_items() when available; fall back to standard demo tuple.
        if hasattr(self._backend, "known_demo_items"):
            return tuple(self._backend.known_demo_items())
        return _DEMO_ITEMS

    def prepare_mode2_ocr(self) -> None:
        """Use the time spent choosing a photo to prepare cached models, without touching a photo."""
        if self._ocr_fn is None:
            from eval.ocr import prepare_cached_ocr

            prepare_cached_ocr(self._ocr_device)

    def load_sample_mode2_image(self) -> np.ndarray:
        """Return a fresh BGR ``uint8`` sample image for Mode 2 quick testing."""
        # Use backend.load_sample_mode2_image() when available; fall back to a fresh DemoBackend sample.
        if hasattr(self._backend, "load_sample_mode2_image"):
            sample = self._backend.load_sample_mode2_image()
            _validate_image(sample)
            return np.ascontiguousarray(sample).copy()
        return DemoBackend().load_sample_mode2_image()

    def ask_mode1(
        self,
        question_text: str = "",
        *,
        audio_path: Path | str | None = None,
    ) -> Mode1Answer:
        """Answer a Mode 1 item-finding question from text or optional audio input.

        Args:
            question_text: free-form zh-TW or English question string (default ``""``).
            audio_path: optional audio file path transcribed when ``question_text`` is blank.

        Returns:
            Frozen ``Mode1Answer`` with parsed ``query``, optional ``sighting`` and BGR images,
            zh-TW ``answer_text``, and ``is_stub`` flag.

        Raises:
            TypeError: ``question_text`` is not a ``str``, or ``audio_path`` is not ``Path | str | None``.
        """
        # Validate question_text type strictly as TypeError per LANES.md section 1.3.
        if not isinstance(question_text, str):
            raise TypeError(f"question_text must be a str; got {type(question_text).__name__}")
        # Validate audio_path type up front even if question_text is non-empty.
        if audio_path is not None and not isinstance(audio_path, (Path, str)):
            raise TypeError(f"audio_path must be Path, str, or None; got {type(audio_path).__name__}")

        # Fall back to audio transcription only when text input is blank and audio_path is given.
        raw_text: str = question_text
        if not raw_text.strip() and audio_path is not None:
            transcript: Transcript = self._backend.transcribe_audio(audio_path)
            raw_text = transcript.text

        # Parse the user query into a canonical item name (or None).
        query: Query = self._backend.parse_query(raw_text)
        # Capture backend stub status for UI notices and result metadata.
        stub_flag: bool = bool(getattr(self._backend, "is_stub", False))
        # Prefix offline demo/stub notice when operating on a stub backend.
        # zh-TW tag in full-width brackets, so no separating space is needed (Gemini zh-TW review 5.3).
        stub_prefix: str = "\u3010\u96e2\u7dda\u793a\u7bc4\u3011" if stub_flag else ""

        # Case 1: no known item name was detected in the query.
        if query.item is None:
            fallback_unknown: str = (
                f"{stub_prefix}\u76ee\u524d\u7121\u6cd5\u8fa8\u8b58\u60a8\u8981\u627e\u7684\u7269\u54c1\uff0c"
                f"\u8acb\u8f38\u5165\u7269\u54c1\u540d\u7a31\uff08\u4f8b\u5982\uff1a"
                f"{_ITEM_MEDICINE_BAG}\u3001{_ITEM_READING_GLASSES}\u3001{_ITEM_REMOTE_CONTROL}\uff09\u3002"
            )
            return Mode1Answer(
                query=query,
                sighting=None,
                answer_text=fallback_unknown,
                annotated_bgr=None,
                source_bgr=None,
                is_stub=stub_flag,
            )

        # Case 2: item recognized, but no sighting exists in memory.
        found = self._backend.last_seen(query.item)
        if found is None:
            # Next step: upload a photo (local backend), or note that the offline demo has only its
            # built-in example items (it has no upload panel).
            next_step: str = (
                "\u96e2\u7dda\u793a\u7bc4\u53ea\u6709\u5167\u5efa\u7684\u7bc4\u4f8b\u7269\u54c1\u3002"
                if stub_flag else
                "\u8acb\u5148\u4e0a\u50b3\u6216\u62cd\u651d\u7167\u7247\u5f8c\u518d\u67e5\u8a62\u3002"
            )
            fallback_missing: str = (
                # Noun form of "record" (Gemini zh-TW review 5.2), then the backend-specific next step.
                f"{stub_prefix}\u76ee\u524d\u6c92\u6709\u300c{query.item}\u300d"
                f"\u7684\u6700\u8fd1\u7d00\u9304\uff0c{next_step}"
            )
            return Mode1Answer(
                query=query,
                sighting=None,
                answer_text=fallback_missing,
                annotated_bgr=None,
                source_bgr=None,
                is_stub=stub_flag,
            )

        # Case 3: sighting found -> copy source frame, draw sighting box, and describe location.
        sighting, frame_bgr = found
        return self.sighting_answer(query, sighting, frame_bgr)

    def sighting_answer(self, query: Query, sighting: Sighting, frame_bgr: np.ndarray) -> Mode1Answer:
        """Build the same boxed view and unmodified Mode 2 source for a new or historical result."""
        source_copy: np.ndarray = np.ascontiguousarray(frame_bgr).copy()
        annotated: np.ndarray = draw_sighting_box(source_copy, sighting.detection)
        answer_text: str = self._backend.describe_location(sighting)
        return Mode1Answer(
            query=query,
            sighting=sighting,
            answer_text=answer_text,
            annotated_bgr=annotated,
            source_bgr=source_copy,
            is_stub=bool(self._backend.is_stub),
        )

    def handoff_to_mode2(
        self,
        answer: Mode1Answer,
        preset_name: str = "cataract",
        *,
        zoom: float | None = None,
        clahe_clip: float | None = None,
        sharpen_amount: float | None = None,
        display: str | None = None,
        denoise: str | None = None,
        blue_gain: float | None = None,
        pad_ratio: float = 0.15,
        zoom_override: float | None = 1.0,
        output_size: tuple[int, int] | None = None,
    ) -> HandoffResult:
        """Crop and enhance the sighting ROI from a Mode 1 answer for Mode 2 display.

        Args:
            answer: ``Mode1Answer`` containing both a non-``None`` ``sighting`` and ``source_bgr``.
            preset_name: base Mode 2 preset name (default ``"cataract"``).
            zoom: optional magnification override (``float >= 1.0``).
            clahe_clip: optional CLAHE clip limit override (``float > 0``).
            sharpen_amount: optional unsharp-mask amount override (``float >= 0``).
            display: optional display mode override.
            denoise: optional denoiser override.
            blue_gain: optional blue-channel gain override (``float >= 1.0``).
            pad_ratio: fractional padding around the detection box passed to ``crop_box`` / ``enhance_roi``.
            zoom_override: magnification override applied during ``enhance_roi`` (default ``1.0`` so the
                already-cropped ROI is not double-cropped unless requested).
            output_size: optional target ``(out_w, out_h)`` resize dimensions for the enhanced ROI.

        Returns:
            Frozen ``HandoffResult`` with ``sighting``, ``clamped_box``, ``cropped_bgr``, ``enhanced_bgr``,
            effective ``preset``, and ``MEDICATION_DISCLAIMER``.

        Raises:
            ValueError: ``answer`` is not a ``Mode1Answer`` or lacks ``sighting`` / ``source_bgr``, or
                any preset/ROI parameter is invalid.
            KeyError: ``preset_name`` is unknown.
            TypeError: ``preset_name`` is neither ``Preset`` nor ``str``.
        """
        # Validate that we received a Mode1Answer carrying both a sighting and a source frame.
        if not isinstance(answer, Mode1Answer):
            raise ValueError(f"answer must be a Mode1Answer; got {type(answer).__name__}")
        if answer.sighting is None or answer.source_bgr is None:
            raise ValueError("answer must contain a valid sighting and source_bgr for Mode 2 handoff")

        # Build the effective Preset from preset_name and optional slider/dropdown overrides.
        preset: Preset = build_preset_from_args(
            preset_name,
            zoom=zoom,
            clahe_clip=clahe_clip,
            sharpen_amount=sharpen_amount,
            display=display,
            denoise=denoise,
            blue_gain=blue_gain,
        )

        # Crop the un-enhanced ROI and obtain the final frame-clamped source coordinates.
        cropped_bgr, clamped_box = crop_box(
            answer.source_bgr,
            answer.sighting.detection.box,
            pad_ratio=pad_ratio,
        )
        # Enhance the sighting ROI using Mode 2's ROI helper.
        enhanced_bgr, _ = enhance_roi(
            answer.source_bgr,
            answer.sighting.detection.box,
            preset,
            pad_ratio=pad_ratio,
            zoom_override=zoom_override,
            output_size=output_size,
        )
        return HandoffResult(
            sighting=answer.sighting,
            clamped_box=clamped_box,
            cropped_bgr=cropped_bgr,
            enhanced_bgr=enhanced_bgr,
            preset=preset,
            disclaimer=MEDICATION_DISCLAIMER,
        )

    def enhance_mode2(
        self,
        image_bgr: np.ndarray,
        preset_name: str = "cataract",
        *,
        zoom: float | None = None,
        clahe_clip: float | None = None,
        sharpen_amount: float | None = None,
        display: str | None = None,
        denoise: str | None = None,
        blue_gain: float | None = None,
        run_ocr: bool = False,
    ) -> Mode2Result:
        """Enhance a BGR image with Mode 2 and optionally run disclaimer-formatted OCR.

        Args:
            image_bgr: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
            preset_name: base Mode 2 preset name (default ``"cataract"``).
            zoom: optional magnification override (``float >= 1.0``).
            clahe_clip: optional CLAHE clip limit override (``float > 0``).
            sharpen_amount: optional unsharp-mask amount override (``float >= 0``).
            display: optional display mode override.
            denoise: optional denoiser override.
            blue_gain: optional blue-channel gain override (``float >= 1.0``).
            run_ocr: whether to read the original center crop at the preset zoom (``bool``, default ``False``).

        Returns:
            Frozen ``Mode2Result`` with ``enhanced_bgr``, effective ``preset``, ``ocr_text`` (formatted
            with ``MEDICATION_DISCLAIMER`` when ``run_ocr=True``, else ``None``), and ``disclaimer``.

        Raises:
            ValueError: ``image_bgr`` fails ``_validate_image`` or a preset override is invalid.
            TypeError: ``run_ocr`` is not a ``bool``, or ``preset_name`` is neither ``Preset`` nor ``str``.
            KeyError: ``preset_name`` is unknown.
        """
        # Validate input image and strict bool type for run_ocr before any processing.
        _validate_image(image_bgr)
        if not isinstance(run_ocr, bool):
            raise TypeError(f"run_ocr must be a bool; got {type(run_ocr).__name__}")

        # Build the effective Preset from preset_name and optional slider/dropdown overrides.
        preset: Preset = build_preset_from_args(
            preset_name,
            zoom=zoom,
            clahe_clip=clahe_clip,
            sharpen_amount=sharpen_amount,
            display=display,
            denoise=denoise,
            blue_gain=blue_gain,
        )

        # Run deterministic Mode 2 enhancement pipeline (never mutates image_bgr).
        enhanced_bgr: np.ndarray = enhance(image_bgr, preset)

        # Execute optional OCR lazily on the unmodified center crop matching preset.zoom (A-013),
        # keeping thin Zh-TW strokes uncorrupted by binary_dark/sharpen filters plus B-17 disclaimer.
        if run_ocr:
            ocr_crop_bgr: np.ndarray = _crop_center(image_bgr, preset.zoom)
            crop_h, crop_w = ocr_crop_bgr.shape[:2]
            if crop_h < MIN_SIDE or crop_w < MIN_SIDE:
                ocr_crop_bgr = cv2.resize(
                    ocr_crop_bgr,
                    (max(MIN_SIDE, crop_w), max(MIN_SIDE, crop_h)),
                    interpolation=cv2.INTER_CUBIC,
                )
            if self._ocr_fn is not None:
                raw_ocr: str = self._ocr_fn(ocr_crop_bgr)
            else:
                # Lazy import keeps controller startup and non-OCR paths free of paddleocr/eval.ocr.
                from eval.ocr import read_text
                from findsee.accelerator import prepare_ocr_runtime

                prepare_ocr_runtime()  # Initialize Windows DLLs before the first Paddle device probe.
                raw_ocr = read_text(ocr_crop_bgr, lang="chinese_cht", device=self._ocr_device)
            ocr_text: str | None = format_ocr_output(raw_ocr, include_disclaimer=True)
        else:
            ocr_text = None

        return Mode2Result(
            enhanced_bgr=enhanced_bgr,
            preset=preset,
            ocr_text=ocr_text,
            disclaimer=MEDICATION_DISCLAIMER,
        )


def create_demo_controller(
    *,
    ocr_fn: Callable[[np.ndarray], str] | None = None,
) -> AppController:
    """Create an ``AppController`` wired to the offline ``DemoBackend``.

    Args:
        ocr_fn: optional injected OCR callable ``(image_bgr: np.ndarray) -> str``.

    Returns:
        Configured ``AppController`` instance backed by ``DemoBackend()``.
    """
    return AppController(backend=DemoBackend(), ocr_fn=ocr_fn)

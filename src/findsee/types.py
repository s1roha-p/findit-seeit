"""Shared dataclasses of FindSee (``docs/project/ARCHITECTURE.md``, "Shared types").

This module defines the frozen, validated data containers shared across all four parts of FindSee:
- Mode 1 (Part A): ``Snapshot``, ``Detection``, ``Sighting``
- Voice (Part B): ``Transcript``, ``Query``
- Mode 2 (Part C): ``Preset``, ``DENOISE_METHODS``, ``DISPLAY_MODES``
- App integration (Part D): consumes all six dataclasses across Mode 1, voice, and Mode 2 boundaries.

The module depends only on the Python standard library so every part can import it cheaply without
pulling in OpenCV, NumPy, Gradio, or ML runtimes.
"""

from __future__ import annotations

import math  # math.isfinite: rejects NaN / inf in float fields
from dataclasses import dataclass  # frozen dataclass -> immutable, hashable value objects
from datetime import datetime  # timezone-aware UTC timestamps for Snapshot.taken_at
from pathlib import Path  # cross-platform filesystem paths for Snapshot.path

# Public symbols exported by ``findsee.types`` (exact frozen interface in LANES.md section 1.1).
__all__ = [
    "DENOISE_METHODS",
    "DISPLAY_MODES",
    "Detection",
    "Preset",
    "Query",
    "Sighting",
    "Snapshot",
    "Transcript",
]

# Allowed values of ``Preset.denoise``, in no particular order of preference:
# "none" = skip denoising, "median" = 3x3 median blur, "bilateral" = edge-preserving bilateral filter,
# "nlm" = OpenCV fast non-local means (colour). Tuple (immutable) so callers cannot mutate the allowed set.
DENOISE_METHODS: tuple[str, ...] = ("none", "median", "bilateral", "nlm")

# Allowed values of ``Preset.display``:
# "plain" = the enhanced BGR image, "binary_dark" = adaptive-threshold yellow (0, 255, 255) on black (0, 0, 0),
# "color_precomp" = the plain image with the blue channel multiplied by ``blue_gain``. Tuple for immutability.
DISPLAY_MODES: tuple[str, ...] = ("plain", "binary_dark", "color_precomp")


def _is_real_number(value: object) -> bool:
    """Return True when ``value`` is a finite int or float (``bool`` excluded).

    Args:
        value: any object taken from a ``Preset`` field.

    Returns:
        True for finite ``int`` / ``float`` values (including ``np.float64``); False for ``bool`` (a subclass of
        int that would silently mean 0 or 1), strings, None, NaN, +/- infinity, and huge Python ``int`` values
        that overflow IEEE-754 float conversion.
    """
    # bool is a subclass of int; reject it explicitly so Preset(zoom=True) is not read as zoom 1.
    if isinstance(value, bool):
        return False
    # isinstance(value, (int, float)) accepts Python int/float and np.float64 (which subclasses float);
    # np.float32 and NumPy integer scalars (np.int64, etc.) do not subclass Python int/float and are rejected.
    if not isinstance(value, (int, float)):
        return False
    # NaN compares False with every bound and inf is never a meaningful parameter, so both are invalid.
    try:
        return math.isfinite(value)
    except OverflowError:
        # Python ints larger than IEEE-754 float max (~1.8e308) raise OverflowError in math.isfinite.
        return False


@dataclass(frozen=True)
class Preset:
    """One named parameter set of the Mode 2 enhancement pipeline (``findsee.mode2.enhance``).

    The pipeline order (review H5) is: centre crop by ``zoom`` -> ``denoise`` -> CLAHE on the Lab L channel ->
    bicubic upscale back to the input size -> unsharp mask -> ``display`` mode.

    Attributes:
        name: preset key, non-empty ``str`` (e.g. ``"cataract"``).
        zoom: magnification, ``float >= 1.0``; the pipeline crops the centre ``1/zoom`` of each side and upscales
            it back to the input size. ``1.0`` skips both crop and upscale.
        denoise: one of ``DENOISE_METHODS``; the denoiser applied after the crop.
        clahe_clip: CLAHE clip limit, ``float > 0`` (OpenCV ``clipLimit``; higher = stronger local contrast).
        clahe_tile: CLAHE tile grid size, ``int >= 1``; the grid is ``clahe_tile x clahe_tile`` tiles.
        sharpen_amount: unsharp-mask amount, ``float >= 0``; ``0`` turns sharpening off.
        display: one of ``DISPLAY_MODES``; the final display mode.
        blue_gain: blue-channel gain, ``float >= 1.0``; used only when ``display == "color_precomp"``.

    Raises:
        ValueError: from ``__post_init__`` when any field has a wrong type or an out-of-range value; the message
            names the field and its allowed values.

    Equality and hashing are the dataclass defaults (field-wise; hashable because the dataclass is frozen).
    """

    # Preset key; must be a non-empty string.
    name: str
    # Magnification factor (unitless), >= 1.0.
    zoom: float
    # Denoiser name, one of DENOISE_METHODS.
    denoise: str
    # CLAHE clip limit (unitless contrast limit), > 0.
    clahe_clip: float
    # CLAHE grid size in tiles per side, integer >= 1.
    clahe_tile: int
    # Unsharp-mask amount (unitless weight of the detail layer), >= 0.
    sharpen_amount: float
    # Display mode name, one of DISPLAY_MODES.
    display: str
    # Multiplier for the blue (BGR channel 0) values, >= 1.0.
    blue_gain: float

    def __post_init__(self) -> None:
        """Validate every field; raise ``ValueError`` naming the field and the allowed values on the first error.

        Runs automatically after the generated ``__init__``. The dataclass is frozen, so values are only checked,
        never coerced or rewritten.
        """
        # name: a non-empty str (whitespace-only names are rejected as effectively empty).
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"Preset.name must be a non-empty str; got {self.name!r}")
        # zoom: finite real number >= 1.0 (zooming out is not supported).
        if not _is_real_number(self.zoom) or self.zoom < 1.0:
            raise ValueError(f"Preset.zoom must be a finite number >= 1.0; got {self.zoom!r}")
        # denoise: one of the fixed method names.
        if not isinstance(self.denoise, str) or self.denoise not in DENOISE_METHODS:
            raise ValueError(f"Preset.denoise must be one of {DENOISE_METHODS}; got {self.denoise!r}")
        # clahe_clip: finite real number strictly greater than 0.
        if not _is_real_number(self.clahe_clip) or self.clahe_clip <= 0:
            raise ValueError(f"Preset.clahe_clip must be a finite number > 0; got {self.clahe_clip!r}")
        # clahe_tile: an int (not bool, not float) >= 1, because OpenCV needs an integer tile grid.
        if isinstance(self.clahe_tile, bool) or not isinstance(self.clahe_tile, int) or self.clahe_tile < 1:
            raise ValueError(f"Preset.clahe_tile must be an int >= 1; got {self.clahe_tile!r}")
        # sharpen_amount: finite real number >= 0 (0 disables the unsharp mask).
        if not _is_real_number(self.sharpen_amount) or self.sharpen_amount < 0:
            raise ValueError(f"Preset.sharpen_amount must be a finite number >= 0; got {self.sharpen_amount!r}")
        # display: one of the fixed display-mode names.
        if not isinstance(self.display, str) or self.display not in DISPLAY_MODES:
            raise ValueError(f"Preset.display must be one of {DISPLAY_MODES}; got {self.display!r}")
        # blue_gain: finite real number >= 1.0 (a gain below 1 would darken blue, which is not the intent).
        if not _is_real_number(self.blue_gain) or self.blue_gain < 1.0:
            raise ValueError(f"Preset.blue_gain must be a finite number >= 1.0; got {self.blue_gain!r}")


@dataclass(frozen=True)
class Snapshot:
    """One periodic or on-demand camera snapshot recorded by Mode 1 (Part A).

    Attributes:
        path: filesystem path (``pathlib.Path``) to the saved snapshot image under ``data/runtime/snapshots/``.
        taken_at: timezone-aware ``datetime`` (typically UTC) when the frame was captured.
        location: non-empty human-readable room or scene label (e.g. ``"living_room"`` or zh-TW room name).
        camera_id: non-empty identifier of the camera source that produced the snapshot.

    Raises:
        ValueError: from ``__post_init__`` when any field has a wrong type, naive timestamp, or blank string.
    """

    # Filesystem path to the captured image; must be a pathlib.Path instance (not str or None).
    path: Path
    # Capture timestamp; must be a timezone-aware datetime (tzinfo and utcoffset both non-None).
    taken_at: datetime
    # Human-readable room/area label; must be a non-empty stripped string.
    location: str
    # Source camera identifier; must be a non-empty stripped string.
    camera_id: str

    def __post_init__(self) -> None:
        """Validate every ``Snapshot`` field without mutating the frozen instance.

        Raises:
            ValueError: when ``path`` is not a ``Path``, ``taken_at`` is not a timezone-aware ``datetime``,
                or ``location`` / ``camera_id`` is not a non-empty stripped ``str``.
        """
        # path: enforce pathlib.Path strictly so callers do not mix raw strings or None with Path objects.
        if not isinstance(self.path, Path):
            raise ValueError(f"Snapshot.path must be a pathlib.Path; got {self.path!r}")
        # taken_at: require a datetime instance whose tzinfo and utcoffset() are both defined (timezone-aware).
        if (
            not isinstance(self.taken_at, datetime)
            or self.taken_at.tzinfo is None
            or self.taken_at.utcoffset() is None
        ):
            raise ValueError(f"Snapshot.taken_at must be a timezone-aware datetime; got {self.taken_at!r}")
        # location: reject non-str and whitespace-only strings so downstream location answers are meaningful.
        if not isinstance(self.location, str) or not self.location.strip():
            raise ValueError(f"Snapshot.location must be a non-empty str; got {self.location!r}")
        # camera_id: reject non-str and whitespace-only strings so snapshots always trace back to a camera.
        if not isinstance(self.camera_id, str) or not self.camera_id.strip():
            raise ValueError(f"Snapshot.camera_id must be a non-empty str; got {self.camera_id!r}")


@dataclass(frozen=True)
class Detection:
    """One object detection produced on a Mode 1 snapshot frame.

    Attributes:
        label: non-empty item label string (typically a canonical entry in ``config.TARGET_ITEMS``).
        score: finite detection confidence in ``[0.0, 1.0]`` (unitless probability/confidence).
        box: 4-tuple of strict integers ``(x1, y1, x2, y2)`` in pixel coordinates with ``x1 < x2`` and ``y1 < y2``.

    Raises:
        ValueError: from ``__post_init__`` when ``label`` is blank, ``score`` is out of ``[0.0, 1.0]`` or
            non-finite/non-numeric, or ``box`` is not a valid 4-int bounding box with positive area.
    """

    # Detected item name; must be a non-empty stripped string.
    label: str
    # Confidence score in [0.0, 1.0]; finite int/float (bool rejected).
    score: float
    # Pixel bounding box (x1, y1, x2, y2) with strict int entries and x1 < x2, y1 < y2.
    box: tuple[int, int, int, int]

    def __post_init__(self) -> None:
        """Validate ``label``, ``score``, and ``box`` on the frozen ``Detection`` instance.

        Raises:
            ValueError: on any type, range, or geometry violation.
        """
        # label: must be a non-empty stripped str.
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError(f"Detection.label must be a non-empty str; got {self.label!r}")
        # score: finite real number within [0.0, 1.0] (bool, NaN, inf, and out-of-range values are rejected).
        if not _is_real_number(self.score) or not (0.0 <= self.score <= 1.0):
            raise ValueError(f"Detection.score must be a finite number in [0.0, 1.0]; got {self.score!r}")
        # box: must be a tuple of length 4 so Detection stays immutable and hashable.
        if not isinstance(self.box, tuple) or len(self.box) != 4:
            raise ValueError(f"Detection.box must be a 4-tuple of ints (x1, y1, x2, y2); got {self.box!r}")
        # Verify every coordinate is a strict int (explicitly excluding bool, which subclasses int).
        for coord in self.box:
            if isinstance(coord, bool) or not isinstance(coord, int):
                raise ValueError(
                    f"Detection.box entries must be strict ints (bool excluded); got {self.box!r}"
                )
        # Unpack pixel corners to check strictly positive width (x1 < x2) and height (y1 < y2).
        x1, y1, x2, y2 = self.box
        if not (x1 < x2 and y1 < y2):
            raise ValueError(f"Detection.box must satisfy x1 < x2 and y1 < y2; got {self.box!r}")


@dataclass(frozen=True)
class Sighting:
    """Pairing of a ``Snapshot`` and one ``Detection`` returned by Mode 1 ``last_seen``.

    Attributes:
        snapshot: validated ``Snapshot`` instance where the item was observed.
        detection: validated ``Detection`` instance locating the item inside ``snapshot``.

    Raises:
        ValueError: from ``__post_init__`` when either field is not an instance of its expected dataclass.
    """

    # Snapshot metadata and image path where the sighting occurred.
    snapshot: Snapshot
    # Bounding box, label, and score of the detected item in that snapshot.
    detection: Detection

    def __post_init__(self) -> None:
        """Validate that ``snapshot`` and ``detection`` are proper shared dataclass instances.

        Raises:
            ValueError: if ``snapshot`` is not a ``Snapshot`` or ``detection`` is not a ``Detection``.
        """
        # snapshot: must be a Snapshot instance (no duck-typed dicts or None).
        if not isinstance(self.snapshot, Snapshot):
            raise ValueError(f"Sighting.snapshot must be a Snapshot; got {self.snapshot!r}")
        # detection: must be a Detection instance (no duck-typed dicts or None).
        if not isinstance(self.detection, Detection):
            raise ValueError(f"Sighting.detection must be a Detection; got {self.detection!r}")


@dataclass(frozen=True)
class Transcript:
    """Speech recognition output produced by the voice ASR stage (Part B).

    Attributes:
        text: recognized text string (empty string ``""`` is valid for silence or no-speech clips).
        language: non-empty BCP-47 / Whisper language code (defaults to ``"zh"``).
        audio_seconds: duration of the input audio clip in seconds, finite number ``>= 0.0``.
        asr_seconds: wall-clock ASR inference time in seconds, finite number ``>= 0.0``.

    Raises:
        ValueError: from ``__post_init__`` when ``text`` is not a ``str``, ``language`` is blank, or either
            timing field is negative, non-finite, or non-numeric.
    """

    # Transcribed text; empty string is permitted to represent silence.
    text: str
    # Language code reported by or requested from ASR; must be a non-empty stripped string.
    language: str = "zh"
    # Input audio duration in seconds (>= 0.0, finite real number).
    audio_seconds: float = 0.0
    # ASR processing latency in seconds (>= 0.0, finite real number).
    asr_seconds: float = 0.0

    def __post_init__(self) -> None:
        """Validate ``text``, ``language``, ``audio_seconds``, and ``asr_seconds``.

        Raises:
            ValueError: when any field violates its type or non-negative finite range constraint.
        """
        # text: must be a str; empty string is explicitly allowed for silent recordings.
        if not isinstance(self.text, str):
            raise ValueError(f"Transcript.text must be a str; got {self.text!r}")
        # language: must be a non-empty stripped str (e.g. "zh", "zh-TW").
        if not isinstance(self.language, str) or not self.language.strip():
            raise ValueError(f"Transcript.language must be a non-empty str; got {self.language!r}")
        # audio_seconds: finite non-negative duration in seconds (bool, NaN, inf, and < 0 rejected).
        if not _is_real_number(self.audio_seconds) or self.audio_seconds < 0.0:
            raise ValueError(
                f"Transcript.audio_seconds must be a finite number >= 0.0; got {self.audio_seconds!r}"
            )
        # asr_seconds: finite non-negative inference time in seconds (bool, NaN, inf, and < 0 rejected).
        if not _is_real_number(self.asr_seconds) or self.asr_seconds < 0.0:
            raise ValueError(
                f"Transcript.asr_seconds must be a finite number >= 0.0; got {self.asr_seconds!r}"
            )


@dataclass(frozen=True)
class Query:
    """Parsed user intent extracted from a spoken or typed Mode 1 question (Part B).

    Attributes:
        item: canonical item name (non-empty stripped ``str``) if recognized, or ``None`` when no known item
            was matched in the user's utterance.
        raw_text: original user question text (``str``; empty string allowed).

    Raises:
        ValueError: from ``__post_init__`` when ``item`` is neither ``None`` nor a non-empty stripped ``str``,
            or when ``raw_text`` is not a ``str``.
    """

    # Matched canonical target item name, or None when no known item was identified.
    item: str | None
    # Original unmodified question text supplied by the user or ASR stage.
    raw_text: str

    def __post_init__(self) -> None:
        """Validate ``item`` and ``raw_text`` on the frozen ``Query`` instance.

        Raises:
            ValueError: if ``item`` is an invalid type/blank string or ``raw_text`` is not a ``str``.
        """
        # item: allow None (unknown item) or a non-empty stripped str; reject empty/whitespace strings and non-str.
        if self.item is not None and (not isinstance(self.item, str) or not self.item.strip()):
            raise ValueError(f"Query.item must be None or a non-empty str; got {self.item!r}")
        # raw_text: must be a str (empty string is allowed when the user submits blank input).
        if not isinstance(self.raw_text, str):
            raise ValueError(f"Query.raw_text must be a str; got {self.raw_text!r}")

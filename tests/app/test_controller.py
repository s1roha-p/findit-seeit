"""Exercise the Round 8 headless app controller through its public interface."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

import findsee.app as app
from findsee.app import controller
from findsee.app.controller import (
    AppController,
    DemoBackend,
    HandoffResult,
    Mode1Answer,
    Mode2Result,
    bgr_to_rgb,
    create_demo_controller,
    draw_sighting_box,
    rgb_to_bgr,
)
from findsee.config import TARGET_ITEMS
from findsee.mode2 import crop_box, enhance_roi
from findsee.mode2.presets import PRESETS
from findsee.mode2.safety import MEDICATION_DISCLAIMER, format_ocr_output
from findsee.types import Detection, Query, Sighting, Transcript

# Canonical demo items plus one recognized item outside demo memory.
MEDICINE_BAG = "\u85e5\u888b"
READING_GLASSES = "\u8001\u82b1\u773c\u93e1"
REMOTE = "\u9059\u63a7\u5668"
KEYS = "\u9470\u5319"
WALLET = "\u9322\u5305"
CUP = "\u676f\u5b50"

# Accept the stub notice in English or Traditional Chinese without pinning its wording.
STUB_NOTICES = ("demo", "stub", "\u793a\u7bc4", "\u5c55\u793a", "\u6f14\u793a", "\u6a21\u64ec", "\u96e2\u7dda")


@pytest.fixture
def frame() -> np.ndarray:
    """Create a 48x64 uint8 image with distinguishable channels in memory."""
    image = np.empty((48, 64, 3), dtype=np.uint8)
    # Give the first two channels independent gradients and the third a flat level.
    image[..., 0] = np.arange(64, dtype=np.uint8)
    image[..., 1] = np.arange(48, dtype=np.uint8)[:, None]
    image[..., 2] = 170
    return image


@pytest.fixture
def backend() -> DemoBackend:
    """Load the offline demo adapter with project-safe fixtures."""
    return DemoBackend()


def test_public_exports() -> None:
    """Expose the intended app and headless controller names."""
    assert app.__all__ == [
        "AppController", "DemoBackend", "HandoffResult", "Mode1Answer",
        "Mode2Result", "build_app", "create_demo_controller",
    ]
    assert controller.__all__ == [
        "AppController", "DemoBackend", "HandoffResult", "Mode1Answer", "Mode2Result",
        "bgr_to_rgb", "create_demo_controller", "draw_sighting_box", "rgb_to_bgr",
    ]
    # The package facade must expose the actual controller objects.
    for name in app.__all__:
        if name != "build_app":
            assert getattr(app, name) is getattr(controller, name)


@pytest.mark.parametrize("converter, inverse", [(rgb_to_bgr, bgr_to_rgb), (bgr_to_rgb, rgb_to_bgr)])
def test_channel_conversion_swaps_channels_and_copies(frame: np.ndarray, converter, inverse) -> None:
    """Round-trip a strided image through contiguous, independent copies."""
    # A strided view exercises the contiguity guarantee in both converters.
    source = frame[:, ::2]
    original = frame.copy()
    converted = converter(source)
    np.testing.assert_array_equal(converted, source[..., [2, 1, 0]])
    assert converted.flags.c_contiguous
    assert not np.shares_memory(converted, source)

    round_trip = inverse(converted)
    np.testing.assert_array_equal(round_trip, source)
    assert round_trip.flags.c_contiguous
    assert not np.shares_memory(round_trip, converted)
    np.testing.assert_array_equal(frame, original)


@pytest.mark.parametrize("converter", [rgb_to_bgr, bgr_to_rgb])
def test_channel_conversion_readonly_packed_frame(frame: np.ndarray, converter) -> None:
    """Verify direct conversion of packed, read-only RGB or BGR with an odd row width."""
    # Pack 63 pixels per row to exercise the final bytes outside aligned vector blocks.
    source = frame[:, :-1].copy()
    source.flags.writeable = False  # An uploaded buffer may forbid in-place edits.
    expected = source[..., ::-1].copy()  # Freeze the reference bytes before conversion.
    converted = converter(source)
    # Each output must be an independent, writable frame for downstream processing.
    np.testing.assert_array_equal(converted, expected)
    assert converted.flags.c_contiguous and converted.flags.writeable
    assert not np.shares_memory(converted, source)
    np.testing.assert_array_equal(source, expected[..., ::-1])


@pytest.mark.parametrize("converter", [rgb_to_bgr, bgr_to_rgb])
def test_channel_conversion_negative_stride_view_non_aliasing(frame: np.ndarray, converter) -> None:
    """Converting a negative-channel-stride view produces an independent contiguous copy."""
    original = frame.copy()
    strided_view = frame[:, :, ::-1]
    converted = converter(strided_view)
    np.testing.assert_array_equal(converted, original)
    assert converted.flags.c_contiguous
    assert not np.shares_memory(converted, frame)
    np.testing.assert_array_equal(frame, original)


@pytest.mark.parametrize("converter", [rgb_to_bgr, bgr_to_rgb])
@pytest.mark.parametrize(
    ("shape", "dtype"),
    [
        ((8, 8, 3), np.float32),
        ((8, 8), np.uint8),
        ((8, 8, 4), np.uint8),
        ((7, 8, 3), np.uint8),
        ((8, 7, 3), np.uint8),
    ],
)
def test_channel_conversion_rejects_invalid_images(converter, shape: tuple[int, ...], dtype) -> None:
    """Require three uint8 channels and at least eight pixels along each axis."""
    with pytest.raises(ValueError):
        converter(np.zeros(shape, dtype=dtype))


@pytest.mark.parametrize("box", [(12, 10, 42, 36), (-4, 12, 25, 35)])
def test_draw_sighting_box_clamps_and_copies(frame: np.ndarray, box: tuple[int, int, int, int]) -> None:
    """Paint in-frame pixels for an interior or partially off-frame detection."""
    original = frame.copy()
    rendered = draw_sighting_box(frame, Detection(MEDICINE_BAG, 0.80, box))
    assert rendered.shape == frame.shape
    assert rendered.dtype == np.uint8
    assert not np.shares_memory(rendered, frame)

    # Look inside the visible box without constraining the paint color or thickness.
    x1, y1, x2, y2 = box
    visible = np.s_[y1:y2 + 1, max(0, x1):x2 + 1]
    assert np.any(rendered[visible] != original[visible])
    np.testing.assert_array_equal(frame, original)


@pytest.mark.parametrize("box", [(64, 4, 70, 12), (-8, 4, 0, 12), (4, 48, 12, 55), (4, -8, 12, 0)])
def test_draw_sighting_box_rejects_no_intersection(frame: np.ndarray, box: tuple[int, int, int, int]) -> None:
    """Treat a half-open box ending or starting at an outer edge as out of frame."""
    with pytest.raises(ValueError):
        draw_sighting_box(frame, Detection(MEDICINE_BAG, 0.80, box))


def test_draw_sighting_box_rejects_wrong_input_types(frame: np.ndarray) -> None:
    """Require a Detection instance and the same image format as conversion."""
    with pytest.raises(ValueError):
        draw_sighting_box(frame, (1, 2, 12, 18))
    with pytest.raises(ValueError):
        draw_sighting_box(frame[..., 0], Detection(MEDICINE_BAG, 0.80, (1, 2, 12, 18)))


def test_demo_backend_catalogue(backend: DemoBackend) -> None:
    """Advertise all and only the three offline demo sightings in order."""
    assert backend.is_stub is True
    assert backend.known_demo_items() == (MEDICINE_BAG, READING_GLASSES, REMOTE)


@pytest.mark.parametrize("item", TARGET_ITEMS)
def test_demo_parse_canonical_items(backend: DemoBackend, item: str) -> None:
    """Recognize every canonical target, including items without demo memory."""
    question = f"  show {item}  "
    assert backend.parse_query(question) == Query(item, question)


@pytest.mark.parametrize(
    ("question", "item"),
    [
        ("\u773c\u93e1", READING_GLASSES),
        ("\u85e5", MEDICINE_BAG),
        ("\u85e5\u5305", MEDICINE_BAG),
        ("\u85e5\u55ae", MEDICINE_BAG),
        ("\u9059\u63a7", REMOTE),
        ("\u76ae\u593e", WALLET),
        ("\u6c34\u676f", CUP),
        ("find the remote", REMOTE),
        ("Where is the DRug BAg?", MEDICINE_BAG),
        ("key or ReAdInG gLaSsEs", READING_GLASSES),  # The longest matching alias wins.
        ("find a bicycle", None),
        ("", None),
    ],
)
def test_demo_parse_aliases_and_unknown_text(backend: DemoBackend, question: str, item: str | None) -> None:
    """Match local and mixed-case aliases while keeping the raw request intact."""
    assert backend.parse_query(question) == Query(item, question)


def test_demo_parse_rejects_non_text(backend: DemoBackend) -> None:
    """Require a string before attempting matching."""
    with pytest.raises(TypeError):
        backend.parse_query(None)


@pytest.mark.parametrize("item", [MEDICINE_BAG, READING_GLASSES, REMOTE])
def test_demo_last_seen_returns_usable_independent_frames(backend: DemoBackend, item: str) -> None:
    """Return valid sightings and isolate repeated calls from pixel edits."""
    sighting, first = backend.last_seen(item)
    assert isinstance(sighting, Sighting)
    assert sighting.detection.label == item
    assert sighting.snapshot.taken_at.utcoffset() is not None
    assert first.ndim == 3
    assert first.shape[2] == 3
    assert first.dtype == np.uint8

    # A valid demo detection must overlap its frame in both dimensions.
    height, width = first.shape[:2]
    x1, y1, x2, y2 = sighting.detection.box
    assert max(0, x1) < min(width, x2)
    assert max(0, y1) < min(height, y2)

    # Re-query after a write so an accidental shared backing array is observable.
    original = first.copy()
    first[0, 0] ^= np.uint8(255)
    repeated_sighting, second = backend.last_seen(item)
    assert repeated_sighting == sighting
    assert not np.shares_memory(first, second)
    np.testing.assert_array_equal(second, original)


def test_demo_describes_location_and_marks_stub(backend: DemoBackend) -> None:
    """Include the snapshot location, detection label and offline demo notice."""
    sighting, _ = backend.last_seen(MEDICINE_BAG)
    description = backend.describe_location(sighting)
    assert sighting.snapshot.location in description
    assert sighting.detection.label in description
    assert any(notice in description.casefold() for notice in STUB_NOTICES)
    with pytest.raises(ValueError):
        backend.describe_location(sighting.snapshot)


@pytest.mark.parametrize("audio_path", [None, Path("unused.wav"), "unused.wav"])
def test_demo_transcribe_is_offline(backend: DemoBackend, audio_path: Path | str | None) -> None:
    """Return silence without opening a supplied path."""
    assert backend.transcribe_audio(audio_path) == Transcript("", "zh", 0.0, 0.0)


def test_demo_transcribe_rejects_wrong_path_type(backend: DemoBackend) -> None:
    """Require a Path, string or no audio."""
    with pytest.raises(TypeError):
        backend.transcribe_audio(1)


def test_demo_mode2_sample_matches_medicine_frame_and_is_independent(backend: DemoBackend) -> None:
    """Serve the BGR medicine-bag sample through independent copies."""
    _, medicine_frame = backend.last_seen(MEDICINE_BAG)
    sample = backend.load_sample_mode2_image()
    np.testing.assert_array_equal(sample, medicine_frame)
    assert sample.dtype == np.uint8
    sample[0, 0] ^= np.uint8(255)
    next_sample = backend.load_sample_mode2_image()
    assert not np.shares_memory(sample, next_sample)
    np.testing.assert_array_equal(next_sample, medicine_frame)


def test_ask_mode1_returns_sighting_box_and_source_copies(backend: DemoBackend, frame: np.ndarray) -> None:
    """Keep the annotated display separate from both the raw answer and backend array."""
    sighting, _ = backend.last_seen(MEDICINE_BAG)
    # Substitute the box to make its location independent of the stored demo fixture.
    detection = replace(sighting.detection, box=(12, 10, 42, 36))
    sighting = replace(sighting, detection=detection)
    fake_backend = Mock(spec=DemoBackend)
    fake_backend.is_stub = False
    fake_backend.parse_query.return_value = Query(MEDICINE_BAG, "medicine")
    fake_backend.last_seen.return_value = (sighting, frame)
    fake_backend.describe_location.return_value = "Desk"

    original = frame.copy()
    answer = AppController(backend=fake_backend).ask_mode1("medicine")
    assert isinstance(answer, Mode1Answer)
    assert answer.query == Query(MEDICINE_BAG, "medicine")
    assert answer.sighting == sighting
    assert answer.answer_text == "Desk"
    assert answer.is_stub is False
    fake_backend.last_seen.assert_called_once_with(MEDICINE_BAG)
    fake_backend.describe_location.assert_called_once_with(sighting)
    np.testing.assert_array_equal(answer.source_bgr, original)
    np.testing.assert_array_equal(frame, original)
    assert answer.annotated_bgr.shape == frame.shape
    assert np.any(answer.annotated_bgr != original)
    assert not np.shares_memory(answer.source_bgr, frame)
    assert not np.shares_memory(answer.source_bgr, answer.annotated_bgr)


@pytest.mark.parametrize(("question", "item"), [("find a bicycle", None), ("keys", KEYS)])
def test_ask_mode1_handles_unknown_and_unseen_items(question: str, item: str | None) -> None:
    """Return a text-only fallback for unknown or recognized but unseen items."""
    fake_backend = Mock(spec=DemoBackend)
    fake_backend.is_stub = True
    fake_backend.parse_query.return_value = Query(item, question)
    fake_backend.last_seen.return_value = None

    answer = AppController(backend=fake_backend).ask_mode1(question)
    assert answer.query == Query(item, question)
    assert (answer.sighting, answer.annotated_bgr, answer.source_bgr) == (None, None, None)
    assert isinstance(answer.answer_text, str) and answer.answer_text.strip()
    assert answer.is_stub is True
    if item is None:
        fake_backend.last_seen.assert_not_called()
    else:
        fake_backend.last_seen.assert_called_once_with(item)
    fake_backend.describe_location.assert_not_called()


def test_demo_last_seen_returns_none_for_unseen_item(backend: DemoBackend) -> None:
    """Keep the recognized target list separate from the smaller demo memory."""
    assert backend.last_seen(KEYS) is None


@pytest.mark.parametrize(("question", "expected"), [(" \t ", MEDICINE_BAG), ("remote", REMOTE)])
def test_ask_mode1_audio_is_only_used_without_text(
    backend: DemoBackend, monkeypatch: pytest.MonkeyPatch, question: str, expected: str
) -> None:
    """Use supplied ASR text only when the typed question is blank."""
    audio_path = Path("unused.wav")
    transcribe = Mock(return_value=Transcript("drug bag"))
    monkeypatch.setattr(backend, "transcribe_audio", transcribe)
    answer = AppController(backend=backend).ask_mode1(question, audio_path=audio_path)
    assert answer.query.item == expected
    if question.strip():
        transcribe.assert_not_called()
        assert answer.query.raw_text == question
    else:
        transcribe.assert_called_once_with(audio_path)
        assert answer.query.raw_text == "drug bag"


def test_ask_mode1_rejects_non_text() -> None:
    """Report caller errors even when the default demo backend is used."""
    with pytest.raises(TypeError):
        AppController().ask_mode1(None)


def test_handoff_uses_source_pixels_and_configured_roi(frame: np.ndarray) -> None:
    """Apply the Mode 2 ROI helpers to the source image and selected preset."""
    demo = create_demo_controller()
    # Keep a real Mode 1 answer and substitute a known partially off-frame box.
    demo_answer = demo.ask_mode1("remote")
    detection = replace(demo_answer.sighting.detection, box=(-5, 8, 35, 38))
    sighting = replace(demo_answer.sighting, detection=detection)
    answer = replace(demo_answer, sighting=sighting, source_bgr=frame, annotated_bgr=np.zeros_like(frame))
    original = frame.copy()

    # A zero pad and non-square output reveal swapped bounds or resize dimensions.
    result = demo.handoff_to_mode2(answer, "amd", pad_ratio=0.0, zoom_override=1.0, output_size=(24, 16))
    assert isinstance(result, HandoffResult)
    assert result.sighting == sighting
    assert result.clamped_box == (0, 8, 35, 38)
    assert result.preset == PRESETS["amd"]
    assert result.disclaimer == MEDICATION_DISCLAIMER
    np.testing.assert_array_equal(result.cropped_bgr, original[8:38, :35])

    # Use the frozen Mode 2 API as the oracle for processing the selected ROI.
    expected, _ = enhance_roi(original, detection.box, PRESETS["amd"], pad_ratio=0.0,
                              zoom_override=1.0, output_size=(24, 16))
    np.testing.assert_array_equal(result.enhanced_bgr, expected)
    assert not np.shares_memory(result.cropped_bgr, frame)
    np.testing.assert_array_equal(frame, original)


def test_handoff_applies_default_pad_and_preset_overrides() -> None:
    """Match default ROI geometry and carry all six supplied preset overrides."""
    demo = create_demo_controller()
    answer = demo.ask_mode1("reading glasses")
    result = demo.handoff_to_mode2(
        answer, zoom=1.5, clahe_clip=2.5, sharpen_amount=0.25, display="plain", denoise="median", blue_gain=1.1
    )
    # Compute the default source rectangle independently of the app layer.
    expected_crop, expected_bounds = crop_box(answer.source_bgr, answer.sighting.detection.box, pad_ratio=0.15)
    np.testing.assert_array_equal(result.cropped_bgr, expected_crop)
    assert result.clamped_box == expected_bounds

    preset = result.preset
    assert (preset.zoom, preset.clahe_clip, preset.sharpen_amount) == (1.5, 2.5, 0.25)
    assert (preset.display, preset.denoise, preset.blue_gain) == ("plain", "median", 1.1)
    # The handoff defaults the effective ROI zoom to 1.0 even with a changed preset zoom.
    expected, _ = enhance_roi(answer.source_bgr, answer.sighting.detection.box, preset,
                              pad_ratio=0.15, zoom_override=1.0)
    np.testing.assert_array_equal(result.enhanced_bgr, expected)


def test_handoff_rejects_incomplete_answer() -> None:
    """Reject a missing answer, missing sighting or missing source image."""
    demo = create_demo_controller()
    with pytest.raises(ValueError):
        demo.handoff_to_mode2(None)
    with pytest.raises(ValueError):
        demo.handoff_to_mode2(demo.ask_mode1("find a bicycle"))
    with pytest.raises(ValueError):
        demo.handoff_to_mode2(replace(demo.ask_mode1("remote"), source_bgr=None))


@pytest.mark.parametrize("platform,present,loaded,preload", [
    ("win32", True, False, True), ("win32", False, False, False),
    ("win32", True, True, False), ("linux", True, False, False),
])
def test_first_ocr_runtime_order(monkeypatch, frame, platform, present, loaded, preload) -> None:
    """Simulate a first-use magnifier request with and without a preloaded Windows detector runtime."""
    from types import SimpleNamespace  # Keep platform and import state local to the accelerator helper.

    from eval import ocr
    from findsee import accelerator

    events = []  # The first native runtime loaded on Windows determines which shared DLLs resolve.
    modules = {"torch": object()} if loaded else {}
    monkeypatch.setattr(accelerator, "sys", SimpleNamespace(platform=platform, modules=modules))
    monkeypatch.setattr(accelerator, "find_spec", lambda name: object() if present else None)
    monkeypatch.setattr(accelerator, "import_module", events.append)

    def read(image, *, lang, device):
        """Stand in for the first Paddle device probe, without requiring weights or a GPU."""
        events.append("paddle")
        return "SAMPLE"

    monkeypatch.setattr(ocr, "read_text", read)
    demo = AppController(ocr_device="auto")
    demo.enhance_mode2(frame, run_ocr=False)
    assert not events  # Ordinary magnification does not need either model.
    demo.enhance_mode2(frame, run_ocr=True)
    assert events == (["torch", "paddle"] if preload else ["paddle"])


def test_prepare_only_builtin_reader(monkeypatch) -> None:
    """Preparing the local reader never sends pixels or triggers a custom OCR callback."""
    from eval import ocr

    prepare = Mock()
    custom = Mock()
    monkeypatch.setattr(ocr, "prepare_cached_ocr", prepare)
    AppController(ocr_fn=custom).prepare_mode2_ocr()
    custom.assert_not_called()
    prepare.assert_not_called()
    AppController(ocr_device="auto").prepare_mode2_ocr()
    prepare.assert_called_once_with("auto")


def test_enhance_mode2_skips_ocr_and_preserves_source(frame: np.ndarray) -> None:
    """Return a Mode 2 image and disclaimer with no OCR call when disabled."""
    ocr = Mock()
    demo = create_demo_controller(ocr_fn=ocr)
    original = frame.copy()
    result = demo.enhance_mode2(frame, run_ocr=False)
    assert isinstance(result, Mode2Result)
    assert result.ocr_text is None
    assert result.disclaimer == MEDICATION_DISCLAIMER
    assert result.preset == PRESETS["cataract"]
    assert result.enhanced_bgr.shape == frame.shape
    assert result.enhanced_bgr.dtype == np.uint8
    assert not np.shares_memory(result.enhanced_bgr, frame)
    ocr.assert_not_called()
    np.testing.assert_array_equal(frame, original)


@pytest.mark.parametrize("raw_ocr", ["  SAMPLE  ", "  ", f"SAMPLE\n{MEDICATION_DISCLAIMER}"])
def test_enhance_mode2_formats_ocr_on_raw_center_crop(frame: np.ndarray, raw_ocr: str) -> None:
    """Pass unmodified zoom center crop (never enhanced pixels) to OCR and attach disclaimer (A-013)."""
    from findsee.mode2.pipeline import _crop_center

    ocr = Mock(return_value=raw_ocr)
    demo = create_demo_controller(ocr_fn=ocr)
    original = frame.copy()
    result = demo.enhance_mode2(frame, "amd", zoom=1.5, display="plain", run_ocr=True)
    assert result.preset.zoom == 1.5
    assert result.preset.display == "plain"
    assert result.disclaimer == MEDICATION_DISCLAIMER
    assert result.ocr_text == format_ocr_output(raw_ocr, include_disclaimer=True)
    assert result.ocr_text.count(MEDICATION_DISCLAIMER) == 1
    assert ocr.call_count == 1
    np.testing.assert_array_equal(ocr.call_args.args[0], _crop_center(frame, 1.5))
    np.testing.assert_array_equal(frame, original)


def test_enhance_mode2_binary_dark_zoom3_and_tiny_frame_ocr(frame: np.ndarray) -> None:
    """AMD binary_dark zoom=3.0 passes raw un-inverted center crop; tiny 8x8 frames upscale to >= 8."""
    from findsee.mode2.pipeline import MIN_SIDE, _crop_center

    ocr = Mock(return_value="RX-OK")
    demo = create_demo_controller(ocr_fn=ocr)
    res_amd = demo.enhance_mode2(frame, "amd", run_ocr=True)
    expected_crop = _crop_center(frame, 3.0)
    passed_crop = ocr.call_args.args[0]
    np.testing.assert_array_equal(passed_crop, expected_crop)
    assert not np.array_equal(passed_crop, res_amd.enhanced_bgr)

    tiny = np.full((8, 8, 3), 128, dtype=np.uint8)
    ocr.reset_mock()
    demo.enhance_mode2(tiny, "amd", run_ocr=True)
    tiny_passed = ocr.call_args.args[0]
    assert tiny_passed.shape[0] >= MIN_SIDE and tiny_passed.shape[1] >= MIN_SIDE


def test_enhance_mode2_rejects_invalid_inputs(frame: np.ndarray) -> None:
    """Reject unsuitable callbacks, OCR flags, images and preset overrides."""
    with pytest.raises(TypeError):
        create_demo_controller(ocr_fn="not a callable")
    demo = create_demo_controller()
    with pytest.raises(TypeError):
        demo.enhance_mode2(frame, run_ocr=1)
    with pytest.raises(ValueError):
        demo.enhance_mode2(frame[..., 0])
    with pytest.raises(ValueError):
        demo.enhance_mode2(frame, zoom=0.5)


def test_controller_results_are_frozen(frame: np.ndarray) -> None:
    """Protect result fields while the arrays remain available to callers."""
    demo = create_demo_controller()
    answer = demo.ask_mode1("remote")
    records = (
        (answer, "query"),
        (demo.handoff_to_mode2(answer), "preset"),
        (demo.enhance_mode2(frame), "ocr_text"),
    )
    for record, field in records:
        with pytest.raises(FrozenInstanceError):
            setattr(record, field, getattr(record, field))

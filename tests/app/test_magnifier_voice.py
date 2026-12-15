"""Mode 2 voice controls use a private listener that never reads OCR or medicine text aloud."""

from types import SimpleNamespace  # Provide just the fields used at the controller boundary.
from unittest.mock import Mock  # Keep tests independent of optional audio engines and local model files.

import gradio as gr
import numpy as np
import pytest

from findsee.app.controller import AppController
from findsee.app.main import build_app
from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore
from findsee.voice.backend import VoiceBackend
from findsee.voice.mode2_commands import HELP, SLIDERS


@pytest.fixture
def voice_ui(tmp_path, monkeypatch):
    """Build a real voice-enabled UI with deterministic, isolated ASR and TTS substitutes."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "cache"))
    backend = VoiceBackend(MemoryStore())
    backend.transcribe_command = Mock(return_value=SimpleNamespace(text=""))
    backend.synthesize_audio = Mock(return_value=(16000, np.zeros(16, dtype=np.int16)))
    controller = AppController(backend=backend)
    demo = build_app(controller=controller)
    event, = [entry for entry in demo.fns.values() if getattr(entry.fn, "__name__", "") == "_on_magnifier_command"]
    return controller, event


def _ask(ui, text, source=None, zoom=2.0):
    """Run the bound command from a cataract profile with an optional manual zoom override."""
    controller, event = ui
    controller.backend.transcribe_command.return_value.text = text
    return event.fn("stub.wav", source, "cataract", zoom, 3.0, 1.0, "color_precomp", "bilateral", 1.3)


def test_private_control_layout_and_ranges(voice_ui):
    """Command audio sits with the preset. Every voice step agrees with the actual slider."""
    _, event = voice_ui
    assert event.api_visibility == "private"
    audio, source, preset, zoom, contrast, sharpen, display, denoise, gain = event.inputs
    assert isinstance(audio, gr.Audio) and audio.sources == ["microphone", "upload"]
    assert isinstance(source, gr.Image) and isinstance(preset, gr.Radio)
    assert all(not isinstance(widget, gr.Textbox) for widget in event.inputs)  # No OCR text input.
    parent = audio.parent
    while parent is not None and parent.elem_id != "mode2-preset-column":
        parent = parent.parent
    assert parent is not None and parent.min_width
    for slider, field in zip((zoom, contrast, sharpen, gain), ("zoom", "clahe_clip", "sharpen_amount", "blue_gain")):
        assert (slider.minimum, slider.maximum, slider.step) == SLIDERS[field][:3]


def test_voice_off_for_demo_and_text_only(tmp_path, monkeypatch):
    """Neither the offline demo nor the local text-only backend exposes command recordings."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    for controller in (AppController(), AppController(backend=LocalBackend(MemoryStore()))):
        demo = build_app(controller=controller)
        assert not any(getattr(block, "elem_id", None) == "mode2-command" for block in demo.blocks.values())


def test_settings_and_tts_failure(voice_ui):
    """Operate on the actual slider value, restore preset defaults and retain changes if TTS fails."""
    controller, event = voice_ui
    status, player, audio, source, preset, zoom, contrast, sharpen, display, denoise, gain = event.outputs[:11]
    updates = _ask(voice_ui, "\u653e\u5927\u4e00\u9ede", zoom=3.5)
    assert updates[zoom] == 3.75 and "3.75" in updates[status]
    assert source not in updates and updates[audio] is None
    controller.backend.synthesize_audio.side_effect = RuntimeError("private")
    updates = _ask(voice_ui, "\u9ec3\u6591\u90e8\u75c5\u8b8a")
    assert [updates[key] for key in (preset, zoom, contrast, sharpen, display, denoise, gain)] == [
        "amd", 3.0, 2.0, 1.5, "binary_dark", "median", 1.0,
    ]
    assert updates[player] is None and "\u7121\u6cd5\u64ad\u653e" in updates[status] and "private" not in updates[status]


def test_no_medication_or_ocr_readout(voice_ui):
    """Never speak a transcript, OCR result or medicine text, even if returned unexpectedly."""
    controller, event = voice_ui
    status, player = event.outputs[:2]
    enhanced, ocr, result_status = event.outputs[-3:]
    secret_text = "XYZ-medicine"  # Synthetic sentinel must never enter TTS or the OCR box.
    image = np.zeros((24, 24, 3), dtype=np.uint8)  # RGB input, also safe as a BGR test result.
    controller.enhance_mode2 = Mock(return_value=SimpleNamespace(
        enhanced_bgr=image, ocr_text=secret_text, preset=SimpleNamespace(name="custom"),
    ))
    updates = _ask(voice_ui, "\u5ff5\u51fa" + secret_text)
    assert updates[status] == HELP and len(updates) == 2
    controller.enhance_mode2.assert_not_called()
    controller.backend.synthesize_audio.assert_called_once_with(HELP)
    missing = _ask(voice_ui, "\u770b\u6e05\u695a")
    assert missing[enhanced] is None and "\u8acb\u5148" in missing[status]
    sample = _ask(voice_ui, "\u8f09\u5165\u793a\u7bc4\u85e5\u888b")
    assert sample[event.inputs[1]].size and sample[enhanced] is None and sample[ocr] == ""
    updates = _ask(voice_ui, "\u589e\u5f37\u5f71\u50cf", image)
    assert controller.enhance_mode2.call_args.kwargs["run_ocr"] is False
    assert updates[enhanced].shape == image.shape and updates[ocr] == ""
    assert updates[status] == "\u5df2\u589e\u5f37\u5f71\u50cf\u3002" and updates[player] is not None
    assert secret_text not in str(controller.backend.synthesize_audio.call_args_list)
    controller.backend.transcribe_command.side_effect = RuntimeError(secret_text)
    failed = _ask(voice_ui, "\u589e\u5f37\u5f71\u50cf", image)
    assert "\u7121\u6cd5\u8fa8\u8b58" in failed[status] and secret_text not in failed[status]
    assert secret_text not in str(controller.backend.synthesize_audio.call_args_list)

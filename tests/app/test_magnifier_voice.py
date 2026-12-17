"""Voice commands never read OCR. The separate result reader uses only installed browser voices."""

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
    _, event = ui
    return event.fn(text, source, "cataract", zoom, 3.0, 1.0, "color_precomp", "bilateral", 1.3)


def test_private_control_layout_and_ranges(voice_ui):
    """Command review is independent of the preset dock. Every voice step matches the actual slider."""
    _, event = voice_ui
    assert event.api_visibility == "private"
    text, source, preset, zoom, contrast, sharpen, display, denoise, gain = event.inputs
    assert isinstance(text, gr.Textbox) and text.interactive and text.elem_id == "command-text"
    assert isinstance(source, gr.Image) and isinstance(preset, gr.Radio)
    assert all(not isinstance(widget, gr.Textbox) for widget in event.inputs[1:])  # No OCR text input.
    parent = text.parent
    while parent is not None and parent.elem_id != "read-voice":
        parent = parent.parent
    assert isinstance(parent, gr.Column) and parent.min_width  # A single visible recorder, no accordion.
    assert parent.parent.elem_id == "read-workspace"
    assert len(event.targets) == 1 and event.targets[0][1] == "click"  # IME Enter cannot execute.
    for slider, field in zip((zoom, contrast, sharpen, gain), ("zoom", "clahe_clip", "sharpen_amount", "blue_gain")):
        assert (slider.minimum, slider.maximum, slider.step) == SLIDERS[field][:3]


def test_voice_off_for_demo_and_text_only(tmp_path, monkeypatch):
    """Neither the offline demo nor the local text-only backend exposes command recordings."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    for controller in (AppController(), AppController(backend=LocalBackend(MemoryStore()))):
        demo = build_app(controller=controller)
        assert not any(getattr(block, "elem_id", None) == "mode2-command" for block in demo.blocks.values())
        assert not any(getattr(block, "elem_id", None) == "ocr-reader" for block in demo.blocks.values())


def test_ocr_reader_is_local_and_separate_from_commands(voice_ui):
    """A trusted read or replay can use the installed voice without creating server audio."""
    from findsee.mode2.safety import MEDICATION_DISCLAIMER

    controller, _ = voice_ui
    demo = build_app(controller=controller)
    reader, = [b for b in demo.blocks.values() if getattr(b, "elem_id", None) == "ocr-reader"]
    script = reader.js_on_load
    assert 'aria-controls="read-text"' in reader.html_template and 'aria-pressed="false"' in reader.html_template
    assert 'button.addEventListener("click"' in script and "if (!event.isTrusted)" in script
    assert "localService === true" in script and "utterance.voice = voice" in script
    assert MEDICATION_DISCLAIMER in script and "SpeechSynthesisUtterance(notice +" in script
    assert "speech.cancel()" in script and "visibilitychange" in script and "field.value.trim() !== visible" in script
    assert not any(token in script for token in ("fetch(", "localStorage", "console."))
    assert 'event.isTrusted && event.target.closest("#read-ocr-button")' in script
    assert 'const play = requested && autoplay?.checked && !document.hidden' in script
    assert 'panel.addEventListener("findsee-ocr-ready"' in script
    assert not any(reader in f.inputs or reader in f.outputs for f in demo.fns.values())
    controller.backend.synthesize_audio.assert_not_called()


def test_settings_and_tts_failure(voice_ui):
    """Operate on the actual slider value, restore preset defaults and retain changes if TTS fails."""
    controller, event = voice_ui
    status, player, source, preset, zoom, contrast, sharpen, display, denoise, gain = event.outputs[:10]
    updates = _ask(voice_ui, "\u653e\u5927\u4e00\u9ede", zoom=3.5)
    assert updates[zoom] == 3.75 and "3.75" in updates[status]
    assert source not in updates and player.autoplay is False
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
    controller.backend.transcribe_command.assert_not_called()  # Execution uses confirmed text only.


def test_prepare_command_does_not_execute_or_read_text(voice_ui):
    """Audio only fills the command field. The shared autoplay switch governs a private confirmation player."""
    controller, _ = voice_ui
    demo = build_app(controller=controller)
    prepare, = [event for event in demo.fns.values() if getattr(event.fn, "__name__", "") == "_on_command_input"]
    audio, = prepare.inputs
    assert isinstance(audio, gr.Audio) and audio.sources == ["microphone", "upload"]
    assert prepare.api_visibility == "private" and prepare.outputs[0].elem_id == "command-text"
    # Recognition opens only the local review. Cancelling has no server listener or speech side effect.
    controls = {block.elem_id: block for block in demo.blocks.values() if getattr(block, "elem_id", None)}
    prompt = controls["command-prompt"]
    assert 'id="command-review"' in prompt.html_template and "review.showModal()" in prompt.js_on_load
    assert 'cancel.addEventListener("click", () => review.close())' in prompt.js_on_load
    assert all((controls["command-cancel"]._id, "click") not in event.targets for event in demo.fns.values())
    execute, = [event for event in demo.fns.values() if getattr(event.fn, "__name__", "") == "_on_magnifier_command"]
    assert execute.targets == [(controls["command-run"]._id, "click")]
    assert execute.inputs[0] is controls["command-text"] and 'querySelector("#command-review")' in execute.js
    controller.backend.transcribe_command.return_value.text = "\u653e\u5927\u4e09\u500d"
    assert prepare.fn("synthetic.wav") == ("\u653e\u5927\u4e09\u500d", None, "", None)
    controller.backend.transcribe_command.side_effect = RuntimeError("private")
    failed = prepare.fn("broken.wav")
    assert failed[:2] == ("", None) and "\u8a9e\u97f3\u8fa8\u8b58\u5931\u6557" in failed[2] and "private" not in failed[2]
    controller.backend.synthesize_audio.assert_not_called()
    player, = [event for event in demo.fns.values() if event.js and "data-command-play" in event.js]
    assert player.inputs == [prepare.outputs[-1]] and not player.outputs and player.api_visibility == "private"
    assert "#auto-answer" in player.js and "new Audio(" in player.js

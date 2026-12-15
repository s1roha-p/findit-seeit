"""Test spoken magnifier actions, slider limits and the no-medicine-readout boundary."""

from dataclasses import replace  # Construct edge settings independently of the command parser.
from types import SimpleNamespace  # Minimal duration metadata for the mocked Whisper segments.
from unittest.mock import Mock  # Capture both recognition prompts without live speech or model files.

import pytest

from findsee.mode2.presets import get_preset
from findsee.voice import asr
from findsee.voice.mode2_commands import HELP, Command, apply_command, parse_command


@pytest.mark.parametrize("text,action,value", [
    ("\u8acb\u5207\u63db\u6210\u767d\u5167\u969c\u6a21\u5f0f\u3002", "preset", "cataract"), ("\u9ec3\u6591\u90e8\u75c5\u8b8a", "preset", "amd"),
    ("\uff21 \uff2d \uff24", "preset", "amd"), ("\u653e\u5927\u4e00\u9ede", "zoom", 1), ("\u7e2e\u5c0f", "zoom", -1),
    ("\u653e\u5927\u4e09\u500d", "factor", 3), ("\u653e\u5927\u5169\u9ede\u4e94\u500d", "factor", 2.5), ("\u653e\u5927\uff12.\uff15\u500d", "factor", 2.5),
    ("\u5c0d\u6bd4\u9ad8\u4e00\u9ede", "clahe_clip", 1), ("\u964d\u4f4e\u5c0d\u6bd4\u5ea6", "clahe_clip", -1),
    ("\u92b3\u5229\u5ea6\u5f37\u4e00\u9ede", "sharpen_amount", 1), ("\u964d\u4f4e\u92b3\u5229\u5ea6", "sharpen_amount", -1),
    ("\u9ad8\u5c0d\u6bd4", "display", "binary_dark"), ("\u9ed1\u5e95\u9ec3\u5b57", "display", "binary_dark"),
    ("\u4e00\u822c\u6a21\u5f0f", "display", "plain"), ("\u6e1b\u9ec3\u88dc\u511f", "display", "color_precomp"),
    ("\u6e1b\u9ec3\u88dc\u511f\u9ad8\u4e00\u9ede", "blue_gain", 1), ("\u6e1b\u9ec3\u88dc\u511f\u4f4e\u4e00\u9ede", "blue_gain", -1),
    ("\u95dc\u9589\u53bb\u96dc\u8a0a", "denoise", "none"), ("\u53bb\u9846\u7c92\u96dc\u9ede", "denoise", "median"),
    ("\u67d4\u5316\u4e26\u4fdd\u7559\u5b57\u908a", "denoise", "bilateral"), ("\u7d30\u7dfb\u53bb\u96dc\u8a0a", "denoise", "nlm"),
    ("\u518d\u5165\u793a\u7bc4\u85e5\u888b", "sample", ""),  # Dev row 21, exact ASR homophone only.
    ("\u8f09\u5165\u793a\u7bc4\u85e5\u888b", "sample", ""), ("\u770b\u6e05\u695a", "enhance", ""), ("\u589e\u5f37\u5f71\u50cf", "enhance", ""),
])
def test_vocabulary(text, action, value):
    """Check exact internal actions independently of the feedback wording."""
    command = parse_command(text)
    assert command == Command(action, value)
    before = get_preset("cataract")
    after, speech = apply_command(command, before)
    if action in ("sample", "enhance"):
        assert after == before and not speech  # Only the UI knows whether the image operation worked.
    elif action == "preset":
        assert after == get_preset(value) and speech
    elif action in ("display", "denoise"):
        assert getattr(after, action) == value and speech


@pytest.mark.parametrize("field,low,high,step", [
    ("zoom", 1, 4, 0.25), ("clahe_clip", 0.5, 8, 0.5),
    ("sharpen_amount", 0, 3, 0.25), ("blue_gain", 1, 2.5, 0.1),
])
def test_slider_edges(field, low, high, step):
    """A notch follows the GUI and repeated adjustments never go past either endpoint."""
    for start, delta, end in [(low, -1, low), (high, 1, high), (low, 1, low + step), (high, -1, high - step)]:
        before = replace(get_preset("amd"), **{field: start})
        after, speech = apply_command(Command(field, delta), before)
        assert getattr(after, field) == pytest.approx(end)
        assert f"{end:g}" in speech
        if field == "blue_gain":
            assert after.display == "color_precomp"  # Otherwise the gain would be ignored.


def test_magnifier_prompt_is_separate(tmp_path, monkeypatch):
    """Mode 2 reuses the local model but leaves Mode 1's original item prompt unchanged."""
    audio = tmp_path / "sample.wav"
    audio.touch()  # Recognition is mocked, so no voice data is needed.
    model = Mock()
    model.transcribe.return_value = ([], SimpleNamespace(duration=1.0))
    monkeypatch.setattr(asr, "_load_model", lambda path: model)
    asr.transcribe(audio, magnifier=True)
    asr.transcribe(audio)
    command, lookup = model.transcribe.call_args_list
    assert "\u653e\u5927" in command.kwargs["initial_prompt"]
    assert lookup.kwargs["initial_prompt"] == asr._PROMPT
    assert command.kwargs["initial_prompt"] != lookup.kwargs["initial_prompt"]


def test_absolute_zoom_and_preset_reset():
    """Clamp, quantize and report the effective zoom. Presets replace all manual overrides."""
    for requested, expected in [(0, 1), (2.3, 2.25), (9, 4)]:
        updated, speech = apply_command(Command("factor", requested), get_preset("amd"))
        assert updated.zoom == expected and f"{expected:g}" in speech
        reset, _ = apply_command(Command("preset", "cataract"), updated)
        assert reset == get_preset("cataract")


@pytest.mark.parametrize("text", ["", "\u4e0d\u8981\u653e\u5927", "\u653e\u5927\u518d\u7e2e\u5c0f", "\u5ff5\u51fa\u85e5\u888b", "\u8fa8\u8b58\u6587\u5b57", "OCR", "\u85e5\u540dXYZ\u6bcf\u5929\u4e09\u6b21\u653e\u5927"])
def test_never_read_medicine_or_ocr_aloud(text):
    """Reject unsafe and mixed commands. No transcript or OCR text can be copied into speech."""
    current = get_preset("amd")
    assert parse_command(text) is None
    assert apply_command(parse_command(text), current) == (current, HELP)
    assert "XYZ" not in HELP

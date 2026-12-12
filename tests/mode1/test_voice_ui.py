"""Exercise the opt-in Gradio callback without querying models or recording audio."""

import gradio as gr
import numpy as np

from findsee.app.controller import AppController
from findsee.app.main import build_app
from findsee.mode1.memory import MemoryStore
from findsee.types import Transcript
from findsee.voice.backend import VoiceBackend


def test_voice_ask_returns_transcript_and_playback(monkeypatch, tmp_path):
    """The registered audio callback uses the real parser and returns spoken lookup text."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "cache"))
    backend = VoiceBackend(MemoryStore())
    monkeypatch.setattr(backend, "transcribe_audio", lambda source: Transcript("我的手机在哪裡？"))
    pcm = np.array([1, 0, -1], dtype=np.int16)
    monkeypatch.setattr(backend, "synthesize_audio", lambda text: (16000, pcm))

    app = build_app(AppController(backend=backend))
    ask = next(event for event in app.fns.values() if getattr(event.fn, "__name__", "") == "_on_voice_ask")
    assert any(isinstance(component, gr.Audio) for component in ask.outputs)
    reply, photo, result, handoff, transcript, speech, status = ask.fn("", "fixture.wav")
    assert transcript == "我的手机在哪裡？"
    assert result.query.item == "手機" and "手機" in reply
    assert photo is None and handoff == "" and status == ""
    assert speech[0] == 16000
    np.testing.assert_array_equal(speech[1], pcm)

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
    monkeypatch.setattr(backend, "transcribe_audio", lambda source: Transcript("\u6211\u7684\u624b\u673a\u5728\u54ea\u88e1\uff1f"))
    pcm = np.array([1, 0, -1], dtype=np.int16)
    monkeypatch.setattr(backend, "synthesize_audio", lambda text: (16000, pcm))

    app = build_app(AppController(backend=backend))
    ask = next(event for event in app.fns.values() if getattr(event.fn, "__name__", "") == "_on_voice_ask")
    assert any(isinstance(component, gr.Audio) for component in ask.outputs)
    reply, photo, result, handoff, transcript, speech, status = ask.fn("", "fixture.wav")
    assert transcript == "\u6211\u7684\u624b\u673a\u5728\u54ea\u88e1\uff1f"
    assert result.query.item == "\u624b\u6a5f" and "\u624b\u6a5f" in reply
    assert photo is None and handoff == "" and status == ""
    assert speech[0] == 16000
    np.testing.assert_array_equal(speech[1], pcm)


def test_indexing_actions_clear_the_previous_voice_answer(monkeypatch, tmp_path):
    """After a voice answer, every action that changes the memory resets transcript, audio and voice status.

    PR #3 review, finding 3: the demo scene, the standard and detailed photo uploads and the short-video upload
    each return one ``None`` per voice output, so no stale answer stays playable.
    """
    import findsee.mode1.ui as mode1_ui
    from findsee.mode1.backend import VideoIndexResult

    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "cache"))
    backend = VoiceBackend(MemoryStore())
    # No model runs: each indexing call reports an empty but successful result.
    monkeypatch.setattr(backend, "index_photo", lambda frame, location, detailed=False: [])
    monkeypatch.setattr(backend, "index_video", lambda path, location: VideoIndexResult([], 1, 0, False))
    monkeypatch.setattr(mode1_ui, "index_demo_scene", lambda target: "scene loaded")
    app = build_app(AppController(backend=backend))
    events = {getattr(event.fn, "__name__", ""): event for event in app.fns.values()}

    # The three voice components are the transcript box, the answer player and the voice status box.
    ask = events["_on_voice_ask"]
    voice = ask.outputs[-3:]
    assert isinstance(voice[1], gr.Audio)

    pixels = np.zeros((8, 8, 3), dtype=np.uint8)  # Tiny RGB upload; the patched backend ignores it.
    calls = {
        "load_demo_scene": (),
        "index_photo": (pixels, "\u5ba2\u5ef3"),  # Room: living room.
        "index_detailed_photo": (pixels, "\u5ba2\u5ef3"),
        "index_video": ("clip.mp4", "\u5ba2\u5ef3"),
    }
    for name, inputs in calls.items():
        event = events[name]
        # Every voice output is wired to the event and receives None.
        assert all(component in event.outputs for component in voice), name
        result = event.fn(*inputs)
        assert len(result) == len(event.outputs), name
        for component in voice:
            assert result[event.outputs.index(component)] is None, name

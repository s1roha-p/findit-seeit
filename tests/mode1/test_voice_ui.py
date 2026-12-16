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


def test_finished_recording_populates_editable_question_once(monkeypatch, tmp_path):
    """Finishing an input updates the search field without submitting, speaking or re-transcribing edits."""
    from unittest.mock import Mock

    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    backend = VoiceBackend(MemoryStore())
    recognize = Mock(return_value=Transcript("\u624b\u6a5f\u5728\u54ea\u88e1\uff1f"))
    speak = Mock(return_value=(16000, np.zeros(4, np.int16)))
    monkeypatch.setattr(backend, "transcribe_audio", recognize)
    monkeypatch.setattr(backend, "synthesize_audio", speak)
    app = build_app(AppController(backend=backend))
    events = {getattr(event.fn, "__name__", ""): event for event in app.fns.values()}
    prepare, ask = events["_on_voice_input"], events["_on_voice_ask"]
    assert prepare.api_visibility == "private" and prepare.outputs[:3] == ask.inputs
    assert prepare.inputs == [ask.inputs[1]]
    question, cleared, prepared, hint = prepare.fn("synthetic.wav")
    assert question == prepared == "\u624b\u6a5f\u5728\u54ea\u88e1\uff1f" and cleared is None and hint == ""
    speak.assert_not_called()
    assert ask.fn(question, cleared, prepared)[4] == prepared
    # A correction in the search field takes priority over the original recognition.
    corrected = ask.fn("\u9059\u63a7\u5668", cleared, prepared)
    assert corrected[2].query.item == "\u9059\u63a7\u5668" and not corrected[4]
    recognize.assert_called_once_with("synthetic.wav")

    # Neither an empty recording nor a failed engine may replace useful typed text or expose file paths.
    recognize.return_value = Transcript("")
    empty = prepare.fn("empty.wav")
    assert empty[0] == gr.skip() and empty[2] == "" and "\u91cd\u65b0\u9304\u97f3" in empty[3]
    recognize.side_effect = RuntimeError("private-path")
    failed = prepare.fn("broken.wav")
    assert failed[0] == gr.skip() and "private-path" not in failed[3]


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


def test_history_browsing_clears_the_previous_voice_answer(monkeypatch, tmp_path):
    """After a spoken answer, older/newer photo selection clears transcript, audio and voice status.

    Codex re-review finding 5: the history path is wired separately from the indexing panel in app/main.py.
    """
    from unittest.mock import Mock

    from findsee.config import TARGET_ITEMS
    from findsee.types import Detection

    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "cache"))
    detector = Mock()  # Fake detector: every photo shows the remote control at one box.
    backend = VoiceBackend(MemoryStore(), detector=detector)
    remote = TARGET_ITEMS[2]  # Canonical "remote control" label.
    detector.detect.return_value = [Detection(remote, 0.9, (8, 8, 32, 32))]
    for room in ("a", "b"):
        # Two distinct 80x80 BGR photos give the remote a two-photo history.
        backend.index_photo(np.full((80, 80, 3), 40 if room == "a" else 200, np.uint8), room)
    monkeypatch.setattr(backend, "transcribe_audio", lambda source: Transcript("remote"))
    synthesize = Mock(return_value=(16000, np.zeros(4, np.int16)))
    monkeypatch.setattr(backend, "synthesize_audio", synthesize)
    app = build_app(AppController(backend=backend))
    events = {event.api_name: event for event in app.fns.values() if event.api_name}
    ask = next(event for event in app.fns.values() if getattr(event.fn, "__name__", "") == "_on_voice_ask")

    # A spoken lookup fills all seven outputs, including playable audio.
    answer = ask.fn("", "fixture.wav")
    assert answer[2].sighting.snapshot.location == "b" and answer[5] is not None
    # Only the short sentence is synthesized. The dated upload description remains visible on line two.
    summary = f"{remote}\u6700\u5f8c\u51fa\u73fe\u5728b\u3002"
    assert answer[0] == summary + "\n" + answer[2].answer_text
    synthesize.assert_called_once_with(summary)
    # The same boundary applies to typed and quick-select lookups.
    assert ask.fn(remote, None)[0] == answer[0]
    assert events.get("older_sighting") is not None
    quick = next(event for event in app.fns.values() if getattr(event.fn, "__name__", "") == "_on_quick_pick")
    assert quick.fn(remote)[1] == answer[0]
    assert [call.args for call in synthesize.call_args_list] == [(summary,)] * 3
    older = events["older_sighting"]
    result = older.fn(answer[2])
    assert len(result) == len(older.outputs) == 7
    assert result[2].sighting.snapshot.location == "a"
    assert "\u6700\u5f8c\u51fa\u73fe\u5728" not in result[0]  # An older capture is not the latest location.
    assert result[4:] == (None, None, None)

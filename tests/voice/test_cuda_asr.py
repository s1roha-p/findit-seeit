"""Exercise the CUDA boundary with synthetic responses and no weights, microphone or GPU."""

import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call

import pytest

from findsee.voice import asr, backend


@pytest.fixture
def cpu(monkeypatch):
    """Isolate global fallback state and provide a deterministic CPU result."""
    monkeypatch.setattr(asr, "_auto_failure", None)
    monkeypatch.setattr(asr, "_worker", None)
    model = Mock()
    model.transcribe.return_value = ([SimpleNamespace(text="retry")], SimpleNamespace(duration=0.5))
    monkeypatch.setattr(asr, "_load_model", lambda path: model)
    return model


@pytest.mark.parametrize("device", ["cpu", "auto", "cuda"])
def test_both_modes_forward_policy(monkeypatch, device):
    """Default CPU preserves the old injected transcriber interface in both modes."""
    decoder = Mock()
    monkeypatch.setattr(backend, "transcribe", decoder)
    voice = backend.VoiceBackend(MagicMock(), device=device)
    voice.transcribe_audio("sample")
    voice.transcribe_command("sample")
    options = {} if device == "cpu" else {"device": device}
    assert decoder.call_args_list == [
        call("sample", model_dir=asr.DEFAULT_MODEL, **options),
        call("sample", model_dir=asr.DEFAULT_MODEL, magnifier=True, **options),
    ]


def test_invalid_device_before_storage():
    """An invalid policy must fail before storage pruning."""
    store = MagicMock()
    with pytest.raises(ValueError, match="device"):
        backend.VoiceBackend(store, device="gpu")
    store.prune.assert_not_called()


@pytest.mark.parametrize("count,types,expected", [
    (0, {"float16"}, None), (1, set(), None), (1, {"float32"}, "float32"),
    (1, {"float16", "float32"}, "float16"),
])
def test_supported_compute(monkeypatch, count, types, expected):
    """Only request supported compute types and skip the type probe without a GPU."""
    runtime = Mock()
    runtime.get_cuda_device_count.return_value = count
    runtime.get_supported_compute_types.return_value = types
    monkeypatch.setitem(sys.modules, "ctranslate2", runtime)
    assert asr._cuda_compute() == expected
    assert runtime.get_supported_compute_types.call_count == count


def test_lazy_failure_discards_partial_text_and_caches_cpu(cpu, monkeypatch, caplog):
    """A deferred native error retries the whole clip once and warns once across modes."""
    def segments():
        """Simulate a failure after the first segment has been produced."""
        yield SimpleNamespace(text="private-partial")
        raise RuntimeError("private-path")

    model = Mock()
    model.transcribe.return_value = (segments(), SimpleNamespace(duration=0.5))
    gpu = Mock(side_effect=lambda folder, audio, prompt: asr._decode(model, "sample", prompt))
    monkeypatch.setattr(asr, "_cuda_request", gpu)
    for magnifier in (True, False):
        result = asr.transcribe(__file__, device="auto", magnifier=magnifier)
        assert result.text == "retry"
    gpu.assert_called_once()
    assert cpu.transcribe.call_count == 2
    assert caplog.text.count("effective=cpu") == 1
    assert "private" not in caplog.text and __file__ not in caplog.text


@pytest.mark.parametrize("reply", [b"", b'["unsupported"]\n', b"private-path\n"])
def test_dead_or_unsupported_child_is_controlled(cpu, monkeypatch, reply):
    """EOF models a native process abort. Explicit CUDA never invokes CPU."""
    child = MagicMock()
    child.stdout = io.BytesIO(reply)
    child.poll.return_value = None
    start = Mock(return_value=child)
    monkeypatch.setattr(asr.subprocess, "Popen", start)
    with pytest.raises(RuntimeError, match="select cpu") as error:
        asr.transcribe(__file__, device="cuda")
    assert "private" not in str(error.value) and __file__ not in str(error.value)
    assert __file__ not in str(start.call_args)
    child.kill.assert_called_once()
    cpu.transcribe.assert_not_called()


def test_bad_audio_keeps_worker(cpu, monkeypatch):
    """A decode error leaves subsequent CUDA requests on the same worker."""
    child = MagicMock()
    child.stdout = io.BytesIO(b'["audio"]\n["ok","synthetic",0.5]\n')
    monkeypatch.setattr(asr, "_worker", child)
    with pytest.raises(RuntimeError, match="Audio decoding"):
        asr.transcribe(__file__, device="auto")
    assert asr.transcribe(__file__, device="auto").text == "synthetic"
    cpu.transcribe.assert_not_called()


def test_cuda_load_is_local_only(monkeypatch):
    """Verify loader arguments without reading model files or importing faster-whisper."""
    whisper = Mock()
    monkeypatch.setitem(sys.modules, "faster_whisper", whisper)
    monkeypatch.setattr(Path, "is_file", lambda path: True)
    # Bypass the LRU cache so this mock cannot outlive its test.
    asr._load_model.__wrapped__(Path("synthetic"), "cuda", "float16")
    whisper.WhisperModel.assert_called_once_with(
        "synthetic", device="cuda", compute_type="float16", local_files_only=True,
    )


def test_worker_decodes_synthetic_request(monkeypatch):
    """Exercise the child protocol without a CUDA runtime, model weights or audio file."""
    request = json.dumps(["local", "sample", asr._PROMPT]).encode("ascii")
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(request)))
    monkeypatch.setattr(asr, "_cuda_compute", lambda: "float16")
    # Stand in for the optional audio decoder and verify its mono sampling rate.
    decoder = Mock()
    monkeypatch.setitem(sys.modules, "faster_whisper.audio", SimpleNamespace(decode_audio=decoder))
    loader = Mock()
    loader.return_value.transcribe.return_value = (
        iter([SimpleNamespace(text=" synthetic ")]), SimpleNamespace(duration=0.25),
    )
    monkeypatch.setattr(asr, "_load_model", loader)
    replies = io.StringIO()
    asr._serve_cuda(replies)
    loader.assert_called_once_with(Path("local"), "cuda", "float16")
    decoder.assert_called_once_with("sample", sampling_rate=16000)
    loader.return_value.transcribe.assert_called_once_with(
        decoder.return_value, language="zh", vad_filter=True, initial_prompt=asr._PROMPT,
    )
    assert json.loads(replies.getvalue()) == ["ok", "synthetic", 0.25]

"""Transcribe browser recordings locally with an explicitly provisioned Whisper model."""

import atexit
import json
import logging
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from threading import Lock, Timer
from time import perf_counter

from findsee.config import MODELS_DIR
from findsee.types import Transcript

# Reuse one model and serialize inference so concurrent requests do not load duplicate weights.
DEFAULT_MODEL = MODELS_DIR / "faster-whisper-small"
_MODEL_LOCK = Lock()
# Decoder prompt: "Please transcribe in Traditional Chinese." plus the seven item names (reading glasses,
# medicine bag, remote, keys, wallet, phone, cup) to bias recognition toward the shared vocabulary.
_PROMPT = "\u8acb\u4ee5\u7e41\u9ad4\u4e2d\u6587\u8fa8\u8b58\u3002\u8001\u82b1\u773c\u93e1\u3001\u85e5\u888b\u3001\u9059\u63a7\u5668\u3001\u9470\u5319\u3001\u9322\u5305\u3001\u624b\u6a5f\u3001\u676f\u5b50\u3002"


# Both prompts share the worker and fallback state under _MODEL_LOCK.
_LOG = logging.getLogger(__name__)
_worker: subprocess.Popen | None = None  # One isolated CUDA model per server.
_auto_failure: str | None = None  # Fixed diagnostic only, never a native error or recording path.


def check_device(device: str) -> str:
    """Validate the ASR policy without importing any GPU libraries."""
    if device not in ("cpu", "auto", "cuda"):
        raise ValueError("Whisper device must be cpu, auto or cuda")
    return device


@lru_cache(maxsize=1)
def _load_model(model_dir: Path, device: str = "cpu", compute: str = "int8"):
    """Load converted CTranslate2 weights from disk, without a model hub lookup."""
    if not (model_dir / "model.bin").is_file():
        raise FileNotFoundError("Missing local Whisper model.bin")
    # A complete local tokenizer prevents faster-whisper from consulting the model hub.
    if not (model_dir / "tokenizer.json").is_file():
        raise FileNotFoundError("Missing local Whisper tokenizer.json")
    from faster_whisper import WhisperModel

    return WhisperModel(str(model_dir), device=device, compute_type=compute, local_files_only=True)


def _decode(model, audio, prompt: str) -> tuple[str, float]:
    """Consume all lazy segments before publishing any text or duration in seconds."""
    segments, info = model.transcribe(audio, language="zh", vad_filter=True, initial_prompt=prompt)
    return "".join(segment.text for segment in segments).strip(), float(info.duration)


def _cuda_compute() -> str | None:
    """Prefer half precision on device zero, with compatible alternatives for older cards."""
    import ctranslate2

    if ctranslate2.get_cuda_device_count() < 1:
        return None
    supported = ctranslate2.get_supported_compute_types("cuda")
    return next((kind for kind in ("float16", "int8_float16", "float32", "int8_float32", "int8")
                 if kind in supported), None)


def _serve_cuda(replies) -> None:
    """Isolate all CUDA calls so a native DLL failure cannot abort the UI process."""
    compute = _cuda_compute()
    if compute is None:
        print('["unsupported"]', file=replies, flush=True)
        return
    for line in sys.stdin.buffer:
        # Paths and recognized speech travel only through anonymous pipes, never process arguments.
        folder, audio, prompt = json.loads(line)
        model = _load_model(Path(folder), "cuda", compute)
        from faster_whisper.audio import decode_audio

        try:
            samples = decode_audio(audio, sampling_rate=16000)  # Mono float32 at Whisper's 16 kHz.
        except Exception:
            # Bad recordings must not disable acceleration for later requests.
            print('["audio"]', file=replies, flush=True)
            continue
        # Load and lazy inference errors end the worker. The parent detects EOF and reports failure.
        text, duration = _decode(model, samples, prompt)
        print(json.dumps(["ok", text, duration]), file=replies, flush=True)
        # Do not retain the last waveform or transcript while waiting for another request.
        del samples, text, audio, line


@atexit.register
def _stop_cuda() -> None:
    """Release the child and both pipes on failure or normal application shutdown."""
    global _worker
    process, _worker = _worker, None
    if process is not None:
        with process:
            if process.poll() is None:
                process.kill()


class _AudioError(RuntimeError):
    """A malformed recording needs a new upload independent of the selected device."""


def _cuda_request(folder: Path, audio: Path, prompt: str) -> tuple[str, float]:
    """Reuse the child model and bound the wait for model loading and recognition."""
    global _worker
    if _worker is None:
        # In a frozen desktop bundle sys.executable is the app, not a Python interpreter.
        # Let auto choose CPU instead of recursively launching another desktop window.
        if getattr(sys, "frozen", False):
            raise NotImplementedError("Whisper CUDA requires a Python interpreter")
        # Start in src so this interpreter resolves the same checkout under pytest and Qt.
        # Suppress native diagnostics, which can include private paths or uploaded content.
        _worker = subprocess.Popen(
            [sys.executable, "-m", "findsee.voice.asr"], cwd=Path(__file__).resolve().parents[2],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    # A hung driver must not block future recordings behind the model lock indefinitely.
    timer = Timer(120, _worker.kill)
    timer.start()
    try:
        request = json.dumps([str(folder), str(audio.absolute()), prompt]) + "\n"
        _worker.stdin.write(request.encode("ascii"))
        _worker.stdin.flush()
        reply = json.loads(_worker.stdout.readline())  # A native abort produces EOF here.
    finally:
        timer.cancel()
    if reply == ["unsupported"]:
        raise NotImplementedError("No supported CUDA device")
    if reply == ["audio"]:
        raise _AudioError("Audio decoding failed")
    status, text, duration = reply
    if status != "ok" or not isinstance(text, str):
        raise RuntimeError("Invalid Whisper worker response")
    return text, float(duration)


def _recognize(folder: Path, audio: Path, prompt: str, device: str) -> tuple[str, float]:
    """Retry the full recording once on CPU for auto, retaining that choice until restart."""
    global _auto_failure
    if device == "cuda" or (device == "auto" and _auto_failure is None):
        try:
            result = _cuda_request(folder, audio, prompt)
            _LOG.info("Whisper requested=%s effective=cuda", device)
            return result
        except _AudioError:
            raise
        except (OSError, RuntimeError, ValueError, TypeError, subprocess.SubprocessError) as exc:
            # Never pass through native error details or partially recognized text.
            reason = ("unsupported device" if isinstance(exc, NotImplementedError)
                      else "CUDA worker load or inference failed")
            _stop_cuda()
        if device == "cuda":
            # App callbacks may show only the exception class, so log the remedy here as well.
            _LOG.error("Whisper requested=cuda unavailable (%s). Check CUDA/cuBLAS/cuDNN or select cpu.", reason)
            raise RuntimeError(f"Whisper CUDA unavailable ({reason}). Check CUDA/cuBLAS/cuDNN or select cpu.")
        _auto_failure = reason
        _LOG.warning("Whisper requested=auto effective=cpu (%s). Check CUDA/cuBLAS/cuDNN.", reason)
    try:
        # Keep the single-argument CPU loader compatible with injected test decoders.
        return _decode(_load_model(folder), str(audio), prompt)
    except FileNotFoundError:
        raise FileNotFoundError("Missing local Whisper files") from None
    except Exception as exc:
        # PyAV errors may derive directly from Exception. Preserve only their class for diagnosis.
        raise RuntimeError(f"audio decoding or recognition failed ({type(exc).__name__})") from None


def transcribe(audio_path: Path | str, language: str = "zh", *, model_dir: Path = DEFAULT_MODEL,
               magnifier: bool = False, device: str = "cpu") -> Transcript:
    """Decode supported audio formats and report the input duration and wall-clock ASR time."""
    check_device(device)
    audio = Path(audio_path)
    if not audio.is_file():
        raise FileNotFoundError("Missing audio recording")
    if language != "zh":
        raise ValueError("The Mandarin ASR path requires language='zh'")

    started = perf_counter()
    with _MODEL_LOCK:
        # Keep household item hints out of magnifier commands. Never prompt with OCR or medicine text.
        prompt = ("\u667a\u6167\u653e\u5927\u93e1\u3002\u767d\u5167\u969c\u3001\u9ec3\u6591\u90e8\u75c5\u8b8a\u3001\u653e\u5927\u3001\u7e2e\u5c0f\u3001\u5c0d\u6bd4\u5ea6\u3001\u92b3\u5229\u3001\u6e1b\u9ec3\u88dc\u511f\u3001\u53bb\u96dc\u8a0a\u3001\u67d4\u5316\u4e26\u4fdd\u7559\u5b57\u908a\u3001\u8f09\u5165\u793a\u7bc4\u85e5\u888b\u3001\u589e\u5f37\u5f71\u50cf\u3002"
                  if magnifier else _PROMPT)
        text, duration = _recognize(Path(model_dir).resolve(), audio, prompt, device)
    return Transcript(text, language, duration, perf_counter() - started)


if __name__ == "__main__":
    # Reserve the reply pipe before loading native libraries. CTranslate2 allocator logs on
    # stdout must go to the same null sink as stderr, never into a JSON response.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="ascii") as replies:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        _serve_cuda(replies)

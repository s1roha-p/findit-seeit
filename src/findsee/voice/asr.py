"""Transcribe browser recordings on the CPU with an explicitly provisioned Whisper model."""

from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import perf_counter

from findsee.config import MODELS_DIR
from findsee.types import Transcript

# Reuse one model and serialize inference so concurrent requests do not load duplicate weights.
DEFAULT_MODEL = MODELS_DIR / "faster-whisper-small"
_MODEL_LOCK = Lock()
_PROMPT = "請以繁體中文辨識。老花眼鏡、藥袋、遙控器、鑰匙、錢包、手機、杯子。"


@lru_cache(maxsize=1)
def _load_model(model_dir: Path):
    """Load converted CTranslate2 weights from disk, without a model hub lookup."""
    if not (model_dir / "model.bin").is_file():
        raise FileNotFoundError(f"Missing Whisper model.bin in {model_dir}")
    # A complete local tokenizer prevents faster-whisper from consulting the model hub.
    if not (model_dir / "tokenizer.json").is_file():
        raise FileNotFoundError(f"Missing Whisper tokenizer.json in {model_dir}")
    from faster_whisper import WhisperModel

    return WhisperModel(str(model_dir), device="cpu", compute_type="int8", local_files_only=True)


def transcribe(audio_path: Path | str, language: str = "zh", *, model_dir: Path = DEFAULT_MODEL) -> Transcript:
    """Decode supported audio formats and report the input duration and wall-clock ASR time."""
    audio = Path(audio_path)
    if not audio.is_file():
        raise FileNotFoundError(audio)
    if language != "zh":
        raise ValueError("The Mandarin ASR path requires language='zh'")

    started = perf_counter()
    with _MODEL_LOCK:
        model = _load_model(Path(model_dir).resolve())
        segments, info = model.transcribe(str(audio), language=language, vad_filter=True, initial_prompt=_PROMPT)
        # Iterating the lazy segments performs inference, so it belongs inside the timer and lock.
        transcript = "".join(segment.text for segment in segments).strip()
    return Transcript(transcript, language, float(info.duration), perf_counter() - started)

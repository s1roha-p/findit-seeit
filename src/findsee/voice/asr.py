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
# Decoder prompt: "Please transcribe in Traditional Chinese." plus the seven item names (reading glasses,
# medicine bag, remote, keys, wallet, phone, cup) to bias recognition toward the shared vocabulary.
_PROMPT = "\u8acb\u4ee5\u7e41\u9ad4\u4e2d\u6587\u8fa8\u8b58\u3002\u8001\u82b1\u773c\u93e1\u3001\u85e5\u888b\u3001\u9059\u63a7\u5668\u3001\u9470\u5319\u3001\u9322\u5305\u3001\u624b\u6a5f\u3001\u676f\u5b50\u3002"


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


def transcribe(audio_path: Path | str, language: str = "zh", *, model_dir: Path = DEFAULT_MODEL,
               magnifier: bool = False) -> Transcript:
    """Decode supported audio formats and report the input duration and wall-clock ASR time."""
    audio = Path(audio_path)
    if not audio.is_file():
        raise FileNotFoundError(audio)
    if language != "zh":
        raise ValueError("The Mandarin ASR path requires language='zh'")

    started = perf_counter()
    with _MODEL_LOCK:
        model = _load_model(Path(model_dir).resolve())
        try:
            # Keep household item hints out of magnifier commands. Never prompt with OCR or medicine text.
            prompt = ("\u667a\u6167\u653e\u5927\u93e1\u3002\u767d\u5167\u969c\u3001\u9ec3\u6591\u90e8\u75c5\u8b8a\u3001\u653e\u5927\u3001\u7e2e\u5c0f\u3001\u5c0d\u6bd4\u5ea6\u3001\u92b3\u5229\u3001\u6e1b\u9ec3\u88dc\u511f\u3001\u53bb\u96dc\u8a0a\u3001\u67d4\u5316\u4e26\u4fdd\u7559\u5b57\u908a\u3001\u8f09\u5165\u793a\u7bc4\u85e5\u888b\u3001\u589e\u5f37\u5f71\u50cf\u3002"
                      if magnifier else _PROMPT)
            segments, info = model.transcribe(str(audio), language=language, vad_filter=True, initial_prompt=prompt)
            # Iterating the lazy segments performs inference, so it belongs inside the timer and lock.
            transcript = "".join(segment.text for segment in segments).strip()
        except (OSError, ValueError, RuntimeError):
            raise  # Already handled by callers.
        except Exception as exc:
            # PyAV decode errors on a corrupt or non-audio upload derive from Exception only. Re-raise as
            # RuntimeError, naming just the class, so the UI's class-only fallback covers them (Gemini finding 4).
            raise RuntimeError(f"audio decoding or recognition failed ({type(exc).__name__})") from exc
    return Transcript(transcript, language, float(info.duration), perf_counter() - started)

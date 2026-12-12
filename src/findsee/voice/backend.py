"""Add real voice input and location phrasing to the existing Part A backend."""

import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore
from findsee.types import Query, Sighting, Transcript
from findsee.voice.asr import DEFAULT_MODEL, transcribe
from findsee.voice.describe import describe_location
from findsee.voice.intent import parse_query
from findsee.voice.tts import speak


class VoiceBackend(LocalBackend):
    """Expose the Part D backend interface while sharing the existing sighting index."""

    supports_audio = True

    def __init__(self, store: MemoryStore, *, detector=None, model_dir: Path = DEFAULT_MODEL,
                 vision_model: str | None = None) -> None:
        """Configure local model selection without loading either model until a question arrives."""
        super().__init__(store, detector=detector)
        self.model_dir = model_dir
        self.vision_model = vision_model

    def transcribe_audio(self, audio_path: Path | str) -> Transcript:
        """Recognize a local recording using the configured Whisper weights."""
        return transcribe(audio_path, model_dir=self.model_dir)

    def parse_query(self, text: str) -> Query:
        """Accept both scripts commonly emitted by Chinese speech recognition."""
        return parse_query(text)

    def describe_location(self, sighting: Sighting) -> str:
        """Generate a spoken description of the recorded sighting."""
        return describe_location(sighting, model=self.vision_model)

    def synthesize_audio(self, text: str) -> tuple[int, np.ndarray]:
        """Pass PCM to the UI and delete the intermediate answer file before returning."""
        with TemporaryDirectory(prefix="voice-", dir=self.store.directory.parent) as folder:
            output = speak(text, Path(folder) / "answer.wav")
            with wave.open(str(output), "rb") as audio:
                if audio.getsampwidth() != 2 or audio.getnchannels() != 1:
                    raise ValueError("Expected mono 16-bit PCM from the speech synthesizer")
                samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
                return audio.getframerate(), samples

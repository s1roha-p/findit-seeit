"""Add real voice input and location phrasing to the existing Part A backend."""

import wave
from collections.abc import Callable  # Optional fixed clock, forwarded to LocalBackend's retention checks.
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore
from findsee.types import Query, Sighting, Transcript
from findsee.voice.asr import DEFAULT_MODEL, check_device, transcribe
from findsee.voice.describe import check_vision_model, describe_location
from findsee.voice.intent import parse_query
from findsee.voice.tts import speak


class VoiceBackend(LocalBackend):
    """Expose the Part D backend interface while sharing the existing sighting index."""

    supports_audio = True

    def __init__(self, store: MemoryStore, *, detector=None, model_dir: Path = DEFAULT_MODEL,
                 device: str = "cpu", detector_device: str = "cpu", vision_model: str | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        """Configure local model selection without loading either model until a question arrives.

        ``detector_device`` controls lazy photo detection independently of the speech recognizer's ``device``.
        ``vision_model`` is validated here (``ValueError`` for cloud, namespace or ``@`` tags), so a bad tag
        fails at construction rather than after the first successful lookup. ``clock`` is passed to
        ``LocalBackend`` (the voice evaluator fixes it so seeded sightings cannot expire mid-run).
        """
        # Validate before LocalBackend.__init__, which prunes expired snapshots in ``store``.
        self.device = check_device(device)  # One policy for both voice modes, loaded on demand.
        self.vision_model = None if vision_model is None else check_vision_model(vision_model)
        super().__init__(store, detector=detector, detector_device=detector_device, clock=clock)
        self.model_dir = model_dir  # Converted faster-whisper folder (model.bin, tokenizer.json, ...).

    def transcribe_audio(self, audio_path: Path | str) -> Transcript:
        """Recognize a local recording using the configured Whisper weights."""
        # Legacy CPU transcribers do not accept the optional device keyword.
        if self.device == "cpu":
            return transcribe(audio_path, model_dir=self.model_dir)
        return transcribe(audio_path, model_dir=self.model_dir, device=self.device)

    def transcribe_command(self, audio_path: Path | str) -> Transcript:
        """Use the same local weights with magnifier vocabulary and no image or OCR context."""
        # Legacy CPU transcribers do not accept the optional device keyword.
        if self.device == "cpu":
            return transcribe(audio_path, model_dir=self.model_dir, magnifier=True)
        return transcribe(audio_path, model_dir=self.model_dir, magnifier=True, device=self.device)

    def parse_query(self, text: str) -> Query:
        """Accept both scripts commonly emitted by Chinese speech recognition."""
        return parse_query(text)

    def describe_location(self, sighting: Sighting) -> str:
        """Generate a spoken description of the recorded sighting."""
        return describe_location(sighting, model=self.vision_model)

    def synthesize_audio(self, text: str) -> tuple[int, np.ndarray]:
        """Pass PCM to the UI and delete the intermediate answer file before returning.

        Returns ``(sample_rate_hz, samples)`` where ``samples`` is a 1-D little-endian int16 array (mono).
        """
        with TemporaryDirectory(prefix="voice-", dir=self.store.directory.parent) as folder:
            output = speak(text, Path(folder) / "answer.wav")
            with wave.open(str(output), "rb") as audio:
                if audio.getsampwidth() != 2 or audio.getnchannels() != 1:
                    raise ValueError("Expected mono 16-bit PCM from the speech synthesizer")
                samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
                return audio.getframerate(), samples

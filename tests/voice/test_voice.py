"""Check Part B contracts without a microphone, model weights, or a system voice."""

import unittest
import wave
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError

from findsee.config import REPO_ROOT
from findsee.types import Detection, Sighting, Snapshot
from findsee.voice import asr, describe, tts
from findsee.voice.intent import parse_query

# Keep fixture audio and synthesis output in the git-ignored project scratch directory.
_SCRATCH = REPO_ROOT / "work" / "tmp"


class VoiceTests(unittest.TestCase):
    """Exercise recognition results, conservative lookup wording and speech output handling."""

    def test_aliases_and_ambiguity(self):
        """Keep shared canonical labels and avoid guessing among multiple household items."""
        for question, expected in (
            ("我的老花眼镜在哪儿？", "老花眼鏡"), ("找不到药包", "藥袋"),
            ("Where is my ＰＨＯＮＥ?", "手機"), ("keyboard", None), ("眼鏡和手機", None), ("", None),
        ):
            with self.subTest(question=question):
                result = parse_query(question)
                self.assertEqual(result.item, expected)
                self.assertEqual(result.raw_text, question)

    def test_local_asr_result(self):
        """A lazy decoder's segments are consumed and source audio duration is preserved."""
        with TemporaryDirectory(dir=_SCRATCH) as folder:
            recording = Path(folder) / "query.wav"
            with wave.open(str(recording), "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                audio.writeframes(b"\0\0" * 16000)
            with patch.object(asr, "_load_model") as load:
                decoder = load.return_value
                decoder.transcribe.return_value = (
                    iter([SimpleNamespace(text=" 我的眼鏡"), SimpleNamespace(text="在哪裡？")]),
                    SimpleNamespace(duration=1),
                )
                result = asr.transcribe(recording, model_dir=Path(folder))
        self.assertEqual((result.text, result.language, result.audio_seconds), ("我的眼鏡在哪裡？", "zh", 1))
        self.assertGreaterEqual(result.asr_seconds, 0)
        self.assertTrue(decoder.transcribe.call_args.kwargs["vad_filter"])

    def test_model_is_opt_in_with_recorded_location_fallback(self):
        """One vision request can augment the stored location, and failure preserves the stored clue."""
        observation = Sighting(
            Snapshot(Path("unused.jpg"), datetime(2026, 12, 12, tzinfo=timezone.utc), "客廳", "web"),
            Detection("老花眼鏡", 0.9, (1, 1, 30, 30)),
        )
        with patch.object(describe, "_relative_location", side_effect=URLError("offline")) as model:
            self.assertIn("登錄的客廳照片", describe.describe_location(observation))
            model.assert_not_called()
            self.assertIn("暫時無法描述", describe.describe_location(observation, model="vision:local"))
            model.assert_called_once_with(observation, "vision:local")
            with self.assertRaises(ValueError):
                describe.describe_location(observation, model="vision:cloud")

    def test_failed_synthesis_preserves_existing_audio(self):
        """A missing voice cannot replace an earlier successful output or leak its working files."""
        with TemporaryDirectory(dir=_SCRATCH) as folder:
            destination = Path(folder) / "answer.wav"
            destination.write_bytes(b"earlier audio")
            with patch.object(tts.shutil, "which", return_value=None):
                with self.assertRaises(RuntimeError):
                    tts.speak("眼鏡在客廳。", destination)
            self.assertEqual(destination.read_bytes(), b"earlier audio")
            self.assertEqual(list(Path(folder).iterdir()), [destination])

    def test_synthesis_publishes_fallback_wav(self):
        """Only publish a fallback answer after its WAV header and first frame are readable."""
        def fake_engine(command, *, text):
            """Produce signed 16-bit PCM with one non-empty frame for the fallback check."""
            self.assertEqual(text, "眼鏡在客廳。")
            with wave.open(command[command.index("-w") + 1], "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                audio.writeframes(b"\x01\x00")
            return True

        with TemporaryDirectory(dir=_SCRATCH) as folder:
            destination = Path(folder) / "answer.wav"
            with patch.object(tts.shutil, "which", side_effect=[None, "espeak-ng"]):
                with patch.object(tts, "_run", side_effect=fake_engine):
                    self.assertEqual(tts.speak("眼鏡在客廳。", destination), destination)
            with wave.open(str(destination), "rb") as audio:
                self.assertEqual(audio.readframes(1), b"\x01\x00")

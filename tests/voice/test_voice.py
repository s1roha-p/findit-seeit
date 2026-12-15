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
            ("\u6211\u7684\u8001\u82b1\u773c\u955c\u5728\u54ea\u513f\uff1f", "\u8001\u82b1\u773c\u93e1"), ("\u627e\u4e0d\u5230\u836f\u5305", "\u85e5\u888b"),
            ("Where is my \uff30\uff28\uff2f\uff2e\uff25?", "\u624b\u6a5f"), ("keyboard", None), ("\u773c\u93e1\u548c\u624b\u6a5f", None), ("", None),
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
                    iter([SimpleNamespace(text=" \u6211\u7684\u773c\u93e1"), SimpleNamespace(text="\u5728\u54ea\u88e1\uff1f")]),
                    SimpleNamespace(duration=1),
                )
                result = asr.transcribe(recording, model_dir=Path(folder))
        self.assertEqual((result.text, result.language, result.audio_seconds), ("\u6211\u7684\u773c\u93e1\u5728\u54ea\u88e1\uff1f", "zh", 1))
        self.assertGreaterEqual(result.asr_seconds, 0)
        self.assertTrue(decoder.transcribe.call_args.kwargs["vad_filter"])

    def test_model_is_opt_in_with_recorded_location_fallback(self):
        """One vision request can augment the stored location, and failure preserves the stored clue."""
        observation = Sighting(
            Snapshot(Path("unused.jpg"), datetime(2026, 12, 12, tzinfo=timezone.utc), "\u5ba2\u5ef3", "web"),
            Detection("\u8001\u82b1\u773c\u93e1", 0.9, (1, 1, 30, 30)),
        )
        with patch.object(describe, "_relative_location", side_effect=URLError("offline")) as model:
            # "...uploaded living-room photo": same verb as the Mode 1 upload panel.
            self.assertIn("\u4e0a\u50b3\u7684\u5ba2\u5ef3\u7167\u7247", describe.describe_location(observation))
            model.assert_not_called()
            self.assertIn("\u66ab\u6642\u7121\u6cd5\u63cf\u8ff0", describe.describe_location(observation, model="vision:local"))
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
                    tts.speak("\u773c\u93e1\u5728\u5ba2\u5ef3\u3002", destination)
            self.assertEqual(destination.read_bytes(), b"earlier audio")
            self.assertEqual(list(Path(folder).iterdir()), [destination])

    def test_synthesis_publishes_fallback_wav(self):
        """Only publish a fallback answer after its WAV header and first frame are readable."""
        def fake_engine(command, *, text):
            """Produce signed 16-bit PCM with one non-empty frame for the fallback check."""
            self.assertEqual(text, "\u773c\u93e1\u5728\u5ba2\u5ef3\u3002")
            with wave.open(command[command.index("-w") + 1], "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                audio.writeframes(b"\x01\x00")
            return True

        with TemporaryDirectory(dir=_SCRATCH) as folder:
            destination = Path(folder) / "answer.wav"
            with patch.object(tts.shutil, "which", side_effect=[None, "espeak-ng"]):
                with patch.object(tts, "_run", side_effect=fake_engine):
                    self.assertEqual(tts.speak("\u773c\u93e1\u5728\u5ba2\u5ef3\u3002", destination), destination)
            with wave.open(str(destination), "rb") as audio:
                self.assertEqual(audio.readframes(1), b"\x01\x00")

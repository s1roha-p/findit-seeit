"""Evaluate Mandarin ASR, intent and WAV-ready latency on a consented local split."""

import argparse
import csv
import json
import platform
import sys
import unicodedata
from collections import defaultdict
from importlib.metadata import version
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter

from eval.ocr import compute_cer_details
from eval.records import file_sha256, get_git_revision, make_record_id, write_record
from findsee.app.controller import AppController
from findsee.config import REPO_ROOT, TARGET_ITEMS, get_private_data_dir
from findsee.mode1.memory import MemoryStore
from findsee.types import Sighting
from findsee.voice.asr import DEFAULT_MODEL
from findsee.voice.backend import VoiceBackend
from findsee.voice.intent import parse_query
from findsee.voice.tts import speak


class _TimedBackend(VoiceBackend):
    """Measure lookup and description separately while using the same controller as the UI."""

    def __init__(self, *args, **kwargs):
        """Initialize stage clocks for the serial evaluation loop."""
        super().__init__(*args, **kwargs)
        self.lookup_seconds = 0.0
        self.description_seconds = 0.0

    def last_seen(self, item: str):
        """Include memory lookup and photo decoding in the lookup stage."""
        started = perf_counter()
        result = super().last_seen(item)
        self.lookup_seconds = perf_counter() - started
        return result

    def describe_location(self, sighting: Sighting) -> str:
        """Include both metadata phrasing and any optional vision request."""
        started = perf_counter()
        result = super().describe_location(sighting)
        self.description_seconds = perf_counter() - started
        return result


def _cer_text(text: str) -> str:
    """Normalize width and case and discard punctuation and spaces consistently on both sides."""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return "".join(char for char in normalized if char.isalnum())


def _manifest(path: Path, split: str) -> list[dict[str, str]]:
    """Preflight every selected audio file and reject sessions that span the two splits."""
    base = get_private_data_dir().resolve()
    if not path.resolve().is_relative_to(base):
        raise ValueError("The voice manifest must be in the private data directory")
    sessions = {}
    files = set()
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"file", "session", "split", "sha256", "reference", "expected_item"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(f"Required manifest columns: {', '.join(sorted(required))}")
        for index, row in enumerate(reader, start=2):
            if any(row[key] is None for key in required):
                raise ValueError(f"Missing field on manifest row {index}")
            session, row_split = row["session"].strip(), row["split"].strip()
            if not session or row_split not in {"dev", "test"} or sessions.setdefault(session, row_split) != row_split:
                raise ValueError(f"Invalid session or mixed splits on manifest row {index}")
            audio = (base / row["file"]).resolve()
            if not audio.is_relative_to(base) or audio in files:
                raise ValueError(f"Invalid or duplicate audio path on manifest row {index}")
            files.add(audio)
            if row_split != split:
                continue
            expected = row["expected_item"].strip()
            if not _cer_text(row["reference"]) or (expected and expected not in TARGET_ITEMS):
                raise ValueError(f"Invalid reference or expected item on manifest row {index}")
            if file_sha256(audio).lower() != row["sha256"].strip().lower():
                raise ValueError(f"Audio hash mismatch on manifest row {index}")
            rows.append({**row, "session": session, "audio": str(audio), "expected_item": expected})
    if not rows:
        raise ValueError(f"The manifest has no {split} examples")
    return rows


def evaluate(rows: list[dict[str, str]], backend: _TimedBackend, output: Path) -> dict:
    """Aggregate the processing times and text metrics without retaining transcripts or audio."""
    controller = AppController(backend=backend)
    times = defaultdict(list)
    edits = characters = correct_asr = correct_reference = 0
    for row in rows:
        started = perf_counter()
        transcript = backend.transcribe_audio(row["audio"])
        recognized_at = perf_counter()
        # Unknown items and missing sightings can skip stages. Start each query with empty stage times.
        backend.lookup_seconds = backend.description_seconds = 0.0
        answer = controller.ask_mode1(transcript.text)
        answered_at = perf_counter()
        speak(answer.answer_text, output)
        ready_at = perf_counter()
        times["asr"].append(recognized_at - started)
        times["lookup"].append(backend.lookup_seconds)
        times["description_including_optional_vlm"].append(backend.description_seconds)
        times["intent_and_controller"].append(
            answered_at - recognized_at - backend.lookup_seconds - backend.description_seconds
        )
        times["tts"].append(ready_at - answered_at)
        times["wav_ready"].append(ready_at - started)

        reference = row["reference"]
        cer = compute_cer_details(_cer_text(reference), _cer_text(transcript.text))
        characters += cer["ref_len"]
        edits += cer["edit_distance"]
        expected = row["expected_item"] or None
        correct_asr += answer.query.item == expected
        correct_reference += parse_query(reference).item == expected

    latencies = times.pop("wav_ready")
    total = sum(latencies)
    return {
        "asr_cer": edits / characters,
        "intent_accuracy_asr": correct_asr / len(rows),
        "intent_accuracy_reference": correct_reference / len(rows),
        "wav_ready_median_seconds": median(latencies),
        "wav_ready_p90_seconds": quantiles(latencies, n=10, method="inclusive")[8] if len(latencies) > 1 else None,
        "p90_null_reason": "one_example" if len(latencies) == 1 else None,
        "processing_time_share": {stage: sum(values) / total for stage, values in times.items()},
    }


def main() -> int:
    """Print aggregate JSON and optionally write an immutable project result record."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True, help="Private consented voice manifest")
    parser.add_argument("--split", choices=("dev", "test"), required=True)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--vision-model", help="Optional local Ollama vision tag with cloud disabled")
    parser.add_argument("--write-record", action="store_true")
    args = parser.parse_args()
    if args.split == "test" and args.write_record:
        parser.error("This runner measures WAV-ready time. Use it for dev records until browser timing is validated.")
    rows = _manifest(args.manifest, args.split)
    revision = get_git_revision()
    if args.split == "test" and (revision == "unknown" or revision.endswith("+dirty")):
        parser.error("A test run requires frozen, committed code")
    backend = _TimedBackend(MemoryStore(), model_dir=args.model_dir, vision_model=args.vision_model)
    with TemporaryDirectory(prefix="voice-eval-", dir=REPO_ROOT / "work" / "tmp") as folder:
        metrics = evaluate(rows, backend, Path(folder) / "answer.wav")
    if args.write_record:
        path = write_record({
            "id": make_record_id("B", "voice"), "part": "B", "tier": "E1", "git_commit": revision,
            "machine": f"{platform.platform()}, {platform.processor()}, CPU ASR",
            "environment": f"Python {platform.python_version()}, faster-whisper {version('faster-whisper')}",
            "dataset": {"manifest_sha256": file_sha256(args.manifest), "split": args.split, "n": len(rows),
                        "session_count": len({row['session'] for row in rows})},
            "config": {"asr_model_dir": args.model_dir.name, "asr_weights_sha256": file_sha256(args.model_dir / "model.bin"),
                       "asr_language": "zh", "local_vision_model": args.vision_model},
            "metrics": metrics, "runs": 1,
            "limitations": "Measures WAV-ready time, without browser playback. First query may include model loading. "
                           "Description includes metadata and optional VLM. CER compares scripts as recorded.",
            "command": "python -m eval.eval_voice --manifest <private manifest> "
                       f"--split {args.split} --model-dir <local weights> --write-record",
        })
        print(path.name, file=sys.stderr)
    print(json.dumps(metrics, ensure_ascii=True, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Evaluate Mandarin ASR, intent, location and WAV-ready latency on a consented local dev split.

Run (dev only):  python -m eval.eval_voice --manifest data/private/voice.csv --split dev [--write-record]

Isolation (PR #3 review, finding 2): answers never come from the operator's own Mode 1 history. Each run builds
a fresh ``MemoryStore`` in a temporary folder under ``work/tmp/`` (``FINDSEE_DATA_DIR`` points there during the
run and is restored afterwards) and seeds it with the approved, committed Part A sighting fixture
(``tests/fixtures/mode1/lastseen_demo.json``: Wikimedia Commons photos with annotation boxes, recorded as
score-1.0 detections). The operator's store under ``data/runtime/`` is never opened, so it is never pruned, and
an optional local vision model only ever sees fixture crops. The private audio and manifest are resolved
before the switch and stay under ``data/private/``.

Test split (finding 1): ``--split test`` is refused before the manifest is read, with or without
``--write-record``, until a frozen E2 path with browser playback timing exists (EVALUATION_PROTOCOL.md).

Timing is WAV-ready time (question audio in -> answer WAV written), not time to audible playback start.
"""

import argparse
import csv
import json
import os  # FINDSEE_DATA_DIR is set for the isolated run and restored afterwards (the only variable touched).
import platform
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterator  # Return type of the isolation context manager.
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone  # Fixed run clock and back-dated fixture captures.
from importlib.metadata import version
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter

from eval import eval_mode1_detect as _detect_eval  # Digest-checked fixture image reader.
from eval import eval_mode1_lastseen as _lastseen  # Fixture script loader and snapshot writer.
from eval.ocr import compute_cer_details
from eval.records import file_sha256, get_git_revision, make_record_id, write_record
from findsee.app.controller import AppController
from findsee.config import REPO_ROOT, TARGET_ITEMS, get_private_data_dir
from findsee.mode1.memory import MemoryStore
from findsee.types import Detection, Sighting, Snapshot
from findsee.voice.asr import DEFAULT_MODEL
from findsee.voice.backend import VoiceBackend
from findsee.voice.describe import check_vision_model
from findsee.voice.intent import parse_query
from findsee.voice.tts import speak

# Approved sighting fixture: the scripted Part A last-seen demo (only its capture steps are used here).
SIGHTING_SCRIPT: Path = REPO_ROOT / "tests" / "fixtures" / "mode1" / "lastseen_demo.json"
_DATA_DIR_VAR: str = "FINDSEE_DATA_DIR"  # Variable findsee.config.get_data_dir reads at call time.
_FIXTURE_CAMERA_ID: str = "0"  # Fixture captures are phrased like fixed-camera sightings.
_SHA256_HEX_LEN: int = 64  # Length of a hex SHA-256 digest in the manifest.


class _TimedBackend(VoiceBackend):
    """Measure lookup and description separately while using the same controller as the UI."""

    def __init__(self, *args, **kwargs):
        """Initialize stage clocks (seconds, float) for the serial evaluation loop."""
        super().__init__(*args, **kwargs)
        self.lookup_seconds = 0.0  # Last lookup: memory query and photo decoding.
        self.description_seconds = 0.0  # Last description: metadata phrasing and any vision request.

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
    """Preflight every audio file and return the rows of ``split``.

    Rejects: a manifest outside the private data folder, missing columns or fields, sessions that span the two
    splits, paths outside the private folder, duplicate paths, malformed or mismatching digests on any row, and
    the same audio digest on two rows (a copy under another file name or session could otherwise sit in both
    splits; PR #3 review, finding 1). Only rows of the requested split are checked for reference and item.
    """
    base = get_private_data_dir().resolve()  # Private audio root, resolved before any data-folder switch.
    if not path.resolve().is_relative_to(base):
        raise ValueError("The voice manifest must be in the private data directory")
    sessions = {}  # session -> split, to refuse a session that appears in both splits.
    files = set()  # Resolved audio paths seen so far.
    digests = {}  # Lower-case SHA-256 -> first manifest row number, to refuse duplicated audio.
    rows = []  # Selected-split rows with resolved paths.
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"file", "session", "split", "sha256", "reference", "expected_item"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(f"Required manifest columns: {', '.join(sorted(required))}")
        for index, row in enumerate(reader, start=2):  # Row 1 is the header.
            # A None key holds surplus cells (e.g. an unquoted comma shifted the columns); None values are missing.
            if None in row or any(row[key] is None for key in required):
                raise ValueError(f"Missing or surplus fields on manifest row {index}")
            if not row["file"].strip() or row["file"].strip() in {".", ".."}:
                raise ValueError(f"Blank audio path on manifest row {index}")
            session, row_split = row["session"].strip(), row["split"].strip()
            if not session or row_split not in {"dev", "test"} or sessions.setdefault(session, row_split) != row_split:
                raise ValueError(f"Invalid session or mixed splits on manifest row {index}")
            audio = (base / row["file"]).resolve()
            if not audio.is_relative_to(base) or audio in files or not audio.is_file():
                raise ValueError(f"Invalid or duplicate audio path on manifest row {index}")
            files.add(audio)
            # Every row's bytes are hashed (not only the selected split) so a copy cannot hide in the other split.
            digest = row["sha256"].strip().lower()
            if len(digest) != _SHA256_HEX_LEN or file_sha256(audio).lower() != digest:
                raise ValueError(f"Audio hash mismatch on manifest row {index}")
            if digest in digests:
                raise ValueError(f"Duplicate audio digest on manifest rows {digests[digest]} and {index}")
            digests[digest] = index
            if row_split != split:
                continue
            expected = row["expected_item"].strip()
            if not _cer_text(row["reference"]) or (expected and expected not in TARGET_ITEMS):
                raise ValueError(f"Invalid reference or expected item on manifest row {index}")
            rows.append({**row, "session": session, "audio": str(audio), "expected_item": expected})
    if not rows:
        raise ValueError(f"The manifest has no {split} examples")
    return rows


@contextmanager
def _isolated_data_dir(root: Path) -> Iterator[Path]:
    """Point ``FINDSEE_DATA_DIR`` at ``root`` for the block and restore the caller's value exactly."""
    previous = os.environ.get(_DATA_DIR_VAR)  # None means unset, and stays unset afterwards.
    os.environ[_DATA_DIR_VAR] = str(root)
    try:
        yield root
    finally:
        if previous is None:
            os.environ.pop(_DATA_DIR_VAR, None)
        else:
            os.environ[_DATA_DIR_VAR] = previous


def _seed(store: MemoryStore, script: dict, start: datetime) -> dict[str, str]:
    """Record every fixture capture with its annotation boxes and return item -> newest room.

    Each capture image is digest-checked, written as a JPEG into the isolated store and recorded with its
    ground-truth boxes as score-1.0 detections, back-dated by ``minutes_ago`` from ``start`` (UTC).
    """
    newest: dict[str, tuple[datetime, str]] = {}  # item -> (capture time, room) of its newest capture.
    for step in script["steps"]:
        if step["kind"] != "capture":
            continue  # The fixture's own questions are not used; the private recordings are the questions.
        image = script["images"][step["image"]]  # Annotation entry (file, sha256, objects).
        pixels = _detect_eval._read_image(image)  # BGR uint8 (H, W, 3); raises on a digest mismatch.
        taken_at = start - timedelta(minutes=step["minutes_ago"])
        path = _lastseen._write_snapshot(pixels, store.directory, taken_at)
        found = [Detection(label, 1.0, tuple(box)) for label, box in image["objects"]]
        store.record(Snapshot(path, taken_at, step["location"], _FIXTURE_CAMERA_ID), found)
        for detection in found:
            if detection.label not in newest or taken_at > newest[detection.label][0]:
                newest[detection.label] = (taken_at, step["location"])
    return {item: room for item, (_, room) in newest.items()}


def evaluate(rows: list[dict[str, str]], backend: _TimedBackend, output: Path,
             expected_rooms: dict[str, str]) -> dict:
    """Aggregate processing times and text, intent and location metrics without retaining transcripts or audio.

    ``expected_rooms`` maps each seeded item to the room of its newest fixture sighting; a question whose
    expected item is blank or unseeded is correct only when no sighting is answered.
    """
    controller = AppController(backend=backend)
    times = defaultdict(list)  # Stage name -> seconds per question.
    edits = characters = correct_asr = correct_reference = correct_location = hits = 0
    for row in rows:
        # Stage 1: recognition of the private recording.
        started = perf_counter()
        transcript = backend.transcribe_audio(row["audio"])
        recognized_at = perf_counter()
        # Stage 2: intent, lookup and description through the app controller. Unknown items and missing
        # sightings can skip stages, so each query starts with empty stage times.
        backend.lookup_seconds = backend.description_seconds = 0.0
        answer = controller.ask_mode1(transcript.text)
        answered_at = perf_counter()
        # Stage 3: speech synthesis to a WAV file (overwritten per question, deleted with the run folder).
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

        # Scoring: character errors on normalized text, intent from ASR and from the reference text, and
        # the answered room against the fixture's newest room for the expected item.
        reference = row["reference"]
        cer = compute_cer_details(_cer_text(reference), _cer_text(transcript.text))
        characters += cer["ref_len"]
        edits += cer["edit_distance"]
        expected = row["expected_item"] or None
        correct_asr += answer.query.item == expected
        correct_reference += parse_query(reference).item == expected
        answered_room = None if answer.sighting is None else answer.sighting.snapshot.location
        # Location credit requires the right item: a failed or wrong parse that also finds nothing must not count
        # as a correct "not found" (Gemini review, finding 3); same rule as Part A's last-seen accuracy.
        room_ok = answered_room == (expected_rooms.get(expected) if expected else None)
        item_ok = answer.query.item == expected
        correct_location += item_ok and room_ok
        hits += answer.sighting is not None

    latencies = times.pop("wav_ready")
    total = sum(latencies)
    return {
        "asr_cer": edits / characters,
        "intent_accuracy_asr": correct_asr / len(rows),
        "intent_accuracy_reference": correct_reference / len(rows),
        "location_accuracy": correct_location / len(rows),
        "lookup_hits": hits,
        "lookup_misses": len(rows) - hits,
        "wav_ready_median_seconds": median(latencies),
        "wav_ready_p90_seconds": quantiles(latencies, n=10, method="inclusive")[8] if len(latencies) > 1 else None,
        "p90_null_reason": "one_example" if len(latencies) == 1 else None,
        "processing_time_share": {stage: sum(values) / total for stage, values in times.items()},
    }


def run_dev(rows: list[dict[str, str]], *, model_dir: Path, vision_model: str | None,
            script_path: Path = SIGHTING_SCRIPT) -> tuple[dict, int]:
    """Evaluate ``rows`` against a fresh seeded store; return (metrics, number of fixture captures)."""
    script = _lastseen.load_script(script_path, image_root=REPO_ROOT)  # Validates the fixture, opens no image.
    scratch = REPO_ROOT / "work" / "tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    # ignore_cleanup_errors: a lingering SQLite handle on Windows must not hide the result.
    with TemporaryDirectory(prefix="voice-eval-", dir=scratch, ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        with _isolated_data_dir(root / "data"):
            start = datetime.now(timezone.utc)  # One fixed clock: seeded captures cannot expire mid-run.
            store = MemoryStore()  # Fresh index under <run>/data/runtime/.
            expected_rooms = _seed(store, script, start)
            backend = _TimedBackend(store, model_dir=model_dir, vision_model=vision_model, clock=lambda: start)
            metrics = evaluate(rows, backend, root / "answer.wav", expected_rooms)
    captures = sum(step["kind"] == "capture" for step in script["steps"])
    return metrics, captures


def main(argv: list[str] | None = None) -> int:
    """Print aggregate JSON and optionally write an immutable project result record."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, required=True, help="Private consented voice manifest")
    parser.add_argument("--split", choices=("dev", "test"), required=True)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--vision-model", help="Optional local Ollama vision tag with cloud disabled")
    # Record provenance explicitly because clean synthesized speech cannot measure elder speech quality.
    parser.add_argument("--synthetic", action="store_true", help="Mark all dev inputs as synthesized speech")
    parser.add_argument("--write-record", action="store_true")
    args = parser.parse_args(argv)
    # Checks that need no data come first: nothing is read for a refused run.
    if args.split == "test":
        parser.error("The test split is locked until the frozen E2 path with playback timing exists; use --split dev")
    if args.vision_model is not None:
        try:
            args.vision_model = check_vision_model(args.vision_model)
        except ValueError as exc:
            parser.error(f"--vision-model: {exc}")
    rows = _manifest(args.manifest, args.split)
    revision = get_git_revision()
    metrics, captures = run_dev(rows, model_dir=args.model_dir, vision_model=args.vision_model)
    if args.write_record:
        annotations = REPO_ROOT / json.loads(SIGHTING_SCRIPT.read_text(encoding="utf-8"))["annotations"]
        # Name only supported environments, never a user's absolute interpreter or private audio path.
        environment = {"findsee": "conda findsee", ".venv": ".venv"}.get(Path(sys.prefix).name, "unknown")
        provenance = "Synthetic speech only, no elder recordings. " if args.synthetic else ""
        path = write_record({
            "id": make_record_id("B", "voice"), "part": "B", "tier": "E1", "git_commit": revision,
            "machine": f"{platform.platform()}, {platform.processor()}, CPU ASR",
            "environment": f"{environment}, Python {platform.python_version()}, faster-whisper {version('faster-whisper')}, "
                           f"ctranslate2 {version('ctranslate2')}, av {version('av')}",
            # The private manifest is deliberately untracked. Only its digest identifies the exact input.
            "dataset": {"manifest": "<private manifest>", "manifest_git_blob": None,
                        "manifest_git_blob_null_reason": "private_untracked", "synthetic": args.synthetic,
                        "manifest_sha256": file_sha256(args.manifest), "split": args.split, "n": len(rows),
                        "session_count": len({row['session'] for row in rows}),
                        "sighting_fixture": {"script": SIGHTING_SCRIPT.relative_to(REPO_ROOT).as_posix(),
                                             "script_sha256": file_sha256(SIGHTING_SCRIPT),
                                             "annotations_sha256": file_sha256(annotations),
                                             "captures": captures}},
            "config": {"asr_model_dir": args.model_dir.name, "asr_weights_sha256": file_sha256(args.model_dir / "model.bin"),
                       "asr_language": "zh", "local_vision_model": args.vision_model},
            "metrics": metrics, "runs": 1,
            "limitations": provenance + "Measures WAV-ready time, not time to audible playback in the browser. First query may "
                           "include model loading. Answers come from a fresh store seeded with the committed "
                           "fixture sightings (4 of the 7 items; questions about the other 3 are expected "
                           "misses), not a home history. Description includes metadata and optional "
                           "VLM. CER compares scripts as recorded.",
            # The vision tag itself is in config; the command shows that the flag was used.
            "command": "python -m eval.eval_voice --manifest <private manifest> "
                       f"--split {args.split} --model-dir <local weights>"
                       + (" --vision-model <local tag>" if args.vision_model else "")
                       + (" --synthetic" if args.synthetic else "") + " --write-record",
        })
        print(path.name, file=sys.stderr)
    print(json.dumps(metrics, ensure_ascii=True, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

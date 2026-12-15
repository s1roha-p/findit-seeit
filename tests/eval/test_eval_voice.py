"""Contract tests for eval/eval_voice.py: split lock, manifest checks, isolation and the metrics it reports.

No microphone, Whisper weights or system voice are used: recognition returns the manifest reference text and
speech synthesis writes a placeholder file. Audio files are random bytes under a temporary private folder.
"""

import csv
import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import eval.eval_voice as ev
from findsee.mode1.memory import MemoryStore
from findsee.types import Detection, Snapshot, Transcript

_PHONE = "\u624b\u6a5f"  # Canonical item "phone".
_REMOTE = "\u9059\u63a7\u5668"  # Canonical item "remote".


def _write_manifest(private: Path, rows: list[dict]) -> Path:
    """Write each row's audio (bytes given in ``data``) and a manifest CSV; return the manifest path."""
    private.mkdir(parents=True, exist_ok=True)
    manifest = private / "voice.csv"
    fields = ["file", "session", "split", "sha256", "reference", "expected_item"]
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            audio = private / row["file"]
            audio.write_bytes(row["data"])
            digest = row.get("sha256", hashlib.sha256(row["data"]).hexdigest())
            writer.writerow({**{key: row[key] for key in fields if key in row}, "sha256": digest})
    return manifest


@pytest.fixture()
def private(monkeypatch, tmp_path) -> Path:
    """Operator data root under tmp_path; returns its private folder (where manifests must live)."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data" / "private"


@pytest.mark.parametrize("write_record", [False, True])
def test_test_split_is_refused_before_any_read(monkeypatch, private, write_record):
    """--split test exits with a usage error and never reads the manifest or loads a decoder (finding 1)."""
    manifest_calls, decoder_calls = [], []
    monkeypatch.setattr(ev, "_manifest", lambda *args: manifest_calls.append(args))
    monkeypatch.setattr(ev, "transcribe", lambda *args, **kwargs: decoder_calls.append(args), raising=False)
    monkeypatch.setattr(ev.VoiceBackend, "transcribe_audio", lambda self, path: decoder_calls.append(path))
    argv = ["--manifest", str(private / "voice.csv"), "--split", "test"] + (["--write-record"] if write_record else [])
    with pytest.raises(SystemExit) as stop:
        ev.main(argv)
    assert stop.value.code == 2
    assert manifest_calls == [] and decoder_calls == []


def test_cloud_vision_tag_is_refused_before_the_manifest(monkeypatch, private):
    """A cloud tag is a usage error before any data is read (finding 4)."""
    monkeypatch.setattr(ev, "_manifest", lambda *args: pytest.fail("manifest read"))
    with pytest.raises(SystemExit) as stop:
        ev.main(["--manifest", str(private / "voice.csv"), "--split", "dev", "--vision-model", "qwen:cloud"])
    assert stop.value.code == 2


def test_duplicate_audio_across_splits_is_refused(private):
    """The same bytes under another name and session in the other split are rejected (finding 1)."""
    same = b"RIFF same audio"
    manifest = _write_manifest(private, [
        {"file": "a.wav", "session": "s1", "split": "dev", "reference": "\u624b\u6a5f\u5728\u54ea",
         "expected_item": _PHONE, "data": same},
        {"file": "b.wav", "session": "s2", "split": "test", "reference": "\u624b\u6a5f\u5728\u54ea",
         "expected_item": _PHONE, "data": same},
    ])
    with pytest.raises(ValueError, match="Duplicate audio digest"):
        ev._manifest(manifest, "dev")


def test_digest_mismatch_in_the_other_split_is_refused(private):
    """Rows outside the selected split are hashed too, so a stale test-split digest cannot hide a copy."""
    manifest = _write_manifest(private, [
        {"file": "a.wav", "session": "s1", "split": "dev", "reference": "\u624b\u6a5f",
         "expected_item": _PHONE, "data": b"one"},
        {"file": "b.wav", "session": "s2", "split": "test", "reference": "\u624b\u6a5f",
         "expected_item": _PHONE, "data": b"two", "sha256": "0" * 64},
    ])
    with pytest.raises(ValueError, match="hash mismatch"):
        ev._manifest(manifest, "dev")


def _operator_sentinel() -> tuple[Path, int]:
    """Record an expired sighting in the operator store; return its JPEG path and the snapshot row count.

    A normal ``LocalBackend`` on this store would prune it (older than the 24 h retention window).
    """
    store = MemoryStore()
    taken = datetime.now(timezone.utc) - timedelta(days=3)
    path = store.directory / f"{taken:%Y%m%dT%H%M%S%fZ}_0.jpg"
    path.write_bytes(b"sentinel")
    store.record(Snapshot(path, taken, "\u5ba2\u5ef3", "0"), [Detection(_PHONE, 0.9, (1, 1, 5, 5))])
    with closing(sqlite3.connect(store.database)) as db:
        count = db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
    return path, count


def test_dev_run_is_isolated_and_scores_fixture_locations(monkeypatch, private, capsys):
    """A dev run answers from the seeded fixture, leaves the operator store untouched and reports hits.

    Finding 2: the sentinel snapshot and its database row survive; answers name the fixture's newest rooms.
    """
    sentinel, before = _operator_sentinel()
    manifest = _write_manifest(private, [
        {"file": "q1.wav", "session": "s1", "split": "dev", "reference": "\u6211\u7684\u624b\u6a5f\u5462",
         "expected_item": _PHONE, "data": b"q1"},
        {"file": "q2.wav", "session": "s1", "split": "dev", "reference": "\u9059\u63a7\u5668\u5728\u54ea",
         "expected_item": _REMOTE, "data": b"q2"},
        {"file": "q3.wav", "session": "s1", "split": "dev", "reference": "\u4eca\u5929\u5929\u6c23",
         "expected_item": "", "data": b"q3"},
    ])
    references = {str((private / name).resolve()): text for name, text in (
        ("q1.wav", "\u6211\u7684\u624b\u6a5f\u5462"), ("q2.wav", "\u9059\u63a7\u5668\u5728\u54ea"),
        ("q3.wav", "\u4eca\u5929\u5929\u6c23"))}
    # Perfect recognition and a placeholder WAV: the test checks plumbing, not model quality.
    monkeypatch.setattr(ev.VoiceBackend, "transcribe_audio", lambda self, path: Transcript(references[str(path)]))
    monkeypatch.setattr(ev, "speak", lambda text, out: Path(out).write_bytes(b"wav") and Path(out))

    assert ev.main(["--manifest", str(manifest), "--split", "dev"]) == 0
    metrics = ev.json.loads(capsys.readouterr().out)

    assert metrics["asr_cer"] == 0.0
    assert metrics["intent_accuracy_asr"] == metrics["intent_accuracy_reference"] == 1.0
    assert metrics["location_accuracy"] == 1.0
    assert (metrics["lookup_hits"], metrics["lookup_misses"]) == (2, 1)
    assert sentinel.read_bytes() == b"sentinel"
    with closing(sqlite3.connect(MemoryStore().database)) as db:
        assert db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == before
    assert ev.os.environ["FINDSEE_DATA_DIR"] == str(private.parent)  # Caller's value restored.


def test_synthetic_record_marks_private_inputs(private, monkeypatch):
    """Propagate synthetic provenance without publishing private paths or requiring live engines."""
    manifest = _write_manifest(private, [
        {"file": "q.wav", "session": "s1", "split": "dev", "reference": _PHONE,
         "expected_item": _PHONE, "data": b"synthetic"},
    ])
    (private / "model.bin").write_bytes(b"weights")  # Stand-in for the recorded weights digest.
    record = {}  # Capture the proposed write without creating a real result.
    monkeypatch.setattr(ev, "write_record", lambda data: record.update(data) or Path("example.json"))
    monkeypatch.setattr(ev, "run_dev", lambda *args, **kwargs: ({}, 1))  # Skip ASR and SAPI.
    monkeypatch.setattr(ev, "version", lambda name: "stub")  # CI has no optional voice dependencies.
    assert ev.main(["--manifest", str(manifest), "--split", "dev", "--model-dir", str(private),
                    "--synthetic", "--write-record"]) == 0
    assert record["dataset"]["synthetic"] is True
    assert record["dataset"]["manifest_git_blob"] is None
    assert "Synthetic" in record["limitations"] and "--synthetic" in record["command"]
    assert str(manifest) not in str(record)


def test_seed_reports_the_newest_room_per_item(tmp_path, monkeypatch):
    """_seed records every fixture capture and maps each item to the room of its newest capture."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    script = ev._lastseen.load_script(ev.SIGHTING_SCRIPT, image_root=ev.REPO_ROOT)
    start = datetime.now(timezone.utc)
    rooms = ev._seed(MemoryStore(), script, start)
    # Independent expectation from the script: smallest minutes_ago per item wins.
    newest = {}
    for step in script["steps"]:
        if step["kind"] == "capture":
            for label, _ in script["images"][step["image"]]["objects"]:
                if label not in newest or step["minutes_ago"] < newest[label][0]:
                    newest[label] = (step["minutes_ago"], step["location"])
    assert rooms == {label: room for label, (_, room) in newest.items()}
    assert _PHONE in rooms and _REMOTE in rooms


def test_surplus_cells_and_blank_paths_are_refused(private):
    """An unquoted comma that shifts columns, or an empty file name, is a clean ValueError (Gemini finding 5)."""
    private.mkdir(parents=True, exist_ok=True)
    (private / "a.wav").write_bytes(b"one")
    digest = hashlib.sha256(b"one").hexdigest()
    header = "file,session,split,sha256,reference,expected_item\n"
    shifted = private / "shifted.csv"
    # The reference "phone, where" holds an unquoted comma: one surplus cell on the row.
    shifted.write_text(header + f"a.wav,s1,dev,{digest},\u624b\u6a5f,\u5728\u54ea,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="surplus"):
        ev._manifest(shifted, "dev")
    blank = private / "blank.csv"
    blank.write_text(header + f",s1,dev,{digest},\u624b\u6a5f,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Blank audio path"):
        ev._manifest(blank, "dev")


def test_location_credit_requires_the_right_item(monkeypatch, private, capsys):
    """A question about an unseeded item that is misheard as nothing earns no location credit (finding 3)."""
    manifest = _write_manifest(private, [
        # "Where are my keys?" - keys are not in the fixture, so the right answer is a miss for the keys item.
        {"file": "k.wav", "session": "s1", "split": "dev", "reference": "\u6211\u7684\u9470\u5319\u5462",
         "expected_item": "\u9470\u5319", "data": b"k"},
    ])
    # Recognition returns unrelated words: no item parsed, nothing answered.
    monkeypatch.setattr(ev.VoiceBackend, "transcribe_audio", lambda self, path: Transcript("\u4eca\u5929"))
    monkeypatch.setattr(ev, "speak", lambda text, out: Path(out).write_bytes(b"wav") and Path(out))
    assert ev.main(["--manifest", str(manifest), "--split", "dev"]) == 0
    metrics = ev.json.loads(capsys.readouterr().out)
    assert metrics["intent_accuracy_asr"] == 0.0
    assert metrics["location_accuracy"] == 0.0

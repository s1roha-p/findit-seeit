"""Exercise the real Gradio scene callback offline with scripted detector misses."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from findsee.app import AppController, build_app, create_demo_controller
from findsee.config import DEFAULT_RETENTION_HOURS, ITEM_SYNONYMS
from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore
from findsee.types import Detection


@pytest.fixture(autouse=True)
def isolate_scene(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep runtime snapshots, SQLite and Gradio files inside per-test scratch."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "gradio"))
    monkeypatch.setenv("GRADIO_ANALYTICS_ENABLED", "False")


def test_scene_replays_real_photos_and_indexes_only_predictions() -> None:
    """Check lazy registration, two clicks, durable latest sightings and output resets."""
    # Read only the public script to establish the expected image and room sequence.
    root = Path(__file__).resolve().parents[2]
    script = json.loads((root / "tests/fixtures/mode1/lastseen_demo.json").read_text(encoding="utf-8"))
    captures = [step["capture"] for step in script["steps"] if "capture" in step]
    assert len(captures) == 5

    # Move the phone to the third frame, miss the remote entirely and invent keys.
    # In-frame pixel boxes and distinct scores let us verify exact database round trips.
    phone = Detection(ITEM_SYNONYMS["phone"], 0.91, (2, 3, 12, 14))
    keys = Detection(ITEM_SYNONYMS["keys"], 0.82, (3, 4, 14, 15))
    detector = Mock()
    detector.detect.side_effect = [[phone], [keys], [phone], [], []] * 2
    # Observe every capture, including empty frames, while preserving real writes.
    store = MemoryStore()
    record = Mock(wraps=store.record)
    store.record = record
    backend = LocalBackend(store, detector=detector)
    demo = build_app(controller=AppController(backend=backend))
    event, = [entry for entry in demo.fns.values() if getattr(entry.fn, "__name__", "") == "load_demo_scene"]
    assert not event.inputs
    # Status, table, four answer outputs, then the upload-deletion selector and its confirmation box.
    assert len(event.outputs) == 8
    detector.detect.assert_not_called()
    record.assert_not_called()

    for click in (1, 2):
        # Each click replays all five images and invalidates any previous answer and handoff.
        status, rows, *cleared, picker, confirm = event.fn()
        assert cleared == ["", None, None, ""]
        # The scene frames are manual ("web") captures: each click adds five deletable entries and
        # unticks the delete confirmation.
        assert len(picker.choices) == click * 5 and confirm is False
        assert "5" in status and phone.label in status and keys.label in status
        assert any(mark in status for mark in ("?", "\uff1f", "\u54ea"))
        assert detector.detect.call_count == record.call_count == click * 5

        # Check chronological order within each replay and survival through normal retention.
        snapshots = [call.args[0] for call in record.call_args_list[-5:]]
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=DEFAULT_RETENTION_HOURS)
        times = [snapshot.taken_at for snapshot in snapshots]
        assert cutoff < times[0] < times[1] < times[2] < times[3] < times[4] <= now
        assert [snapshot.location for snapshot in snapshots] == [step["location"] for step in captures]
        # Compare small BGR thumbnails to tolerate JPEG re-encoding while detecting image swaps.
        for step, call in zip(captures, detector.detect.call_args_list[-5:]):
            expected = cv2.imread(str(root / step["image"]))
            actual = call.args[0]
            assert expected is not None
            thumbnails = [cv2.resize(image, (16, 16), interpolation=cv2.INTER_AREA) for image in (expected, actual)]
            assert cv2.absdiff(*thumbnails).mean() < 5

        # A fresh connection must return the detector's latest hits, including the unexpected keys.
        reopened = LocalBackend(MemoryStore())
        assert rows == reopened.recent_sightings()
        assert [row[:2] for row in rows] == [[phone.label, snapshots[2].location], [keys.label, snapshots[1].location]]
        assert reopened.last_seen(ITEM_SYNONYMS["remote"]) is None
        assert all(snapshot.path.is_file() for snapshot in snapshots)
        for detection, index in ((phone, 2), (keys, 1)):
            result = reopened.last_seen(detection.label)
            assert result is not None
            sighting, _ = result
            assert sighting.detection == detection
            assert sighting.snapshot == snapshots[index]


def test_stub_has_no_scene_loader() -> None:
    """The offline stub must never expose the local scene indexing action."""
    demo = build_app(controller=create_demo_controller())
    assert all(getattr(entry.fn, "__name__", "") != "load_demo_scene" for entry in demo.fns.values())

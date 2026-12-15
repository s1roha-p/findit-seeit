"""Headless regressions for Mode 1 photo submission, review, and periodic capture."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, call

import gradio as gr
import numpy as np
import pytest

from findsee.config import ITEM_SYNONYMS
from findsee.mode1 import __main__ as cli
from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore
from findsee.mode1.ui import build_memory_panel
from findsee.types import Detection, Snapshot


# Use canonical labels, in-frame boxes, and scores that render as whole percentages.
CUP = Detection(ITEM_SYNONYMS["cup"], 0.91, (2, 3, 12, 14))
KEYS = Detection(ITEM_SYNONYMS["keys"], 0.75, (3, 4, 14, 15))


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MemoryStore:
    """Keep JPEGs, SQLite files, and Gradio paths inside the test scratch directory."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "gradio"))
    return MemoryStore()


@pytest.fixture
def rgb() -> np.ndarray:
    """Return a 24-by-32 uint8 RGB image with unequal red and blue channels."""
    return np.full((24, 32, 3), (210, 90, 30), dtype=np.uint8)


def _photo_callback(backend: LocalBackend):
    """Get the registered submit callback without launching Gradio or making HTTP requests."""
    with gr.Blocks(analytics_enabled=False) as demo:
        # These stand in for Part D's answer text, image, saved answer, and handoff status.
        answer_outputs = [gr.Textbox(), gr.Image(), gr.State(), gr.Textbox()]
        build_memory_panel(demo, backend, answer_outputs)
    # Select by callback name: the delete-selected action also has two inputs (selector, confirmation).
    return next(event.fn for event in demo.fns.values() if getattr(event.fn, "__name__", "") == "index_photo")


def test_submit_photo_saves_and_indexes_decoded_bgr(store: MemoryStore, rgb: np.ndarray) -> None:
    """Submit RGB pixels, then reopen the store and retrieve the same pixels used for detection."""
    # Inject inference while preserving real JPEG encoding and SQLite persistence.
    detector = Mock()
    detector.detect.return_value = [CUP]
    submit = _photo_callback(LocalBackend(store, detector=detector))
    message, rows, *cleared, picker, confirm = submit(rgb, "  kitchen  ")

    # The response refreshes the table and clears the photo, answer, and handoff outputs.
    assert CUP.label in message
    assert cleared == [None, "", None, None, ""]
    # The new capture is offered for deletion at once, and the delete confirmation is unticked.
    assert [value for _, value in picker.choices] == [path.name for path in store.directory.glob("*.jpg")]
    assert confirm is False
    reopened = LocalBackend(MemoryStore())
    result = reopened.last_seen(CUP.label)
    assert result is not None
    sighting, bgr = result
    assert sighting.detection == CUP
    assert sighting.snapshot.location == "kitchen"
    assert sighting.snapshot.camera_id == "web"
    assert sighting.snapshot.path.parent == store.directory
    assert rows == reopened.recent_sightings()
    assert rows[0][:2] == [CUP.label, "kitchen"]
    assert rows[0][3:] == ["\u7167\u7247\u4e0a\u50b3", "91%"]

    # JPEG rounding may shift a channel by a few levels. Inference sees the stored decode exactly.
    detector.detect.assert_called_once()
    np.testing.assert_array_equal(detector.detect.call_args.args[0], bgr)
    assert bgr.shape == rgb.shape and bgr.dtype == np.uint8
    np.testing.assert_allclose(bgr[0, 0], [30, 90, 210], atol=4, rtol=0)


def test_recent_sightings_only_shows_latest_row_per_item(store: MemoryStore) -> None:
    """Order distinct retained items by time and label both camera and photo rows."""
    # Space records by whole minutes so their order does not depend on clock resolution.
    now = datetime.now(timezone.utc)
    older_cup = Snapshot(store.directory / "older.jpg", now - timedelta(minutes=2), "hall", "0")
    camera_keys = Snapshot(store.directory / "camera.jpg", now - timedelta(minutes=1), "desk", "0")
    web_cup = Snapshot(store.directory / "web.jpg", now, "kitchen", "web")
    for snapshot, detection in ((web_cup, CUP), (older_cup, CUP), (camera_keys, KEYS)):
        # Placeholder files make any accidental JPEG read by the summary fail visibly.
        snapshot.path.touch()
        store.record(snapshot, [detection])

    assert LocalBackend(store).recent_sightings() == [
        [CUP.label, "kitchen", now.astimezone().strftime("%m/%d %H:%M:%S"), "\u7167\u7247\u4e0a\u50b3", "91%"],
        [KEYS.label, "desk", camera_keys.taken_at.astimezone().strftime("%m/%d %H:%M:%S"), "\u651d\u5f71\u6a5f", "75%"],
    ]


@pytest.mark.parametrize("missing", ["photo", "room"])
def test_submit_rejects_missing_input(store: MemoryStore, rgb: np.ndarray, missing: str) -> None:
    """Missing photos and whitespace-only room names stop before indexing."""
    detector = Mock()
    submit = _photo_callback(LocalBackend(store, detector=detector))
    # Keep the other field valid so each case proves an independent guard.
    args = (None, "desk") if missing == "photo" else (rgb, " \t ")
    with pytest.raises(gr.Error):
        submit(*args)
    detector.detect.assert_not_called()
    assert not list(store.directory.glob("*.jpg"))


def test_submit_no_hits_keeps_previous_sighting(store: MemoryStore, rgb: np.ndarray) -> None:
    """Save a no-hit photo and retain the previous positive sighting in the table."""
    # One prior hit and one empty result distinguish status from the existing table contents.
    detector = Mock()
    detector.detect.side_effect = [[CUP], []]
    submit = _photo_callback(LocalBackend(store, detector=detector))
    _, previous_rows, *_ = submit(rgb, "kitchen")
    message, rows, *cleared, picker, _ = submit(rgb, "hall")
    assert "\u672a\u5075\u6e2c\u5230" in message
    assert rows == previous_rows and rows[0][:2] == [CUP.label, "kitchen"]
    assert cleared == [None, "", None, None, ""]
    assert len(list(store.directory.glob("*.jpg"))) == 2
    # The empty capture is deletable too; it lists "no item detected" and the earlier capture is kept.
    assert len(picker.choices) == 2 and picker.choices[0][0].endswith("\u672a\u5075\u6e2c\u5230\u7269\u54c1")


def test_capture_loop_retries_and_stops(caplog: pytest.LogCaptureFixture) -> None:
    """Advance two synthetic timer ticks and prove the stop signal prevents a third capture."""
    # The fake wait records status at each boundary and returns true on shutdown.
    backend = Mock(camera_status="starting")
    detector = Mock()
    backend.capture_once.side_effect = [OSError("camera disconnected"), 2]
    statuses = []
    stop = Mock()

    def wait(seconds: int) -> bool:
        """Record the status visible during the wait and signal stop on the third call."""
        assert seconds == 5
        statuses.append(backend.camera_status)
        return len(statuses) == 3

    stop.wait.side_effect = wait
    cli._capture_loop(backend, detector, 1, "desk", 5, stop)
    assert backend.capture_once.call_args_list == [call(detector, 1, "desk")] * 2
    assert "Scheduled camera capture failed" in caplog.text
    assert statuses[0] == "starting"
    assert "5 \u79d2\u5f8c\u91cd\u8a66" in statuses[1]
    assert "2 \u500b\u7269\u54c1" in statuses[2]
    assert backend.camera_status == statuses[2]


@pytest.mark.parametrize("launch_fails", [False, True])
def test_timed_cli_stops_worker_on_launch_exit(
    monkeypatch: pytest.MonkeyPatch, launch_fails: bool,
) -> None:
    """Require the CLI to signal and join its worker after normal exit or a launch failure."""
    # One mock records lifecycle ordering without creating a thread or opening a device.
    lifecycle = Mock()
    backend = Mock()
    backend.capture_once.return_value = 2
    monkeypatch.setattr(cli, "Detector", Mock())
    monkeypatch.setattr(cli, "MemoryStore", Mock())
    monkeypatch.setattr(cli, "LocalBackend", Mock(return_value=backend))
    monkeypatch.setattr(cli, "Thread", Mock(return_value=lifecycle.worker))
    monkeypatch.setattr(cli, "Event", Mock(return_value=lifecycle.stop))
    monkeypatch.setattr(cli, "launch_app", lifecycle.launch)
    args = ["--camera", "0", "--location", "desk", "--interval-seconds", "5"]

    if launch_fails:
        lifecycle.launch.side_effect = RuntimeError("launch failed")
        with pytest.raises(RuntimeError, match="launch failed"):
            cli.main(args)
    else:
        lifecycle.launch.return_value = 0
        assert cli.main(args) == 0

    # Assert lifecycle order while leaving argument validation to its own test.
    assert [entry[0] for entry in lifecycle.mock_calls] == ["worker.start", "launch", "stop.set", "worker.join"]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--location", "desk"], "--location requires --camera"),
        (["--camera", "0"], "non-empty --location"),
        (["--camera", "0", "--location", " "], "non-empty --location"),
        (["--camera", "-1", "--location", "desk"], "non-negative --camera"),
        (["--interval-seconds", "5"], "--interval-seconds requires --camera"),
        (["--camera", "0", "--location", "desk", "--interval-seconds", "0"], "positive number of seconds"),
        (["--port", "0"], "--port must be in 1..65535"),
        (["--port", "65536"], "--port must be in 1..65535"),
    ],
)
def test_cli_rejects_invalid_options_before_side_effects(
    args: list[str], message: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Reject invalid camera, interval, and port options before initializing local resources."""
    # A single mock detects model, database, and server initialization attempts.
    initialize = Mock(side_effect=AssertionError("invalid options attempted initialization"))
    for name in ("Detector", "MemoryStore", "launch_app", "Thread"):
        monkeypatch.setattr(cli, name, initialize)
    with pytest.raises(SystemExit) as error:
        cli.main(args)
    assert error.value.code == 2
    assert message in capsys.readouterr().err
    initialize.assert_not_called()

"""Synthetic Mode 1 integration checks with no real camera or downloaded models."""

from datetime import datetime, timedelta, timezone
import os  # Real model regression is opt-in even on machines with local weights.
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import gradio as gr  # Compare idle timer outputs with the public no-update sentinel.
import numpy as np
import pytest

from findsee.app.controller import AppController
from findsee.app.main import build_app  # Exercise the timer callback without starting a server.
from findsee.config import TARGET_ITEMS
from findsee.mode1 import __main__ as cli
from findsee.mode1 import capture, detect
from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore
from findsee.types import Detection, Snapshot


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MemoryStore:
    """Keep all test JPEGs, SQLite files and write-ahead logs under pytest scratch."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    return MemoryStore()


@pytest.fixture
def camera(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Stand in for one local camera with a small textured BGR frame."""
    device = Mock()
    device.isOpened.return_value = True
    frame = np.random.default_rng(12).integers(0, 256, (80, 120, 3), dtype=np.uint8)
    device.read.return_value = (True, frame)
    monkeypatch.setattr(cv2, "VideoCapture", Mock(return_value=device))
    return device


def test_capture_detection_memory_and_handoff(store: MemoryStore, camera: Mock) -> None:
    """Exercise real JPEG and SQLite I/O, class mapping, annotation and the Mode 2 crop."""
    model = Mock()
    # One clipped bag, one low-confidence item, and one box outside the camera frame.
    boxes = SimpleNamespace(
        xyxy=np.array([[-1.2, 12.9, 55.4, 69.8], [1, 2, 30, 40], [130, 20, 160, 50]]),
        conf=np.array([0.91, 0.12, 0.8]),
        cls=np.array([1, 0, 2]),
    )
    model.predict.return_value = [SimpleNamespace(boxes=boxes)]
    detector = detect.Detector(model=model)
    assert model.set_classes.call_args.args[0][1] == "prescription medicine bag"
    assert LocalBackend(store).capture_once(detector, 0, "kitchen") == 1
    camera.release.assert_called_once()

    # Reopen the store as the next UI process would, without constructing any model.
    controller = AppController(backend=LocalBackend(MemoryStore()))
    answer = controller.ask_mode1("Where is the drug bag?")
    assert not answer.is_stub and "kitchen" in answer.answer_text
    assert answer.sighting.detection == Detection(TARGET_ITEMS[1], 0.91, (0, 12, 56, 70))
    assert answer.sighting.snapshot.path.is_file()
    assert np.array_equal(answer.source_bgr, model.predict.call_args.kwargs["source"])
    # One physical remote must not displace the phone by winning a second label.
    assert model.predict.call_args.kwargs["agnostic_nms"] is True
    assert not np.array_equal(answer.source_bgr, answer.annotated_bgr)
    result = controller.handoff_to_mode2(answer)
    assert result.enhanced_bgr.shape == result.cropped_bgr.shape
    assert controller.ask_mode1("\u85e5\u888b").sighting == answer.sighting
    assert controller.ask_mode1("keys").sighting is None
    assert controller.ask_mode1("monkey").query.item is None


def test_detect_score_threshold_override() -> None:
    """Pass an explicit floor to the model, keep the default otherwise and reject invalid floors."""
    model = Mock()
    # Two boxes on a 40x40 frame: 0.12 passes only the low evaluation floor, 0.5 passes both.
    boxes = SimpleNamespace(
        xyxy=np.array([[1, 2, 30, 35], [5, 5, 20, 20]]), conf=np.array([0.12, 0.5]), cls=np.array([5, 6]),
    )
    model.predict.return_value = [SimpleNamespace(boxes=boxes)]
    detector = detect.Detector(model=model)
    frame = np.zeros((40, 40, 3), dtype=np.uint8)  # Minimal valid uint8 BGR image.
    # Default call keeps the app operating threshold (0.30) and drops the 0.12 box.
    assert [d.score for d in detector.detect(frame)] == [0.5]
    assert model.predict.call_args.kwargs["conf"] == pytest.approx(0.30)
    # The evaluation floor reaches the model and returns both boxes.
    assert [d.score for d in detector.detect(frame, score_threshold=0.05)] == [0.12, 0.5]
    assert model.predict.call_args.kwargs["conf"] == pytest.approx(0.05)
    # Out-of-range, non-finite and bool floors fail before inference.
    calls = model.predict.call_count
    for bad in (0, -0.1, 1.5, float("nan"), True, "0.3"):
        with pytest.raises(ValueError):
            detector.detect(frame, score_threshold=bad)
    assert model.predict.call_count == calls


def test_clip_verifier_relabels_only_confident_disagreements() -> None:
    """The optional CLIP re-check keeps boxes and scores and changes a label only at >= min_prob."""
    remote, phone = TARGET_ITEMS[2], TARGET_ITEMS[5]  # Canonical labels in TARGET_ITEMS order.
    # Fake classifier: the left half of the frame looks like a remote (0.95), the right half is unsure (0.6).
    def classify(crop: np.ndarray) -> np.ndarray:
        probs = np.zeros(len(TARGET_ITEMS))
        probs[2] = 0.95 if crop.mean() > 100 else 0.6
        probs[5] = 1 - probs[2]
        return probs
    frame = np.zeros((40, 80, 3), dtype=np.uint8)
    frame[:, :40] = 200  # Bright left half -> confident "remote".
    verifier = detect.ClipVerifier(TARGET_ITEMS, classify=classify)
    dets = [Detection(phone, 0.8, (0, 0, 40, 40)), Detection(phone, 0.7, (40, 0, 80, 40)),
            Detection(remote, 0.5, (0, 0, 30, 30))]
    out = verifier.relabel(frame, dets)
    # Confident disagreement is relabelled; an unsure one and an agreeing one are kept as they were.
    assert out == [Detection(remote, 0.8, (0, 0, 40, 40)), dets[1], dets[2]]
    # Wired into Detector.detect after thresholding; no verifier keeps the original label.
    model = Mock()
    boxes = SimpleNamespace(xyxy=np.array([[0, 0, 40, 40]]), conf=np.array([0.8]), cls=np.array([5]))
    model.predict.return_value = [SimpleNamespace(boxes=boxes)]
    assert detect.Detector(model=model, verifier=verifier).detect(frame)[0].label == remote
    assert detect.Detector(model=model).detect(frame)[0].label == phone
    with pytest.raises(ValueError):
        detect.ClipVerifier(TARGET_ITEMS, classify=classify, min_prob=0)


def test_clip_rescue_confirms_only_confident_low_score_boxes() -> None:
    """Low-score boxes become detections only when CLIP is confident; the rest keep raw scores.

    Fake model output (all labelled keys, class 3): a strong box 0.8, a weak box 0.05 over a bright
    patch CLIP calls glasses at 0.97, a weak box 0.04 over a dark patch CLIP is unsure about, and a weak
    0.03 duplicate of the strong box.
    """
    glasses, keys = TARGET_ITEMS[0], TARGET_ITEMS[3]  # Canonical labels in TARGET_ITEMS order.

    def classify(crop: np.ndarray) -> np.ndarray:
        """Bright crop -> glasses 0.97; anything else -> keys 0.6 (unsure)."""
        probs = np.zeros(len(TARGET_ITEMS))
        if crop.mean() > 100:
            probs[0], probs[3] = 0.97, 0.03
        else:
            probs[3], probs[0] = 0.6, 0.4
        return probs

    frame = np.zeros((40, 120, 3), dtype=np.uint8)
    frame[:, 40:80] = 200  # Bright middle patch.
    model = Mock()
    boxes = SimpleNamespace(
        xyxy=np.array([[0, 0, 40, 40], [40, 0, 80, 40], [80, 0, 120, 40], [0, 0, 39, 40]]),
        conf=np.array([0.8, 0.05, 0.04, 0.03]), cls=np.array([3, 3, 3, 3]),
    )
    model.predict.return_value = [SimpleNamespace(boxes=boxes)]
    rescue = detect.ClipRescue(TARGET_ITEMS, classify=classify)
    det = detect.Detector(model=model, rescue=rescue)
    # App threshold: the strong box plus the rescued glasses (score = CLIP probability).
    assert det.detect(frame) == [Detection(keys, 0.8, (0, 0, 40, 40)), Detection(glasses, 0.97, (40, 0, 80, 40))]
    assert model.predict.call_args.kwargs["conf"] == detect.RESCUE_FLOOR  # Band requested from the model.
    # Evaluation floor 0.035: unconfirmed raw candidates above it remain with their raw scores.
    low = det.detect(frame, score_threshold=0.035)
    assert Detection(keys, 0.04, (80, 0, 120, 40)) in low and len(low) == 3
    # Without a rescue the old behaviour holds.
    assert detect.Detector(model=model).detect(frame) == [Detection(keys, 0.8, (0, 0, 40, 40))]
    for bad in ({"min_prob": 0}, {"floor": 0.3}, {"max_candidates": 0}):
        with pytest.raises(ValueError):
            detect.ClipRescue(TARGET_ITEMS, classify=classify, **bad)


def test_camera_table_refreshes_on_new_capture(store: MemoryStore, camera: Mock) -> None:
    """Update each browser once per camera revision even when the item count stays constant."""
    backend = LocalBackend(store)
    backend.camera_status = "active"
    detector = Mock()
    detector.detect.return_value = [Detection(TARGET_ITEMS[0], 0.9, (5, 5, 25, 25))]
    app = build_app(controller=AppController(backend=backend))
    # Use the callback wired into the actual timer with a synthetic per-browser state.
    tick = next(event.fn for event in app.fns.values() if event.api_name == "read_camera_status")
    backend.capture_once(detector, 0, "Desk")
    status, rows, revision = tick(-1)
    assert status == "active" and rows[0][1] == "Desk"
    assert tick(revision)[1] == gr.skip()
    backend.capture_once(detector, 0, "Hall")
    assert tick(revision)[1][0][1] == "Hall"
    assert camera.release.call_count == 2


@pytest.mark.skipif(os.getenv("FINDSEE_TEST_WORLD") != "1", reason="requires local YOLO-World and CLIP")
def test_synthetic_desk_with_local_weights(store: MemoryStore) -> None:
    """Check the real model on a synthetic phone (left) and remote (right) after JPEG storage."""
    scene = Path(__file__).parents[1] / "fixtures" / "mode1" / "desk.png"
    # Decode from bytes to support non-ASCII Windows checkout paths.
    frame = cv2.imdecode(np.frombuffer(scene.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    backend = LocalBackend(store)
    backend.index_photo(frame, "Desk")
    controller = AppController(backend=backend)

    # The original failure returned the right-hand remote for both queries.
    phone = controller.ask_mode1("phone")
    remote = controller.ask_mode1("remote")
    assert phone.sighting is not None and remote.sighting is not None
    left, _, right, _ = phone.sighting.detection.box
    assert left < 275 < right < 450
    left, _, right, _ = remote.sighting.detection.box
    assert 500 < left < 630 < right


def test_index_order_retries_and_expiration(store: MemoryStore) -> None:
    """Sort by UTC capture time, keep confidence as a tie-breaker and prune empty captures."""
    now = datetime.now(timezone.utc)
    newer = Snapshot(store.directory / "second.jpg", now, "hall", "1")
    older_time = (now - timedelta(minutes=2)).astimezone(timezone(timedelta(hours=8)))
    older = Snapshot(store.directory / "first.jpg", older_time, "desk", "0")
    for snapshot in (newer, older):
        snapshot.path.write_bytes(b"placeholder")
    low = Detection("cup", 0.5, (0, 0, 12, 12))
    high = Detection("cup", 0.95, (2, 2, 16, 16))
    store.record(newer, [low])
    store.record(older, [high])
    assert store.last_seen("cup").snapshot == newer
    store.record(newer, [low, high])
    assert store.last_seen("cup").detection == high
    store.record(newer, [])
    assert store.last_seen("cup").snapshot == older
    assert store.prune(now) == 1
    assert newer.path.exists() and not older.path.exists()
    assert store.last_seen("cup") is None
    assert store.prune(now + timedelta(seconds=1)) == 1
    assert store.prune(now + timedelta(seconds=1)) == 0


def test_retry_failed_prune(store: MemoryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    """A temporarily locked JPEG remains hidden and is removed on the next prune.

    Round A2 (LANES 1R): the locked file no longer raises, because every lookup prunes first and one
    locked file used to break all queries; it is logged, not counted, and kept as a retry marker.
    """
    cutoff = datetime.now(timezone.utc)
    snapshot = Snapshot(store.directory / "old.jpg", cutoff - timedelta(days=2), "desk", "0")
    snapshot.path.touch()
    store.record(snapshot, [Detection("cup", 0.7, (0, 0, 10, 10))])
    with monkeypatch.context() as blocked:
        blocked.setattr(Path, "unlink", Mock(side_effect=PermissionError("locked")))
        # Nothing could be deleted, so nothing is counted, and the error does not escape.
        assert store.prune(cutoff) == 0
    assert snapshot.path.exists()
    assert store.last_seen("cup") is None
    assert store.prune(cutoff) == 1 and not snapshot.path.exists()


def test_backend_retention_uses_injected_clock(store: MemoryStore) -> None:
    """Codex review C-A3 #3: retention follows the injected clock, so evaluations do not depend on CPU speed."""
    fixed = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)  # Evaluation reference time.
    snapshot = Snapshot(store.directory / "old.jpg", fixed - timedelta(minutes=1439), "desk", "0")
    snapshot.path.write_bytes(b"placeholder")
    store.record(snapshot, [Detection("cup", 0.7, (0, 0, 10, 10))])
    # 1439 minutes old against the fixed clock: inside the 24-hour window, kept.
    assert LocalBackend(store, clock=lambda: fixed).prune_expired() == 0
    assert snapshot.path.exists()
    # Two minutes later the same capture is past the window; the backend prunes it when it starts.
    LocalBackend(store, clock=lambda: fixed + timedelta(minutes=2))
    assert not snapshot.path.exists()


def test_reject_unmanaged_image(store: MemoryStore) -> None:
    """Only runtime snapshot JPEGs may be registered for future cleanup."""
    other = store.directory.parent / "unmanaged.jpg"
    other.touch()
    with pytest.raises(ValueError, match="directory"):
        store.record(Snapshot(other, datetime.now(timezone.utc), "desk", "0"), [])
    assert other.exists()


def test_capture_failure_cleanup(store: MemoryStore, camera: Mock) -> None:
    """A failed model cannot leave an unindexed JPEG behind."""
    detector = Mock()
    detector.detect.side_effect = RuntimeError("model failed")
    with pytest.raises(RuntimeError, match="model failed"):
        LocalBackend(store).capture_once(detector, 0, "hall")
    assert not list(store.directory.glob("*.jpg"))
    camera.release.assert_called_once()


def test_camera_read_failure(store: MemoryStore, camera: Mock) -> None:
    """Release failed camera handles without creating a snapshot."""
    camera.read.return_value = (False, None)
    with pytest.raises(RuntimeError, match="read camera"):
        capture.take_snapshot("0", "desk")
    camera.release.assert_called_once()
    assert not list(store.directory.glob("*.jpg"))


def test_missing_weights_fail_before_camera(store: MemoryStore, camera: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    """An absent model is an actionable error before capture or automatic download."""
    monkeypatch.setattr(detect, "MODELS_DIR", store.directory / "absent")
    with pytest.raises(FileNotFoundError, match="yolov8s-worldv2"):
        cli.main(["--camera", "0", "--location", "desk"])
    cv2.VideoCapture.assert_not_called()


def test_viewer_requires_no_model_or_camera(store: MemoryStore, camera: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    """The default Mode 1 entry point can browse an empty database offline."""
    launch = Mock(return_value=0)
    monkeypatch.setattr(cli, "launch_app", launch)
    assert cli.main(["--port", "7863"]) == 0
    assert launch.call_args.args == (["--port", "7863"],)
    assert not launch.call_args.kwargs["controller"].is_stub
    cv2.VideoCapture.assert_not_called()

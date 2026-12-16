"""Synthetic camera and browser previews with no hardware, weights or persistent store."""

from datetime import datetime, timedelta, timezone  # Fixed retention boundary independent of wall time.
from pathlib import Path  # Synthetic snapshot metadata only.
from unittest.mock import Mock

import numpy as np
import pytest

from findsee.config import DEFAULT_RETENTION_HOURS, TARGET_ITEMS
from findsee.mode1 import backend
from findsee.types import Detection, Snapshot

TAKEN = datetime(2026, 12, 15, 23, 30, tzinfo=timezone.utc)  # Crosses midnight in Taiwan.


def test_browser_preview_geometry_and_privacy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Check both boxes, numbered captions, RGB order and the transient browser path."""
    # Two distant targets on a uniform BGR field make exact half-size boundary checks possible.
    frame = np.full((1080, 1920, 3), (17, 43, 101), np.uint8)
    items = [Detection(TARGET_ITEMS[0], 0.91, (200, 200, 600, 600)),
             Detection("<script>private/name", 0.42, (1000, 400, 1920, 1080))]
    store, detector = Mock(), Mock()  # No camera, model or database side effects.
    local = backend.LocalBackend(store, clock=lambda: TAKEN)
    store.reset_mock()  # Ignore normal startup pruning only.
    factory = Mock(return_value=detector)
    monkeypatch.setattr(backend, "Detector", factory)
    camera = Mock(side_effect=AssertionError("unexpected camera read"))
    monkeypatch.setattr(backend, "take_snapshot", camera)

    def detect(image: np.ndarray) -> list[Detection]:
        """Check inference happens under the shared lock on unscaled pixels."""
        assert local._inference_lock.locked() and image is frame
        return items

    detector.detect.side_effect = detect
    rgb, text = local.preview_frame(frame)
    assert rgb.shape == (540, 960, 3) and rgb.dtype == np.uint8
    assert tuple(rgb[0, 0]) == (101, 43, 17)  # Untouched background in RGB order.
    assert np.all(frame == (17, 43, 101))  # No drawing on the original.
    for x, y in [(100, 200), (299, 200), (500, 300), (959, 539)]:
        assert tuple(rgb[y, x]) == (255, 235, 0)  # Yellow edges reach the last valid pixel.
    for x, y in [(100, 100), (500, 200)]:
        badge = rgb[y - 25:y - 5, x:x + 25]  # Inside each black badge, above its box.
        assert np.any(np.all(badge == 0, axis=2)) and badge[:, :, 0].max() == 255
    assert text.splitlines() == [TAKEN.astimezone().strftime("%Y/%m/%d %H:%M:%S"),
                                 f"1. {TARGET_ITEMS[0]}  91%", "2. \u7269\u54c1  42%"]
    factory.assert_called_once_with(device="cpu")  # Only the CLI opts into automatic GPU selection.
    detector.detect.assert_called_once_with(frame)
    camera.assert_not_called()
    assert not store.mock_calls and local.camera_revision == 0 and local.camera_preview is None


def test_shared_corner_badges() -> None:
    """Keep both numbers visible when two detections start at the same pixel."""
    frame = np.full((180, 240, 3), 80, np.uint8)  # Grey background distinct from badge and digits.
    items = [Detection(TARGET_ITEMS[i], 0.8, (40, 60, 120 + i * 50, 150)) for i in range(2)]
    single, _ = backend._camera_overlay(frame, items[:1], TAKEN)
    both, _ = backend._camera_overlay(frame, items, TAKEN)
    # Compare above the shared edge. The first glyph survives and a second appears on its right.
    assert np.array_equal(single[35:55, 40:65], both[35:55, 40:65])
    assert both[35:55, 70:95, 0].max() == 255


def test_capture_preview_lifecycle(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    """Only committed camera captures replace the preview, even when rendering fails."""
    # Every camera call supplies a virtual JPEG. Read back distinct BGR pixels for each successful tick.
    snapshot = Snapshot(Path("private-name.jpg"), TAKEN, "private-room", "private-device")
    camera = Mock(return_value=snapshot)
    monkeypatch.setattr(backend, "take_snapshot", camera)
    frame = np.full((120, 180, 3), (9, 44, 81), np.uint8)
    read = Mock(return_value=frame)
    monkeypatch.setattr(backend, "read_snapshot", read)
    store, detector, clock = Mock(), Mock(), Mock(return_value=TAKEN)
    local = backend.LocalBackend(store, detector=detector, clock=clock)
    assert local.camera_preview is None
    items = [Detection(TARGET_ITEMS[1], 0.8, (10, 20, 100, 110))]
    detector.detect.return_value = items
    assert local.capture_once(detector, 0, snapshot.location) == 1
    camera.assert_called_once_with(0, snapshot.location)
    read.assert_called_once_with(snapshot)
    detector.detect.assert_called_once_with(frame)
    store.record.assert_called_once_with(snapshot, items)
    first = local.camera_preview
    assert first is not None and "private" not in first[1] and TARGET_ITEMS[1] in first[1]

    # A browser request cannot replace the retained frame. A committed empty tick must replace it.
    detector.detect.return_value = []
    local.preview_frame(frame)
    assert local.camera_preview is first
    read.return_value = frame + 1
    assert local.capture_once(detector, 0, snapshot.location) == 0
    rgb, text = local.camera_preview
    assert np.array_equal(rgb, read.return_value[:, :, ::-1])
    assert "\u6c92\u6709\u5075\u6e2c\u5230\u7269\u54c1" in text and local.camera_revision == 2

    # At expiry even an idle camera must release the preview, including after a clock correction.
    clock.return_value = TAKEN + timedelta(hours=DEFAULT_RETENTION_HOURS)
    assert local.camera_preview is None
    clock.return_value = TAKEN
    assert local.camera_preview is None
    local.capture_once(detector, 0, snapshot.location)
    assert local.camera_preview is not None
    camera.side_effect = OSError("offline")
    with pytest.raises(OSError, match="offline"):
        local.capture_once(detector, 0, snapshot.location)
    assert local.camera_preview is None and local.camera_revision == 3

    # Rendering is optional and occurs after persistence. Never leak exception text into logs.
    camera.side_effect = None
    monkeypatch.setattr(backend, "_camera_overlay", Mock(side_effect=RuntimeError("private-name")))
    assert local.capture_once(detector, 0, snapshot.location) == 0
    assert store.record.call_count == local.camera_revision == 4 and local.camera_preview is None
    assert "preview rendering failed" in caplog.text and "private-name" not in caplog.text

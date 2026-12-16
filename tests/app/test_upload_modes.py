"""Exercise upload routing and video sampling with synthetic inputs only."""

from pathlib import Path  # Keep all test media in pytest's temporary directory.
from unittest.mock import Mock  # Replace model loading and prevent server launches.

import cv2  # Encode and decode real MJPG packets without hardware.
import gradio as gr  # Inspect the constructed Blocks event graph.
import numpy as np  # Make solid BGR frames and compare decoded channel values.
import pytest  # Supply isolated paths, patches and exception checks.

import findsee.app.main as app_main  # Exercise the public CLI in process.
from findsee.app.video import extract_frame  # Sample one frame by elapsed seconds.
from findsee.mode1 import detect  # Patch the detector at its definition site.


@pytest.fixture
def detector(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mock:
    """Isolate runtime storage and intercept real model and server startup."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))  # Protect existing sightings.
    monkeypatch.setattr(gr.Blocks, "launch", pytest.fail)  # Fail any attempted launch.
    factory = Mock()  # Record constructor calls without reading weights.
    monkeypatch.setattr(detect, "Detector", factory)
    return factory


@pytest.mark.parametrize("mode", [None, "local", "demo"])
def test_upload_routing(mode, detector, monkeypatch, caplog):
    """Check both the advertised mode and actual upload actions wired by the CLI."""
    build = app_main.build_app  # Preserve the real builder while observing its result.
    actions = set()  # Collect callback suffixes, ignoring private handler prefixes.

    def observe(*args, **kwargs):
        """Capture the active event names without invoking upload handlers."""
        demo = build(*args, **kwargs)
        for event in demo.fns.values():
            actions.add(getattr(event.fn, "__name__", ""))  # Ignore JS-only actions.
        return demo

    monkeypatch.setattr(app_main, "build_app", observe)
    argv = ["--no-launch"]  # The temporary CLI default enables team uploads.
    local = mode != "demo"
    if mode is not None:
        argv.extend(["--mode1", mode])  # Exercise each explicit choice too.
    assert app_main.main(argv) == 0
    output = caplog.text  # The one startup record reports the mode that was actually mounted.
    if local:
        detector.assert_called_once()
        assert "requested=local" in output and "effective=local" in output
    else:
        detector.assert_not_called()
        assert "requested=demo effective=demo" in output
    assert any(name.endswith("grab_video_frame") for name in actions)
    for action in ("index_photo", "index_video"):
        assert any(name.endswith(action) for name in actions) is local


@pytest.mark.parametrize("share", [False, True])
def test_local_rejects_missing_weights_and_sharing(share, detector, capsys):
    """Forbid silent fallback and reject sharing before any model construction."""
    detector.side_effect = FileNotFoundError("yolov8s-worldv2.pt")  # Simulate offline setup.
    argv = ["--no-launch"]  # The default must never silently switch to the demo.
    if share:
        argv.append("--share")  # This must fail before reaching the missing weights.
    with pytest.raises(SystemExit) as error:
        app_main.main(argv)
    assert error.value.code == 2  # Both are actionable configuration errors.
    if share:
        detector.assert_not_called()
    else:
        detector.assert_called_once()
        message = capsys.readouterr().err
        assert "yolov8s-worldv2.pt" in message and "--mode1 demo" in message


@pytest.fixture
def clip(tmp_path: Path) -> Path:
    """Encode 61 one-second frames so both inclusive endpoints have known colors."""
    path = tmp_path / "colors.avi"  # MJPG in AVI supports independent frame decoding.
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 1, (1296, 72))
    try:
        assert writer.isOpened()  # Report unavailable encoder before testing extraction.
        for second in range(61):
            color = (4 * second, 96, 240 - 4 * second)  # Opposing blue and red ramps.
            writer.write(np.full((72, 1296, 3), color, dtype=np.uint8))
    finally:
        writer.release()  # Flush the frame index even on an encode failure.
    return path


@pytest.mark.parametrize(("seconds", "expected"), [(0, 0), (0.1, 1), (2, 2), (60, 60)])
def test_first_frame_at_or_after(clip, seconds, expected):
    """Avoid rounding down between timestamps or skipping an exact match."""
    frame = extract_frame(str(clip), seconds)
    assert frame.dtype == np.uint8 and frame.shape[2] == 3  # BGR pixels for OpenCV.
    assert max(frame.shape[:2]) <= 1280  # Bound the longest spatial dimension.
    center = frame[frame.shape[0] // 2, frame.shape[1] // 2]  # Avoid edge artifacts.
    # Allow MJPG quantization while distinguishing adjacent one-second samples.
    np.testing.assert_allclose(center, (4 * expected, 96, 240 - 4 * expected), atol=2)


@pytest.mark.parametrize("seconds", [-0.1, 60.1, float("nan"), float("inf")])
def test_invalid_seconds(clip, seconds):
    """Reject nonfinite and out-of-window requests even for a readable clip."""
    with pytest.raises(ValueError):
        extract_frame(str(clip), seconds)


def test_unreadable(tmp_path):
    """A nonexistent upload cannot supply even its first frame."""
    with pytest.raises(ValueError):
        extract_frame(str(tmp_path / "missing.avi"), 0)


@pytest.mark.parametrize("seconds", [0, 1])
def test_capture_release(tmp_path, monkeypatch, seconds):
    """Release native resources on success and on exhaustion of a valid short clip."""
    clip = tmp_path / "short.avi"  # Only timestamp zero has a corresponding frame.
    writer = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"MJPG"), 1, (64, 64))
    writer.write(np.zeros((64, 64, 3), dtype=np.uint8))  # One black BGR frame.
    writer.release()  # Finalize the file before opening the reader.
    capture = cv2.VideoCapture(str(clip))  # Decode through a real handle we can inspect.
    assert capture.isOpened()
    monkeypatch.setattr(cv2, "VideoCapture", lambda *args, **kwargs: capture)
    if seconds:
        with pytest.raises(ValueError):
            extract_frame(str(clip), seconds)
    else:
        extract_frame(str(clip), seconds)
    assert not capture.isOpened()  # A retained reference prevents cleanup via GC.

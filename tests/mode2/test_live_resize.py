"""Check the frozen Mode 2 live frame cap with synthetic captures."""

import logging  # Capture effective and processing dimensions at INFO.
from unittest.mock import Mock  # Replace the camera and GUI with bounded fakes.

import numpy as np  # Build and compare synthetic BGR uint8 arrays.
import pytest  # Supply patching and parametrized validation cases.

from findsee.mode2 import live  # Public frame-fitting and live entry points.


def test_fit_within_bounds_returns_isolated_contiguous_copy(synthetic_card_bgr):
    """A strided input that already fits comes back as an independent copy."""
    # Subsample width to exercise contiguous output from a non-contiguous view.
    frame = synthetic_card_bgr[:, ::2]
    before = frame.copy()  # Save the original pixel values for isolation checks.
    fitted = live.fit_frame_size(frame, 160, 300)  # Width exactly fits and height is smaller.
    assert fitted.dtype == np.uint8 and fitted.flags.c_contiguous
    np.testing.assert_array_equal(fitted, before)
    assert not np.shares_memory(fitted, frame)
    # A write to the returned BGR pixel must leave the source view intact.
    fitted[0, 0] = 255 - fitted[0, 0]
    np.testing.assert_array_equal(frame, before)


# Sizes in (width, height) order, including fractional rounding and the 8 px floor.
@pytest.mark.parametrize(
    "source,bounds,expected",
    [((101, 65), (61, 50), (61, 39)), ((65, 101), (50, 61), (39, 61)), ((256, 8), (16, 8), (16, 8))],
    ids=["width-limited", "height-limited", "short-side-floor"],
)
def test_fit_downscales_by_limiting_side(monkeypatch, source, bounds, expected):
    """Fit within both limits using area interpolation and preserve input bytes."""
    width, height = source  # OpenCV sizes are W x H, arrays are H x W x C.
    frame = np.full((height, width, 3), 135, dtype=np.uint8)
    before = frame.copy()  # Save the array before calling the real resize.
    resize = Mock(wraps=live.cv2.resize)  # Observe the interpolation without locking pixel values.
    monkeypatch.setattr(live.cv2, "resize", resize)

    fitted = live.fit_frame_size(frame, *bounds)
    assert fitted.shape == (expected[1], expected[0], 3)
    assert fitted.dtype == np.uint8 and fitted.flags.c_contiguous
    assert not np.shares_memory(fitted, frame)
    # OpenCV accepts interpolation by keyword or in its sixth positional slot.
    args, kwargs = resize.call_args
    interpolation = kwargs.get("interpolation", args[5] if len(args) > 5 else None)
    assert interpolation == live.cv2.INTER_AREA
    np.testing.assert_array_equal(frame, before)


# Malformed frames and bounds each violate one documented input rule.
@pytest.mark.parametrize(
    "frame,bounds",
    [
        (None, (8, 8)),
        (np.zeros((8, 8, 3), dtype=np.float32), (8, 8)),
        (np.zeros((8, 8), dtype=np.uint8), (8, 8)),
        (np.zeros((7, 8, 3), dtype=np.uint8), (8, 8)),
        (np.zeros((8, 8, 3), dtype=np.uint8), (True, 8)),
        (np.zeros((8, 8, 3), dtype=np.uint8), (8, 8.0)),
        (np.zeros((8, 8, 3), dtype=np.uint8), (8, 7)),
    ],
    ids=["non-array", "wrong-dtype", "wrong-rank", "small-frame", "bool-width", "float-height", "small-cap"],
)
def test_fit_validates_inputs(frame, bounds):
    """Reject invalid images and invalid cap dimensions with ValueError."""
    # The contract does not require a particular message for these failures.
    with pytest.raises(ValueError):
        live.fit_frame_size(frame, *bounds)


@pytest.mark.parametrize(
    "options,kind",
    [({"cap_to_requested": 1}, TypeError), ({"width": True}, ValueError),
     ({"height": 720.0}, ValueError), ({"width": 7}, ValueError), ({"height": 7}, ValueError)],
    ids=["cap-type", "width-type", "height-type", "width-minimum", "height-minimum"],
)
def test_run_live_validates_before_opening_camera(monkeypatch, options, kind):
    """Reject invalid arguments before entering the camera-opening path."""
    open_camera = Mock(side_effect=AssertionError("camera opened for invalid arguments"))
    monkeypatch.setattr(live, "open_camera", open_camera)
    with pytest.raises(kind):
        live.run_live(**options)
    open_camera.assert_not_called()


# Use positional arguments for the four existing inputs. An empty dict uses the new default.
@pytest.mark.parametrize(
    "effective,options,processed",
    [((192, 144), {}, (96, 72)), ((192, 144), {"cap_to_requested": False}, (192, 144)),
     ((96, 64), {"cap_to_requested": True}, (96, 64))],
    ids=["default-cap", "over-cap-opt-out", "already-fits"],
)
def test_run_live_processes_and_logs_frame_size(monkeypatch, caplog, effective, options, processed):
    """Process real-sized synthetic frames and report capture and processing sizes."""
    # Report camera dimensions independently of the requested dimensions.
    width, height = effective
    dimensions = {live.cv2.CAP_PROP_FRAME_WIDTH: float(width), live.cv2.CAP_PROP_FRAME_HEIGHT: float(height)}
    capture = Mock()
    capture.isOpened.return_value = True
    capture.set.return_value = True
    capture.get.side_effect = lambda prop: dimensions.get(prop, 0.0)  # Unset properties read as zero.
    # Supply two independent frames and an EOF fallback. No camera or GUI is used.
    source = np.full((height, width, 3), 145, dtype=np.uint8)
    capture.read.side_effect = [(True, source.copy()), (True, source.copy()), (False, None)]
    open_capture = Mock(return_value=capture)
    show_frame = Mock()
    wait_key = Mock(side_effect=[-1, ord("q")])  # Leave the first frame running and quit after the second.
    destroy_windows = Mock()
    monkeypatch.setattr(live.cv2, "VideoCapture", open_capture)
    monkeypatch.setattr(live.cv2, "imshow", show_frame)
    monkeypatch.setattr(live.cv2, "waitKey", wait_key)
    monkeypatch.setattr(live.cv2, "destroyAllWindows", destroy_windows)
    enhanced_shapes = []  # Record each H x W x 3 input to the enhancement stage.

    def enhance(image, preset):
        """Record enhancement input size and return an unchanged mock result."""
        enhanced_shapes.append(image.shape)
        return image.copy()

    monkeypatch.setattr(live, "enhance", enhance)

    with caplog.at_level(logging.INFO):
        live.run_live(0, "cataract", 96, 72, **options)

    # Both enhancement and display use the documented processing dimensions on each frame.
    expected_shape = (processed[1], processed[0], 3)
    assert enhanced_shapes == [expected_shape] * 2
    assert [call.args[1].shape for call in show_frame.call_args_list] == [expected_shape] * 2
    # Match numeric size and field names only. Logger names and prose are unspecified.
    messages = [record.getMessage() for record in caplog.records if record.levelno == logging.INFO]
    summary_field = f"process_size={processed[0]}x{processed[1]}"
    assert any(summary_field in message and "total_frames" in message for message in messages)
    if effective != processed:
        assert f"{width}x{height}" in "\n".join(messages)
        assert f"{processed[0]}x{processed[1]}" in "\n".join(messages)

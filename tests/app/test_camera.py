"""Exercise both local preview paths without any media devices or model downloads."""

import base64
from unittest.mock import Mock

import gradio as gr
import numpy as np
import pytest

from findsee.app.camera import _decode_frame, build_camera_preview
from findsee.app.controller import AppController, create_demo_controller
from findsee.app.main import build_app
from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore


def _pixels() -> dict:
    """A two-pixel red and green canvas with opaque alpha."""
    return {"width": 2, "height": 1, "rgba": base64.b64encode(bytes([255, 0, 0, 255, 0, 255, 0, 255])).decode()}


def test_transient_preview(tmp_path, monkeypatch, caplog) -> None:
    """The browser method accepts raw pixels only and returns inline data, without file upload."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    backend = Mock(camera_status="")  # A local session with no scheduled camera.
    backend.preview_frame.return_value = (np.zeros((10, 10, 3), np.uint8), "1. phone")
    with gr.Blocks():
        panel = build_camera_preview(backend)
    detect = panel.preview_frame  # The same Gradio component method invoked in camera.js.
    assert not hasattr(panel, "latest_capture")
    result = detect(_pixels())
    np.testing.assert_array_equal(backend.preview_frame.call_args.args[0], [[[0, 0, 255], [0, 255, 0]]])
    assert result["image"].startswith("data:image/jpeg;base64,") and result["legend"] == "1. phone"
    assert not list(tmp_path.rglob("*.jpg"))
    # A handled error must not expose paths to the operator or add a traceback to the log.
    backend.preview_frame.side_effect = RuntimeError("sensitive-example.jpg")
    assert "error" in detect(_pixels())
    assert "RuntimeError" in caplog.text and "sensitive-example" not in caplog.text and "Traceback" not in caplog.text


@pytest.mark.parametrize("invalid", [
    {"width": 0}, {"height": 641}, {"width": True}, {"rgba": "!" * 12}, {"rgba": "YQ=="}, {"rgba": None},
])
def test_bounded_canvas(invalid) -> None:
    """Malformed or oversized data is rejected before model inference."""
    with pytest.raises(ValueError):
        _decode_frame({**_pixels(), **invalid})


def test_scheduled_preview_only_reads_existing_capture() -> None:
    """A monitor sends only the current retained capture, never another camera read."""
    backend = Mock(camera_status="active", camera_revision=2)
    backend.camera_preview = (np.zeros((10, 10, 3), np.uint8), "2. remote")
    with gr.Blocks():
        panel = build_camera_preview(backend)
    read = panel.latest_capture
    assert not hasattr(panel, "preview_frame")
    assert read(-1)["legend"] == "2. remote"
    assert "image" not in read(2)
    backend.camera_preview = None  # Expiry or camera failure clears even an unchanged revision.
    assert read(2)["clear"] is True
    backend.capture_once.assert_not_called()
    backend.preview_frame.assert_not_called()


def test_preview_only_available_when_explicitly_enabled_locally(tmp_path, monkeypatch) -> None:
    """No preview methods exist on an offline demo or a build without the loopback gate."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    local = AppController(backend=LocalBackend(MemoryStore()))
    for controller, allowed, expected in (
        (create_demo_controller(), True, False), (local, False, False), (local, True, True),
    ):
        app = build_app(controller, camera_preview=allowed)
        assert any(getattr(b, "elem_id", None) == "camera-preview" for b in app.blocks.values()) is expected

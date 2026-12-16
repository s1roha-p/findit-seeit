"""Loopback-only Mode 1 previews. Never save or index the browser's live demonstration frames."""

import base64  # Raw, fixed-size browser pixels in; an annotated JPEG data URL out.
import logging
from pathlib import Path
from threading import Lock  # Concurrent pages must not build a queue behind the CPU detector.

import cv2
import gradio as gr
import numpy as np

from findsee.mode1.backend import LocalBackend

_ASSETS = Path(__file__).with_name("assets")  # Trusted, bundled templates only.
_LOGGER = logging.getLogger(__name__)  # Never log pixels, labels, or an exception message.
_MAX_EDGE = 640  # Keep each RGB demonstration frame small enough for a CPU-only laptop.


def _decode_frame(payload: dict) -> np.ndarray:
    """Check an exact, bounded RGBA canvas before allocating or invoking the detector."""
    # Restrict the wire format to raw pixels. A tiny compressed file must not expand into a large image.
    if not isinstance(payload, dict):
        raise ValueError("Expected canvas pixels")
    width, height = payload.get("width"), payload.get("height")
    if any(type(n) is not int or not 1 <= n <= _MAX_EDGE for n in (width, height)):
        raise ValueError("Invalid canvas dimensions")
    encoded = payload.get("rgba")
    size = width * height * 4  # The browser sends four bytes per pixel, with no file metadata.
    if not isinstance(encoded, str) or len(encoded) != ((size + 2) // 3) * 4:
        raise ValueError("Unexpected frame size")
    pixels = base64.b64decode(encoded, validate=True)
    if len(pixels) != size:
        raise ValueError("Incomplete canvas")
    return cv2.cvtColor(np.frombuffer(pixels, np.uint8).reshape(height, width, 4), cv2.COLOR_RGBA2BGR)


def _as_result(preview: tuple[np.ndarray, str]) -> dict:
    """Send the matching frame and its legend together, bypassing Gradio's on-disk file cache."""
    rgb, legend = preview
    ok, jpeg = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise RuntimeError("Preview encoding failed")
    return {"image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii"), "legend": legend}


def build_camera_preview(backend: LocalBackend) -> gr.HTML:
    """Mount either the fixed-camera monitor or an explicitly started browser preview, never both."""
    scheduled = bool(backend.camera_status)  # Only an existing CLI timer can enable the monitor.
    busy = Lock()  # One in-flight browser frame per app. Drop excess frames across tabs.

    def preview_frame(payload: dict) -> dict:
        """Detect in RAM only. Return a recoverable status if the device or model is unavailable."""
        if not busy.acquire(blocking=False):
            return {"busy": True}
        try:
            return _as_result(backend.preview_frame(_decode_frame(payload)))
        except (OSError, ValueError, ImportError, RuntimeError, cv2.error) as exc:
            _LOGGER.warning("Live preview failed (%s)", type(exc).__name__)
            return {"error": "\u5075\u6e2c\u5931\u6557\uff0c\u8acb\u6aa2\u67e5\u6a21\u578b\u6216\u91cd\u65b0\u958b\u555f\u9810\u89bd\u3002"}
        finally:
            busy.release()

    def latest_capture(previous: int) -> dict:
        """Poll for a new retained detection without reading or starting a second camera."""
        # Read the revision first. A concurrent update can cause one repeat but cannot skip a newer frame.
        revision = backend.camera_revision
        preview = backend.camera_preview
        status = {"revision": revision, "status": backend.camera_status}
        if preview is None:
            return {**status, "clear": True}  # Expired or disconnected. Never imply old results are live.
        if previous == revision:
            return status
        return {**status, **_as_result(preview)}

    # These component methods each have one argument and a bounded, path-free response.
    # Keep the fixed monitor read-only. A browser-only session cannot request retained camera frames.
    template = (_ASSETS / "camera.html").read_text(encoding="utf-8")
    return gr.HTML(
        html_template=template.replace("__MODE__", "scheduled" if scheduled else "browser"),
        js_on_load=(_ASSETS / "camera.js").read_text(encoding="utf-8"),
        server_functions=[latest_capture if scheduled else preview_frame],
        elem_id="camera-preview", apply_default_css=False,
    )

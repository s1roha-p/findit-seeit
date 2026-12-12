"""Gradio controls for reviewing local sightings and submitting a photo for detection."""

import logging
import sqlite3

import cv2
import gradio as gr
import numpy as np

from findsee.app.controller import rgb_to_bgr
from findsee.config import DEFAULT_RETENTION_HOURS
from findsee.mode1.backend import LocalBackend

_LOGGER = logging.getLogger(__name__)


def build_memory_panel(demo: gr.Blocks, backend: LocalBackend, answer_outputs: list, *, clear_outputs=()) -> None:
    """Wire photo indexing to the same local store used by the query and handoff controls."""
    # Render the latest record per label on page load and after explicit refresh.
    with gr.Row():
        gr.Markdown("### \u6700\u8fd1\u770b\u5230\u7684\u7269\u54c1")
        refresh = gr.Button("\u66f4\u65b0\u7d00\u9304", size="sm", scale=0)
    recent = gr.Dataframe(
        headers=["\u7269\u54c1", "\u5730\u9ede", "\u7d00\u9304\u6642\u9593", "\u4f86\u6e90", "\u4fe1\u5fc3\u5206\u6578"],
        datatype="str", interactive=False, show_label=False, max_height=260,
    )
    demo.load(backend.recent_sightings, inputs=[], outputs=recent)
    refresh.click(backend.recent_sightings, inputs=[], outputs=recent)

    if backend.camera_status:
        # Monitoring reflects the CLI-owned worker. Refreshes never start another camera.
        camera = gr.Textbox(label="\u5b9a\u6642\u62cd\u651d", value=backend.camera_status, interactive=False)

        # Each browser tracks its own last rendered capture. Idle ticks need no database reads.
        rendered = gr.State(-1)

        def read_camera_status(previous: int) -> tuple:
            """Refresh the table after a committed camera frame, including equal detection counts."""
            revision = backend.camera_revision
            rows = backend.recent_sightings() if revision != previous else gr.skip()
            return backend.camera_status, rows, revision

        gr.Timer(5).tick(
            read_camera_status, inputs=[rendered], outputs=[camera, recent, rendered], show_progress="hidden",
        )

    # The browser asks for webcam access only when that source is selected.
    with gr.Accordion("\u65b0\u589e\u7167\u7247\u6216\u62cd\u7167", open=True):
        with gr.Row():
            photo = gr.Image(
                label="\u5834\u666f\u7167\u7247", sources=["upload", "webcam"],
                type="numpy", image_mode="RGB", height=240,
            )
            with gr.Column():
                room = gr.Textbox(label="\u62cd\u651d\u5730\u9ede", placeholder="\u4f8b\u5982\uff1a\u5ba2\u5ef3\u8336\u51e0")
                gr.Markdown(
                    f"\u8acb\u4f7f\u7528\u5df2\u7372\u540c\u610f\u4e26\u906e\u4f4f\u500b\u8cc7\u7684\u7167\u7247\u3002"
                    f"\u7167\u7247\u5132\u5b58\u65bc\u672c\u6a5f\uff0c\u4fdd\u7559 {DEFAULT_RETENTION_HOURS} \u5c0f\u6642\u3002"
                    "\u7d00\u9304\u6642\u9593\u70ba\u767b\u9304\u6642\u9593\u3002"
                )
                submit = gr.Button("\u5075\u6e2c\u4e26\u5132\u5b58", variant="primary")
                status = gr.Textbox(label="\u5075\u6e2c\u7d50\u679c", interactive=False)

    def index_photo(rgb: np.ndarray | None, location: str) -> tuple:
        """Save once on explicit submission and invalidate the previous result and crop."""
        if rgb is None or not location or not location.strip():
            raise gr.Error("\u8acb\u5148\u9078\u64c7\u7167\u7247\u4e26\u586b\u5beb\u62cd\u651d\u5730\u9ede\u3002")
        try:
            detections = backend.index_photo(rgb_to_bgr(rgb), location)
        except (OSError, ValueError, RuntimeError, ImportError, sqlite3.Error, cv2.error) as exc:
            # Keep framework diagnostics in local logs and avoid exposing machine paths in the UI.
            _LOGGER.exception("Mode 1 photo indexing failed")
            raise gr.Error("\u5075\u6e2c\u5931\u6557\uff0c\u8acb\u6aa2\u67e5\u6a21\u578b\u6a94\u6848\u548c\u7167\u7247\u3002") from exc

        # Keep successful empty captures distinct from older positive sightings in the table.
        labels = list(dict.fromkeys(item.label for item in detections))
        if labels:
            message = "\u5df2\u5132\u5b58\uff0c\u627e\u5230\uff1a" + "\u3001".join(labels)
        else:
            message = "\u7167\u7247\u5df2\u5132\u5b58\uff0c\u9019\u5f35\u7167\u7247\u672a\u5075\u6e2c\u5230\u76ee\u6a19\u7269\u54c1\u3002"
        # Voice-enabled callers also clear stale transcript, speech, and diagnostics.
        return message, backend.recent_sightings(), None, "", None, None, "", *(None for _ in clear_outputs)

    submit.click(
        index_photo, inputs=[photo, room], outputs=[status, recent, photo, *answer_outputs, *clear_outputs],
        concurrency_limit=1, trigger_mode="once",
    )

"""Gradio controls for reviewing local sightings and submitting a photo for detection."""

import logging
import sqlite3

import cv2
import gradio as gr
import numpy as np

from findsee.app.controller import rgb_to_bgr
from findsee.config import DEFAULT_RETENTION_HOURS
from findsee.mode1.backend import LocalBackend
from findsee.mode1.scene import index_demo_scene  # No fixture reads until the user clicks.

_LOGGER = logging.getLogger(__name__)


def build_memory_panel(demo: gr.Blocks, backend: LocalBackend, answer_outputs: list, *, clear_outputs=()) -> None:
    """Wire photo indexing to the same local store used by the query and handoff controls.

    ``clear_outputs`` lists extra components (Part B: transcript, spoken answer, voice status) that every
    indexing action resets, so an answer about the previous memory never stays visible or playable after
    the demo scene, a photo or a video changes what the store holds (PR #3 review, finding 3).
    """
    # One None per extra output; Gradio clears a Textbox or Audio component when it receives None.
    clear_outputs = list(clear_outputs)
    voice_clear: tuple = tuple(None for _ in clear_outputs)
    # Explain that the demo writes to the same local history as uploaded photos.
    with gr.Row():
        scene_button = gr.Button("\u8f09\u5165\u793a\u7bc4\u5834\u666f", variant="primary", scale=0)
        scene_status = gr.Textbox(
            label="\u793a\u7bc4\u5834\u666f", value="\u5c07\u793a\u7bc4\u7167\u7247\u52a0\u5165\u9019\u53f0\u96fb\u8166\u7684\u7d00\u9304\uff0c\u518d\u8a66\u8457\u63d0\u554f\u3002", interactive=False,
        )
    gr.Markdown("\u7167\u7247\u4f86\u6e90\uff1aWikimedia Commons\uff08CC\uff0f\u516c\u6709\u9818\u57df\uff09\u3002\u4f5c\u8005\u8207\u6388\u6b0a\uff1a`tests/fixtures/mode1/web/SOURCES.md`")

    # Render the latest record per label on page load and after explicit refresh.
    with gr.Row():
        gr.Markdown("### \u6700\u8fd1\u770b\u5230\u7684\u7269\u54c1")
        # Same refresh wording as the My Items panel; plain "confidence" column (Gemini zh-TW review 5.3).
        refresh = gr.Button("\u91cd\u65b0\u6574\u7406", size="sm", scale=0)
    recent = gr.Dataframe(
        headers=["\u7269\u54c1", "\u5730\u9ede", "\u7d00\u9304\u6642\u9593", "\u4f86\u6e90", "\u628a\u63e1\u5ea6"],
        datatype="str", interactive=False, show_label=False, max_height=260,
    )
    demo.load(backend.recent_sightings, inputs=[], outputs=recent)
    refresh.click(backend.recent_sightings, inputs=[], outputs=recent)

    def load_demo_scene() -> tuple:
        """Index the scene on demand and clear stale query and handoff state."""
        try:
            message = index_demo_scene(backend)
            rows = backend.recent_sightings()
        except (OSError, ValueError, RuntimeError, ImportError, sqlite3.Error, cv2.error) as exc:
            # Earlier frames may already be indexed. Keep paths in the server log only.
            _LOGGER.exception("Mode 1 demo scene import failed")
            raise gr.Error("\u793a\u7bc4\u5834\u666f\u672a\u5b8c\u6574\u8f09\u5165\uff0c\u8acb\u6309\u300c\u91cd\u65b0\u6574\u7406\u300d\u4e26\u6aa2\u67e5\u793a\u7bc4\u7167\u7247\u8207\u6a21\u578b\u3002") from exc
        # Same reset as uploads: the old answer may describe sightings the scene replaced.
        return message, rows, "", None, None, "", *voice_clear

    # Serialize repeated loads across clients. The detector is shared with regular uploads.
    scene_button.click(
        load_demo_scene, inputs=[], outputs=[scene_status, recent, *answer_outputs, *clear_outputs],
        concurrency_limit=1, trigger_mode="once",
    )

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
                    "\u8acb\u78ba\u8a8d\u7167\u7247\u5df2\u7372\u540c\u610f\u4e26\u906e\u4f4f\u500b\u4eba\u8cc7\u6599\u3002"
                    f"\u7167\u7247\u53ea\u6703\u5132\u5b58\u5728\u9019\u53f0\u96fb\u8166\uff0c\u4fdd\u7559 {DEFAULT_RETENTION_HOURS} \u5c0f\u6642\uff1b"
                    "\u7d00\u9304\u6642\u9593\u4ee5\u5132\u5b58\u6642\u9593\u70ba\u6e96\u3002"
                )
                submit = gr.Button("\u5075\u6e2c\u4e26\u5132\u5b58", variant="primary")
                # Separate action keeps the standard photo and video inference settings intact.
                detailed_submit = gr.Button("\u7cbe\u7d30\u5075\u6e2c\u4e26\u5132\u5b58\uff08\u8f03\u6162\uff0c\u9069\u5408\u5c0f\u7269\u54c1\uff09")
                status = gr.Textbox(label="\u5075\u6e2c\u7d50\u679c", interactive=False)

    def index_photo(rgb: np.ndarray | None, location: str, *, detailed: bool = False) -> tuple:
        """Save once on explicit submission and invalidate the previous result and crop."""
        if rgb is None or not location or not location.strip():
            raise gr.Error("\u8acb\u5148\u9078\u64c7\u7167\u7247\u4e26\u586b\u5beb\u62cd\u651d\u5730\u9ede\u3002")
        try:
            detections = backend.index_photo(rgb_to_bgr(rgb), location, detailed=detailed)
        except (OSError, ValueError, RuntimeError, ImportError, sqlite3.Error, cv2.error) as exc:
            # Keep framework diagnostics in local logs and avoid exposing machine paths in the UI.
            _LOGGER.exception("Mode 1 photo indexing failed")
            raise gr.Error("\u5075\u6e2c\u5931\u6557\uff0c\u8acb\u78ba\u8a8d\u7167\u7247\u8207\u6a21\u578b\u6a94\u6848\u662f\u5426\u6b63\u5e38\u3002") from exc

        # Keep successful empty captures distinct from older positive sightings in the table.
        labels = list(dict.fromkeys(item.label for item in detections))
        if labels:
            message = "\u5df2\u5132\u5b58\uff0c\u627e\u5230\uff1a" + "\u3001".join(labels) + "\u3002"
        else:
            message = "\u7167\u7247\u5df2\u5132\u5b58\uff0c\u4f46\u756b\u9762\u4e2d\u672a\u5075\u6e2c\u5230\u76ee\u6a19\u7269\u54c1\u3002"
        # Voice-enabled callers also clear stale transcript, speech, and diagnostics.
        return message, backend.recent_sightings(), None, "", None, None, "", *voice_clear

    def index_detailed_photo(rgb: np.ndarray | None, location: str) -> tuple:
        """Request finer inference for one photo without changing other clients' settings."""
        return index_photo(rgb, location, detailed=True)

    submit.click(
        index_photo, inputs=[photo, room], outputs=[status, recent, photo, *answer_outputs, *clear_outputs],
        concurrency_limit=1, trigger_mode="once",
    )

    detailed_submit.click(
        index_detailed_photo, inputs=[photo, room], outputs=[status, recent, photo, *answer_outputs, *clear_outputs],
        concurrency_limit=1, trigger_mode="once",
    )

    # Short demo videos (LANES 3.4): sampled about once per second; only each item's best frame is stored.
    with gr.Accordion("\u4e0a\u50b3\u77ed\u5f71\u7247", open=False):
        with gr.Row():
            video = gr.Video(label="\u5834\u666f\u5f71\u7247\uff08\u6700\u591a\u8b80\u53d6 60 \u79d2\uff09",
                             sources=["upload"], height=240)
            with gr.Column():
                video_room = gr.Textbox(label="\u62cd\u651d\u5730\u9ede",
                                        placeholder="\u4f8b\u5982\uff1a\u66f8\u623f\u684c\u9762")
                gr.Markdown(
                    "\u6bcf\u79d2\u53d6\u4e00\u5f35\u756b\u9762\u5075\u6e2c\uff0c\u6bcf\u7a2e\u7269\u54c1\u53ea\u4fdd\u7559"
                    # Codex review C-A3 #2: Gradio keeps the upload in its local temporary cache
                    # (data/runtime, cleared by the app's cache cleanup); only the best frames are indexed.
                    # The visible text leaves out the folder path and jargon (Gemini zh-TW review 5.3).
                    "\u628a\u63e1\u5ea6\u6700\u9ad8\u7684\u4e00\u5f35\u756b\u9762\u3002\u4e0a\u50b3\u7684\u5f71\u7247"
                    "\u6703\u66ab\u5b58\u5728\u9019\u53f0\u96fb\u8166\uff0c"
                    "\u7531\u7a0b\u5f0f\u5b9a\u671f\u6e05\u9664\uff0c\u4e0d\u6703\u4e0a\u50b3\u5230\u7db2\u8def\u3002"
                    "\u8acb\u52ff\u62cd\u5230\u4eba\u81c9\u6216\u500b\u4eba\u8cc7\u6599\u3002"
                )
                video_submit = gr.Button("\u5075\u6e2c\u5f71\u7247\u4e26\u5132\u5b58", variant="primary")
                video_status = gr.Textbox(label="\u5f71\u7247\u5075\u6e2c\u7d50\u679c", interactive=False)

    def index_video(path: str | None, location: str) -> tuple:
        """Index an uploaded short video on explicit submission and clear the previous answer."""
        if not path or not location or not location.strip():
            raise gr.Error("\u8acb\u5148\u9078\u64c7\u5f71\u7247\u4e26\u586b\u5beb\u62cd\u651d\u5730\u9ede\u3002")
        try:
            result = backend.index_video(path, location)
        except (OSError, ValueError, RuntimeError, ImportError, sqlite3.Error, cv2.error) as exc:
            # Same policy as photos: details go to the local log, not the browser.
            _LOGGER.exception("Mode 1 video indexing failed")
            raise gr.Error("\u5f71\u7247\u5075\u6e2c\u5931\u6557\uff0c\u8acb\u78ba\u8a8d\u6a94\u6848\u683c\u5f0f\u3002") from exc
        labels = [item.label for item in result.detections]  # Best detection per item.
        found = ("\u627e\u5230\uff1a" + "\u3001".join(labels)) if labels else "\u672a\u5075\u6e2c\u5230\u76ee\u6a19\u7269\u54c1"
        message = (f"\u5171\u6aa2\u67e5 {result.frames_sampled} \u5f35\u756b\u9762\uff0c\u5132\u5b58 {result.frames_saved} \u5f35\uff1b"
                   f"{found}\u3002")
        if result.truncated:
            message += "\u5f71\u7247\u8d85\u904e 60 \u79d2\uff0c\u53ea\u8b80\u53d6\u524d 60 \u79d2\u3002"
        # Clear the voice transcript and playable answer together with the text answer.
        return message, backend.recent_sightings(), None, "", None, None, "", *voice_clear

    video_submit.click(
        index_video, inputs=[video, video_room], outputs=[video_status, recent, video, *answer_outputs, *clear_outputs],
        concurrency_limit=1, trigger_mode="once",
    )

    # Registration is local-only. Reference pictures never enter the normal scene index.
    from findsee.mode1.personal_ui import build_personal_panel

    build_personal_panel(demo, backend)

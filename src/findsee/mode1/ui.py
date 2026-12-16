"""Gradio controls for reviewing local sightings, submitting a photo for detection and deleting uploads."""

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
    """Wire photo indexing and upload deletion to the same local store used by the query and handoff controls.

    ``clear_outputs`` lists extra components (Part B: transcript, spoken answer, voice status) that every
    indexing or deletion action resets, so an answer about the previous memory never stays visible or playable
    after the demo scene, a photo, a video or a deletion changes what the store holds (PR #3 review, finding 3).

    Every indexing action and the page load / refresh also return a fresh list for the upload-deletion selector
    and untick its confirmation box, appended after the voice outputs, so the list never offers a capture that
    is gone or misses one just added.
    """
    # One None per extra output; Gradio clears a Textbox or Audio component when it receives None.
    clear_outputs = list(clear_outputs)
    voice_clear: tuple = tuple(None for _ in clear_outputs)
    # First-use instructions are visible before asking anyone to upload media. The example writes to history.
    with gr.Row(elem_id="library-intro"):
        gr.HTML(html_template="<h2>\u7167\u7247\u8207\u7d00\u9304</h2><p>\u9ede\u300c\u65b0\u589e\u7167\u7247\u6216\u62cd\u7167\u300d\uff0c\u586b\u5beb\u62cd\u651d\u5730\u9ede\uff0c\u65b9\u4fbf\u4e0b\u6b21\u67e5\u8a62\u3002</p>",
                apply_default_css=False)
        # Explain persistence before the user chooses to add the sample to their real search history.
        with gr.Column(min_width=240):
            scene_button = gr.Button("\u8f09\u5165\u793a\u7bc4\u5834\u666f", scale=0, min_width=184, elem_id="scene-load")
            gr.Markdown("\u793a\u7bc4\u7167\u7247\u6703\u52a0\u5165\u672c\u6a5f\u7d00\u9304\uff0c\u53ef\u5728\u300c\u7ba1\u7406\u4e0a\u50b3\u7684\u7167\u7247\u300d\u522a\u9664\u3002")
    scene_status = gr.Textbox(label="\u793a\u7bc4\u5834\u666f", interactive=False, placeholder=" ",
                              elem_classes="empty-status", elem_id="scene-status")

    # A collapsed table keeps first use short. The page still loads recent sightings and upload choices.
    with gr.Accordion("\u6700\u8fd1\u770b\u5230\u7684\u7269\u54c1", open=False, elem_id="recent-panel"):
        refresh = gr.Button("\u91cd\u65b0\u6574\u7406", size="sm", scale=0)
        recent = gr.Dataframe(
            headers=["\u7269\u54c1", "\u5730\u9ede", "\u7d00\u9304\u6642\u9593", "\u4f86\u6e90", "\u628a\u63e1\u5ea6"],
            datatype="str", interactive=False, show_label=False, max_height=300,
        )
        gr.Markdown("\u793a\u7bc4\u7167\u7247\u6703\u52a0\u5165\u672c\u6a5f\u7d00\u9304\u3002\u7167\u7247\u4f86\u6e90\u70ba Wikimedia Commons\uff08CC\uff0f\u516c\u6709\u9818\u57df\uff09\u3002"
                    "\u4f5c\u8005\u8207\u6388\u6b0a\u898b `tests/fixtures/mode1/web/SOURCES.md`\u3002")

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
    with gr.Accordion("\u65b0\u589e\u7167\u7247\u6216\u62cd\u7167", open=False, elem_id="photo-panel"):
        with gr.Row():
            photo = gr.Image(
                label="\u5834\u666f\u7167\u7247", sources=["upload", "webcam"],
                type="numpy", image_mode="RGB", height=240, placeholder="\u9ede\u9019\u88e1\u4e0a\u50b3\u7167\u7247",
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

    # Short demo videos (LANES 3.4): sampled about once per second; only each item's best frame is stored.
    with gr.Accordion("\u4e0a\u50b3\u77ed\u5f71\u7247", open=False, elem_id="video-panel"):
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

    # Manually added captures (photos, webcam shots, video frames, demo scene; all camera "web") can be deleted
    # on request instead of waiting for the retention window. Same selector + confirmation checkbox + button
    # pattern as deleting a registered item in My Items (personal_ui.delete_personal). Closed by default.
    with gr.Accordion("\u7ba1\u7406\u4e0a\u50b3\u7684\u7167\u7247", open=False, elem_id="manage-panel"):
        gr.Markdown(
            "\u522a\u9664\u5f8c\uff0c\u7167\u7247\u548c\u627e\u5230\u7684\u7269\u54c1\u7d00\u9304\u6703\u5f9e\u9019\u53f0\u96fb\u8166\u79fb\u9664\uff0c\u7121\u6cd5\u5fa9\u539f\u3002"
            "\u651d\u5f71\u6a5f\u5b9a\u6642\u62cd\u7684\u7167\u7247\u4e0d\u5728\u9019\u88e1\uff0c\u6703\u4f9d\u4fdd\u7559\u6642\u9593\u81ea\u52d5\u6e05\u9664\u3002"
        )
        # Multiselect list; each choice shows "time room: items" and carries the snapshot file name as value.
        # Filled on page load and by every refresh, so building the panel never touches the store.
        uploads = gr.Dropdown(
            label="\u5df2\u4e0a\u50b3\u7684\u7167\u7247", choices=[], value=[], multiselect=True,
        )
        # Preview of the selected photos (user request 2026-12-15), so the user sees what will be deleted.
        # Label: \u300c\u9810\u89bd\u9078\u53d6\u7684\u7167\u7247\uff08\u6700\u591a 12 \u5f35\uff09\u300d; captions repeat the list labels. Read-only, click to enlarge.
        preview = gr.Gallery(
            label="\u9810\u89bd\u9078\u53d6\u7684\u7167\u7247\uff08\u6700\u591a 12 \u5f35\uff09",
            columns=3, height=260, object_fit="contain", interactive=False,
        )
        with gr.Row():
            # Unticked after every deletion and list refresh, so each deletion needs a fresh confirmation.
            confirm_delete = gr.Checkbox(label="\u78ba\u8a8d\u522a\u9664", value=False)
            delete_selected = gr.Button("\u522a\u9664\u9078\u53d6\u7684\u7167\u7247", scale=0)
            delete_all = gr.Button("\u522a\u9664\u5168\u90e8\u4e0a\u50b3", scale=0)
        delete_status = gr.Textbox(label="\u522a\u9664\u7d50\u679c", interactive=False)

    def upload_picker() -> gr.Dropdown:
        """Return the selector with the current upload list and no selection (a stale pick is never kept)."""
        # multiselect=True repeated in the update so Gradio treats [] as "nothing selected", not a bad value.
        return gr.Dropdown(choices=backend.uploaded_captures(), value=[], multiselect=True)

    def refresh_memory_panel() -> tuple:
        """Reload the recent table and the upload list, and untick the delete confirmation (load and refresh)."""
        return backend.recent_sightings(), upload_picker(), False

    # The same callback serves the page load and the explicit refresh button.
    demo.load(refresh_memory_panel, inputs=[], outputs=[recent, uploads, confirm_delete])
    refresh.click(refresh_memory_panel, inputs=[], outputs=[recent, uploads, confirm_delete])
    # A changed selection needs a new confirmation, as in My Items.
    uploads.input(lambda: False, inputs=[], outputs=[confirm_delete])

    def preview_selected(names: list[str] | None) -> list:
        """Return gallery items for the selected uploads; an empty selection (or any refresh) clears it."""
        try:
            return backend.upload_previews(list(names or []))
        except (OSError, ValueError, sqlite3.Error, cv2.error) as exc:
            # A preview problem never blocks deleting; the class name goes to the log, no path to the page.
            _LOGGER.warning("Mode 1 upload preview failed (%s)", type(exc).__name__)
            return []

    # .change also fires when a refresh or a deletion resets the selection, so the preview never shows a
    # photo that is no longer selected (or no longer exists).
    uploads.change(preview_selected, inputs=[uploads], outputs=[preview], show_progress="hidden")

    def load_demo_scene() -> tuple:
        """Index the scene on demand and clear stale query and handoff state."""
        try:
            message = index_demo_scene(backend)
            rows = backend.recent_sightings()
        except (OSError, ValueError, RuntimeError, ImportError, sqlite3.Error, cv2.error) as exc:
            # Earlier frames may already be indexed. Do not disclose paths in the log.
            _LOGGER.warning("Mode 1 demo scene import failed (%s)", type(exc).__name__)
            raise gr.Error("\u793a\u7bc4\u5834\u666f\u672a\u5b8c\u6574\u8f09\u5165\uff0c\u8acb\u6309\u300c\u91cd\u65b0\u6574\u7406\u300d\u4e26\u6aa2\u67e5\u793a\u7bc4\u7167\u7247\u8207\u6a21\u578b\u3002") from exc
        # Same reset as uploads: the old answer may describe sightings the scene replaced. The scene frames
        # are "web" captures too, so the upload list is refreshed and its confirmation unticked.
        return message, rows, "", None, None, "", *voice_clear, upload_picker(), False

    # Serialize repeated loads across clients. The detector is shared with regular uploads.
    scene_button.click(
        load_demo_scene, inputs=[],
        outputs=[scene_status, recent, *answer_outputs, *clear_outputs, uploads, confirm_delete],
        concurrency_limit=1, trigger_mode="once",
    )

    def index_photo(rgb: np.ndarray | None, location: str, *, detailed: bool = False) -> tuple:
        """Save once on explicit submission and invalidate the previous result and crop."""
        if rgb is None or not location or not location.strip():
            raise gr.Error("\u8acb\u5148\u9078\u64c7\u7167\u7247\u4e26\u586b\u5beb\u62cd\u651d\u5730\u9ede\u3002")
        try:
            detections = backend.index_photo(rgb_to_bgr(rgb), location, detailed=detailed)
        except (OSError, ValueError, RuntimeError, ImportError, sqlite3.Error, cv2.error) as exc:
            # The operation and class give a useful diagnostic without the uploader's file name.
            _LOGGER.warning("Mode 1 photo indexing failed (%s)", type(exc).__name__)
            raise gr.Error("\u5075\u6e2c\u5931\u6557\uff0c\u8acb\u78ba\u8a8d\u7167\u7247\u8207\u6a21\u578b\u6a94\u6848\u662f\u5426\u6b63\u5e38\u3002") from exc

        # Keep successful empty captures distinct from older positive sightings in the table.
        labels = list(dict.fromkeys(item.label for item in detections))
        if labels:
            message = "\u5df2\u5132\u5b58\uff0c\u627e\u5230\uff1a" + "\u3001".join(labels) + "\u3002"
        else:
            message = "\u7167\u7247\u5df2\u5132\u5b58\uff0c\u4f46\u756b\u9762\u4e2d\u672a\u5075\u6e2c\u5230\u76ee\u6a19\u7269\u54c1\u3002"
        # Voice-enabled callers also clear stale transcript, speech, and diagnostics; the new capture joins
        # the upload list and the delete confirmation is unticked.
        return (message, backend.recent_sightings(), None, "", None, None, "", *voice_clear,
                upload_picker(), False)

    def index_detailed_photo(rgb: np.ndarray | None, location: str) -> tuple:
        """Request finer inference for one photo without changing other clients' settings."""
        return index_photo(rgb, location, detailed=True)

    # Both photo actions share one output list: status, table, cleared photo, answer, voice, delete controls.
    photo_outputs = [status, recent, photo, *answer_outputs, *clear_outputs, uploads, confirm_delete]
    submit.click(
        index_photo, inputs=[photo, room], outputs=photo_outputs,
        concurrency_limit=1, trigger_mode="once",
    )

    detailed_submit.click(
        index_detailed_photo, inputs=[photo, room], outputs=photo_outputs,
        concurrency_limit=1, trigger_mode="once",
    )

    def index_video(path: str | None, location: str) -> tuple:
        """Index an uploaded short video on explicit submission and clear the previous answer."""
        if not path or not location or not location.strip():
            raise gr.Error("\u8acb\u5148\u9078\u64c7\u5f71\u7247\u4e26\u586b\u5beb\u62cd\u651d\u5730\u9ede\u3002")
        try:
            result = backend.index_video(path, location)
        except (OSError, ValueError, RuntimeError, ImportError, sqlite3.Error, cv2.error) as exc:
            # Keep the same privacy boundary for photos and videos.
            _LOGGER.warning("Mode 1 video indexing failed (%s)", type(exc).__name__)
            raise gr.Error("\u5f71\u7247\u5075\u6e2c\u5931\u6557\uff0c\u8acb\u78ba\u8a8d\u6a94\u6848\u683c\u5f0f\u3002") from exc
        labels = [item.label for item in result.detections]  # Best detection per item.
        found = ("\u627e\u5230\uff1a" + "\u3001".join(labels)) if labels else "\u672a\u5075\u6e2c\u5230\u76ee\u6a19\u7269\u54c1"
        message = (f"\u5171\u6aa2\u67e5 {result.frames_sampled} \u5f35\u756b\u9762\uff0c\u5132\u5b58 {result.frames_saved} \u5f35\uff1b"
                   f"{found}\u3002")
        if result.truncated:
            message += "\u5f71\u7247\u8d85\u904e 60 \u79d2\uff0c\u53ea\u8b80\u53d6\u524d 60 \u79d2\u3002"
        # Clear the voice transcript and playable answer together with the text answer; the saved frames
        # join the upload list and the delete confirmation is unticked.
        return (message, backend.recent_sightings(), None, "", None, None, "", *voice_clear,
                upload_picker(), False)

    video_submit.click(
        index_video, inputs=[video, video_room],
        outputs=[video_status, recent, video, *answer_outputs, *clear_outputs, uploads, confirm_delete],
        concurrency_limit=1, trigger_mode="once",
    )

    def delete_uploads(names: list[str] | None, confirmed: bool, *, everything: bool = False) -> tuple:
        """Delete the selected (or all) uploaded captures after explicit confirmation.

        Returns the status text, a fresh upload list, an unticked checkbox, the refreshed recent table, the
        answer reset (``"", None, None, ""``: a shown answer, photo or crop may refer to a deleted capture)
        and one ``None`` per voice output.
        """
        if not confirmed or not (everything or names):
            # Same plain wording as deleting a registered item; nothing is changed.
            if everything:
                raise gr.Error("\u8acb\u5148\u52fe\u9078\u300c\u78ba\u8a8d\u522a\u9664\u300d\u3002")
            raise gr.Error("\u8acb\u9078\u53d6\u7167\u7247\u4e26\u78ba\u8a8d\u522a\u9664\u3002")
        try:
            # None asks the backend for every retained upload at the moment of the click.
            removed = backend.delete_uploads(None if everything else list(names))
            rows = backend.recent_sightings()
            picker = upload_picker()
        except (OSError, ValueError, sqlite3.Error) as exc:
            # Exception class only: messages can carry machine paths, which stay out of the log and the UI.
            _LOGGER.error("Mode 1 upload deletion failed: %s", type(exc).__name__)
            raise gr.Error("\u522a\u9664\u5931\u6557\uff0c\u8acb\u6309\u300c\u91cd\u65b0\u6574\u7406\u300d\u5f8c\u518d\u8a66\u4e00\u6b21\u3002") from exc
        # Captures this click deleted (a file locked by another program is hidden now, removed later); 0 when
        # every selected capture was already gone, e.g. deleted from another browser or expired.
        message = (f"\u5df2\u522a\u9664 {removed} \u5f35\u7167\u7247\u3002" if removed
                   else "\u6c92\u6709\u53ef\u522a\u9664\u7684\u7167\u7247\uff0c\u6e05\u55ae\u5df2\u66f4\u65b0\u3002")
        return (message, picker, False, rows, "", None, None, "", *voice_clear)

    def delete_selected_uploads(names: list[str] | None, confirmed: bool) -> tuple:
        """Delete only the captures picked in the selector."""
        return delete_uploads(names, confirmed)

    def delete_all_uploads(confirmed: bool) -> tuple:
        """Delete every retained manual capture; fixed-camera captures are kept."""
        return delete_uploads(None, confirmed, everything=True)

    # Status, list, checkbox, table, answer reset and voice reset; one deletion at a time across clients.
    delete_outputs = [delete_status, uploads, confirm_delete, recent, *answer_outputs, *clear_outputs]
    delete_selected.click(
        delete_selected_uploads, inputs=[uploads, confirm_delete], outputs=delete_outputs,
        concurrency_limit=1, trigger_mode="once",
    )
    delete_all.click(
        delete_all_uploads, inputs=[confirm_delete], outputs=delete_outputs,
        concurrency_limit=1, trigger_mode="once",
    )

    # Registration is local-only. Reference pictures never enter the normal scene index.
    from findsee.mode1.personal_ui import build_personal_panel

    build_personal_panel(demo, backend)

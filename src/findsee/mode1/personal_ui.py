"""Local-only zh-TW registration and visual search for the seven Mode 1 categories."""

import logging
import sqlite3

import cv2
import gradio as gr

from findsee.app.controller import bgr_to_rgb, rgb_to_bgr
from findsee.config import TARGET_ITEMS
from findsee.mode1.backend import LocalBackend
from findsee.mode1.capture import read_snapshot
from findsee.mode1.personal import PersonalItems

_LOGGER = logging.getLogger(__name__)  # Package code logs internal errors without exposing server paths.


def build_personal_panel(demo: gr.Blocks, backend: LocalBackend) -> None:
    """Offer personal matching separately from generic questions and recent sightings."""
    registry = PersonalItems(backend.store)
    # zh-TW only, without the "/ English" halves (Gemini zh-TW review 5.3): each category choice
    # shows and returns the canonical item name, the same value the registry already stored.
    categories = list(TARGET_ITEMS)
    with gr.Accordion("\u6211\u7684\u7269\u54c1", open=False, elem_id="personal-panel"):
        # Same noun as the upload slot labels below; reference photos never become sightings.
        gr.Markdown("\u5148\u767b\u8a18\u7269\u54c1\uff0c\u518d\u4e0a\u50b3\u5834\u666f\u7167\u7247\u4e26\u5132\u5b58\u3002\u53c3\u8003\u7167\u7247\u4e0d\u7b97\u627e\u6771\u897f\u7684\u7d00\u9304\u3002")
        with gr.Row():
            name = gr.Textbox(label="\u7269\u54c1\u66b1\u7a31", placeholder="\u6211\u7684\u85cd\u8272\u9322\u5305", max_lines=1)
            category = gr.Dropdown(label="\u985e\u5225", choices=categories, value=None)
        # Arabic numerals as in the error text below; full "personal data" term as in the Mode 1 privacy notices.
        gr.Markdown("\u4e0a\u50b3 1 \u81f3 3 \u5f35\u4e0d\u540c\u89d2\u5ea6\u7684\u8fd1\u7167\uff0c\u8b93\u7269\u54c1\u76e1\u91cf\u4f54\u6eff\u756b\u9762\u3002\u8acb\u52ff\u5305\u542b\u4eba\u7269\u6216\u500b\u4eba\u8cc7\u6599\u3002")
        with gr.Row():
            # Separate image inputs accept pixel arrays, never user-provided server paths.
            photos = [gr.Image(label=f"\u53c3\u8003\u7167\u7247 {i}", sources=["upload"], type="numpy",
                               image_mode="RGB", height=150) for i in range(1, 4)]
        save = gr.Button("\u767b\u8a18\u7269\u54c1", variant="primary")
        # Plain-language storage notice: names and photo features stay on this computer until deleted
        # and are visible to everyone using this web page (same facts as before, without jargon).
        gr.Markdown("\u7269\u54c1\u540d\u7a31\u548c\u7167\u7247\u7279\u5fb5\u6703\u5b58\u5728\u9019\u53f0\u96fb\u8166\uff0c\u76f4\u5230\u60a8\u522a\u9664\u70ba\u6b62\uff1b\u4f7f\u7528\u9019\u500b\u7db2\u9801\u7684\u5176\u4ed6\u4eba\u4e5f\u80fd\u770b\u5230\u548c\u4f7f\u7528\u3002")
        with gr.Row():
            selected = gr.Dropdown(label="\u5df2\u767b\u8a18\u7269\u54c1", choices=registry.names(), value=None)
            refresh = gr.Button("\u91cd\u65b0\u6574\u7406", scale=0)
            search = gr.Button("\u5c0b\u627e\u7269\u54c1", variant="primary")
        status = gr.Textbox(label="\u6bd4\u5c0d\u7d50\u679c", interactive=False)
        gallery = gr.Gallery(label="\u53ef\u80fd\u76f8\u7b26\uff0c\u8acb\u78ba\u8a8d",
                             columns=3, rows=1, height=300, interactive=False)
        with gr.Row():
            confirm = gr.Checkbox(label="\u78ba\u8a8d\u522a\u9664\u9078\u53d6\u7684\u7269\u54c1", value=False)
            remove = gr.Button("\u522a\u9664\u767b\u8a18", scale=0)

    def picker(value=None):
        """Refresh the shared list without auto-selecting a different profile."""
        return gr.Dropdown(choices=registry.names(), value=value)

    def register_personal(item_name, label, first, second, third):
        """Persist features and clear reference previews after successful registration."""
        try:
            images = [rgb_to_bgr(p) for p in (first, second, third) if p is not None]
            saved = registry.register(item_name, label, images)
        except sqlite3.IntegrityError as exc:
            raise gr.Error("\u9019\u500b\u540d\u7a31\u5df2\u7d93\u7528\u904e\u4e86\uff0c\u8acb\u63db\u4e00\u500b\u540d\u7a31\u3002") from exc
        except sqlite3.Error as exc:
            _LOGGER.error("Personal item registration failed (%s)", type(exc).__name__)
            raise gr.Error("\u767b\u8a18\u5931\u6557\uff0c\u8acb\u7a0d\u5f8c\u518d\u8a66\u3002") from exc
        except (ValueError, TypeError, cv2.error) as exc:
            raise gr.Error("\u8acb\u8f38\u5165\u7269\u54c1\u540d\u7a31\u3001\u9078\u64c7\u985e\u5225\uff0c\u4e26\u4e0a\u50b3\u81f3\u5c11 1 \u5f35\u8fd1\u7167\u3002") from exc
        # Status ends with a full stop like other status lines; the trailing values clear the form inputs.
        return picker(saved), "\u5df2\u767b\u8a18\u3002", [], False, "", None, None, None

    def delete_personal(value, confirmed):
        """Require explicit confirmation for the currently selected item."""
        if not value or not confirmed:
            raise gr.Error("\u8acb\u9078\u53d6\u7269\u54c1\u4e26\u78ba\u8a8d\u522a\u9664\u3002")
        try:
            registry.delete(value)
        except sqlite3.Error as exc:
            _LOGGER.error("Personal item deletion failed (%s)", type(exc).__name__)
            raise gr.Error("\u522a\u9664\u5931\u6557\uff0c\u8acb\u7a0d\u5f8c\u518d\u8a66\u3002") from exc
        return picker(), "\u5df2\u522a\u9664\u767b\u8a18\u3002", [], False  # Status ends with a full stop like other status lines

    def find_personal(value):
        """Rank retained scenes, with source time and room for human confirmation."""
        if not value:
            raise gr.Error("\u8acb\u9078\u53d6\u5df2\u767b\u8a18\u7269\u54c1\u3002")
        try:
            backend.prune_expired()
            candidates = registry.search(value)
        except ValueError as exc:
            raise gr.Error("\u8acb\u91cd\u65b0\u6574\u7406\u6e05\u55ae\u3002") from exc
        except sqlite3.Error as exc:
            _LOGGER.error("Personal item search failed (%s)", type(exc).__name__)
            raise gr.Error("\u6bd4\u5c0d\u5931\u6557\uff0c\u8acb\u7a0d\u5f8c\u518d\u8a66\u3002") from exc
        previews = []
        for match in candidates:
            try:
                frame = read_snapshot(match.snapshot)
            except (FileNotFoundError, ValueError, OSError):
                continue  # A retention pass or concurrent write may make a frame unreadable.
            frame_h, frame_w = frame.shape[:2]
            x1, y1, x2, y2 = match.box
            x1, y1 = max(0, min(frame_w - 1, x1)), max(0, min(frame_h - 1, y1))
            x2, y2 = max(1, min(frame_w, x2)), max(1, min(frame_h, y2))
            if x2 > x1 and y2 > y1:
                cv2.rectangle(frame, (x1, y1), (x2 - 1, y2 - 1), (0, 220, 255), 3)
            stamp = match.snapshot.taken_at.astimezone().strftime("%m/%d %H:%M")
            previews.append((bgr_to_rgb(frame), f"{stamp}  {match.snapshot.location}"))
        message = ("\u4f9d\u76f8\u4f3c\u5ea6\u6392\u5e8f\uff0c\u8acb\u78ba\u8a8d\u3002" if previews else
                   "\u6700\u8fd1 20 \u5f35\u5834\u666f\u7167\u7247\u4e2d\uff0c\u627e\u4e0d\u5230\u76f8\u4f3c\u7684\u7269\u54c1\u3002")
        return message, previews

    def refresh_personal():
        """Discard stale selections and any previews from a previous search."""
        return picker(), "", [], False

    # Clear confirmation on selection changes, including changes made by another callback.
    outputs = [selected, status, gallery, confirm]
    demo.load(refresh_personal, inputs=[], outputs=outputs)
    refresh.click(refresh_personal, inputs=[], outputs=outputs)
    selected.input(lambda: ("", [], False), inputs=[], outputs=[status, gallery, confirm])
    save.click(register_personal, inputs=[name, category, *photos], outputs=[*outputs, name, *photos])
    remove.click(delete_personal, inputs=[selected, confirm], outputs=outputs)
    search.click(find_personal, inputs=[selected], outputs=[status, gallery], concurrency_limit=1)

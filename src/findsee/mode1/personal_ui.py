"""Bilingual, local-only registration and visual search for the seven Mode 1 categories."""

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
    english = ("Glasses", "Medicine bag", "Remote", "Keys", "Wallet", "Phone", "Cup")
    categories = [(f"{item} / {en}", item) for item, en in zip(TARGET_ITEMS, english, strict=True)]
    with gr.Accordion("\u6211\u7684\u7269\u54c1 / My Items", open=False):
        gr.Markdown(
            "\u5148\u767b\u8a18\u7269\u54c1\uff0c\u518d\u4e0a\u50b3\u5834\u666f\u7167\u7247\u4e26\u5132\u5b58\u3002\u53c3\u8003\u7167\u4e0d\u7b97\u76ee\u64ca\u7d00\u9304\u3002  \n"
            "Register an item, then save a scene photo. Reference photos are not sightings."
        )
        with gr.Row():
            name = gr.Textbox(label="\u7269\u54c1\u66b1\u7a31 / Item name", placeholder="\u6211\u7684\u85cd\u8272\u9322\u5305 / Blue wallet", max_lines=1)
            category = gr.Dropdown(label="\u985e\u5225 / Category", choices=categories, value=None)
        gr.Markdown(
            "\u4e0a\u50b3\u4e00\u81f3\u4e09\u5f35\u4e0d\u540c\u89d2\u5ea6\u7684\u8fd1\u7167\uff0c\u8b93\u7269\u54c1\u586b\u6eff\u756b\u9762\u3002\u8acb\u52ff\u5305\u542b\u4eba\u7269\u6216\u500b\u8cc7\u3002  \n"
            "Add 1-3 close-ups from different angles. Fill the frame. Exclude people and personal details."
        )
        with gr.Row():
            # Separate image inputs accept pixel arrays, never user-provided server paths.
            photos = [gr.Image(label=f"\u53c3\u8003\u7167 / Reference {i}", sources=["upload"], type="numpy",
                               image_mode="RGB", height=150) for i in range(1, 4)]
        save = gr.Button("\u767b\u8a18\u7269\u54c1 / Register item", variant="primary")
        gr.Markdown(
            "\u540d\u7a31\u8207\u5f71\u50cf\u7279\u5fb5\u4fdd\u7559\u5728\u672c\u6a5f\u76f4\u5230\u522a\u9664\uff0c\u4f7f\u7528\u6b64\u4f3a\u670d\u5668\u7684\u4eba\u90fd\u53ef\u5b58\u53d6\u3002  \n"
            "Names and visual features stay on this server until deleted and are shared with its users."
        )
        with gr.Row():
            selected = gr.Dropdown(label="\u5df2\u767b\u8a18\u7269\u54c1 / Registered items", choices=registry.names(), value=None)
            refresh = gr.Button("\u91cd\u65b0\u6574\u7406 / Refresh", scale=0)
            search = gr.Button("\u5c0b\u627e\u7269\u54c1 / Find item", variant="primary")
        status = gr.Textbox(label="\u6bd4\u5c0d\u7d50\u679c / Match status", interactive=False)
        gallery = gr.Gallery(label="\u53ef\u80fd\u76f8\u7b26\uff0c\u8acb\u78ba\u8a8d / Possible matches, please verify",
                             columns=3, rows=1, height=300, interactive=False)
        with gr.Row():
            confirm = gr.Checkbox(label="\u78ba\u8a8d\u522a\u9664\u9078\u53d6\u7684\u7269\u54c1 / Confirm deletion", value=False)
            remove = gr.Button("\u522a\u9664\u767b\u8a18 / Delete registration", scale=0)

    def picker(value=None):
        """Refresh the shared list without auto-selecting a different profile."""
        return gr.Dropdown(choices=registry.names(), value=value)

    def register_personal(item_name, label, first, second, third):
        """Persist features and clear reference previews after successful registration."""
        try:
            images = [rgb_to_bgr(p) for p in (first, second, third) if p is not None]
            saved = registry.register(item_name, label, images)
        except sqlite3.IntegrityError as exc:
            raise gr.Error("\u540d\u7a31\u5df2\u4f7f\u7528\uff0c\u8acb\u6539\u540d\u3002 / Name already used.") from exc
        except sqlite3.Error as exc:
            _LOGGER.exception("Personal item registration database failure")
            raise gr.Error("\u767b\u8a18\u5931\u6557\uff0c\u8acb\u7a0d\u5f8c\u518d\u8a66\u3002 / Could not save registration.") from exc
        except (ValueError, TypeError, cv2.error) as exc:
            raise gr.Error("\u8acb\u586b\u5beb\u540d\u7a31\u3001\u985e\u5225\u53ca\u81f3\u5c11\u4e00\u5f35\u8fd1\u7167\u3002 / Enter a name, category and close-up.") from exc
        return picker(saved), "\u5df2\u767b\u8a18 / Registered", [], False, "", None, None, None

    def delete_personal(value, confirmed):
        """Require explicit confirmation for the currently selected item."""
        if not value or not confirmed:
            raise gr.Error("\u8acb\u9078\u53d6\u7269\u54c1\u4e26\u78ba\u8a8d\u522a\u9664\u3002 / Select an item and confirm deletion.")
        try:
            registry.delete(value)
        except sqlite3.Error as exc:
            _LOGGER.exception("Personal item deletion database failure")
            raise gr.Error("\u522a\u9664\u5931\u6557\uff0c\u8acb\u7a0d\u5f8c\u518d\u8a66\u3002 / Could not delete registration.") from exc
        return picker(), "\u5df2\u522a\u9664\u767b\u8a18 / Registration removed", [], False

    def find_personal(value):
        """Rank retained scenes, with source time and room for human confirmation."""
        if not value:
            raise gr.Error("\u8acb\u9078\u53d6\u5df2\u767b\u8a18\u7269\u54c1\u3002 / Select a registered item.")
        try:
            backend.prune_expired()
            candidates = registry.search(value)
        except ValueError as exc:
            raise gr.Error("\u8acb\u91cd\u65b0\u6574\u7406\u6e05\u55ae\u3002 / Refresh the list.") from exc
        except sqlite3.Error as exc:
            _LOGGER.exception("Personal item search database failure")
            raise gr.Error("\u6bd4\u5c0d\u5931\u6557\uff0c\u8acb\u7a0d\u5f8c\u518d\u8a66\u3002 / Could not search items.") from exc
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
        message = ("\u4f9d\u76f8\u4f3c\u5ea6\u6392\u5e8f\uff0c\u8acb\u78ba\u8a8d\u3002 / Review by similarity." if previews else
                   "\u6700\u8fd1 20 \u5f35\u5834\u666f\u672a\u627e\u5230\u76f8\u4f3c\u7269\u54c1\u3002 / No similar item in the last 20 scenes.")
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

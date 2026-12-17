"""Unified Gradio 6.32.0 web interface and CLI launcher for FindSee (Part D: ``B-13`` & ``B-17``).

Contract: ``work/gemini-main/D-20261201T0951Z-gemini-c68b/LANES.md`` section 1.3.

Gradio 6.32.0 rules:
- Do NOT pass ``theme=`` or ``css=`` into ``gr.Blocks(...)`` (Gradio 6 moved them to ``launch()``).
- Use ``gr.Tabs(selected="mode1")`` with ``gr.Tab(..., id="mode1")`` and ``gr.Tab(..., id="mode2")``.
- Use ``gr.Image(type="numpy", image_mode="RGB")`` and convert RGB <-> BGR strictly via
  ``rgb_to_bgr`` / ``bgr_to_rgb`` on every callback boundary.
- Display ``MEDICATION_DISCLAIMER`` permanently on Mode 2 UI and format every OCR read-out through
  ``AppController.enhance_mode2(..., run_ocr=True)`` (``B-17``).
- Source encoding: strictly pure 7-bit ASCII (all bytes < 128), with ``\\uXXXX`` escapes for zh-TW.
"""

from __future__ import annotations

import argparse  # CLI option parsing for --host, --port, --share, and --no-launch.
import json  # Serialize the trusted notice as a JavaScript string literal, including any future quotes.
import logging  # Server-side record of handoff / Mode 2 failures that the browser must not see.
import os  # Scope GRADIO_TEMP_DIR under data/runtime/ during launch (A-014).
import wave  # Surface invalid speech output while preserving the text result.
from pathlib import Path  # Load the enhanced viewer's local browser controls.
from tempfile import TemporaryDirectory  # Give each server its own disposable media cache.

import cv2  # Catch native video decoder errors at the Gradio boundary.
import gradio as gr  # Gradio 6.32.0 Blocks UI framework.
import numpy as np  # RGB image arrays exchanged across Gradio gr.Image callbacks.
from starlette.requests import Request  # Only a font filename crosses the local asset boundary.
from starlette.responses import FileResponse, Response  # Stream font bytes outside Gradio's UI configuration.
from starlette.routing import Route  # Expose a single read-only route in the existing app.

from findsee.app.controller import (  # UI-agnostic controller, result types, and channel converters.
    AppController,
    Mode1Answer,
    bgr_to_rgb,
    create_demo_controller,
    rgb_to_bgr,
)
from findsee.app.quick_items import (  # Editable quick-search list rules and storage (pure, testable).
    MAX_QUICK_ITEMS,
    QUICK_ITEMS_FILENAME,
    QuickItems,
    QuickItemsError,
    allowed_quick_items,
)
from findsee.config import get_runtime_data_dir  # Active runtime data root for ephemeral caches.
from findsee.app.video import extract_frame  # Decode one selected still without indexing it.
from findsee.mode1.backend import LocalBackend, VIDEO_MAX_SECONDS  # Shared upload duration limit.
from findsee.mode2 import (  # Medication disclaimer, named presets, and preset lookup.
    MEDICATION_DISCLAIMER,
    PRESETS,
    get_preset,
)
from findsee.types import DENOISE_METHODS, DISPLAY_MODES  # Valid dropdown choices for Mode 2 controls.

# Public API exported by ``from findsee.app.main import *`` (frozen in LANES.md section 1.3).
__all__ = ["build_app", "main"]

# One record per operation. Handled failures expose the exception class without private paths or media.
_LOGGER = logging.getLogger(__name__)

# Default Mode 2 preset name used to initialize the Mode 2 radio and parameter controls.
_DEFAULT_PRESET_NAME: str = "cataract"

# Gradio displays the bilingual label but passes the original key to callbacks and API clients.
# Keep the same wording in the completion and handoff messages, including slider overrides.
_PRESET_LABELS = {
    "cataract": "\u767d\u5167\u969c (Cataract)",
    "amd": "\u8001\u5e74\u6027\u9ec3\u6591\u90e8\u75c5\u8b8a (AMD)",
    "custom": "\u81ea\u8a02 (Custom)",
}
_DISPLAY_LABELS = {
    "plain": "\u4e00\u822c (Standard)",
    "binary_dark": "\u9ed1\u5e95\u9ec3\u5b57 (Yellow on black)",
    # Plain zh-TW name for the yellowing offset (Gemini zh-TW review 5.3); English tag kept for bilingual labels.
    "color_precomp": "\u6e1b\u9ec3\u88dc\u511f (Color precompensation)",
}
# Describe each filter by its visible effect instead of DSP names (Gemini zh-TW review 5.3).
# Each label still carries Latin and Han text, as tests/app/test_option_labels.py requires.
_DENOISE_LABELS = {
    "none": "\u4e0d\u8655\u7406 (None)",
    "median": "\u53bb\u9846\u7c92\u96dc\u9ede (Median)",
    "bilateral": "\u67d4\u5316\u4e26\u4fdd\u7559\u5b57\u908a (Bilateral)",
    "nlm": "\u7d30\u7dfb\u53bb\u96dc\u8a0a\u00b7\u8f03\u6162 (NLM)",
}

# Local assets are packaged with the demo so the reading controls and layout also work offline.
_ASSETS = Path(__file__).with_name("assets")
RESPONSIVE_CSS: str = (_ASSETS / "findsee.css").read_text(encoding="utf-8")
# Gradio 6's automatic CSS scoping drops @container rules. A static stylesheet in the document
# head keeps native container queries intact, including the PC's simulated phone layout.
PAGE_HEAD = f"<style id='findsee-style'>{RESPONSIVE_CSS}</style>"

# Only these two local faces and their bundled license may be requested. A fixed
# list keeps templates, caches and photos out of the public font route.
_FONT_FILES = {"TaipeiSansTCBeta-Regular.woff2", "TaipeiSansTCBeta-Bold.woff2", "TaipeiSansTC-OFL.txt"}


async def _font_asset(request: Request) -> Response:
    """Serve a packaged typeface or its license without exposing local paths."""
    name = request.path_params["name"]
    if name not in _FONT_FILES:
        return Response(status_code=404)
    asset = _ASSETS / name
    if asset.is_symlink() or not asset.is_file():
        return Response(status_code=404)
    # Keep repeat visits cheap and avoid inflating every page response with font data.
    mime = "font/woff2" if name.endswith(".woff2") else "text/plain"
    return FileResponse(asset, media_type=mime, headers={"Cache-Control": "public, max-age=86400"})


_FONT_ROUTE = Route("/findsee-fonts/{name}", _font_asset, methods=["GET"])


# Default CLI host and port values for launching the Gradio HTTP server.
_DEFAULT_HOST: str = "127.0.0.1"
_DEFAULT_PORT: int = 7860
# Hosts that keep the server on this computer; voice (microphone recordings) runs only on these.
_LOOPBACK_HOSTS: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")


def _voice_unavailable_reason() -> str | None:
    """Return why local speech recognition cannot run here (short ASCII text), or None when it can.

    Checks only what is cheap and certain at startup, without importing or loading the model: the
    faster-whisper package is installed, and ``findsee.voice.asr.DEFAULT_MODEL`` holds the CTranslate2 weights
    (``model.bin``), which ``asr`` loads with ``local_files_only=True``. Speech output (Windows SAPI / eSpeak NG)
    is not probed here: a missing voice engine keeps the text answer and reports it in the voice status.
    """
    import importlib.util  # find_spec checks installation without importing faster-whisper (slow)

    if importlib.util.find_spec("faster_whisper") is None:
        return "faster-whisper not installed; run: python start.py --voice"
    from findsee.voice.asr import DEFAULT_MODEL  # stdlib-only module; the model path, models/faster-whisper-small

    if not (DEFAULT_MODEL / "model.bin").is_file():
        return f"Whisper model missing in models/{DEFAULT_MODEL.name}; run: python start.py --voice"
    return None


def _preset_control_values(preset_name: str) -> tuple[float, float, float, str, str, float]:
    """Return the 6 Mode 2 control values corresponding to ``preset_name``.

    Args:
        preset_name: registered preset key in ``PRESETS`` (e.g. ``"cataract"`` or ``"amd"``).

    Returns:
        Tuple ``(zoom, clahe_clip, sharpen_amount, display, denoise, blue_gain)``.
    """
    # Look up immutable Preset dataclass and unpack the 6 UI-editable parameters.
    preset = get_preset(preset_name)
    return (
        float(preset.zoom),
        float(preset.clahe_clip),
        float(preset.sharpen_amount),
        str(preset.display),
        str(preset.denoise),
        float(preset.blue_gain),
    )


# zh-TW status line for each QuickItemsError.reason raised when saving the quick-search list.
_QUICK_ERROR_TEXT = {
    "type": "\u8acb\u5f9e\u6e05\u55ae\u4e2d\u9078\u64c7\u7269\u54c1\u3002",
    "empty": "\u8acb\u81f3\u5c11\u9078\u64c7\u4e00\u9805\u7269\u54c1\u3002",
    "too_many": f"\u6700\u591a\u53ea\u80fd\u9078 {MAX_QUICK_ITEMS} \u9805\u7269\u54c1\u3002",
    "duplicate": "\u540c\u4e00\u9805\u7269\u54c1\u53ea\u80fd\u9078\u4e00\u6b21\u3002",
    "unknown": "\u6709\u7269\u54c1\u7121\u6cd5\u67e5\u8a62\uff0c\u8acb\u5f9e\u6e05\u55ae\u4e2d\u9078\u64c7\u3002",
}


def build_app(controller: AppController | None = None, *, camera_preview: bool = False) -> gr.Blocks:
    """Construct the unified FindSee Mode 1 + Mode 2 Gradio 6 ``Blocks`` application.

    Returns the configured ``gr.Blocks`` object without calling ``.launch()``.

    Args:
        controller: optional ``AppController`` instance; defaults to ``create_demo_controller()``.
        camera_preview: enable local preview controls only when launching on a loopback host.

    Returns:
        Configured ``gr.Blocks`` instance wiring Mode 1 search, zoom-in handoff, Mode 2
        sample loading, preset/slider controls, enhancement, and disclaimer-bearing OCR.

    Raises:
        TypeError: ``controller`` is neither ``None`` nor an ``AppController``.
    """
    # Resolve default offline demo controller when caller passes None.
    if controller is None:
        active_controller: AppController = create_demo_controller()
    elif isinstance(controller, AppController):
        active_controller = controller
    else:
        raise TypeError(f"controller must be an AppController or None; got {type(controller).__name__}")

    # Load initial Mode 2 slider/dropdown defaults from the cataract preset.
    init_zoom, init_clahe, init_sharpen, init_display, init_denoise, init_blue = _preset_control_values(
        _DEFAULT_PRESET_NAME
    )
    # Ordered preset names for the Mode 2 radio.
    preset_choices = [(_PRESET_LABELS[key], key) for key in PRESETS]
    # Editable quick-search list. Defaults are today's buttons (7 targets locally, 3 in the offline demo);
    # allowed labels are those the backend's own parse_query (the ask_mode1 path) resolves to themselves.
    # Registered personal items are NOT offered: they are searched by their own panel, not by ask_mode1.
    quick_defaults: tuple[str, ...] = active_controller.known_demo_items()
    quick_items = QuickItems(
        quick_defaults,
        allowed_quick_items(quick_defaults, lambda text: active_controller.backend.parse_query(text).item),
        # Only the local backend persists the list (git-ignored runtime folder); the demo stays session-only.
        path=(get_runtime_data_dir() / QUICK_ITEMS_FILENAME)
        if isinstance(active_controller.backend, LocalBackend) else None,
    )
    # List shown when the page is built (read-only file access; a page load re-reads it, see demo.load below).
    initial_quick: tuple[str, ...] = quick_items.load()
    # Only a voice-enabled backend supplies speech output. Keep the demo and text-only UI intact.
    synthesize_audio = getattr(active_controller.backend, "synthesize_audio", None)
    # Only the local voice backend provides both command recognition and offline confirmation.
    transcribe_command = getattr(active_controller.backend, "transcribe_command", None)
    voice_controls = callable(transcribe_command) and callable(synthesize_audio) and not active_controller.is_stub

    # Build top-level Gradio 6 Blocks container with bounded cache retention (A-014).
    # Never pass theme= or css= to gr.Blocks in Gradio 6; analytics_enabled=False prevents telemetry.
    with gr.Blocks(analytics_enabled=False, title="FindSee", delete_cache=(3600, 86400)) as demo:
        # Keep Gradio cache location pointed under runtime data without creating dirs on construction.
        demo.GRADIO_CACHE = str(get_runtime_data_dir() / "gradio_cache")
        # Record active controller metadata cleanly so main() can gate --share safely.
        demo._findsee_controller = active_controller  # type: ignore[attr-defined]
        # Shared per-session state holding the latest Mode1Answer for the Mode 1 -> Mode 2 handoff.
        last_answer_state = gr.State(value=None)

        # The guide describes the selected backend. Only static, trusted content enters HTML templates.
        audio_enabled = not active_controller.is_stub and getattr(active_controller.backend, "supports_audio", True)
        # A shared recorder and compact player give both modes the same controls and browser preferences.
        recorder_js = (_ASSETS / "recorder.js").read_text(encoding="utf-8")
        player_html = (_ASSETS / "play.html").read_text(encoding="utf-8")
        player_js = (_ASSETS / "play.js").read_text(encoding="utf-8")
        first_step = ("\u793a\u7bc4\u6a21\u5f0f\u5df2\u5099\u59a5\u85e5\u888b\u3001\u8001\u82b1\u773c\u93e1\u548c\u9059\u63a7\u5668\u7684\u7167\u7247\u3002" if active_controller.is_stub else
                      "\u9ede\u958b\u4e0b\u65b9\u7684\u300c\u65b0\u589e\u7167\u7247\u6216\u62cd\u7167\u300d\uff0c\u52a0\u5165\u7167\u7247\u3001\u586b\u5beb\u62cd\u651d\u5730\u9ede\uff0c\u6309\u300c\u5075\u6e2c\u4e26\u5132\u5b58\u300d\u3002")
        header = (_ASSETS / "header.html").read_text(encoding="utf-8").replace("__FIRST_STEP__", first_step)
        # Show voice directions only for the corresponding controls present in this session.
        header = header.replace("__FIND_VOICE__", "<li>\u6309\u300c\u8a9e\u97f3\u8f38\u5165\u300d\u8aaa\u8a71\uff0c\u518d\u6309\u4e00\u6b21\u505c\u6b62\u3002\u78ba\u8a8d\u641c\u5c0b\u6b04\u7684\u6587\u5b57\u5f8c\u6309\u300c\u67e5\u8a62\u4f4d\u7f6e\u300d\u3002</li>"
                                if audio_enabled else "")
        header = header.replace("__READ_VOICE__", "<li>\u6309\u300c\u8a9e\u97f3\u8f38\u5165\u300d\u9304\u4e0b\u6307\u4ee4\uff0c\u518d\u6309\u4e00\u6b21\u505c\u6b62\u3002\u5728\u4e0a\u65b9\u78ba\u8a8d\u6587\u5b57\u5f8c\u6309\u300c\u57f7\u884c\u8a9e\u97f3\u6307\u4ee4\u300d\u6216\u300c\u53d6\u6d88\u300d\u3002\u53ea\u6703\u6717\u8b80\u64cd\u4f5c\u7d50\u679c\u3002</li>"
                                if voice_controls else "")
        # The local browser reader follows the same preference as voice replies.
        header = header.replace("__READ_ALOUD__", (
            "<li>\u958b\u555f\u300c\u81ea\u52d5\u64ad\u653e\u8a9e\u97f3\u56de\u7b54\u300d\u5f8c\uff0c\u6309\u300c\u8fa8\u8b58\u6587\u5b57\u300d\u6703\u5148\u807d\u5230\u5b89\u5168\u63d0\u9192\uff0c\u518d\u807d\u5230\u7d50\u679c\u3002"
            "\u6309\u7d50\u679c\u53f3\u5074\u7684\u5587\u53ed\u53ef\u505c\u6b62\u6216\u91cd\u64ad\u3002\u9700\u6709\u672c\u6a5f\u4e2d\u6587\u8a9e\u97f3\u3002</li>"
        ) if voice_controls else "")
        gr.HTML(html_template=header, js_on_load=(_ASSETS / "header.js").read_text(encoding="utf-8"),
                elem_id="findsee-header", apply_default_css=False)

        # Keep both destinations in view even at phone widths. Stable tab IDs support the photo handoff.
        with gr.Tabs(selected="mode1", elem_id="findsee-tabs", overflow_behavior="wrap") as tabs:
            with gr.Tab(label="\u627e\u6771\u897f", id="mode1"):
                # Ask by typing, choosing an item, or explicitly opening the microphone. No device opens on load.
                with gr.Row(elem_id="find-hero"):
                    with gr.Column(elem_id="find-form", min_width=280, scale=3):
                        # State the source of sightings up front, particularly in the offline sample app.
                        hint = ("\u96e2\u7dda\u793a\u7bc4\uff1a\u8f38\u5165\u7269\u54c1\u540d\u7a31\uff0c\u6216\u9ede\u9078\u4e0b\u65b9\u7684\u7bc4\u4f8b\u3002"
                                if active_controller.is_stub else "\u8f38\u5165\u7269\u54c1\u540d\u7a31\uff0c\u6216\u5f9e\u300c\u5feb\u901f\u67e5\u8a62\u300d\u76f4\u63a5\u9078\u53d6\u3002")
                        # Keep the upload option separate from the instructions so phones can hide the
                        # introductory text without losing the optional audio source or the reopen button.
                        switch = '<button type="button" data-switch-audio>\u4e0a\u50b3\u8a9e\u97f3\u6a94</button>' if audio_enabled else ""
                        gr.HTML(
                            html_template=(
                                '<h1><button type="button" data-find-toggle aria-expanded="true" title="\u6536\u5408\u67e5\u8a62">'
                                f'<span>\u60f3\u627e\u4ec0\u9ebc\u7269\u54c1\uff1f</span></button></h1>'
                                f'<p><span class="query-hint">{hint}</span>{switch}</p>'
                            ),
                            elem_id="find-title", apply_default_css=False,
                            js_on_load=(_ASSETS / "search.js").read_text(encoding="utf-8") + "\n" + recorder_js,
                        )
                        with gr.Row(elem_id="mode1-question-row"):
                            mode1_question = gr.Textbox(
                                label="\u8acb\u8f38\u5165\u8981\u627e\u7684\u7269\u54c1\u6216\u554f\u984c", show_label=False, container=False,
                                # The sample question fits narrow screens without a separate example prefix.
                                placeholder="\u773c\u93e1\u5728\u54ea\u88e1\uff1f", min_width=280, elem_id="find-query",
                            )

                        # Per-session copy of the quick-search list (list[str], list order); save/reset replace it.
                        quick_items_state = gr.State(value=list(initial_quick))
                        # Primary query button with the quick-search list right beside it (user request 2026-12-15: one
                        # list next to \u67e5\u8a62\u4f4d\u7f6e instead of one button per item). Picking an entry asks for it at once,
                        # then the list's selection clears so the same entry can be picked again. Its choices are the
                        # editable list below. elem_id: RESPONSIVE_CSS keeps the two side by side on a phone.
                        with gr.Row(elem_id="mode1-quick-row"):
                            mode1_ask_btn = gr.Button(
                                "\u67e5\u8a62\u4f4d\u7f6e",
                                variant="primary", elem_id="find-submit",
                                scale=1,  # narrower than the list: the list holds the longer item names
                                min_width=120,  # px; keeps the zh-TW label on one line
                            )
                            # \u300c\u5feb\u901f\u67e5\u8a62\u300d list: choices = the session's quick-search items, nothing selected.
                            quick_pick = gr.Dropdown(
                                label="\u5feb\u901f\u67e5\u8a62",
                                choices=list(initial_quick),
                                value=None,
                                interactive=True, show_label=False, container=False, filterable=False,
                                elem_id="find-quick",
                                scale=2,
                                min_width=160,  # px
                            )

                        # Native Gradio media controls request the microphone only after an explicit tap.
                        mode1_audio = gr.Audio(
                            label="\u8a9e\u97f3\u8f38\u5165", sources=["microphone", "upload"], show_label=False,
                            type="filepath", interactive=True, visible=audio_enabled, elem_id="find-voice", buttons=[],
                        )
                        if audio_enabled and callable(synthesize_audio):
                            # The editable search box owns the query. Keep a transcript for attribution only.
                            prepared_speech = gr.State(value="")
                            speech_hint = gr.Markdown("", elem_id="find-speech-hint", container=False)
                    # A decorative inline illustration adds no upload route, screen-reader noise or network requests.
                    gr.HTML(html_template=(_ASSETS / "still-life.html").read_text(encoding="utf-8"),
                            elem_id="find-art", min_width=0, scale=2, apply_default_css=False)

                # The result region stays empty until a query returns an answer or a useful error.
                with gr.Column(elem_id="find-results"):
                    gr.HTML(html_template='<p role="status">\u6b63\u5728\u67e5\u8a62\uff0c\u8acb\u7a0d\u5019\u2026</p>',
                            elem_id="find-pending", apply_default_css=False)
                    # Place a compact replay control alongside the result heading. The invisible
                    # Gradio audio output still uses the existing local, expiring media route.
                    if callable(synthesize_audio):
                        gr.HTML(html_template=player_html,
                                elem_id="answer-heading", apply_default_css=False)
                    mode1_answer_box = gr.Textbox(
                        label="\u67e5\u8a62\u7d50\u679c",
                        show_label=not callable(synthesize_audio),
                        interactive=False,
                        lines=2, placeholder=" ", elem_id="find-answer",
                    )
                    # Keep voice-only controls out of the component tree for existing text-only callers.
                    voice_outputs = []
                    if callable(synthesize_audio):
                        voice_outputs = [
                            # Transcript of the recording; named apart from Mode 2's OCR button (user request 2026-12-15).
                            gr.Textbox(label="\u8a9e\u97f3\u8fa8\u8b58\u7d50\u679c\uff08\u4f60\u8aaa\u7684\u8a71\uff09", interactive=False, placeholder=" ", elem_classes="empty-status"),
                            gr.Audio(label="\u64ad\u653e\u8a9e\u97f3\u56de\u7b54", autoplay=False, interactive=False,
                                     visible="hidden", elem_id="find-reply"),
                            gr.Textbox(label="\u8a9e\u97f3\u72c0\u614b", interactive=False, placeholder=" ", elem_classes="empty-status"),
                        ]
                        # Only Mode 1 answers reach this browser-only player. Never connect OCR or medicine text.
                        voice_outputs[1].change(
                            fn=None, inputs=[voice_outputs[1]], api_visibility="private",
                            js=player_js, show_progress="hidden",
                        )
                    # Display the photo, history controls and handoff only for a matching sighting.
                    mode1_image = gr.Image(
                        elem_id="find-image",
                        # Keep the local viewer and download action without a public share shortcut.
                        buttons=["fullscreen", "download"],
                        label="\u627e\u5230\u7684\u7167\u7247\uff08\u5df2\u6846\u51fa\u7269\u54c1\uff09",
                        type="numpy",
                        image_mode="RGB",
                        interactive=False,
                    )

                    # Mode 1 -> Mode 2 zoom-in handoff action button and status line.
                    with gr.Row(elem_id="handoff-row"):
                        handoff_btn = gr.Button(
                            "\u653e\u5927\u770b",
                            variant="secondary",
                        )
                        mode1_handoff_status = gr.Textbox(
                            label="\u8f49\u5165\u72c0\u614b",
                            interactive=False,
                            lines=1, placeholder=" ", elem_classes="empty-status",
                        )

                    # Only the explicitly selected local backend may add persistent sightings.
                    if isinstance(active_controller.backend, LocalBackend):
                        # Navigate by the last displayed answer, independent of edits to the query box.
                        with gr.Row(elem_id="history-row"):
                            # Each step is one photo; zh-TW only (Gemini zh-TW review 5.3).
                            older = gr.Button("\u4e0a\u4e00\u5f35\uff08\u8f03\u65e9\uff09")
                            newer = gr.Button("\u4e0b\u4e00\u5f35\uff08\u8f03\u65b0\uff09")
                        gr.Markdown("\u627e\u932f\u4e86\u55ce\uff1f\u53ef\u67e5\u770b\u540c\u4e00\u7269\u54c1\u6700\u8fd1 5 \u5f35\u7167\u7247\uff0c\u518d\u6309\u300c\u653e\u5927\u770b\u300d\u3002", elem_id="history-hint")

                if isinstance(active_controller.backend, LocalBackend):
                    def history_handler(step: int):
                        """Bind a direction without exposing file paths or offsets as browser inputs."""
                        def browse_history(answer: Mode1Answer | None) -> tuple:
                            """Update the image, text and handoff state from one retained capture."""
                            if answer is None or answer.sighting is None:
                                raise gr.Error("\u8acb\u5148\u67e5\u8a62\u7269\u54c1\u3002")
                            try:
                                hit, pixels, position, count = active_controller.backend.browse(answer.sighting, step)
                            except IndexError as exc:
                                raise gr.Error("\u6c92\u6709\u66f4\u65e9\u7684\u7d00\u9304\u3002" if step > 0 else "\u5df2\u662f\u6700\u65b0\u7d00\u9304\u3002") from exc
                            except (LookupError, OSError, ValueError) as exc:
                                raise gr.Error("\u7d00\u9304\u5df2\u8b8a\u66f4\uff0c\u8acb\u91cd\u65b0\u67e5\u8a62\u3002") from exc
                            selected = active_controller.sighting_answer(answer.query, hit, pixels)
                            text = f"\u7b2c {position}/{count} \u5f35\uff5c{selected.answer_text}"
                            # The spoken answer described the previous photo: clear any voice outputs too.
                            return (text, bgr_to_rgb(selected.annotated_bgr), selected, "",
                                    *(None for _ in voice_outputs))

                        return browse_history

                    # A selection changes the unannotated crop source as well as the visible box.
                    for button, direction, endpoint in ((older, 1, "older_sighting"), (newer, -1, "newer_sighting")):
                        button.click(
                            history_handler(direction), inputs=[last_answer_state], api_name=endpoint,
                            outputs=[mode1_answer_box, mode1_image, last_answer_state, mode1_handoff_status,
                                     *voice_outputs],
                        )

                # A timed CLI camera supplies its own detections. Otherwise the local operator can
                # explicitly start a transient demo. Shared and offline demos have no camera callback.
                if camera_preview and isinstance(active_controller.backend, LocalBackend):
                    from findsee.app.camera import build_camera_preview

                    build_camera_preview(active_controller.backend)

                # Three built-in examples in the offline app. The live app instead offers photo management.
                examples = []
                if active_controller.is_stub:
                    gr.HTML(html_template="<h2>\u8a66\u8457\u627e\u627e\u770b</h2><p>\u9ede\u9078\u7269\u54c1\uff0c\u770b\u770b\u5b83\u5728\u54ea\u88e1\u3002</p>",
                            elem_id="demo-title", apply_default_css=False)
                    with gr.Row(elem_id="find-examples"):
                        for item in quick_defaults:
                            # State holds a canonical label. The regular quick handler validates it again.
                            examples.append((gr.Button(item), gr.State(item)))

                # Group infrequent controls below results without changing the storage or deletion callbacks.
                with gr.Column(elem_id="find-library"):
                    if isinstance(active_controller.backend, LocalBackend):
                        from findsee.mode1.ui import build_memory_panel

                        build_memory_panel(
                            demo, active_controller.backend,
                            [mode1_answer_box, mode1_image, last_answer_state, mode1_handoff_status],
                            clear_outputs=voice_outputs,
                        )

                    # Keep customization separate from asking a question.
                    with gr.Accordion("\u7de8\u8f2f\u5feb\u901f\u67e5\u8a62", open=False, elem_id="quick-editor"):
                        # Plain zh-TW hint: how ordering works and where the edit is kept.
                        gr.Markdown(
                            f"\u9078\u64c7\u8981\u986f\u793a\u7684\u7269\u54c1\uff0c\u6e05\u55ae\u6703\u4f9d\u9078\u53d6\u7684\u9806\u5e8f\u6392\u5217\uff08\u6700\u591a {MAX_QUICK_ITEMS} \u9805\uff09\u3002"
                            "\u8981\u8abf\u6574\u9806\u5e8f\uff0c\u53ef\u5148\u79fb\u9664\u518d\u4f9d\u5e8f\u52a0\u56de\u3002"
                            + ("\u8a2d\u5b9a\u6703\u5b58\u5728\u9019\u53f0\u96fb\u8166\u3002" if quick_items.persistent
                               else "\u96e2\u7dda\u793a\u7bc4\u6a21\u5f0f\uff1a\u4fee\u6539\u53ea\u5728\u9019\u6b21\u958b\u555f\u7684\u7db2\u9801\u6709\u6548\u3002")
                        )
                        # Multiselect of the allowed labels; its value order is the quick-search list order.
                        quick_editor = gr.Dropdown(
                            label="\u5feb\u901f\u67e5\u8a62\u7684\u7269\u54c1",
                            choices=list(quick_items.allowed),
                            value=list(initial_quick),
                            multiselect=True,
                            max_choices=MAX_QUICK_ITEMS,
                            interactive=True,
                        )
                        with gr.Row():
                            quick_save_btn = gr.Button("\u5132\u5b58", variant="primary")
                            quick_reset_btn = gr.Button("\u6062\u5fa9\u9810\u8a2d")
                        # One-line result of the last save or reset.
                        quick_status = gr.Textbox(label="\u5feb\u901f\u67e5\u8a62\u72c0\u614b", interactive=False, lines=1)

            with gr.Tab(label="\u667a\u6167\u653e\u5927\u93e1", id="mode2") as magnifier:
                # Prepare cached models on Gradio's worker while the user chooses an image.
                # This private event never receives pixels or text and cannot trigger a read.
                magnifier.select(
                    fn=active_controller.prepare_mode2_ocr, inputs=[], outputs=[], api_visibility="private",
                    trigger_mode="once", concurrency_limit=1, show_progress="hidden",
                )
                # A permanent safety banner stays above the source and the OCR controls.
                gr.HTML(html_template="<h1>\u60f3\u770b\u6e05\u695a\u4ec0\u9ebc\uff1f</h1><p>\u4e0a\u50b3\u7167\u7247\u6216\u8f09\u5165\u793a\u7bc4\u85e5\u888b\uff0c\u518d\u6309\u300c\u589e\u5f37\u5f71\u50cf\u300d\u3002</p>",
                        elem_id="read-title", apply_default_css=False)
                gr.Markdown(f"**\u7528\u85e5\u5b89\u5168\u63d0\u793a\uff1a{MEDICATION_DISCLAIMER}**", elem_id="medicine-note")

                # Source and actions precede results in DOM order, even without CSS or on a phone.
                with gr.Row(elem_id="mode2-images"):
                    with gr.Column(min_width=320, elem_id="read-workspace"):
                        mode2_source_image = gr.Image(
                            label="\u539f\u59cb\u5f71\u50cf",
                            type="numpy", elem_id="read-source", height=264, placeholder="\u9ede\u9019\u88e1\u4e0a\u50b3\u7167\u7247",
                            image_mode="RGB",
                        )
                        if voice_controls:
                            # The recorder stays visible even when the presets move into the desktop dock.
                            with gr.Column(min_width=240, elem_id="read-voice"):
                                command_audio = gr.Audio(
                                    label="\u653e\u5927\u93e1\u8a9e\u97f3\u6307\u4ee4", sources=["microphone", "upload"], type="filepath",
                                    show_label=False, interactive=True, elem_id="mode2-command", buttons=[],
                                )
                                # The recorder opens this native modal only after successful recognition.
                                gr.HTML(html_template=(
                                    '<p>\u4e00\u6b21\u8aaa\u4e00\u500b\u6307\u4ee4\uff0c\u4f8b\u5982\u300c\u653e\u5927\u4e00\u9ede\u300d\u3002\u8a9e\u97f3\u6307\u4ee4\u53ea\u64ad\u5831\u64cd\u4f5c\u7d50\u679c\u3002'
                                    '<button type="button" data-switch-audio>\u4e0a\u50b3\u8a9e\u97f3\u6a94</button></p>'
                                    '<dialog aria-labelledby="command-title" id="command-review">'
                                    '<h2 id="command-title">\u8981\u57f7\u884c\u9019\u500b\u6307\u4ee4\u55ce\uff1f</h2></dialog>'
                                ), js_on_load=recorder_js, elem_id="command-prompt", apply_default_css=False)
                                with gr.Column(elem_id="command-confirm", min_width=0):
                                    # Gradio owns the single editable transcript and both explicit decisions.
                                    command_text = gr.Textbox(
                                        label="\u8a9e\u97f3\u8fa8\u8b58\u7d50\u679c\uff08\u4f60\u8aaa\u7684\u8a71\uff09", interactive=True, lines=1,
                                        placeholder="\u4f8b\u5982\uff1a\u653e\u5927\u4e00\u9ede", elem_id="command-text",
                                    )
                                    with gr.Row(elem_id="command-actions"):
                                        gr.Button("\u53d6\u6d88", elem_id="command-cancel", min_width=90)
                                        command_button = gr.Button("\u57f7\u884c\u8a9e\u97f3\u6307\u4ee4", variant="primary",
                                                                   elem_id="command-run", min_width=145)
                                # This separate player can only receive the allowlisted command reply below.
                                gr.HTML(html_template=player_html.replace("\u67e5\u8a62\u7d50\u679c", "\u64cd\u4f5c\u7d50\u679c").replace(
                                    "data-answer-play", "data-command-play",
                                ), elem_id="command-heading", apply_default_css=False)
                                command_status = gr.Textbox(label="\u8a9e\u97f3\u6307\u4ee4\u72c0\u614b", interactive=False,
                                                            show_label=False, placeholder=" ", elem_id="command-status",
                                                            elem_classes="empty-status")
                                command_reply = gr.Audio(label="\u8a9e\u97f3\u64cd\u4f5c\u78ba\u8a8d", autoplay=False, interactive=False,
                                                         visible="hidden", elem_id="read-reply")
                                command_reply.change(
                                    fn=None, inputs=[command_reply], api_visibility="private",
                                    js=player_js.replace("data-answer-play", "data-command-play"),
                                    show_progress="hidden",
                                )

                        # The preset row moves into the desktop dock. The arrow reuses these same controls.
                        with gr.Row(elem_id="mode2-settings"):
                            gr.HTML(html_template=(
                                '<h2 id="tuning-title">\u5f71\u50cf\u8a2d\u5b9a</h2>'
                                '<button type="button" data-tuning-close>\u5b8c\u6210</button>'
                            ), elem_id="tuning-heading", apply_default_css=False)
                            # Scroll only the settings, leaving the heading and Done button in their
                            # own row. A moving slider cannot slide behind the header or steal its clicks.
                            with gr.Column(min_width=240, elem_id="mode2-settings-body"):
                                # The adjacent gear reveals the six detailed settings in either view.
                                with gr.Column(scale=1, min_width=240, elem_id="mode2-preset-column"):
                                    # Preset radio with a small settings button at its right end (user request 2026-12-15:
                                    # the detailed settings live behind a gear beside the presets, hidden until opened).
                                    with gr.Row(elem_id="mode2-preset-row"):
                                        mode2_preset_radio = gr.Radio(
                                            # The old zh-TW word read as "default" in Taiwan; this names the vision profile.
                                            label="\u8996\u89ba\u6a21\u5f0f (Preset)",
                                            choices=preset_choices,
                                            value=_DEFAULT_PRESET_NAME,
                                            scale=1,
                                        )
                                        # Reserve one touch target beside the presets in both the inline and popup views.
                                        # tuning.js supplies the action name and the expanded state for assistive technology.
                                        gr.Button(
                                            "\u2699", size="sm", scale=0, min_width=48,
                                            elem_id="mode2-settings-toggle",
                                        )
                                # The gear opens six optional settings below the presets, in the same order as the voice controls.
                                # Labels are plain zh-TW without the internal parameter names (Gemini zh-TW review 5.3).
                                # Keep the controls mounted so voice and preset changes also reach a collapsed panel.
                                # The arrow shows the presets first. Only the gear expands these additional controls.
                                with gr.Column(scale=3, min_width=320, elem_id="mode2-tuning"):
                                    # A single vertical form gives every effect and explanation the full column width.
                                    gr.Markdown("**\u600e\u9ebc\u8abf\u6574\uff1f** \u4e00\u6b21\u8abf\u4e00\u9805\uff0c\u6309\u300c\u589e\u5f37\u5f71\u50cf\u300d\uff0c\u518d\u554f\u9577\u8f29\u6709\u6c92\u6709\u66f4\u597d\u8b80\u3002")
                                    mode2_zoom = gr.Slider(
                                        label="\u653e\u5927\u500d\u7387",
                                        info="\u5b57\u592a\u5c0f\u5c31\u8abf\u9ad8\uff0c\u756b\u9762\u6703\u653e\u5927\u4e2d\u592e\u3002\u770b\u4e0d\u5230\u56db\u5468\u6642\uff0c\u8acb\u8abf\u4f4e\u3002",
                                        minimum=1.0,
                                        maximum=4.0,
                                        step=0.25,
                                        value=init_zoom,
                                    )
                                    mode2_clahe = gr.Slider(
                                        label="\u5c0d\u6bd4\u5ea6",
                                        info="\u5b57\u592a\u6de1\u5c31\u8abf\u9ad8\uff0c\u8b93\u6df1\u6dfa\u66f4\u5206\u660e\u3002\u80cc\u666f\u592a\u523a\u773c\u6642\uff0c\u8acb\u8abf\u4f4e\u3002",
                                        minimum=0.5,
                                        maximum=8.0,
                                        step=0.5,
                                        value=init_clahe,
                                    )
                                    mode2_sharpen = gr.Slider(
                                        label="\u5b57\u9ad4\u92b3\u5229\u5316",
                                        info="\u5b57\u908a\u6a21\u7cca\u5c31\u8abf\u9ad8\u3002\u5b57\u65c1\u51fa\u73fe\u767d\u908a\u6642\uff0c\u8acb\u8abf\u4f4e\u3002",
                                        minimum=0.0,
                                        maximum=3.0,
                                        step=0.25,
                                        value=init_sharpen,
                                    )
                                    mode2_display = gr.Dropdown(
                                        label="\u986f\u793a\u6a21\u5f0f",
                                        info="\u770b\u7167\u7247\u9078\u300c\u4e00\u822c\u300d\u3002\u767d\u5e95\u523a\u773c\u53ef\u8a66\u300c\u9ed1\u5e95\u9ec3\u5b57\u300d\uff0c\u756b\u9762\u504f\u9ec3\u53ef\u8a66\u300c\u6e1b\u9ec3\u88dc\u511f\u300d\u3002",
                                        choices=[(_DISPLAY_LABELS[key], key) for key in DISPLAY_MODES],
                                        value=init_display,
                                    )
                                    mode2_denoise = gr.Dropdown(
                                        label="\u53bb\u9664\u96dc\u8a0a",
                                        info="\u6709\u5c0f\u9ed1\u9ede\u53ef\u9078\u300c\u53bb\u9846\u7c92\u96dc\u9ede\u300d\u3002\u60f3\u4fdd\u7559\u7b46\u756b\u5c31\u8a66\u300c\u67d4\u5316\u4e26\u4fdd\u7559\u5b57\u908a\u300d\u3002",
                                        choices=[(_DENOISE_LABELS[key], key) for key in DENOISE_METHODS],
                                        value=init_denoise,
                                    )
                                    mode2_blue_gain = gr.Slider(
                                        # Avoids the zh-TW word for "blue light", which elders link to eye damage.
                                        label="\u6e1b\u9ec3\u88dc\u511f\uff08\u767d\u5167\u969c\u9069\u7528\uff09",
                                        info="\u53ea\u5728\u986f\u793a\u6a21\u5f0f\u9078\u300c\u6e1b\u9ec3\u88dc\u511f\u300d\u6642\u6709\u6548\u3002\u504f\u9ec3\u5c31\u8abf\u9ad8\uff0c\u504f\u85cd\u5c31\u8abf\u4f4e\u3002",
                                        minimum=1.0,
                                        maximum=2.5,
                                        step=0.1,
                                        value=init_blue,
                                    )

                        # The dock stays outside the scrollable settings sheet. Its buttons remain available
                        # while fine-tuning, and all three disappear automatically when switching tabs.
                        with gr.Row(elem_id="read-actions"):
                            mode2_enhance_btn = gr.Button("\u589e\u5f37\u5f71\u50cf", variant="primary")
                            mode2_ocr_btn = gr.Button("\u8fa8\u8b58\u6587\u5b57 (OCR)", variant="secondary", elem_id="read-ocr-button")
                            gr.HTML(
                                html_template=(
                                    '<button type="button" aria-controls="mode2-settings" aria-expanded="false" '
                                    'aria-label="\u5c55\u958b\u5f71\u50cf\u8a2d\u5b9a" title="\u5f71\u50cf\u8a2d\u5b9a">'
                                    '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="m5 15 7-7 7 7"/></svg>'
                                    '</button>'
                                ),
                                js_on_load=(_ASSETS / "tuning.js").read_text(encoding="utf-8"),
                                elem_id="tuning-arrow", min_width=0, scale=0, apply_default_css=False,
                            )

                        # Let the user choose the moment that shows the desired text or object.
                        with gr.Accordion("\u5f9e\u77ed\u5f71\u7247\u64f7\u53d6\u5f71\u50cf", open=False):
                            # min_width (px): the clip and its controls wrap under each other on a narrow window.
                            with gr.Row():
                                clip = gr.Video(label="\u4e0a\u50b3\u77ed\u5f71\u7247", sources=["upload"], height=220,
                                                min_width=280)
                                with gr.Column(min_width=280):
                                    # Plain wording ("this computer", "personal data") as in the Mode 1 privacy notices.
                                    gr.Markdown("\u5f71\u7247\u53ea\u6703\u66ab\u5b58\u5728\u9019\u53f0\u96fb\u8166\u3002\u8acb\u52ff\u4e0a\u50b3\u4eba\u81c9\u6216\u500b\u4eba\u8cc7\u6599\u3002\u9078\u53d6\u6642\u9593\u5f8c\u64f7\u53d6\u4e00\u5f35\u5f71\u50cf\uff0c\u518d\u6309\u300c\u589e\u5f37\u5f71\u50cf\u300d\u3002")
                                    seconds = gr.Slider(
                                        0, VIDEO_MAX_SECONDS, value=0, step=0.1, label="\u64f7\u53d6\u6642\u9593\uff08\u79d2\uff09",
                                    )
                                    grab = gr.Button("\u64f7\u53d6\u5f71\u50cf")

                        # Offer the demo after the user's own photo and video options. DOM
                        # order keeps the same sequence for keyboard and touch navigation.
                        with gr.Row(elem_id="mode2-sample-row"):
                            mode2_sample_btn = gr.Button("\u8f09\u5165\u793a\u7bc4\u85e5\u888b", scale=0, size="lg")

                    # The viewer comes first. Each action navigates to its own result after rendering.
                    with gr.Column(min_width=320, elem_id="mode2-result"):
                        # Keep the downloadable output at full resolution. Browser zoom changes
                        # only its display, independently of the pipeline's crop/zoom setting.
                        with gr.Column(elem_id="mode2-viewer"):
                            # A real focus target exists before inference starts, even on the first request.
                            gr.HTML(html_template='<p role="status" tabindex="-1"></p>',
                                    elem_id="read-progress", apply_default_css=False)
                            mode2_enhanced_image = gr.Image(
                                label="\u589e\u5f37\u5f8c\u5f71\u50cf",
                                type="numpy",
                                image_mode="RGB",
                                interactive=False,
                                elem_id="mode2-enhanced", height=380, buttons=["fullscreen", "download"],
                            )
                            # Accessible controls also support users without a wheel or trackpad.
                            gr.HTML(
                                html_template=(
                                    '<div class="zoom-tools">'
                                    '<button type="button" data-zoom="out" aria-label="\u7e2e\u5c0f">&minus;</button>'
                                    '<output aria-live="polite">100%</output>'
                                    '<button type="button" data-zoom="in" aria-label="\u653e\u5927">+</button>'
                                    '<button type="button" data-zoom="reset">\u91cd\u8a2d</button>'
                                    '<span>\u6309\u4f4f Ctrl + \u6efe\u8f2a\u53ef\u7e2e\u653e\uff0c\u62d6\u66f3\u53ef\u79fb\u52d5\u756b\u9762</span></div>'
                                ),
                                css_template="""
                                    .zoom-tools { display:flex; align-items:center; gap:8px; flex-wrap:wrap }
                                    .zoom-tools button { border:0; border-radius:12px;
                                        min-width:48px; min-height:48px; padding:0 10px;
                                        color:var(--on-solid); background:var(--solid); cursor:pointer }
                                    .zoom-tools button:disabled { opacity:1; color:var(--muted);
                                        background:var(--soft); cursor:default }
                                    .zoom-tools output { min-width:5ch; text-align:center; font-variant-numeric:tabular-nums }
                                    .zoom-tools span { font-size:var(--note); color:var(--body-text-color-subdued) }
                                """,
                                js_on_load=Path(__file__).with_name("viewer.js").read_text(encoding="utf-8"),
                            )

                        # OCR stays a read-only textbox. A successful, user-initiated OCR action
                        # may start the local reader. Voice commands never initiate OCR, and no
                        # recognized text goes to a speech endpoint or becomes cached audio.
                        with gr.Column(min_width=0, elem_id="read-ocr"):
                            mode2_ocr_output = gr.Textbox(
                                label="\u6587\u5b57\u8fa8\u8b58\u7d50\u679c (OCR)",
                                interactive=False,
                                lines=4, placeholder=" ", elem_classes="empty-status", elem_id="read-text",
                            )
                            if voice_controls:
                                gr.HTML(
                                    html_template=(
                                        '<button type="button" aria-pressed="false" aria-controls="read-text" '
                                        'aria-label="\u64ad\u653e\u8fa8\u8b58\u7d50\u679c" title="\u64ad\u653e\u8fa8\u8b58\u7d50\u679c">'
                                        '<svg viewBox="0 0 24 24" aria-hidden="true">'
                                        '<path d="M3 9h4l5-4v14l-5-4H3z"/>'
                                        '<path class="waves" d="M16 9q3 3 0 6M19 6q6 6 0 12"/>'
                                        '<path class="stop" d="M16 9h6v6h-6z"/></svg></button>'
                                        '<p role="status" hidden></p>'
                                    ),
                                    js_on_load=(_ASSETS / "ocr-reader.js").read_text(encoding="utf-8").replace(
                                        '"__NOTICE__"', json.dumps(MEDICATION_DISCLAIMER, ensure_ascii=False)
                                    ),
                                    elem_id="ocr-reader", apply_default_css=False,
                                )
                        # Keep routine status compact and the actual message mounted. This lets the
                        # client reveal missing-image guidance or a failure before moving focus.
                        with gr.Column(min_width=0, elem_id="read-status-panel"):
                            gr.HTML(
                                html_template=(
                                    '<button type="button" aria-controls="read-status" aria-expanded="false">'
                                    '\u72c0\u614b<span aria-hidden="true"></span></button>'
                                ),
                                js_on_load=(
                                    'const button = element.querySelector("button");'
                                    'button.addEventListener("click", () => button.setAttribute("aria-expanded",'
                                    ' String(button.getAttribute("aria-expanded") !== "true")));'
                                ),
                                elem_id="read-status-toggle", apply_default_css=False,
                            )
                            mode2_status = gr.Textbox(
                                label="\u72c0\u614b", show_label=False, interactive=False,
                                lines=1, placeholder=" ", elem_classes="empty-status", elem_id="read-status",
                            )

        # -----------------------------------------------------------------------------------------------
        # Event handler callbacks (all RGB <-> BGR conversions happen strictly at this boundary).
        # -----------------------------------------------------------------------------------------------

        def _on_ask_mode1(
            question: str,
            audio_filepath: str | None,
        ) -> tuple[str, np.ndarray | None, Mode1Answer, str]:
            """Handle Mode 1 text/audio search and convert the boxed BGR result to RGB for Gradio."""
            # Guard None textbox values defensively.
            clean_question: str = "" if question is None else str(question)
            answer: Mode1Answer = active_controller.ask_mode1(clean_question, audio_path=audio_filepath)
            # Convert BGR annotated frame to RGB for gr.Image display when a sighting was found.
            rgb_annotated: np.ndarray | None = (
                bgr_to_rgb(answer.annotated_bgr) if answer.annotated_bgr is not None else None
            )
            return (answer.display_text, rgb_annotated, answer, "")

        def _recognize_question(audio_filepath: str, *, magnifier: bool = False) -> tuple[str, str]:
            """Return speech and a short recovery hint without logging a file path or transcript."""
            try:
                transcribe = transcribe_command if magnifier else active_controller.backend.transcribe_audio
                words = transcribe(audio_filepath).text.strip()
            except (OSError, ImportError, RuntimeError, ValueError) as exc:
                _LOGGER.warning("Voice transcription failed (%s)", type(exc).__name__)
                return "", "\u8a9e\u97f3\u8fa8\u8b58\u5931\u6557\uff0c\u8acb\u518d\u8a66\u4e00\u6b21\u6216\u8f38\u5165\u7269\u54c1\u540d\u7a31\u3002"
            return words, "" if words else "\u6c92\u6709\u8fa8\u8b58\u5230\u8a9e\u97f3\uff0c\u8acb\u91cd\u65b0\u9304\u97f3\u3002"

        def _on_voice_input(audio_filepath: str | None) -> tuple:
            """Transcribe a finished recording or opted-in upload once, without running a lookup."""
            if not audio_filepath:
                return gr.skip(), gr.skip(), "", ""
            words, error = _recognize_question(audio_filepath)
            # Clear the audio component to restore the one-tap recorder. Keep prior text on failure.
            return (words or gr.skip(), None, words, error)

        def _on_voice_ask(question: str, audio_filepath: str | None, prepared: str = "") -> tuple:
            """Make one spoken lookup and keep textual results available if synthesis fails.

            Returns the four text-query outputs (answer, RGB image, answer state, handoff status) followed by
            the three voice outputs (transcript, ``(rate, int16 samples)`` audio or None, voice status).
            Failures are logged by exception class only: no transcript, room name or file path (PR #3 review).
            """
            # Browser recordings have already been transcribed. Never substitute stale text after an edit.
            spoken = prepared if prepared and question == prepared else ""
            # Direct API clients may still submit an audio file with an empty text field.
            if not (question or "").strip() and audio_filepath:
                spoken, error = _recognize_question(audio_filepath)
                if error:
                    return "", None, None, "", "", None, error

            # Stage 2: lookup. Same result state as text queries so the boxed image still opens in Mode 2.
            response = _on_ask_mode1(spoken or question, None)
            # Stage 3: speak only the summary. The original dated description stays on screen.
            # Do not derive speech from visible text, OCR, medicine instructions or optional visual detail.
            try:
                audio = synthesize_audio(response[2].spoken_text)
            except (OSError, RuntimeError, ValueError, wave.Error, EOFError) as exc:
                _LOGGER.warning("Voice answer synthesis failed (%s)", type(exc).__name__)
                # "Cannot play the spoken answer, check the local speech engine."
                return (*response, spoken, None, "\u7121\u6cd5\u64ad\u653e\u8a9e\u97f3\uff0c\u8acb\u6aa2\u67e5\u672c\u6a5f\u8a9e\u97f3\u5f15\u64ce\u3002")
            return (*response, spoken, audio, "")

        def _on_quick_pick(item_name: str | None) -> tuple:
            """Ask for the item picked in the quick-search list, exactly as the old quick buttons did.

            Return the same search outputs as the typed path. Replace the prior recording's answer
            with the new result and clear the selection so the same item can be picked again.
            """
            if not item_name:
                # Nothing picked (selection cleared): leave every output as it is.
                return tuple(gr.skip() for _ in range(6 + len(voice_outputs)))
            if item_name not in quick_items.allowed:
                # Only labels the search understands can be asked; anything else is a tampered request.
                raise gr.Error("\u8acb\u5f9e\u6e05\u55ae\u4e2d\u9078\u64c7\u7269\u54c1\u3002")
            return (item_name, *query_handler(item_name, None), gr.update(value=None))

        def _quick_view(items: tuple[str, ...] | list[str]) -> tuple:
            """Return (state list, quick-search list update, editor value) for a quick-search list."""
            # The list offers exactly the saved items, in order, with nothing selected.
            return (list(items), gr.update(choices=list(items), value=None), gr.update(value=list(items)))

        def _on_quick_save(selected: list[str] | None, current: list[str] | None) -> tuple:
            """Validate and store the edited list (file for the local backend, session state in the demo).

            Returns ``_quick_view`` outputs plus a zh-TW status line. A rejected list keeps the current
            buttons and editor value unchanged and explains why.
            """
            try:
                accepted = quick_items.save(list(selected or []))
            except QuickItemsError as exc:
                # Keep everything as it was; only the status line changes.
                return (current, gr.update(), gr.update(),
                        _QUICK_ERROR_TEXT.get(exc.reason, _QUICK_ERROR_TEXT["type"]))
            except OSError as exc:
                # Disk problems are logged by class only (no path) and the session keeps its old list.
                _LOGGER.warning("Saving the quick-search list failed (%s)", type(exc).__name__)
                return (current, gr.update(), gr.update(),
                        "\u7121\u6cd5\u5132\u5b58\u8a2d\u5b9a\uff0c\u8acb\u7a0d\u5f8c\u518d\u8a66\u3002")
            # Confirmation naming where the list is kept.
            done: str = (
                f"\u5df2\u5132\u5b58\u5feb\u901f\u67e5\u8a62\uff08{len(accepted)} \u9805\uff09\u3002"
                if quick_items.persistent else
                f"\u5df2\u66f4\u65b0\u5feb\u901f\u67e5\u8a62\uff08{len(accepted)} \u9805\uff09\uff0c"
                "\u53ea\u5728\u9019\u6b21\u958b\u555f\u7684\u7db2\u9801\u6709\u6548\u3002"
            )
            return (*_quick_view(accepted), done)

        def _on_quick_reset(current: list[str] | None) -> tuple:
            """Restore the default list (and delete the saved file for the local backend)."""
            try:
                defaults = quick_items.reset()
            except OSError as exc:
                _LOGGER.warning("Resetting the quick-search list failed (%s)", type(exc).__name__)
                return (current, gr.update(), gr.update(),
                        "\u7121\u6cd5\u5132\u5b58\u8a2d\u5b9a\uff0c\u8acb\u7a0d\u5f8c\u518d\u8a66\u3002")
            return (*_quick_view(defaults), "\u5df2\u6062\u5fa9\u9810\u8a2d\u7684\u5feb\u901f\u67e5\u8a62\u3002")

        def _on_quick_page_load() -> tuple:
            """Re-read the saved list on each page load so a reload shows the latest saved list."""
            return _quick_view(quick_items.load())

        def _on_handoff(
            answer: Mode1Answer | None,
            preset_name: str,
            zoom: float,
            clahe_clip: float,
            sharpen_amount: float,
            display: str,
            denoise: str,
            blue_gain: float,
        ) -> tuple[object, np.ndarray | None, np.ndarray | None, str, str, str]:
            """Handle Mode 1 -> Mode 2 zoom-in handoff and switch active tab to 'mode2'."""
            # Prompt the user cleanly when no Mode 1 sighting is available yet.
            if answer is None or answer.sighting is None or answer.source_bgr is None:
                notice: str = "\u8acb\u5148\u5728\u6a21\u5f0f\u4e00\u67e5\u8a62\u4e26\u627e\u5230\u7269\u54c1\uff0c\u518d\u6309\u300c\u653e\u5927\u770b\u300d\u3002"
                return (gr.update(), None, None, "", notice, notice)

            # Run controller ROI handoff on BGR arrays and convert outputs back to RGB for Gradio.
            try:
                handoff = active_controller.handoff_to_mode2(
                    answer,
                    preset_name,
                    zoom=float(zoom),
                    clahe_clip=float(clahe_clip),
                    sharpen_amount=float(sharpen_amount),
                    display=display,
                    denoise=denoise,
                    blue_gain=float(blue_gain),
                )
            except (KeyError, TypeError, ValueError) as exc:
                # The message may reveal a local path. A class and the operation identify the failure.
                _LOGGER.warning("Mode 1 -> Mode 2 handoff failed (%s)", type(exc).__name__)
                err_msg: str = "\u7121\u6cd5\u8f49\u5165\u667a\u6167\u653e\u5927\u93e1\uff0c\u8acb\u91cd\u65b0\u67e5\u8a62\u5f8c\u518d\u8a66\u3002"
                return (gr.update(), None, None, "", err_msg, err_msg)

            cropped_rgb: np.ndarray = bgr_to_rgb(handoff.cropped_bgr)
            enhanced_rgb: np.ndarray = bgr_to_rgb(handoff.enhanced_bgr)
            # Item name followed by the preset label in full-width parentheses.
            ok_msg: str = (
                f"\u5df2\u8f49\u5165\u6a21\u5f0f\u4e8c\uff1a{handoff.sighting.detection.label}"
                f"\uff08{_PRESET_LABELS.get(handoff.preset.name, handoff.preset.name)}\uff09"
            )
            return (gr.update(selected="mode2"), cropped_rgb, enhanced_rgb, "", ok_msg, ok_msg)

        def _on_load_sample() -> tuple[np.ndarray, None, str, str]:
            """Load the offline sample image into Mode 2 and clear stale outputs/OCR (A-012)."""
            sample_bgr: np.ndarray = active_controller.load_sample_mode2_image()
            return (
                bgr_to_rgb(sample_bgr),
                None,
                "",
                "\u5df2\u8f09\u5165\u793a\u7bc4\u85e5\u888b\u5f71\u50cf\u3002",
            )

        def grab_video_frame(path: str | None, time_seconds: float) -> tuple:
            """Replace the source and invalidate the previous enhancement and OCR together."""
            if not path:
                raise gr.Error("\u8acb\u5148\u4e0a\u50b3\u5f71\u7247\u3002")
            try:
                frame = extract_frame(path, time_seconds)
            except (OSError, ValueError, cv2.error) as exc:
                # Never display local cache paths or native error messages in the UI.
                raise gr.Error("\u7121\u6cd5\u64f7\u53d6\u5f71\u50cf\uff0c\u8acb\u9078\u64c7\u8f03\u65e9\u7684\u6642\u9593\u6216\u5176\u4ed6\u5f71\u7247\u3002") from exc
            return bgr_to_rgb(frame), None, "", "\u5df2\u64f7\u53d6\u5f71\u50cf\uff0c\u8acb\u6309\u300c\u589e\u5f37\u5f71\u50cf\u300d\u3002"

        def _on_source_image_reset(_image: np.ndarray | None) -> tuple[None, str, str]:
            """Clear stale enhanced preview, OCR read-out, and status when user replaces/clears source (A-012)."""
            return (None, "", "")

        def _on_preset_change(preset_name: str) -> tuple[float, float, float, str, str, float]:
            """Synchronize the 6 Mode 2 tuning controls when the base preset radio changes."""
            return _preset_control_values(preset_name)

        def _run_mode2(
            image_rgb: np.ndarray | None,
            preset_name: str,
            zoom: float,
            clahe_clip: float,
            sharpen_amount: float,
            display: str,
            denoise: str,
            blue_gain: float,
            *,
            run_ocr: bool,
        ) -> tuple[np.ndarray | None, str, str]:
            """Shared Mode 2 enhance / OCR callback converting RGB <-> BGR at the Gradio boundary."""
            # Guard empty source image with a polite zh-TW prompt.
            if image_rgb is None:
                return (
                    None,
                    "",
                    "\u8acb\u5148\u4e0a\u50b3\u5f71\u50cf\u6216\u8f09\u5165\u793a\u7bc4\u85e5\u888b\u3002",
                )
            try:
                # Convert Gradio RGB input to controller BGR input, enhance, and convert back to RGB.
                image_bgr: np.ndarray = rgb_to_bgr(image_rgb)
                result = active_controller.enhance_mode2(
                    image_bgr,
                    preset_name,
                    zoom=float(zoom),
                    clahe_clip=float(clahe_clip),
                    sharpen_amount=float(sharpen_amount),
                    display=display,
                    denoise=denoise,
                    blue_gain=float(blue_gain),
                    run_ocr=run_ocr,
                )
                enhanced_rgb: np.ndarray = bgr_to_rgb(result.enhanced_bgr)
                ocr_display: str = result.ocr_text if result.ocr_text is not None else ""
                # Preserve names supplied by callers for presets outside the built-in list.
                label = _PRESET_LABELS.get(result.preset.name, result.preset.name)
                # Name the action that finished: text reading (OCR) or enhancement only.
                status_text: str = (
                    f"\u5df2\u5b8c\u6210\u6587\u5b57\u8fa8\u8b58\uff08{label}\uff09\u3002" if run_ocr else f"\u5df2\u5b8c\u6210\u5f71\u50cf\u589e\u5f37\uff08{label}\uff09\u3002"
                )
                return (enhanced_rgb, ocr_display, status_text)
            except (KeyError, TypeError, ValueError, RuntimeError, OSError, ImportError) as exc:
                # Native OCR loader failures may contain local paths. Never log OCR text or those paths.
                _LOGGER.warning("Mode 2 enhancement failed (%s)", type(exc).__name__)
                return (None, "", "\u5f71\u50cf\u8655\u7406\u5931\u6557\uff0c\u8acb\u78ba\u8a8d\u5f71\u50cf\u6216\u8a2d\u5b9a\u5f8c\u518d\u8a66\u3002")

        def _on_enhance_mode2(
            image_rgb: np.ndarray | None,
            preset_name: str,
            zoom: float,
            clahe_clip: float,
            sharpen_amount: float,
            display: str,
            denoise: str,
            blue_gain: float,
        ) -> tuple[np.ndarray | None, str, str]:
            """Enhance the Mode 2 source image without invoking OCR."""
            return _run_mode2(
                image_rgb,
                preset_name,
                zoom,
                clahe_clip,
                sharpen_amount,
                display,
                denoise,
                blue_gain,
                run_ocr=False,
            )

        def _on_ocr_mode2(
            image_rgb: np.ndarray | None,
            preset_name: str,
            zoom: float,
            clahe_clip: float,
            sharpen_amount: float,
            display: str,
            denoise: str,
            blue_gain: float,
        ) -> tuple[np.ndarray | None, str, str]:
            """Enhance the Mode 2 source image and run disclaimer-formatted OCR."""
            return _run_mode2(
                image_rgb,
                preset_name,
                zoom,
                clahe_clip,
                sharpen_amount,
                display,
                denoise,
                blue_gain,
                run_ocr=True,
            )

        # -----------------------------------------------------------------------------------------------
        # Wire Gradio component events.
        # -----------------------------------------------------------------------------------------------

        query_handler = _on_voice_ask if voice_outputs else _on_ask_mode1
        query_outputs = [mode1_answer_box, mode1_image, last_answer_state, mode1_handoff_status, *voice_outputs]
        query_inputs = [mode1_question, mode1_audio]

        def bind_recorder(audio, handler, outputs, region: str) -> None:
            """Transcribe only user input and restore the same button on success or failure."""
            recognition = audio.input(
                fn=handler, inputs=[audio], outputs=outputs,
                js="""(file) => {
                    if (file) document.querySelector("#REGION").dispatchEvent(new Event("speech-start"));
                    return [file];
                }""".replace("REGION", region), trigger_mode="once", show_progress="hidden", api_visibility="private",
            )
            # An empty input or failed request cannot reopen the previous command for confirmation.
            # The transcript stays inside the page. Only the magnifier needs it to open a review dialog.
            review = region == "read-voice"
            recognition.success(
                fn=None, inputs=[outputs[0]] if review else [], js="""(words) => {
                    document.querySelector("#REGION").dispatchEvent(new CustomEvent("speech-end", {detail: words}));
                    return [];
                }""".replace("REGION", region), show_progress="hidden", api_visibility="private",
            )
            recognition.failure(
                fn=None, js="""() => {
                    document.querySelector("#REGION").dispatchEvent(new Event("speech-end"));
                    return [];
                }""".replace("REGION", region), show_progress="hidden", api_visibility="private",
            )

        if voice_outputs and audio_enabled:
            # Listen to user input, not programmatic clears. Keep late ASR responses from overwriting edits
            # by disabling the search form only while a recording is being processed.
            query_inputs.append(prepared_speech)
            bind_recorder(mode1_audio, _on_voice_input,
                          [mode1_question, mode1_audio, prepared_speech, speech_hint], "find-hero")
        # All trigger types use the same fold and result behavior. The JS returns the original
        # values unchanged. The completion event runs on error too, so the pending notice clears.
        start_query = """(...args) => {
            document.querySelector("#find-hero").dispatchEvent(new Event("find-start"));
            return args;
        }"""
        finish_query = """() => {
            requestAnimationFrame(() => document.querySelector("#find-hero").dispatchEvent(new Event("find-finish")));
            return [];
        }"""
        for submit in (mode1_ask_btn.click, mode1_question.submit):
            submit(
                fn=query_handler, inputs=query_inputs, outputs=query_outputs,
                js=start_query, trigger_mode="once", show_progress="hidden",
            ).then(fn=None, js=finish_query, api_visibility="private", show_progress="hidden")
        # Gradio sends an empty input when the quick list loses focus, but its select event
        # misses keyboard choices. Use input and guard both hooks. A dismissal must neither
        # fold the form nor finish a separate search that just started from the submit button.
        start_pick = """(...args) => {
            if (!args[0]) return args;
            const card = document.querySelector("#find-hero");
            // A pointer selection can also emit an input on blur before the request finishes.
            if (card.dataset.quickPending) return args;
            card.dataset.quickPending = "yes";
            card.dispatchEvent(new Event("find-start"));
            return args;
        }"""
        finish_pick = """() => {
            const card = document.querySelector("#find-hero");
            if (!card.dataset.quickPending) return [];
            delete card.dataset.quickPending;
            requestAnimationFrame(() => card.dispatchEvent(new Event("find-finish")));
            return [];
        }"""
        pick_outputs = [mode1_question, *query_outputs, quick_pick]
        for select, source in [(quick_pick.input, quick_pick), *((button.click, state) for button, state in examples)]:
            # Demo example buttons pass a server-side State, so only the dropdown can test its value here.
            is_picker = source is quick_pick
            select(
                fn=_on_quick_pick, inputs=[source], outputs=pick_outputs, api_visibility="private",
                js=start_pick if is_picker else start_query, trigger_mode="once", show_progress="hidden",
            ).then(fn=None, js=finish_pick if is_picker else finish_query, api_visibility="private", show_progress="hidden")

        # Outputs shared by the editor actions: state, the quick-search list, the editor value.
        quick_view_outputs = [quick_items_state, quick_pick, quick_editor]
        quick_save_btn.click(
            fn=_on_quick_save, inputs=[quick_editor, quick_items_state],
            outputs=[*quick_view_outputs, quick_status], api_visibility="private",
        )
        quick_reset_btn.click(
            fn=_on_quick_reset, inputs=[quick_items_state],
            outputs=[*quick_view_outputs, quick_status], api_visibility="private",
        )
        if quick_items.persistent:
            # Saved lists may change after the page was built (another tab saved): refresh per page load.
            demo.load(_on_quick_page_load, inputs=[], outputs=quick_view_outputs, api_visibility="private")

        handoff_btn.click(
            fn=_on_handoff,
            inputs=[
                last_answer_state,
                mode2_preset_radio,
                mode2_zoom,
                mode2_clahe,
                mode2_sharpen,
                mode2_display,
                mode2_denoise,
                mode2_blue_gain,
            ],
            outputs=[
                tabs,
                mode2_source_image,
                mode2_enhanced_image,
                mode2_ocr_output,
                mode1_handoff_status,
                mode2_status,
            ],
        )

        mode2_sample_btn.click(
            fn=_on_load_sample,
            inputs=[],
            outputs=[mode2_source_image, mode2_enhanced_image, mode2_ocr_output, mode2_status],
        )
        # Use the same four outputs as the sample button, leaving tuning controls unchanged.
        grab.click(
            grab_video_frame, inputs=[clip, seconds],
            outputs=[mode2_source_image, mode2_enhanced_image, mode2_ocr_output, mode2_status],
            concurrency_limit=1, trigger_mode="once",
        )
        # Clear stale enhanced/OCR outputs on interactive upload, input, or clear without wiping handoff.
        for _source_event in (
            mode2_source_image.input,
            mode2_source_image.upload,
            mode2_source_image.clear,
        ):
            _source_event(
                fn=_on_source_image_reset,
                inputs=[mode2_source_image],
                outputs=[mode2_enhanced_image, mode2_ocr_output, mode2_status],
            )
        # Browser navigation waits for the rendered image load in header.js.
        # A server-side change handler would clear a completed Mode 1 handoff.
        # Opening the inline gear or floating panel is local to the page (assets/tuning.js).
        # Only manual selections need a reset. Voice preset commands return all six values together.
        mode2_preset_radio.input(
            fn=_on_preset_change,
            inputs=[mode2_preset_radio],
            outputs=[
                mode2_zoom,
                mode2_clahe,
                mode2_sharpen,
                mode2_display,
                mode2_denoise,
                mode2_blue_gain,
            ],
        )

        mode2_inputs = [
            mode2_source_image,
            mode2_preset_radio,
            mode2_zoom,
            mode2_clahe,
            mode2_sharpen,
            mode2_display,
            mode2_denoise,
            mode2_blue_gain,
        ]
        if voice_controls:
            from dataclasses import replace  # Preserve the base preset key and the current slider overrides.

            from findsee.voice.mode2_commands import HELP, apply_command, parse_command

            def _on_command_input(path: str | None) -> tuple:
                """Stage an editable command and clear any previous confirmation. Never execute or speak here."""
                if not path:
                    return gr.skip(), gr.skip(), gr.skip(), gr.skip()
                words, error = _recognize_question(path, magnifier=True)
                return words, None, error, None

            bind_recorder(command_audio, _on_command_input,
                          [command_text, command_audio, command_status, command_reply], "read-voice")

            def _on_magnifier_command(text, source, preset, zoom, contrast, sharpen, display, denoise, gain):
                """Apply one command and speak only allowlisted feedback. Never read OCR or medicine text aloud.

                The output dictionary leaves unrelated controls untouched. No OCR textbox, result status or
                transcript is a speech input, and enhancement always uses the no-OCR callback.
                """
                updates = {}  # Gradio skips outputs absent from this mapping, including unrelated image state.
                # Only the allowlisted operation can determine the spoken response. Raw text is never echoed.
                command = parse_command(text) if text else None
                reply = HELP
                if command is not None:
                    if command.action == "sample":
                        # Clear any previous OCR and preview exactly as the manual sample button does.
                        image, _, _, status = _on_load_sample()
                        updates.update({mode2_source_image: image, mode2_enhanced_image: None,
                                        mode2_ocr_output: "", mode2_status: status})
                        reply = "\u5df2\u8f09\u5165\u793a\u7bc4\u5f71\u50cf\u3002"
                    elif command.action == "enhance":
                        # Discard even an unexpected OCR payload. Never pass image-derived strings to TTS.
                        image, _, status = _on_enhance_mode2(
                            source, preset, zoom, contrast, sharpen, display, denoise, gain,
                        )
                        updates.update({mode2_enhanced_image: image, mode2_ocr_output: "", mode2_status: status})
                        if source is None:
                            reply = "\u8acb\u5148\u4e0a\u50b3\u5f71\u50cf\u6216\u8f09\u5165\u793a\u7bc4\u5f71\u50cf\u3002"
                        else:
                            reply = "\u5df2\u589e\u5f37\u5f71\u50cf\u3002" if image is not None else "\u5f71\u50cf\u8655\u7406\u5931\u6557\uff0c\u8acb\u518d\u8a66\u4e00\u6b21\u3002"
                    else:
                        # Read current values on every click, including manual edits since the last command.
                        current = replace(get_preset(preset), zoom=zoom, clahe_clip=contrast, sharpen_amount=sharpen,
                                          display=display, denoise=denoise, blue_gain=gain)
                        changed, reply = apply_command(command, current)
                        # Only change the affected widgets. A preset reset can change all seven of them.
                        for widget, field in zip(mode2_inputs[1:], (
                            "name", "zoom", "clahe_clip", "sharpen_amount", "display", "denoise", "blue_gain",
                        ), strict=True):
                            if getattr(current, field) != getattr(changed, field):
                                updates[widget] = getattr(changed, field)
                try:
                    updates[command_reply] = synthesize_audio(reply)  # Fixed phrases and bounded values only.
                except (OSError, RuntimeError, ValueError, wave.Error, EOFError) as exc:
                    _LOGGER.warning("Magnifier synthesis failed (%s)", type(exc).__name__)
                    updates[command_reply] = None  # Never replay stale feedback on a synthesis failure.
                    reply += "\u7121\u6cd5\u64ad\u653e\u8a9e\u97f3\u3002"
                updates[command_status] = reply
                return updates

            # Only an explicit confirmation executes a command. Editing text or committing an IME
            # suggestion with Enter cannot trigger an operation. Close the review before running it.
            command_button.click(
                fn=_on_magnifier_command, inputs=[command_text, *mode2_inputs],
                outputs=[command_status, command_reply, *mode2_inputs,
                         mode2_enhanced_image, mode2_ocr_output, mode2_status],
                js="""(...values) => {
                    document.querySelector("#command-review")?.close();
                    return values;
                }""",
                api_visibility="private", trigger_mode="once", show_progress="minimal",
            )

        # Move to the pending result immediately. Finish at the viewer, OCR text or status, preserving
        # the server output order. Nothing in these client callbacks forwards OCR or medicine text.
        begin = (_ASSETS / "start-result.js").read_text(encoding="utf-8")
        finish = (_ASSETS / "show-result.js").read_text(encoding="utf-8")
        for button, task, handler in ((mode2_enhance_btn, "image", _on_enhance_mode2),
                                      (mode2_ocr_btn, "ocr", _on_ocr_mode2)):
            request = button.click(
                fn=handler, inputs=mode2_inputs,
                outputs=[mode2_enhanced_image, mode2_ocr_output, mode2_status],
                js=begin.replace("__TASK__", task), trigger_mode="once", show_progress="hidden",
            )
            request.success(fn=None, js=finish, api_visibility="private", show_progress="hidden")
            # A transport failure can leave a previous OCR result on screen. Restore
            # the buttons and cancel speech without treating that text as a new success.
            request.failure(fn=None, api_visibility="private", show_progress="hidden", js="""() => {
                delete document.querySelector("#mode2-result").dataset.pending;
                document.querySelector("#read-actions").inert = false;
                document.dispatchEvent(new Event("findsee-stop-reading"));
                return [];
            }""")

    return demo


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for ``findsee.app``.

    Returns:
        Configured ``argparse.ArgumentParser`` supporting ``--host``, ``--port``, ``--share``,
        ``--mode1``, ``--device``, ``--voice`` and ``--no-launch``.
    """
    parser = argparse.ArgumentParser(
        prog="findsee.app",
        description="Launch the unified FindSee Mode 1 + Mode 2 Gradio web interface.",
    )
    # Bind host address (loopback by default for privacy and safety).
    parser.add_argument(
        "--host",
        type=str,
        default=_DEFAULT_HOST,
        help=f"Server bind host (default: {_DEFAULT_HOST}).",
    )
    # TCP port number in [1, 65535].
    parser.add_argument(
        "--port",
        type=int,
        default=_DEFAULT_PORT,
        help=f"Server TCP port in 1..65535 (default: {_DEFAULT_PORT}).",
    )
    # Temporary team demo default (user decision 2026-12-13). Direct builders stay offline.
    parser.add_argument("--mode1", choices=("demo", "local"), default="local",
                        help="Local photo/video detection (default) or offline examples without weights (demo)")
    # Each local engine checks its own CUDA runtime. CPU is still available as an explicit override.
    parser.add_argument("--device", choices=("cpu", "auto", "cuda"), default="auto",
                        help="Local detector: prefer CUDA with CPU fallback (default), force cpu, or require cuda. "
                             "Both GPU options let speech and OCR choose their own supported device.")
    # Medium is an opt-in CPU tradeoff. The demo backend never loads either model.
    parser.add_argument("--mode1-model", choices=("small", "medium"), default="small",
                        help="YOLO-World size for local Mode 1 (default: small)")
    # An omitted ranking follows the CLIP switch. Explicit conflicts remain errors.
    parser.add_argument("--mode1-ranking", choices=("standard", "fused"),
                        help="Temporary demo default: fused with CLIP, standard with --mode1-rescue off")
    parser.add_argument("--mode1-rescue", choices=("on", "off"), default="on",
                        help="Use CLIP for Mode 1 ranking or rescue (on, default) or use YOLO alone (off)")
    # Prompt ensemble for fused ranking. Omitted: synonyms with fused, single with standard ranking (user
    # decision 2026-12-13, E0 only: better upright web AP50, worse on rotated copies; B-01 photos to confirm).
    parser.add_argument("--mode1-prompts", choices=("single", "synonyms"),
                        help="Fused ranking prompts: averaged synonyms (default with fused) or one per item (single)")
    # Voice is on by default (user request 2026-12-15) wherever it can run: three states, None = auto (on when
    # Mode 1 is local, the host is loopback and faster-whisper plus its model are present; otherwise off with the
    # reason printed), True = --voice (forced; a missing piece is an error), False = --no-voice (off).
    parser.add_argument("--voice", action=argparse.BooleanOptionalAction, default=None,
                        help="Local Mandarin speech input and spoken answers (default: on when available; "
                             "--voice requires it, --no-voice turns it off)")
    # Optional Gradio public share tunnel (off by default).
    parser.add_argument(
        "--share",
        action="store_true",
        default=False,
        help="Enable Gradio public share link (default: False).",
    )
    # Smoke-test flag: build Blocks app and exit 0 without starting the HTTP server.
    parser.add_argument(
        "--no-launch",
        action="store_true",
        default=False,
        help="Build the Gradio app and exit 0 without launching the HTTP server.",
    )
    return parser


def main(argv: list[str] | None = None, *, controller: AppController | None = None) -> int:
    """Parse CLI arguments, construct the FindSee Gradio app, and optionally launch the server.

    Args:
        argv: optional CLI argument list (excluding program name); defaults to ``sys.argv[1:]``.
        controller: optional ``AppController`` override (refuses ``--share`` unless ``is_stub``).

    Returns:
        Exit code ``0`` on success; invalid port or disallowed ``--share`` exits via ``parser.error``.
    """
    # Parse CLI arguments and validate TCP port range strictly.
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.port < 1 or args.port > 65535:
        parser.error(f"--port must be in 1..65535; got {args.port}")

    # Reject unsafe combinations before loading weights or opening the local database.
    requested = args.mode1 if controller is None else "injected"
    # Requested voice state: "on" (--voice), "off" (--no-voice) or "auto" (omitted, the default).
    voice_mode = "auto" if args.voice is None else ("on" if args.voice else "off")
    # Never silently ignore an explicit voice request or expose recordings through a public interface.
    if voice_mode == "on" and (requested != "local" or args.host not in _LOOPBACK_HOSTS):
        parser.error("--voice requires --mode1 local and a loopback host")
    # Keep the CLI summary visible without enabling INFO noise from Gradio or model libraries.
    logging.basicConfig(format="%(message)s")  # Respect any handlers already configured by the caller.
    _LOGGER.setLevel(logging.INFO)
    # Only local construction knows the detector settings. Demo and injected backends supply their own.
    detector_summary = ""
    reason = "offline demo" if requested == "demo" and voice_mode == "auto" else None
    use_voice = False  # A local voice backend is selected only after the availability checks below.
    if requested == "local":
        if args.mode1_ranking == "fused" and args.mode1_rescue == "off":
            parser.error("--mode1-ranking fused requires --mode1-rescue on")
        # Local web app only, user decision 2026-12-13 pending team development photos.
        ranking = args.mode1_ranking or ("fused" if args.mode1_rescue == "on" else "standard")
        if args.mode1_prompts == "synonyms" and ranking != "fused":
            parser.error("--mode1-prompts synonyms requires fused ranking")
        # Effective prompt set: an omitted option follows the ranking, like --mode1-ranking follows CLIP.
        prompts = args.mode1_prompts or ("synonyms" if ranking == "fused" else "single")
        if args.share:
            parser.error("--share is disabled for non-stub backends (DATA_POLICY.md)")
        from findsee.accelerator import enable_local_cuda
        from findsee.mode1.detect import CudaUnavailableError, Detector
        from findsee.mode1.memory import MemoryStore

        if argv is None:  # Only CLI entry points may alter the importing process's package search path.
            enable_local_cuda(args.device)

        # Preflight both weights before opening the store. Never substitute demo answers on failure.
        # Missing weights are downloaded once on the first start (SHA-256 verified, findsee.mode1.weights;
        # user decision 2026-12-12); an offline or failed download still stops here with the hint below.
        try:
            # rescue=True builds the CLIP rescue after the weights are in place (bool keeps tests model-free).
            detector = Detector(download_weights=True, rescue=args.mode1_rescue == "on",
                                medium=args.mode1_model == "medium", fused=ranking == "fused",
                                synonyms=prompts == "synonyms", device=args.device)
        except CudaUnavailableError as exc:
            # The CUDA preflight reports an actionable, path-free diagnostic before loading weights.
            parser.error(str(exc))
        except (FileNotFoundError, ImportError) as exc:
            # Mention only the expected public model names, never a path from an exception message.
            from findsee.mode1.weights import MEDIUM_WORLD, WEIGHT_FILES

            model = MEDIUM_WORLD if args.mode1_model == "medium" else WEIGHT_FILES[0]
            parser.error(f"Mode 1 requested=local effective=unavailable: {type(exc).__name__}. "
                         f"Check {model.relative} and {WEIGHT_FILES[1].relative}. "
                         "Run python scripts/fetch_mode1_weights.py --check. "
                         "Use --mode1 demo to run without weights.")
        # Record resolved options together so defaults and overrides describe the same detector.
        detector_summary = (f" | YOLO-World={args.mode1_model} ranking={ranking}"
                            f" prompts={prompts} CLIP-rescue={args.mode1_rescue}")
        if args.device != "cpu":
            detector_summary += f" device={args.device}->{detector.device}"
            if detector.device_reason:
                detector_summary += f" ({detector.device_reason})"
        # A working torch GPU does not imply GPU support in Paddle or CTranslate2.
        auxiliary_device = "cpu" if args.device == "cpu" else "auto"
        if voice_mode != "off":
            # Why voice cannot run here (ASCII, for the console), or None when it can.
            reason = None if args.host in _LOOPBACK_HOSTS else "host is not loopback"
            reason = reason or _voice_unavailable_reason()
            if reason and voice_mode == "on":
                parser.error(f"Voice requested=on effective=unavailable: {reason}")
            use_voice = reason is None
        if use_voice:
            from findsee.voice.backend import VoiceBackend  # Optional engines load on first use.

            backend = VoiceBackend(MemoryStore(), detector=detector, device=auxiliary_device)
        else:
            backend = LocalBackend(MemoryStore(), detector=detector)
        controller = AppController(backend=backend, ocr_device=auxiliary_device)

    # Refuse public --share tunnel upfront if caller passed a non-stub controller (A-014).
    if controller is not None and args.share and not controller.is_stub:
        parser.error("--share is disabled for non-stub backends (DATA_POLICY.md)")

    def build_checked_app() -> gr.Blocks:
        """Apply the share gate to the controller actually attached by the builder."""
        demo = build_app() if controller is None else build_app(
            controller=controller, camera_preview=args.host in _LOOPBACK_HOSTS and not args.share,
        )
        attached = getattr(demo, "_findsee_controller", None)
        if args.share and isinstance(attached, AppController) and not attached.is_stub:
            parser.error("--share is disabled for non-stub backends (DATA_POLICY.md)")
        # Report the backend actually mounted, including the separate Mode 1 CLI injection.
        effective = requested  # A custom builder may omit the controller metadata.
        voice_enabled = use_voice  # Injected controllers bypass local voice selection.
        if isinstance(attached, AppController):
            effective = "local" if isinstance(attached.backend, LocalBackend) else (
                "demo" if attached.is_stub else "custom"
            )
            if requested == "injected":
                # Match the UI's speech capabilities without importing optional engines.
                voice_enabled = not attached.is_stub and all(
                    callable(getattr(attached.backend, method, None))
                    for method in ("transcribe_command", "synthesize_audio")
                )
        # One record per successful build. Include a reason only when auto voice was unavailable.
        _LOGGER.info("Mode 1 requested=%s effective=%s%s | Voice requested=%s effective=%s%s",
                     requested, effective, detector_summary, voice_mode, "on" if voice_enabled else "off",
                     f" ({reason})" if reason else "")
        return demo

    # Headless construction needs neither a cache directory nor a process environment change.
    if args.no_launch:
        build_checked_app()
        return 0

    # Gradio components capture their cache at construction. The file route must see
    # that same directory when it checks whether an output image can be served.
    runtime_dir = get_runtime_data_dir().resolve()
    runtime_dir.mkdir(parents=True, exist_ok=True)
    prior_gradio_tmp = os.environ.get("GRADIO_TEMP_DIR")
    with TemporaryDirectory(dir=runtime_dir, prefix="gradio_tmp-", ignore_cleanup_errors=True) as cache:
        os.environ["GRADIO_TEMP_DIR"] = cache
        try:
            demo = build_checked_app()
            demo.GRADIO_CACHE = cache  # Keep Blocks and the individual media components in sync.
            # Deliver the local stylesheet as a single static head element (see PAGE_HEAD).
            # Omit Gradio's developer links and public run history from the end-user interface.
            demo.launch(server_name=args.host, server_port=args.port, share=args.share, head=PAGE_HEAD,
                        app_kwargs={"routes": [_FONT_ROUTE]}, footer_links=[], run_history=False)
        finally:
            # Restore the caller's environment even if construction or launch fails.
            if prior_gradio_tmp is None:
                os.environ.pop("GRADIO_TEMP_DIR", None)
            else:
                os.environ["GRADIO_TEMP_DIR"] = prior_gradio_tmp
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

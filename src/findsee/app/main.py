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
import logging  # Server-side record of handoff / Mode 2 failures that the browser must not see.
import os  # Scope GRADIO_TEMP_DIR under data/runtime/ during launch (A-014).
import wave  # Surface invalid speech output while preserving the text result.
from pathlib import Path  # Load the enhanced viewer's local browser controls.
from tempfile import TemporaryDirectory  # Give each server its own disposable media cache.

import cv2  # Catch native video decoder errors at the Gradio boundary.
import gradio as gr  # Gradio 6.32.0 Blocks UI framework.
import numpy as np  # RGB image arrays exchanged across Gradio gr.Image callbacks.

from findsee.app.controller import (  # UI-agnostic controller, result types, and channel converters.
    AppController,
    Mode1Answer,
    bgr_to_rgb,
    create_demo_controller,
    rgb_to_bgr,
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

# Module logger: exception details (types, messages, paths) go to the server log, never into the UI.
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

# Default CLI host and port values for launching the Gradio HTTP server.
_DEFAULT_HOST: str = "127.0.0.1"
_DEFAULT_PORT: int = 7860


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


def build_app(controller: AppController | None = None) -> gr.Blocks:
    """Construct the unified FindSee Mode 1 + Mode 2 Gradio 6 ``Blocks`` application.

    Returns the configured ``gr.Blocks`` object without calling ``.launch()``.

    Args:
        controller: optional ``AppController`` instance; defaults to ``create_demo_controller()``.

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
    # Ordered preset names and quick-query demo items for button generation.
    preset_choices = [(_PRESET_LABELS[key], key) for key in PRESETS]
    demo_items: tuple[str, ...] = active_controller.known_demo_items()
    # Only a voice-enabled backend supplies speech output. Keep the demo and text-only UI intact.
    synthesize_audio = getattr(active_controller.backend, "synthesize_audio", None)

    # Build top-level Gradio 6 Blocks container with bounded cache retention (A-014).
    # Never pass theme= or css= to gr.Blocks in Gradio 6; analytics_enabled=False prevents telemetry.
    with gr.Blocks(analytics_enabled=False, title="FindSee", delete_cache=(3600, 86400)) as demo:
        # Keep Gradio cache location pointed under runtime data without creating dirs on construction.
        demo.GRADIO_CACHE = str(get_runtime_data_dir() / "gradio_cache")
        # Record active controller metadata cleanly so main() can gate --share safely.
        demo._findsee_controller = active_controller  # type: ignore[attr-defined]
        # Shared per-session state holding the latest Mode1Answer for the Mode 1 -> Mode 2 handoff.
        last_answer_state = gr.State(value=None)

        # Header banner describing the two modes and clearly indicating offline demo mode when active.
        stub_banner: str = (
            "\n\n> **\u96e2\u7dda\u793a\u7bc4\u6a21\u5f0f**\uff1a\u6a21\u5f0f\u4e00\u76ee\u524d\u4f7f\u7528\u5167\u5efa\u793a\u7bc4\u7167\u7247\u3002"
            if active_controller.is_stub
            else ""
        )
        gr.Markdown(
            "# FindSee\n"
            "\u6a21\u5f0f\u4e00\uff08\u627e\u6771\u897f\uff09\u8207\u6a21\u5f0f\u4e8c\uff08\u667a\u6167\u653e\u5927\u93e1\uff09"
            + stub_banner
        )

        # Two-tab layout with explicit string IDs so zoom-in handoff can switch from mode1 to mode2.
        with gr.Tabs(selected="mode1") as tabs:
            # -------------------------------------------------------------------------------------------
            # Tab 1: Mode 1 (Find Things)
            # -------------------------------------------------------------------------------------------
            with gr.Tab(label="\u6a21\u5f0f\u4e00\uff1a\u627e\u6771\u897f (Mode 1)", id="mode1"):
                # Text question input and optional microphone/file audio input (hidden until Part B is wired).
                with gr.Row():
                    mode1_question = gr.Textbox(
                        label="\u8acb\u8f38\u5165\u8981\u627e\u7684\u7269\u54c1\u6216\u554f\u984c",
                        placeholder="\u4f8b\u5982\uff1a\u6211\u7684\u85e5\u888b\u5728\u54ea\u88e1\uff1f",
                    )
                    mode1_audio = gr.Audio(
                        label="\u8a9e\u97f3\u8f38\u5165\uff08\u6587\u5b57\u7559\u7a7a\u6642\u4f7f\u7528\uff09",
                        sources=["microphone", "upload"],
                        type="filepath",
                        # Only show recording and upload for an audio-capable live backend.
                        visible=not active_controller.is_stub and getattr(active_controller.backend, "supports_audio", True),
                    )

                # Primary query button and quick demo buttons for each known demo item.
                with gr.Row():
                    mode1_ask_btn = gr.Button(
                        "\u67e5\u8a62\u4f4d\u7f6e",
                        variant="primary",
                    )
                    quick_buttons: list[tuple[str, gr.Button]] = []
                    for item_label in demo_items:
                        btn = gr.Button(f"\u5feb\u901f\u67e5\u8a62\uff1a{item_label}")
                        quick_buttons.append((item_label, btn))

                # Mode 1 text response and boxed sighting image output.
                mode1_answer_box = gr.Textbox(
                    label="\u67e5\u8a62\u7d50\u679c",
                    interactive=False,
                    lines=2,
                )
                # Keep voice-only controls out of the component tree for existing text-only callers.
                voice_outputs = []
                if callable(synthesize_audio):
                    voice_outputs = [
                        gr.Textbox(label="\u8fa8\u8b58\u6587\u5b57", interactive=False),
                        gr.Audio(label="\u64ad\u653e\u8a9e\u97f3\u56de\u7b54", autoplay=True, interactive=False),
                        gr.Textbox(label="\u8a9e\u97f3\u72c0\u614b", interactive=False),
                    ]
                mode1_image = gr.Image(
                    label="\u627e\u5230\u7684\u7167\u7247\uff08\u5df2\u6846\u51fa\u7269\u54c1\uff09",
                    type="numpy",
                    image_mode="RGB",
                    interactive=False,
                )

                # Mode 1 -> Mode 2 zoom-in handoff action button and status line.
                with gr.Row():
                    handoff_btn = gr.Button(
                        "\u653e\u5927\u770b",
                        variant="secondary",
                    )
                    mode1_handoff_status = gr.Textbox(
                        label="\u8f49\u5165\u72c0\u614b",
                        interactive=False,
                        lines=1,
                    )

                # Only the explicitly selected local backend may add persistent sightings.
                if isinstance(active_controller.backend, LocalBackend):
                    # Navigate by the last displayed answer, independent of edits to the query box.
                    with gr.Row():
                        # Each step is one photo; zh-TW only (Gemini zh-TW review 5.3).
                        older = gr.Button("\u4e0a\u4e00\u5f35\uff08\u8f03\u65e9\uff09")
                        newer = gr.Button("\u4e0b\u4e00\u5f35\uff08\u8f03\u65b0\uff09")
                    gr.Markdown("\u627e\u932f\u4e86\u55ce\uff1f\u53ef\u67e5\u770b\u540c\u4e00\u7269\u54c1\u6700\u8fd1 5 \u5f35\u7167\u7247\uff0c\u518d\u6309\u300c\u653e\u5927\u770b\u300d\u3002")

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

                    # Load panel callbacks after the app package has initialized its controller.
                    from findsee.mode1.ui import build_memory_panel

                    build_memory_panel(
                        demo, active_controller.backend,
                        [mode1_answer_box, mode1_image, last_answer_state, mode1_handoff_status],
                        clear_outputs=voice_outputs,
                    )

            # -------------------------------------------------------------------------------------------
            # Tab 2: Mode 2 (Smart Magnifier)
            # -------------------------------------------------------------------------------------------
            with gr.Tab(label="\u6a21\u5f0f\u4e8c\uff1a\u667a\u6167\u653e\u5927\u93e1 (Mode 2)", id="mode2"):
                # Permanent medication safety disclaimer banner required by B-17 and DATA_POLICY.md.
                gr.Markdown(f"**\u7528\u85e5\u5b89\u5168\u63d0\u793a\uff1a{MEDICATION_DISCLAIMER}**")

                # Quick sample loader button and base preset radio selector.
                with gr.Row():
                    # One name for the sample everywhere it is mentioned (Gemini zh-TW review 5.3).
                    mode2_sample_btn = gr.Button("\u8f09\u5165\u793a\u7bc4\u85e5\u888b")
                    mode2_preset_radio = gr.Radio(
                        # The old zh-TW word read as "default" in Taiwan; this names the vision profile.
                        label="\u8996\u89ba\u6a21\u5f0f (Preset)",
                        choices=preset_choices,
                        value=_DEFAULT_PRESET_NAME,
                    )

                # Let the user choose the moment that shows the desired text or object.
                with gr.Accordion("\u5f9e\u77ed\u5f71\u7247\u64f7\u53d6\u5f71\u50cf", open=False):
                    with gr.Row():
                        clip = gr.Video(label="\u4e0a\u50b3\u77ed\u5f71\u7247", sources=["upload"], height=220)
                        with gr.Column():
                            # Plain wording ("this computer", "personal data") as in the Mode 1 privacy notices.
                            gr.Markdown("\u5f71\u7247\u53ea\u6703\u66ab\u5b58\u5728\u9019\u53f0\u96fb\u8166\u3002\u8acb\u52ff\u4e0a\u50b3\u4eba\u81c9\u6216\u500b\u4eba\u8cc7\u6599\u3002\u9078\u53d6\u6642\u9593\u5f8c\u64f7\u53d6\u4e00\u5f35\u5f71\u50cf\uff0c\u518d\u6309\u300c\u589e\u5f37\u5f71\u50cf\u300d\u3002")
                            seconds = gr.Slider(
                                0, VIDEO_MAX_SECONDS, value=0, step=0.1, label="\u64f7\u53d6\u6642\u9593\uff08\u79d2\uff09",
                            )
                            grab = gr.Button("\u64f7\u53d6\u5f71\u50cf")

                # Source image upload/handoff viewer and enhanced output viewer (both RGB numpy).
                with gr.Row():
                    mode2_source_image = gr.Image(
                        label="\u539f\u59cb\u5f71\u50cf",
                        type="numpy",
                        image_mode="RGB",
                    )
                    # Keep the downloadable output at full resolution. Browser zoom changes
                    # only its display, independently of the pipeline's crop/zoom setting.
                    with gr.Column(elem_id="mode2-viewer"):
                        mode2_enhanced_image = gr.Image(
                            label="\u589e\u5f37\u5f8c\u5f71\u50cf",
                            type="numpy",
                            image_mode="RGB",
                            interactive=False,
                            elem_id="mode2-enhanced",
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
                                .zoom-tools button { border:1px solid var(--border-color-primary);
                                    border-radius:8px; min-width:40px; min-height:40px; padding:0 10px;
                                    background:var(--button-secondary-background-fill); cursor:pointer }
                                .zoom-tools button:disabled { opacity:0.45; cursor:default }
                                .zoom-tools output { min-width:5ch; text-align:center; font-variant-numeric:tabular-nums }
                                .zoom-tools span { font-size:14px; color:var(--body-text-color-subdued) }
                            """,
                            js_on_load=Path(__file__).with_name("viewer.js").read_text(encoding="utf-8"),
                        )

                # Six Mode 2 tuning controls matching Preset fields. Labels are plain zh-TW without the
                # internal parameter names (Gemini zh-TW review 5.3); callbacks still receive the same values.
                with gr.Row():
                    mode2_zoom = gr.Slider(
                        label="\u653e\u5927\u500d\u7387",
                        minimum=1.0,
                        maximum=4.0,
                        step=0.25,
                        value=init_zoom,
                    )
                    mode2_clahe = gr.Slider(
                        label="\u5c0d\u6bd4\u5ea6",
                        minimum=0.5,
                        maximum=8.0,
                        step=0.5,
                        value=init_clahe,
                    )
                    mode2_sharpen = gr.Slider(
                        label="\u5b57\u9ad4\u92b3\u5229\u5316",
                        minimum=0.0,
                        maximum=3.0,
                        step=0.25,
                        value=init_sharpen,
                    )
                with gr.Row():
                    mode2_display = gr.Dropdown(
                        label="\u986f\u793a\u6a21\u5f0f",
                        choices=[(_DISPLAY_LABELS[key], key) for key in DISPLAY_MODES],
                        value=init_display,
                    )
                    mode2_denoise = gr.Dropdown(
                        label="\u53bb\u9664\u96dc\u8a0a",
                        choices=[(_DENOISE_LABELS[key], key) for key in DENOISE_METHODS],
                        value=init_denoise,
                    )
                    mode2_blue_gain = gr.Slider(
                        # Avoids the zh-TW word for "blue light", which elders link to eye damage.
                        label="\u6e1b\u9ec3\u88dc\u511f\uff08\u767d\u5167\u969c\u9069\u7528\uff09",
                        minimum=1.0,
                        maximum=2.5,
                        step=0.1,
                        value=init_blue,
                    )

                # Enhance and OCR action buttons.
                with gr.Row():
                    mode2_enhance_btn = gr.Button(
                        "\u589e\u5f37\u5f71\u50cf",
                        variant="primary",
                    )
                    mode2_ocr_btn = gr.Button(
                        "\u8fa8\u8b58\u6587\u5b57 (OCR)",
                        variant="secondary",
                    )

                # OCR read-out box (always includes MEDICATION_DISCLAIMER when populated) and status box.
                mode2_ocr_output = gr.Textbox(
                    label="\u6587\u5b57\u8fa8\u8b58\u7d50\u679c (OCR)",
                    interactive=False,
                    lines=4,
                )
                mode2_status = gr.Textbox(
                    label="\u72c0\u614b",
                    interactive=False,
                    lines=1,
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
            return (answer.answer_text, rgb_annotated, answer, "")

        def _on_voice_ask(question: str, audio_filepath: str | None) -> tuple:
            """Make one spoken lookup and keep textual results available if synthesis fails.

            Returns the four text-query outputs (answer, RGB image, answer state, handoff status) followed by
            the three voice outputs (transcript, ``(rate, int16 samples)`` audio or None, voice status).
            Failures are logged by exception class only: no transcript, room name or file path (PR #3 review).
            """
            spoken = ""  # Recognized text; stays "" for typed questions.
            # Stage 1: speech recognition, only when the text box is empty and a recording exists.
            if not (question or "").strip() and audio_filepath:
                try:
                    spoken = active_controller.backend.transcribe_audio(audio_filepath).text
                except (OSError, ImportError, RuntimeError, ValueError) as exc:
                    _LOGGER.warning("Voice transcription failed (%s)", type(exc).__name__)
                    # "Speech recognition failed. Check the local Whisper model or type the question."
                    return "", None, None, "", "", None, "\u8a9e\u97f3\u8fa8\u8b58\u5931\u6557\u3002\u8acb\u6aa2\u67e5\u672c\u6a5f Whisper \u6a21\u578b\u6216\u6539\u7528\u6587\u5b57\u67e5\u8a62\u3002"
                if not spoken:
                    # "No speech recognized, please record again."
                    return "", None, None, "", "", None, "\u6c92\u6709\u8fa8\u8b58\u5230\u8a9e\u97f3\uff0c\u8acb\u91cd\u65b0\u9304\u97f3\u3002"

            # Stage 2: lookup. Same result state as text queries so the boxed image still opens in Mode 2.
            response = _on_ask_mode1(spoken or question, None)
            # Stage 3: speech synthesis of the answer text; the text and photo stay if it fails.
            try:
                audio = synthesize_audio(response[0])
            except (OSError, RuntimeError, ValueError, wave.Error, EOFError) as exc:
                _LOGGER.warning("Voice answer synthesis failed (%s)", type(exc).__name__)
                # "Cannot play the spoken answer, check the local speech engine."
                return (*response, spoken, None, "\u7121\u6cd5\u64ad\u653e\u8a9e\u97f3\uff0c\u8acb\u6aa2\u67e5\u672c\u6a5f\u8a9e\u97f3\u5f15\u64ce\u3002")
            return (*response, spoken, audio, "")

        def _make_quick_handler(item_name: str):
            """Create a bound click callback that queries ``item_name`` directly in Mode 1."""

            def _on_quick_click() -> tuple:
                answer: Mode1Answer = active_controller.ask_mode1(item_name)
                rgb_annotated: np.ndarray | None = (
                    bgr_to_rgb(answer.annotated_bgr) if answer.annotated_bgr is not None else None
                )
                # Quick text buttons clear the previous transcript and playback result.
                return (item_name, answer.answer_text, rgb_annotated, answer, "", *(None for _ in voice_outputs))

            return _on_quick_click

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
            except (KeyError, TypeError, ValueError):
                # Keep the exception text in the server log; the browser gets a fixed zh-TW hint.
                _LOGGER.exception("Mode 1 -> Mode 2 handoff failed")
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
            except (KeyError, TypeError, ValueError, RuntimeError):
                # Keep the exception text in the server log; the browser gets a fixed zh-TW hint.
                _LOGGER.exception("Mode 2 enhancement failed")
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
        mode1_ask_btn.click(
            fn=query_handler,
            inputs=[mode1_question, mode1_audio],
            outputs=query_outputs,
        )
        mode1_question.submit(
            fn=query_handler,
            inputs=[mode1_question, mode1_audio],
            outputs=query_outputs,
        )
        for item_label, quick_btn in quick_buttons:
            quick_btn.click(
                fn=_make_quick_handler(item_label),
                inputs=[],
                outputs=[
                    mode1_question,
                    mode1_answer_box,
                    mode1_image,
                    last_answer_state,
                    mode1_handoff_status,
                    *voice_outputs,
                ],
            )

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
        mode2_preset_radio.change(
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
        mode2_enhance_btn.click(
            fn=_on_enhance_mode2,
            inputs=mode2_inputs,
            outputs=[mode2_enhanced_image, mode2_ocr_output, mode2_status],
        )
        mode2_ocr_btn.click(
            fn=_on_ocr_mode2,
            inputs=mode2_inputs,
            outputs=[mode2_enhanced_image, mode2_ocr_output, mode2_status],
        )

    return demo


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for ``findsee.app``.

    Returns:
        Configured ``argparse.ArgumentParser`` supporting ``--host``, ``--port``, ``--share``,
        ``--mode1``, ``--voice`` and ``--no-launch``.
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
    # Keep speech opt-in so the default startup needs no ASR package or Whisper files.
    parser.add_argument("--voice", action="store_true", help="Local Mandarin speech input and spoken answers")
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
    # Never silently ignore a voice request or expose recordings through a public interface.
    if args.voice and (requested != "local" or args.host not in ("127.0.0.1", "localhost", "::1")):
        parser.error("--voice requires --mode1 local and a loopback host")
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
        from findsee.mode1.detect import Detector
        from findsee.mode1.memory import MemoryStore

        # Preflight both weights before opening the store. Never substitute demo answers on failure.
        # Missing weights are downloaded once on the first start (SHA-256 verified, findsee.mode1.weights;
        # user decision 2026-12-12); an offline or failed download still stops here with the hint below.
        try:
            # rescue=True builds the CLIP rescue after the weights are in place (bool keeps tests model-free).
            detector = Detector(download_weights=True, rescue=args.mode1_rescue == "on",
                                medium=args.mode1_model == "medium", fused=ranking == "fused",
                                synonyms=prompts == "synonyms")
            print(f"Mode 1 ranking {ranking}", flush=True)
            print(f"Mode 1 prompts {prompts}", flush=True)  # Effective prompt set.
            print(f"Mode 1 YOLO-World {args.mode1_model}", flush=True)
            print(f"Mode 1 CLIP rescue {args.mode1_rescue}", flush=True)  # Effective option, as requested.
        except (FileNotFoundError, ImportError) as exc:
            parser.error(f"Mode 1 requested=local effective=unavailable: {ascii(str(exc))}. "
                         "Use --mode1 demo to run without weights.")
        # Reuse the same detector settings and store for typed and spoken searches.
        backend_type = LocalBackend
        if args.voice:
            from findsee.voice.backend import VoiceBackend  # Optional engines load on first use.

            backend_type = VoiceBackend
        controller = AppController(backend=backend_type(MemoryStore(), detector=detector))

    # Refuse public --share tunnel upfront if caller passed a non-stub controller (A-014).
    if controller is not None and args.share and not controller.is_stub:
        parser.error("--share is disabled for non-stub backends (DATA_POLICY.md)")

    def build_checked_app() -> gr.Blocks:
        """Apply the share gate to the controller actually attached by the builder."""
        demo = build_app() if controller is None else build_app(controller=controller)
        attached = getattr(demo, "_findsee_controller", None)
        if args.share and isinstance(attached, AppController) and not attached.is_stub:
            parser.error("--share is disabled for non-stub backends (DATA_POLICY.md)")
        # Report the backend actually mounted, including the separate Mode 1 CLI injection.
        if isinstance(attached, AppController):
            effective = "local" if isinstance(attached.backend, LocalBackend) else (
                "demo" if attached.is_stub else "custom"
            )
            print(f"Mode 1 requested={requested} effective={effective}", flush=True)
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
            demo.launch(server_name=args.host, server_port=args.port, share=args.share)
        finally:
            # Restore the caller's environment even if construction or launch fails.
            if prior_gradio_tmp is None:
                os.environ.pop("GRADIO_TEMP_DIR", None)
            else:
                os.environ["GRADIO_TEMP_DIR"] = prior_gradio_tmp
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

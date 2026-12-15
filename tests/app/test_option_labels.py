"""Exercise Mode 2 labels and callback values without launching a server."""

import re
from pathlib import Path

import gradio as gr
import pytest

from findsee.app import build_app, create_demo_controller
from findsee.mode2.presets import PRESETS
from findsee.types import DENOISE_METHODS, DISPLAY_MODES


def test_bilingual_mode2_options(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep bilingual choices separate from the machine keys consumed by Mode 2."""
    # Keep generated sample data and Gradio files inside this test's private directory.
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "cache"))
    demo = build_app(controller=create_demo_controller())

    # Identify each selector by its ordered values, independent of layout and widget IDs.
    selectors = {
        tuple(value for _, value in widget.choices): widget
        for widget in demo.blocks.values()
        if isinstance(widget, (gr.Radio, gr.Dropdown))
    }
    preset = selectors[tuple(PRESETS)]
    display = selectors[DISPLAY_MODES]
    denoise = selectors[DENOISE_METHODS]
    # Startup must select the cataract profile and its associated processing options.
    initial = PRESETS["cataract"]
    assert (preset.value, display.value, denoise.value) == (initial.name, initial.display, initial.denoise)

    # Exercise the bound preset handler and match outputs by component, even if sliders move.
    (handler,) = [event for event in demo.fns.values() if event.inputs == [preset] and display in event.outputs]
    for key, profile in PRESETS.items():
        updates = dict(zip(handler.outputs, handler.fn(key), strict=True))
        assert updates[display] == profile.display
        assert updates[denoise] == profile.denoise

    # Require Latin and Han text on every visible option and pin the Traditional cataract spelling.
    for selector in (preset, display, denoise):
        for label, value in selector.choices:
            assert re.search(r"[A-Za-z]", label), value
            assert re.search(r"[\u4e00-\u9fff]", label), value
            if value == "cataract":
                assert "\u767d\u5167\u969c" in label

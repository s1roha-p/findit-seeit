"""Editable quick-search list (Part D, S2): storage rules and the app wiring, with synthetic data only.

Every test points ``FINDSEE_DATA_DIR`` at pytest's ``tmp_path`` so the real ``data/`` folder is never read
or written. Source is pure ASCII; zh-TW item names are ``\\uXXXX`` escapes.
"""

from __future__ import annotations

import json  # Write and read the settings file in its on-disk format.
import shutil  # Detect an existing Node.js runtime for the client-side behavior test.
import subprocess  # Execute the real JS assets with synthetic focus and scroll events.
from pathlib import Path  # Temporary settings paths.

import gradio as gr  # Inspect the constructed Blocks tree and component types.
import pytest  # Fixtures, parametrization and exception checks.

import findsee.app.main as app_main  # build_app under test.
from findsee.app.controller import AppController, create_demo_controller  # Demo and local controllers.
from findsee.app.quick_items import (  # Module under test.
    MAX_QUICK_ITEMS,
    QUICK_ITEMS_FILENAME,
    QuickItems,
    QuickItemsError,
    allowed_quick_items,
    validate_quick_items,
)
from findsee.config import TARGET_ITEMS, get_runtime_data_dir  # Canonical targets and runtime folder.

# Canonical zh-TW item names used below: medicine bag, reading glasses, remote control, keys, cup.
BAG = "\u85e5\u888b"
GLASSES = "\u8001\u82b1\u773c\u93e1"
REMOTE = "\u9059\u63a7\u5668"
KEYS = "\u9470\u5319"
CUP = "\u676f\u5b50"
# Offline demo defaults, in DemoBackend order.
DEMO_DEFAULTS = (BAG, GLASSES, REMOTE)


@pytest.fixture(autouse=True)
def isolated_data(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Redirect the runtime data root to a temporary folder for every test in this file."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


def _store(path: Path | None) -> QuickItems:
    """Build a list over all seven targets with the demo defaults and the given storage path."""
    return QuickItems(DEMO_DEFAULTS, TARGET_ITEMS, path)


# ---------------------------------------------------------------------------------------------------------
# Pure rules
# ---------------------------------------------------------------------------------------------------------


def test_allowed_items_follow_the_query_parser() -> None:
    """Only labels the parser resolves to themselves are offered, defaults first, no repeats."""
    # Parser that understands everything except cup (as if a backend had no alias for it).
    allowed = allowed_quick_items(DEMO_DEFAULTS, lambda text: None if text == CUP else text)
    assert allowed[:3] == DEMO_DEFAULTS
    assert CUP not in allowed and KEYS in allowed
    assert len(allowed) == len(set(allowed)) == len(TARGET_ITEMS) - 1


def test_allowed_items_with_the_demo_controller() -> None:
    """The demo controller's own parse_query accepts all seven canonical targets."""
    controller = create_demo_controller()
    allowed = allowed_quick_items(
        controller.known_demo_items(), lambda text: controller.backend.parse_query(text).item
    )
    assert allowed[:3] == DEMO_DEFAULTS and set(allowed) == set(TARGET_ITEMS)


@pytest.mark.parametrize(
    ("items", "reason"),
    [
        (BAG, "type"),  # A bare string is not a list.
        ([BAG, 3], "type"),
        ([], "empty"),
        ([BAG, BAG], "duplicate"),
        ([BAG, "\u96e8\u5098"], "unknown"),  # Umbrella: not a target.
        ([BAG] * (MAX_QUICK_ITEMS + 1), "too_many"),
    ],
)
def test_validation_rejects_each_rule(items: object, reason: str) -> None:
    """Each broken rule raises QuickItemsError with its reason code."""
    with pytest.raises(QuickItemsError) as err:
        validate_quick_items(items, TARGET_ITEMS)
    assert err.value.reason == reason


def test_validation_keeps_order() -> None:
    """Selection order is the button order."""
    assert validate_quick_items([KEYS, BAG], TARGET_ITEMS) == (KEYS, BAG)


# ---------------------------------------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------------------------------------


def test_missing_file_gives_defaults_and_save_round_trips(tmp_path: Path) -> None:
    """First start uses the defaults; a save writes a UTF-8 JSON list that the next load returns."""
    path = tmp_path / "rt" / QUICK_ITEMS_FILENAME
    store = _store(path)
    assert store.persistent and store.load() == DEMO_DEFAULTS
    assert not path.parent.exists()  # Loading never creates folders.
    assert store.save([CUP, BAG]) == (CUP, BAG)
    assert json.loads(path.read_text(encoding="utf-8")) == [CUP, BAG]
    assert _store(path).load() == (CUP, BAG)  # A fresh instance (new app start) sees the saved list.
    assert [p.name for p in path.parent.iterdir()] == [QUICK_ITEMS_FILENAME]  # No temp file left.


def test_invalid_save_writes_nothing(tmp_path: Path) -> None:
    """A rejected list leaves the previous file untouched."""
    path = tmp_path / QUICK_ITEMS_FILENAME
    store = _store(path)
    store.save([KEYS])
    with pytest.raises(QuickItemsError):
        store.save([])
    assert store.load() == (KEYS,)


def test_reset_removes_the_file(tmp_path: Path) -> None:
    """Reset returns the defaults and deletes the saved file (twice is fine)."""
    path = tmp_path / QUICK_ITEMS_FILENAME
    store = _store(path)
    store.save([KEYS])
    assert store.reset() == DEMO_DEFAULTS and not path.exists()
    assert store.reset() == DEMO_DEFAULTS


@pytest.mark.parametrize(
    "content",
    [b"{not json", b'{"a": 1}', b"\xff\xfe\x00broken", b"[]", b'["\\u96e8\\u5098", 5]'],
)
def test_broken_or_empty_file_falls_back_to_defaults(tmp_path: Path, content: bytes) -> None:
    """Corrupt, non-list, undecodable, empty or all-invalid files give the defaults, never a crash."""
    path = tmp_path / QUICK_ITEMS_FILENAME
    path.write_bytes(content)
    assert _store(path).load() == DEMO_DEFAULTS


def test_entries_no_longer_allowed_are_dropped(tmp_path: Path) -> None:
    """Unknown, non-string and repeated entries are dropped on load; the rest keep their order."""
    path = tmp_path / QUICK_ITEMS_FILENAME
    path.write_text(json.dumps([KEYS, "\u96e8\u5098", 7, KEYS, BAG]), encoding="utf-8")
    assert _store(path).load() == (KEYS, BAG)


def test_session_only_store_never_touches_disk(isolated_data: Path) -> None:
    """Without a path (offline demo) save and reset write nothing anywhere."""
    store = _store(None)
    assert not store.persistent
    assert store.save([CUP]) == (CUP,)
    assert store.load() == DEMO_DEFAULTS  # Session state is the caller's job; nothing was stored.
    assert store.reset() == DEMO_DEFAULTS
    assert not isolated_data.exists()


def test_defaults_must_be_answerable() -> None:
    """A default list with no allowed label is a programming error, raised at construction."""
    with pytest.raises(ValueError):
        QuickItems(("\u96e8\u5098",), TARGET_ITEMS)


# ---------------------------------------------------------------------------------------------------------
# App wiring
# ---------------------------------------------------------------------------------------------------------


def _fn(demo: gr.Blocks, name: str):
    """Return every registered event whose Python callback is called ``name``, in registration order."""
    matches = [event for event in demo.fns.values() if getattr(event.fn, "__name__", "") == name]
    assert len(matches) >= 1, name
    return matches


def _pick_list(demo: gr.Blocks) -> gr.Dropdown:
    """Return the single-select quick-search list beside the ask button (an output of the save event)."""
    save = _fn(demo, "_on_quick_save")[0]
    return next(comp for comp in save.outputs if isinstance(comp, gr.Dropdown) and not comp.multiselect)


def _choices(dropdown: gr.Dropdown) -> list[str]:
    """Values of a dropdown's choices (Gradio stores them as (label, value) pairs)."""
    return [value for _label, value in dropdown.choices]


def test_demo_app_has_editor_and_quick_list(isolated_data: Path) -> None:
    """Demo build: accordion editor, multiselect, save/reset, and the quick-search list beside the ask button."""
    demo = app_main.build_app(controller=create_demo_controller())
    blocks = list(demo.blocks.values())
    labels = [getattr(block, "label", None) for block in blocks]
    assert any(isinstance(b, gr.Accordion) and b.label == "\u7de8\u8f2f\u5feb\u901f\u67e5\u8a62" for b in blocks)
    editor = next(b for b in blocks if isinstance(b, gr.Dropdown) and b.multiselect and b.max_choices)
    assert editor.value == list(DEMO_DEFAULTS) and editor.max_choices == MAX_QUICK_ITEMS
    assert {value for _label, value in editor.choices} == set(TARGET_ITEMS)
    assert "\u5feb\u901f\u67e5\u8a62\u72c0\u614b" in labels
    pick = _pick_list(demo)
    assert pick.label == "\u5feb\u901f\u67e5\u8a62" and _choices(pick) == list(DEMO_DEFAULTS)
    assert pick.value in (None, [])  # nothing selected until the user picks
    # Gradio sends an empty input when the list loses focus. Dismissing it must not run
    # either of the search UI hooks, even if the previous result is still visible.
    pick_events = [event for event in _fn(demo, "_on_quick_pick") if event.inputs == [pick]]
    assert len(pick_events) == 1 and pick_events[0].targets == [(pick._id, "input")]
    pick_event = pick_events[0]
    assert pick_event.js.index("if (!args[0]) return args") < pick_event.js.index("find-start")
    finish, = [event for event in demo.fns.values() if event.trigger_after == pick_event._id]
    assert finish.js.index("if (!card.dataset.quickPending)") < finish.js.index("find-finish")
    # The ask button and the list share one row (the list is "beside" the button).
    ask = next(b for b in blocks if isinstance(b, gr.Button) and b.value == "\u67e5\u8a62\u4f4d\u7f6e")
    assert ask.parent in _ancestors(pick)  # Gradio wraps the dropdown in a Form inside the same Row
    # Pick and editor events stay out of the public API (no endpoint names).
    for name in ("_on_quick_pick", "_on_quick_save", "_on_quick_reset"):
        assert all(event.api_visibility == "private" for event in _fn(demo, name))
    # The demo never registers a per-load file read.
    assert not [e for e in demo.fns.values() if getattr(e.fn, "__name__", "") == "_on_quick_page_load"]


def test_demo_save_changes_list_and_pick_queries_the_item(isolated_data: Path) -> None:
    """Saving a new order relists the choices; picking an entry asks for it and clears the selection."""
    demo = app_main.build_app(controller=create_demo_controller())
    save = _fn(demo, "_on_quick_save")[0].fn
    # Outputs: state, quick-search list update, editor update, status.
    state, pick, editor, status = save([REMOTE, KEYS], list(DEMO_DEFAULTS))
    assert state == [REMOTE, KEYS] and editor["value"] == [REMOTE, KEYS]
    assert pick["choices"] == [REMOTE, KEYS] and pick["value"] is None
    assert "\u53ea\u5728\u9019\u6b21\u958b\u555f\u7684\u7db2\u9801\u6709\u6548" in status  # Session-only notice.
    assert not isolated_data.exists()  # Demo edits never write a file.
    on_pick = _fn(demo, "_on_quick_pick")[0].fn
    question, _answer_text, _image, answer, handoff = on_pick(REMOTE)[:5]
    assert question == REMOTE and answer.query.item == REMOTE and handoff == ""
    assert on_pick(REMOTE)[-1]["value"] is None  # selection cleared so the same item can be picked again
    # A rejected list keeps everything and explains why.
    rejected = save([], state)
    assert rejected[0] == state and rejected[-1] == "\u8acb\u81f3\u5c11\u9078\u64c7\u4e00\u9805\u7269\u54c1\u3002"
    # Reset brings back the defaults.
    reset = _fn(demo, "_on_quick_reset")[0].fn(state)
    assert reset[0] == list(DEMO_DEFAULTS) and reset[1]["choices"] == list(DEMO_DEFAULTS)


def test_pick_rejects_unknown_and_ignores_empty(isolated_data: Path) -> None:
    """A tampered value is a plain gr.Error; an empty selection changes nothing."""
    demo = app_main.build_app(controller=create_demo_controller())
    on_pick = _fn(demo, "_on_quick_pick")[0].fn
    with pytest.raises(gr.Error):
        on_pick("\u96e8\u5098")  # "umbrella": not a searchable item
    skipped = on_pick(None)
    assert skipped and all(isinstance(value, type(gr.skip())) for value in skipped)


def test_local_backend_persists_and_reloads(isolated_data: Path) -> None:
    """Local build: a save writes quick_items.json; a new build and the page-load hook read it back."""
    from findsee.mode1.backend import LocalBackend
    from findsee.mode1.memory import MemoryStore

    controller = AppController(backend=LocalBackend(MemoryStore()))
    demo = app_main.build_app(controller=controller)
    assert len(_choices(_pick_list(demo))) == len(TARGET_ITEMS)  # Local default: 7 targets.
    status = _fn(demo, "_on_quick_save")[0].fn([KEYS, BAG], list(TARGET_ITEMS))[-1]
    assert status.startswith("\u5df2\u5132\u5b58")
    path = get_runtime_data_dir() / QUICK_ITEMS_FILENAME
    assert json.loads(path.read_text(encoding="utf-8")) == [KEYS, BAG]
    rebuilt = app_main.build_app(controller=controller)
    assert _choices(_pick_list(rebuilt)) == [KEYS, BAG]
    assert _fn(rebuilt, "_on_quick_page_load")[0].fn()[0] == [KEYS, BAG]


def _ancestors(block: gr.blocks.Block) -> list[gr.blocks.Block]:
    """Return the chain of parent layout blocks of ``block``, nearest first."""
    chain = []
    parent = block.parent
    while parent is not None:
        chain.append(parent)
        parent = parent.parent
    return chain


def test_mode2_tuning_controls_share_a_row_with_the_preset(isolated_data: Path) -> None:
    """The desktop dock and compact popup share a single preset, gear and six adjustable settings."""
    demo = app_main.build_app(controller=create_demo_controller())
    blocks = list(demo.blocks.values())
    radio = next(b for b in blocks if isinstance(b, gr.Radio) and "Preset" in str(b.label))
    # The six tuning labels (zoom, contrast, sharpen, display, denoise, yellow offset), unchanged.
    tuning_labels = (
        "\u653e\u5927\u500d\u7387", "\u5c0d\u6bd4\u5ea6", "\u5b57\u9ad4\u92b3\u5229\u5316",
        "\u986f\u793a\u6a21\u5f0f", "\u53bb\u9664\u96dc\u8a0a",
        "\u6e1b\u9ec3\u88dc\u511f\uff08\u767d\u5167\u969c\u9069\u7528\uff09",
    )
    tuning = [next(b for b in blocks if getattr(b, "label", None) == label) for label in tuning_labels]
    # Keep a concrete effect beside every adjustment, including the mode needed for the last slider.
    for control, effect in zip(tuning, ("\u653e\u5927\u4e2d\u592e", "\u6df1\u6dfa", "\u767d\u908a", "\u9ed1\u5e95\u9ec3\u5b57", "\u5c0f\u9ed1\u9ede", "\u504f\u85cd"), strict=True):
        assert effect in control.info
    assert "\u53ea\u5728\u986f\u793a\u6a21\u5f0f\u9078\u300c\u6e1b\u9ec3\u88dc\u511f\u300d\u6642\u6709\u6548" in tuning[-1].info
    # Nearest row: the preset radio with the gear (settings) button at its right end.
    preset_row = next(a for a in _ancestors(radio) if isinstance(a, gr.Row))
    assert preset_row.elem_id == "mode2-preset-row"
    gear = next(b for b in blocks if getattr(b, "elem_id", None) == "mode2-settings-toggle")
    assert isinstance(gear, gr.Button) and preset_row in _ancestors(gear) and gear.value.startswith("\u2699")
    # The outer settings row holds the preset column and the tuning column.
    settings_row = next(a for a in _ancestors(radio) if isinstance(a, gr.Row) and a.elem_id == "mode2-settings")
    for control in tuning:
        assert settings_row in _ancestors(control)
    # Both columns share a scrollable body. The heading stays outside it and cannot cover sliders.
    body = next(b for b in blocks if getattr(b, "elem_id", None) == "mode2-settings-body")
    title = next(b for b in blocks if getattr(b, "elem_id", None) == "tuning-heading")
    assert body.parent is title.parent is settings_row
    columns = [b for b in blocks if isinstance(b, gr.Column) and b.parent is body]
    assert len(columns) == 2 and all(column.min_width for column in columns)
    # The image viewers are not inside the settings row.
    source = next(b for b in blocks if isinstance(b, gr.Image) and b.label == "\u539f\u59cb\u5f71\u50cf")
    assert settings_row not in _ancestors(source)

    # The preset and tuning form use the same values inline and in the pop-up.
    preset_column = next(a for a in _ancestors(radio) if isinstance(a, gr.Column))
    assert preset_column.parent is body and preset_column.elem_id == "mode2-preset-column"
    enhance = next(b for b in blocks if isinstance(b, gr.Button) and b.value == "\u589e\u5f37\u5f71\u50cf")
    ocr = next(b for b in blocks if isinstance(b, gr.Button) and b.value == "\u8fa8\u8b58\u6587\u5b57 (OCR)")
    # Fixed actions are siblings of the scrollable panel. The arrow must stay reachable when it opens.
    assert enhance.parent is ocr.parent and enhance.parent.elem_id == "read-actions"
    assert enhance.parent.parent is settings_row.parent
    arrow = next(b for b in blocks if getattr(b, "elem_id", None) == "tuning-arrow")
    assert arrow.parent is enhance.parent and 'aria-controls="mode2-settings"' in arrow.html_template
    assert 'aria-expanded="false"' in arrow.html_template and 'event.key === "Escape"' in arrow.js_on_load
    assert all(preset_column not in _ancestors(control) for control in tuning)
    # Both action events scroll to their result.
    # Navigation starts before inference. Do not also jump to Gradio's first output at completion.
    for action in ("_on_enhance_mode2", "_on_ocr_mode2"):
        assert all(not event.scroll_to_output and "findsee-scroll" in event.js for event in _fn(demo, action))
    # No Gradio callback is needed to open either view. One mounted tuning column is hidden by CSS.
    tuning_column = next(b for b in blocks if getattr(b, "elem_id", None) == "mode2-tuning")
    assert tuning_column.visible and all(tuning_column in _ancestors(control) for control in tuning)
    assert "#mode2-settings:not(.details-open) #mode2-tuning" in app_main.RESPONSIVE_CSS
    assert 'classList.toggle("details-open", expanded)' in arrow.js_on_load
    assert 'function showPanel(withDetails = false)' in arrow.js_on_load and "showPanel(true)" in arrow.js_on_load
    assert 'gear.setAttribute("aria-controls", "mode2-tuning")' in arrow.js_on_load
    assert 'gear.setAttribute("aria-label", gear.title)' in arrow.js_on_load
    assert "min-width: 960px" in app_main.RESPONSIVE_CSS and gear.min_width == 48
    # A single document scroll area keeps the phone preview the same width across tabs.
    assert 'window.addEventListener("scroll", followScroll' in arrow.js_on_load
    assert "window.scrollY <= 2" in arrow.js_on_load and "window.scrollY > 48" in arrow.js_on_load
    assert "data-compact-dock" in arrow.js_on_load and "--dock-button-height: 48px" in app_main.RESPONSIVE_CSS
    assert "--measured-dock" in arrow.js_on_load and "--preset-bottom" in app_main.RESPONSIVE_CSS
    assert 'classList.add("floating-details")' in arrow.js_on_load

    # The image must continue behind the controls. Keep room to scroll the last result and
    # keyboard focus into view without reserving a permanent empty strip below the canvas.
    css = app_main.RESPONSIVE_CSS
    viewport = css.split("--dock-space:", 1)[1].split("}", 1)[0]
    assert "height: 100dvh;" not in viewport and "overflow-y: auto" not in viewport
    assert "scroll-margin-bottom: var(--dock-space)" in css
    assert "#mode2-settings.floating-details::before," in css
    assert "#read-workspace { scroll-margin-top: 8px; }" in css
    assert ".icon-button-wrapper.top-panel" in css and "border-bottom: 0 !important" in css
    assert "[role=tabpanel]:has(#read-actions) { padding-bottom: var(--dock-space)" in css
    # Desktop retains its original tray. The compact container, including the simulated
    # phone layout, exposes the photo through the gaps between the three buttons.
    base, desktop = css.split("#findsee-tabs #read-actions {", 1)
    fixed = desktop.split("}", 1)[0]
    assert "position: fixed" in fixed and "background: var(--dock-surface" in fixed
    assert "backdrop-filter: blur(" in fixed
    compact = desktop.split("@container findsee (max-width: 700px)", 1)[1]
    mobile_bar = compact.split("#findsee-tabs #read-actions {", 1)[1].split("}", 1)[0]
    assert "background: transparent" in mobile_bar and "box-shadow: none" in mobile_bar
    assert "pointer-events: none" in mobile_bar and "pointer-events: auto" in compact
    # Each layout has a single path to the same settings. The short and long preset
    # labels fill equal grid tracks, leaving the gear a separate touch target.
    assert "display: none" in desktop.split("#findsee-tabs #tuning-arrow {", 1)[1].split("}", 1)[0]
    assert "#tuning-arrow { display: flex; }" in compact
    assert "#mode2-settings:not(.floating-details) { display: none; }" in compact
    assert "#mode2-preset-row fieldset > .wrap { grid-template-columns: repeat(2, minmax(0, 1fr))" in desktop
    assert "width: 100%" in base.split("#mode2-preset-row label {", 1)[1].split("}", 1)[0]
    # Both floating areas extend the soft backdrop beyond their edges without capturing taps.
    halo = base.split("#findsee-tabs #read-actions::before {", 1)[1].split("}", 1)[0]
    assert "#find-hero.folded::before," in base and "inset: -" in halo
    assert "backdrop-filter: blur(" in halo and "pointer-events: none" in halo
    assert '#read-actions::before { content: ""; }' in compact
    # Gradio's default wrapping used to place the sliders to the right of the presets.
    assert "flex-flow: column nowrap" in css.split("#mode2-settings-body {", 1)[1].split("}", 1)[0]
    scroller = css.split(".floating-details #mode2-settings-body {", 1)[1].split("}", 1)[0]
    assert "overflow-y: auto" in scroller and "overflow-x: hidden" in scroller
    assert "moveSheet(true)" in arrow.js_on_load and "moveSheet(false)" in arrow.js_on_load
    assert "motion.matches" in arrow.js_on_load and "body.scrollTop = 0" in arrow.js_on_load
    # Widening an open inline form must not pin a page of sliders to the desktop tray.
    # Even a cancelled dismissal releases the inert state and the gear.
    assert "#mode2-settings:not(.floating-details) #mode2-tuning { display: none; }" in css
    assert 'if (pinned && panel.classList.contains("details-open"))' in arrow.js_on_load
    assert "change.onfinish = change.oncancel = finish" in arrow.js_on_load
    assert "setDetails(false)" in arrow.js_on_load.split("function restoreInline()", 1)[1].split("}", 1)[0]

    # Browsing and keyboard order both put the demo directly after the video option.
    sample = next(b for b in blocks if isinstance(b, gr.Button) and b.value == "\u8f09\u5165\u793a\u7bc4\u85e5\u888b")
    sample_row = sample.parent
    assert isinstance(sample_row, gr.Row) and sample_row.children == [sample]
    assert sample_row.parent is settings_row.parent
    siblings = settings_row.parent.children
    assert isinstance(siblings[siblings.index(sample_row) - 1], gr.Accordion)
    assert siblings[siblings.index(sample_row) - 1].label == "\u5f9e\u77ed\u5f71\u7247\u64f7\u53d6\u5f71\u50cf"


def test_voice_transcript_label_is_distinct_from_ocr(isolated_data: Path) -> None:
    """With speech output, the transcript box reads 'speech recognition result (what you said)' (user request
    2026-12-15), while the Mode 2 OCR button keeps its own wording."""
    from findsee.app.controller import DemoBackend

    backend = DemoBackend()
    # Any callable synthesize_audio makes build_app add the three voice outputs (never called here).
    backend.synthesize_audio = lambda text: None  # type: ignore[attr-defined]
    demo = app_main.build_app(controller=AppController(backend=backend))
    labels = [getattr(block, "label", None) for block in demo.blocks.values()]
    assert "\u8a9e\u97f3\u8fa8\u8b58\u7d50\u679c\uff08\u4f60\u8aaa\u7684\u8a71\uff09" in labels
    # Autoplay is now a page preference. The compact player must see only the Mode 1 answer audio.
    answer = next(b for b in demo.blocks.values() if getattr(b, "elem_id", None) == "find-reply")
    assert answer.autoplay is False
    player = next(e for e in demo.fns.values() if e.js and "new Audio(" in e.js)
    assert player.inputs == [answer] and not player.outputs and player.api_visibility == "private"
    header = next(b for b in demo.blocks.values() if getattr(b, "elem_id", None) == "findsee-header")
    assert 'id="auto-answer"' in header.html_template and 'value="phone"' in header.html_template
    # A new browser shows just the microphone. The optional upload control is shared by both modes.
    assert 'id="allow-voice-files">' in header.html_template
    assert "voiceFiles.checked = recall(\"voiceFiles\") === \"on\"" in header.js_on_load
    assert ".gradio-container:not(.voice-files) [data-switch-audio]" in app_main.RESPONSIVE_CSS
    assert ".gradio-container:not(.voice-files) #mode2-command .source-selection" in app_main.RESPONSIVE_CSS
    # Keyboard submit, the search button and quick selections share the same folding behaviour.
    starts = [event for event in demo.fns.values() if event.js and "find-start" in event.js]
    finishes = [event for event in demo.fns.values() if event.js and "find-finish" in event.js]
    assert len(starts) >= 3 and {event._id for event in starts} == {event.trigger_after for event in finishes}
    assert "\u8fa8\u8b58\u6587\u5b57" not in labels
    ocr = [b for b in demo.blocks.values() if isinstance(b, gr.Button) and b.value == "\u8fa8\u8b58\u6587\u5b57 (OCR)"]
    assert len(ocr) == 1


def test_mode2_result_block_groups_image_ocr_and_status(isolated_data: Path) -> None:
    """Enhanced image, OCR text and status share one result column; both buttons scroll to its top."""
    demo = app_main.build_app(controller=create_demo_controller())
    blocks = list(demo.blocks.values())
    result = next(b for b in blocks if isinstance(b, gr.Column) and b.elem_id == "mode2-result")
    # Preparing cached weights is private and has no access to a picture, OCR result or voice.
    prepare, = _fn(demo, "prepare_mode2_ocr")
    assert prepare.inputs == prepare.outputs == [] and prepare.api_visibility == "private"
    assert prepare.show_progress == "hidden" and prepare.targets[0][1] == "select"
    enhanced = next(b for b in blocks if getattr(b, "elem_id", None) == "mode2-enhanced")
    ocr_text = next(b for b in blocks if getattr(b, "label", None) == "\u6587\u5b57\u8fa8\u8b58\u7d50\u679c (OCR)")
    status = next(b for b in blocks if isinstance(b, gr.Textbox) and b.label == "\u72c0\u614b")
    # The small disclosure owns the name. Retain the real status textbox as the third
    # output so no OCR text, status or medication warning passes through an HTML template.
    toggle = next(b for b in blocks if getattr(b, "elem_id", None) == "read-status-toggle")
    assert 'aria-expanded="false"' in toggle.html_template and 'aria-controls="read-status"' in toggle.html_template
    assert status.show_label is False and status.elem_id == "read-status"
    assert toggle.parent in _ancestors(status) and toggle.parent.elem_id == "read-status-panel"
    # Keep the status as a text disclosure, separate from the colored OCR surface.
    css = app_main.RESPONSIVE_CSS
    status_style = css.split("#read-status-panel :is(", 1)[1].split("}", 1)[0]
    assert "#read-status textarea" in status_style and "#read-status-toggle button" in status_style
    assert "background: transparent" in status_style and "border: 0" in status_style
    assert "#mode2-result #read-text textarea" in css and ":is(#read-text, #read-status) textarea" not in css
    for block in (enhanced, ocr_text, status):
        assert result in _ancestors(block)
    # Reading order inside the block: image (with zoom tools) first, then OCR text, then status.
    # Gradio may wrap consecutive form fields in an automatic gr.Form, so compare by the result block's
    # direct child that contains each component (the component itself or its wrapper).
    def slot(block: gr.blocks.Block) -> int:
        """Index of the direct child of ``result`` that is ``block`` or one of its ancestors."""
        chain = [block, *_ancestors(block)]
        return next(i for i, child in enumerate(result.children) if any(child is node for node in chain))

    assert slot(enhanced) == 0 and slot(enhanced) < slot(ocr_text) <= slot(status)
    if slot(ocr_text) == slot(status):
        # Shared wrapper: the OCR box must still come before the status line inside it.
        wrapper = result.children[slot(ocr_text)].children
        assert wrapper.index(ocr_text) < wrapper.index(status)
    assert result.children[0].elem_id == "mode2-viewer" and enhanced.parent is result.children[0]
    # The source image stays outside the result block, in the same images row.
    source = next(b for b in blocks if isinstance(b, gr.Image) and b.label == "\u539f\u59cb\u5f71\u50cf")
    assert result not in _ancestors(source)
    assert result.parent is next(a for a in _ancestors(source) if isinstance(a, gr.Row))
    # Preserve both server response contracts. The client scrolls OCR directly to text, then falls back
    # to status on failures. It has no input to pass on to any speech or logging service.
    for name in ("_on_enhance_mode2", "_on_ocr_mode2"):
        for event in _fn(demo, name):
            assert event.outputs == [enhanced, ocr_text, status]
    jumps = [event for event in demo.fns.values() if event.js and "#read-text" in event.js]
    assert all("#read-status" in jump.js and not jump.inputs and not jump.outputs for jump in jumps)
    assert all("target === status" in jump.js and '#read-status-toggle button' in jump.js for jump in jumps)
    # A failure while the result is off screen opens its disclosure but must not move focus.
    for jump in jumps:
        assert 'querySelector("textarea")?.value.trim()' in jump.js
        reveal = jump.js.index('setAttribute("aria-expanded", "true")')
        assert reveal < jump.js.index("!result.getClientRects().length") < jump.js.index(".focus(")
        # Do not let another click arm speech during the preceding callback's two paint frames.
        assert jump.js.index("requestAnimationFrame") < jump.js.index("actions.inert = false")
        assert 'task === "ocr" && target === text' in jump.js and "findsee-ocr-ready" in jump.js
    assert {jump.trigger_after for jump in jumps} == {
        event._id for name in ("_on_ocr_mode2", "_on_enhance_mode2") for event in _fn(demo, name)
    }


@pytest.mark.parametrize("script", ["search_motion.js", "ocr_playback.js"])
def test_local_browser_interactions(script: str) -> None:
    """Exercise the page scripts with synthetic controls, without a browser, voice or model."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is optional for the local application")
    # Run a fixed local file, without shell interpolation or third-party npm modules.
    subprocess.run([node, str(Path(__file__).with_name(script))], check=True, timeout=15)


def test_responsive_css_and_min_widths(isolated_data: Path) -> None:
    """One responsive layout: a phone media query in the launch CSS, and min_width on the key columns."""
    css = app_main.RESPONSIVE_CSS
    # Narrow windows OR any portrait window (height >= width) get the single-column phone layout.
    assert "@media (max-width: 700px), (orientation: portrait)" in css
    assert "min-height: 44px" in css and "#mode1-quick-row" in css and "flex-wrap: nowrap" in css
    # Gradio field labels have z-index 40. Confine library content to its own layer below sticky search.
    assert "#find-library, #find-results, #camera-preview, #find-examples { isolation: isolate; }" in css
    assert "overflow-anchor: none" in css
    # A short desktop document must retain scroll room after folding, or the browser immediately reopens it.
    assert ":has(#find-hero[data-sizing], #find-hero.folded) { min-height: calc(100dvh + 80px)" in css
    # On desktop only the contents span both columns. Closed headings retain their own half-row.
    assert "display: var(--library-panel, contents)" in css and "--library-panel: block" in css
    assert "order: calc(var(--header-order) + 1)" in css and "grid-column: 1 / -1" in css
    assert "--chip: color-mix(in srgb, var(--tint)" in css and "background: var(--violet-panel)" in css
    # Primary actions and their hover states must use their own panel's palette in both themes.
    for suffix in ("", ":hover"):
        rule = css.split(f".gr-accordion button.lg.primary{suffix} {{", 1)[1].split("}", 1)[0]
        assert "color-mix(in srgb, var(--tint), var(--accent)" in rule
    demo = app_main.build_app(controller=create_demo_controller())
    blocks = list(demo.blocks.values())
    by_id = {b.elem_id: b for b in blocks if getattr(b, "elem_id", None)}
    # Both themes are available even without a local detector, ASR or browser storage.
    header = by_id["findsee-header"]
    # Align the photo only after it loads. Both tabs use the same document and scrollbar.
    assert 'page.addEventListener("load"' in header.js_on_load and "#read-source .image-frame img" in header.js_on_load
    assert 'image.closest("#read-workspace")' in header.js_on_load
    assert 'const root = document.scrollingElement' in header.js_on_load and 'scrollbarGutter = "stable"' in header.js_on_load
    assert 'name="findsee-theme" value="light" checked' in header.html_template
    assert 'name="findsee-theme" value="dark"' in header.html_template
    assert '["layout", "theme"]' in header.js_on_load and "choice.defaultChecked" in header.js_on_load
    assert "[data-theme=dark]" in css and "outline: 3px solid var(--focus-ring)" in css
    # Only phone layouts hide the help caption. Its name remains available to screen readers.
    assert 'data-guide aria-label="\u4f7f\u7528\u8aaa\u660e"' in header.html_template
    assert "<span>\u4f7f\u7528\u8aaa\u660e</span>" in header.html_template
    captions = ".masthead :is([data-guide], [data-settings]) span { display: none; }"
    assert captions in css.split("@container findsee (max-width: 700px) {", 1)[1]
    assert "[data-guide] svg { display: none" not in css
    # The mobile caption and help lose only the second character. Screen readers
    # and the wider desktop layout still identify the large-print control in full.
    assert 'aria-label="\u5927\u5b57" data-size' in header.html_template
    assert header.html_template.count('\u5927<span class="size-suffix">\u5b57</span>') == 2
    desktop, mobile = css.split("@container findsee (max-width: 700px) {", 1)
    assert ".size-suffix" not in desktop and ".masthead .size-suffix { display: none; }" in mobile
    for name, tint in (("size", "green"), ("guide", "amber"), ("settings", "blue")):
        rule = css.split(f".reading-controls [data-{name}] {{", 1)[1].split("}", 1)[0]
        assert f"background: var(--{tint}-panel)" in rule
    # The phone starts with the input. The collapsed card still provides its reopen button.
    phone_css = css.split("@container findsee (max-width: 700px) {", 1)[1]
    assert "#read-title, #find-hero:not(.folded) #find-title h1" in phone_css
    assert "#find-title .query-hint" in phone_css and 'class="query-hint"' in by_id["find-title"].html_template
    assert by_id["find-query"].placeholder == "\u773c\u93e1\u5728\u54ea\u88e1\uff1f"
    # Restrict automatic closing to top-level search panels. Keep native clicks and their form state.
    search = by_id["find-title"].js_on_load
    assert '--library-height' in search and 'trigger.dispatchEvent(new CustomEvent("findsee-scroll"' in search
    assert "#find-library > .gr-accordion > button.label-wrap.open" in search and "other.click()" in search
    # Motion is optional. Results follow the settled card and controls keep responding during a press.
    animated = css.split("@media (prefers-reduced-motion: no-preference)", 1)[1]
    assert "findsee-mode" in animated and "[role=tablist]:has([data-tab-id=mode2]" in animated
    assert "left var(--mode-slide), right var(--mode-slide)" in animated
    assert "findsee-dock var(--mode-slide)" in animated and "left: var(--mode-from)" in animated
    assert "mask-composite: intersect" in css and "--falloff:" in css
    assert "renderScrollSize" in search and "(position - origin) / 144" in search
    assert "height: var(--query-height)" in css and "requestAnimationFrame(renderScrollSize)" in search
    assert "tabVisibility.observe(searchTab" in search and "previousScroll <= 24" in search
    # An upwards movement to the answer is not a user request to unfold the query card.
    assert "page.dataset.navigating =" in header.js_on_load and "delete page.dataset.navigating" in header.js_on_load
    assert 'searchPage.hasAttribute("data-navigating") || manual' in search
    assert 'addEventListener("focusin"' in search and 'input[name="findsee-layout"]' in search
    assert "change.onfinish = change.oncancel" in search and "else if (!resizing.has(body))" in search
    assert "resizeSection(trigger, opening)" in search and "resizing.get(body)?.cancel()" in search
    assert "[data-resizing]" in css and "parseFloat(getComputedStyle(card).paddingTop)" in search
    # The search form and its compact button must coexist during a gesture. Changing
    # the title or hiding the whole form at a threshold used to cause a one-frame swap.
    assert "reopen.dataset.findReopen" in search and "card.append(reopen)" in search
    assert "showCompactLabel" not in search and "paintSearch(progress" in search
    assert "opacity: var(--query-row)" in css and "opacity: var(--query-button)" in css
    assert "row.node.inert" in search and "reopen.inert" in search
    assert "--solid: #116755" in css and "--solid: #8ecaff" in css.split("[data-theme=dark]", 1)[1]
    assert "allowMotion.matches" in header.js_on_load and "button.animate" in header.js_on_load
    assert "await manual.finished" in search and "showAnswer(true)" in search
    assert "findsee-scroll" in search and "findsee-scroll" in header.js_on_load
    assert "cancelAnimationFrame(travelFrame)" in header.js_on_load and "if (!allowMotion.matches)" in header.js_on_load
    assert all("findsee-scroll" in event.js for event in demo.fns.values() if event.js and "#read-text" in event.js)
    # Automatic folding must not focus the search field and summon a phone keyboard.
    assert 'addEventListener("scroll", followScroll' in by_id["find-title"].js_on_load
    assert "async function fold(collapsed, moveFocus = false)" in search
    assert "if (!await action.finished || !moveFocus) return;" in search
    # Mode 2 settings columns and the result column wrap instead of squeezing.
    assert by_id["mode2-preset-column"].min_width and by_id["mode2-result"].min_width
    settings_columns = [b for b in blocks if isinstance(b, gr.Column) and b.parent is by_id["mode2-settings"]]
    assert all(column.min_width >= 240 for column in settings_columns)
    # Mode 1 question box and voice input wrap too.
    question_row = by_id["mode1-question-row"]
    assert all(child.min_width >= 280 for child in question_row.children)
    assert "mode1-quick-row" in by_id

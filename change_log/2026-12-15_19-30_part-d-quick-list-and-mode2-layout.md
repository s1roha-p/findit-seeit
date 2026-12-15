# 2026-12-15_19-30_part-d-quick-list-and-mode2-layout — Editable quick-search list, Mode 2 layout, responsive PC/phone CSS

- **Status:** DONE
- **Agent / part:** claude (sub-worker S2 of `D-20261215T1832Z-claude-56c3`) / D
- **Backlog id:** none (user requests 2026-12-15)
- **Commit(s):** uncommitted - the lead commits (branch `part-d/ui-quick-and-layout`, base `ebabb4f`)
- **Baseline:** none (UI change, no measured metric)

## Files
- `src/findsee/app/quick_items.py` — new: allowed labels, list rules (1..12, no repeats, answerable), atomic JSON storage, session-only mode.
- `src/findsee/app/main.py` — quick-search pool + 「編輯快速查詢」 editor; Mode 2 layout (sample row on top, preset + 增強影像/辨識文字 (OCR) beside the six tuning controls, result block image -> OCR -> status, `scroll_to_output`); `RESPONSIVE_CSS` passed to `launch(css=...)`; `min_width` on key columns; voice transcript label 「語音辨識結果（你說的話）」.
- `tests/app/test_quick_items.py` — new: 28 tests (rules, storage, broken files, demo session-only, local persistence, UI wiring, Mode 2 layout, result block, responsive CSS, transcript label).
- `tests/app/test_main.py` — launch assertion now includes `css=app_main.RESPONSIVE_CSS`.

## What and why
1. **Quick search is an editable list.** The 「快速查詢：<item>」 buttons come from a list the user edits in a closed
   accordion (multiselect: selection order = button order; 「儲存」 / 「恢復預設」; status line). Allowed labels are the
   canonical targets that the backend's own `parse_query` (the `ask_mode1` path) resolves to themselves, defaults
   (`known_demo_items()`) first. Registered personal items (我的物品) are not offered: `ask_mode1` never resolves them
   (they are searched by `findsee.mode1.personal_ui`). Local backend: `get_runtime_data_dir()/quick_items.json`, temp file
   + `os.replace`; bad file -> defaults (logged by class); disallowed entries dropped; reset deletes the file; a page
   load re-reads it. Offline demo: `gr.State` only, no file.
   Rendering: a fixed pool of 12 buttons (hidden past the list end) rather than `@gr.render`, so every listener is
   registered once at build time, is unit-testable without a browser, and no per-render endpoint is created; the 12
   slot listeners, save, reset and page-load events are `api_visibility="private"` (the old fixed buttons had
   auto-named public endpoints `_on_quick_click*`; nothing in the repo used them).
2. **Mode 2 layout.** 「載入示範藥袋」 alone in a top row; then one row: left column (min 240 px) = 視覺模式 radio +
   「增強影像」/「辨識文字 (OCR)」, right column (min 320 px) = the six tuning controls in their two original rows. Then
   the video accordion, then the images row: source image (min 320 px) | result block `#mode2-result` (min 320 px) =
   enhanced image + zoom tools, OCR text, status. Both action events have `scroll_to_output=True`; their first output
   (unchanged) is the enhanced image, the top of the result block. Component objects, variable names, labels, ranges,
   defaults and handlers unchanged; `viewer.js` unchanged (it finds `#mode2-enhanced` by id).
3. **Responsive layout (one app).** `RESPONSIVE_CSS` (one constant, `@media (max-width: 700px)`): rows stack full
   width, buttons >= 44 px and full width, media capped at screen width, no sideways scroll; the Mode 1 quick row wraps
   two per line. Wider screens rely on Gradio's `min_width` wrapping. Passed through `demo.launch(css=...)`.
4. **Label.** The voice transcript box is now 「語音辨識結果（你說的話）」; the Mode 2 OCR button keeps 「辨識文字 (OCR)」.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| pytest (full, conda env `findsee`, Windows 10) | not run on this branch | 1595 passed, 1 skipped (needs YOLO-World/CLIP) | none | E0 | n/a |
| ruff E9,F63,F7,F82 | - | all checks passed | none | E0 | n/a |
| serve check demo, port 8873 | - | ok, startup 6.68 s, 79 components | none | E0 | n/a |
| /config serves the phone media query (demo, port 8875) | - | css_served=True | none | E0 | n/a |
| serve check local backend | - | not run: the worktree has no `models/`, and the local start would download weights | none | - | - |

## Interfaces touched
None of `ARCHITECTURE.md`'s interfaces. New module `findsee.app.quick_items` (Part D internal); new public constant
`findsee.app.main.RESPONSIVE_CSS`; `main()` now passes `css=` to `launch`.

## Rollback
Delete `src/findsee/app/quick_items.py` and `tests/app/test_quick_items.py`; restore `src/findsee/app/main.py` and
`tests/app/test_main.py` from `ebabb4f`. A saved `data/runtime/quick_items.json` is then simply ignored.

## Platform coverage
Windows 10 (CPU): tests and demo serve check pass. macOS / Linux: untested (pure Python + CSS; paths via pathlib).
Not visually verified: no browser screenshots were taken - the wide/narrow layouts, the 44 px buttons, the quick-row
wrapping, and where `scroll_to_output` lands are unconfirmed in a real browser; the CSS selectors `.row` /
`.gradio-container` are assumed from Gradio's DOM, not checked.

## Comment discipline
Every new/changed block, line and variable is commented; new functions/classes have docstrings; Python files are
pure 7-bit ASCII with `\uXXXX` escapes.

## Notes / follow-ups
- Check in a browser at ~1280 px and ~390 px wide (or devtools device mode): Mode 1 and Mode 2 tabs, the editor,
  and that 增強影像 / 辨識文字 (OCR) scroll to the enhanced image with the OCR text and status below it.
- Docs that quote the old 「辨識文字」 transcript label belong to another session.
- Local-backend serve check still owed (needs weights present in the worktree or a run from the main checkout).
- Follow-up (branch `part-d/portrait-layout`, user request): the phone rules now also apply to any portrait window
  (`@media (max-width: 700px), (orientation: portrait)`), e.g. a rotated monitor or a tall split view; test updated.
  Revert by restoring the single `(max-width: 700px)` query.

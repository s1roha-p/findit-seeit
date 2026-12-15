# S2 - Editable quick-search list (Mode 1) and Mode 2 detailed settings beside the preset (bounded: app UI)

Lead: Claude MAIN `D-20261215T1832Z-claude-56c3`. Worktree: `C:\git\findit-seeit\work\tmp\ui-wt` (branch
`part-d/ui-quick-and-layout`, from origin/main `ebabb4f`, which already has PR #6's `--voice`). Work ONLY inside this
worktree. Do not commit or push; the lead commits.

## User requests (2026-12-15)
1. "Make the quick search an editable list." Today the 「快速查詢：<item>」 buttons are fixed at startup from
   `active_controller.known_demo_items()` (`src/findsee/app/main.py` around lines 177-186, handlers around 455 and 647).
2. "Put the detailed settings beside the preset." Mode 2 tab: the 視覺模式 (Preset) radio sits in a row with
   載入示範藥袋 (around line 275), and the six tuning controls (放大倍率, 對比度, 字體銳利化, 顯示模式, 去除雜訊,
   減黃補償) are two rows far below, under the image viewers (around lines 336-378). The user wants the tuning
   controls next to the preset radio, side by side.

## Part 1 - editable quick-search list
Behaviour to build:
- The quick buttons are rendered from a list the user can edit: add, remove, reorder. Default = today's list
  (`known_demo_items()`: 7 targets with the local backend, 3 in the offline demo).
- Editor: a closed-by-default `gr.Accordion` 「編輯快速查詢」 right under the button row with a multiselect
  `gr.Dropdown` (choices = the allowed items, value = current list; selection order = button order), buttons
  「儲存」 and 「恢復預設」, and a short status line. Plain zh-TW, same style as the rest of the page.
- Allowed entries: only items the search understands. Check what `AppController.ask_mode1(text)` resolves
  (`parse_query`, `findsee.config.ITEM_SYNONYMS` / `TARGET_ITEMS`); if registered personal items (我的物品,
  `src/findsee/mode1/personal*.py`) are answerable by name through the same ask path, offer them too, otherwise
  do not (say which in the hand-back). Max 12 entries, no duplicates, at least 1.
- Persistence: with the local backend, save to `get_runtime_data_dir() / "quick_items.json"` (UTF-8 JSON list of
  labels, written atomically via a temp file + replace; unreadable/invalid file -> default list, logged, never a
  crash; entries no longer allowed are dropped on load). In the offline demo (stub controller) keep the edit for the
  browser session only (gr.State), never write a file.
- Rendering: Gradio 6 `@gr.render` (or an equivalent fixed pool of hidden buttons if render proves unreliable -
  say which and why). Every rendered button must call the same handler as today (answer, image, answer state,
  handoff status, plus the voice outputs reset when voice is on), and must not register duplicate `api_name`s.
- Put the storage/validation logic in a small new module `src/findsee/app/quick_items.py` (pure, testable), and keep
  `main.py` changes to the UI wiring.

## Part 2 - Mode 2 layout
- Put the preset radio and the six tuning controls side by side near the top of the Mode 2 tab: e.g. one
  `gr.Row` with a narrow `gr.Column(scale=1)` holding 載入示範藥袋 + the 視覺模式 radio, and a wider
  `gr.Column(scale=3)` holding the tuning controls (sliders and dropdowns grouped as today). Keep every component
  object, label, range, default and event handler unchanged - only move them. The video-grab accordion and the
  image viewers follow below. It must still stack sensibly on a narrow window (Gradio rows wrap; set `min_width` on
  the columns if needed).
- Do not change `viewer.js` or the zoom tools.

## Facts and constraints
- Another session (Codex) will later add Mode 2 voice control to the same tab; keep the tuning components
  addressable as they are (same variable names) so it can wire to them.
- A different worker is editing `src/findsee/mode1/{memory,backend,ui}.py` in another worktree; do not touch those.
- Do not edit `README*`, `DEVELOPMENT*`, `start.py`, `src/findsee/voice/`, `src/findsee/mode1/`.

## Steps
1. Read `CLAUDE.md`, `docs/project/ARCHITECTURE.md` (Part D), `src/findsee/app/main.py`, `src/findsee/app/controller.py`,
   the existing `tests/app/` tests that build the app (grep for `build_app`), `src/findsee/config.py`.
2. Implement Part 1 and Part 2. Python files pure 7-bit ASCII (zh-TW as `\uXXXX` escapes; the Write tool decodes
   escapes into literal characters, so scan with `LC_ALL=C grep -n $'[\x80-\xff]'` and re-escape). Detailed comments
   on every new/changed block, line and variable; docstrings.
3. Tests: new `tests/app/test_quick_items.py` (load/save/validate/defaults/broken file/demo session-only, using
   `FINDSEE_DATA_DIR` pointed at tmp_path like other tests) and UI tests that build the app with the demo
   controller and check the editor components exist, a save changes the rendered buttons' items, and the Mode 2
   tuning controls share a Row with the preset radio (walk `demo.blocks` / the config). Update any existing test
   that asserted the old layout or the fixed button count.
4. Run from the worktree root: `conda run -n findsee --no-capture-output python -m pytest -q` (record counts),
   `conda run -n findsee --no-capture-output python -m ruff check --select E9,F63,F7,F82 src tests`, `git diff --check`.
   Then a serve check: `conda run -n findsee --no-capture-output python ci/serve_check.py -- python -m findsee.app --mode1 demo --port 8873`
   (read `ci/serve_check.py` first for its exact usage) and the same with the local backend `--port 8874` if the
   detector loads in this env.
5. Change log `change_log/2026-12-15_19-30_part-d-quick-list-and-mode2-layout.md` from `change_log/TEMPLATE.md`.

## Rules
No installs, downloads, state-changing git commands, edits outside the worktree, `.env` access, or writes to the
real `data/` folder (tests use tmp dirs). Write scripts to files and run them by path; no multi-line `python -c`.

## Hand-back (final message)
Outcome first; files changed (one line each); the exact zh-TW wording added; whether personal items are offered and
why; render approach; test counts and commands; serve-check results; anything not done.

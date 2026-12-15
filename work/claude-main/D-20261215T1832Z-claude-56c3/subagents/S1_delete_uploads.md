# S1 - Delete manually uploaded Mode 1 media (bounded: Part A store/backend/UI + tests + photo guide)

Lead: Claude MAIN `D-20261215T1832Z-claude-56c3`. Worktree: `C:\git\findit-seeit\work\tmp\del-wt` (branch
`part-a/delete-uploads`, from origin/main `4e019f5`). Work ONLY inside this worktree. Do not commit or push; the
lead commits.

## User request (2026-12-15)
"Make all of the manually uploaded media deletable too." Context from the team chat: registered personal items
(我的物品, bottom panel) can already be deleted, but the "recently seen items" (最近看到的物品) created from uploaded
photos/videos can only wait for the retention window to expire them. The user wants to delete them on demand.

## Settled facts (verified by the lead)
- `src/findsee/mode1/memory.py` `MemoryStore`: SQLite `snapshots(name PK, taken, location, camera, pending_delete)` +
  `detections(name FK ON DELETE CASCADE, label, score, box)`. JPEGs live in `get_snapshots_dir()`. `prune()` already
  has the safe deletion pattern: mark `pending_delete=1`, unlink the JPEG, delete the row; a locked file (Windows)
  stays hidden with the marker and is retried by the next prune; never fails lookups. Reuse that pattern.
- Every manual source is stored with `camera == "web"`: browser photo/webcam submissions (`save_web_frame` via
  `LocalBackend.index_photo`), video uploads (`LocalBackend.index_video`, best frames only, video file never kept),
  and the demo scene (`mode1/scene.py` uses `"web"` too). Fixed-camera captures use the numeric camera index.
- `src/findsee/mode1/backend.py` `LocalBackend.recent_sightings()` builds the "recent" table (one row per label).
- `src/findsee/mode1/ui.py` `build_memory_panel(demo, backend, answer_outputs, *, clear_outputs=())` - every
  indexing action returns `(..., backend.recent_sightings(), <answer resets>, *voice_clear)`; copy that reset
  pattern so a shown answer/photo/crop that refers to a deleted capture is cleared (answer_outputs are reset by the
  values `"", None, None, ""` - check the exact order/arity used by `load_demo_scene` and the upload handlers).
- Existing delete UX to mirror: `src/findsee/mode1/personal_ui.py` `delete_personal(value, confirmed)` (a selector +
  confirmation checkbox + button). Read it and keep the same look and wording style.
- Uploaded videos also sit in Gradio's temporary cache (`gr.Blocks(delete_cache=(3600, 86400))` in
  `src/findsee/app/main.py:137`); the visible text already says they are cleared periodically. Out of scope unless
  trivial; do NOT edit `src/findsee/app/` (another session owns it) - report instead.

## Steps
1. Read `CLAUDE.md`, `docs/project/ARCHITECTURE.md` (Part A section), the four files above, `tests/mode1/` tests of
   memory/backend/ui (find them with grep), `docs/project/MODE1_PHOTO_GUIDE.md` and `docs/zh-TW/MODE1_PHOTO_GUIDE.md`.
2. `MemoryStore`: add (names are suggestions; keep them consistent)
   - `uploads()` -> list of the retained, non-pending `camera == "web"` snapshots, newest first, each with name,
     taken (aware datetime), location and the distinct labels detected in it (empty list for empty captures).
   - `delete(names)` -> marks the named snapshots `pending_delete=1` (only `camera == "web"` rows; unknown names
     ignored), then unlinks/deletes them with the same retry semantics as `prune`; returns how many were removed.
     Validate names with `_path`. Hidden immediately even if the file is locked.
   - Factor the shared "unlink pending rows" loop out of `prune` rather than duplicating it.
3. `LocalBackend`: `uploaded_captures()` (rows/choices for the UI, local time `%m/%d %H:%M`, location, labels joined
   with 、, or 未偵測到物品) and `delete_uploads(names)` / delete-all. Call `prune_expired()` first like the others.
4. UI in `build_memory_panel`: an accordion below the upload accordions, e.g. 「管理上傳的照片」 (closed by default):
   a multiselect Dropdown of uploaded captures (label like `12/15 14:03 書房桌面：遙控器、鑰匙`, value = snapshot
   name), a 「確認刪除」 checkbox, a 「刪除選取的照片」 button and a 「刪除全部上傳」 button (also needs the checkbox),
   a status textbox. After deletion: refresh the dropdown choices, the recent table, reset answer outputs and voice
   outputs (`voice_clear`), untick the checkbox. Refresh the dropdown on page load, on 重新整理, and after every
   indexing action (photo, detailed photo, video, demo scene) - add the dropdown as an extra output there.
   Errors: log the exception class, show a plain zh-TW gr.Error, never machine paths.
   Wording: plain Traditional Chinese for elders, consistent with the existing panel (重新整理, 照片上傳, etc.).
5. Tests (new file `tests/mode1/test_delete_uploads.py`, plus edits where existing UI tests count outputs): store
   delete hides immediately, removes file+rows, ignores camera captures and unknown names, rejects path-like names,
   locked-file retry (monkeypatch `Path.unlink` to raise OSError once) keeps it hidden and the next prune removes it,
   `last_seen` falls back to an older capture after the newest is deleted, delete-all removes only web captures;
   backend rows formatting; UI wiring (build the Blocks with a fake backend like the existing ui tests do and check
   the handler outputs/arity). Use temp data dirs exactly like the existing tests (FINDSEE_DATA_DIR / fixtures) -
   never write the real `data/runtime`.
6. Docs: add the delete step to both `MODE1_PHOTO_GUIDE.md` files (EN + zh-TW, short). Do not edit README*,
   DEVELOPMENT*, app/, voice/, `mode1/__main__.py`.
7. Run in the project env from the worktree root:
   `conda run -n findsee --no-capture-output python -m pytest -q` (record pass/skip counts), ruff
   `conda run -n findsee --no-capture-output python -m ruff check --select E9,F63,F7,F82 src tests`, an ASCII scan
   of the changed .py files, and `git diff --check`. Optionally `ci/serve_check.py -- python -m findsee.app --port 8872`
   if it exists (it builds the full app; needs the detector packages, which conda findsee has).

## Rules
- Python files are pure 7-bit ASCII: zh-TW text as `\uXXXX` escapes (the Write tool decodes escapes into literal
  characters - after writing, scan with `grep -nP '[^\x00-\x7F]'` and re-escape). Detailed comments on every new or
  changed block/line/variable; docstrings. Cross-platform pathlib. Logging, not print, in package code.
- No installs, downloads, git commands that change state, edits outside the worktree, or `.env` access.
- Write a change log `change_log/2026-12-15_18-50_part-a-delete-uploads.md` (from `change_log/TEMPLATE.md`).
- Scratch in `work/tmp/` of the worktree only if needed.

## Hand-back (final message)
Outcome first; files changed with one line each; the exact UI wording added; test counts (before/after) and the
command; anything not done or needing the lead's decision (e.g. Gradio cache of videos, camera captures).

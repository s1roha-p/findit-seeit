# 2026-12-15_18-50_part-a-delete-uploads — Delete manually uploaded Mode 1 captures on request

- **Status:** STAGED (uncommitted; the lead commits)
- **Agent / part:** claude (sub-worker S1 of Claude MAIN `D-20261215T1832Z-claude-56c3`) / A
- **Backlog id:** none (user request 2026-12-15: "Make all of the manually uploaded media deletable too.")
- **Commit(s):** uncommitted - user commits; branch `part-a/delete-uploads` from `4e019f5`
- **Baseline:** none (no evaluation metric changes)

## Files
- `src/findsee/mode1/memory.py` — new `Upload` row type, `MemoryStore.uploads()`, `MemoryStore.delete(names)`;
  the "unlink pending rows" loop of `prune` moved into the shared `_remove_pending`.
- `src/findsee/mode1/backend.py` — `LocalBackend.uploaded_captures()` (selector choices) and
  `LocalBackend.delete_uploads(names=None)` (selected or all), both pruning expired captures first.
- `src/findsee/mode1/ui.py` — accordion 「管理上傳的照片」 (selector, 「確認刪除」, 「刪除選取的照片」,
  「刪除全部上傳」, 「刪除結果」); the selector is refreshed on page load, 「重新整理」 and every indexing action.
- `tests/mode1/test_delete_uploads.py` — new: store, backend and UI-wiring tests (17 cases).
- `tests/mode1/test_web.py`, `tests/mode1/test_scene.py` — two extra trailing outputs (selector, checkbox); the
  photo callback is now found by name because the delete-selected action also has two inputs.
- `docs/project/MODE1_PHOTO_GUIDE.md`, `docs/zh-TW/MODE1_PHOTO_GUIDE.md` — one short paragraph on deleting uploads.

## What and why
Registered personal items could already be deleted, but captures created from uploaded photos, webcam shots, video
frames and the demo scene (all stored with `camera == "web"`) only disappeared when the retention window expired.
`MemoryStore.delete` marks the named web rows `pending_delete=1` in one committed transaction (so every lookup hides
them at once), then the shared `_remove_pending` unlinks each JPEG and deletes the row (detections cascade). A
locked file (Windows) keeps its hidden row as the retry marker and the next `prune` removes it, exactly as for
expired captures. Names are validated with `_path` before any write; camera captures and unknown names are ignored.
The UI mirrors the My Items delete (selector + confirmation checkbox + button); every deletion refreshes the list
and the recent table, unticks the checkbox and resets the answer, photo, crop state, handoff status and voice outputs,
since a shown answer may describe a deleted capture. Errors log only the exception class and show a plain zh-TW error.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| `python -m pytest -q -p no:cacheprovider` (conda `findsee`, Windows 10) | 1562 passed, 1 skipped, 6 subtests | 1579 passed, 1 skipped, 6 subtests | none (tests, not an evaluation) | n/a | n/a |
| `ruff check --select E9,F63,F7,F82 src tests` | - | all checks passed | none | n/a | n/a |
| `ci/serve_check.py -- python -m findsee.app --port 8872` (temp data dir) | - | ok, 129 components, startup 33.4 s | none | n/a | n/a |

## Interfaces touched
Part A only, additive: `MemoryStore.uploads()`, `MemoryStore.delete(names) -> int`,
`LocalBackend.uploaded_captures()`, `LocalBackend.delete_uploads(names=None) -> int`. `build_memory_panel` keeps its
signature; its indexing events gain two trailing outputs (selector, checkbox). `docs/project/ARCHITECTURE.md` (Part A
row) does not list the new methods yet - for the lead. Part D (`app/main.py`) and Part B are unchanged; the
`VoiceBackend` subclass inherits the new methods.

## Rollback
Revert the commit (or restore the seven files and delete `tests/mode1/test_delete_uploads.py`). Nothing else depends
on the new methods; the database schema is unchanged.

## Platform coverage
Windows 10 (CPU, conda `findsee`, Gradio 6.32.0): pass. macOS / Linux: untested (pathlib only; the path-rejection
test uses names rejected on every OS).

## Comment discipline
Every added or changed block, line and variable is commented; new functions and the `Upload` type have docstrings.
Python files are 7-bit ASCII (zh-TW text as `\uXXXX` escapes; checked with `grep -P '[^\x00-\x7F]'`).

## Notes / follow-ups
- Uploaded video files also sit in Gradio's temporary cache (`delete_cache=(3600, 86400)` in `src/findsee/app/main.py`);
  this change does not delete them on demand (Part D's file; out of scope).
- `delete` returns how many named captures it took out of every lookup, counting a locked file (hidden now, removed
  by the next prune), so the UI count matches what the user sees.

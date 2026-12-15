# 2026-12-15_19-36_part-d-voice-default-quick-list-gear-preview — Voice on by default, quick-search list, Mode 2 settings gear, upload preview

- **Status:** DONE
- **Agent / part:** claude / D (app, launcher), A (upload preview through `LocalBackend`)
- **Backlog id:** none (direct user requests, 2026-12-15)
- **Commit(s):** branch `part-d/voice-default` (built on PR #12 `setup/conda-env-name`); see the PR
- **Baseline:** none

## Files
- `src/findsee/app/main.py` — `--voice/--no-voice` (BooleanOptionalAction, default auto); `_voice_unavailable_reason()`;
  prints `Voice requested=<auto|on|off> effective=<on|off> (<reason>)`; quick-search button pool replaced by a
  「快速查詢」 dropdown beside 查詢位置; ⚙ 設定 button at the end of the preset row toggles the hidden tuning column; CSS.
- `src/findsee/mode1/memory.py` — `snapshot_path(name)` public wrapper of `_path`.
- `src/findsee/mode1/backend.py` — `upload_previews(names)` (at most 12, longest side 480 px, RGB).
- `src/findsee/mode1/ui.py` — preview gallery under 「已上傳的照片」, refreshed on selection change.
- `start.py` — the full profile includes voice unless `--no-voice`; `--voice` help text; usage lines.
- `tests/app/test_mode1_rescue_flag.py`, `tests/app/test_quick_items.py`, `tests/mode1/test_delete_uploads.py`,
  `tests/test_start_launcher.py` — voice default/fallback/forced/off, dropdown, gear toggle, previews, profiles.
- README pair, DEVELOPMENT pair, ENVIRONMENT pair, `docs/zh-TW/PART_B_VOICE.md`, MODE1_PHOTO_GUIDE pair,
  ARCHITECTURE pair — voice by default, quick list, gear, preview.

## What and why
User requests: "make voice mode main app default too", "make these a list besides 查詢位置 button", "make the
管理上傳的照片 can preview the image to be deleted", "add a small settings icon and put these into it ... besides
presets" (the user marked the right end of the 視覺模式 row; that spot was chosen).
- Voice: `auto` (no flag) turns voice on for the local backend on a loopback host when faster-whisper is importable
  and `models/faster-whisper-small/model.bin` exists; otherwise the app starts text-only and prints the reason
  (CLAUDE.md 5.8: requested and effective option reported, no silent fallback). `--voice` keeps the old strict
  behaviour (error when unavailable); `--no-voice` and the offline demo stay text-only. The launcher installs the
  voice packages and the Whisper model (~480 MB) for the full version, so existing setups set up again once.
- Quick search: one dropdown (`.input`, so programmatic resets do not query) instead of 12 buttons; the editor
  accordion still chooses and orders the items; picking clears the selection so the same item can be picked again.
- Gear: `gr.State` + `gr.Column(visible=False)`; the six tuning controls are unchanged, only hidden by default.
- Preview: `upload_previews` reads through `uploaded_captures()` (same pruning as the delete list), skips missing
  or unreadable files, caps the work at 12 images.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| full pytest, Windows 10 i7-11370H, conda `findsee` Python 3.11.18 | 1685 passed (PR #11) | 1700 passed, 1 skipped | none (unit tests) | E0 | n/a |
| ruff E9,F63,F7,F82; ASCII scan of changed .py; `git diff --check` | - | clean | - | E0 | - |

Not visually verified in a browser (layout of the dropdown row and the gear at 1280 px / phone width is untested).

## Interfaces touched
`LocalBackend.upload_previews(names)` added (Part A, additive; ARCHITECTURE pair row updated). `findsee.app` CLI:
`--voice` becomes tri-state (`--voice`, `--no-voice`, default auto). No other part's interface changed.

## Rollback
Revert the merge commit of this branch's PR. Users who then want voice run `python start.py --voice` again.

## Platform coverage
Windows: pass (CPU). macOS / Linux: CI on the PR. macOS has no TTS backend, so voice there gives the text answer.

## Comment discipline
Every added/changed block, line and variable is commented; new functions have docstrings; Python files are 7-bit
ASCII with zh-TW as `\u` escapes.

## Notes / follow-ups
- This session's earlier records (PROGRESS / WORKBOARD rows stamped 2026-12-15T19:40Z-20:45Z) ran ahead of the
  clock; this entry uses the real UTC time.
- A browser check of the new rows at desktop and phone widths is still to do.

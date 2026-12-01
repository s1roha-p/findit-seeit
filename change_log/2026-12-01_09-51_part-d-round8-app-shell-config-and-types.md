# 2026-12-01_09-51_part-d-round8-app-shell-config-and-types — Round 8 Part D Gradio 6.32.0 App Shell, Shared Config & Value Types (`D6`, `B-13`, `B-17`, `B-15`, `B-16`)

- **Status:** STAGED
- **Agent / part:** gemini (lead `D-20261201T0951Z-gemini-c68b`) + codex (Lane C10 `D-20261201T0951Z-codex-4c07`) / D (+ C integration)
- **Backlog id:** D6 (`DONE`), B-17 (`DONE`), B-13, B-15, B-16
- **Commit(s):** uncommitted on `part-d/app-shell` (branched from Round 7 commit `035ad15` on `part-c/dual-orch-test`)
- **Baseline:** Round 7 (`035ad15`, `885 passed`)

## Files
- `src/findsee/types.py` — Preserved `DENOISE_METHODS`, `DISPLAY_MODES`, `_is_real_number`, and `Preset` unchanged; added 5 frozen validated dataclasses (`Snapshot`, `Detection`, `Sighting`, `Transcript`, `Query`) and `__all__` (`G7-S1`).
- `src/findsee/config.py` — Pure stdlib project configuration (`REPO_ROOT`, data/model/cache paths, 7 `TARGET_ITEMS`, read-only `ITEM_SYNONYMS` `MappingProxyType`, retention/cadence/threshold defaults, `ENV_VAR_NAMES`, and call-time `get_data_dir()` reading only `FINDSEE_DATA_DIR`; zero disk writes, zero `.env` / API-key reads) (`G7-S1`).
- `src/findsee/app/__init__.py`, `controller.py`, `main.py`, `__main__.py` — UI-agnostic `AppController` + offline `DemoBackend` (`藥袋`, `老花眼鏡`, `遙控器`) bridging Mode 1 sighting queries, `crop_box`/`enhance_roi` `"放大看"` handoff, and `enhance` + `format_ocr_output` (`B-17`), plus unified Gradio 6.32.0 `Blocks` UI (`analytics_enabled=False`, RGB <-> BGR boundary converters, Mode 1 & Mode 2 tabs, `--host`/`--port`/`--share`/`--no-launch`) (`G7-S2`).
- `requirements.txt` & `docs/project/ENVIRONMENT.md` — Pinned & recorded `gradio==6.32.0` (`D6`) in conda `findsee`.
- `docs/project/MODE2_DEMO_GUIDE.md` — Added §6 launch and `--no-launch` commands for `python -m findsee.app`.
- `docs/project/DECK_FIXES_AND_USR_DRAFT.md` — Added `B-16` slide wording fixes (`抗躁性->抗噪性`, `模型介紹->系統設計`, `VLM+TTS`, Taigi/OCR endpoint wording) and `B-15` USR stakeholder observation template.
- `work/gemini-main/D-20261201T0951Z-gemini-c68b/` — `LANES.md`, `SESSION.md`, `briefs/{G7-S1,G7-S2,C10}.md`, `evidence/app_shell_e0_smoke.json`.
- (Lane C10 by Codex MAIN `D-20261201T0951Z-codex-4c07`: blind tests `tests/test_config_and_types.py`, `tests/app/test_{controller,main}.py`, `docs/project/ARCHITECTURE.md` Round 8 sync, `work/codex-main/D-20261201T0951Z-codex-4c07/HANDBACK.md`, `change_log/2026-12-01_09-51_part-d-round8-blind-tests-and-arch-sync.md`).

## What and why
Brings up the unified Part D application shell (`B-13`) and shared project contracts (`config.py`, `types.py`) on `gradio==6.32.0` (`D6`) with an offline stub backend so Mode 1 -> `"放大看"` -> Mode 2 enhancement and medication-safe OCR (`B-17`) run and test cleanly today before Parts A (`mode1/`) and B (`voice/`) plug in behind the same typed dataclasses.

## Evidence
| what | result | record / evidence path | tier | n |
|---|---|---|---|---|
| Full `pytest` suite (`findsee`) | `1012 passed` (`0` failures/warnings), `ALL_ASCII_OK` | `D-20261201T0951Z-gemini-c68b/SESSION.md` | E0 | n=1012 (incl. 127 new Part D tests) |
| Headless UI CLI smoke | `python -m findsee.app --no-launch` exited `0` cleanly (`analytics_enabled=False`, 10 Gradio event fns) | `D-20261201T0951Z-gemini-c68b/SESSION.md` | E0 | 1 build |
| Offline controller + handoff + B-17 smoke | `"藥袋"` matched -> `clamped_box [5, 24, 955, 516]` -> `amd` ROI & OCR includes `MEDICATION_DISCLAIMER`, source unmutated | `evidence/app_shell_e0_smoke.json` | E0 | 1 end-to-end synthetic stub trace |

## Interfaces touched
Per `work/gemini-main/D-20261201T0951Z-gemini-c68b/LANES.md` §1 (`findsee.types`, `findsee.config`, `findsee.app`, `findsee.app.controller`, `findsee.app.main`, `findsee.app.__main__`) and synchronized in `docs/project/ARCHITECTURE.md`.

## Rollback
Switch back to `part-c/dual-orch-test` (`git checkout part-c/dual-orch-test`) and remove untracked Round 8 Part D files (`src/findsee/config.py`, `src/findsee/app/`, `docs/project/DECK_FIXES_AND_USR_DRAFT.md`, `tests/test_config_and_types.py`, `tests/app/`, Round 8 session/change-log files).

## Platform coverage
Windows 10 Home (AMD64, i7-11370H, conda `findsee`, Python 3.11.18, NumPy 2.3.5, OpenCV 4.10.0, Pillow 13.0.0, Gradio 6.32.0, pytest 9.2.0; webcam offline and untouched): `1012/1012` pytest pass and headless `--no-launch` / controller E0 smoke pass. Note: integrated `tests/app/test_main.py` `guarded_build` fixture to allow Windows `ProactorEventLoop._make_self_pipe()` (`socket.socketpair`) while still blocking all external/server socket binds and connects.

## Comment discipline
Verified `0` non-ASCII bytes (`>= 128`) across every `.py` file under `src/`, `eval/`, and `tests/` (`ALL_ASCII_OK`), with docstrings and inline comments per `CLAUDE.md` rule 1.4.

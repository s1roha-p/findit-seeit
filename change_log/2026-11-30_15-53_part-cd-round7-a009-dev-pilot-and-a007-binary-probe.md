# 2026-11-30_15-53_part-cd-round7-a009-dev-pilot-and-a007-binary-probe — Round 7 Approved `A-009` Dev-Pilot Stop/Go Auditor & `A-007` Binary-Dark Deficit Probe

- **Status:** STAGED
- **Agent / part:** gemini (lead `C-20261130T1553Z-gemini-25c7`) + codex (Lane C9 `C-20261130T1553Z-codex-ed35`) / C, D (`eval/`)
- **Backlog id:** B-08, B-09, B-10, B-11, B-12, T-5, T-6, T-7 (`A-007`, `A-009`, `A-008` deferred)
- **Commit(s):** uncommitted - user commits
- **Baseline:** Commit `709f25c` on `part-c/dual-orch-test` (`740 passed`)

## Files
- `eval/dev_pilot.py` — Zero-PII `T-7` (`A-009`) dev-pilot audit & stop/go engine (`audit_pilot_coverage_and_floors`, `compute_variance_components`, `evaluate_dev_pilot`, zero-write `main`) with planned roster join, `[L/N, (L+U)/N]` and `[k/N, (k+absent+undef)/N]` bounds, baseline/enhanced floor counts, `heterogeneous` vs `common` variance estimators + leave-one-session-out sensitivity (`S >= 3`), and ordered Row `1..7` lookup.
- `eval/binary_probe.py` — Zero-PII `T-5` §4 (`A-007`) adaptive-threshold deficit probe (`DEFAULT_BLOCK_SIZES`, `compute_adaptive_deficits`, `probe_paper_and_strokes`, zero-write `main`) computing `d = M - y` bit-for-bit identically to `cv2.adaptiveThreshold(..., cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, C) == 255` on the pre-threshold `"plain"` grayscale plane, comparing pre-marked blank-paper and fine-stroke boxes across `[c_base, c_high)` and `[c_low, c_base)`, linear separability (`P < I`), and `--denoisers x --sharpens x --blocks` sweeps.
- `docs/project/MODE2_EVAL_BRIEF.md` — Recorded `2026-11-30` user approvals of `A-009` (`T-7` 2-to-4-session ordered 7-row dev-pilot lookup under §2, keeping §1 confirmatory `test` rules untouched) and `A-007` (`T-5` §4 supplemental probes under §3, keeping `PRESETS`/`ADAPTIVE_C`/`ADAPTIVE_BLOCK_SIZE` frozen).
- `docs/project/MODE2_DEMO_GUIDE.md` — Added PowerShell CLI snippets for `eval/binary_probe.py` and `eval/dev_pilot.py` under §5.
- `advisor/codex/advice.md` — Marked `A-009` `[DONE]` and `A-007` `[ACK]` with dated UTC replies; kept `A-008` `[OPEN]` deferred (`webcam is offline` reported `2026-11-30`).
- `work/gemini-main/C-20261130T1553Z-gemini-25c7/` — `LANES.md`, `SESSION.md`, `briefs/{G6-S1,G6-S2,C9}.md`, `evidence/{dev_pilot,binary_probe}_e0_smoke.json`.
- (Lane C9 by Codex MAIN `C-20261130T1553Z-codex-ed35`: blind tests `tests/eval/test_dev_pilot.py` and `tests/eval/test_binary_probe.py`, `docs/project/ARCHITECTURE.md` Round 7 sync, `work/codex-main/C-20261130T1553Z-codex-ed35/HANDBACK.md`, `change_log/2026-11-30_15-53_part-cd-round7-blind-tests-and-arch-sync.md`).

## What and why
Operationalizes the two newly user-approved Codex Astra recommendations (`A-009` / `T-7` and `A-007` / `T-5`) ahead of real `B-12` dev capture while strictly respecting the offline webcam (`A-008` deferred, zero camera access) and frozen confirmatory `test` / preset defaults (`Decision: USER`). Ensures every `2`-to-`4`-session dev pilot checkpoint yields an auditable, zero-PII allocation decision (`reconcile_first` -> `prioritize_framing` -> `complete_balanced_layout` -> `audit_small_band_floor` -> `prioritize_new_session` -> `add_small_band_photo_per_session` -> `continue_next_planned_session` / `stop_pilot_retain_representative_mix`) and every post-`A-001` small-print binary probe cleanly separates blank-paper noise from ink stroke losses.

## Evidence
| what | result | record / evidence path | tier | n |
|---|---|---|---|---|
| Full `pytest` suite (`findsee`) | `885 passed` (incl. `145` new blind tests on first run), `ALL_ASCII_OK` | `C-20261130T1553Z-gemini-25c7/SESSION.md` | E0 | n=885 |
| E0 dev-pilot smoke (`ocr_ablations_e0.json` + `manifest.csv`) | `decision_row=1` (`reconcile_first`, 6 unknown crop flags), `absent_files=[]`, floors `0.0 / 1.0 / 1.0` | `evidence/dev_pilot_e0_smoke.json` | E0 | 6 synthetic cards |
| E0 binary deficit probe (`small_01.png`, 12-sweep) | `12/12` probes (`median/bilateral x 1.5/0.75 x 21/31/45`), `paper max_deficit` `20 -> 11` (`31x31`), zero files written | `evidence/binary_probe_e0_smoke.json` | E0 | 12 sweeps on 1 fixture |
| OpenCV bit-for-bit parity (`test_binary_probe.py`) | `0` pixel mismatches vs `cv2.adaptiveThreshold(..., THRESH_BINARY_INV)` across `block` 3..45, `C` 6..14, `.5` ties, and small crops | `tests/eval/test_binary_probe.py` | E0 | unit tests |

## Interfaces touched
Per `work/gemini-main/C-20261130T1553Z-gemini-25c7/LANES.md` §1 (`eval/dev_pilot.py`, `eval/binary_probe.py`), `docs/project/MODE2_EVAL_BRIEF.md`, `docs/project/MODE2_DEMO_GUIDE.md`, and `docs/project/ARCHITECTURE.md`. Existing `__all__` exports of `findsee.mode2` and `eval.mode2_diagnostics` were left untouched.

## Rollback
Remove `eval/dev_pilot.py`, `eval/binary_probe.py`, `tests/eval/test_dev_pilot.py`, `tests/eval/test_binary_probe.py`, `work/gemini-main/C-20261130T1553Z-gemini-25c7/`, `work/codex-main/C-20261130T1553Z-codex-ed35/`, and Round 7 change logs; restore `docs/project/{MODE2_EVAL_BRIEF,MODE2_DEMO_GUIDE,ARCHITECTURE}.md`, `advisor/codex/advice.md`, `PROGRESS.md`, and `work/{BACKLOG,WORKBOARD}.md` to `709f25c`.

## Platform coverage
Windows 10 Home (AMD64, i7-11370H, conda `findsee`, Python 3.11.18, NumPy 2.3.5, OpenCV 4.10.0, pytest 9.2.0; webcam offline and untouched): `885/885` pytest pass and E0 smoke runs pass.

## Comment discipline
Verified `0` non-ASCII bytes (`>= 128`) across every `.py` file under `src/`, `eval/`, and `tests/` (`ALL_ASCII_OK`), with docstrings and inline comments per `CLAUDE.md` rule 1.4.

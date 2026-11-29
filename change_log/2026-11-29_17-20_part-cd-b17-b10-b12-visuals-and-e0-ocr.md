# 2026-11-29_17-20_part-cd-b17-b10-b12-visuals-and-e0-ocr — Mode 2 safety, live 720p cap, manifest tool, visual comparison grids & E0 zh-TW PP-OCR runs

- **Status:** STAGED (`417/417` tests pass in conda `findsee`; 3 immutable E0 records & 4 visual comparison PNGs generated; uncommitted)
- **Agent / part:** gemini (lead `C-20261129T1720Z-gemini-9a4e`) + codex (Lane C5 `C-20261129T1720Z-codex-7b2d`) / C, D (`eval/` authorized by user)
- **Backlog id:** B-09, B-10, B-11, B-12, B-17 (review H5, M1, M2, M5)
- **Commit(s):** uncommitted - branch `part-c/dual-orch-test`; baseline `1cc2da4` (`a995e73` + `1cc2da4`)
- **Baseline:** `1cc2da4` (`317 passed` in `tests/mode2 tests/eval`)

## Files
- `src/findsee/mode2/safety.py`, `src/findsee/mode2/__init__.py` — Medication safety disclaimer (`MEDICATION_DISCLAIMER`, `MEDICATION_DISCLAIMER_ASCII`, `format_ocr_output`) per `DATA_POLICY.md` line 41 and re-export without importing `live` (B-17).
- `src/findsee/mode2/live.py` — Pure `fit_frame_size()` aspect-preserving downscale helper and `run_live(..., cap_to_requested=True)` 720p cap + `process_size` logging (B-10).
- `eval/manifest.py` — Session-disjoint dev/test split assignment (`assign_session_splits`), strict manifest validation (`validate_manifest`, consent + SHA-256 + leak checks), atomic-order writer (`write_manifest`), and CLI (`validate`, `split-sessions`) (B-12).
- `eval/mode2_visuals.py` — Deterministic Traditional Chinese synthetic card renderer (`render_synthetic_card`), 2x2 grid (`make_comparison_grid`), 1xK denoiser strip (`make_denoiser_grid`), and PNG CLI (B-09, B-11).
- `tests/fixtures/mode2_zh_synth/{small_01,small_02,medium_01,medium_02,large_01,large_02}.png` + `manifest.csv` — Committed zero-personal-data synthetic Traditional Chinese mockups across 2 dev sessions (`DATA_POLICY.md` line 24).
- `work/results/20261129T173429Z_C_mode2-fps-synthetic.json` — E0 720p CPU benchmark (`300` frames after `30` warmup) under `opencv-contrib-python==4.10.0.84` / `numpy==2.3.5`.
- `work/results/20261129T174212Z_C_mode2-ocr-cataract-denoisers.json` — Real `paddleocr:chinese_cht` E0 3-arm denoiser comparison (`cataract`, `n=6` synthetic zh-TW cards).
- `work/results/20261129T174846Z_C_mode2-ocr-amd-denoisers.json` — Real `paddleocr:chinese_cht` E0 3-arm denoiser comparison (`amd`, `n=6` synthetic zh-TW cards).
- `work/gemini-main/C-20261129T1720Z-gemini-9a4e/evidence/{cataract_grid,amd_grid,cataract_denoisers,amd_denoisers}.png` — Visual comparison grids & denoiser strips.
- (Lane C5 by Codex MAIN `C-20261129T1720Z-codex-7b2d`: `eval/bench_mode2_fps.py`, `tests/mode2/test_{safety,live_resize}.py`, `tests/eval/test_{manifest,mode2_visuals,bench_mode2_fps}.py`, `change_log/2026-11-29_17-20_part-cd-round3-blind-tests-and-bench-record.md`).

## What and why
Implements Mode 2 medication safety formatting (B-17), caps oversized camera captures (e.g. webcam 1920x1080) cleanly to requested 720p processing bounds in `run_live` (B-10), adds strict consent/hash/session-split manifest tooling (B-12), creates a Traditional Chinese synthetic fixture set & visual comparison generator, upgrades `eval/bench_mode2_fps.py` to emit immutable E0/E2 records, and executes the first real `paddleocr:chinese_cht` E0 denoiser comparisons across `median`, `bilateral`, and `nlm`.

## Evidence
| what | result | record ids | tier | split, n |
|---|---|---|---|---|
| `tests/mode2` + `tests/eval` in conda `findsee` | `417 passed in 2.71s` (0 failed, 0 skipped; Python 3.11.18, `numpy 2.3.5`, `opencv-contrib-python 4.10.0.84`, `paddleocr 3.7.0`) | `C-20261129T1720Z-gemini-9a4e/SESSION.md` | E0 | synthetic fixtures + fakes |
| Updated B-10 720p CPU `enhance()` bench (`1280x720`, `frames=300`, `warmup=30`) | `cataract`: median `20.90 ms`, p90 `26.28 ms`, `47.84 fps`; `amd`: median `24.29 ms`, p90 `31.08 ms`, `41.17 fps` | `20261129T173429Z_C_mode2-fps-synthetic` | E0 | synthetic card, n=300 |
| B-09 real PP-OCR (`cataract`, `paddleocr:chinese_cht`, `median` vs `bilateral` vs `nlm`) | `cer_original=0.000`, `cer_original_sim=0.417` (`small`: `0.917`); `cer_enhanced_sim`: `median=0.318` (`small=0.775`, `large=0.141`), **`bilateral=0.000`** (`small=0.050`), **`nlm=0.000`** (`small=0.050`) | `20261129T174212Z_C_mode2-ocr-cataract-denoisers` | E0 | synthetic zh-TW dev cards, n=6 (2 sessions) |
| B-09 real PP-OCR (`amd`, `paddleocr:chinese_cht`, `median` vs `bilateral` vs `nlm`) | `cer_original=0.000`, `cer_original_sim=0.000` (`small`: `0.242`); `cer_enhanced_sim`: **`median=0.668`** (`small=0.850`, `medium=0.727`, `large=0.386`, `improved_share=0.0`), **`bilateral=0.000`** (`small=0.000`, `small improved_share=1.0`), **`nlm=0.000`** (`small=0.050`, `small improved_share=1.0`) | `20261129T174846Z_C_mode2-ocr-amd-denoisers` | E0 | synthetic zh-TW dev cards, n=6 (2 sessions) |

## Key Finding (Proposal Review H5 Confirmed Quantitatively at E0)
On small synthetic Traditional Chinese text (`14-26 pt`, Gaussian noise `sigma=6.0`), `median` erodes thin strokes — most starkly before `amd`'s `binary_dark` adaptive threshold (`median` degraded CER from `0.000` to `0.668` overall / `0.850` small; `bilateral` restored `0.000` across all bands and eliminated adaptive-threshold background confetti alongside `nlm`). Real consented dev photos (`B-12`) are still required before freezing preset defaults for E1/E2.

## Rollback
Restore `src/findsee/mode2/{__init__,live}.py`, `eval/bench_mode2_fps.py`, `work/{BACKLOG,WORKBOARD}.md`, and `PROGRESS.md` to `1cc2da4`, and remove newly added Round 3 files.

## Platform coverage
Windows 10 Home 10.0.19045 (AMD64, conda `findsee`, CPU + Microsoft JhengHei `msjh.ttc`): `417/417` pytest pass, manifest validation pass, 4 visual PNGs rendered, 3 E0 records verified. Capped `720p` real webcam (`run_live`) re-run and macOS/Linux checks not yet executed.

## Comment discipline
Verified pure ASCII (`0` bytes `>= 128`) and thorough `CLAUDE.md` rule 1.4 comments/docstrings across all 11 Round 3 Python files.

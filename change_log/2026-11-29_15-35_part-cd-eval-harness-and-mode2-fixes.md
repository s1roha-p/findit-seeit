# 2026-11-29_15-35_part-cd-eval-harness-and-mode2-fixes — Part C fixes, Part D eval harness (PP-OCR), B-09 script & B-10 live webcam

- **Status:** STAGED (`317/317` tests pass in conda `findsee`; B-10 live webcam E1 & PP-OCR E0 smoke verified; uncommitted)
- **Agent / part:** gemini (lead `C-20261129T1535Z-gemini-5c9e`) + codex (Lane C4 `C-20261129T1535Z-codex-8a3f`) / C, D (`eval/` authorized by user)
- **Backlog id:** B-08, B-09, B-10, B-11 (review M1, M2, H5)
- **Commit(s):** uncommitted - branch `part-c/dual-orch-test`; user approves commits
- **Baseline:** `0a3077e` (`182 passed` in `tests/mode2`, E0 synthetic FPS `work/claude-main/C-20261122T1606Z-claude-0984/evidence/bench_mode2_fps_E0_20261122T1636Z.json`)

## Files
- `src/findsee/types.py` — handle huge Python `int` `OverflowError` in `_is_real_number` and fix NumPy float comment.
- `src/findsee/mode2/pipeline.py` — fix `_clahe_lab_l` docstring note and prevent `float32` overflow at extreme `blue_gain` in `_display_color_precomp`.
- `src/findsee/mode2/live.py` — add in-memory per-mode FPS/latency summary logging to `run_live`.
- `tests/mode2/test_presets.py`, `tests/mode2/test_pipeline.py` — regression tests for huge `int` and `blue_gain=1e40`.
- `docs/project/ORCHESTRATION_METHOD.md` — record verified Codex `gpt-6.2-sol` orchestrator/runner recipe and `t3_thread_send` (`freshContext: true`) thread-reuse note.
- `pyproject.toml`, `eval/__init__.py`, `eval/simulate.py`, `eval/records.py`, `eval/ocr.py` — Part D evaluation harness (`v1` cataract/AMD simulation, immutable record writer, PP-OCR adapter with `enable_mkldnn=False` CPU PIR workaround + CER).
- `tests/eval/test_ocr.py` — added 2 regression tests (alongside Codex C4 blind suite) verifying `enable_mkldnn=False` on v3 constructors and v2 `use_angle_cls` fallback.
- `requirements.txt`, `docs/project/ENVIRONMENT.md` — recorded verified 2026-11-29 `findsee` pins (`numpy==2.3.5`, `opencv-contrib-python==4.10.0.84`, `pillow==13.0.0`, `pytest==9.2.0`, `paddlepaddle==3.3.1`, `paddleocr==3.7.0`) and `.cache/paddlex/` (`PADDLE_PDX_CACHE_HOME`).
- `work/results/20261129T165300Z_C_mode2-live-webcam.json` — immutable E1 real-camera B-10 measurement (`763` frames, effective `1920x1080`).
- (Lane C4 by Codex MAIN: `eval/eval_mode2_ocr.py`, `tests/eval/test_*.py`, `change_log/2026-11-29_15-35_part-c-eval-tests-and-ocr-script.md`).

## What and why
Closes the three static audit findings in Part C, records the verified Codex orchestration recipe and thread-reuse guidance, adds in-memory summary metrics to `run_live` for real-camera B-10 measurement, builds and E0-verifies the Part D evaluation harness (`simulate`, `records`, `ocr` with PP-OCR `chinese_cht` and `enable_mkldnn=False`) alongside Codex MAIN's blind contract tests and `eval/eval_mode2_ocr.py` (B-09, B-11), and pins the verified `findsee` dependencies after `paddleocr` installation.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| `tests/mode2` + `tests/eval` in conda `findsee` | 182 passed (`tests/mode2` only) | 317 passed in 1.77s (0 failed, 0 skipped; Python 3.11.18, `numpy 2.3.5`, `opencv-contrib-python 4.10.0.84`, `pillow 13.0.0`, `pytest 9.2.0`, `paddlepaddle 3.3.1`, `paddleocr 3.7.0`, `paddlex 3.7.2`) | lead integration stdout (`C-20261129T1535Z-gemini-5c9e/SESSION.md`) | E0 | synthetic fixtures + fakes |
| E0 PP-OCR smoke (`eval.ocr.read_text`, `lang="chinese_cht"`) | `paddleocr` not installed; default oneDNN hit PIR `NotImplementedError` (`onednn_instruction.cc:118`) | Fixed with `enable_mkldnn=False`; `build_synthetic_frame(640, 360, seed=0)` -> `'FINDSEE MODE2 BENCH\nSYNTHETIC TEXT CARD\n0123456789 ABCDEFGH'`, `CER=0.0` (13.908s cold `read_text`; 5.803s warm `predict`) | `C-20261129T1535Z-gemini-5c9e/SESSION.md` (`.cache/paddlex/` cache) | E0 | synthetic text card, n=1 |
| `B-10` live webcam (`run_live`, cam 0) | E0 synthetic 720p only | effective 1920x1080 (req 1280x720): cataract 12.49 fps (enhance 55.71 ms), amd 12.40 fps (enhance 60.26 ms), raw 31.57 fps | `20261129T165300Z_C_mode2-live-webcam` | E1 | live webcam, n=763 |

## Interfaces touched
`eval/simulate.py`, `eval/records.py`, `eval/ocr.py`, and `eval/eval_mode2_ocr.py` implemented per `docs/project/ARCHITECTURE.md` and frozen in `work/gemini-main/C-20261129T1535Z-gemini-5c9e/LANES.md` section 1; authorized by user on 2026-11-29.

## Rollback
Restore modified Part C/doc/requirements/backlog/progress files to `0a3077e` and delete new `eval/`, `tests/eval/`, and `work/results/20261129T165300Z_C_mode2-live-webcam.json` files.

## Platform coverage
Windows 10 Home 10.0.19045 (AMD64, conda `findsee`, CPU + webcam index 0): `317/317` tests pass; E0 PP-OCR synthetic smoke passes (`CER=0.0`, `enable_mkldnn=False`); interactive B-10 webcam run succeeded (1920x1080 effective). macOS / Linux: untested.

## Comment discipline
Verified across all 14 modified/new Python files: 0 non-ASCII / disallowed control bytes, thorough docstrings and block/line/variable comments per `CLAUDE.md` rule 1.4.

## Notes / follow-ups
- `paddleocr==3.7.0` and `paddlepaddle==3.3.1` are now installed and E0-verified in conda `findsee` with `enable_mkldnn=False`; real Traditional Chinese medication photo evaluation awaits consented `data/` fixtures and manifest (`B-12`).
- Camera 0 ignored the 1280x720 `CAP_PROP_FRAME_*` request and delivered 1920x1080 (2.25x pixels vs 720p), reducing live loop throughput to ~12.4-12.5 fps; either cap resize before `enhance` or verify a native 720p camera / MJPG fourcc for B-10 E2.

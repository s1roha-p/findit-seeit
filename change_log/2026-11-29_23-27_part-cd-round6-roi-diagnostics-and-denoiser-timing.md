# 2026-11-29_23-27_part-cd-round6-roi-diagnostics-and-denoiser-timing — Round 6 ROI handoff, zero-PII diagnostics, denoiser timing benchmarks, demo guide, and Codex Astra T-5/T-6/T-7

- **Status:** STAGED
- **Agent / part:** gemini (lead `C-20261129T2327Z-gemini-e722`) + codex (Lane C8 `C-20261129T2327Z-codex-a9ce`) / C, D (`eval/`)
- **Backlog id:** B-08, B-09, B-10, B-11, B-12, T-5, T-6, T-7
- **Commit(s):** uncommitted - user commits
- **Baseline:** Round 5 staged (`596 passed`)

## Files
- `src/findsee/mode2/roi.py` & `src/findsee/mode2/__init__.py` — Added and exported `crop_box` and `enhance_roi` for Mode 1 -> Mode 2 `"放大看"` sighting-box handoff (bounds clamping, `pad_ratio` padding, edge-shifted `min_side`, `zoom_override`, optional `output_size` resizing, strict immutability).
- `eval/mode2_diagnostics.py` — Added zero-PII diagnostic tool (`compute_crop_box`, `measure_blue_clipping`, `measure_binary_speckle`, `diagnose_preset`, zero-write `main`) quantifying center-crop area, blue-channel saturation, luminance, and 8-connected `binary_dark` speckle components.
- `eval/bench_mode2_fps.py` — Added keyword-only `preset_override` on `benchmark_preset` and `--denoisers` CLI sweep (`<preset>:<denoiser>` keys, slug `mode2-fps-denoisers`), keeping existing defaults unchanged.
- `eval/bench_mode2_camera.py` — Added keyword-only `preset_overrides` on `benchmark_camera_stream` and `--denoise` CLI override (preserving exact `__all__` and 10-key schema, slug `mode2-camera-bench-<denoiser>`).
- `docs/project/MODE2_DEMO_GUIDE.md` — Part C/eval runbook covering conda `findsee` + `PYTHONPATH`, live/photo CLI, `"放大看"` API, eval CLI cheatsheet, and evidence rules.
- `work/results/20261129T234000Z_C_mode2-fps-denoisers.json` — E0 300-frame (+30 warmup) 720p synthetic CPU denoiser timing record (`none`, `median`, `bilateral`).
- `work/results/20261129T234201Z_C_mode2-fps-denoisers.json` — E0 60-frame (+10 warmup) 720p synthetic CPU denoiser timing record incl. `nlm`.
- `work/results/20261129T234219Z_C_mode2-camera-bench-median.json`, `20261129T234237Z_C_mode2-camera-bench-bilateral.json`, `20261129T234342Z_C_mode2-camera-bench-nlm.json` — E1 real camera 0 capped-720p (`1920x1080 -> 1280x720`, 60+10 frames, zero frames written) `raw` vs `amd` denoiser benchmarks.
- `work/gemini-main/C-20261129T2327Z-gemini-e722/evidence/{diagnostics_summary,ocr_ablations_e0}.json` — Zero-PII E0 diagnostics sweep and 5-arm synthetic PP-OCR one-factor ablation table.
- (Lane C8 by Codex MAIN `C-20261129T2327Z-codex-a9ce`: `eval/eval_mode2_ocr.py` 6 preset CLI overrides, blind tests `tests/mode2/test_roi.py`, `tests/eval/test_{mode2_diagnostics,bench_mode2_fps,bench_mode2_camera,eval_mode2_ocr}.py`, `docs/project/ARCHITECTURE.md` sync, `change_log/2026-11-29_23-27_part-cd-round6-blind-tests-and-ocr-overrides.md`).
- (Codex Astra RESEARCH ADVISOR `gpt-6.2-astra` in top-level parallel thread: `advisor/codex/reports/2026-11-30_{T5_binary-dark-speckle-and-strokes,T6_live-resampling-mtf-and-fps-tradeoff,T7_b12-dev-pilot-stop-go}.md`, `advisor/codex/advice.md` `A-007`–`A-009` + Main verification replies, `advisor/codex/tmp/check_t5_t7.py`).

## What and why
Closes key Part C pre-`B-12` engineering and analytical gaps before real data collection: wires the `"放大看"` ROI interface (`roi.py`), measures exact synthetic and live camera CPU latencies across all candidate denoisers (`median` and `bilateral` sustain ~31–32 fps live median on capped 720p while `nlm` drops to 1.44 fps / ~683 ms, reserving `nlm` for still-photo use), quantifies `median` vs `bilateral` binary speckle and blue-channel clipping (`diagnostics_summary.json`), adds single-factor CLI controls to `eval/eval_mode2_ocr.py`, documents the Part C demo workflow (`MODE2_DEMO_GUIDE.md`), and captures Codex Astra's `T-5`/`T-6`/`T-7` theory and dev-pilot stop/go rules.

## Evidence
| what | result | record / evidence path | tier | n |
|---|---|---|---|---|
| Full `pytest` suite (`findsee`) | `740 passed in 4.40s`, `ALL_ASCII_OK` | `C-20261129T2327Z-gemini-e722/SESSION.md` | E0 | n=740 (incl. 144 new blind tests) |
| 720p CPU FPS (`300+30`, `none/median/bilateral`) | `amd`: 47.56 / 51.33 / 51.01 fps; `cataract`: 79.44 / 66.54 / 64.48 fps | `20261129T234000Z_C_mode2-fps-denoisers` | E0 | 300 frames (+30 warmup) |
| 720p CPU FPS (`60+10`, incl. `nlm`) | `amd:nlm` 1.54 fps (`650.43 ms`), `cataract:nlm` 1.31 fps (`764.21 ms`) | `20261129T234201Z_C_mode2-fps-denoisers` | E0 | 60 frames (+10 warmup) |
| Camera 0 720p-cap `amd:median` | `raw 31.88 fps`, `amd 32.39 fps` (enhance `19.33 ms`, loop p90 `34.78 ms`) | `20261129T234219Z_C_mode2-camera-bench-median` | E1 | 60 frames (+10 warmup) |
| Camera 0 720p-cap `amd:bilateral` | `raw 31.40 fps`, `amd 30.81 fps` (enhance `20.67 ms`, loop p90 `41.63 ms`) | `20261129T234237Z_C_mode2-camera-bench-bilateral` | E1 | 60 frames (+10 warmup) |
| Camera 0 720p-cap `amd:nlm` | `raw 31.61 fps`, `amd 1.44 fps` (enhance `683.22 ms`, loop p90 `733.72 ms`) | `20261129T234342Z_C_mode2-camera-bench-nlm` | E1 | 60 frames (+10 warmup) |
| Zero-PII image diagnostics (`small_01/02`) | `amd` speckle share of fg: `median` 53.18%/51.72% vs `bilateral` 6.37%/6.21% vs `nlm` 1.69%/1.16%; `cataract` `blue_gain=1.3` saturates 99.3% blue px | `evidence/diagnostics_summary.json` | E0 | synthetic card + 6 fixtures |
| Single-factor E0 PP-OCR ablations | `amd+bilateral`: `3x` `small=0.0`, `plain` `small=0.05`, `2x` `small=0.9167`; `cataract`: `clahe 2.0` & `blue 1.0` both `small=0.05` | `evidence/ocr_ablations_e0.json` | E0 | 6 synthetic cards |
| Codex Astra `T-5`, `T-6`, `T-7` arithmetic | `check_t5_t7.py` + independent Python checks verified cleanly in `findsee` | `advisor/codex/tmp/check_t5_t7.py` | analytic | — |

## Interfaces touched
Per `work/gemini-main/C-20261129T2327Z-gemini-e722/LANES.md` §1 (`findsee.mode2.roi`, `findsee.mode2`, `eval/mode2_diagnostics.py`, `eval/bench_mode2_fps.py`, `eval/bench_mode2_camera.py`, `eval/eval_mode2_ocr.py`) and synchronized in `docs/project/ARCHITECTURE.md`.

## Rollback
Remove `src/findsee/mode2/roi.py`, `eval/mode2_diagnostics.py`, `docs/project/MODE2_DEMO_GUIDE.md`, `tests/mode2/test_roi.py`, `tests/eval/test_mode2_diagnostics.py`, Round 6 `work/results/*.json`, Round 6 session folders, Round 6 change logs, and `advisor/codex/reports/2026-11-30_T*.md`; restore `src/findsee/mode2/__init__.py`, `eval/{bench_mode2_fps,bench_mode2_camera,eval_mode2_ocr}.py`, `tests/eval/test_{bench_mode2_fps,bench_mode2_camera,eval_mode2_ocr}.py`, `docs/project/ARCHITECTURE.md`, `advisor/codex/{advice.md,memory/advisor-state.md}`, `PROGRESS.md`, and `work/{BACKLOG,WORKBOARD}.md` to Round 5 state.

## Platform coverage
Windows 10 Home (AMD64, i7-11370H, conda `findsee`, Python 3.11.18, NumPy 2.3.5, OpenCV 4.10.0, Pillow 13.0.0, PaddleOCR 3.7.0, camera 0): `740/740` pytest pass, E0/E1 denoiser throughput benchmarks pass, E0 diagnostics/OCR ablations pass.

## Comment discipline
Verified `0` non-ASCII bytes (`>= 128`) across every `.py` file under `src/`, `eval/`, and `tests/` (`ALL_ASCII_OK`), with docstrings and inline comments per `CLAUDE.md` rule 1.4.

## Open `Decision: USER` items
- **`A-001`:** Real-photo `bilateral` vs `median` default change awaits real `B-12` dev photos (`PRESETS` left unchanged).
- **`A-007` (`T-5`):** Approve supplemental paper-vs-ink `[10, 14)` deficit counts and `--sharpen 0.75` probe on first real AMD dev photos.
- **`A-008` (`T-6`):** Approve counterbalanced HighGUI-on capped-720p `median` vs `bilateral` timing check alongside `A-001`.
- **`A-009` (`T-7`):** Approve ordered 2-to-4-session real `B-12` dev pilot stop/go table (`B >= 0.50`, `V_small/sum >= 0.60`, geometry-specific `target_in_crop` audit) before real collection begins.

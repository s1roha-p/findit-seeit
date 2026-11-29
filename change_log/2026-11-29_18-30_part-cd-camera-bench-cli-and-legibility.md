# 2026-11-29_18-30_part-cd-camera-bench-cli-and-legibility — Round 4 camera 720p bench, Mode 2 CLI, B-14 legibility tool & Codex Astra T-2/T-3/T-1

- **Status:** STAGED
- **Agent / part:** gemini (lead `C-20261129T1830Z-gemini-4c2a`) + codex (Lane C6 `C-20261129T1830Z-codex-6d1f`) / C, D (`eval/`)
- **Backlog id:** B-09, B-10, B-14
- **Commit(s):** uncommitted - user commits
- **Baseline:** `de01852` (`417 passed`) & `20261129T165300Z_C_mode2-live-webcam`

## Files
- `eval/bench_mode2_camera.py` — Automated real-camera 720p throughput benchmark (`benchmark_camera_stream`, `main`), zero frames saved, strict ASCII JSON & opt-in `--write-record`.
- `src/findsee/mode2/cli.py` & `src/findsee/mode2/__main__.py` — Mode 2 demo CLI (`photo` and `live` subcommands, `build_preset_from_args`, `enhance_image_file`) with lazy `eval.ocr.read_text` + `B-17` medication disclaimer formatter.
- `eval/legibility.py` — B-14 human legibility eye-chart generator (`DEFAULT_FORM_A_LINES` / `DEFAULT_FORM_B_LINES`, `render_legibility_chart`), counterbalanced schedule (`make_reader_schedule`), and score aggregator (`summarize_legibility_scores`, `main`).
- `docs/project/ORCHESTRATION_METHOD.md` — Recorded user rule that research advisors (`Codex Astra RESEARCH ADVISOR` and `Claude Mythos RESEARCH ADVISOR`) always run as top-level parallel T3 threads (`t3_thread_launch` / `t3_thread_send`), not `delegate_task` subagents.
- `work/results/20261129T184841Z_C_mode2-camera-bench.json` — Real-camera E1 benchmark record (`camera_index=0`, `1920x1080` capped to `1280x720`, `frames=60`, `warmup=10`).
- `work/gemini-main/C-20261129T1830Z-gemini-4c2a/evidence/{legibility_cataract,legibility_amd}/` — E0 generated eye charts (`form_a_sim.png`, `form_b_enhanced_sim.png`, `answer_key.json`).
- (Lane C6 by Codex MAIN `C-20261129T1830Z-codex-6d1f`: `eval/eval_mode2_ocr.py` baseline OCR cache, `docs/project/ARCHITECTURE.md` sync, `tests/eval/test_{eval_mode2_ocr,bench_mode2_camera,legibility}.py`, `tests/mode2/test_cli.py`, `change_log/2026-11-29_18-30_part-cd-round4-blind-tests-ocr-cache-and-arch.md`).
- (Codex Astra RESEARCH ADVISOR `gpt-6.2-astra`: `advisor/codex/reports/2026-11-29_{T2_low-vision-precomp-hypotheses,T3_simulation-and-ocr-proxy,T1_mode2-statistical-design}.md` and `advisor/codex/advice.md` `A-001`–`A-006`).

## What and why
Completes the Round 4 Part C/D tooling and evaluation harness: automates real-camera capped-720p FPS verification (`B-10`), exposes a standalone CLI/module entry point for Mode 2 photo enhancement and live viewing, adds the B-14 eye-chart generator and legibility score aggregator, caches per-row baseline OCR calls in `compare_denoisers`, brings `docs/project/ARCHITECTURE.md` in sync with implemented modules (`CLAUDE.md` rule 5.13), and captures Codex Astra's pre-`B-12` statistical design and low-vision theory review.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| Full `pytest` suite (`findsee`) | `417 passed` (`de01852`) | `529 passed in 4.66s` (incl. 111 blind tests) | `C-20261129T1830Z-gemini-4c2a/SESSION.md` | E0 | synthetic + fakes, n=529 |
| Webcam `cataract` FPS (camera 0) | `12.49 fps` (`55.71 ms` enhance, 1080p) | `26.51 fps` (`23.05 ms` enhance, 720p cap) | `20261129T184841Z_C_mode2-camera-bench` | E1 | live camera 0, n=60 (+10 warmup) |
| Webcam `amd` FPS (camera 0) | `12.40 fps` (`60.26 ms` enhance, 1080p) | `23.67 fps` (`25.86 ms` enhance, 720p cap) | `20261129T184841Z_C_mode2-camera-bench` | E1 | live camera 0, n=60 (+10 warmup) |
| Webcam `raw` FPS (camera 0) | `31.57 fps` (1080p) | `32.04 fps` (`31.21 ms` loop, 720p cap) | `20261129T184841Z_C_mode2-camera-bench` | E1 | live camera 0, n=60 (+10 warmup) |
| `python -m findsee.mode2 photo --ocr` | n/a | exact zh-TW text + disclaimer (`PYTHONPATH=src;.`) | `C-20261129T1830Z-gemini-4c2a/SESSION.md` | E0 | synthetic `small_01.png`, n=1 |
| `eval/legibility.py` `generate` & `score` | n/a | 6-line charts rendered + `median_gain_pt: 8.0` | `C-20261129T1830Z-gemini-4c2a/evidence/` | E0 | synthetic charts + 1-row sample |

## Interfaces touched
Added frozen Round 4 contracts per `work/gemini-main/C-20261129T1830Z-gemini-4c2a/LANES.md` §1 (`eval/bench_mode2_camera.py`, `src/findsee/mode2/{cli,__main__}.py`, `eval/legibility.py`, `eval/eval_mode2_ocr.py` baseline caching) and synchronized `docs/project/ARCHITECTURE.md` (status and package layout).

## Rollback
Remove `eval/bench_mode2_camera.py`, `eval/legibility.py`, `src/findsee/mode2/{cli,__main__}.py`, the blind tests added in `tests/`, `work/results/20261129T184841Z_C_mode2-camera-bench.json`, and `work/gemini-main/C-20261129T1830Z-gemini-4c2a/`; restore `eval/eval_mode2_ocr.py`, `tests/eval/test_eval_mode2_ocr.py`, `docs/project/{ARCHITECTURE,ORCHESTRATION_METHOD}.md`, `PROGRESS.md`, and `work/{BACKLOG,WORKBOARD}.md` to `de01852`.

## Platform coverage
Windows 10 Home (AMD64, conda `findsee`, Python 3.11.18, NumPy 2.3.5, OpenCV 4.10.0, Pillow 13.0.0, PaddleOCR 3.7.0, camera 0): `529/529` pytest pass, E1 capped-720p webcam bench pass, CLI `photo --ocr` smoke pass (requires `PYTHONPATH=src;.` since `findsee` is not installed editable), `eval/legibility.py` smoke pass. macOS/Linux and `E2` (300-frame frozen preset) runs pending.

## Comment discipline
Verified `0` non-ASCII bytes (`>= 128`) across all 9 Round 4 Python files (`ALL_ASCII_OK`), with module/function docstrings and detailed inline comments per `CLAUDE.md` rule 1.4.

## Notes / follow-ups
- Visual inspection of `evidence/legibility_amd/form_b_enhanced_sim.png` confirms zero clipping at `3.0x` zoom (`margin_ratio=0.34`), and visually confirms the untuned `amd` draft preset (`median`) erodes thin strokes and amplifies `noise_sigma=4.0` speckles into yellow dots on black.
- Codex Astra (`T-2`/`T-3`/`T-1`) numbers were independently verified in conda `findsee`; open entries `A-001`–`A-006` are triaged in `advisor/codex/advice.md`. Specifically, **`A-003`** (`Decision: USER`) flags that `eval/legibility.py generate` only writes `form_a_sim.png` and `form_b_enhanced_sim.png` (missing odd-reader reverse-paired `form_b_sim.png` and `form_a_enhanced_sim.png`), and **`A-005`** (`Decision: USER`) proposes zero-PII audit fields (`ref_len`, `edit_distance`, `target_in_crop`, viewing geometry, actual form/order, missing vs unreadable reason) before `B-12`/`B-14` collection.

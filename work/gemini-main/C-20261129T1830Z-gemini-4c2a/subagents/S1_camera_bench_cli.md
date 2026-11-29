# Runner Brief `G3-S1` — Real-Camera 720p Bench (`B-10`) & Mode 2 Demo CLI

- **Parent session:** `C-20261129T1830Z-gemini-4c2a` (Gemini MAIN lead)
- **Contract source:** Read `work/gemini-main/C-20261129T1830Z-gemini-4c2a/LANES.md` sections 1.1, 1.2, and 2, plus `src/findsee/mode2/{live.py,presets.py,pipeline.py,safety.py}`, `src/findsee/types.py`, `eval/records.py`, and `eval/eval_mode2_ocr.py`.
- **Write scope (strict):**
  1. Create `eval/bench_mode2_camera.py`
  2. Create `src/findsee/mode2/cli.py`
  3. Create `src/findsee/mode2/__main__.py`
- **Hard constraints:**
  - Pure ASCII in all Python files (`b < 128`).
  - Full `CLAUDE.md` rule 1.4 comment/docstring discipline.
  - Edit-only runner: do NOT run pytest, python, git, installs, or touch outside the 3 paths above.
  - Note for `benchmark_camera_stream`: do NOT inject extra `clock()` calls via `FpsMeter(clock=clock)` inside timed frames; call `clock()` strictly for `[t0, (e0, e1 for non-"raw"), t1]` so injected test clocks see exact expected calls! Derive `fps_text` cleanly from `loop_ms_samples[-1]` when `draw_overlay=True` (via `_status_text` / `draw_status`). Ensure `capture.release()` is ALWAYS called in `main`'s `finally` block. Include standalone `sys.path` bootstrap in `eval/bench_mode2_camera.py`.
  - Note for `cli.py`: reuse `make_custom`, `get_preset`, `enhance`, `run_live`, `format_ocr_output`, and lazy `eval.ocr.read_text` ONLY when `ocr_lang is not None or ocr_backend is not None`.
- **Hand-back report:** List the 3 created files, exported symbols, edge cases checked, and confirm `0` bytes `>= 128`.

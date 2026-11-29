# Round 4 Lane Contract & Write-Set Freeze (`C-20261129T1830Z-gemini-4c2a`)

- **Lead orchestrator:** Gemini MAIN `C-20261129T1830Z-gemini-4c2a` (Part C + user-authorized Part D `eval/`)
- **Peer orchestrator:** Codex MAIN `C-20261129T1830Z-codex-6d1f` (reused standing thread `mcp:launch:02eba735a4ba0e2eb814637d1c695d32eab8aacdf88ce60db4cdebfc449bfa95`, `freshContext: true`)
- **Blind-room rule (`docs/project/ORCHESTRATION_METHOD.md`):** Codex Lane C6 builds tests for `bench_mode2_camera`, `mode2.cli`, and `legibility` strictly from §1 below without inspecting Lane G3's implementations, and edits only `eval/eval_mode2_ocr.py`, `docs/project/ARCHITECTURE.md`, tests, and C6 coordination docs.

## §1. Frozen Public Interfaces & Invariants

All new/edited Python files MUST be strictly ASCII (`b < 128`, using `\uXXXX` escapes for Traditional Chinese literals), include standalone `sys.path` bootstrap (`_REPO_ROOT / "src"`, `_REPO_ROOT`) in standalone `eval/` scripts, and follow `CLAUDE.md` rule 1.4 comment/docstring discipline.

### 1.1 `eval/bench_mode2_camera.py` (Backlog B-10 automated real-camera throughput bench; zero frames written)
- `__all__ = ["DEFAULT_MODES", "benchmark_camera_stream", "main"]`
- `DEFAULT_MODES: tuple[str, ...] = ("raw", "cataract", "amd")`
- `benchmark_camera_stream(capture, *, modes: Sequence[str] = DEFAULT_MODES, warmup: int = 10, frames: int = 60, max_width: int = 1280, max_height: int = 720, cap_to_requested: bool = True, draw_overlay: bool = True, clock: Callable[[], float] = time.perf_counter) -> dict[str, object]`:
  - Validation before touching `capture`:
    - `modes`: reject bare `str`/`bytes`/`bytearray`, empty sequence, duplicate mode names, or any entry not equal to `"raw"` or a key in `PRESETS` (`ValueError`).
    - `warmup`: `int` (not `bool`) `>= 0` (`ValueError`).
    - `frames`: `int` (not `bool`) `>= 1` (`ValueError`).
    - `max_width`, `max_height`: `int` (not `bool`) `>= 8` (`ValueError`).
    - `cap_to_requested`, `draw_overlay`: `bool` (`TypeError`).
  - For each `mode` in `modes`:
    - Run `warmup` untimed iterations, then `frames` timed iterations.
    - Each timed iteration executes: `t0 = clock()`, `ok, frame = capture.read()` (if `not ok or frame is None`, raise `RuntimeError` immediately — no silent retry or fallback), compute `raw_w, raw_h` (`_validate_image`), cap with `fit_frame_size(frame, max_width, max_height)` if `cap_to_requested and (raw_w > max_width or raw_h > max_height)`, measure `e0 = clock(); out = enhance(proc, preset); e1 = clock()` for non-`"raw"` modes (`enhance_ms = (e1 - e0) * 1000.0`), run `draw_status(out, ...)` in memory if `draw_overlay` is `True` (without extra `clock()` calls), and record `t1 = clock()`, `loop_ms = (t1 - t0) * 1000.0`. (Warmup iterations also call `capture.read()` and run the exact same pipeline without reading `clock()`, raising `RuntimeError` on failed reads.)
    - Mode metrics entry:
      `{"mode": mode, "frames": frames, "loop_n": frames, "loop_median_ms": loop_median_ms, "loop_p90_ms": loop_p90_ms, "loop_fps": loop_fps, "enhance_median_ms": enhance_median_ms, "enhance_p90_ms": enhance_p90_ms, "capture_size": [cap_w, cap_h], "process_size": [proc_w, proc_h]}`
      where `loop_fps = (1000.0 / loop_median_ms) if loop_median_ms > 0.0 else None`, and `enhance_median_ms`/`enhance_p90_ms` are `None` for `"raw"`.
  - Return `{"modes": per_mode_dict, "total_frames": len(modes) * frames, "cap_to_requested": cap_to_requested, "draw_overlay": draw_overlay, "capture_size": [cap_w, cap_h], "process_size": [proc_w, proc_h]}`.
- `main(argv: list[str] | None = None, *, results_dir: Path | str | None = None) -> int`:
  - Arguments: `--camera-index` (int, default `0`), `--width` (int `>= 8`, default `1280`), `--height` (int `>= 8`, default `720`), `--frames` (int `>= 1`, default `60`), `--warmup` (int `>= 0`, default `10`), `--modes` (comma-separated string, default `"raw,cataract,amd"`), `--no-cap` (`action="store_true"`), `--no-overlay` (`action="store_true"`), `--tier` (`choices=("E0", "E1", "E2")`, default `"E1"`), `--write-record` (`action="store_true"`).
  - If `args.tier == "E2"`: require `args.frames >= 300`, `args.warmup >= 30`, `args.width == 1280`, `args.height == 720` (`parser.error`).
  - Opens camera via `open_camera(args.camera_index, args.width, args.height)`, guarantees `capture.release()` in `finally`.
  - Default (no `--write-record`): writes zero files to disk; `output["record_id"] = None`, `output["record_id_reason"] = "--write-record not passed"`.
  - With `--write-record`: calls `eval.records.make_record_id("C", "mode2-camera-bench")` and `write_record(..., results_dir=results_dir)` (`part="C"`, `tier=args.tier`, `runs=1`, `metrics=summary["modes"]`), sets `record_id` and `record_path`.
  - Prints ASCII JSON (`ensure_ascii=True`, `allow_nan=False`), returns `0`.
- **Unspecified (do not assert):** Exact wording of `RuntimeError`/`ValueError` messages or `capture.read()` fake pixel patterns beyond returning valid BGR `uint8` shapes.

### 1.2 `src/findsee/mode2/cli.py` + `src/findsee/mode2/__main__.py` (Mode 2 Demo CLI)
- `__all__ = ["build_preset_from_args", "enhance_image_file", "main"]`
- `build_preset_from_args(preset: Preset | str, *, zoom: float | None = None, clahe_clip: float | None = None, sharpen_amount: float | None = None, display: str | None = None, denoise: str | None = None, blue_gain: float | None = None, name: str = "custom") -> Preset`:
  - Resolve `preset`: `str` -> `get_preset(preset)` (`KeyError` on unknown); `Preset` -> keep; else `TypeError`.
  - If all 6 override arguments are `None`: return resolved `Preset` unchanged (preserving its own `name`).
  - Otherwise build via `make_custom(base, zoom=zoom, clahe_clip=clahe_clip, sharpen_amount=sharpen_amount, display=display, name=name)` and apply any non-`None` `denoise` / `blue_gain` via `dataclasses.replace` (`ValueError` on invalid override values).
- `enhance_image_file(input_path: Path | str, output_path: Path | str, preset: Preset | str, *, ocr_lang: str | None = None, ocr_backend: Callable[[np.ndarray], str] | None = None, include_disclaimer: bool = True) -> dict[str, object]`:
  - Reject non-`bool` `include_disclaimer` (`TypeError`); resolve `preset` (`KeyError` / `TypeError`).
  - Missing `input_path` -> `FileNotFoundError`; decode via `np.fromfile` + `cv2.imdecode`, empty or undecodable -> `ValueError`.
  - Run `enhanced = enhance(image, resolved)`.
  - Verify output extension encodes cleanly via `cv2.imencode(suffix or ".png", enhanced)` (`ValueError` if OpenCV fails/unsupported extension) before creating parent dirs and writing `Path(output_path).write_bytes(...)`.
  - When `ocr_lang is not None or ocr_backend is not None`: lazily import `eval.ocr.read_text`, call `read_text(enhanced, lang=ocr_lang or "chinese_cht", backend=ocr_backend)`, format through `findsee.mode2.safety.format_ocr_output(raw_text, include_disclaimer=include_disclaimer)`. Otherwise set `ocr_text = None` and `disclaimer_included = False`.
  - Return `{"input": str(in_path), "output": str(out_path), "preset": resolved.name, "shape": list(enhanced.shape), "ocr_text": formatted_or_none, "disclaimer_included": bool((ocr_lang is not None or ocr_backend is not None) and include_disclaimer)}`.
- `main(argv: list[str] | None = None) -> int`:
  - Subcommands:
    - `photo --input PATH --output PATH [--preset NAME] [--zoom FLOAT] [--clahe-clip FLOAT] [--sharpen FLOAT] [--display MODE] [--denoise METHOD] [--blue-gain FLOAT] [--ocr] [--ocr-lang LANG] [--no-disclaimer]`: builds preset via `build_preset_from_args`, calls `enhance_image_file` (passing `ocr_lang=(args.ocr_lang or "chinese_cht") if (args.ocr or args.ocr_lang is not None) else None`, `include_disclaimer=not args.no_disclaimer`), prints ASCII JSON (`ensure_ascii=True`), returns `0`.
    - `live [--camera-index INT] [--preset NAME] [--width INT] [--height INT] [--zoom FLOAT] [--clahe-clip FLOAT] [--sharpen FLOAT] [--display MODE] [--denoise METHOD] [--blue-gain FLOAT] [--no-cap]`: builds preset via `build_preset_from_args`, calls `run_live(camera_index=args.camera_index, preset=built, width=args.width, height=args.height, cap_to_requested=not args.no_cap)`, returns `0`.
- `src/findsee/mode2/__main__.py`: invokes `raise SystemExit(main())` from `findsee.mode2.cli`.
- **Unspecified (do not assert):** Exact CLI help formatting or `SystemExit(2)` vs exception class on missing file inside `main` beyond raising non-zero / documented errors from Python API functions.

### 1.3 `eval/legibility.py` (Part D B-14 human legibility test sheet generator & score aggregator)
- `__all__ = ["DEFAULT_FONT_SIZES", "DEFAULT_FORM_A_LINES", "DEFAULT_FORM_B_LINES", "make_reader_schedule", "main", "render_legibility_chart", "summarize_legibility_scores"]`
- `DEFAULT_FONT_SIZES: tuple[int, ...] = (28, 24, 20, 16, 13, 10)`
- `DEFAULT_FORM_A_LINES: tuple[str, ...]` & `DEFAULT_FORM_B_LINES: tuple[str, ...]`: 6-element tuples of distinct synthetic Traditional Chinese phrases (ASCII `\uXXXX` escapes, zero overlap between Form A and Form B lines).
- `make_reader_schedule(reader_ids: Sequence[str], *, conditions: Sequence[str] = ("cataract", "amd")) -> list[dict[str, object]]`:
  - Validate (`ValueError`): `reader_ids` is non-empty `Sequence` (not bare `str`/`bytes`/`bytearray`), every entry is non-empty stripped `str`, no duplicates; `conditions` is non-empty `Sequence` (not bare `str`/`bytes`/`bytearray`), every entry in `SUPPORTED_CONDITIONS`.
  - For each `idx, reader_id` and each `condition`: even `idx` uses `order="sim_first", sim_form="A", enhanced_form="B"`; odd `idx` uses `order="enhanced_first", sim_form="B", enhanced_form="A"`.
- `render_legibility_chart(lines: Sequence[str], *, font_sizes: Sequence[int] = DEFAULT_FONT_SIZES, width: int = 960, height: int = 540, noise_sigma: float = 4.0, seed: int = 0, font_name: str | None = None, margin_ratio: float = 0.25) -> np.ndarray`:
  - Validate (`ValueError`): `lines` and `font_sizes` are non-empty equal-length sequences (not `str`/`bytes`/`bytearray`); every line is non-empty stripped `str`; every font size is `int` (not `bool`) `>= 8` and non-increasing (`font_sizes[i] >= font_sizes[i + 1]`); `width >= 64` and `height >= 64` (`int`, not `bool`); finite `noise_sigma >= 0.0` (not `bool`); `seed` (`int`, not `bool`); finite `0.0 <= margin_ratio < 0.45` (not `bool`).
  - Explicit `font_name` loads `ImageFont.truetype(font_name, ...)` (`OSError`/`ValueError` if missing); `None` probes `DEFAULT_CJK_FONT_CANDIDATES` then falls back to `ImageFont.load_default()`.
  - Returns deterministic contiguous `(height, width, 3)` BGR `uint8` array.
- `summarize_legibility_scores(entries: Sequence[Mapping[str, object]]) -> dict[str, object]`:
  - Validate (`ValueError`): `entries` is `Sequence` (not `str`/`bytes`/`bytearray`); each entry is `Mapping` with non-empty stripped `str` `reader_id`, `condition in SUPPORTED_CONDITIONS`, `order in ("sim_first", "enhanced_first")`, `smallest_sim_pt` is `None` or finite real `> 0` (not `bool`), `smallest_enhanced_pt` is `None` or finite real `> 0` (not `bool`).
  - Output schema:
    `{"overall": summary_block, "by_condition": {cond: block_or_none for cond in SUPPORTED_CONDITIONS}}`
    where `summary_block` has keys `n`, `n_paired`, `median_sim_pt`, `median_enhanced_pt`, `median_gain_pt`, `improved_share`, `unreadable_sim`, `unreadable_enhanced` (with `gain_pt = smallest_sim_pt - smallest_enhanced_pt`, `improved = smallest_enhanced_pt < smallest_sim_pt`, `None` when no numeric observations exist — never `0`; `by_condition[cond]` is `None` if zero entries match `cond`).
- `main(argv: list[str] | None = None, *, results_dir: Path | str | None = None) -> int`:
  - `generate --condition COND --preset PRESET --out-dir DIR [--simulate-version v1] [--seed 0]`: generates `form_a_sim.png` (Form A rendered with `margin_ratio=0.34`, simulated directly), `form_b_enhanced_sim.png` (Form B rendered with `margin_ratio=0.34`, enhanced with `preset` then simulated), and `answer_key.json` inside `out-dir`; prints ASCII JSON (`ensure_ascii=True`).
  - `score --input PATH [--tier E0|E1|E2] [--write-record]`: loads UTF-8 JSON array from `--input`, validates & summarizes via `summarize_legibility_scores`, prints ASCII JSON `{"summary": ..., "record_id": ...}`, and with `--write-record` writes immutable `part="D"`, `tier=args.tier`, `slug="mode2-legibility"` record via `eval.records.write_record`.

### 1.4 `eval/eval_mode2_ocr.py` Baseline Cache & `docs/project/ARCHITECTURE.md` Sync (owned by Codex Lane C6)
- Inside `eval/eval_mode2_ocr.py:compare_denoisers`: decode `original` once, run `read_text(original, ...)` once, run `simulate(original, condition, simulate_version)` + `read_text(original_sim, ...)` once per manifest row, and reuse those cached `cer_original` / `cer_original_sim` values across all denoiser variants (so `K` denoisers on `N` rows issue `(2 + K) * N` OCR calls instead of `3 * K * N`). Keep `evaluate_preset(...)` standalone behavior and all output schemas/values bit-for-bit identical!
- Update `docs/project/ARCHITECTURE.md` Status header and Package layout (`src/findsee/mode2/` and `eval/`) to match actual implemented modules per `CLAUDE.md` rule 5.13, without changing planned Part A/B contracts.

## §2. Disjoint Write Sets

- **Lane G3 (Gemini lead + runners `G3-S1`, `G3-S2`):**
  - `G3-S1`: `eval/bench_mode2_camera.py`, `src/findsee/mode2/cli.py`, `src/findsee/mode2/__main__.py`
  - `G3-S2`: `eval/legibility.py`
  - Lead integration/E0/E1/checkpoint: `work/results/**`, `work/gemini-main/C-20261129T1830Z-gemini-4c2a/**`, `change_log/2026-11-29_18-30_part-cd-camera-bench-cli-and-legibility.md`, `PROGRESS.md`, `work/BACKLOG.md`, `work/WORKBOARD.md`
- **Lane C6 (Codex peer `C-20261129T1830Z-codex-6d1f`):**
  - `eval/eval_mode2_ocr.py`, `docs/project/ARCHITECTURE.md`
  - `tests/eval/test_eval_mode2_ocr.py`, `tests/eval/test_bench_mode2_camera.py`, `tests/mode2/test_cli.py`, `tests/eval/test_legibility.py`
  - `work/codex-main/C-20261129T1830Z-codex-6d1f/**`
  - `change_log/2026-11-29_18-30_part-cd-round4-blind-tests-ocr-cache-and-arch.md`
  - Last cell of C6 row in `work/WORKBOARD.md` (optional; lead releases)

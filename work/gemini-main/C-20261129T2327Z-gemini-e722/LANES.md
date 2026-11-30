# Round 6 Lane Contract & Write-Set Freeze (`C-20261129T2327Z-gemini-e722`)

- **Lead orchestrator:** Gemini MAIN `C-20261129T2327Z-gemini-e722` (Part C + user-authorized Part D `eval/`)
- **Peer orchestrator:** Codex MAIN `C-20261129T2327Z-codex-a9ce` (reused standing thread `mcp:launch:02eba735a4ba0e2eb814637d1c695d32eab8aacdf88ce60db4cdebfc449bfa95`, `freshContext: true`)
- **Blind-room rule (`docs/project/ORCHESTRATION_METHOD.md`):**
  - Codex Lane C8 (`eval/eval_mode2_ocr.py`, blind tests, `ARCHITECTURE.md`) MUST NOT inspect `G5-S1` or `G5-S2` files (`src/findsee/mode2/roi.py`, `src/findsee/mode2/__init__.py`, `eval/mode2_diagnostics.py`, `eval/bench_mode2_fps.py`, `eval/bench_mode2_camera.py`) while writing blind tests.
  - Runners `G5-S1` and `G5-S2` MUST NOT inspect any `tests/` files, run shell commands/tests, or spawn subagents.

## §1. Frozen Public Interfaces & Invariants

All new/edited Python files MUST be strictly pure ASCII (`b < 128`, using `\uXXXX` escapes where non-ASCII text is needed), include standalone `sys.path` bootstrap (`_REPO_ROOT / "src"`, `_REPO_ROOT`) in `eval/` scripts, and follow `CLAUDE.md` rule 1.4 module/function docstrings plus detailed inline comments on every block, line, and variable.

### 1.1 `src/findsee/mode2/roi.py` + `src/findsee/mode2/__init__.py` (Mode 1 -> Mode 2 `"放大看"` handoff helper)
- `findsee.mode2.roi` exports `__all__ = ["crop_box", "enhance_roi"]`.
- `findsee.mode2.__init__` re-exports `"crop_box"` and `"enhance_roi"` in `__all__` alongside all 7 existing exports (`MEDICATION_DISCLAIMER`, `MEDICATION_DISCLAIMER_ASCII`, `PRESETS`, `enhance`, `format_ocr_output`, `get_preset`, `make_custom`).
- `crop_box(image: np.ndarray, box: Sequence[int], *, pad_ratio: float = 0.15, min_side: int = 8) -> tuple[np.ndarray, tuple[int, int, int, int]]`:
  - Validates `image` via `findsee.mode2.pipeline._validate_image(image)` (`ValueError` on non-ndarray, non-uint8, wrong shape, or side `< 8`). Input `image` is never mutated.
  - Validates `box`: must be a `Sequence` (excluding `str`, `bytes`, `bytearray`) of length 4 where every element is an `int` (excluding `bool`), with `x1 < x2` and `y1 < y2`, and intersecting `[0, W) x [0, H)` (`x2 > 0 and y2 > 0 and x1 < W and y1 < H`); otherwise raises `ValueError`.
  - Validates `pad_ratio`: finite `int | float` (excluding `bool`) `>= 0.0`, else raises `ValueError`.
  - Validates `min_side`: `int` (excluding `bool`) `>= 8` and `min_side <= min(H, W)`, else raises `ValueError`.
  - Computes clamped box `(cx1, cy1, cx2, cy2) = (max(0, x1), max(0, y1), min(W, x2), min(H, y2))`, `bw = cx2 - cx1`, `bh = cy2 - cy1`, `pad_x = int(round(bw * pad_ratio))`, `pad_y = int(round(bh * pad_ratio))`.
  - Expands and clamps to frame bounds: `rx1 = max(0, cx1 - pad_x)`, `rx2 = min(W, cx2 + pad_x)`, `ry1 = max(0, cy1 - pad_y)`, `ry2 = min(H, cy2 + pad_y)`.
  - Enforces minimum cropped side `min_side` on each axis: if `rx2 - rx1 < min_side`, let `need = min_side - (rx2 - rx1)`, `add_left = need // 2`, `add_right = need - add_left`, `rx1 -= add_left`, `rx2 += add_right`; if `rx1 < 0`: `rx2 = min(W, rx2 - rx1); rx1 = 0`; if `rx2 > W`: `rx1 = max(0, rx1 - (rx2 - W)); rx2 = W`. Same symmetrically on y-axis against `H`.
  - Returns `(crop, (int(rx1), int(ry1), int(rx2), int(ry2)))` where `crop = np.ascontiguousarray(image[ry1:ry2, rx1:rx2]).copy()` (BGR `uint8`, `crop.shape == (ry2 - ry1, rx2 - rx1, 3)`).
- `enhance_roi(image: np.ndarray, box: Sequence[int], preset: Preset | str, *, pad_ratio: float = 0.15, zoom_override: float | None = None, output_size: tuple[int, int] | None = None) -> tuple[np.ndarray, tuple[int, int, int, int]]`:
  - Validates `preset` via `findsee.mode2.pipeline._resolve_preset(preset)` (`KeyError` for unknown string, `TypeError` otherwise).
  - If `zoom_override is not None`: builds `effective_preset = dataclasses.replace(resolved, zoom=zoom_override)` (`ValueError` if invalid zoom, e.g. `<= 0` or `< 1.0`, `bool`, `NaN`, `inf`). Otherwise `effective_preset = resolved`.
  - Validates `output_size` before cropping: must be `None` or a non-`str`/`bytes`/`bytearray` `Sequence` of length 2 containing `(out_w, out_h)` where both are `int` (excluding `bool`) `>= 8`; otherwise raises `ValueError`.
  - Crops with `crop, clamped_box = crop_box(image, box, pad_ratio=pad_ratio, min_side=8)` and runs `enhanced = enhance(crop, effective_preset)`.
  - If `output_size is not None` and `(enhanced.shape[1], enhanced.shape[0]) != (out_w, out_h)`: resizes using `cv2.INTER_CUBIC` when upscaling (`out_w > enhanced.shape[1] or out_h > enhanced.shape[0]`) else `cv2.INTER_AREA`, ensuring a contiguous BGR `uint8` array of shape `(out_h, out_w, 3)`.
  - Returns `(enhanced, clamped_box)`. Input `image` is never mutated.

### 1.2 `eval/mode2_diagnostics.py` (Zero-PII image & pipeline diagnostics for `T-2` §3)
- Standalone `sys.path` bootstrap (`_REPO_ROOT / "src"`, `_REPO_ROOT`).
- `__all__ = ["compute_crop_box", "measure_blue_clipping", "measure_binary_speckle", "diagnose_preset", "main"]`.
- `compute_crop_box(height: int, width: int, zoom: float) -> dict[str, object]`:
  - Validates `height` and `width` as non-bool `int >= 8` (`ValueError`) and `zoom` via `_is_real_number(zoom)` and `zoom >= 1.0` (`ValueError`).
  - Mirrors `pipeline._crop_center`: if `zoom == 1.0`: `crop_h, crop_w, top, left = height, width, 0, 0`; else `crop_h = max(1, round(height / zoom))`, `crop_w = max(1, round(width / zoom))`, `top = (height - crop_h) // 2`, `left = (width - crop_w) // 2`.
  - Returns `{"top": top, "left": left, "bottom": top + crop_h, "right": left + crop_w, "crop_height": crop_h, "crop_width": crop_w, "area_fraction": float((crop_h * crop_w) / (height * width))}`.
- `measure_blue_clipping(image: np.ndarray, blue_gain: float) -> dict[str, object]`:
  - Validates `image` via `_validate_image` and `blue_gain` (`_is_real_number(blue_gain)` and `blue_gain >= 1.0`, else `ValueError`).
  - Uses exact `pipeline._display_color_precomp` arithmetic on blue plane `B = image[..., 0]`: `effective_gain = float(min(blue_gain, 255.0))`, `b_out = np.clip(np.rint(B.astype(np.float32) * np.float32(effective_gain)), 0, 255).astype(np.uint8)`, `threshold = 255.0 / float(blue_gain)`.
  - Returns `{"blue_gain": float(blue_gain), "clip_threshold_input": threshold, "input_at_or_above_threshold_share": float(np.mean(B >= threshold)), "output_saturated_255_share": float(np.mean(b_out == 255)), "mean_blue_before": float(np.mean(B)), "mean_blue_after": float(np.mean(b_out))}`.
- `measure_binary_speckle(binary_bgr: np.ndarray, *, max_speckle_area_px: int = 16) -> dict[str, object]`:
  - Validates `binary_bgr` via `_validate_image` and `max_speckle_area_px` as non-bool `int >= 1` (`ValueError`).
  - `fg_mask = np.all(binary_bgr == np.array(BINARY_FOREGROUND_BGR, dtype=np.uint8), axis=2)`, `bg_mask = np.all(binary_bgr == np.array(BINARY_BACKGROUND_BGR, dtype=np.uint8), axis=2)`, `is_strict_binary_dark = bool(np.all(fg_mask | bg_mask))`.
  - Runs `num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(fg_mask.astype(np.uint8), connectivity=8)`.
  - Total components = `max(0, int(num_labels - 1))`; component areas `areas = stats[1:, cv2.CC_STAT_AREA]` (when `total_components > 0`); speckle components have `area <= max_speckle_area_px`.
  - Returns `{"is_strict_binary_dark": is_strict_binary_dark, "foreground_share": float(fg_pixels / total_pixels), "foreground_pixels": int(fg_pixels), "total_components": int(total_components), "speckle_components": int(speckle_components), "speckle_pixels": int(speckle_pixels), "speckle_pixel_share_of_fg": (float(speckle_pixels / fg_pixels) if fg_pixels > 0 else None), "max_speckle_area_px": int(max_speckle_area_px)}`.
- `diagnose_preset(image: np.ndarray, preset: Preset | str, *, max_speckle_area_px: int = 16) -> dict[str, object]`:
  - Validates `image`, resolves `preset` (`KeyError` / `TypeError`), validates `max_speckle_area_px` (`int >= 1`, not `bool`, else `ValueError`).
  - Computes `enhanced = enhance(image, resolved)`. Computes grayscale luminance (`cv2.cvtColor(..., cv2.COLOR_BGR2GRAY)`) mean/std for `image` and `enhanced`.
  - If `resolved.display == "color_precomp"`: computes `plain_out = enhance(image, dataclasses.replace(resolved, display="plain"))` and sets `blue_clipping = measure_blue_clipping(plain_out, resolved.blue_gain)`, else `None`.
  - If `resolved.display == "binary_dark"`: sets `binary_speckle = measure_binary_speckle(enhanced, max_speckle_area_px=max_speckle_area_px)`, else `None`.
  - Returns `{"preset": resolved.name, "preset_config": dataclasses.asdict(resolved), "input_shape": [int(image.shape[0]), int(image.shape[1]), 3], "crop_box": compute_crop_box(int(image.shape[0]), int(image.shape[1]), float(resolved.zoom)), "luma_mean_in": float(...), "luma_std_in": float(...), "luma_mean_out": float(...), "luma_std_out": float(...), "blue_clipping": blue_clipping, "binary_speckle": binary_speckle}`.
- `main(argv: list[str] | None = None) -> int`:
  - Mutually exclusive required input group: `--image <Path>` (read via `np.fromfile` + `cv2.imdecode`, exit nonzero cleanly on missing/bad file) OR `--synthetic-card` (render via `eval.mode2_visuals.render_synthetic_card(DEFAULT_DIAGNOSTIC_LINES, seed=args.seed, font_size=args.font_size, margin_ratio=0.34)`).
  - Options: `--seed` (int, default 0), `--font-size` (int, default 24), `--preset` (default `"amd"`), `--denoisers` (comma-separated unique names from `DENOISE_METHODS`), `--zoom`, `--clahe-clip`, `--sharpen`, `--display`, `--denoise`, `--blue-gain`, `--max-speckle-area` (int >= 1, default 16). Combining `--denoise` with `--denoisers` raises `parser.error(...)`.
  - Invalid preset overrides / `--denoisers` / `--max-speckle-area` raise `parser.error(...)` (nonzero `SystemExit`).
  - Writes ZERO files; prints strict ASCII JSON (`ensure_ascii=True, allow_nan=False`): without `--denoisers`, `{"source": ..., "diagnostics": diagnose_preset(...)}`; with `--denoisers`, `{"source": ..., "denoisers": [...], "diagnostics": {d: diagnose_preset(image, replace(built, denoise=d), max_speckle_area_px=...) for d in denoisers}}`.

### 1.3 `eval/bench_mode2_fps.py` (`preset_override` & `--denoisers`)
- Preserves ALL existing defaults, `__all__` (or module surface), stdout keys, and `record` structure 100% unchanged when `--denoisers` is omitted.
- `benchmark_preset(frame: np.ndarray, preset_name: str, warmup: int, frames: int, *, preset_override: Preset | None = None) -> dict[str, object]`:
  - When `preset_override is None`, resolves `get_preset(preset_name)` as before.
  - When `preset_override is not None`, validates `isinstance(preset_override, Preset)` (else `TypeError`), validates `isinstance(preset_name, str) and preset_name.strip()` (`ValueError`), runs warmup/timed loop using `preset_override`, and returns `"preset": preset_name`, `"preset_config": dataclasses.asdict(preset_override)`, `"median_ms"`, `"p90_ms"`, `"fps"`.
- CLI `--denoisers` (str, default `None`): comma-separated denoiser names. Parsed and validated BEFORE `build_synthetic_frame`: must be non-empty, unique, and every entry in `DENOISE_METHODS`, else `parser.error(...)`.
  - When `--denoisers` is provided: iterates over `target_presets` and `parsed_denoisers`, timing `dataclasses.replace(get_preset(p_name), denoise=d)` under result key `f"{p_name}:{d}"`; includes `"denoisers": list(parsed_denoisers)` in `summary` and `record["config"]`, and uses record slug `"mode2-fps-denoisers"`.
  - When `--denoisers` is omitted: behavior, result keys (`target_presets`), stdout JSON, and record slug (`"mode2-fps-synthetic"`) are 100% unchanged.

### 1.4 `eval/bench_mode2_camera.py` (`preset_overrides` & `--denoise`)
- **CRITICAL:** `eval.bench_mode2_camera.__all__` MUST remain strictly `["DEFAULT_MODES", "benchmark_camera_stream", "main"]`.
- `benchmark_camera_stream(..., *, ..., preset_overrides: Mapping[str, Preset] | None = None) -> dict[str, object]`:
  - Validates `preset_overrides` BEFORE touching `capture`: if not `None`, must be a `Mapping` (`TypeError`), each key non-empty stripped `str` != `"raw"` (`ValueError`), each value `Preset` (`TypeError`).
  - `_validate_modes(modes, extra_modes=...)`: allows `"raw"`, keys in `PRESETS`, and keys in `preset_overrides`. When resolving `preset` for a non-`"raw"` mode, checks `preset_overrides` first (matching `preset_overrides[mode]`), else `get_preset(mode)`.
  - Preserves exact existing 10-key per-mode output schema and clock call sequence (`t0`, `(e0, e1)` for non-raw, `t1`).
- CLI `--denoise` (`choices=DENOISE_METHODS`, default `None`):
  - If `--denoise` is provided and `parsed_modes == ("raw",)`, calls `parser.error("--denoise requires at least one non-raw mode")` before `open_camera`.
  - When `--denoise` is provided: builds `preset_overrides = {m: dataclasses.replace(get_preset(m), denoise=args.denoise) for m in parsed_modes if m != RAW_LABEL}`, includes `"denoise_override": args.denoise` in `output` and `record["config"]`, and uses record slug `f"mode2-camera-bench-{args.denoise}"`.
  - When `--denoise` is omitted: behavior, stdout JSON, and record slug (`"mode2-camera-bench"`) are 100% unchanged.

### 1.5 `eval/eval_mode2_ocr.py` (One-Factor Preset Override CLI flags — Codex Lane C8)
- Preserves `__all__` and 100% of existing behavior when override flags are omitted.
- Adds CLI arguments on `main()` matching `findsee.mode2.cli`: `--zoom` (float), `--clahe-clip` (float), `--sharpen` (float), `--display` (str), `--denoise` (str), `--blue-gain` (float).
- Rejects combining `--denoise` with `--denoisers` (`parser.error`).
- Builds `preset = build_preset_from_args(args.preset or args.condition, zoom=args.zoom, clahe_clip=args.clahe_clip, sharpen_amount=args.sharpen, display=args.display, denoise=args.denoise, blue_gain=args.blue_gain)` BEFORE opening the manifest (catching `(ValueError, KeyError)` into `parser.error(str(exc))` so invalid CLI override arguments exit cleanly with nonzero `SystemExit`). Note: when all 6 overrides are `None`, `build_preset_from_args` returns the base named preset unchanged (`preset.name` preserved).

### 1.6 Unspecified (do not assert)
- Exact wording of `ValueError`/`TypeError`/`SystemExit` messages.
- Private helper names not in `__all__`.
- Exact PNG pixel bytes beyond shape, dtype, strict `binary_dark` colors when checked via API, or decodability.

## §2. Disjoint Write Sets

- **`G5-S1` (`antigravity` / `gemini-4-neon`, `thought_level: medium`, edit-only, no commands/tests):**
  - `src/findsee/mode2/roi.py`
  - `src/findsee/mode2/__init__.py`
- **`G5-S2` (`antigravity` / `gemini-4-neon`, `thought_level: medium`, edit-only, no commands/tests):**
  - `eval/mode2_diagnostics.py`
  - `eval/bench_mode2_fps.py`
  - `eval/bench_mode2_camera.py`
- **`Lane C8` (Codex peer `C-20261129T2327Z-codex-a9ce`, standing thread `freshContext: true`):**
  - `eval/eval_mode2_ocr.py`
  - `tests/mode2/test_roi.py`
  - `tests/eval/test_mode2_diagnostics.py`
  - `tests/eval/test_bench_mode2_fps.py`
  - `tests/eval/test_bench_mode2_camera.py`
  - `tests/eval/test_eval_mode2_ocr.py`
  - `docs/project/ARCHITECTURE.md`
  - `work/codex-main/C-20261129T2327Z-codex-a9ce/**`
  - `change_log/2026-11-29_23-27_part-cd-round6-blind-tests-and-ocr-overrides.md`
  - Last cell of C8 row on `work/WORKBOARD.md`
- **Lead (`C-20261129T2327Z-gemini-e722`):**
  - `work/gemini-main/C-20261129T2327Z-gemini-e722/**`
  - `work/results/**` (new immutable records only)
  - `docs/project/MODE2_DEMO_GUIDE.md`
  - `change_log/2026-11-29_23-27_part-cd-round6-roi-diagnostics-and-denoiser-timing.md`
  - `PROGRESS.md`, `work/BACKLOG.md`, `work/WORKBOARD.md`, `advisor/codex/advice.md` (main replies/tags only after Astra pass)

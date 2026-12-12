# Runner Brief `G5-S2`: Zero-PII Diagnostics & Denoiser Throughput Overrides

- **Lead session:** `C-20261129T2327Z-gemini-e722`
- **Authority & frozen contract:** `work/gemini-main/C-20261129T2327Z-gemini-e722/LANES.md` §§1.2–1.4 & §2.

## Strict Rules (Must-Nots)
1. **Edit-only:** Do NOT run `pytest`, `python`, `git`, or any shell commands; do NOT install/download anything; do NOT spawn subagents.
2. **Blind-room rule:** Do NOT read or inspect any files under `tests/`. Do NOT inspect or edit `eval/eval_mode2_ocr.py`.
3. **Strict write set:** Create/edit ONLY:
   - `eval/mode2_diagnostics.py` (new)
   - `eval/bench_mode2_fps.py`
   - `eval/bench_mode2_camera.py`
4. **Code discipline (`CLAUDE.md` rule 1.4):** Pure ASCII ONLY (`b < 128`, use `\uXXXX` escapes for zh-TW strings), standalone `sys.path` bootstrap (`_REPO_ROOT / "src"`, `_REPO_ROOT`) in every `eval/` file, module/function docstrings, and detailed inline comments on every block, line, and variable.

## Implementation Steps
1. Read `eval/bench_mode2_fps.py`, `eval/bench_mode2_camera.py`, `eval/mode2_visuals.py` (`render_synthetic_card`), `src/findsee/mode2/pipeline.py` (`_validate_image`, `_crop_center`, `_display_color_precomp`, `BINARY_FOREGROUND_BGR`, `BINARY_BACKGROUND_BGR`), `src/findsee/mode2/cli.py` (`build_preset_from_args`), and `src/findsee/types.py` (`DENOISE_METHODS`, `_is_real_number`).
2. Create `eval/mode2_diagnostics.py` implementing strictly `LANES.md` §1.2 (`__all__ = ["compute_crop_box", "measure_blue_clipping", "measure_binary_speckle", "diagnose_preset", "main"]`):
   - Define `DEFAULT_DIAGNOSTIC_LINES` using ASCII `\uXXXX` escapes (`"\u85e5\u888b\u6e2c\u8a66\u7bc4\u4f8b"`, `"\u6bcf\u65e5\u4e09\u6b21 \u98ef\u5f8c\u670d\u7528"`, `"\u50c5\u4f9b\u53c3\u8003 \u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96"`).
   - Implement exact crop box math matching `_crop_center`, exact blue clipping metrics matching `_display_color_precomp`, connected-components speckle metrics (`cv2.connectedComponentsWithStats(..., connectivity=8)`), `diagnose_preset`, and CLI `main()` with mutually exclusive `--image` / `--synthetic-card`, preset overrides + `--denoisers` (`--denoise` + `--denoisers` rejected via `parser.error`), zero file writes, strict ASCII JSON stdout.
3. Update `eval/bench_mode2_fps.py` strictly per `LANES.md` §1.3:
   - Add keyword-only `preset_override: Preset | None = None` to `benchmark_preset(...)`.
   - Add CLI option `--denoisers` validated before `build_synthetic_frame(...)`, benchmarking `f"{p_name}:{d}"` keys and using slug `"mode2-fps-denoisers"` when set. Preserve 100% existing behavior when `--denoisers` is omitted.
4. Update `eval/bench_mode2_camera.py` strictly per `LANES.md` §1.4:
   - Keep `__all__` STRICTLY `["DEFAULT_MODES", "benchmark_camera_stream", "main"]`!
   - Add keyword-only `preset_overrides: Mapping[str, Preset] | None = None` to `benchmark_camera_stream(...)` (validated before touching `capture`).
   - Add CLI option `--denoise` (`choices=DENOISE_METHODS`), rejecting `modes == ("raw",)` before `open_camera`, passing `preset_overrides` and `"denoise_override"` metadata, and using slug `f"mode2-camera-bench-{args.denoise}"`. Preserve 100% existing behavior when `--denoise` is omitted.
5. Report exact created/edited files, `__all__` lists, and validation guards implemented.

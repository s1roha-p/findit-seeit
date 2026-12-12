# Round 3 Lane Contract & Write-Set Freeze (`C-20261129T1720Z-gemini-9a4e`)

- **Lead orchestrator:** Gemini MAIN `C-20261129T1720Z-gemini-9a4e` (Part C + user-authorized Part D `eval/`)
- **Peer orchestrator:** Codex MAIN `C-20261129T1720Z-codex-7b2d` (reusing standing thread `mcp:launch:02eba735a4ba0e2eb814637d1c695d32eab8aacdf88ce60db4cdebfc449bfa95`, `freshContext: true`)
- **Rule:** Blind contract separation (`docs/project/ORCHESTRATION_METHOD.md`): Codex Lane C5 writes `eval/bench_mode2_fps.py` (`--write-record`/`--tier`) and all Round 3 tests strictly from §1 below WITHOUT inspecting Lane G2's new implementations or waiting on G2 files.

## §1. Frozen Public Interfaces & Invariants

All new/edited Python files MUST be strictly ASCII (`b < 128`, using `\uXXXX` escapes in string literals for Traditional Chinese text) and follow `CLAUDE.md` rule 1.4 comment/docstring discipline.

### 1.1 `src/findsee/mode2/safety.py` + `src/findsee/mode2/__init__.py` (Backlog B-17, `DATA_POLICY.md`)
- Module exports (`__all__`): `["MEDICATION_DISCLAIMER", "MEDICATION_DISCLAIMER_ASCII", "format_ocr_output"]`.
- `MEDICATION_DISCLAIMER: str = "\u50c5\u4f9b\u53c3\u8003\uff0c\u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96"` (per `docs/project/DATA_POLICY.md` line 41: `「僅供參考，以藥師說明為準」`, without outer corner quotes).
- `MEDICATION_DISCLAIMER_ASCII: str = "For reference only; follow pharmacist instructions."`
- `format_ocr_output(text: str, *, include_disclaimer: bool = True, ascii_only: bool = False) -> str`:
  - Reject non-`str` `text`, or non-`bool` `include_disclaimer` / `ascii_only` with `TypeError`.
  - `cleaned = text.strip()`
  - If `not include_disclaimer`: return `cleaned`.
  - `label = MEDICATION_DISCLAIMER_ASCII if ascii_only else MEDICATION_DISCLAIMER`
  - If `not cleaned`: return `label`.
  - If `label in cleaned`: return `cleaned` (idempotent; avoids duplicate labels).
  - Otherwise return `f"{cleaned}\n{label}"`.
- `src/findsee/mode2/__init__.py`: re-exports `MEDICATION_DISCLAIMER`, `MEDICATION_DISCLAIMER_ASCII`, `format_ocr_output` in `__all__` (plus existing `PRESETS`, `enhance`, `get_preset`, `make_custom`); MUST NOT import `findsee.mode2.live`.
- **Unspecified (do not assert):** Exact error message text of `TypeError`.

### 1.2 `src/findsee/mode2/live.py` (Backlog B-10 720p cap)
- `__all__`: `["FpsMeter", "draw_status", "fit_frame_size", "open_camera", "run_live"]`.
- `fit_frame_size(frame: np.ndarray, max_width: int, max_height: int) -> np.ndarray`:
  - Validate `frame` via `findsee.mode2.pipeline._validate_image` (non-`ndarray`, wrong dtype/shape, `< 8x8` -> `ValueError`).
  - Validate `max_width` and `max_height` are `int` (not `bool`) and `>= 8` (`ValueError` otherwise).
  - If `frame_w <= max_width and frame_h <= max_height`: return `frame.copy()` (new C-contiguous BGR `uint8`, input never mutated).
  - Otherwise scale down keeping aspect ratio:
    `scale = min(max_width / frame_w, max_height / frame_h)`
    `new_w = max(8, min(max_width, int(round(frame_w * scale))))`
    `new_h = max(8, min(max_height, int(round(frame_h * scale))))`
    Resize with `cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)` and return contiguous BGR `uint8` (`new_w <= max_width`, `new_h <= max_height`, `new_w >= 8`, `new_h >= 8`, input never mutated).
- `run_live(camera_index: int = 0, preset: Preset | str = "cataract", width: int = 1280, height: int = 720, *, cap_to_requested: bool = True) -> None`:
  - Existing positional/keyword arguments `(camera_index, preset, width, height)` preserved unchanged.
  - Validate `isinstance(cap_to_requested, bool)` (`TypeError` otherwise) and `width`/`height` are `int` (not `bool`) and `>= 8` (`ValueError` otherwise) BEFORE opening the camera (`open_camera`).
  - After `open_camera(camera_index, width, height)` returns `(capture, (effective_width, effective_height))`:
    - When `cap_to_requested` is `True` and `(effective_width > width or effective_height > height)`, compute processing size and downscale each read frame with `fit_frame_size(frame, width, height)` before `enhance()` / raw status overlay, and log at `INFO` both the effective camera size and the processing size (`CLAUDE.md` rule 5.8).
    - When `cap_to_requested` is `False` (or effective size already fits inside `width x height`), process at full captured resolution without resizing.
    - `_log_live_summary` keeps all prior fields (`total_frames`, `effective_size`, per-mode `mode`, `frames`, `loop_n`, `loop_median_ms`, `loop_p90_ms`, `loop_fps`, `enhance_median_ms`) and adds `process_size=<W>x<H>` to the header summary line when frames were displayed.
- **Unspecified (do not assert):** Exact wording of `INFO` log messages beyond numeric `<W>x<H>` substrings when frames are capped/logged; OpenCV interpolation pixel tolerance in `fit_frame_size` beyond valid BGR `uint8` bounds (`<= max_width`, `<= max_height`, `>= 8`) and copy isolation.

### 1.3 `eval/manifest.py` (Backlog B-12 manifest validation & session split; zero automatic `data/` writes)
- `__all__ = ["REQUIRED_MANIFEST_COLUMNS", "VALID_SIZE_BANDS", "VALID_SPLITS", "assign_session_splits", "main", "validate_manifest", "write_manifest"]`
- Constants:
  - `REQUIRED_MANIFEST_COLUMNS: tuple[str, ...] = ("file", "session", "split", "sha256", "consent", "size_band", "ground_truth")`
  - `VALID_SPLITS: tuple[str, ...] = ("dev", "test")`
  - `VALID_SIZE_BANDS: tuple[str, ...] = ("small", "medium", "large")`
- `assign_session_splits(sessions: Sequence[str], *, dev_ratio: float = 0.6, seed: int = 0) -> dict[str, str]`:
  - Reject bare `str`/`bytes` for `sessions`, empty `sessions`, any non-`str` or blank/whitespace-only session ID, bool/non-real/non-finite `dev_ratio` outside `(0.0, 1.0)`, or bool/non-`int` `seed` with `ValueError`.
  - Deduplicate & sort unique session IDs, deterministically shuffle with `random.Random(seed)`.
  - If `len(unique) == 1`: assign that sole session to `"dev"`.
  - If `len(unique) >= 2`: `dev_count = max(1, min(len(unique) - 1, int(round(len(unique) * dev_ratio))))`; assign first `dev_count` to `"dev"`, remainder to `"test"`. Return `dict[str, str]`.
- `validate_manifest(manifest_path: Path | str, *, base_dir: Path | str | None = None, verify_hashes: bool = True, require_consent: bool = True) -> dict[str, object]`:
  - Missing `manifest_path` -> `FileNotFoundError`. Read as UTF-8 CSV (`newline=""`).
  - Missing any column in `REQUIRED_MANIFEST_COLUMNS` -> `ValueError`.
  - Per-row checks (`ValueError` on failure, `FileNotFoundError` on missing referenced image):
    - No `None` in required columns (truncated CSV row -> `ValueError`).
    - Non-empty stripped `file` and `session`.
    - `split in VALID_SPLITS`; `size_band in VALID_SIZE_BANDS`.
    - `sha256` matches regex `^[0-9a-f]{64}$`.
    - When `require_consent=True`: `consent.strip()` must be non-empty.
    - Duplicate `row["file"]` -> `ValueError`.
    - Cross-split session leakage (any `session` appearing in both `"dev"` and `"test"`) -> `ValueError` naming at least one leaking session ID.
    - Image path resolution: `file_path = Path(row["file"])`; `candidate = (Path(base_dir) / file_path) if base_dir is not None else (manifest.parent / file_path)`; if `base_dir is None and not file_path.is_absolute() and not candidate.is_file()`, fallback check `REPO_ROOT / file_path`. Missing file -> `FileNotFoundError`.
    - If `verify_hashes=True`: compare `eval.records.file_sha256(candidate) == row["sha256"]` (`ValueError` on mismatch).
  - Return summary dict:
    `{"manifest": str(manifest), "total_rows": total_rows, "splits": {"dev": ..., "test": ...}, "sessions": {"dev": sorted_dev_sessions, "test": sorted_test_sessions}, "by_size_band": {"small": ..., "medium": ..., "large": ...}, "verified_hashes": bool(verify_hashes)}`.
- `write_manifest(rows: Sequence[Mapping[str, str]], output_path: Path | str, *, overwrite: bool = False) -> Path`:
  - If `Path(output_path).exists() and not overwrite`: raise `FileExistsError` before touching disk.
  - Validate every row BEFORE creating directories or writing bytes (`ValueError` if missing required columns, non-str values, blank `file`/`session`/`consent`, bad `split`/`size_band`, non-64-hex `sha256`, duplicate `file`, or cross-split session leakage; does NOT require image files to exist on disk).
  - Create parent directories if needed, write UTF-8 CSV (`newline=""`) ordering `REQUIRED_MANIFEST_COLUMNS` first then any extra columns in sorted order, return `Path(output_path)`.
- `main(argv: list[str] | None = None) -> int`:
  - Subcommands:
    - `validate --manifest PATH [--base-dir PATH] [--no-verify-hashes] [--allow-missing-consent]`: prints compact ASCII JSON (`ensure_ascii=True`) of `validate_manifest(...)` on success (exit `0`; non-zero exit / `SystemExit` via `parser.error` on `FileNotFoundError` / `ValueError`).
    - `split-sessions --sessions s1,s2,... [--dev-ratio FLOAT] [--seed INT]`: parses comma-separated non-empty sessions, calls `assign_session_splits`, prints ASCII JSON `{"splits": {...}}` (`ensure_ascii=True`, exit `0`; `parser.error` on invalid args).
- **Unspecified (do not assert):** Exact wording of `ValueError` / `FileNotFoundError` messages (except leaking session ID presence on cross-split error); behavior when `require_consent=False` and `consent` is empty beyond succeeding when other fields are valid.

### 1.4 `eval/mode2_visuals.py` (Part C visual comparison grids & synthetic Traditional Chinese card renderer)
- `__all__ = ["DEFAULT_CJK_FONT_CANDIDATES", "make_comparison_grid", "make_denoiser_grid", "main", "render_synthetic_card"]`
- `DEFAULT_CJK_FONT_CANDIDATES: tuple[str, ...] = ("msjh.ttc", "mingliu.ttc", "NotoSansCJK-Regular.ttc", "PingFang.ttc", "DejaVuSans.ttf")`
- `render_synthetic_card(lines: Sequence[str], *, width: int = 960, height: int = 540, font_size: int = 28, noise_sigma: float = 4.0, seed: int = 0, font_name: str | None = None, margin_ratio: float = 0.25) -> np.ndarray`:
  - Validate (`ValueError`): `lines` is a non-empty `Sequence` (reject bare `str`/`bytes`) where every element is a `str` with at least one non-empty line; `width >= 64` and `height >= 64` (`int`, not `bool`); `font_size >= 8` (`int`, not `bool`); `noise_sigma >= 0.0` (finite real, not `bool`); `seed` (`int`, not `bool`); `0.0 <= margin_ratio < 0.45` (finite real, not `bool`).
  - When `font_name is not None`: load `ImageFont.truetype(font_name, font_size)` (raises `OSError` or `ValueError` if unavailable). When `font_name is None`: try `DEFAULT_CJK_FONT_CANDIDATES` in order via `ImageFont.truetype`, falling back to `ImageFont.load_default()`.
  - Render dark `(20, 20, 20)` text centered horizontally & vertically within the inner central rectangle defined by `margin_ratio` on a light `(235, 235, 235)` RGB card, apply seeded Gaussian noise (`np.random.default_rng(seed)` when `noise_sigma > 0`), clip/round to `uint8`, convert RGB -> BGR, return contiguous `(height, width, 3)` `uint8`. Deterministic for same inputs + font.
- `make_comparison_grid(image: np.ndarray, *, condition: str, preset: Preset | str, simulate_version: str = DEFAULT_PARAMS_VERSION) -> np.ndarray`:
  - Validate `image` (`_validate_image`), resolve `preset` (`get_preset` if `str`, or `Preset`), validate `condition` and `simulate_version` cleanly (`KeyError`/`ValueError` via `simulate`). Never mutates `image`.
  - Produce 4 BGR `uint8` panels of shape `(H, W, 3)`:
    - Top-left: `draw_status(image, "Original")`
    - Top-right: `draw_status(simulate(image, condition, simulate_version), f"Sim({condition})")`
    - Bottom-left: `draw_status(enhance(image, resolved), f"Enhanced({_ascii_label(resolved.name)})")`
    - Bottom-right: `draw_status(simulate(enhance(image, resolved), condition, simulate_version), "Sim(Enhanced)")`
  - Tile 2x2 and return contiguous `(2 * H, 2 * W, 3)` BGR `uint8`.
- `make_denoiser_grid(image: np.ndarray, *, condition: str, base_preset: Preset | str, denoisers: Sequence[str] = ("none", "median", "bilateral", "nlm"), simulate_version: str = DEFAULT_PARAMS_VERSION) -> np.ndarray`:
  - Validate `image`, reject bare `str`/`bytes` or empty `denoisers` (`ValueError`), resolve `base_preset`, validate every `replace(base, denoise=d)` and `simulate(...)` params up front. Never mutates `image`.
  - For each `d` in `denoisers`, compute `simulate(enhance(image, replace(base, denoise=d)), condition, simulate_version)` labeled with `draw_status(panel, f"{d} ({condition})")`, horizontally stack -> contiguous `(H, len(denoisers) * W, 3)` BGR `uint8`.
- `main(argv: list[str] | None = None) -> int`:
  - Arguments: `--mode` (`"grid"` | `"denoisers"`, default `"grid"`), `--condition` (required), `--preset` (required), `--output PATH` (required), optional `--denoisers` (comma-separated, for `--mode denoisers`), `--simulate-version` (default `DEFAULT_PARAMS_VERSION`), and image source `--image PATH` or `--synthetic` (`--synthetic` renders an in-memory card, optional `--text "line1|line2"`), `--width` (default `960`), `--height` (default `540`). Require `--output` and reject using both `--image` and `--synthetic` (or neither).
  - Encode PNG via `cv2.imencode(".png", grid)` and write via `Path(args.output).write_bytes(...)`, printing ASCII JSON `{"output": str(out_path), "shape": [h, w, c]}` and returning `0`.
- **Unspecified (do not assert):** Exact pixel coordinates, font metrics, line-wrapping breaks, or corner glyphs inside `render_synthetic_card` beyond shape `(height, width, 3)`, `uint8`, contiguous, determinism for same seed/font, non-uniform dark foreground inside central box, and exact `OSError`/`ValueError` when an explicit `font_name` does not exist. Exact status overlay pixel area inside grid panels beyond shape `(2*H, 2*W, 3)` / `(H, K*W, 3)` `uint8`, no input mutation, and non-zero difference between panels (`Original` != `Sim(condition)`, `Original` != `Enhanced`).

### 1.5 `eval/bench_mode2_fps.py` (Backlog B-10 record writer upgrade, owned by Codex Lane C5)
- Preserve all existing public functions/constants (`parse_args`, `build_synthetic_frame`, `benchmark_preset`, `main`), adding `--write-record` (`action="store_true"`, default `False`) and `--tier` (`choices=("E0", "E1", "E2")`, default `"E0"`) to CLI, and keyword-only `results_dir: Path | str | None = None` to `main(argv=None, *, results_dir=None)`.
- When `--tier == "E2"`: require `args.frames >= 300`, `args.warmup >= 30`, `args.width == 1280`, `args.height == 720` (`parser.error` if violated, enforcing `EVALUATION_PROTOCOL.md` line 38).
- Default (without `--write-record`): writes zero files to disk; `summary["record_id"] = None`, `summary["record_id_reason"] = "--write-record not passed"`.
- With `--write-record`: calls `eval.records.make_record_id("C", "mode2-fps-synthetic")` and `eval.records.write_record(record, results_dir=results_dir)` with valid Part `"C"` / `tier=args.tier` schema (`metrics=results_by_preset`, `runs=1`, `dataset={"synthetic": True, "width": args.width, "height": args.height, "seed": 0}`, `config={...}`, `limitations=...`, `command=...`), sets `summary["record_id"] = record_id` and `summary["record_path"] = str(record_path)`, and prints ASCII JSON (`ensure_ascii=True`).

## §2. Disjoint Write Sets

- **Lane G2 (Gemini lead + runners `G2-S1`, `G2-S2`):**
  - `G2-S1`: `src/findsee/mode2/safety.py`, `src/findsee/mode2/__init__.py`, `src/findsee/mode2/live.py`
  - `G2-S2`: `eval/manifest.py`, `eval/mode2_visuals.py`
  - Lead integration/E0/checkpoint: `tests/fixtures/mode2_zh_synth/**`, `work/results/**`, `work/gemini-main/C-20261129T1720Z-gemini-9a4e/**`, `change_log/2026-11-29_17-20_part-cd-b17-b10-b12-visuals-and-e0-ocr.md`, `PROGRESS.md`, `work/BACKLOG.md`, `work/WORKBOARD.md`
- **Lane C5 (Codex peer `C-20261129T1720Z-codex-7b2d` + its runners):**
  - `eval/bench_mode2_fps.py`
  - `tests/mode2/test_safety.py`, `tests/mode2/test_live_resize.py`
  - `tests/eval/test_manifest.py`, `tests/eval/test_mode2_visuals.py`, `tests/eval/test_bench_mode2_fps.py`
  - `work/codex-main/C-20261129T1720Z-codex-7b2d/**`
  - `change_log/2026-11-29_17-20_part-cd-round3-blind-tests-and-bench-record.md`
  - Last cell of C5 row in `work/WORKBOARD.md` (optional; lead releases)

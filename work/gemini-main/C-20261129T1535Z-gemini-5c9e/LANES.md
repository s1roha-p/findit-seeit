# LANES — Parallel Orchestrator Contract for Part C/D Eval Harness, Mode 2 Fixes, and B-09/B-10

Lead orchestrator: **Gemini MAIN** `C-20261129T1535Z-gemini-5c9e` (Part C, with user authorization to write Part D `eval/`).
Peer orchestrator: **Codex MAIN** `C-20261129T1535Z-codex-8a3f` (`codex` / `gpt-6.2-sol`, `reasoningEffort: high`).
Branch: `part-c/dual-orch-test` (shared project checkout `C:\git\findit-seeit`; nobody switches it, commits, or pushes).
Method: `docs/project/ORCHESTRATION_METHOD.md` ("Parallel orchestrators").

## 0. Facts established by the lead

- Repo head: `0a3077e` on `part-c/dual-orch-test`.
- Conda environment `findsee`: Python `3.11.18`, `numpy==2.4.6`, `opencv-python==5.1.0.95`, `pytest==9.2.0` (`colorama`, `iniconfig`, `packaging`, `pluggy`, `Pygments`).
- **OCR engine decision (user, 2026-11-29):** **PP-OCR (`paddleocr`, `lang="chinese_cht"`)**. `paddleocr` is NOT installed in `findsee` yet; per `CLAUDE.md` rule 5.5, NO agent installs packages or downloads weights. All eval/OCR tests use fake/injectable backends and synthetic fixtures.
- **Scope authorization (user, 2026-11-29):** Authorized to build Part D's evaluation harness (`eval/simulate.py`, `eval/records.py`, `eval/ocr.py`) alongside Part C's `eval/eval_mode2_ocr.py`, Part C static fixes (`types.py`, `pipeline.py`, `live.py`), and `ORCHESTRATION_METHOD.md`, followed by an interactive B-10 live webcam run (`run_live`).
- Prior code/docs to follow for conventions (do NOT open `eval/simulate.py`, `eval/records.py`, or `eval/ocr.py` from Lane C4):
  - `docs/project/EVALUATION_PROTOCOL.md`, `docs/project/DATA_POLICY.md`, `docs/project/ARCHITECTURE.md`
  - `tests/mode2/conftest.py`, `eval/bench_mode2_fps.py`

## 1. Frozen interface (`eval/` harness and B-09 script)

Both lanes build strictly to this section. **Lane C4 (Codex MAIN) must NOT read or open `eval/simulate.py`, `eval/records.py`, or `eval/ocr.py`**, so the contract tests stay an independent blind-room check.

### Package importability (`pyproject.toml` + `eval/__init__.py`)

- `pyproject.toml` sets `[tool.pytest.ini_options] pythonpath = ["src", "."]` so pytest resolves both `findsee.*` and `eval.*`.
- `eval/__init__.py` exists as a lightweight package marker (performs no I/O and imports no heavy optional OCR dependencies).
- Standalone CLI scripts in `eval/` also prepend `<repo_root>` and `<repo_root>/src` via `pathlib` to `sys.path` if absent so `python eval/<script>.py` works directly.

### `eval/simulate.py` — Versioned Cataract and AMD Simulation Filters

- `DEFAULT_PARAMS_VERSION: str = "v1"`
- `SUPPORTED_CONDITIONS: tuple[str, ...] = ("cataract", "amd")`
- `SIMULATION_PARAMS: dict[str, dict[str, dict[str, float | int]]]`:
  - Contains key `"v1"` mapping `"cataract"` and `"amd"` to flat parameter dictionaries (`dict[str, float | int]`).
  - `"cataract"` simulates blur, contrast loss, yellowing, and glare veil (`EVALUATION_PROTOCOL.md`, `WORK_SPLIT.md`).
  - `"amd"` simulates central scotoma occlusion (plus optional mild peripheral blur).
- `get_simulation_params(condition: str, params_version: str = DEFAULT_PARAMS_VERSION) -> dict[str, float | int]`:
  - Returns a fresh copy of the parameter dict for `(params_version, condition)` (mutating the returned dict never alters `SIMULATION_PARAMS`).
  - Unknown `condition` or unknown `params_version` raises `KeyError`.
- `simulate(image: np.ndarray, condition: str, params_version: str = DEFAULT_PARAMS_VERSION) -> np.ndarray`:
  - `image`: validated identically to `findsee.mode2.pipeline.enhance` (`np.ndarray`, BGR, `dtype uint8`, shape `(H, W, 3)`, `H, W >= 8`); anything else raises `ValueError`.
  - Unknown `condition` or unknown `params_version` raises `KeyError`.
  - Returns a **new** contiguous BGR `uint8` array of shape equal to `image.shape`, sharing no memory with `image`. Never mutates `image`. Deterministic (byte-identical on repeated calls). No disk I/O, no logging above `DEBUG`.
  - Observable invariants (for any size `>= 8x8`):
    - `"cataract"` on a uniform bright neutral gray frame `(220, 220, 220)` yellows it (`mean(out[..., 0]) < mean(out[..., 2])`).
    - `"cataract"` on a high-contrast black-and-white card reduces grayscale standard deviation (`std(gray(out)) < std(gray(in))`).
    - `"amd"` on a uniform bright frame `(235, 235, 235)` alters the center pixel `(H // 2, W // 2)` more strongly (`max(abs(out - in))`) than a corner pixel `(0, 0)`.

#### Unspecified (do not assert) — `eval/simulate.py`

- Exact numerical values, keys, or formulas inside `SIMULATION_PARAMS["v1"]` (only that they are positive/finite as applicable and returned by copy).
- Intermediate float precision (`float32` vs `float64`), rounding tie-breaks, and Gaussian kernel border behavior.
- Exact corner-pixel invariance under `"amd"` (mild peripheral blur may or may not touch `(0, 0)` on non-uniform images; only center occlusion stronger than corner on uniform `(235, 235, 235)` is specified).
- Exception class (`TypeError` vs `KeyError` vs `ValueError`) for non-`str` `condition`/`params_version`, or error precedence when both `image` and `condition` are invalid.
- Exact error message wording and `DEBUG` log presence/wording.

### `eval/records.py` — Immutable Result Records (`work/results/`)

- `DEFAULT_RESULTS_DIR: pathlib.Path` (`<repo_root>/work/results`).
- `REQUIRED_RECORD_FIELDS: tuple[str, ...] = ("id", "part", "tier", "git_commit", "machine", "environment", "dataset", "config", "metrics", "runs", "limitations", "command")` (`EVALUATION_PROTOCOL.md` section 4).
- `VALID_PARTS: tuple[str, ...] = ("A", "B", "C", "D")`
- `VALID_TIERS: tuple[str, ...] = ("E0", "E1", "E2")`
- `file_sha256(path: pathlib.Path | str) -> str`:
  - Returns the 64-character lowercase hexadecimal SHA-256 digest of the file's bytes (`FileNotFoundError` if missing).
- `make_record_id(part: str, slug: str, *, utc_now: datetime | None = None) -> str`:
  - `part` must be in `VALID_PARTS` (`ValueError` otherwise).
  - `slug` must be a non-empty `str` matching `^[a-z0-9][a-z0-9_-]*$` (`ValueError` otherwise).
  - `utc_now`: when `None`, uses current UTC time; when provided, must be timezone-aware (converted to UTC; naive `datetime` raises `ValueError`).
  - Returns `f"{YYYYMMDDTHHMMSSZ}_{part}_{slug}"` (example: `"20261205T101500Z_C_mode2-ocr-cataract"`).
- `validate_record(record: Mapping[str, object]) -> None`:
  - Missing any key in `REQUIRED_RECORD_FIELDS` raises `ValueError`.
  - `part` must be in `VALID_PARTS`; `tier` must be in `VALID_TIERS` (`ValueError` otherwise).
  - `id` must be a `str` matching `^[0-9]{8}T[0-9]{6}Z_[ABCD]_[a-z0-9][a-z0-9_-]*$` whose embedded part equals `record["part"]` (`ValueError` otherwise).
  - `runs` must be an `int` (not `bool`) `>= 1` (`ValueError` otherwise).
  - `dataset`, `config`, and `metrics` must each be a `Mapping` (`ValueError` otherwise).
  - `git_commit`, `machine`, `environment`, `limitations`, and `command` must each be a non-empty (non-whitespace-only) `str` (`ValueError` otherwise).
  - Record must serialize cleanly with `json.dumps(..., allow_nan=False)`: `NaN`, `Infinity`, or `-Infinity` anywhere raises `ValueError`; `None` (`null` in JSON) is valid (`EVALUATION_PROTOCOL.md` section 1).
- `write_record(record: Mapping[str, object], *, results_dir: pathlib.Path | str | None = None) -> pathlib.Path`:
  - Validates `record` first (`ValueError` on invalid record; creates no file on validation failure).
  - Uses `DEFAULT_RESULTS_DIR` when `results_dir is None`, creating the directory if needed.
  - Writes `<results_dir>/<record["id"]>.json` in UTF-8 (`ensure_ascii=True`, `allow_nan=False`, `indent=2`, trailing `\n`).
  - **Immutable:** refuses to overwrite an existing file (`FileExistsError`), leaving the existing file byte-identical.
  - Returns the `pathlib.Path` of the written JSON file.
- `load_record(path: pathlib.Path | str) -> dict[str, object]`:
  - Reads UTF-8 JSON from `path` and returns the parsed `dict`.

#### Unspecified (do not assert) — `eval/records.py`

- Key ordering in the serialized JSON output and indentation width beyond valid JSON ending with a newline.
- Extra optional top-level keys (additional keys beyond `REQUIRED_RECORD_FIELDS` are permitted if JSON-serializable).
- Exact error message wording or validation check ordering when multiple fields are invalid.
- Exception class (`TypeError` vs `ValueError`) when top-level `record` is not a `Mapping` or `utc_now` is not a `datetime`.

### `eval/ocr.py` — PP-OCR (`paddleocr`) Adapter and CER Metric

- `OCR_ENGINE_NAME: str = "paddleocr"`
- `DEFAULT_OCR_LANG: str = "chinese_cht"`
- `get_ocr_engine_spec(lang: str = DEFAULT_OCR_LANG) -> str`:
  - Validates `lang` is a non-empty `str` (`ValueError` otherwise) and returns `f"paddleocr:{lang}"`.
- `extract_paddle_text(raw_result: object) -> str`:
  - Pure helper normalizing PaddleOCR output into a newline-joined `str` (no `paddleocr` import required):
    - `None`, `[]`, or `[None]` -> `""`.
    - PaddleOCR v2 nested format (`[[[box, (text, score)], ...]]` or `[box, [text, score]]` lines) -> `"\n".join(non_empty_stripped_texts)`.
    - PaddleOCR v3 page-dict/object format (`[{"rec_texts": [...]}]` or objects with `.rec_texts` attribute) -> `"\n".join(non_empty_stripped_texts)`.
- `read_text(image: np.ndarray, *, lang: str = DEFAULT_OCR_LANG, backend: Callable[[np.ndarray], str] | None = None) -> str`:
  - Validates `image` identically to `enhance()` (`np.ndarray`, BGR, `uint8`, `(H, W, 3)`, `H, W >= 8` -> `ValueError`) and validates `lang` is a non-empty `str` (`ValueError`). Never modifies `image`.
  - When `backend` is provided, invokes `backend(image.copy())` and returns its `str` result (raises `TypeError` if `backend` returns a non-`str`).
  - When `backend is None`, lazily imports `paddleocr`; if `paddleocr` is missing, raises `RuntimeError` naming `paddleocr` (no silent fallback to any other engine).
- `compute_cer(reference: str, hypothesis: str, *, ignore_whitespace: bool = True) -> float | None`:
  - When `ignore_whitespace=True` (default), strips all whitespace (`"".join(s.split())`) from both strings before computing character-level Levenshtein edit distance; when `False`, compares exact raw strings.
  - Returns `None` when the normalized `reference` is empty (`len == 0`), never `0.0` or `ZeroDivisionError`.
  - Returns `float(edit_distance / len(normalized_reference))` (`>= 0.0`, exact `0.0` on identical strings, can exceed `1.0` when insertions exceed reference length).

#### Unspecified (do not assert) — `eval/ocr.py`

- Exact `PaddleOCR(...)` initialization keyword arguments or internal instance caching mechanism.
- Exact `RuntimeError` wording beyond naming `paddleocr` when `paddleocr` is missing.
- Behavior of `extract_paddle_text` on malformed or unknown non-PaddleOCR shapes.
- Exception class (`TypeError` vs `ValueError`) for non-`str` arguments to `compute_cer` or `lang`, and whitespace-only `lang` handling.

### `eval/eval_mode2_ocr.py` — Mode 2 Simulation + OCR Evaluation & Denoiser Comparison (B-09, Lane C4)

- Uses `eval.simulate.simulate`, `findsee.mode2.pipeline.enhance`, `findsee.mode2.presets.get_preset`, `eval.ocr.read_text`, `eval.ocr.compute_cer`, `eval.ocr.get_ocr_engine_spec`, and `eval.records.{file_sha256, make_record_id, write_record}`.
- Reads images using `np.fromfile` + `cv2.imdecode(..., cv2.IMREAD_COLOR)` for cross-platform UTF-8 Windows paths (`ValueError` if unreadable/invalid).
- `load_manifest(manifest_path: pathlib.Path | str, *, split: str, base_dir: pathlib.Path | str | None = None, verify_hashes: bool = True) -> list[dict[str, str]]`:
  - `split` must be `"dev"` or `"test"` (`ValueError` otherwise).
  - Reads CSV with `encoding="utf-8"`, `newline=""`; requires columns `("file", "session", "split", "sha256", "size_band", "ground_truth")` (`ValueError` if any missing).
  - Filters rows matching `row["split"] == split`.
  - Validates each matched row's `size_band in ("small", "medium", "large")` (`ValueError` otherwise), resolves `file` relative to `base_dir` (if provided) or `manifest_path.parent` (falling back to repo root if relative path exists there), raises `FileNotFoundError` if missing, verifies `file_sha256` against `row["sha256"]` when `verify_hashes=True` (`ValueError` on mismatch), and attaches `"resolved_path": str(resolved_path)`.
- `evaluate_preset(rows, *, condition: str, preset: Preset | str, simulate_version: str = "v1", ocr_lang: str = "chinese_cht", ocr_backend: Callable[[np.ndarray], str] | None = None) -> dict[str, object]`:
  - Evaluates the 3 protocol arms per photo (`original`, `simulate(original)`, `simulate(enhance(original, preset))`), computing per-item CERs and `improved = (cer_enh_sim < cer_orig_sim)` when both are not `None`.
  - Returns dict with:
    - `"preset"`: preset name string
    - `"condition"`: `condition`
    - `"simulate_version"`: `simulate_version`
    - `"ocr_engine"`: `get_ocr_engine_spec(ocr_lang)`
    - `"n"`: `len(rows)`
    - `"cer_original"`: median CER of `original` arm or `None`
    - `"cer_original_sim"`: median CER of `simulate(original)` arm or `None`
    - `"cer_enhanced_sim"`: median CER of `simulate(enhance(...))` arm or `None`
    - `"improved_share"`: fraction of paired items where `cer_enhanced_sim < cer_original_sim`, or `None` if 0 paired items
    - `"by_size_band"`: dict keyed by `"small"`, `"medium"`, `"large"` with `{"n", "cer_original", "cer_original_sim", "cer_enhanced_sim", "improved_share"}` (`None` for empty groups)
    - `"per_item"`: list of per-photo dicts
- `compare_denoisers(rows, *, condition: str, base_preset: Preset | str, denoisers: Sequence[str] = ("median", "bilateral", "nlm"), simulate_version: str = "v1", ocr_lang: str = "chinese_cht", ocr_backend: Callable[[np.ndarray], str] | None = None) -> dict[str, dict[str, object]]`:
  - Validates `denoisers` is non-empty (`ValueError` if empty), constructs `dataclasses.replace(base, denoise=d)` (`ValueError` on invalid denoiser), evaluates each via `evaluate_preset`, and returns `{denoiser: result}`.
- `main(argv: list[str] | None = None, *, ocr_backend: Callable[[np.ndarray], str] | None = None, results_dir: pathlib.Path | str | None = None) -> int`:
  - CLI flags: `--manifest`, `--split {dev,test}` (required), `--condition {cataract,amd}` (required), `--preset {cataract,amd}` (defaults to `--condition`), `--denoisers` (comma-separated, optional -> when supplied runs `compare_denoisers`), `--simulate-version` (default `"v1"`), `--ocr-lang` (default `"chinese_cht"`), `--tier {E0,E1,E2}` (default `"E1"`), `--write-record` (default false), `--no-verify-hashes` (default false).
  - Rejects `--tier E2` combined with `--split dev` or `--no-verify-hashes` (exits non-zero via `parser.error`).
  - Default (`--write-record` off) writes zero files to disk and prints ASCII JSON (`ensure_ascii=True`) with `"record_id": None`. When `--write-record` is set, writes an immutable record via `eval.records.write_record` (and includes `"record_id"` and `"record_path"` in stdout JSON).

#### Unspecified (do not assert) — `eval/eval_mode2_ocr.py`

- Exact field names inside `"per_item"` entries beyond containing the file, size band, and the three arm CER values (or `None`).
- Exact JSON key ordering, exact `"limitations"` wording, or exact CLI error text on invalid arguments.
- Exact `git_commit` fallback string when `git rev-parse HEAD` is unavailable (must still be a non-empty `str` such as `"unknown"`).

## 2. Lanes, disjoint write sets, and worker budget

| Lane | Orchestrator / session | Writes only | Workers |
|---|---|---|---|
| **G1-S1** (Part C fixes & docs) | Gemini MAIN lead `C-20261129T1535Z-gemini-5c9e` | `src/findsee/types.py`, `src/findsee/mode2/pipeline.py`, `src/findsee/mode2/live.py`, `tests/mode2/test_presets.py`, `tests/mode2/test_pipeline.py`, `docs/project/ORCHESTRATION_METHOD.md` | 1 `gemini-4-neon` (`medium`) runner |
| **G1-S2** (Part D eval harness) | Gemini MAIN lead `C-20261129T1535Z-gemini-5c9e` | `pyproject.toml`, `eval/__init__.py`, `eval/simulate.py`, `eval/records.py`, `eval/ocr.py` | 1 `gemini-4-neon` (`medium`) runner |
| **C4** (Blind tests & B-09 script) | Codex MAIN `C-20261129T1535Z-codex-8a3f` (`gpt-6.2-sol`, `high`) | `eval/eval_mode2_ocr.py`, `tests/eval/test_simulate.py`, `tests/eval/test_records.py`, `tests/eval/test_ocr.py`, `tests/eval/test_eval_mode2_ocr.py`, `work/codex-main/C-20261129T1535Z-codex-8a3f/**`, `change_log/2026-11-29_15-35_part-c-eval-tests-and-ocr-script.md`, last cell of its `work/WORKBOARD.md` row | 2 `gpt-6.2-sol` (`medium`) runners (`C4-R1`, `C4-R2`) |
| **G1 Lead** (Integration & B-10 live) | Gemini MAIN lead `C-20261129T1535Z-gemini-5c9e` | `work/gemini-main/C-20261129T1535Z-gemini-5c9e/**`, `change_log/2026-11-29_15-35_part-cd-eval-harness-and-mode2-fixes.md`, `PROGRESS.md`, `work/BACKLOG.md`, `work/WORKBOARD.md`, `work/results/` (only real B-10 live record after integration) | Lead directly |

Worker budget check: all 4 runners (`G1-S1`, `G1-S2`, `C4-R1`, `C4-R2`) are **edit-only** (2 per orchestrator; zero compute, zero Python runs during worker phase). Only the Lead runs `pytest` and `run_live` at integration.

## 3. Integration steps (Lead `C-20261129T1535Z-gemini-5c9e`)

1. Wait for `G1-S1`, `G1-S2`, and Codex `C4` to complete; read `work/codex-main/C-20261129T1535Z-codex-8a3f/HANDBACK.md` and inspect all created/modified files.
2. Audit `git status --short --branch` against the disjoint write sets and verify zero non-ASCII bytes in all Python files.
3. Run `conda run -n findsee --no-capture-output python -m pytest tests/mode2 tests/eval -v`, `eval/bench_mode2_fps.py --frames 5 --warmup 1`, and `eval/eval_mode2_ocr.py --help`. Resolve any contract mismatches strictly by Section 1.
4. Run interactive `run_live` with the user at the laptop for `B-10`, writing the real-camera result record to `work/results/` if frames are captured.
5. Update `change_log/`, `work/BACKLOG.md`, `PROGRESS.md`, `SESSION.md`, release both rows on `work/WORKBOARD.md`, and present the report + PP-OCR install commands + commit plan.

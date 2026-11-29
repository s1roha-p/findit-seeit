# Runner Brief S2 — Part D Evaluation Harness (`eval/simulate.py`, `eval/records.py`, `eval/ocr.py`) + `pyproject.toml`

Orchestrator: **Gemini MAIN** `C-20261129T1535Z-gemini-5c9e` (branch `part-c/dual-orch-test`).
Worker role: **edit-only runner** (`antigravity` / `gemini-4-neon`, `thought_level: medium`, `runtimeMode: full-access`).
You are a worker: **do NOT launch subagents**. **Do NOT run Python, pytest, or any interpreter.** **Do NOT run mutating git commands (`commit`, `push`, `switch`, etc.).**

## Read First
1. `CLAUDE.md`, `AGENTS.md`, `docs/project/EVALUATION_PROTOCOL.md`, `docs/project/DATA_POLICY.md`.
2. `work/gemini-main/C-20261129T1535Z-gemini-5c9e/LANES.md` (Section 1 is the **exact frozen interface** you must implement).
3. `src/findsee/mode2/pipeline.py` (for `_validate_image` and comment/docstring style) and `pyproject.toml`.

## Write Set (write ONLY these 5 files)
1. `pyproject.toml`
2. `eval/__init__.py`
3. `eval/simulate.py`
4. `eval/records.py`
5. `eval/ocr.py`

## Hard Rules (keep by contract under `full-access`)
- Stay inside `C:\git\findit-seeit`. Never read `.env*` or dump environment variables.
- No package installs, downloads, or process kills. **Do NOT import `paddleocr` at module import time** (`paddleocr` is not installed yet).
- Follow `CLAUDE.md` rule 1.4 strictly: **detailed comments on EVERY new/edited block, line, and variable** (explaining purpose, reasoning, shapes/dtypes/units/ranges); thorough docstrings with `Args`/`Returns`/`Raises`; **ASCII-only in all Python code (`0x20-0x7E` + `\n`)**; `pathlib`, explicit UTF-8, no `shell=True`, package-style `logging` (never `print` in library modules).

## Exact Implementation Requirements (per `LANES.md` §1)

### 1. `pyproject.toml`
- Update `pythonpath = ["src", "."]` so pytest resolves both `findsee.*` and `eval.*` cleanly without editable install. Update comments accurately. Preserve `testpaths = ["tests"]` and `addopts = "-ra"`.

### 2. `eval/__init__.py`
- Minimal package marker with docstring and `__all__: list[str] = []`. Zero side effects, zero I/O, zero heavy imports.

### 3. `eval/simulate.py`
- Constants:
  - `DEFAULT_PARAMS_VERSION: str = "v1"`
  - `SUPPORTED_CONDITIONS: tuple[str, ...] = ("cataract", "amd")`
  - `SIMULATION_PARAMS: dict[str, dict[str, dict[str, float | int]]]` with version `"v1"`:
    - `"cataract"`: e.g. `blur_sigma` (float, e.g. `1.4`), `contrast_scale` (float in `(0, 1)`, e.g. `0.55`), `blue_attenuation` (float in `(0, 1)`, e.g. `0.62`), `green_attenuation` (float, e.g. `0.94`), `red_scale` (float, e.g. `1.0`), `veil_strength` (float in `(0, 1)`, e.g. `0.22`), `veil_b`, `veil_g`, `veil_r` (warm veil BGR values, e.g. `195, 225, 235` so blue < red). Verify mathematically that on `(220, 220, 220)` `mean(out[..., 0]) < mean(out[..., 2])` and on a black-and-white card `std(gray(out)) < std(gray(in))` even for `8x8`!
    - `"amd"`: e.g. `peripheral_blur_sigma` (float, e.g. `0.6`), `scotoma_radius_ratio` (float, e.g. `0.20`), `scotoma_feather_ratio` (float, e.g. `0.12`), `scotoma_opacity` (float, e.g. `0.85`), `scotoma_fill_bgr` (or separate `scotoma_fill_val: int = 110`).
      **Crucial check for `8x8`:** ensure the radial scotoma mask centered at `((W - 1) / 2.0, (H - 1) / 2.0)` has `radius + feather` strictly smaller than the corner distance `sqrt((H-1)^2 + (W-1)^2)/2` on `8x8` (half-diagonal of `8x8` is `~4.95` px; with `radius = max(1.0, 0.20 * min(H, W))` = `1.6` px and `feather = max(0.5, 0.12 * min(H, W))` = `0.96` px -> `radius + feather = 2.56 < 4.95`), so `(0, 0)` gets weight `0.0` while `(H // 2, W // 2)` (`(4, 4)` at dist `0.707 < 1.6`) gets full `scotoma_opacity` (`0.85`)! That guarantees `max(abs(center_out - center_in)) > max(abs(corner_out - corner_in))` on uniform `(235, 235, 235)` for ALL `H, W >= 8`!
- Functions:
  - `get_simulation_params(condition: str, params_version: str = DEFAULT_PARAMS_VERSION) -> dict[str, float | int]`: returns `dict(SIMULATION_PARAMS[params_version][condition])` (fresh copy; unknown `params_version` or `condition` raises `KeyError` with descriptive message; non-str or unhashable raises `KeyError`).
  - `simulate(image: np.ndarray, condition: str, params_version: str = DEFAULT_PARAMS_VERSION) -> np.ndarray`:
    - Validate `image` using `findsee.mode2.pipeline._validate_image(image)` (`ValueError`).
    - Look up parameters via `get_simulation_params(condition, params_version)` (`KeyError`).
    - Return a NEW contiguous BGR `uint8` array of exact shape `image.shape`, sharing no memory with `image`, deterministic, zero I/O, zero logging above `DEBUG`.

### 4. `eval/records.py`
- Constants:
  - `_REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parent.parent`
  - `DEFAULT_RESULTS_DIR: pathlib.Path = _REPO_ROOT / "work" / "results"`
  - `REQUIRED_RECORD_FIELDS: tuple[str, ...] = ("id", "part", "tier", "git_commit", "machine", "environment", "dataset", "config", "metrics", "runs", "limitations", "command")`
  - `VALID_PARTS: tuple[str, ...] = ("A", "B", "C", "D")`
  - `VALID_TIERS: tuple[str, ...] = ("E0", "E1", "E2")`
  - Regexes: `_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")`, `_ID_RE = re.compile(r"^[0-9]{8}T[0-9]{6}Z_([ABCD])_[a-z0-9][a-z0-9_-]*$")`.
- Functions:
  - `file_sha256(path: pathlib.Path | str) -> str`: stream in 64 KiB chunks, return lowercase 64-char hex digest (`FileNotFoundError` if missing).
  - `make_record_id(part: str, slug: str, *, utc_now: datetime | None = None) -> str`: enforce `part in VALID_PARTS` (`ValueError`), `isinstance(slug, str) and _SLUG_RE.match(slug)` (`ValueError`), `utc_now` timezone-aware (if `None` -> `datetime.now(timezone.utc)`; if not `datetime` -> `TypeError`; if `utc_now.tzinfo is None or utc_now.utcoffset() is None` -> `ValueError`; convert `.astimezone(timezone.utc)`). Return `f"{dt:%Y%m%dT%H%M%SZ}_{part}_{slug}"`.
  - `validate_record(record: Mapping[str, object]) -> None`:
    - Check `isinstance(record, Mapping)` (`TypeError` if not).
    - Check missing keys from `REQUIRED_RECORD_FIELDS` -> `ValueError`.
    - Check `part in VALID_PARTS` (using `isinstance(part, str) and part in VALID_PARTS`) and `tier in VALID_TIERS` -> `ValueError`.
    - Check `id` is `str`, matches `_ID_RE`, and captured part group equals `record["part"]` -> `ValueError`.
    - Check `runs` is `int`, not `bool`, and `runs >= 1` -> `ValueError`.
    - Check `dataset`, `config`, `metrics` are `Mapping` -> `ValueError`.
    - Check `git_commit`, `machine`, `environment`, `limitations`, `command` are `str` with `.strip() != ""` -> `ValueError`.
    - Recursively normalize `Mapping`s to `dict` and verify `json.dumps(normalized, ensure_ascii=True, allow_nan=False)` succeeds (if `TypeError` or `ValueError` from `NaN`/`inf`/non-JSON types, raise `ValueError`!). Note: `None` (`null`) values inside dicts/lists are valid!
  - `write_record(record: Mapping[str, object], *, results_dir: pathlib.Path | str | None = None) -> pathlib.Path`:
    - Call `validate_record(record)` BEFORE touching the filesystem!
    - Resolve `target_dir = DEFAULT_RESULTS_DIR if results_dir is None else pathlib.Path(results_dir)`.
    - `target_dir.mkdir(parents=True, exist_ok=True)`.
    - `out_path = target_dir / f"{record['id']}.json"`.
    - Serialize recursively normalized mapping via `json.dumps(normalized, indent=2, ensure_ascii=True, allow_nan=False) + "\n"`.
    - Use `with out_path.open("x", encoding="utf-8") as fh: fh.write(payload)` so an existing file atomically raises `FileExistsError` without ever modifying its bytes!
    - Return `out_path`.
  - `load_record(path: pathlib.Path | str) -> dict[str, object]`: read UTF-8 JSON and return `dict`.

### 5. `eval/ocr.py`
- Constants:
  - `OCR_ENGINE_NAME: str = "paddleocr"`
  - `DEFAULT_OCR_LANG: str = "chinese_cht"`
- Functions:
  - `get_ocr_engine_spec(lang: str = DEFAULT_OCR_LANG) -> str`: validate `isinstance(lang, str) and bool(lang.strip())` (`ValueError` otherwise), return `f"paddleocr:{lang}"`.
  - `extract_paddle_text(raw_result: object) -> str`:
    - Pure helper (no `paddleocr` import):
      - `None` -> `""`.
      - If sequence: collect non-empty stripped strings from:
        - PaddleOCR v3 page objects/dicts: element has `"rec_texts"` (if `Mapping`) or `hasattr(item, "rec_texts")` -> extract each `str` in `rec_texts`. Also handle PaddleOCR v3 `res` sub-dict if present (`item.get("res", {}).get("rec_texts")`).
        - PaddleOCR v2 nested lists: `[page, ...]` where each `page` is `None` or list of entries `[box, (text, score)]` / `[box, [text, score]]` (where `entry` has len >= 2 and `entry[1]` is tuple/list with `isinstance(entry[1][0], str)`) -> extract `entry[1][0]`.
        - Also handle direct line list `[ [box, (text, score)], ... ]` cleanly without mis-parsing!
      - Strip whitespace on each extracted piece (`piece.strip()`) and join non-empty pieces with `"\n"`.
  - `read_text(image: np.ndarray, *, lang: str = DEFAULT_OCR_LANG, backend: Callable[[np.ndarray], str] | None = None) -> str`:
    - Validate `image` via `findsee.mode2.pipeline._validate_image(image)` (`ValueError`) and `lang` via `get_ocr_engine_spec(lang)` (`ValueError`).
    - When `backend is not None`: call `text = backend(image.copy())`; if `not isinstance(text, str)`: raise `TypeError(...)`; return `text`.
    - When `backend is None`: lazily import `paddleocr` (`try: from paddleocr import PaddleOCR except ImportError as exc: raise RuntimeError("paddleocr is not installed ...") from exc`). Cache `PaddleOCR` instance per `lang` in a module dict `_OCR_INSTANCES: dict[str, object]` (handling v2 vs v3 constructor/predict vs ocr safely: try `predict(image.copy())` if available else `ocr(image.copy(), cls=True)` or `ocr(image.copy())`, passing output through `extract_paddle_text`).
  - `compute_cer(reference: str, hypothesis: str, *, ignore_whitespace: bool = True) -> float | None`:
    - Validate `isinstance(reference, str)` and `isinstance(hypothesis, str)` (`TypeError` or `ValueError`).
    - Normalize `ref = "".join(reference.split()) if ignore_whitespace else reference`, `hyp = "".join(hypothesis.split()) if ignore_whitespace else hypothesis`.
    - If `len(ref) == 0`: return `None`.
    - Compute exact character-level Levenshtein edit distance via 1-D DP row (`prev = list(range(len(hyp) + 1))`).
    - Return `float(prev[-1] / len(ref))`.

## Hand-back
Reply concisely listing the 5 files written, summarizing how each meets `LANES.md` §1, and confirming 0 Python runs, 0 non-ASCII bytes, and strict write-set compliance.

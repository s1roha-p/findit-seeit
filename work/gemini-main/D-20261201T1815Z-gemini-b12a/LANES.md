# LANES.md — `B-12` Collection Kit & Manifest Builder (`scripts/build_manifest.py`)

- **Session ID:** `D-20261201T1815Z-gemini-b12a`
- **Branch:** `part-d/app-shell` (base `bb90e06`, running on strictly disjoint NEW files while Claude Mythos RESEARCH ADVISOR runs `R-1` & `V-1` in `advisor/claude/`)
- **Lead:** Gemini MAIN (`gemini-pro-orchestrator-neon`)
- **Runners:** Two parallel `gemini-4-neon` edit-only workers (`G9-S1`, `G9-S2`); zero compute/shell in workers; zero edits to `src/`, `eval/`, `.claude/`, `advisor/`, or existing `docs/project/*.md` while Mythos reviews them.

---

## 0. Facts Every Lane Needs

- Project environment: conda env `findsee`, Python 3.11.18, `pillow==13.0.0`, `pytest==9.2.0`.
- Existing manifest helpers (`eval/manifest.py`):
  - `REQUIRED_MANIFEST_COLUMNS = ("file", "session", "split", "sha256", "consent", "size_band", "ground_truth")`
  - `VALID_SPLITS = ("dev", "test")`
  - `VALID_SIZE_BANDS = ("small", "medium", "large")`
  - `assign_session_splits(sessions, *, dev_ratio=0.6, seed=0) -> dict[str, str]`
  - `validate_manifest(manifest_path, *, base_dir=None, verify_hashes=True, require_consent=True) -> dict[str, object]`
  - `write_manifest(rows, output_path, *, overwrite=False) -> pathlib.Path`
- Existing hashing helper (`eval/records.py`): `file_sha256(path) -> str` (64 lowercase hex digits).
- Policy & evaluation constraints (`docs/project/DATA_POLICY.md`, `EVALUATION_PROTOCOL.md`, `MODE2_EVAL_BRIEF.md`):
  - Photos of drug bags, appointment slips, menus, and price tags MUST have **every personal field physically covered** before photographing (`redacted_checked == "yes"`).
  - Never write under `data/` automatically; only write when caller supplies `--output` / explicit output paths.
  - Never print PII (`ground_truth` or `consent` strings) to stdout in CLI JSON output or return summaries from `build_manifest_from_labels` / `audit_pilot_readiness`.
  - Keep all `.py` files pure 7-bit ASCII (`b < 128`), standalone `sys.path` bootstrap (`src/` + repo root prepended), module/function docstrings, and detailed inline comments per `CLAUDE.md` rule 1.4.

---

## 1. Frozen Contract — `scripts/build_manifest.py`

### 1.1 Public Exports & Constants

`__all__`:
```python
__all__ = [
    "IMAGE_EXTENSIONS",
    "LABEL_TEMPLATE_COLUMNS",
    "VALID_DOC_TYPES",
    "discover_raw_images",
    "init_label_template",
    "build_manifest_from_labels",
    "audit_pilot_readiness",
    "main",
]
```

Constants:
- `IMAGE_EXTENSIONS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp", ".bmp")` (matched case-insensitively on `path.suffix.lower()`).
- `VALID_DOC_TYPES: tuple[str, ...] = ("drug_bag", "appointment_slip", "menu", "price_tag", "other")`.
- `LABEL_TEMPLATE_COLUMNS: tuple[str, ...] = ("file", "session", "sha256", "consent", "size_band", "ground_truth", "doc_type", "redacted_checked", "target_in_crop", "notes")`.

### 1.2 Functions & Behavior

1. **`discover_raw_images(raw_dir: pathlib.Path | str, *, default_session: str | None = None) -> list[dict[str, str]]`**
   - Convert `raw_dir` to `pathlib.Path`. Raise `FileNotFoundError` if missing, or `ValueError` if it exists and is not a directory.
   - If `default_session is not None`, validate it is a non-empty stripped `str` (else raise `ValueError`).
   - Scan `raw_dir`:
     - Skip dotfiles and dot-directories (`name.startswith(".")`).
     - Depth-1 subdirectories (`<raw_dir>/<session>/<filename>`): recursively walk or scan inside `<raw_dir>/<session>/` (recursive inside the session dir is fine; ignore hidden dot-entries) using `session = subdir.name` (must be non-blank) and POSIX relative path `rel_posix = path.relative_to(raw_dir_resolved).as_posix()`. Include files whose `suffix.lower()` is in `IMAGE_EXTENSIONS`.
     - Direct child files of `raw_dir` whose `suffix.lower()` is in `IMAGE_EXTENSIONS`: if `default_session is None`, raise `ValueError` (instructing caller to place photos in `<raw_dir>/<session>/` or pass `default_session`); otherwise assign `session = default_session.strip()`.
     - Ignore non-image files (e.g. `.csv`, `.txt`, `.md`).
   - Raise `ValueError` if zero supported image files are discovered.
   - For every discovered image file: verify it decodes via Pillow (`with Image.open(path) as img: img.verify()`), catching `OSError`/`Exception` and raising `ValueError` naming the corrupt image path. Compute `sha256 = file_sha256(path)`.
   - Return `list[dict[str, str]]` with keys `{"file", "session", "sha256"}` sorted deterministically by `(item["session"], item["file"])`.

2. **`init_label_template(raw_dir: pathlib.Path | str, output_csv: pathlib.Path | str, *, default_session: str | None = None, overwrite: bool = False) -> dict[str, object]`**
   - Normalize `out_path = pathlib.Path(output_csv)`. If `out_path.exists() and not overwrite`, raise `FileExistsError`.
   - Call `items = discover_raw_images(raw_dir, default_session=default_session)`.
   - Group identical `sha256` digests where count `>= 2`: `duplicate_sha256_groups = sorted(sorted(files) for files in by_hash.values() if len(files) >= 2)`.
   - Create `out_path.parent` if needed and write UTF-8 CSV (no BOM, `newline=""`) with header `LABEL_TEMPLATE_COLUMNS`. Each row sets `file`, `session`, `sha256` from `items` and leaves `consent`, `size_band`, `ground_truth`, `doc_type`, `redacted_checked`, `target_in_crop`, `notes` as `""`.
   - Return `{"output_csv": str(out_path), "image_count": len(items), "session_count": len(sessions), "sessions": sorted_sessions, "duplicate_sha256_groups": duplicate_sha256_groups}` (zero PII).

3. **`build_manifest_from_labels(labels_csv: pathlib.Path | str, raw_dir: pathlib.Path | str, output_csv: pathlib.Path | str, *, dev_ratio: float = 0.6, seed: int = 0, session_splits: Mapping[str, str] | None = None, path_base: pathlib.Path | str | None = None, allow_duplicate_hashes: bool = False) -> dict[str, object]`**
   - **Write-once immutability:** Normalize `out_path = pathlib.Path(output_csv)`. If `out_path.exists()`, ALWAYS raise `FileExistsError` (mention `split_v2.csv` in message per `EVALUATION_PROTOCOL.md` §2). Never overwrite an existing split manifest.
   - Normalize `raw_path = pathlib.Path(raw_dir)`; raise `FileNotFoundError` if `raw_path` or `labels_csv` is missing (`ValueError` if `raw_path` is not a dir). Let `resolved_raw = raw_path.resolve()`.
   - Read `labels_csv` with `encoding="utf-8-sig"` and `newline=""` (so Excel UTF-8 BOM CSVs work cleanly). Reject missing header or missing any required label column `("file", "session", "consent", "size_band", "ground_truth", "redacted_checked")`, truncated rows (`None` values), or zero data rows with `ValueError`.
   - Validate every row strictly:
     - `file` stripped non-blank, strictly relative (`not pathlib.Path(file_str).is_absolute()`), and resolved path `candidate = (resolved_raw / rel).resolve()` must satisfy `candidate.is_relative_to(resolved_raw)` (else raise `ValueError` for path traversal / outside `raw_dir`). Raise `FileNotFoundError` if `candidate` is not a file.
     - `session` stripped non-blank; `consent` stripped non-blank; `size_band` stripped and in `VALID_SIZE_BANDS`; `ground_truth` stripped non-blank; `redacted_checked` stripped and lowercase `== "yes"` (else raise `ValueError` blocking unredacted/unchecked photos).
     - Optional `doc_type`: if present and stripped non-empty, must be in `VALID_DOC_TYPES` (else `ValueError`).
     - Optional `target_in_crop`: if present and stripped non-empty, lowercase must be in `{"true", "false", "unknown"}` (else `ValueError`), normalized lowercase.
     - Verify `candidate` decodes cleanly via Pillow (`img.verify()`, else `ValueError`) and compute `actual_sha256 = file_sha256(candidate)`. If CSV has a `sha256` column with non-blank stripped value, it must equal `actual_sha256` (case-sensitive lowercase match or mismatch -> `ValueError`). Use `actual_sha256` in the output manifest.
     - Reject duplicate normalized `file` paths across rows with `ValueError`.
   - Resolve `split` per session (`dev` or `test`):
     - If `session_splits is not None`: validate `session_splits` is a `Mapping`, all keys/values are strings in `VALID_SPLITS`, and every session in `rows` is present in `session_splits` (else `ValueError`).
     - Else if `"split"` column exists in `labels_csv` and ANY row has non-blank `"split"`: ALL rows must have non-blank `"split"` in `VALID_SPLITS`, and no session may appear in both `"dev"` and `"test"` (else `ValueError`).
     - Else: compute `assign_session_splits(sessions, dev_ratio=dev_ratio, seed=seed)`.
   - Duplicate content (`sha256`) guard:
     - Group rows by `actual_sha256`.
     - If any `actual_sha256` appears in both `"dev"` and `"test"`, ALWAYS raise `ValueError` (cross-split duplicate image is forbidden even when `allow_duplicate_hashes=True`).
     - If any `actual_sha256` appears `>= 2` times within the same split and `not allow_duplicate_hashes`, raise `ValueError`.
   - Resolve `resolved_base` for storing output `"file"` entries:
     - If `path_base is not None`: validate it is an existing directory (`ValueError` if not), require every image `candidate.is_relative_to(resolved_base)` (else `ValueError`), and store `candidate.relative_to(resolved_base).as_posix()`.
     - Else choose the first base directory containing ALL `candidate` image paths in order:
       1. `out_path.resolve().parent` (so `validate_manifest(out_path)` works with `base_dir=None`),
       2. `_REPO_ROOT.resolve()`,
       3. `resolved_raw`.
       Record `resolved_base` as the chosen base directory.
   - Construct normalized rows with `REQUIRED_MANIFEST_COLUMNS` plus any populated/present optional metadata columns (`doc_type`, `redacted_checked`, `target_in_crop`, `notes`), write `out_path` via `eval.manifest.write_manifest(out_rows, out_path, overwrite=False)`, then run `readiness = audit_pilot_readiness(out_path, base_dir=resolved_base, verify_hashes=True)`.
   - Return zero-PII dict:
     ```python
     {
         "output_csv": str(out_path),
         "base_dir": str(resolved_base),
         "total_rows": summary["total_rows"],
         "splits": summary["splits"],
         "sessions": summary["sessions"],
         "by_size_band": summary["by_size_band"],
         "readiness": readiness,
     }
     ```

4. **`audit_pilot_readiness(manifest_path: pathlib.Path | str, *, base_dir: pathlib.Path | str | None = None, verify_hashes: bool = True, min_dev_sessions: int = 2, min_photos_per_dev_cell: int = 2, min_test_sessions: int = 6) -> dict[str, object]`**
   - Reject non-int or `bool` or `< 1` values for `min_dev_sessions`, `min_photos_per_dev_cell`, `min_test_sessions` with `ValueError`.
   - Call `summary = validate_manifest(manifest_path, base_dir=base_dir, verify_hashes=verify_hashes, require_consent=True)`.
   - Re-read the validated CSV to inspect session x `size_band` counts and `sha256` groups (never returning `ground_truth` or `consent` strings):
     - A session is **complete** when every band in `("small", "medium", "large")` has count `>= 1`.
     - A dev session is **balanced for pilot** when every band has count `>= min_photos_per_dev_cell`.
     - `deficient_dev_cells`: sorted list of `{"session": s, "size_band": b, "count": c, "needed": min_photos_per_dev_cell}` for every `(dev_session, band)` with `c < min_photos_per_dev_cell`.
     - `duplicate_sha256_groups`: sorted list of sorted `file` lists for hashes appearing `>= 2` times.
     - `cross_split_duplicate_sha256`: sorted list of sorted `file` lists where the same hash appears in both `dev` and `test`.
     - `pilot_ready: bool = (len(balanced_dev_sessions) >= min_dev_sessions) and (len(cross_split_duplicate_sha256) == 0)`.
     - `confirmatory_test_ready: bool = (len(complete_test_sessions) >= min_test_sessions) and (len(cross_split_duplicate_sha256) == 0)`.
     - `warnings: list[str]` describing non-fatal readiness gaps (e.g., fewer than `min_dev_sessions` balanced dev sessions, fewer than `min_test_sessions` complete test sessions, unknown `target_in_crop` column/values, or duplicate hashes).
   - Return dict with keys:
     `manifest`, `total_rows`, `splits`, `sessions`, `by_size_band`, `session_band_counts`, `complete_dev_sessions`, `balanced_dev_sessions`, `complete_test_sessions`, `deficient_dev_cells`, `duplicate_sha256_groups`, `cross_split_duplicate_sha256`, `pilot_ready`, `confirmatory_test_ready`, `warnings`.

5. **`main(argv: list[str] | None = None) -> int`**
   - Subcommand `init-labels`: `--raw-dir` (required), `--output` (required), `--default-session` (optional), `--overwrite` (flag).
   - Subcommand `build`: `--labels` (required), `--raw-dir` (required), `--output` (required), `--dev-ratio` (float, default `0.6`), `--seed` (int, default `0`), `--path-base` (optional), `--allow-duplicate-hashes` (flag).
   - Subcommand `check-readiness`: `--manifest` (required), `--base-dir` (optional), `--no-verify-hashes` (flag), `--min-dev-sessions` (int, default `2`), `--min-photos-per-dev-cell` (int, default `2`), `--min-test-sessions` (int, default `6`).
   - All subcommands print single-line JSON with `json.dumps(..., ensure_ascii=True)` and return `0`. Validation/missing-file errors exit non-zero via `parser.error(str(exc))`.

### 1.3 Unspecified (do not assert)
- Exact wording of `ValueError` / `FileNotFoundError` / `FileExistsError` / `SystemExit` strings (assert exception type and at most key field names/paths, never full brittle sentences).
- Exact wording or ordering of `warnings` list strings (assert `isinstance(warnings, list)` of `str` and key booleans `pilot_ready` / `confirmatory_test_ready`).
- Internal error text raised by Pillow for truncated/corrupt images (`discover_raw_images` and `build_manifest_from_labels` only raise `ValueError`).
- Order of optional extra columns beyond `REQUIRED_MANIFEST_COLUMNS` in written manifest CSVs (controlled by `eval.manifest.write_manifest`).

---

## 2. Collection Field Guide (`docs/project/B12_COLLECTION_GUIDE.md` & `docs/zh-TW/B12_COLLECTION_GUIDE.md`)

- Must align 100% with `DATA_POLICY.md`, `EVALUATION_PROTOCOL.md`, `MODE2_EVAL_BRIEF.md`, `eval/dev_pilot.py`, `eval/legibility.py`, and `scripts/build_manifest.py` above.
- Cover:
  1. Target document types (`drug_bag`, `appointment_slip`, `menu`, `price_tag`) and physical redaction checklist before shutter click (covering patient name, ID, birth date, chart number, phone, address, and personal barcodes/QR codes).
  2. Spoken/recorded consent rule (`consent` column) and zero faces/bystanders rule.
  3. Three font-size bands (`small`, `medium`, `large`) + framing for center-crop `target_in_crop` retention (`eval/mode2_diagnostics.py` / `eval/dev_pilot.py`).
  4. Independent sessions (`1 room + 1 day + 1 person = 1 session`), `S = 2 -> 4` dev pilot plan (`2` photos/band/session = `12`–`24` dev photos) -> `S >= 6` held-out test sessions (`~60/40` split, keeping `test` sealed).
  5. Exact PowerShell workflow:
     - `init-labels` -> fill CSV (`consent`, `size_band`, `ground_truth`, `doc_type`, `redacted_checked=yes`) -> `build` (`split.csv`) -> `check-readiness` -> E1 `eval_mode2_ocr.py --split dev` -> `eval/dev_pilot.py` -> `eval/binary_probe.py` (`A-007`) -> `eval/legibility.py` (`B-14`).
- `docs/zh-TW/B12_COLLECTION_GUIDE.md` MUST include the exact human-only Audience Banner immediately below `# <Title>`:
  ```markdown
  > **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/B12_COLLECTION_GUIDE.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
  > 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。
  ```
  with strict Taiwan `zh-TW` glyphs (zero Simplified Chinese characters) and sibling links under `docs/zh-TW/`.

---

## 3. Lane Ownership (Strictly Disjoint Write Sets)

| Lane | Owner / Model | Write Set (Exclusive) | Compute |
|---|---|---|---|
| Lead | Gemini MAIN (`gemini-pro-orchestrator-neon`) | `work/gemini-main/D-20261201T1815Z-gemini-b12a/**`, `work/WORKBOARD.md`, post-edit close-out (`PROGRESS.md`, `work/BACKLOG.md`, `change_log/`, `README*.md`, `docs/zh-TW/{README,REPO_GUIDE}.md`, `ARCHITECTURE.md` only AFTER Mythos finishes) | Post-edit verification (`pytest`) |
| `G9-S1` | `gemini-4-neon` (`medium`) | `scripts/build_manifest.py`, `docs/project/B12_COLLECTION_GUIDE.md` | **NONE (edit-only)** |
| `G9-S2` | `gemini-4-neon` (`medium`) | `tests/test_build_manifest.py`, `docs/zh-TW/B12_COLLECTION_GUIDE.md` | **NONE (edit-only)** |

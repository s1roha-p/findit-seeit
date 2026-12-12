# 2026-12-01 19:15Z — Part D/C Round 11: Mythos R-1 Code Fixes & Pre-B-12 Policy/Protocol Gates

- **Session / Claim:** `D-20261201T1915Z-gemini-r1fx` (Gemini MAIN, branch `part-d/app-shell`, following `fffe86a`).
- **Scope:** Implemented all Mythos `R-1` `[ACK]` code/non-harness fixes (`A-001`, `A-006`, `A-011`, `A-012`, `A-015`, `A-016`, `A-017` items #1–#6 excluding `.agents/`) and user-approved pre-`B-12` policy/protocol gates (`A-002`–`A-010`, `A-013`, `A-014`, `A-018`). Left `V-1` guard entries (`A-019`–`A-026`), `.claude/`, `.agents/`, `.codex/`, `.gemini/`, `data/`, and `advisor/claude/tmp/` untouched.

## Summary of Changes

1. **Dynamic data path helpers & derived raw-output containment (`A-015`, `A-007`, `A-016`):**
   - [src/findsee/config.py](file:///C:/git/findit-seeit/src/findsee/config.py): added `PRIVATE_DATA_DIR`, `get_raw_data_dir()`, `get_runtime_data_dir()`, `get_snapshots_dir()`, `get_manifests_dir()`, `get_private_data_dir()`, `get_presets_file()`, and `ensure_safe_derived_output()` (`git check-ignore` / `data/private/` enforcement).
   - [src/findsee/mode2/cli.py](file:///C:/git/findit-seeit/src/findsee/mode2/cli.py), [eval/mode2_visuals.py](file:///C:/git/findit-seeit/eval/mode2_visuals.py): enforced same-path refusal, `ensure_safe_derived_output()`, pre-existing `FileExistsError`, and `"xb"` exclusive file creation.
2. **Git provenance & E2 clean-tree/manifest-blob gates (`A-003`, `A-017 #3`):**
   - [eval/records.py](file:///C:/git/findit-seeit/eval/records.py): added `get_git_revision()` (`+dirty` check) and `get_git_blob_sha()`, rejected `"unknown"` / `"+dirty"` `git_commit` at `tier == "E2"`, and corrected `write_record` docstring (`exclusive-create`).
   - [eval/bench_mode2_fps.py](file:///C:/git/findit-seeit/eval/bench_mode2_fps.py), [eval/bench_mode2_camera.py](file:///C:/git/findit-seeit/eval/bench_mode2_camera.py): delegated `_git_revision()` to `get_git_revision()` and enforced clean trees before E2 runs.
   - [work/results/README.md](file:///C:/git/findit-seeit/work/results/README.md): added pre-`A-003` erratum table documenting the 10 prior E0/E1 records.
3. **Manifest privacy, EXIF stripping, session pinning & write-once (`A-001`, `A-004`, `A-005`, `A-008`, `A-016`):**
   - [eval/manifest.py](file:///C:/git/findit-seeit/eval/manifest.py): enforced `VALID_CONSENT_CODES` (`self`, `resident-spoken`, `mockup`), neutral ASCII `NEUTRAL_SESSION_RE` / `NEUTRAL_FILE_SEGMENT_RE`, `SIDECAR_GROUND_TRUTH_RE`, `read_manifest_rows` (`utf-8-sig`, surplus/truncated row refusal), `has_image_exif`, `sanitize_image_strip_metadata`, `validate_manifest(..., reject_exif=True)`, `pinned_dev`, and exclusive `"x"` `write_manifest`.
   - [scripts/build_manifest.py](file:///C:/git/findit-seeit/scripts/build_manifest.py): added `sanitize` subcommand, `--ground-truth-sidecar` gate for real `drug_bag` images, `--pinned-dev`, and optional `target_box`; updated [tests/fixtures/mode2_zh_synth/manifest.csv](file:///C:/git/findit-seeit/tests/fixtures/mode2_zh_synth/manifest.csv) (`consent=mockup`).
4. **OCR evaluator hardening, CER normalization, working size, `target_box`, sealed `test` & `dev_pilot` (`A-001`, `A-002`, `A-009`, `A-010`, `A-011`):**
   - [eval/ocr.py](file:///C:/git/findit-seeit/eval/ocr.py): added `DEFAULT_CER_NORMALIZATION = "nfkc_no_whitespace"` and `VALID_CER_NORMALIZATIONS`.
   - [eval/eval_mode2_ocr.py](file:///C:/git/findit-seeit/eval/eval_mode2_ocr.py): `load_manifest` now validates the full CSV via `validate_manifest` + `read_manifest_rows` first and resolves optional `--ground-truth-sidecar`; downscales oversized inputs via `INTER_AREA` to `--working-max-side 1280`; derives per-variant `target_in_crop` via `is_target_box_in_crop` when `target_box` is supplied; gates `--split test` strictly to `--tier E2 --write-record` with registered presets, clean tree + committed `manifest_git_blob`, and `--supersedes` on repeat E2 runs; emits metrics JSON to `stderr` if `write_record` raises.
   - [eval/dev_pilot.py](file:///C:/git/findit-seeit/eval/dev_pilot.py): refuses `test`-split payloads and surplus CSV roster cells.
5. **Legibility privacy & write-once charts (`A-006`, `A-016`):**
   - [eval/legibility.py](file:///C:/git/findit-seeit/eval/legibility.py): enforces `READER_ID_PATTERN = r"^R[0-9]{2}$"`, unique `(reader_id, condition)`, `VALID_MISSING_REASONS`, numeric-only `ALLOWED_DISPLAY_SETUP_KEYS`, repeatable `--answer-key` verification, write-once `generate` (`FileExistsError` / `"xb"`), and E2 clean-tree gate.
   - [scripts/prepare_legibility_kit.py](file:///C:/git/findit-seeit/scripts/prepare_legibility_kit.py): numeric-only `display_setup` template defaults, updated `PROCTOR_GUIDE.md` instructions, and targeted overwrite cleanup before write-once `generate`.
6. **App shell raw-crop OCR, reset handlers, `--share` gate & runtime cache (`A-012`, `A-013`, `A-014`):**
   - [src/findsee/app/controller.py](file:///C:/git/findit-seeit/src/findsee/app/controller.py): `enhance_mode2(..., run_ocr=True)` runs OCR on raw `_crop_center(image_bgr, preset.zoom)` (upscaled via `INTER_CUBIC` only if below `MIN_SIDE`).
   - [src/findsee/app/main.py](file:///C:/git/findit-seeit/src/findsee/app/main.py): `_on_load_sample` and interactive `mode2_source_image.{input,upload,clear}` events reset stale enhanced preview, OCR output, and status without breaking `"放大看"` handoff; `mode1_audio` hidden on stub demo; `--share` refused for non-stub controllers; `GRADIO_CACHE` / `GRADIO_TEMP_DIR` scoped under `data/runtime/` with `delete_cache=(3600, 86400)` and exit cleanup.
7. **Paired English / `zh-TW` docs, tests & ledger updates (`A-017`, `A-018`):**
   - Updated paired EN (`docs/project/`) and strict Taiwan `zh-TW` (`docs/zh-TW/`) docs: `DATA_POLICY.md`, `EVALUATION_PROTOCOL.md`, `MODE2_EVAL_BRIEF.md`, `ARCHITECTURE.md`, `B12_COLLECTION_GUIDE.md`, and `RESEARCH_ADVISOR.md`.
   - Marked `A-001`–`A-018` `[DONE]` in [advisor/claude/advice.md](file:///C:/git/findit-seeit/advisor/claude/advice.md), updated [work/BACKLOG.md](file:///C:/git/findit-seeit/work/BACKLOG.md), released `work/WORKBOARD.md` claim, and appended [PROGRESS.md](file:///C:/git/findit-seeit/PROGRESS.md).

## Verification (`conda` env `findsee`, CPU)

- `conda run -n findsee --no-capture-output python advisor/claude/tmp/r1_a001_manifest_bypass.py` -> prints `FIXED`, exit `1`.
- `conda run -n findsee --no-capture-output python advisor/claude/tmp/r1_a006_legibility_reader_fields.py` -> prints `FIXED`, exit `1`.
- `conda run -n findsee --no-capture-output python eval/manifest.py validate --manifest tests/fixtures/mode2_zh_synth/manifest.csv` -> exit `0` (`"total_rows": 6`, `"verified_hashes": true`).
- `conda run -n findsee --no-capture-output pytest -q` -> `1145 passed in 24.98s` (`FULL_PYTEST_EC=0`).
- Pure 7-bit ASCII check across `src/`, `eval/`, `tests/`, `scripts/` and EN/`zh-TW` docs parity/BOM/links audit clean.

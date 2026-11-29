# Runner Brief `G2-S2` — Manifest Tool (`B-12`) & Mode 2 Visual Grids / Zh-TW Card Renderer

- **Parent session:** `C-20261129T1720Z-gemini-9a4e` (Gemini MAIN lead)
- **Contract source:** Read `work/gemini-main/C-20261129T1720Z-gemini-9a4e/LANES.md` sections 1.3, 1.4, and 2, plus `eval/records.py` (for `file_sha256`), `eval/simulate.py` (`DEFAULT_PARAMS_VERSION`, `simulate`), `findsee/mode2/pipeline.py` (`_validate_image`, `enhance`), `findsee/mode2/presets.py` (`get_preset`), `findsee/mode2/live.py` (`draw_status`, `_ascii_label`).
- **Write scope (strict):**
  1. Create `eval/manifest.py`
  2. Create `eval/mode2_visuals.py`
- **Hard constraints:**
  - Pure ASCII in all Python files (`b < 128`); no non-ASCII characters anywhere in comments, docstrings, or string literals.
  - Follow `CLAUDE.md` rule 1.4 comment discipline: module docstring, function docstrings, inline comments on every block/variable/helper.
  - Zero automatic writes under `data/`.
  - Reuse existing repo helpers (`file_sha256`, `simulate`, `_validate_image`, `enhance`, `get_preset`, `draw_status`, `_is_real_number` or clean local `_is_finite_real`) rather than duplicating logic.
  - Edit-only runner: do NOT run pytest, Python commands, git commands, installs, or edit files outside the 2 paths above.
- **Key implementation notes:**
  1. In `eval/manifest.py`:
     - Enforce exact schema & edge cases in `LANES.md` §1.3 (`REQUIRED_MANIFEST_COLUMNS`, `VALID_SPLITS`, `VALID_SIZE_BANDS`, `assign_session_splits`, `validate_manifest`, `write_manifest`, `main`).
     - Reject cross-split session leakage with a `ValueError` naming at least one leaking session ID; reject `overwrite=False` on an existing `output_path` with `FileExistsError` BEFORE writing; validate rows completely before opening/writing any file.
     - Use UTF-8 CSV (`newline=""`) and pure ASCII `json.dumps(..., ensure_ascii=True)` in `main()`.
  2. In `eval/mode2_visuals.py`:
     - In `render_synthetic_card`: load Pillow (`Image`, `ImageDraw`, `ImageFont`). Note font loading: probe `DEFAULT_CJK_FONT_CANDIDATES` when `font_name is None` (catching `OSError`) and fall back to `ImageFont.load_default()`; when `font_name` is explicitly given and fails `truetype()`, raise `OSError` / `ValueError`. Fit/wrap or scale line placement carefully inside the inner rectangle `margin_ratio` (`[margin_ratio*W .. (1-margin_ratio)*W] x [margin_ratio*H .. (1-margin_ratio)*H]`) so high `zoom` presets (including `amd` at `zoom=3.0` when `margin_ratio=0.34`) never crop characters! Clip deterministic Gaussian noise (`np.random.default_rng(seed)`) and convert RGB -> BGR contiguous `uint8`.
     - In `make_comparison_grid` and `make_denoiser_grid`: keep input immutable (`_validate_image`), validate all presets/denoisers up front, sanitize preset labels with printable ASCII (`0x20-0x7E`, fallback `_`) before passing to `draw_status`, use `cv2.imencode(".png", ...)` + `Path.write_bytes(...)` in CLI `main()` for Unicode-safe paths on Windows.
- **Hand-back report:** List the 2 created files, exported symbols, edge cases covered, and confirm pure ASCII (`0` bytes `>= 128`) and no outside edits.

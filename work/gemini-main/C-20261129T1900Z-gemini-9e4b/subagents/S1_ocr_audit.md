# Runner Brief `G4-S1` — OCR Zero-PII Audit Fields & Session Summary (`A-005`)

- **Parent session:** `C-20261129T1900Z-gemini-9e4b` (Gemini MAIN lead)
- **Contract source:** Read `work/gemini-main/C-20261129T1900Z-gemini-9e4b/LANES.md` sections 1.1, 1.2, and 2, plus existing `eval/ocr.py` and `eval/eval_mode2_ocr.py`.
- **Write scope (strict):**
  1. `eval/ocr.py`
  2. `eval/eval_mode2_ocr.py`
- **Blind-room constraint:** MUST NOT read `tests/eval/test_ocr.py` or `tests/eval/test_eval_mode2_ocr.py` (edited concurrently by peer Lane C7).
- **Hard constraints:**
  - Pure ASCII (`b < 128`) in both files.
  - Full `CLAUDE.md` rule 1.4 comment/docstring discipline on every edited/new block, line, and variable.
  - Edit-only runner: do NOT run `pytest`, `python`, `git`, installs, downloads, or launch subagents.
  - Preserve 100% backward compatibility with existing `compute_cer`, `load_manifest` (`MANIFEST_FIELDS`), `by_size_band` (5 keys), `evaluate_preset`, and `compare_denoisers` (`json.dumps(compare_denoisers(...)[m]) == json.dumps(evaluate_preset(...))`).
  - **Privacy:** Never leak `ground_truth` or recognized OCR text into `per_item`, stdout JSON, or record JSON!
- **Key implementation notes:**
  - In `eval/ocr.py`: implement `compute_cer_details(reference, hypothesis, *, ignore_whitespace=True)` returning `{"cer", "ref_len", "edit_distance", "null_reason"}` and make `compute_cer(...)` delegate cleanly to `compute_cer_details(...)["cer"]` without duplicating DP code. Add `"compute_cer_details"` to `__all__`.
  - In `eval/eval_mode2_ocr.py`:
    - Validate optional `target_in_crop` column in `load_manifest` (accept blank/`None` or case-insensitive `"true"/"1"/"yes"` / `"false"/"0"/"no"`, raise `ValueError` otherwise) while keeping `selected` values as `str` from CSV; parse `target_in_crop` cleanly via a shared helper inside `_evaluate_presets` (so direct dict rows with `bool`/`str`/`None` also work and reject invalid values with `ValueError`).
    - Populate all 8 new zero-PII audit keys on every `per_item` dict using `compute_cer_details`, plus `summarize_by_session(items)` attached as `"session_summary"` on `_preset_result`, and `"session_count": session_count` inside `record["dataset"]` in `main(..., --write-record)`.
- **Hand-back report:** Confirm edited files, exported symbols, edge cases checked, and `0` bytes `>= 128`.

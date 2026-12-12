# Round 5 Lane Contract & Write-Set Freeze (`C-20261129T1900Z-gemini-9e4b`)

- **Lead orchestrator:** Gemini MAIN `C-20261129T1900Z-gemini-9e4b` (Part C + user-authorized Part D `eval/`)
- **Peer orchestrator:** Codex MAIN `C-20261129T1900Z-codex-5a8c` (reused standing thread `mcp:launch:02eba735a4ba0e2eb814637d1c695d32eab8aacdf88ce60db4cdebfc449bfa95`, `freshContext: true`)
- **Blind-room rule (`docs/project/ORCHESTRATION_METHOD.md`):** Codex Lane C7 updates blind contract tests for `eval/ocr.py`, `eval/eval_mode2_ocr.py`, and `eval/legibility.py` strictly from §1 below without inspecting Lane G4's implementations during edits, and Lane G4 runners `G4-S1` and `G4-S2` must not inspect `tests/eval/`.

## §1. Frozen Public Interfaces & Invariants (A-003 & A-005 Upgrades)

All new/edited Python files MUST be strictly ASCII (`b < 128`, using `\uXXXX` escapes for Traditional Chinese literals), keep standalone `sys.path` bootstrap (`_REPO_ROOT / "src"`, `_REPO_ROOT`) in `eval/` scripts, and follow `CLAUDE.md` rule 1.4 comment/docstring discipline.

### 1.1 `eval/ocr.py` (`compute_cer_details`, A-005)
- Add `"compute_cer_details"` to `__all__` (preserving all existing exports).
- `compute_cer_details(reference: str, hypothesis: str, *, ignore_whitespace: bool = True) -> dict[str, object]`:
  - Reject non-`str` `reference` or `hypothesis` (`TypeError`), and non-`bool` `ignore_whitespace` (`TypeError`).
  - Normalize whitespace identically to `compute_cer`: `"".join(s.split())` when `ignore_whitespace=True`, else raw `s`.
  - When `len(ref) == 0`: return `{"cer": None, "ref_len": 0, "edit_distance": None, "null_reason": "empty_normalized_reference"}`.
  - Otherwise: compute exact character-level Levenshtein edit distance `edit_distance` and return `{"cer": float(edit_distance / len(ref)), "ref_len": int(len(ref)), "edit_distance": int(edit_distance), "null_reason": None}`.
- `compute_cer(reference, hypothesis, *, ignore_whitespace=True)` delegates cleanly to `compute_cer_details(...)["cer"]`, preserving exact backward-compatible behavior and return values.

### 1.2 `eval/eval_mode2_ocr.py` (A-005 zero-PII audit fields & T-1 session summary)
- Define/export `summarize_by_session` alongside existing functions (`load_manifest`, `evaluate_preset`, `compare_denoisers`, `main`, etc.).
- Optional manifest column `target_in_crop`:
  - `MANIFEST_FIELDS` remains `("file", "session", "split", "sha256", "size_band", "ground_truth")` so existing manifests without `target_in_crop` remain valid.
  - When `target_in_crop` is present on a selected row (in `load_manifest` or in `rows` passed directly to `evaluate_preset` / `compare_denoisers`): blank/whitespace-only or `None` -> `None`; case-insensitive `"true"/"1"/"yes"` (or `bool True`) -> `True`; case-insensitive `"false"/"0"/"no"` (or `bool False`) -> `False`; any other value raises `ValueError` (during `load_manifest` and during evaluation).
  - Note: `load_manifest` keeps `rows` values as `str` (preserving `dict[str, str]` compatibility) after validating `target_in_crop` format when non-empty.
- Each `per_item` entry inside `_evaluate_presets` preserves all 6 existing keys (`file`, `size_band`, `cer_original`, `cer_original_sim`, `cer_enhanced_sim`, `improved`) and adds 8 zero-PII audit keys:
  - `"session"`: `str(row["session"])` (require `session` present and non-empty stripped when grouping; `load_manifest` or direct `rows` with `"session"`).
  - `"ref_len"`: `int` (same across all 3 arms, from `compute_cer_details`).
  - `"edit_distance_original"`: `int | None`
  - `"edit_distance_original_sim"`: `int | None`
  - `"edit_distance_enhanced_sim"`: `int | None`
  - `"null_reason"`: `str | None` (`"empty_normalized_reference"` if `ref_len == 0`, else `None`)
  - `"target_in_crop"`: `bool | None`
  - `"paired_diff"`: `float | None` (`float(cer_original_sim - cer_enhanced_sim)` when both `cer_original_sim` and `cer_enhanced_sim` are non-`None`, else `None`).
  - Zero personal text (`ground_truth` or OCR transcripts) may appear in `per_item`, stdout JSON, or saved record JSON!
- `summarize_by_session(items: Sequence[Mapping[str, object]]) -> dict[str, object]`:
  - Reject non-`Sequence` or bare `str`/`bytes`/`bytearray` (`ValueError`); validate each item is a `Mapping` with non-empty stripped `str` `"session"` and `size_band in SIZE_BANDS` (`ValueError`).
  - Group items by `session` (sorted keys). For each session `sid`:
    - `band_counts`: `{band: count of items in band}` (all items, even if `paired_diff is None`).
    - `band_mean_diff`: `{band: mean of non-None paired_diff in band, or None if no numeric paired_diff in band}`.
    - `has_all_bands`: `all(band_mean_diff[b] is not None for b in SIZE_BANDS)`.
    - `equal_band_mean_diff`: `(sum(band_mean_diff[b] for b in SIZE_BANDS) / len(SIZE_BANDS))` if `has_all_bands` else `None`.
    - `session_win`: `(equal_band_mean_diff > 0.0)` if `equal_band_mean_diff is not None` else `None`.
  - Return:
    `{"n_sessions": len(sessions), "n_complete_sessions": count(has_all_bands), "session_wins": count(session_win is True), "session_ties_or_losses": count(session_win is False), "wins": count(paired_diff > 0), "ties": count(paired_diff == 0), "losses": count(paired_diff < 0), "undefined_pairs": count(paired_diff is None), "sessions": {sid: {...}}}`.
- `_preset_result`:
  - Keep `by_size_band` 5-key per-band schema (`n`, `cer_original`, `cer_original_sim`, `cer_enhanced_sim`, `improved_share`) **unchanged**!
  - Add `"session_summary": summarize_by_session(items)` at the top level of each preset result dict (preserving `compare_denoisers` serialized parity with `evaluate_preset`).
- `main(..., --write-record)`: include `"session_count": session_count` inside `record["dataset"]` (alongside `manifest`, `manifest_sha256`, `split`, `n`).

### 1.3 `eval/legibility.py` (`A-003` 4-sheet reverse-pair generation & `A-005` `audit_legibility_scores`)
- Add `"audit_legibility_scores"` to `__all__` (8 total exports).
- Keep `summarize_legibility_scores(entries)` validation and return schema **100% unchanged** (`overall` + `by_condition` with the 8 existing keys).
- `generate` subcommand:
  - Renders both `DEFAULT_FORM_A_LINES` and `DEFAULT_FORM_B_LINES` with `margin_ratio=0.34`, and writes **all four** simulated charts into `--out-dir`:
    - `form_a_sim.png` (`simulate(chart_a, cond, ver)`)
    - `form_b_enhanced_sim.png` (`simulate(enhance(chart_b, preset), cond, ver)`)
    - `form_b_sim.png` (`simulate(chart_b, cond, ver)`)
    - `form_a_enhanced_sim.png` (`simulate(enhance(chart_a, preset), cond, ver)`)
  - Writes `answer_key.json` containing:
    - existing keys: `condition`, `preset`, `simulate_version`, `seed`, `margin_ratio`, `font_sizes`, `form_a`, `form_b` (preserved for backward compatibility)
    - `"sheets"`: dict with keys `"form_a_sim"`, `"form_b_enhanced_sim"`, `"form_b_sim"`, `"form_a_enhanced_sim"`, each holding `{"file": filename, "sha256": file_sha256(path), "form": "A"|"B", "arm": "simulated_only"|"enhanced_then_simulated", "lines": list(...) }`
    - `"schedules"`: `{"sim_first": {"order": "sim_first", "first_sheet": "form_a_sim.png", "second_sheet": "form_b_enhanced_sim.png", "sim_form": "A", "sim_sheet": "form_a_sim.png", "enhanced_form": "B", "enhanced_sheet": "form_b_enhanced_sim.png"}, "enhanced_first": {"order": "enhanced_first", "first_sheet": "form_a_enhanced_sim.png", "second_sheet": "form_b_sim.png", "sim_form": "B", "sim_sheet": "form_b_sim.png", "enhanced_form": "A", "enhanced_sheet": "form_a_enhanced_sim.png"}}`.
  - Prints ASCII JSON (`ensure_ascii=True, allow_nan=False`) containing `condition`, `preset`, `simulate_version`, `seed`, `out_dir`, `form_a_sim`, `form_b_enhanced_sim`, `form_b_sim`, `form_a_enhanced_sim`, `answer_key`.
- `audit_legibility_scores(entries: Sequence[Mapping[str, object]]) -> dict[str, object]`:
  - Validates base schema identically to `summarize_legibility_scores` (`reader_id`, `condition`, `order`, `smallest_sim_pt`, `smallest_enhanced_pt` -> `ValueError`).
  - Validates optional audit keys per entry (`ValueError`):
    - `sim_status` / `enhanced_status`: if omitted or `None`, inferred (`"read"` if `pt is not None`, `"unreadable"` if `pt is None`); if provided, must be in `("read", "unreadable", "missing")` and consistent with `pt` (`"read"` requires `pt is not None`; `"unreadable"` or `"missing"` requires `pt is None`).
    - `missing_reason`: if either `sim_status == "missing"` or `enhanced_status == "missing"`, `missing_reason` MUST be a non-empty stripped `str`; if neither arm is `"missing"`, `missing_reason` MUST be omitted or `None`.
    - `sim_form` / `enhanced_form`: optional (`None` allowed); if provided must be `"A"` or `"B"`; if both provided, `sim_form != enhanced_form`.
    - `condition_order`: optional (`None` or non-empty stripped `str`).
    - `target_in_crop`: optional (`None` or `bool`).
    - `chart_sha256`: optional (`None`, non-empty stripped `str`, or `Mapping` with non-empty stripped `str` keys & values).
    - `display_setup`: optional (`None` or `Mapping[str, object]`).
  - Outcome rule (`T-1` §1):
    - `"missing"` if `sim_status == "missing" or enhanced_status == "missing"`
    - `"tie"` if `sim_status == "unreadable" and enhanced_status == "unreadable"`
    - `"win"` if `sim_status == "unreadable" and enhanced_status == "read"`
    - `"loss"` if `sim_status == "read" and enhanced_status == "unreadable"`
    - numeric both `"read"`: `"win"` if `enh_pt < sim_pt`, `"tie"` if `enh_pt == sim_pt`, `"loss"` if `enh_pt > sim_pt`.
  - Summary block keys (`overall`, each `by_condition[cond]`, each `by_order[ord]` — `None` when slice is empty except `overall` always dict):
    `n`, `completed_pairs` (`wins + ties + losses`), `wins`, `ties`, `losses`, `missing_pairs`, `unreadable_sim`, `unreadable_enhanced`, `missing_sim`, `missing_enhanced`, `win_share_completed` (`wins / completed_pairs` if `completed_pairs > 0` else `None`).
  - Returns `{"overall": ..., "by_condition": {c: ... for c in SUPPORTED_CONDITIONS}, "by_order": {o: ... for o in ("sim_first", "enhanced_first")}, "records": [...]}` where each element of `"records"` preserves the normalized deidentified entry (`reader_id`, `condition`, `order`, `sim_form`, `enhanced_form`, `smallest_sim_pt`, `smallest_enhanced_pt`, `sim_status`, `enhanced_status`, `missing_reason`, `outcome`, `condition_order`, `target_in_crop`, `chart_sha256`, `display_setup`).
- `score` subcommand:
  - Runs both `summary = summarize_legibility_scores(loaded)` and `audit = audit_legibility_scores(loaded)`.
  - Prints ASCII JSON `{"summary": summary, "audit": audit, "record_id": ...}` (and `"record_path"` when `--write-record` is set).
  - With `--write-record`: writes `record["metrics"] = {**summary, "audit": audit}` (preserving `overall` and `by_condition` at top level of `record["metrics"]` plus `"audit"`).
- **Unspecified (do not assert):** Exact wording of `ValueError`/`TypeError` messages, helper names not listed in `__all__`, or exact PNG pixel bytes beyond valid decodable PNG files.

## §2. Disjoint Write Sets

- **Lane G4 (Gemini lead `C-20261129T1900Z-gemini-9e4b` + runners `G4-S1`, `G4-S2`):**
  - `G4-S1`: `eval/ocr.py`, `eval/eval_mode2_ocr.py`
  - `G4-S2`: `eval/legibility.py`
  - Lead integration & docs: `docs/project/MODE2_EVAL_BRIEF.md`, `advisor/codex/advice.md`, `work/gemini-main/C-20261129T1900Z-gemini-9e4b/**`, `change_log/2026-11-29_19-00_part-cd-round5-a003-a005-audit-and-reverse-charts.md`, `PROGRESS.md`, `work/BACKLOG.md`, `work/WORKBOARD.md`
- **Lane C7 (Codex peer `C-20261129T1900Z-codex-5a8c`):**
  - `tests/eval/test_ocr.py`, `tests/eval/test_eval_mode2_ocr.py`, `tests/eval/test_legibility.py`
  - `docs/project/ARCHITECTURE.md` (remove Round 4 pending phrasing; document `MODE2_EVAL_BRIEF.md`, `compute_cer_details`, `summarize_by_session`, `audit_legibility_scores`)
  - `work/codex-main/C-20261129T1900Z-codex-5a8c/**`
  - `change_log/2026-11-29_19-00_part-cd-round5-blind-tests-and-arch-sync.md`
  - Last cell of C7 row in `work/WORKBOARD.md`

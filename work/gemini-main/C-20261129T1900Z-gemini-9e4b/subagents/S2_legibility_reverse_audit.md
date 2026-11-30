# Runner Brief `G4-S2` — B-14 Reverse-Pair 4-Sheet Generation (`A-003`) & Audit Scorer (`A-005`)

- **Parent session:** `C-20261129T1900Z-gemini-9e4b` (Gemini MAIN lead)
- **Contract source:** Read `work/gemini-main/C-20261129T1900Z-gemini-9e4b/LANES.md` sections 1.3 and 2, plus existing `eval/legibility.py`.
- **Write scope (strict):**
  1. `eval/legibility.py`
- **Blind-room constraint:** MUST NOT read `tests/eval/test_legibility.py` (edited concurrently by peer Lane C7).
- **Hard constraints:**
  - Pure ASCII (`b < 128`, using `\uXXXX` escapes for Traditional Chinese phrases).
  - Full `CLAUDE.md` rule 1.4 comment/docstring discipline on every edited/new block, line, and variable.
  - Edit-only runner: do NOT run `pytest`, `python`, `git`, installs, downloads, or launch subagents. Do NOT touch `data/`.
  - Keep `summarize_legibility_scores(entries)` 100% identical in validation and 8-key output structure!
- **Key implementation notes:**
  - Add `"audit_legibility_scores"` to `__all__` (8 total exports).
  - Extend `_run_generate` to render and write ALL 4 sheets (`form_a_sim.png`, `form_b_enhanced_sim.png`, `form_b_sim.png`, `form_a_enhanced_sim.png`) with `margin_ratio=0.34`, record `sheets` (including `file_sha256` per PNG) and `schedules` (`sim_first`, `enhanced_first`) alongside backward-compatible `form_a`/`form_b` in `answer_key.json`, and include all 4 PNG paths in stdout ASCII JSON.
  - Implement `audit_legibility_scores(entries)` validating optional audit fields (`sim_status`, `enhanced_status`, `missing_reason`, `sim_form`, `enhanced_form`, `condition_order`, `target_in_crop`, `chart_sha256`, `display_setup`) and computing `overall`, `by_condition`, `by_order`, and deidentified `records` per `LANES.md` §1.3 (`missing` vs `unreadable` kept strictly distinct; missing-pair win/tie/loss excludes missing pairs from `completed_pairs` denominator).
  - Update `_run_score` so stdout JSON includes `{"summary": summary, "audit": audit, "record_id": ...}` (with `record_path` if `--write-record`) and `record["metrics"] = {**summary, "audit": audit}` when `--write-record` is passed.
- **Hand-back report:** Confirm `eval/legibility.py` exported symbols, validation rules covered, and `0` bytes `>= 128`.

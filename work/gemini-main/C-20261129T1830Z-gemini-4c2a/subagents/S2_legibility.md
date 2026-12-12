# Runner Brief `G3-S2` — B-14 Human Legibility Eye-Chart & Score Aggregator

- **Parent session:** `C-20261129T1830Z-gemini-4c2a` (Gemini MAIN lead)
- **Contract source:** Read `work/gemini-main/C-20261129T1830Z-gemini-4c2a/LANES.md` sections 1.3 and 2, plus `eval/mode2_visuals.py` (`DEFAULT_CJK_FONT_CANDIDATES`, `_load_font` pattern), `eval/simulate.py`, `eval/records.py`, `findsee/mode2/pipeline.py`, `findsee/mode2/presets.py`, `findsee/types.py`.
- **Write scope (strict):**
  1. Create `eval/legibility.py`
- **Hard constraints:**
  - Pure ASCII in Python source (`b < 128`; all Traditional Chinese strings in `DEFAULT_FORM_A_LINES` and `DEFAULT_FORM_B_LINES` MUST use `\uXXXX` escapes, e.g. `\u65e9\u9910\u5f8c\u670d\u7528`!).
  - Standalone `sys.path` bootstrap (`_REPO_ROOT / "src"`, `_REPO_ROOT`) at top before local imports.
  - Full `CLAUDE.md` rule 1.4 comment/docstring discipline.
  - Zero automatic writes under `data/` (only write outputs under `--out-dir` or `--write-record` -> `write_record(..., results_dir=results_dir)`).
  - Edit-only runner: do NOT run pytest, python, git, installs, or edit other files.
- **Key details:**
  - Reuse `DEFAULT_CJK_FONT_CANDIDATES` / `_load_font` cleanly from `eval/mode2_visuals.py`, `_is_real_number` from `findsee.types`, `SUPPORTED_CONDITIONS` / `DEFAULT_PARAMS_VERSION` / `simulate` from `eval.simulate`, `enhance` from `findsee.mode2.pipeline`, `get_preset` from `findsee.mode2.presets`, `make_record_id` / `write_record` from `eval.records`.
  - Keep Form A and Form B synthetic Traditional Chinese phrases completely distinct (no shared lines, zero personal info).
  - Ensure `summarize_legibility_scores` handles empty sequences (`n=0`, `None` medians, `0` unreadable) and partially `None` paired entries cleanly without returning `0` for unmeasured medians!
- **Hand-back report:** Confirm `eval/legibility.py` exported symbols, validation coverage, and `0` bytes `>= 128`.

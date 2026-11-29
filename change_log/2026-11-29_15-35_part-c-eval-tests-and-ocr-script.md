# 2026-11-29_15-35_part-c-eval-tests-and-ocr-script — Mode 2 OCR evaluation and independent contract tests

- **Status:** STAGED (static review complete, lead integration pending)
- **Agent / part:** codex (Lane C4, `C-20261129T1535Z-codex-8a3f`) / C and D (evaluation)
- **Backlog id:** B-09, B-11
- **Commit(s):** uncommitted on `part-c/dual-orch-test`
- **Baseline:** none for the new evaluation APIs

## Files

- `eval/eval_mode2_ocr.py` — manifest validation, Unicode-safe image decode, three-arm CER, denoiser comparisons and explicit record opt-in.
- `tests/eval/test_simulate.py`, `tests/eval/test_records.py`, `tests/eval/test_ocr.py` — independent harness contract tests.
- `tests/eval/test_eval_mode2_ocr.py` — synthetic PNG/BMP manifests and fake OCR exercise comparison, aggregation, CLI gates, Unicode and persistence.
- `work/codex-main/C-20261129T1535Z-codex-8a3f/` — session, runner briefs and handback.

## What and why

B-09 can score the original, simulated original and simulated enhanced arms with a fixed condition, simulation version and OCR language. B-11 has observable API tests written from the lead's frozen contract. The optional record path uses the immutable writer, and transcripts and ground truth stay out of the output.

## Evidence

| What | Before | After | Record IDs | Tier | Split, n |
|---|---|---|---|---|---|
| Lane C4 code and test fixtures | No evaluator or blind test modules | Line-by-line PowerShell/static review of five files, zero disallowed Python bytes, 46 functions and 128 expected test cases | [HANDBACK.md](../work/codex-main/C-20261129T1535Z-codex-8a3f/HANDBACK.md) | Static | Synthetic fixtures, no runtime results |

## Interfaces touched

New B-09 entry points `load_manifest`, `evaluate_preset`, `compare_denoisers` and `main` implement the lead's frozen `LANES.md` section 1. The three B-11 helper interfaces are exercised by their public tests.

## Rollback

If the lead drops this uncommitted change, remove the five Python files listed above and update the C4 handback and change-log status. The B-11 harness is in the lead's lane and can be used independently of the C4 script.

## Platform coverage

Static checks ran in Windows PowerShell. The lead owns Python, pytest and CLI checks in conda `findsee`. macOS and Linux have no runtime coverage from this lane.

## Comment discipline

Reviewed the purpose, units and data shapes in comments for the evaluation and test code. Functions and fixtures have docstrings. Python files contain printable ASCII and LF only.

## Notes and follow-ups

The default manifest is the protocol's `data/manifests/split.csv` with OCR columns. Real CER measurements require the selected PaddleOCR backend and an eligible manifest. C4 produced no measurement records.

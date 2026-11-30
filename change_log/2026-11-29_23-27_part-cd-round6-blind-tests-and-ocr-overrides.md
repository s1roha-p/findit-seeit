# Round 6 OCR preset overrides and blind contract tests

- **Status:** STAGED
- **Agent / part:** Codex MAIN C8 (`C-20261129T2327Z-codex-a9ce`) / C and D (evaluation)
- **Backlog IDs:** B-09, B-10, B-11, B-13
- **Commit:** Uncommitted on `part-c/dual-orch-test`
- **Baseline:** Round 5 working tree on `e331a76`, with Round 6 behavior in the [frozen lane contract](../work/gemini-main/C-20261129T2327Z-gemini-e722/LANES.md).

## Files

- `eval/eval_mode2_ocr.py` validates six CLI overrides through the shared preset builder before reading a manifest.
- `tests/eval/test_eval_mode2_ocr.py` checks isolated overrides, an override shared across a denoiser sweep, and early parser errors.
- `tests/mode2/test_roi.py` and `tests/eval/test_mode2_diagnostics.py` check the frozen crop handoff and diagnostic APIs with synthetic images.
- `tests/eval/test_bench_mode2_fps.py` and `tests/eval/test_bench_mode2_camera.py` check overrides, sweep validation, result labels, and record metadata.
- `docs/project/ARCHITECTURE.md` adds the ROI and diagnostics modules and documents the OCR flags.
- The lane's `SESSION.md`, `HANDBACK.md`, and final workboard cell record verification and ownership.

## What and why

Use the same preset validation in the demo CLI and OCR evaluation so a one-factor comparison can keep every other
setting fixed. Reject a fixed denoiser combined with a denoiser sweep before opening or hashing the evaluation
manifest. Blind tests derive expected outcomes from the frozen Round 6 interfaces, including unchanged schemas for
the existing benchmark paths.

## Evidence

| Check | Result |
|---|---|
| Targeted OCR pytest | 64 passed in 1.03 s with synthetic fixtures and injected OCR. |
| ASCII and `py_compile` | 6/6 touched Python files passed both checks. |
| Integrated pytest | Pending lead integration. |

No evaluation record IDs. [Session record and retry details](../work/codex-main/C-20261129T2327Z-codex-a9ce/SESSION.md)

## Interfaces touched

The OCR CLI adds preset options and preserves its public Python exports. The two new test modules cover the
ROI and diagnostics public APIs. The benchmark test additions cover opt-in variants and compatible output.

## Rollback

Reverse the C8 changes to the evaluator, the three existing test modules, and the architecture document. Remove the
two new C8 test modules and update the lane handback status. Roll back these edits independently of the Round 5
working-tree changes and G5 implementation files.

## Platform coverage

Windows 10 CPU, conda `findsee`, Python 3.11.18. Other platforms and real camera or OCR performance were outside
the lane's verification run.

## Comment discipline

The Python additions describe public behavior, synthetic fixture shapes and types, and the expected validation,
timing, and record fields through comments and docstrings.

# Round 4 blind contracts, OCR baseline reuse, and architecture sync

- **Status:** STAGED
- **Agent / part:** Codex MAIN C6 (`C-20261129T1830Z-codex-6d1f`) / C and D (evaluation)
- **Backlog IDs:** B-09, B-10, B-14
- **Commit:** Uncommitted on `part-c/dual-orch-test`
- **Baseline:** Round 4 frozen lane contract

## Files

- `eval/eval_mode2_ocr.py` shares decodes and both baseline CERs across denoisers.
- `tests/eval/test_eval_mode2_ocr.py` checks the new call counts and preserved results.
- `tests/eval/test_bench_mode2_camera.py`, `tests/mode2/test_cli.py`, and `tests/eval/test_legibility.py` exercise frozen Round 4 contracts.
- `docs/project/ARCHITECTURE.md` updates status and documents the Mode 2 and evaluation package layout.
- `work/codex-main/C-20261129T1830Z-codex-6d1f/{SESSION,HANDBACK}.md` and the final cell of the C6 workboard row record the outcome.

## What and why

The two baseline arms depend on the manifest row, condition, simulation version, and OCR configuration. They are shared within each row, which reduces the comparison from `3 * K * N` to `(2 + K) * N` OCR calls for `K` variants and `N` rows. The standalone evaluator still uses the original three-arm sequence.

The architecture status still described a pre-code plan. The layout now includes the existing live view, safety formatter, manifest and visual tools, synthetic FPS benchmark, and OCR evaluator. The camera benchmark, demo CLI, and legibility modules are marked as Round 4 interfaces pending integration.

## Evidence

| Check | Result |
|---|---|
| Two rows and three denoisers | 18 OCR calls before, 10 after. Two decodes and eight simulations after. |
| OCR evaluator suite | 20 passed in 0.79 s. |
| Serialized parity with `HEAD` | Matching output for both conditions on synthetic rows with deterministic fake OCR. |
| ASCII byte scan | `bad_bytes == []` for all five touched Python files. |
| `py_compile` | Passed for all three blind suites. |

The unit checks produced no evaluation record IDs. See [the session record](../work/codex-main/C-20261129T1830Z-codex-6d1f/SESSION.md).

## Interfaces touched

The OCR comparison issues baseline calls once per row and preserves its public arguments and result schema. Metrics remain equal when the backend gives consistent results for identical inputs. The new suites test the frozen public camera benchmark, Mode 2 CLI, and legibility interfaces without reading their implementations.

## Rollback

Reverse the OCR evaluator and corresponding regression test edits together. Remove the three new blind suites if their coverage is no longer wanted. Restore the architecture layout edit and update the C6 handback and workboard cell if the lane is withdrawn.

## Platform coverage

Windows CPU with conda `findsee`, Python 3.11.18, pytest 9.2.0, OpenCV 4.10.0, NumPy 2.3.5, and Pillow 13.0.0. Runtime checks of the three blind suites, camera hardware, and other operating systems are pending lead integration.

## Comment discipline

The Python changes use ASCII source. Docstrings and comments document the evaluator paths, timing units, synthetic inputs, and record boundaries.

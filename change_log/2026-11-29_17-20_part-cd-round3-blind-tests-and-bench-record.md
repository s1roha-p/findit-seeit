# 2026-11-29_17-20_part-cd-round3-blind-tests-and-bench-record

- **Status:** STAGED
- **Agent / part:** Codex MAIN C5 (`C-20261129T1720Z-codex-7b2d`) / C and D (evaluation)
- **Backlog IDs:** B-10, B-12, B-17
- **Commit:** Uncommitted on `part-c/dual-orch-test`
- **Baseline:** Round 3 frozen lane contract

## Files

- `eval/bench_mode2_fps.py` adds an optional shared result record, tier selection, and early E2 validation.
- `tests/mode2/test_safety.py` covers medication labels, OCR formatting, public re-exports, and import isolation.
- `tests/mode2/test_live_resize.py` covers size fitting, live cap behavior, validation, and size logging with a fake camera and GUI.
- `tests/eval/test_manifest.py` covers session splits, integrity and consent checks, explicit CSV output, and both CLI commands.
- `tests/eval/test_mode2_visuals.py` covers rendering, grids, validation, immutable inputs, and both PNG input routes.
- `tests/eval/test_bench_mode2_fps.py` covers stdout-only mode, E2 limits, and the shared record schema in a temporary directory.
- `work/codex-main/C-20261129T1720Z-codex-7b2d/{SESSION,HANDBACK}.md` and the last cell of the C5 workboard row record the lane outcome.

## What and why

The benchmark defaults to stdout-only E0. Explicit record creation uses `eval.records` with the synthetic input dimensions and seed, measured preset metrics, and replay metadata. E2 requires 1280x720 input, at least 300 timed frames per preset, and at least 30 warm-up frames. The operator supplies the demo machine. The four Lane G2 suites follow Round 3 `LANES.md` sections 1.1 through 1.4 independently.

## Evidence

| Check | Result |
|---|---|
| Benchmark suite | 8 passed in 0.61 s |
| Standalone benchmark CLI | E0 JSON with `record_id=null` and `record_id_reason="--write-record not passed"` |
| Pure ASCII | `bad_bytes == []` for all six Python files |
| `py_compile` | All five suites passed |

Evidence is in [HANDBACK.md](../work/codex-main/C-20261129T1720Z-codex-7b2d/HANDBACK.md). The benchmark test wrote an isolated temporary record fixture. There is no evaluation record ID for this lane.

## Interfaces touched

The benchmark CLI adds `--write-record` and `--tier`. `main` accepts keyword-only `results_dir` for opted-in records and uses the existing shared writer. G2 remains responsible for the other frozen interfaces and integrated runtime verification.

## Rollback

Revert the benchmark edits, remove the five new test modules listed here, and update the C5 handback and workboard cell. The shared record writer stays available to other evaluators.

## Platform coverage

Windows `win32`, CPU, conda `findsee` with Python 3.11.18, pytest 9.2.0, OpenCV 4.10.0, and NumPy 2.3.5. The four G2 suites were syntax-compiled only. macOS, Linux, a real camera, and E2 measurements were outside this verification.

## Comment discipline

The scripts and suites use ASCII source, function docstrings, and comments for validation rules, fixture shapes, metadata, and test setup.

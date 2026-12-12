# Round 6 Lane C8 handback

**STAGED** for lead integration on `part-c/dual-orch-test`.

| Deliverable | Files |
|---|---|
| OCR preset overrides and validation before manifest I/O | `eval/eval_mode2_ocr.py`, `tests/eval/test_eval_mode2_ocr.py` |
| Blind tests for ROI geometry, ownership, enhancement and re-exports | `tests/mode2/test_roi.py` |
| Blind tests for diagnostic computations, CLI validation and zero-write ASCII JSON | `tests/eval/test_mode2_diagnostics.py` |
| Blind tests for FPS sweeps and camera denoiser overrides, schemas and records | `tests/eval/test_bench_mode2_fps.py`, `tests/eval/test_bench_mode2_camera.py` |
| Module tree and evaluation interface descriptions | `docs/project/ARCHITECTURE.md` |

The OCR suite passed **64 tests** on Windows in conda `findsee`. ASCII and `py_compile` checks passed for all six
touched Python files. The lead owns the integrated Round 6 run and workboard release. These checks generated no
evaluation records. The changes remain uncommitted.

[Session and verification history](SESSION.md) · [Change log](../../../change_log/2026-11-29_23-27_part-cd-round6-blind-tests-and-ocr-overrides.md)

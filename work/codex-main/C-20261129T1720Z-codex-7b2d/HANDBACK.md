# Round 3 Lane C5 handback

The benchmark records results only with `--write-record`, through `eval.records`. The default is stdout-only E0. E2 requires 1280x720, at least 300 timed frames per preset, and at least 30 warm-up frames. The `results_dir` keyword directs opted-in records to the caller's destination.

| File | Change or test coverage |
|---|---|
| `eval/bench_mode2_fps.py` | Tier flags, early protocol guard, shared immutable records, ASCII JSON summary |
| `tests/mode2/test_safety.py` | Labels, OCR formatting, public re-exports, isolated package import |
| `tests/mode2/test_live_resize.py` | Frame fitting, mock capture and display, cap defaults and opt-out, validation, size logs |
| `tests/eval/test_manifest.py` | Deterministic session splits, leakage diagnostics, consent, hashes, CSV read and write, both CLI commands |
| `tests/eval/test_mode2_visuals.py` | Synthetic cards, comparison and denoiser grid invariants, input isolation, PNG CLI from both input routes |
| `tests/eval/test_bench_mode2_fps.py` | Zero-write mode, E2 thresholds, temporary record round trip |
| `work/codex-main/C-20261129T1720Z-codex-7b2d/SESSION.md` | Environment, scope, and verification attempts |
| `work/codex-main/C-20261129T1720Z-codex-7b2d/HANDBACK.md` | Handoff and verification evidence |
| `change_log/2026-11-29_17-20_part-cd-round3-blind-tests-and-bench-record.md` | `STAGED` change entry |
| `work/WORKBOARD.md` | Last cell of the C5 row |

## Verification

Windows `win32`, conda `findsee`, Python 3.11.18, OpenCV 4.10.0, NumPy 2.3.5, pytest 9.2.0.

- `conda run -n findsee --no-capture-output python -m pytest tests/eval/test_bench_mode2_fps.py -v` reported `8 passed in 0.61s`.
- All six Python files returned `bad_bytes == []` for bytes `>= 128`.
- `py_compile` passed for all five new suites. The four Lane G2 suites await integrated execution by the lead.
- Direct script invocation returned `tier=E0`, `record_id=null`, and `record_id_reason=--write-record not passed`.

The files are uncommitted. The benchmark tests used a temporary synthetic record fixture. This lane produced no persistent evaluation records.

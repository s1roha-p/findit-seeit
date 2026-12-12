# Round 4 Lane C6 handback

**STAGED for lead integration.** Worktree changes on `part-c/dual-orch-test` are uncommitted.

| File | Change or verification |
|---|---|
| [`eval/eval_mode2_ocr.py`](../../../eval/eval_mode2_ocr.py) | Score the original and simulated-original arms once per manifest row. Each requested variant then scores its own enhanced arm. Keep per-variant result and per-item order, and preserve the standalone three-arm path. |
| [`tests/eval/test_eval_mode2_ocr.py`](../../../tests/eval/test_eval_mode2_ocr.py) | 20 passed. One added regression test checks 10 OCR calls, two decodes, eight simulations, and serialized parity with standalone results. |
| [`tests/eval/test_bench_mode2_camera.py`](../../../tests/eval/test_bench_mode2_camera.py) | 29 authored cases for timing, caps, read failures, and CLI record handling. `py_compile` passed. |
| [`tests/mode2/test_cli.py`](../../../tests/mode2/test_cli.py) | 27 authored cases for presets, Unicode photo paths and encoding, OCR and disclaimer behavior, live dispatch, and the module entry point. `py_compile` passed. |
| [`tests/eval/test_legibility.py`](../../../tests/eval/test_legibility.py) | 55 authored cases for counterbalancing, renders, paired summaries, and the generate and score commands. `py_compile` passed. |
| [`docs/project/ARCHITECTURE.md`](../../../docs/project/ARCHITECTURE.md) | Replaces the pre-code status and adds the implemented Mode 2 and evaluation modules omitted from the layout. Round 4 entries are labeled from the frozen contract. |
| [`SESSION.md`](SESSION.md) and [`HANDBACK.md`](HANDBACK.md) | Session scope, environment, attempts, and evidence. |
| [Change log](../../../change_log/2026-11-29_18-30_part-cd-round4-blind-tests-ocr-cache-and-arch.md) | STAGED entry with scope, evidence, and rollback. |
| [`work/WORKBOARD.md`](../../WORKBOARD.md) | C6 status in the final cell of its existing row. |

The byte scan reported `bad_bytes == []` for all five Python files. With deterministic fake OCR, the cached comparison matched the prior implementation's serialized output for both conditions. Comparisons now invoke OCR in manifest-row order with shared baselines, so a backend that varies its response by call history can yield different metrics.

The three blind suites have 111 authored cases in total. The lead owns their first runtime run as part of Round 4 integration.

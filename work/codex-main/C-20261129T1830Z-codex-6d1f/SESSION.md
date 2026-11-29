# Round 4 Lane C6 session

- Session `C-20261129T1830Z-codex-6d1f` · Codex MAIN · Part C and Part D evaluation
- Branch `part-c/dual-orch-test` · claim opened 2026-11-29T18:30Z · handback 2026-11-29T18:45Z
- Scope agreed in [LANES.md](../../gemini-main/C-20261129T1830Z-gemini-4c2a/LANES.md) sections 1 and 2.
- Windows `win32`, CPU, conda `findsee`, Python 3.11.18, OpenCV 4.10.0, NumPy 2.3.5, Pillow 13.0.0, pytest 9.2.0.

## Attempts and verification

| Check | Result |
|---|---|
| Call-count regression before the implementation | One expected failure. The old code made 18 OCR calls for two rows and three denoisers, against an expected 10. |
| `conda run -n findsee --no-capture-output python -m pytest tests/eval/test_eval_mode2_ocr.py -v` | 20 passed in 0.79 s. Pytest temporary data was directed to the session scratch folder. |
| Direct parity with the evaluator at `HEAD` | Serialized comparison output matched for `cataract` and `amd`, each with three denoisers and four synthetic rows. The experiment used real transforms and deterministic fake OCR, with a repeated path and a missing reference. |
| Source byte scan | `bad_bytes == []` for all five touched Python files. |
| `py_compile` | All three new blind test files compiled. The authored case counts were calculated from the source without importing the targets. |

The conventions check attempted to read `tests/conftest.py`. That file is absent, and `pyproject.toml` supplies the test import paths. The first stdin-fed verification commands opened a Python prompt without consuming the scripts. Running temporary script files in `findsee` produced the byte, compile, and parity results above.

## Checkpoint

The blind suites were derived from the frozen contract. Runtime verification of those suites is pending lead integration. There are no evaluation record IDs for this lane. The lead owns the release stamp on the workboard. See [HANDBACK.md](HANDBACK.md) for the file set and counts.

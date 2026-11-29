# Codex MAIN Lane C4 — B-09 script and blind evaluation tests

- Session `C-20261129T1535Z-codex-8a3f`, Part C and Part D evaluation, shared branch `part-c/dual-orch-test`.
- Lead Gemini MAIN `C-20261129T1535Z-gemini-5c9e` established the claim and froze the API in [LANES.md](../../gemini-main/C-20261129T1535Z-gemini-5c9e/LANES.md), section 1. Section 2 assigns the disjoint write sets.
- Lead reports conda `findsee` with Python 3.11.18, NumPy 2.4.6, OpenCV 5.1.0.95 and pytest 9.2.0. C4 is edit/static audit only. Runtime checks belong to the lead.
- The three advisor ledgers had no open entries when read. No compute or scratch is claimed.
- T3 capabilities confirmed Codex `gpt-6.2-sol` with medium reasoning available. Both runner briefs repeat the blind-room and edit-only constraints.

## Worker launches

Both tasks launched asynchronously with `providerInstanceId=codex`, model `gpt-6.2-sol`, `reasoningEffort=medium`, `runtimeMode=full-access`, and `isolation=shared`. The T3 tool will deliver each completion.

| Runner | Scope | T3 task ID |
|---|---|---|
| C4-R1 | Simulation, records, and OCR unit tests | `node:delegated-task:command%3Amcp%3Af2837395-c80d-4d5d-986a-f0a04063caaf%3Adelegate-task%3AC-20261129T1535Z-codex-8a3f-R1` |
| C4-R2 | B-09 CLI and script tests | `node:delegated-task:command%3Amcp%3Af2837395-c80d-4d5d-986a-f0a04063caaf%3Adelegate-task%3AC-20261129T1535Z-codex-8a3f-R2` |

## Audit scope

- Check every test assertion against its frozen subsection, including the exclusions. Keep per-item result assertions independent of unspecified field names and OCR fake tests independent of real PaddleOCR initialization.
- Check all three evaluation arms, nullable medians and paired improvement share, plus the copy-on-replace denoiser sweep. A size band without rows maps to `None` under the frozen wording.
- Check the CLI's record opt-in, E2 gates, manifest hash/path handling, and that all test output paths are temporary.
- Inspect exactly the five C4 Python files for printable ASCII plus LF and comments/docstrings. Use a path-only `git status --short` to check shared scope. C4 leaves collection, runtime and platform results to Gemini MAIN.

## Worker return and review

- C4-R1 completed with three files and 109 expected cases from 35 test functions. The initial PowerShell scan found zero disallowed bytes in those files. C4 tightened the determinism check to snapshot first-call bytes before a second call, kept the array identity assertion within the contract, relaxed the numeric type check to allow subclasses, and expanded explanatory comments.
- C4-R2 completed with the evaluator and 19 expected cases from 11 test functions. C4 retained optional named CSV values in loaded rows and made the three-arm test independent of implementation call order.
- The first aggregate PowerShell scan hit a parser error when the loop was piped directly. Assigning the loop results and then formatting them succeeded. The corrected scan found zero disallowed bytes and zero trailing whitespace, with LF at the end of every file.
- The [handback](HANDBACK.md) records the final audit, contract decisions, and test counts. The lead owns execution and releases the workboard claims after integration.

# 2026-12-16_17-42_part-d-review-runtime — Launcher and automatic OCR recovery

- **Status** DONE, Codex MAIN, Part D, B-13
- **Baseline** b199ac6, PR 14
- **Commit** Keep launcher imports compatible and recover automatic OCR on CPU

## Scope
Defer type annotations in the package initializer and CUDA discovery module loaded by start.py.
Log redirected overlays without paths. The OCR adapter retries an automatic CUDA prediction failure
once on CPU, publishing the fallback only after it succeeds. Explicit device choices are unchanged.

## Evidence
The launcher and OCR tests cover the import chain, both exception classes, CPU reuse, strict CUDA
and privacy. Four failures before the fix, 119 focused tests passed after it. Windows conda findsee
E0, simulated devices and Python 3.8 syntax checks. [Details](../work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md).

## Rollback
Revert this commit to restore the prior runtime behavior. No changes to stored data or API signatures.

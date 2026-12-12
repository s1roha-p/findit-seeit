# Round 5 blind evaluation contracts and architecture sync

- **Status:** STAGED
- **Agent / part:** Codex MAIN C7 (`C-20261129T1900Z-codex-5a8c`) / C and D (evaluation)
- **Backlog IDs:** B-09, B-11, B-12, B-14
- **Commit:** Uncommitted on `part-c/dual-orch-test`
- **Baseline:** Round 4 on `7848710`, with Round 5 behavior specified in the frozen lane contract.

## Files

- `tests/eval/test_ocr.py` checks `compute_cer_details` exports, edit counts, missing references, whitespace validation, and scalar parity.
- `tests/eval/test_eval_mode2_ocr.py` checks crop annotation parsing, per-photo and session audit, denoiser parity, and record session counts.
- `tests/eval/test_legibility.py` checks reverse chart generation and hashes, score audit validation and aggregation, and audit output in stdout and saved records.
- `docs/project/ARCHITECTURE.md` removes the Round 4 pending labels and documents the Round 5 evaluation brief and audit interfaces.
- `work/codex-main/C-20261129T1900Z-codex-5a8c/{SESSION,HANDBACK}.md` records the lane evidence and integration handback.

## What and why

The synthetic cases test whether future Mode 2 records retain the audit fields needed to reconstruct paired results without containing reference or recognized text. Unequal size-band counts expose a photo-weighted session mean, and distinct chart schedules and statuses make reverse pairing and unadministered charts verifiable. Existing tests continue to pin the size-band and legacy legibility summary schemas.

## Evidence

| Check | Result |
|---|---|
| `py_compile` | Passed for the three touched test files. |
| ASCII byte scan | Every byte was below 128 in each of the three files. |
| Integrated pytest | Assigned to the lead after combining Lane C7 tests with Lane G4 implementations. |

Static checks produced no evaluation record IDs. [Session record](../work/codex-main/C-20261129T1900Z-codex-5a8c/SESSION.md)

## Interfaces touched

Lane C7 added tests and documentation for the frozen `compute_cer_details`, `summarize_by_session`, and `audit_legibility_scores` APIs and their CLI outputs. The lane contract specifies the interfaces and allowed assertions. [Round 5 lane freeze](../work/gemini-main/C-20261129T1900Z-gemini-9e4b/LANES.md)

## Rollback

Reverse the C7 edits to the three existing test files and the architecture document together. Remove the C7 session documents and this change log if the lane is withdrawn, and update the C7 workboard cell if it records this handback.

## Platform coverage

Windows CPU with conda `findsee` and Python 3.11.18 for the static checks. Runtime and other platforms remain pending integration.

## Comment discipline

New Python tests include docstrings and comments for synthetic cases, character counts, summary denominators, and provenance assertions. The source byte scan verified ASCII.

# 2026-12-01_18-20_part-d-b14-legibility-proctor-kit

- **Status:** STAGED
- **Agent / part:** Codex MAIN / D, lane C11 (`D-20261201T1820Z-codex-b14k`)
- **Backlog id:** B-14
- **Commit(s):** Uncommitted, pending lead integration
- **Baseline:** Existing `eval.legibility` four-sheet generator and paired score audit

## Files

- `scripts/prepare_legibility_kit.py` assembles the canonical charts and answer
  keys, administration guide, audited score template, and SHA-256 manifest.
- `tests/test_prepare_legibility_kit.py` verifies the public contract and round
  trip through chart generation and scoring.
- `work/codex-main/D-20261201T1820Z-codex-b14k/HANDBACK.md` records the lane results.
- `work/WORKBOARD.md` records the handback in the final cell of the C11 row.

## What and why

B-14 needs a reproducible roster and sheet order before collecting readings.
The kit uses canonical counterbalanced arm and form assignments and alternates
condition order by reader. Unadministered charts start as missing pairs under the
existing audit schema. The guide specifies the chart filenames, viewing setup,
status coding, and scoring command for the proctor.

## Evidence

| Check | Result | Scope |
|---|---|---|
| Targeted pytest | 46 passed in 5.73 s | Synthetic charts and scores, E0 tooling verification |
| ASCII and in-memory `py_compile` | 2 of 2 Python files passed each check | Script and tests |

No retained evaluation record. The synthetic scorer record was produced only in
pytest's temporary directory. See the lane handback for the compile check retry
and the canonical chart text reuse across conditions.

## Interfaces touched

Adds the standalone B-14 kit script and its Python API. Uses existing
`eval.legibility` generation, schedule and audit interfaces, plus registered
preset and simulation version lookups.

## Rollback

Revert the integrated lane change, or remove the two new Python files and lane
records from the uncommitted patch and restore the previous C11 status cell.

## Platform coverage

Verified on Windows AMD64 in conda `findsee` with Python 3.11.18, NumPy 2.3.5,
OpenCV 4.10.0, Pillow 13.0.0 and pytest 9.2.0. macOS, Linux and real-reader
administration are unverified.

## Comment discipline

Both Python files use seven-bit ASCII with module and function docstrings and
inline comments for validation, schedule and artifact handling.

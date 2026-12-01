# Round 7 dev pilot and binary probe blind tests

- **Status** STAGED for lead integration
- **Agent / part** Codex MAIN C9 (`C-20261130T1553Z-codex-ed35`) / C and D (evaluation)
- **Backlog and advice** B-09 and B-12, A-007 and A-009
- **Commit** Uncommitted on `part-c/dual-orch-test`, based on `709f25c`
- **Contract** [Round 7 lane specification](../work/gemini-main/C-20261130T1553Z-gemini-25c7/LANES.md)

## Files

- [Dev pilot tests](../tests/eval/test_dev_pilot.py) cover roster and CER audit, T-7 variance and deletion arithmetic, all seven ordered decisions, and OCR JSON and roster CLI inputs.
- [Binary probe tests](../tests/eval/test_binary_probe.py) compare masks with OpenCV and cover ties, box unions, threshold boundaries, separability, display invariance, and CLI sweeps.
- [Architecture](../docs/project/ARCHITECTURE.md) records both evaluation tools in the package layout and evaluation contracts.
- [Handback](../work/codex-main/C-20261130T1553Z-codex-ed35/HANDBACK.md) and the C9 workboard cell record the verification and integration boundary.

## Evidence

The two test sources passed in-memory <code>py_compile</code> and the ASCII byte check in conda <code>findsee</code>
on Windows with Python 3.11.18. Zero non-ASCII bytes were found. The first command reached the checks but its
subsequent OpenCV distribution metadata lookup failed. The retry completed and printed both counts. Pytest and
evaluation records are pending lead integration.

## Interfaces and rollback

The two test suites exercise the approved Round 7 interfaces. The C9 patch comprises the tests, architecture
entries, and coordination records. Reverting the patch removes those tests and entries from the Round 7 integration.

The tests include docstrings and comments for fixture construction, arithmetic expectations, and boundary cases.

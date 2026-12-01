# Round 7 C9 handback

Codex MAIN for Parts C and D (evaluation) staged the C9 lane for lead integration on <code>part-c/dual-orch-test</code>.
The [frozen lane contract](../../gemini-main/C-20261130T1553Z-gemini-25c7/LANES.md) supplied the test expectations.

- [Dev pilot tests](../../../tests/eval/test_dev_pilot.py) cover T-7's balanced example and leave-one-session-out
  ranges, common and heterogeneous variance, sparse and zero-variance cases, roster reconciliation, all seven
  ordered decision rows, and the read-only JSON and CSV CLI. The one-loss fixture isolates the band-rate trigger
  from the separate two-loss trigger.
- [Binary probe tests](../../../tests/eval/test_binary_probe.py) cover per-pixel agreement with OpenCV, half-to-even
  ties, small-image blocks, exact threshold interval counts, box validation and union, display invariance, and
  image and synthetic-card CLI behavior.
- [Architecture](../../../docs/project/ARCHITECTURE.md) documents both tools in the package layout and evaluation
  contracts. The [change log](../../../change_log/2026-11-30_15-53_part-cd-round7-blind-tests-and-arch-sync.md)
  records the lane's scope and evidence.

## Verification

| Check | Result |
|---|---|
| In-memory <code>py_compile</code> | 2/2 test files passed |
| ASCII byte check | 2/2 test files passed, 0 bytes at or above 128 |
| Pytest and evaluation | Lead integration pending |

The checks used conda <code>findsee</code> on Windows, Python 3.11.18. The environment reported NumPy 2.3.5 and
pytest 9.2.0. The first inline command completed the source checks but failed to print the summary when distribution
metadata for <code>opencv-python</code> was unavailable. The retry printed both verification counts. The bytecode
writer was mocked during compilation, so verification created no bytecode files. The blind-room rules kept both
implementations and runtime test execution with the lead. The webcam was offline.

The workboard index patch stages the C9 row only because the adjacent G6 claim was already pending. The staging
retry corrected the trailing carriage return PowerShell added to the first index patch.

The lead owns integrated pytest, the final workboard release stamp, and the advisor ledger updates for A-007 and A-009.

# 2026-12-16_19-18_part-d-smooth-search — Keep search controls in motion with their card

- **Status** DONE, Codex MAIN, Part D
- **Baseline** 71cef64
- **Commit** Animate the search card continuously and simplify mobile labels and status

## Scope
Mode 1 used to replace the form at a single scroll threshold even while its container
was resizing. Keep the original fields mounted, measure each row and progressively make
room for a separate reopen button. Scroll, submission and reopening share the same
reversible motion. Honor reduced motion and retain the scroll offset on short screens.

The mobile large-print button and help now say 「大」. Desktop and screen readers keep
「大字」. Mode 2 shows status as an expandable text note. OCR retains its highlighted
surface, and failures still expand the status automatically.

## Evidence and rollback
The [E0 notes](../work/codex-main/D-20261216T1856Z-codex-8417/SESSION.md) include the initial overlap, the
landscape fix, browser checks and the full test run. Reverting this commit restores
the previous presentation. No data, hardware settings or model interfaces change.

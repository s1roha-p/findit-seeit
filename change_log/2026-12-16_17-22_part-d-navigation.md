# 2026-12-16_17-22_part-d-navigation — Mode transitions and quick search

- **Status** DONE, Codex MAIN, Part D, B-13
- **Baseline** f408d6c
- **Commit** Smooth mode and result transitions and keep quick search stable

## Scope
App event wiring and packaged CSS and JavaScript, app tests and both READMEs. The quick list received
empty input on dismissal. Guard both ends of the UI event while keeping keyboard choices supported.
Shorten the phone introduction, keep the safety notice, close sibling library panels via their original
buttons and respect reduced motion for presses, mode changes and interruptible navigation to results.

## Checks
Windows 10 with conda findsee. E0 [evidence and failed attempts](../work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md)
include the original 144 px movement, corrected pointer and keyboard interactions, rapid switches,
sample OCR, the full test suite and Ruff. Desktop and phone-sized browser views only.

## Interfaces and rollback
No changes to the data formats, model interfaces or detector behavior. The event handlers document
the dismissal guard, scroll owners and animation cancellation. Reverting this commit restores the
former navigation and mobile introductions.

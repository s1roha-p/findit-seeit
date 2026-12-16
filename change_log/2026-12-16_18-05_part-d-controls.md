# 2026-12-16_18-05_part-d-controls — Magnifier controls and motion

- **Status** DONE, Codex MAIN, Part D, B-13
- **Baseline** cec5050
- **Commit** Refine responsive controls, motion and magnifier feedback

## Scope
The desktop tray and phone arrow now expose one preset picker per layout with equal targets.
The header and settings scroll independently. Routine status folds while errors expand.
The dark palette uses blue. The light palette remains unchanged. Both layouts animate tab
selection, panels and search folding, respecting reduced motion. Updated the in-app help and guides.

## Checks and rollback
Windows conda findsee E0 [browser and test results](../work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md)
cover first-open sizing, phone overflow, desktop focus and error guidance. Revert this commit to
restore the former layout. No model, callback output or persisted data format changes.

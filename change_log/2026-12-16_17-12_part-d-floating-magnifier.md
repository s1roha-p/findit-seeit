# 2026-12-16_17-12_part-d-floating-magnifier — Floating controls and matching actions

- **Status** DONE, Codex MAIN, Part D, B-13
- **Baseline** ae8093a
- **Commit** Float magnifier controls over the canvas and match panel button colors

## Change
The magnifier's former height limit left a permanent empty strip. The canvas now fills the window.
Only the rounded frames behind the buttons blur the image beneath them. Solid buttons remain legible.
End padding on the tab keeps the last result reachable. Each accordion's primary buttons use its
palette, with more color than the secondary actions.

## Evidence
Windows 10, conda findsee, T3 browser, E0. [Session checks](../work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md) cover the old height
failure, a first attempt that missed end clearance, the corrected scroll range and the button colors.
No dataset or inference evaluation. Other platforms untested.

## Scope and rollback
The CSS and app tests document stacking, keyboard clearance, blur fallback and palette choices.
Revert this commit to restore the shorter viewport and uniform primary button color. No data or API changes.

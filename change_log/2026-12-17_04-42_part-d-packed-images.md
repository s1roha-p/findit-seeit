# Faster packed image conversion

- **Status** DONE, Part D, Codex MAIN
- **Baseline** a476011
- **Commit** Speed up packed RGB and BGR image conversion

Use the existing OpenCV channel swap for packed frames in both directions.
Keep the single NumPy copy for unusual strides to avoid an extra temporary
frame. Read-only input with an odd width is covered in both directions.
The controller docstring also reflects the original crop used for OCR.

The [session record](../work/codex-main/D-20261217T0417Z-codex-e4ec/SESSION.md) gives the
synthetic E0 timings, assumptions and focused tests. Reverting this commit
restores the previous NumPy path without changing persisted data.

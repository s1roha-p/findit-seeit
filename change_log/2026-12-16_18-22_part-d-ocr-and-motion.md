# 2026-12-16_18-22_part-d-ocr-and-motion — OCR and navigation

- **Status** DONE, Codex MAIN, Part D, B-13
- **Baseline** 6d9dc39
- **Commit** Prepare local OCR and add manual playback and continuous navigation

## Scope
The app prepares an existing, complete OCR cache on magnifier selection without receiving
an image. The unchanged OCR action still uses the original crop and medication disclaimer.
The user's new speaker is manual, restricted to local browser voices and separate from voice
commands and autoplay. It speaks the warning first. The tab selection and content slide
together. Search height follows the scroll position. The floating blur tapers on every edge.

## Verification and rollback
See the Windows conda findsee [E0 tests and limitations](../work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md).
The preloaded reader matched the original reader on one bundled synthetic sample. This does
not establish accuracy on real medication packages. Revert this commit to remove preparation,
the manual reader and the latest motion changes. No model downloads or data migration.

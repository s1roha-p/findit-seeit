# 2026-12-12_17-25_part-a-mode1-a017-atomic-video-commit — a failed video upload no longer becomes searchable

- **Status:** DONE
- **Agent / part:** claude (lead `A-20261212T1526Z-claude-08d5`) / A
- **Backlog id:** B-03 (memory store), Codex advisor A-017
- **Commit(s):** see `git log -- src/findsee/mode1/memory.py` (this change)
- **Baseline:** `806be9d`

## Files
- `src/findsee/mode1/memory.py` — new `MemoryStore.record_many(captures)`: validates every capture, then inserts all
  of them in one `BEGIN IMMEDIATE` transaction (all or none). `record` now delegates to it with one capture
  (behaviour unchanged).
- `src/findsee/mode1/backend.py` — `index_video` saves all winner frames first and records them together with
  `record_many`; the failure path only removes files, since no row of the upload exists.
- `tests/mode1/test_video_upload.py` — `test_failed_upload_with_locked_jpeg_keeps_older_sighting` (advisor's
  scenario). `tests/mode1/test_memory_recovery.py` — `test_record_many_is_all_or_nothing`.

## What and why
Codex advisor A-017 (HIGH): `index_video` recorded each winner frame right after saving it. If a later frame failed
and the earlier JPEG could not be deleted (locked on Windows), the earlier row stayed visible, so a failed upload
answered "last seen" with its room instead of the valid older sighting.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| A-017 scenario test | fails on the previous `backend.py` (answers "Den" instead of "Kitchen") | passes | this log | E0 | tmp_path, synthetic video |
| `tests/mode1`, Mode 1 eval tests, annotation tests, `FINDSEE_TEST_WORLD=1`, conda `findsee` | 298 | 300 passed | this log | E0 | fakes + one real-model test |
| `tests/app` + `tests/mode1` on top of C-A6 `806be9d` | none | 162 passed | this log | E0 | fakes + real weights |

## Interfaces touched
`MemoryStore.record_many` added (additive); `record` signature and behaviour unchanged.

## Rollback
Revert the commit; uploads return to per-frame recording.

## Platform coverage
Windows 10, conda `findsee`, CPU. macOS / Linux untested.

## Comment discipline
Docstrings and comments on the new method, the changed block and both tests.

# W4 record - blind tests for MemoryStore.prune recovery (B-03, round A2)

Worker: Claude `stage-runner` W4, session A-20261212T1526Z-claude-08d5, 2026-12-12T15:37Z. Contract: LANES.md
section 1R. `src/findsee/mode1/memory.py` was not opened.

## Files

- `tests/mode1/test_memory_recovery.py` - sha256
  `150b45ee3f35888336a2e94122a283d43aa9410df3da679d9bee238bd0e20ff7`, 12 tests, ASCII only (0 bytes > 127).
- Scratch: `work/tmp/A-20261212T1526Z-claude-08d5/W4/pt` (pytest basetemp only).

## Tests

| Test | 1R step |
|---|---|
| test_expired_orphan_deleted_and_counted | 3, 4 (orphan 1 us before cutoff -> deleted, counted 1) |
| test_orphan_at_or_after_cutoff_kept | 3 (at cutoff, +1 us, +1 day kept) |
| test_orphan_web_and_numeric_camera | 3 (`web`, `0`, `12`) |
| test_non_matching_names_kept | 3 (13 names: notes.jpg, `_cam`, empty camera, `WEB`, `-1`, 7 date / 11 and 13 time digits, no Z, `.jpeg`, `.JPG`, `.jpg.bak`, prefix) |
| test_matching_name_with_row_not_orphan | 3 (expired-looking name, recent row -> kept, still visible) |
| test_symlink_never_deleted | 3 (skips if `os.symlink` fails; it ran and passed here) |
| test_expired_row_with_missing_file_deleted | 2 (file already gone -> row deleted, counted) |
| test_locked_row_file_logged_and_retried | 1, 2 (warning, count 1 of 2, locked row hidden, other deleted, retry counts 1) |
| test_locked_row_only_row_hidden | 1, 2 (sole locked row hidden from last_seen) |
| test_locked_orphan_logged_and_kept | 3 (warning, not counted, kept; other orphan swept; retry counts 1) |
| test_mixed_return_counts_rows_and_orphans | 4 (2 rows + 3 orphans = 5; recent row, recent orphan, notes.jpg kept) |
| test_naive_cutoff_rejected | 5 |

## Run

`PYTHONPATH='src;.' GRADIO_ANALYTICS_ENABLED=False conda run -n findsee --no-capture-output python -B -m pytest -q -p
no:cacheprovider --basetemp work/tmp/A-20261212T1526Z-claude-08d5/W4/pt tests/mode1/test_memory_recovery.py`
-> `12 passed in 0.93s` (verbose rerun: 12 passed, 0 skipped). conda `findsee`, Python 3.11.18, pytest 9.2.0,
Windows 10 (win32). Tier: E0 unit evidence only; no metric.

## Ambiguities in 1R

1. Naive `older_than`: 1R says ValueError "as before" but not that nothing is deleted first; the test also asserts
   an expired orphan survives the rejected call (validation before any work). Drop that line if the lead disagrees.
2. `last_seen` may apply its own age filter; to keep "hidden" meaningful, rows use a cutoff one hour before now and
   the locked-row test asserts a recent row is the visible answer instead of only `None`.
3. Whether the orphan sweep may also attempt (and warn about) a locked file that still has a row is not stated; tests
   assert only "at least one WARNING", never the count of warnings.
4. Snapshot directory existence after `MemoryStore()` is not in 1R; the helper calls `mkdir(exist_ok=True)`.

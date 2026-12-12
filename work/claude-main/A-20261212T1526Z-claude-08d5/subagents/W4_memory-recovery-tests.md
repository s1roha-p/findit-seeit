# W4 - blind tests for MemoryStore.prune recovery (B-03, round A2), bound: one test file

Lead: Claude MAIN A-20261212T1526Z-claude-08d5. Contract: work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md
section 1R (frozen). Test against that text only. Do NOT open src/findsee/mode1/memory.py; do not assert anything in
1R's "Unspecified" list.

1. Read AGENTS.md, the LANES file (sections 0 and 1R), src/findsee/types.py (Snapshot, Detection),
   src/findsee/config.py (get_snapshots_dir, FINDSEE_DATA_DIR), src/findsee/mode1/capture.py (file naming only),
   and the `store` fixture plus test_index_order_retries_and_expiration in tests/mode1/test_local.py for style.
2. Write only tests/mode1/test_memory_recovery.py. Build the store with FINDSEE_DATA_DIR under tmp_path
   (monkeypatch.setenv) and `MemoryStore()`; create files directly in `store.directory`; record rows with
   `store.record(Snapshot(...), [...])`. Simulate a locked file by monkeypatching `pathlib.Path.unlink` with a
   function that raises PermissionError for one chosen file name and calls the original otherwise. Use caplog for the
   WARNING on logger `findsee.mode1.memory` (assert level and logger only, not text).
3. Cover: expired orphan deleted and counted; orphan at or after the cutoff kept; orphan with `web` and with a
   numeric camera; non-matching names kept (e.g. `notes.jpg`, `20261212T101010123456Z_cam.jpg`,
   wrong digit counts, `.jpeg`, upper-case `.JPG`); a matching name that has a row is not treated as an orphan
   (row pass governs it); a symlink is never deleted if symlinks can be created (skip otherwise); one locked
   expired row file: no exception, warning logged, not counted, row still hidden from last_seen, other expired rows
   in the same call still deleted, next prune after unlocking deletes it and counts 1; a locked orphan: warning, not
   counted, kept; return value = rows + orphans in one mixed call; naive `older_than` raises ValueError.
4. Run: `conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider --basetemp
   work/tmp/A-20261212T1526Z-claude-08d5/W4/pt tests/mode1/test_memory_recovery.py` with PYTHONPATH `src;.` and
   GRADIO_ANALYTICS_ENABLED False. The implementation already exists; a failing test is reported to the lead with
   the exact assertion (do not weaken a test to make it pass, and do not open memory.py to decide).
5. ASCII-only, docstring per test, detailed comments. Record in
   work/claude-main/A-20261212T1526Z-claude-08d5/subagents/W4_record.md: test count, sha256, results, ambiguities.

Must not: edit other files, install, download, run git commands that ask, touch data/ or work/results/.

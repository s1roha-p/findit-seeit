# B-13 Mode 2 sample delivery

Codex MAIN, Part D, D-20261212T1319Z-codex-4fb2. DONE.

## Cause and fix

On port 7860 the sample callback completed, but Gradio rejected its WebP URL
with HTTP 403. Image components captured the system cache before the launcher
selected a private upload directory. In `src/findsee/app/main.py` the CLI now
sets that directory before constructing Blocks, scopes it to one server, then
restores the previous environment on exit. The headless path creates no cache.

## Verification

Windows AMD64, conda findsee, Python 3.11.18, Gradio 6.32.0, NumPy 2.3.5,
Pillow 13.0.0. The new test in `tests/app/test_main.py` failed first because
the serialized image landed in the previous cache. All 82 app tests then passed.
The test checks the download, image dimensions, cache location and cleanup.
Live startup probes initially saw connection refusal while the new process
started. On port 7861 the sample and enhanced image returned HTTP 200 with
32,440 and 20,676 bytes respectively. Synthetic E0 smoke only, no evaluation
record. The original process on 7860 still runs the previous code.

## Rollback

Revert the launcher and test changes together and restart the demo.

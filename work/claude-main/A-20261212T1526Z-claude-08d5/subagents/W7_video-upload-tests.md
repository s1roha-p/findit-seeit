# W7 - blind tests for LocalBackend.index_video (LANES 3.4), bound: one test file

Lead: Claude MAIN A-20261212T1526Z-claude-08d5. Contract: work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md
section 3.4 (frozen). The lead is writing the implementation in src/findsee/mode1/backend.py at the same time: do not
open the new index_video code (you may read the rest of backend.py as it was at commit ebeda8b via
`git show ebeda8b:src/findsee/mode1/backend.py`). Do not assert anything in 3.4's "Unspecified" list.

1. Read AGENTS.md, LANES 3.4, `git show ebeda8b:src/findsee/mode1/backend.py`, src/findsee/mode1/{capture,memory}.py,
   src/findsee/types.py (Detection, Snapshot), and the `store` fixture in tests/mode1/test_local.py.
2. Write only tests/mode1/test_video_upload.py. Store under tmp_path via FINDSEE_DATA_DIR; synthetic videos with
   cv2.VideoWriter (fourcc MJPG, .avi, e.g. 10 fps, 64x48 or a 2000x1000 frame for the downscale case) where each
   frame's colour encodes its index so a fake detector (object with detect(image) returning Detections by colour)
   can return scores per frame; pass it as LocalBackend(store, detector=fake). Skip a test (pytest.skip) only if
   VideoWriter cannot open on this machine.
3. Cover: sampling about once per second (10 fps x 5 s -> 5 or 6 sampled frames; assert the range, not exact
   frames); best-score frame per label is the one saved and found by last_seen (with its box); a frame holding two
   winners saved once; labels mapped to exactly one snapshot each; no detections -> nothing stored, empty result;
   frames_saved counts; downscale (detector sees longer side <= 1280, aspect kept); truncation for a video longer
   than 60 s (use a low fps such as 2 fps x 65 s at tiny size to keep it fast) -> truncated True and nothing past
   60 s sampled; blank location -> ValueError; unreadable file (random bytes) -> ValueError; detector raising ->
   error propagates and no JPEG remains; the video file itself is not copied into the store directory.
4. Run: `conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider --basetemp
   work/tmp/A-20261212T1526Z-claude-08d5/W7/pt tests/mode1/test_video_upload.py` (PYTHONPATH `src;.`,
   GRADIO_ANALYTICS_ENABLED False). Until the lead's code lands, failures with AttributeError are expected; report
   the final run after the lead tells you, or report the AttributeError run if it is not there yet.
5. ASCII-only, docstring per test, detailed comments. Record in subagents/W7_record.md: test count, sha256,
   results, ambiguities.

Must not: edit other files, install, download, use a camera, run git commands other than read-only `git show`.

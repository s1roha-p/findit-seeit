# W7 record - blind tests for LocalBackend.index_video (LANES 3.4)

Worker: W7 (stage-runner) for Claude MAIN A-20261212T1526Z-claude-08d5. Finished 2026-12-12T16:29Z (system UTC clock).
Branch part-a/mode1, Windows 10, conda env `findsee` (Python 3.11.18, OpenCV 4.10.0).

## Files

| File | sha256 |
|---|---|
| `tests/mode1/test_video_upload.py` | `c801ea7fbc47ab6e8c0497c87283c0b59e902ded776f9ce961781137ea8e698d` |

Blindness: the tests were written from LANES 3.4 and `git show ebeda8b:src/findsee/mode1/backend.py` only. The
working-tree `backend.py` was not opened (only `grep -c` for the names, to know whether it had landed). At the run
it hashed `a959cafae5506826179270978e5a21b2aa6c5fce52a90a8e9d1540413f76ef8a`.

## Tests (19 collected: 16 functions, two parametrized x2)

Constants and `VideoIndexResult` fields; sampling 5-6 times for 10 fps x 5 s, about 10 frames apart, no upscale of
64x48; best frame per label saved and returned by `last_seen` with its box and pixels; shared winner frame saved once,
one stored row per label, `frames_saved` = distinct snapshots; tie keeps the earlier frame; no detections -> nothing
stored; 2000x1000 downscaled to longer side <= 1280 with 2:1 aspect; 65 s at 2 fps -> truncated, 59-61 samples,
none past 60 s + one frame; 10 s not truncated; blank/whitespace location -> ValueError; random bytes, missing file,
zero-byte file -> ValueError; detector error propagates with no JPEG left; second `save_web_frame` failing ->
OSError propagates with no JPEG left; expired snapshot pruned, recent kept; no video copy under the data root and the
upload can be unlinked afterwards (capture released, meaningful on Windows); saved snapshot is a decodable JPEG.

## Run

`PYTHONPATH='src;.' GRADIO_ANALYTICS_ENABLED=False conda run -n findsee --no-capture-output python -B -m pytest -q
-p no:cacheprovider --basetemp work/tmp/A-20261212T1526Z-claude-08d5/W7/pt tests/mode1/test_video_upload.py`

Result (first and only run, lead code already present): `19 passed in 3.88s`. No skips (MJPG writer opened).

Side effect, reverted: a `py_compile` check wrote `tests/mode1/__pycache__/test_video_upload.cpython-311.pyc`; that one
file was removed.

## Contract ambiguities

1. Whether the saved JPEG is the downscaled or the original frame is not stated; the boxes refer to the detector's
   (downscaled) frame, so saving the original would misplace boxes for >1280 px videos. Not asserted.
2. "never copied or kept": whether the uploaded source file may be deleted by `index_video` is open; the tests only
   check no copy exists under the data root and then unlink the source themselves.
3. Exact count at the boundaries (5 vs 6 samples, sample at exactly 60.0 s) depends on whether `CAP_PROP_POS_MSEC`
   after the read is the frame's start or end; tests assert ranges.
4. First-seen order between two labels first seen in the same frame is taken as the detector's output order.
5. `ValueError` for a blank location: whether it is raised before opening the video is not stated; not asserted.
6. Tests assume the backend calls `save_web_frame` through its module-level name (patched as
   `findsee.mode1.backend.save_web_frame`), as the existing photo path does.

Scratch: `work/tmp/A-20261212T1526Z-claude-08d5/W7/pt` (pytest basetemp), for the lead to remove.

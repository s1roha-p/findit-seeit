# Runner Brief `G2-S1` — Mode 2 Medication Safety (`B-17`) & Live 720p Cap (`B-10`)

- **Parent session:** `C-20261129T1720Z-gemini-9a4e` (Gemini MAIN lead)
- **Contract source:** Read `work/gemini-main/C-20261129T1720Z-gemini-9a4e/LANES.md` sections 1.1, 1.2, and 2, plus existing `src/findsee/mode2/__init__.py` and `src/findsee/mode2/live.py`.
- **Write scope (strict):**
  1. Create `src/findsee/mode2/safety.py`
  2. Edit `src/findsee/mode2/__init__.py`
  3. Edit `src/findsee/mode2/live.py`
- **Hard constraints:**
  - Pure ASCII in all Python files (`b < 128`, use `\u50c5\u4f9b\u53c3\u8003\uff0c\u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96` for `MEDICATION_DISCLAIMER`).
  - Follow `CLAUDE.md` rule 1.4 comment discipline: module docstring, function docstrings, inline comments for every block/line/variable.
  - Edit-only runner: do NOT run pytest, Python scripts, git commands, installs, or edit files outside the 3 paths above.
  - Re-read `src/findsee/mode2/__init__.py` and `src/findsee/mode2/live.py` before editing; preserve all existing docstrings, comments, constants, and behaviors except adding `fit_frame_size`, `cap_to_requested` support, `process_size` logging, and `safety` re-exports per `LANES.md` §1.1 & §1.2.
- **Details to verify:**
  - `src/findsee/mode2/__init__.py` MUST NOT import `findsee.mode2.live`.
  - `fit_frame_size` validates `frame` via `_validate_image(frame)` and `max_width`/`max_height` as `int` (not `bool`) `>= 8` -> `ValueError`; returns a C-contiguous `(h, w, 3)` `uint8` copy when frame already fits (`frame.copy()`), and uses `cv2.INTER_AREA` when downscaling so `(new_w <= max_width, new_h <= max_height)` and `>= 8`, returning contiguous `np.uint8`.
  - `run_live(..., *, cap_to_requested: bool = True)` validates `cap_to_requested` (`TypeError` if non-`bool`) and `width`/`height` (`ValueError` if non-`int`/`bool`/`< 8`) BEFORE calling `open_camera(...)`. When `cap_to_requested and (effective_width > width or effective_height > height)`, compute processing dimensions `(process_width, process_height)` cleanly, log requested/effective/processing sizes at `INFO`, resize read frames via `fit_frame_size(frame, width, height)` before `enhance()` / raw status overlay, and include `process_size=<W>x<H>` in `_log_live_summary`'s header log line.
- **Hand-back report:** List the 3 touched files, implemented symbols, edge cases checked, and confirm pure ASCII (`0` bytes `>= 128`) and no files outside scope were touched.

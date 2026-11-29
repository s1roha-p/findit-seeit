# Runner Brief S1 — Part C Static Fixes, `run_live` Session Summary, and `ORCHESTRATION_METHOD.md` Recipe

Orchestrator: **Gemini MAIN** `C-20261129T1535Z-gemini-5c9e` (branch `part-c/dual-orch-test`).
Worker role: **edit-only runner** (`antigravity` / `gemini-4-neon`, `thought_level: medium`, `runtimeMode: full-access`).
You are a worker: **do NOT launch subagents**. **Do NOT run Python, pytest, or any interpreter.** **Do NOT run mutating git commands (`commit`, `push`, `switch`, etc.).**

## Write Set (write ONLY these 6 files)
1. `src/findsee/types.py`
2. `src/findsee/mode2/pipeline.py`
3. `src/findsee/mode2/live.py`
4. `tests/mode2/test_presets.py`
5. `tests/mode2/test_pipeline.py`
6. `docs/project/ORCHESTRATION_METHOD.md`

## Hard Rules (keep by contract under `full-access`)
- Stay inside `C:\git\findit-seeit`. Never read `.env*` or dump environment variables.
- No package installs, downloads, or process kills.
- Follow `CLAUDE.md` rule 1.4 strictly: **detailed comments on EVERY new/edited block, line, and variable** (explaining purpose, reasoning, units/dtypes/shapes where relevant); accurate docstrings; **ASCII-only in all Python code (`0x20-0x7E` + `\n`)**; preserve existing unrelated comments/docstrings and `pathlib`/UTF-8 conventions.

## Exact Changes Required

Read each of the 6 target files first before editing:

### 1. `src/findsee/types.py`
- Fix the comment on line 40 inside `_is_real_number` (which currently overgeneralizes NumPy float subclassing): explicitly note that `isinstance(value, (int, float))` accepts Python `int`/`float` and `np.float64` (which subclasses `float`), while `np.float32` and NumPy integer scalars (`np.int64` etc.) do not subclass Python `int`/`float` and are rejected.
- Wrap `math.isfinite(value)` in:
  ```python
  try:
      return math.isfinite(value)
  except OverflowError:
      # Python ints larger than IEEE-754 float max (~1.8e308) raise OverflowError in math.isfinite.
      return False
  ```
  so huge Python `int` inputs (`10**400`) cleanly return `False` and cause `Preset.__post_init__` to raise `ValueError` instead of leaking `OverflowError`.

### 2. `src/findsee/mode2/pipeline.py`
- Update `_clahe_lab_l` docstring note (lines 198-201): fix `"min(tile, h, w) per side"` to accurately explain that `grid_h = min(tile, h)` and `grid_w = min(tile, w)` are clamped independently per axis (`tileGridSize=(grid_w, grid_h)`), which can be rectangular when only one side of a small crop is smaller than `tile`.
- In `_display_color_precomp` (lines 313-319): guard against `np.float32` overflow/warnings on extreme finite `blue_gain` (e.g. `1e40`). Because `img[..., 0]` is `uint8`, `0 * gain == 0` for any finite gain `>= 1.0`, and for any pixel `>= 1`, any `gain >= 255.0` saturates to `255` after clipping. Clamp the scaling factor before converting to `np.float32`:
  ```python
  # Cap effective gain at 255.0: for uint8 inputs, 0 stays 0 and any pixel >= 1 saturates to 255,
  # avoiding float32 overflow/warnings at extreme finite gains (e.g. 1e40).
  effective_gain = float(min(blue_gain, 255.0))
  blue = img[..., 0].astype(np.float32) * np.float32(effective_gain)
  ```
  Keep the rest of `_display_color_precomp` and its exact `float32` + `np.rint` + `np.clip` semantics unchanged for gains `<= 255.0`.

### 3. `src/findsee/mode2/live.py`
- Keep ALL existing public symbols, signatures, constants, and `FpsMeter` / `draw_status` / `open_camera` behavior intact (all 182 existing tests must keep passing).
- Inside `run_live`: add lightweight **in-memory only** per-mode timing instrumentation so when the user exits (`q`/`Esc` or read failure), `run_live` logs concise `INFO` performance lines useful for B-10 live-camera reporting:
  - Track per-mode lists of durations in milliseconds (keyed by `"raw"` or `active.name`):
    - `mode_enhance_ms: dict[str, list[float]]` — time around `enhance(frame, active)` using `time.perf_counter()` (empty or omitted for `"raw"`).
    - `mode_loop_ms: dict[str, list[float]]` — time interval from the previous rendered frame to the current rendered frame (`(now - prev_frame_time) * 1000.0`) **when the mode key stayed the same as the previous frame** (so switching presets doesn't distort interval stats; first frame in a mode records count in `mode_frames` without a cross-mode delta).
    - `mode_frames: dict[str, int]` — total frames displayed per mode.
    - `mode_order: list[str]` — order in which modes were first visited (for deterministic log order).
  - Use a small private helper (e.g. `_log_live_summary(...)`, with full docstring and comments) called in `finally` right after `capture.release()` and `cv2.destroyAllWindows()` (only if `total_frames > 0`):
    - Log one `INFO` line for total frames and effective size, and one ASCII `INFO` line per visited mode:
      `live summary mode=%s frames=%d loop_n=%d loop_median_ms=%s loop_p90_ms=%s loop_fps=%s enhance_median_ms=%s`
      Compute `median`/`p90` with `np.median` / `np.percentile(..., 90)` when `mode_loop_ms` is non-empty, else `"none"` (never `0` for unmeasured!).
    - Zero disk writes (`DATA_POLICY.md` compliance preserved), purely ASCII log lines (`CLAUDE.md` rule 1.4).

### 4. `tests/mode2/test_presets.py`
- Add one regression test verifying that passing a huge Python `int` (`10**400`) to float fields (`zoom`, `clahe_clip`, `sharpen_amount`, `blue_gain`) raises `ValueError` cleanly via `Preset` / `dataclasses.replace` instead of `OverflowError`. Comment every line/block thoroughly, ASCII-only.

### 5. `tests/mode2/test_pipeline.py`
- Add one regression test verifying that `enhance` with `display="color_precomp"` and an extreme finite `blue_gain=1e40` emits no `RuntimeWarning` (`warnings.catch_warnings(record=True)` + `warnings.simplefilter("always")` on a small deterministic image containing both `0` and positive blue channel pixels), maps `0 -> 0` and `>= 1 -> 255` in channel 0, and leaves channels 1 and 2 identical to `plain`. Comment every line/block thoroughly, ASCII-only.

### 6. `docs/project/ORCHESTRATION_METHOD.md`
- Update the **Codex** row of the `Launch recipe in T3 Code` table (around line 80) to record the verified recipe:
  `providerInstanceId: codex`, model `gpt-6.2-sol`, `reasoningEffort: high` (via `t3_thread_launch` `options: [{"id": "reasoningEffort", "value": "high"}]`); its runners via `delegate_task` with `codex` / `gpt-6.2-sol`, `options: {"reasoningEffort": "medium"}` (verified 2026-11-26 in `C-20261126T0530Z-codex-7c2d`). Also update the model-date note at line 90 if helpful (`checked 2026-11-26`). Keep everything else in `ORCHESTRATION_METHOD.md` unchanged.

## Hand-back
Reply concisely listing the 6 files edited, a summary of each change, and confirming 0 Python runs, 0 non-ASCII bytes in Python files, and strict write-set compliance.

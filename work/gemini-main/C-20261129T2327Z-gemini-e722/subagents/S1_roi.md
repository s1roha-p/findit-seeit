# Runner Brief `G5-S1`: Mode 2 `"放大看"` Sighting-Box ROI Helper

- **Lead session:** `C-20261129T2327Z-gemini-e722`
- **Authority & frozen contract:** `work/gemini-main/C-20261129T2327Z-gemini-e722/LANES.md` §1.1 & §2.

## Strict Rules (Must-Nots)
1. **Edit-only:** Do NOT run `pytest`, `python`, `git`, or any shell commands; do NOT install/download anything; do NOT spawn subagents.
2. **Blind-room rule:** Do NOT read or inspect any files under `tests/`.
3. **Strict write set:** Create/edit ONLY:
   - `src/findsee/mode2/roi.py`
   - `src/findsee/mode2/__init__.py`
4. **Code discipline (`CLAUDE.md` rule 1.4):** Pure ASCII ONLY (`b < 128`, no Chinese/em-dash/smart quotes anywhere in `.py` files), concise docstrings on modules/functions, detailed inline comments on every block, line, and variable.

## Implementation Steps
1. Read `src/findsee/mode2/__init__.py`, `src/findsee/mode2/pipeline.py` (for `_validate_image`, `_resolve_preset`, `enhance`), and `src/findsee/types.py`.
2. Create `src/findsee/mode2/roi.py` implementing strictly `LANES.md` §1.1 (`__all__ = ["crop_box", "enhance_roi"]`):
   - `crop_box(image, box, *, pad_ratio=0.15, min_side=8)` with full input validation (`_validate_image`, `box` non-str/bytes Sequence of 4 non-bool `int` with `x1 < x2`, `y1 < y2` intersecting frame bounds, finite non-bool `pad_ratio >= 0.0`, non-bool `int` `min_side >= 8` and `<= min(H, W)`), symmetric `pad_ratio` expansion clamped to `[0, W] x [0, H]`, and edge-shifted `min_side` expansion so small boxes near frame borders remain `>= min_side` when frame permits. Never mutate input `image`; return contiguous copy + `(rx1, ry1, rx2, ry2)` tuple of `int`.
   - `enhance_roi(image, box, preset, *, pad_ratio=0.15, zoom_override=None, output_size=None)` validating `preset`, `zoom_override` (if non-None via `dataclasses.replace`), and `output_size` (before cropping: `None` or non-str/bytes Sequence of 2 non-bool `int >= 8`), running `crop_box` + `enhance`, resizing to `(out_w, out_h)` via `INTER_CUBIC` when upscaling else `INTER_AREA` when needed, and returning `(enhanced, clamped_box)`.
3. Update `src/findsee/mode2/__init__.py` to import and re-export `"crop_box"` and `"enhance_roi"` in `__all__` (preserving all 7 existing exports and module behavior — never import `live.py` or `cv2` at top level unless via existing `pipeline` import).
4. Report exact files created/edited, exported `__all__` symbols, and edge cases checked.

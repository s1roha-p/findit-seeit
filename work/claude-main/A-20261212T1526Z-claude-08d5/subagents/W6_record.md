# W6 record - scripts/annotate_mode1.py (round A3, LANES 3.2)

Worker: Claude `stage-runner` W6, session A-20261212T1526Z-claude-08d5, 2026-12-13. Contract: LANES.md section 3.2
(format: section 1.2 as amended by 1S). No data/, no real photos, no camera, no window, no git beyond read-only.

## Files

- `scripts/annotate_mode1.py` - sha256 `66fd99e2caf4eec6e874185dc1321918e7f1cdc4240a69f01e566f78c9624c4a`, ASCII only.
- `tests/test_annotate_mode1.py` - sha256 `16b9614606a58ba5abdeb4bbcd0dfe19164c6e8a3dcd8f56bda728bcacc47aa3`, ASCII only,
  30 tests (21 functions, one parametrized x9).
- Scratch: `work/tmp/A-20261212T1526Z-claude-08d5/W6/pt` (pytest basetemp), `W6/ascii_fix.py` (see Incidents).

## Run

`PYTHONPATH='src;.' GRADIO_ANALYTICS_ENABLED=False conda run -n findsee --no-capture-output python -B -m pytest -q -p
no:cacheprovider --basetemp work/tmp/A-20261212T1526Z-claude-08d5/W6/pt tests/test_annotate_mode1.py`
-> `30 passed in 3.43s` (first run), `30 passed in 2.35s` (after the ASCII fix). conda `findsee`, Python 3.11.18,
OpenCV 4.10.0 (`selectROIs` present), Windows 10. Tier: E0 unit evidence; no metric. Not tested: a real `draw`
window (no GUI use allowed here) - the first real use should be a member's manual check.

## Choices beyond the contract

1. Output: success prints one ASCII JSON summary (`status` prints plain ASCII lines: `images N`, `objects M`, one
   `<item_key> <count>` per item in TARGET_ITEMS order including zeros, then `no_objects <file>` with non-ASCII
   as `\uXXXX`). Errors: `annotate_mode1.py: error: ...` on stderr, exit 2; argparse usage errors also return 2
   (raising parser, as in eval_mode1_detect.py) instead of SystemExit. `cv2.error` and `OSError` also map to 2.
2. `init`: also refuses an undecodable photo and a missing `--images`; sorts by `Path.name` (Python string order);
   only regular files; symlinks are resolved, so a link pointing outside the root is refused; creates the parent
   folder of `--out`; the session/split/file syntax is enforced by the `load_annotations` re-validation (a bad
   session fails before anything is written). EXIF message names
   `python scripts/build_manifest.py sanitize --input-dir IN --output-dir OUT`.
3. `add`/`draw`/`preview` verify the image bytes against the recorded `sha256` (boxes belong to exact bytes);
   `add --box` accepts only ASCII decimal digits (spaces around commas allowed), so negatives are a syntax error.
4. `remove --index` is 0-based (the preview labels boxes `<key> #N` with the same index); `remove` and `status`
   take no `--image-root` (LANES lists none; validation does not open images, the repo root only forms paths).
5. `draw`: display size = round(side * 1280 / longest side) per axis; display->image factors are exact `Fraction`s
   of the rounded sizes; outward rounding floor(x1), ceil(x2); zero-size ROIs skipped; boxes clipped to the image;
   existing boxes drawn grey as context; window name ASCII; `namedWindow(WINDOW_AUTOSIZE)` then `selectROIs`
   (`showCrosshair=True`, `fromCenter=False`), `destroyAllWindows` in `finally`. `imshow` is not called.
   An unknown label is refused before any window.
6. `preview`: names `<NNN>_<stem>.png` (0-based image index, stem with chars outside `[A-Za-z0-9_-]` -> `_`, max 60);
   every output planned and checked before any write; existing outputs refused and written with `"xb"`; boxes
   outside the image refused; line width/font scale grow with image size. Besides `ensure_safe_derived_output`
   (which also accepts git-ignored paths), a stricter check refuses any preview of a data/raw/ photo (active or
   repo-anchored) outside data/private/ (active or repo-anchored), per the parenthetical in 3.2.
7. Writes: `tempfile.mkstemp` in the destination folder (`.<name>.*.tmp`), UTF-8, LF newlines, indent 2,
   `ensure_ascii=True`, trailing newline; `load_annotations(temp)` then `os.replace`; any failure unlinks the temp.
   `init` re-checks that `--out` did not appear before replacing. Edits keep the raw JSON (labels as given, extra
   keys preserved).

## Test notes

- EXIF case: a cv2-encoded JPEG with an `Exif\0\0` APP1 segment (minimal TIFF header, empty IFD0) inserted after SOI.
- draw: `cv2.namedWindow`/`imshow`/`selectROIs`/`destroyAllWindows` monkeypatched (`raising=False`); covers 2x
  scale + empty ROI + clipping (2560x1280), outward rounding (1281x100: display 1..2 -> 1..3), identity, Esc (file
  byte-identical), `cv2.error` (windows closed, exit 2), unknown label (no GUI call).
- preview raw policy: `FINDSEE_DATA_DIR` set to `tmp_path/data`; because basetemp is inside the repo, the refusal of
  the public output may come from either `ensure_safe_derived_output` (git check-ignore) or the strict check; the
  test asserts only the refusal and that data/private/ is accepted.
- Re-validation: `am.load_annotations` monkeypatched to fail on the second call; target unchanged, temp in the same
  folder and removed.

## Incidents

- The Write tool turned `\uXXXX` escapes in my source into literal zh-TW characters (1 in a comment of the script,
  4 in test literals). Fixed with `W6/ascii_fix.py` (escapes every code point > 127; run through conda `findsee`),
  re-ran the tests (30 passed), both files now 0 non-ASCII bytes.
- Guard blocks (expected per the brief): two read-only shell lines were refused with "BLOCKED: No project
  environment (conda env `findsee` or the project's `.venv`) is active ..." - one grepped `eval/` files, the other
  ran `grep -P`/`sha256sum`/`git status` over `scripts`, `tests/test_annotate_mode1.py` and `data`; a line with a
  `..` path was refused ("resolves outside the project directory"). The same reads were done with the Read/Grep
  tools and absolute paths, as the brief directs; nothing under data/ was read.

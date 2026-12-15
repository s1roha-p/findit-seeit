# W5 record - eval/eval_mode1_lastseen.py (LANES 3.1)

Worker: Claude `stage-runner` W5, session `A-20261212T1526Z-claude-08d5`, 2026-12-13 (UTC). Environment: conda
`findsee` on Windows 10 (CPU), `PYTHONPATH=src;.`, `GRADIO_ANALYTICS_ENABLED=False`. No model loaded, no camera, no
install or download, no git beyond read-only `git status --short`.

## Files

| File | sha256 |
|---|---|
| `eval/eval_mode1_lastseen.py` (new, ASCII) | `9d194e7b940ab8ed0d020f476e28c1900e79f6566283db515f2359c69c90d73f` |
| `tests/eval/test_eval_mode1_lastseen.py` (new, ASCII) | `b2cb31af5f05bc1bc46ffca28f973c3891a5ed0990c8473932ae002477a474ae` |
| `tests/fixtures/mode1/lastseen_demo.json` (lead's, read only) | `9d695ebd8fea3630baa7234017975e49e6fbcef1b0cffc58a376073fe7b6a084` |

## Commands and results

1. `conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider --basetemp
   work/tmp/A-20261212T1526Z-claude-08d5/W5/pt tests/eval/test_eval_mode1_lastseen.py` - first attempt: 54 errors
   at setup, `FileNotFoundError: [WinError 3]` because the basetemp parent `work/tmp/.../W5` did not exist (pytest
   does not create parents). Created the folder with `mkdir -p`; rerun: **54 passed**.
2. After making the test source ASCII-only (the Write tool had turned `\uXXXX` escapes into characters; now built
   with `chr()`) and adding an astral-escape assertion: the same command plus `tests/eval/test_eval_mode1_detect.py`
   -> **199 passed** (54 new, 145 existing) in 35.6 s.
3. `python -B eval/eval_mode1_lastseen.py --script tests/fixtures/mode1/lastseen_demo.json --detections oracle
   --data-dir work/tmp/A-20261212T1526Z-claude-08d5/W5/demo_store` -> exit 0, store folder removed afterwards.
   E0 smoke only, no record written: n_captures 5, n_queries 8, intent/location/lastseen accuracy 1.0 / 1.0 / 1.0.

Oracle demo, per query (all `correct: true`):

| # | question | expect / got item | expect / got room |
|---|---|---|---|
| 0 | phone, where (after 1 capture) | phone / phone | desk / desk |
| 1 | my phone | phone / phone | bedroom / bedroom |
| 2 | remote, where put | remote / remote | living room / living room |
| 3 | water cup, where | cup / cup | dining table / dining table |
| 4 | reading glasses | reading_glasses / reading_glasses | study / study |
| 5 | where is my phone | phone / phone | bedroom / bedroom |
| 6 | keys, where | keys / keys | null / null |
| 7 | weather today | null / null | null / null |

## Choices beyond LANES 3.1

1. The script's `annotations` path is resolved against `--image-root` (default repo root), the same base as the
   annotation `file`s; it is validated with `eval_mode1_detect._validate_file_field` (relative POSIX, no backslash,
   no `..`, `.` or empty segment - slightly stricter than "no `..`").
2. `load_script` also requires at least one capture (no split exists otherwise). Split and sha256 checks apply to
   captured images only; uncaptured annotation entries may be of any split or unpinned.
3. `expect_location` must be non-blank after strip (stored rooms are stripped, as `capture._save_frame` does, so a
   blank value could never match); compared verbatim otherwise. Capture locations are stored stripped.
4. `load_script` returns `{path, annotations, annotations_path, images (captured only), steps (normalised), split,
   n_captures, n_queries}`.
5. `run_script` requires `data_dir` to be new or empty (`ValueError` otherwise, nothing touched), uses
   `eval_mode1_detect._read_image` (digest, decode, box bounds) and writes JPEGs with default OpenCV quality and
   exclusive creation. Model mode calls `detector.detect(frame)` with no keyword (the detector's default 0.30),
   on the decoded saved JPEG, as `LocalBackend._index` does. The detector is also passed to `LocalBackend`.
6. The result adds `per_capture` (`index`, `image`, `minutes_ago`, `n_detections`, sorted ASCII `labels`) so the
   lead can see what the model recorded per capture. `got_item` for a label outside `ITEM_KEYS` (impossible from
   `parse_query`) falls back to its `\uXXXX` text.
7. `main`: default tier is the highest allowed (E1 for model on dev, else E0); `--tier` choices are `E0`, `E1`.
   An explicit `--data-dir` must be new or empty (exit 2); after the run, unless `--keep-store`, a folder the run
   created is removed, and a pre-existing empty folder is emptied but kept. A cleanup `OSError` is a stderr warning,
   exit stays 0 (the measurement is valid). Errors other than `ValueError`/`FileNotFoundError` during the run (e.g.
   a detector crash) propagate with a traceback; the store is still cleaned up.
8. Record: `dataset` has `annotations`, `annotations_sha256`, `split`, `n` (captures), `n_images`, `n_queries`,
   `sessions`, `session_ids`; `config` has `detections`, `detector`, `model_file`, `model_sha256`,
   `score_threshold` (0.30), `script`, `script_sha256`, `retention_hours`, `backend`.

## Risks and notes for the lead

- The module imports private helpers of `eval/eval_mode1_detect.py` (`_validate_file_field`, `_read_image`,
  `_Parser`, `_UsageError`, `_default_detector_factory`, `_detector_description`, `_display_path`,
  `_package_version`). That file is being edited by lane L (item 3); renaming any of them breaks this module. Both
  test files passed together on the current working tree.
- Scratch left for the lead to remove: `work/tmp/A-20261212T1526Z-claude-08d5/W5/pt` (pytest basetemp).

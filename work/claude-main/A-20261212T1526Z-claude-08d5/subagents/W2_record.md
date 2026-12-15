# W2 record - eval/eval_mode1_detect.py (B-01)

Worker: Claude stage-runner W2 for A-20261212T1526Z-claude-08d5. Environment: conda `findsee`, Windows 10, CPU.
Model: never loaded (fake detectors only). No git command beyond read-only; nothing in `data/` or `work/results/`.

## File

- `eval/eval_mode1_detect.py` sha256 `12fffd8b895a6577a8d2661b666f65d458fe6b3d199ca5557660785731e79ac0`
  (0 non-ASCII bytes; `py_compile` ok).

## Smoke (fake detector)

1. `PYTHONPATH='src;.' GRADIO_ANALYTICS_ENABLED=False conda run -n findsee --no-capture-output python -B
   work/tmp/A-20261212T1526Z-claude-08d5/W2/smoke.py` -> `failed: 0 of 35`. Covers box_iou (identical, touching,
   half overlap), match_image (TP, duplicate FP, cross-label confusion, FN), summarize (None ratios, `all`),
   load_annotations (canonicalization plus 12 rejection cases), evaluate (one detect call at the floor 0.05, keys
   `0.05/0.10/0.30` with 0.30 auto-added, all 7 ASCII item keys, threshold filtering, per_image at 0.30, out-of-bounds
   box), main (synthetic 0 with ASCII stdout, factory called once with TARGET_ITEMS, no dev images 2, bad tier 2,
   bad thresholds 2, usage 2, test without record 2, `--write-record` into scratch `results/` 0).
   Fixture `tests/fixtures/mode1/desk.png`: 900x600, sha256 `8a52c4ed...88f4dd43`.
   Scratch record `20261212T153336Z_A_mode1-detect-synthetic.json` (scratch only, git_commit `c9a9972...+dirty`).
2. By path without PYTHONPATH (sys.path bootstrap): `--bogus` -> exit 2 (argparse message on stderr);
   `--annotations <scratch ann> --split test` -> exit 2 (`split test requires --write-record and no --thresholds`).

## Choices beyond the contract (section 1.3 territory)

- `dataset.sessions` is the distinct-session **count** (int); extra keys `session_ids` (sorted tags), `n_objects`.
- `config` extra keys: `model_file` (repo-relative) and `model_sha256` (hash of `models/yolov8s-worldv2.pt` bytes,
  only with the default factory; `None` for an injected detector), `detector_score_floor`, `items` (ASCII keys).
  `detector` is `"YOLO-World (ultralytics <ver>), CPU"` by default, else the injected class's qualified name.
  `score_threshold` = operating 0.30; `thresholds` = full ascending list.
- Two distinct thresholds formatting to one key (e.g. 0.301 and 0.30) -> `ValueError` (no silent overwrite).
- `evaluate` validates `iou_threshold` (finite, (0, 1]) and requires `items` to be a non-empty subset of `ITEM_KEYS`.
- `evaluate` checks box bounds for every object, including labels outside `items`.
- An empty image file -> `ValueError` (undecodable) rather than a cv2 error.
- E2 with `--write-record`: `get_git_revision()` is called once before building the detector; `unknown`/`+dirty`
  -> exit 2 early (validate_record would refuse anyway). Tests may monkeypatch `eval.eval_mode1_detect.get_git_revision`
  and `write_record` (module-level names are used).
- With `--write-record` the record is written **before** stdout is printed; a write failure (`ValueError`/`OSError`,
  e.g. FileExistsError) -> exit 2, nothing on stdout, metrics JSON echoed to stderr so the run is not lost.
- `dataset.annotations` is repo-relative POSIX when inside the repo, else the bare file name (no home paths).
- `--help` returns 0 (argparse SystemExit code passed through).

## Limits

- Not run with the real detector (lead's lane L). `_default_detector_factory` imports `findsee.mode1.detect.Detector`
  lazily; unverified end to end here.
- Not run against `tests/eval/test_eval_mode1_detect.py` (blind lane W3).

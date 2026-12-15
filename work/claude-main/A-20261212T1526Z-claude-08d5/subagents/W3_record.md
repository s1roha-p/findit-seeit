# W3 record - blind contract tests for eval/eval_mode1_detect.py (B-01)

Worker: Claude stage-runner W3, session A-20261212T1526Z-claude-08d5, 2026-12-12 (UTC). Blind: eval/eval_mode1_detect.py
was never opened. Source of truth: LANES.md sections 0, 1.2, 1.3.

## Output

- `tests/eval/test_eval_mode1_detect.py` - sha256 `c96815418686fa24629080c34b41f9b8056c14f64ffef6a3b4d629a9588fdd1b`
- 53 test functions, 144 collected cases after parametrization (counted by AST in
  `work/tmp/A-20261212T1526Z-claude-08d5/W3/count_cases.py`, not by pytest: the module does not exist yet).
- `conda run -n findsee --no-capture-output python -B -m py_compile tests/eval/test_eval_mode1_detect.py` -> rc 0.
  Side effect: py_compile writes `tests/eval/__pycache__/test_eval_mode1_detect.cpython-311.pyc` (git-ignored).
- ASCII-only: yes (byte scan). Tests NOT run (module missing; collection error expected until integration).

## Groups (cases)

1. Constants (2): IOU_THRESHOLD, DEFAULT_THRESHOLDS, VALID_SPLITS values; ITEM_KEYS key order = TARGET_ITEMS and
   values = the seven frozen ASCII keys.
2. load_annotations (63): valid document (file kept, path = image_root / file, sha256 None when absent or null,
   alias -> canonical label, box tuples, empty objects list); images never opened; 64-char session accepted;
   60 reject cases, one per bullet (top level, version 2/"1"/1.0/missing, images missing/empty/dict, entry not object,
   each required key missing, file empty/int/leading slash/backslash/`..`/`.`/empty segment/trailing slash/duplicate,
   split unknown/int, session empty/space/leading `_`/leading `-`/65 chars/trailing newline/int, sha256 uppercase/63/
   65/non-hex/int, objects str/dict/null, object list/extra key/missing key, label unknown/"Phone"/int, box len 3/5,
   float, bool, str, dict, negative, x1 == x2, x1 > x2, y1 == y2, y1 > y2) -> ValueError.
3. box_iou (8): overlap 1/3, containment 0.16, identity 1, touch x/y/corner 0, disjoint 0, exactly 0.5; symmetric;
   float in [0, 1].
4. match_image (14): empty; greedy by score beats input order and is not optimal; equal scores keep input order
   (observed through a confusion); equal IoU -> earlier object (both object orders); duplicate -> FP; wrong label ->
   FN + FP + confusion; confusion equal IoU -> earlier object; sub-threshold wrong label -> no confusion; IoU 0.5
   exactly counts; custom iou_threshold; objects-only -> FN.
5. summarize (2): gt/recall/precision per label, None when the denominator is 0, 0.0 when it is not, "all" over
   summed counts; empty counts -> "all" zeros and None.
6. evaluate (26): one keyword detect call per image at min threshold, image (H, W, 3) uint8; operating 0.30 added;
   default keys and de-duplication; per-threshold filtering and "all"; every ASCII item key with zero/None; confusion
   list sorted by (gt, predicted); n_images, n_sessions, per_image at the operating threshold in input order; sha256
   match ok / mismatch ValueError; box at width/height ok, beyond ValueError; missing file FileNotFoundError;
   undecodable ValueError; non-ASCII file name read; unknown detection label and label outside an `items` subset
   ValueError; objects outside `items` ignored; bad thresholds (empty, 0, negative, >1, nan, inf, bool, str, None,
   one bad among good) ValueError; 1.0 accepted.
7. main (29): synthetic stdout is one ASCII JSON object, split filter, default thresholds, factory called once;
   `--thresholds` comma list; `--write-record` (validate_record passes, file name = id, id pattern
   `<stamp>_A_mode1-detect-<split>`, part A, tier, runs 1, git_commit from patched get_git_revision, metrics == stdout,
   non-empty free-text fields, required dataset/config keys, annotations_sha256, n, iou 0.5, agnostic_nms_iou 0.8);
   dev default E1 and E0 allowed; test -> E2 with only "0.30"; 7 forbidden tier/split combinations -> 2, no factory
   call, nothing written, empty stdout; dev/test without sha256 -> 2 before factory; sha256 only needed on selected
   images; synthetic without sha256 ok; no images for split -> 2; invalid/missing annotations -> 2, no factory call;
   missing image and unknown detection label -> 2, nothing written; bad `--thresholds` -> 2; unknown split/tier or
   no `--split` -> 2.

## Contract ambiguities (left untested or tolerated, not guessed)

1. Usage errors: 1.2 says "return 2", but an argparse CLI raises `SystemExit(2)`. The helper `_run_main` accepts
   either; if the lead wants strictly `return 2`, tighten `_run_main`.
2. `version: true` - bool is an int subclass equal to 1; "not the int 1" does not say whether bool is rejected
   (bool is rejected explicitly for boxes and thresholds only). Untested.
3. `file` "is absolute" is platform-dependent: `C:/x.png` is absolute on Windows but not POSIX. Only `/a.png` is
   tested (rejected by the empty-segment rule on every platform).
4. `evaluate(thresholds=(1,))` (int, not float): "finite floats" vs a usual int-accepting check. Untested.
5. Empty tokens in `--thresholds` (`0.1,,0.2`): parse error or skipped? Untested.
6. The `items` value passed to `detector_factory` is not frozen (presumably TARGET_ITEMS). Only "called once" and
   "not called on validation failure" are asserted.
7. 1.2 says `--write-record` "prints the written path on stderr" while 1.3 leaves stderr text unspecified. Not asserted.
8. `dataset["sessions"]`: count or list of ids is not frozen. Only presence asserted.
9. `config["score_threshold"]` value (0.30 operating vs min threshold) is not frozen. Only presence asserted.
10. Whether the `items` dict for an `items` subset contains only the subset's keys ("one entry for every label in
    items" does not forbid others). Only the ignored object's effect on gt is asserted.
11. Whether unselected images (other split) must exist / are validated at evaluate time. Tests keep all files present.
12. Order of detect calls across images is not frozen; tests identify images by fill value, not call order (except
    the single-image cases).

## Integration risks for the lead

- E2 record test patches `get_git_revision` on both `m` and `eval.records`; if W2 obtains the revision another way
  (e.g. a local alias under a different name), the real `+dirty` tree makes write_record refuse E2 and that test
  fails for an environmental reason, not a contract one.
- Tests assume `evaluate` raises on a bad sha256/box/decode before or independent of calling the detector; they do not
  assert the order.

# LANES - Part A round A1: Mode 1 per-item detection report (B-01)

Lead: Claude MAIN `A-20261212T1526Z-claude-08d5`, branch `part-a/mode1` (head `c9a9972` plus uncommitted Gemini
Round 12 Part C/D edits that must be preserved). Workers: Claude `stage-runner` only (the user asked for no Codex or
Gemini this session). Method: `docs/project/ORCHESTRATION_METHOD.md`.

## 0. Facts

- Mode 1 code: `src/findsee/mode1/{detect,memory,backend,capture,ui,__main__}.py`. `Detector(items, *, model=None)`
  sets English prompts for the seven canonical `config.TARGET_ITEMS` (zh-TW strings) and `detect(image)` returns
  `list[findsee.types.Detection]` (`label` canonical item, `score` in [0, 1], `box` half-open int `(x1, y1, x2, y2)`)
  using `config.DEFAULT_DETECTION_SCORE_THRESHOLD = 0.30`, class-agnostic NMS at IoU 0.8, CPU.
- `config.ITEM_SYNONYMS` maps canonical items, zh-TW synonyms and lowercase English aliases (`phone`, `remote`,
  `cup`, `keys`, `key`, `wallet`, `glasses`, `reading glasses`, `medicine`, `drug bag`) to canonical items.
- Records: `eval/records.py` (`make_record_id`, `validate_record`, `write_record`, `get_git_revision`,
  `file_sha256`, `VALID_PARTS`, `VALID_TIERS`). Protocol: `docs/project/EVALUATION_PROTOCOL.md` (Mode 1: recall and
  precision per item, IoU >= 0.5 counts as found, with detector name, model file and score threshold).
- Standalone eval scripts prepend `<repo>/src` and `<repo>` to `sys.path` (see the top of `eval/dev_pilot.py`).
- Environment: conda `findsee` (Windows 10, CPU). Tests run with `PYTHONPATH=src;.` and
  `GRADIO_ANALYTICS_ENABLED=False`.

## 1. Frozen interface

### 1.1 Lead change to `Detector.detect` (lane L)

`Detector.detect(image, *, score_threshold: float | None = None) -> list[Detection]`. `None` means
`DEFAULT_DETECTION_SCORE_THRESHOLD`. A value that is a bool, not an int/float, not finite, or outside `(0, 1]` raises
`ValueError`. Only detections with `score >= score_threshold` are returned. Nothing else changes.

### 1.2 `eval/eval_mode1_detect.py` (lane W2 implements, lane W3 tests)

Module constants:

- `IOU_THRESHOLD: float = 0.5`
- `ITEM_KEYS: dict[str, str]` mapping each canonical `TARGET_ITEMS` entry, in order, to an ASCII key:
  `reading_glasses`, `drug_bag`, `remote`, `keys`, `wallet`, `phone`, `cup`.
- `DEFAULT_THRESHOLDS: tuple[float, ...] = (0.05, 0.10, 0.20, 0.30)`
- `VALID_SPLITS: tuple[str, ...] = ("synthetic", "dev", "test")`

Annotation file (UTF-8 JSON object):

```json
{"version": 1,
 "images": [{"file": "tests/fixtures/mode1/desk.png", "split": "synthetic", "session": "synth01",
             "sha256": "<optional 64 lowercase hex>",
             "objects": [{"label": "phone", "box": [170, 90, 381, 512]}]}]}
```

`load_annotations(path, *, image_root) -> list[dict]` returns one dict per image with keys `file` (str as given),
`path` (`pathlib.Path` = `image_root / file`), `split`, `session`, `sha256` (str or `None`), `objects` (list of
`(canonical_label, (x1, y1, x2, y2))` tuples in file order). It raises `ValueError` when:

- the top level is not an object, `version` is not the int `1`, or `images` is not a non-empty list;
- an image entry is not an object or lacks `file`, `split`, `session` or `objects`;
- `file` is not a non-empty str, is absolute, contains a backslash, a `..` segment, a `.` segment or an empty segment,
  or appears twice;
- `split` is not in `VALID_SPLITS`;
- `session` does not fully match `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`;
- `sha256` is present and not 64 lowercase hex characters (it may be absent or `null`);
- `objects` is not a list (an empty list is a valid negative image), an object is not an object with exactly the
  keys `label` and `box`, `label` is not a str key of `ITEM_SYNONYMS`, or `box` is not a list of four ints
  (bool rejected) with `0 <= x1 < x2` and `0 <= y1 < y2`.

It does not open the images.

`box_iou(a, b) -> float`: half-open integer boxes; area `(x2-x1)*(y2-y1)`; intersection-over-union in `[0, 1]`; `0.0`
when they do not overlap or only touch.

`match_image(objects, detections, *, iou_threshold=IOU_THRESHOLD) -> dict` where `objects` are
`(canonical_label, box)` tuples and `detections` are `Detection`s. Returns
`{"counts": {label: {"tp": int, "fp": int, "fn": int}}, "confusions": {(gt_label, predicted_label): int}}`.
`counts` has a key for every label present in `objects` or `detections`. Per label, detections are taken in
descending score order (equal scores keep input order); each is matched to the not-yet-matched ground-truth object of
the same label with the highest IoU, if that IoU is `>= iou_threshold` (equal IoU: the earlier object); a matched
detection is a TP, an unmatched one an FP; unmatched objects are FNs. For each FP detection, the object of a
**different** label with the highest IoU (equal: earlier) is found; if that IoU is `>= iou_threshold`,
`confusions[(that object's label, detection label)] += 1`. Labels whose confusion count would be zero are absent.

`summarize(counts) -> dict` takes `{label: {"tp", "fp", "fn"}}` and returns `{label: {"gt": tp+fn, "tp", "fp", "fn",
"recall": tp/(tp+fn) or None when tp+fn == 0, "precision": tp/(tp+fp) or None when tp+fp == 0}}` plus a key `"all"`
with the same fields over the summed counts.

`evaluate(images, detector, *, thresholds=DEFAULT_THRESHOLDS, iou_threshold=IOU_THRESHOLD, items=TARGET_ITEMS) ->
dict`:

- `images` are `load_annotations` dicts. `thresholds`: a non-empty sequence of finite floats in `(0, 1]`, bool
  rejected, otherwise `ValueError`; the operating threshold `DEFAULT_DETECTION_SCORE_THRESHOLD` is always added; the
  set is de-duplicated and sorted ascending.
- Each image is read with `cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)` (non-ASCII paths). A missing
  file raises `FileNotFoundError`; an undecodable file, a `sha256` that does not match the file bytes, or an object
  box with `x2 > width` or `y2 > height` raises `ValueError`.
- `detector.detect(image, score_threshold=min(thresholds))` is called exactly once per image; for each threshold `t`
  the detections with `score >= t` are matched.
- Objects whose label is not in `items` are ignored; a detection whose label is not in `items` raises `ValueError`.
- Returns:

```text
{"n_images": int, "n_sessions": int, "operating_threshold": 0.30, "iou_threshold": 0.5,
 "thresholds": {"0.05": {"items": {ascii_key: summary}, "all": summary,
                         "confusions": [{"gt": ascii_key, "predicted": ascii_key, "count": int}]}, ...},
 "per_image": [{"file": str, "gt": int, "tp": int, "fp": int, "fn": int}]}
```

Threshold keys are `f"{t:.2f}"`. `items` has one entry for **every** label in `items` (keyed by `ITEM_KEYS`, zero
counts and `None` ratios when absent). `confusions` is sorted by (`gt`, `predicted`). `per_image` is at the operating
threshold, in input order.

`main(argv=None, *, detector_factory=None) -> int`. CLI:

```text
python eval/eval_mode1_detect.py --annotations PATH [--image-root DIR] --split {synthetic,dev,test}
    [--thresholds 0.05,0.10,0.20,0.30] [--tier {E0,E1,E2}] [--write-record] [--results-dir DIR]
```

- `--image-root` defaults to the repository root. Only images whose `split` equals `--split` are evaluated; none
  -> exit 2.
- `--tier` default: `E0` for `synthetic`, `E1` for `dev`, `E2` for `test`. Allowed: `synthetic` -> `E0`; `dev` ->
  `E0` or `E1`; `test` -> `E2` only, and only with `--write-record` and without `--thresholds` (the operating
  threshold alone). Any other combination -> exit 2.
- `dev` and `test` require a `sha256` on every selected image (else exit 2).
- `detector_factory(items)` builds the detector (default: `findsee.mode1.detect.Detector(items)`), called once,
  after argument and annotation validation.
- Prints the `evaluate` result as one ASCII JSON object (`ensure_ascii=True`) to stdout, returns 0. Usage,
  `ValueError` and `FileNotFoundError` -> message on stderr, return 2, nothing written.
- With `--write-record`: also writes one record through `eval.records.write_record` (into `--results-dir`, default
  `work/results/`) with `part` `"A"`, id `make_record_id("A", f"mode1-detect-{split}")`, `metrics` = the `evaluate`
  result, `dataset` with at least `annotations`, `annotations_sha256`, `split`, `n` (images) and `sessions`, `config`
  with at least `detector`, `score_threshold`, `thresholds`, `iou_threshold`, `agnostic_nms_iou` (0.8), `runs` 1,
  non-empty `machine`, `environment`, `limitations`, `command`; `git_commit` from `get_git_revision()`. Prints the
  written path on stderr.

### 1.3 Unspecified (do not assert)

Error message text; key order inside JSON objects; the exact `machine`, `environment`, `limitations` and `command`
strings and any extra `dataset`/`config` keys; float formatting beyond threshold keys; whether a duplicate threshold
is reported; behaviour for an `items` argument that is not a subset of `TARGET_ITEMS`; stdout/stderr text other than
the single JSON object on stdout; anything about the model weights (tests never load a real model).

## 1R. Round A2 - B-03 storage after interruption (appended 2026-12-12T15:45Z; section 1 unchanged)

Facts: `capture._save_frame` names every snapshot `<taken_at UTC %Y%m%dT%H%M%S%f>Z_<camera>.jpg` (camera = decimal
index or `web`) and writes the JPEG **before** `MemoryStore.record` inserts its row. A crash in between leaves a JPEG
with no row, which `prune` (row-driven) never removes: it outlives the retention window. `prune` also re-raises the
first `OSError` from `unlink` (e.g. a file locked on Windows), and `LocalBackend` prunes before every lookup, so one
locked file breaks every query until it is released.

Frozen interface, `MemoryStore.prune(older_than: datetime) -> int` (lane L implements, lane W4 tests):

1. Unchanged: rows with `taken < older_than` are first marked `pending_delete=1` and hidden from `last_seen`.
2. Each marked row's JPEG is unlinked (`missing_ok`); the row (and its detections) is deleted only when the unlink
   succeeded or the file was already gone. An `OSError` from one unlink is logged at `WARNING` on the logger
   `findsee.mode1.memory`, does not propagate, leaves that row marked for the next prune, and the remaining rows are
   still processed.
3. New orphan sweep: a regular, non-symlink file directly in the snapshot directory whose name fully matches
   `^[0-9]{8}T[0-9]{12}Z_(?:[0-9]+|web)\.jpg$`, that has no `snapshots` row, and whose name timestamp (UTC) is
   earlier than `older_than` is unlinked; an `OSError` is logged at `WARNING` and skipped. Files with any other name,
   files with a row, and orphans at or after the cutoff are never touched.
4. Returns the number of rows deleted in step 2 plus orphan files deleted in step 3.
5. `older_than` must be timezone-aware (`ValueError` otherwise, as before).

Unspecified (do not assert): log message text; order of deletions; whether a name with an impossible date (e.g.
month 13) is skipped or raises - tests must not use one; behaviour for subdirectories named like snapshots.

Round A2 lanes: L writes `src/findsee/mode1/memory.py` and updates `tests/mode1/test_local.py::test_retry_failed_prune`
(it asserted the old re-raise); W4 (`stage-runner`, blind: never opens `memory.py`) writes only
`tests/mode1/test_memory_recovery.py`, `subagents/W4_record.md` and `work/tmp/A-20261212T1526Z-claude-08d5/W4/**`.
Tests use `FINDSEE_DATA_DIR` under `tmp_path` (see the `store` fixture in `tests/mode1/test_local.py`).

## 1S. Lead amendment to 1.2 (2026-12-12T16:20Z, after W2 and W3 finished; user asked for real phone and remote photos)

`VALID_SPLITS` gains `"web"`: openly licensed public photos with no people (author, license and source recorded next
to the files). Allowed tier: `E0` only (default `E0`); `sha256` required on every selected image, as for `dev` and
`test`. A `web` result never counts as B-01 dev evidence (EVALUATION_PROTOCOL.md: dev and test are the team's own
consented sessions). The lead edited `eval/eval_mode1_detect.py` and W3's constant test and added
`test_main_web_split_e0_only_and_pinned`.

## 3. Round A3 (2026-12-13; user: "do" items 1-4; no webcam on this laptop; Part B belongs to another member)

Do not change Part B's or Part D's interfaces. No camera, no new personal data.

### 3.1 `eval/eval_mode1_lastseen.py` (lane W5 implements and tests)

Purpose: the protocol's Mode 1 "last-seen accuracy" (share of scripted queries whose answered location matches the
ground truth), through the real app path `AppController(backend=LocalBackend(store, detector=...)).ask_mode1(q)`.
It doubles as the scripted demo.

Script file (UTF-8 JSON):

```text
{"version": 1,
 "annotations": "<repo-relative annotation file, LANES 1.2 format>",
 "steps": [
   {"capture": {"image": "<a `file` listed in that annotation file>", "location": "<room>", "minutes_ago": 120}},
   {"ask": {"question": "<text>", "expect_item": "<ITEM_SYNONYMS key> | null", "expect_location": "<room> | null"}}
 ]}
```

- `load_script(path, *, image_root) -> dict` validates (`ValueError`): version int 1; `annotations` a relative POSIX path
  without `..`; `steps` a non-empty list; each step an object with exactly one key `capture` or `ask`; capture keys
  exactly `image`, `location` (non-empty str after strip), `minutes_ago` (int, not bool, `0 <= m < 1440`, so inside
  the 24-hour retention); two captures with the same `minutes_ago` are rejected; `image` must be a `file` of the
  annotation file; ask keys exactly `question` (str), `expect_item` (`null` or an `ITEM_SYNONYMS` key, normalised to
  the canonical item), `expect_location` (`null` or non-empty str); at least one ask. All captured images must have
  the same annotation `split`, and a `sha256`.
- `run_script(script, *, detections, detector=None, data_dir) -> dict`: `detections` is `"oracle"` (annotation objects
  as `Detection(label, 1.0, box)`) or `"model"` (`detector.detect(frame)` at the default threshold on the decoded
  saved JPEG). Uses a fresh store under `data_dir` (sets `FINDSEE_DATA_DIR` for the run and restores it after).
  Steps run in list order with one fixed `start = datetime.now(timezone.utc)`. A capture verifies the image sha256,
  writes the image as a JPEG named like `capture._save_frame` (`<UTC %Y%m%dT%H%M%S%f>Z_0.jpg`,
  `taken_at = start - minutes_ago`, camera `"0"`, location as given) into the store's snapshot directory and calls
  `MemoryStore.record`. An ask calls `ask_mode1(question)`; `got_item` = `answer.query.item`, `got_location` =
  `answer.sighting.snapshot.location` or `None`; `intent_ok` = `got_item == expect_item`; `location_ok` =
  `got_location == expect_location`; `correct` = both.
- Returns `{"n_captures", "n_queries", "intent_accuracy", "location_accuracy", "lastseen_accuracy", "per_query": [...]}`;
  accuracies are shares in `[0, 1]` over all queries (`lastseen_accuracy` = share `correct`); `per_query` rows hold
  `index`, `question_ascii` (question with non-ASCII as `\uXXXX`), `expect_item`, `got_item` (ASCII keys from
  `eval_mode1_detect.ITEM_KEYS` or `null`), `expect_location`, `got_location`, `intent_ok`, `location_ok`, `correct`.
- `main(argv=None, *, detector_factory=None) -> int`:
  `--script PATH [--image-root DIR] --detections {oracle,model} [--tier {E0,E1}] [--write-record] [--results-dir DIR]
  [--data-dir DIR] [--keep-store]`. Default `--data-dir` is a new folder under `work/tmp/lastseen-<UTC stamp>/`;
  it is deleted after the run unless `--keep-store`. Tier: `oracle` -> `E0` only; `model` with split `synthetic` or
  `web` -> `E0`; `model` with `dev` -> `E1` (or `E0`); split `test` -> exit 2 (not supported yet). The detector
  factory is called once, only for `model`, after validation. Prints one ASCII JSON object; record part `A`, id slug
  `mode1-lastseen-<detections>-<split>`, `config` with at least `detections`, `score_threshold`, `script`,
  `script_sha256`; usage/validation errors -> stderr, exit 2, nothing written.
- Unspecified: message texts; key order; extra record fields; how the JPEG is encoded (quality).

Demo script fixture (lead): `tests/fixtures/mode1/lastseen_demo.json` on the web photos.

### 3.2 `scripts/annotate_mode1.py` (lane W6 implements and tests)

Helps members box their own photos into the LANES 1.2 format. Subcommands, `main(argv=None) -> int` (0 ok, 2 error,
message on stderr):

- `init --images DIR --split {synthetic,dev,test,web} --session S --out PATH [--image-root ROOT]`: every `*.jpg`,
  `*.jpeg`, `*.png` (case-insensitive) directly in DIR, sorted; `file` relative to ROOT (default repo root) in POSIX
  form; `sha256` of the bytes; `objects: []`. Refuses an existing `--out`, an empty folder, an image outside ROOT, and
  any image with EXIF (`eval.manifest.has_image_exif`; message points to `scripts/build_manifest.py sanitize`).
- `add --annotations PATH --file F --label L --box x1,y1,x2,y2 [--image-root ROOT]`: label must be an
  `ITEM_SYNONYMS` key (stored as given); box four ints, half-open, inside the image; `file` must exist in the file.
- `remove --annotations PATH --file F --index N`: removes object N of that image.
- `draw --annotations PATH --file F --label L [--image-root ROOT]`: opens `cv2.selectROIs` on the image (scaled to fit
  1280 px, boxes scaled back, rounded outward, clipped); appends every non-empty box; Esc with no box changes nothing.
- `preview --annotations PATH --out DIR [--image-root ROOT]`: writes one PNG per image with boxes and ASCII item keys;
  `config.ensure_safe_derived_output` must accept every output (photos from `data/raw/` preview only into
  `data/private/`).
- `status --annotations PATH`: ASCII counts per item key and the files with no objects.
- Every write re-validates the whole file with `eval.eval_mode1_detect.load_annotations` before replacing it
  (write to a temp file in the same folder, then `os.replace`), ASCII JSON (`ensure_ascii=True`, indent 2).
- Tests: `tests/test_annotate_mode1.py`, tmp_path only; `draw` tested with a monkeypatched `cv2.selectROIs` and
  `cv2.imshow`/`destroyAllWindows`; no window is opened in tests.

### 3.3 Lead lanes

- Item 3, remote/phone confusion: optional per-item prompt variants and an optional CLIP re-check of each detection
  in `src/findsee/mode1/detect.py`, default behaviour unchanged; harness options in `eval/eval_mode1_detect.py`;
  E0 comparison on `web` only (no tuning claim; dev photos decide).
- Item 4, P-3 budget: E0 timing of `Detector.detect` and JPEG encode/write on this CPU (scratch script, numbers in
  the change log).

| Lane | Owner | Writes only |
|---|---|---|
| W5 | `stage-runner` | `eval/eval_mode1_lastseen.py`, `tests/eval/test_eval_mode1_lastseen.py`, `subagents/W5_record.md`, `work/tmp/A-20261212T1526Z-claude-08d5/W5/**` |
| W6 | `stage-runner` | `scripts/annotate_mode1.py`, `tests/test_annotate_mode1.py`, `subagents/W6_record.md`, `work/tmp/A-20261212T1526Z-claude-08d5/W6/**` |
| L | lead | `src/findsee/mode1/detect.py`, `eval/eval_mode1_detect.py`, `tests/mode1/**`, `tests/eval/test_eval_mode1_detect.py`, `tests/fixtures/mode1/**`, docs, records, coordination files |

### 3.4 Short video upload for member demos (user request 2026-12-13; lead implements, W7 tests blind)

`findsee.mode1.backend`:

- `VIDEO_SAMPLE_SECONDS = 1.0`, `VIDEO_MAX_SECONDS = 60.0`, `VIDEO_MAX_SIDE = 1280`.
- `class VideoIndexResult(NamedTuple)`: `detections: list[Detection]` (best per label, labels in first-seen
  order), `frames_sampled: int`, `frames_saved: int`, `truncated: bool`.
- `LocalBackend.index_video(path, location) -> VideoIndexResult`:
  - `location` must be a non-empty string (`ValueError`). Prunes expired snapshots first, like `index_photo`.
  - Opens `cv2.VideoCapture(str(path))`; not opened, or no decodable frame at all -> `ValueError`; the capture is
    always released.
  - Reads frames in order. A frame is sampled when its timestamp (`CAP_PROP_POS_MSEC` after the read; if that is not
    positive and increasing, `frame_index / fps`; if fps is not positive, `frame_index / 30`) has reached the next
    sample time (0 s, 1 s, 2 s ...). Reading stops at the first frame whose time exceeds `VIDEO_MAX_SECONDS`
    (`truncated = True`).
  - Each sampled frame is downscaled with `INTER_AREA` so its longer side is at most `VIDEO_MAX_SIDE` (never
    upscaled), then passed to the shared detector (same lazy `Detector()` and inference lock as photos).
  - Per label, the detection with the highest score wins (ties: the earlier frame). Each frame that holds at least one
    winner is saved once through `capture.save_web_frame(frame, location)` and recorded with only its winning
    detections, so every label maps to exactly one saved snapshot. Frames with no winner are not stored.
    `frames_saved` = number of saved frames. A video with no detections stores nothing and returns empty.
  - If detection or storage fails, every JPEG this call created is deleted before the error propagates.
  - The uploaded video file itself is never copied or kept.
- `ui.build_memory_panel`: a `gr.Video` upload (sources `["upload"]`) and a button in the same panel; status text
  reports sampled/saved frames, found items and truncation; clears the previous answer like the photo path.

Unspecified (do not assert): status wording; exact sample frames chosen when timestamps jitter by less than a frame;
JPEG quality; log messages; order of saved frames on disk.

W7 (`stage-runner`, blind to `backend.py` changes) writes only `tests/mode1/test_video_upload.py`,
`subagents/W7_record.md`, `work/tmp/A-20261212T1526Z-claude-08d5/W7/**`. Synthetic videos are written with
`cv2.VideoWriter` (MJPG in `.avi`) under `tmp_path`; the detector is a fake with `detect(image)`.

### 3.5 Codex lane C-A3 (Codex MAIN `A-20261212T1527Z-codex-5cd3`, own T3 thread; user: Codex usage is back)

Writes only `work/codex-main/A-20261212T1527Z-codex-5cd3/**`, scratch `work/tmp/A-20261212T1527Z-codex-5cd3/**`,
and the last cell of its workboard row. Never edits source, tests, fixtures, docs, PROGRESS or BACKLOG, never runs
git commands that change anything (no add/commit/push/stash/checkout), never touches `data/` outside its own
`FINDSEE_DATA_DIR` scratch, never uses a camera.

1. End-to-end (E0, loopback 127.0.0.1:7864, `FINDSEE_DATA_DIR` = its scratch): start
   `python -m findsee.mode1 --port 7864`; build a short synthetic video (about 10-20 s, OpenCV `VideoWriter`, mp4v
   `.mp4` and MJPG `.avi`) from the `tests/fixtures/mode1/web/*.jpg` photos (no people); upload a photo and each
   video through the UI's HTTP API (gradio_client or the HTTP endpoints); then ask "phone", "remote", "cup", "keys"
   and hand a found item to Mode 2; record status texts, table rows, HTTP codes, timings, and whether the browser
   `gr.Video` path delivers a file path the backend can read. Stop the server it started (by its own PID) at the end.
2. Read-only review of the uncommitted round A3 code: `src/findsee/mode1/{backend,ui,detect}.py` (diff against
   `ebeda8b`), `eval/eval_mode1_lastseen.py`, `scripts/annotate_mode1.py`, `eval/eval_mode1_detect.py --verify`,
   against LANES 3.1-3.4, CLAUDE.md and DATA_POLICY.md. Findings ranked, each with file:line, a failure scenario and
   a suggested fix; the lead decides and applies.
3. Hand-back: `work/codex-main/A-20261212T1527Z-codex-5cd3/HANDBACK.md` (and its final message).

## 2. Lanes

| Lane | Owner | Writes only | Budget |
|---|---|---|---|
| L (lead) | Claude MAIN | `src/findsee/mode1/detect.py`, `tests/mode1/test_local.py`, `tests/fixtures/mode1/**`, `docs/{project,zh-TW}/ARCHITECTURE.md` (Mode 1 rows), `work/results/**` (E0 record), this session folder, `change_log/2026-12-12_15-26_part-a-mode1-detect-report.md`, `PROGRESS.md`, `work/{BACKLOG,WORKBOARD}.md` | integration and the only real-model run |
| W2 | `stage-runner` | `eval/eval_mode1_detect.py`, `subagents/W2_record.md`, `work/tmp/A-20261212T1526Z-claude-08d5/W2/**` | edit + fake-detector smoke, no model |
| W3 | `stage-runner` | `tests/eval/test_eval_mode1_detect.py`, `subagents/W3_record.md`, `work/tmp/A-20261212T1526Z-claude-08d5/W3/**` | edit + `py_compile`; blind: never opens `eval/eval_mode1_detect.py` |

## 3. Integration

1. `git status --short` against the write sets; non-ASCII scan of the new Python files.
2. Run `tests/eval/test_eval_mode1_detect.py`, `tests/mode1`, `tests/app` in conda `findsee`; a mismatch is decided by
   section 1 (code bug -> W2, test bug -> W3).
3. Real E0 run on `tests/fixtures/mode1/annotations.json` (synthetic split) with local weights; save the record.
4. Change log, PROGRESS, BACKLOG B-01, workboard release.

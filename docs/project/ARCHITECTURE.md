# Architecture and interfaces

**Status.** The Mode 2 pipeline, live camera view, demo CLI, camera benchmark, and evaluation tools are implemented.
Part D Round 8 adds shared configuration and types plus a Gradio app shell with an offline Mode 1 demo backend
and the Mode 2 image enhancement, ROI handoff, and medication-safe OCR paths. The Round 8 interface below
follows the frozen lane contract. The Part A entry point supports local text queries, one-shot camera capture,
YOLO-World inference, scheduled capture and SQLite last-seen lookup. Part B provides local voice search and spoken magnifier commands.
The unified app enables voice when available on loopback. The camera CLI needs `--voice`.

From the repository root in PowerShell with conda `findsee` active, set `$env:PYTHONPATH='src;.'` and run
`python -m findsee.mode1 --port 7863` to browse the local index. Upload a permitted photo or use the
browser webcam, enter the location and select **偵測並儲存**. Uploaded photos use submission time.
Try `tests/fixtures/mode1/desk.png` and query “phone” or “remote” to send a crop to Mode 2.
Add `--camera 0 --location desk` to record one permitted frame before opening the UI.
For member demos without a camera, open **上傳短影片** and upload a short video (sampled once per second,
first 60 s; only each item's best frame is indexed; the upload itself stays only in Gradio's local temporary
cache under `data/runtime/`, which the app's cache cleanup clears).
Optionally add `--interval-seconds 60` to wait 60 seconds after each capture before repeating
while the server runs. This is an example interval. Indexing requires `models/yolov8s-worldv2.pt` and
`models/clip/ViT-B-32.pt`. Expired snapshots are pruned on startup, capture and lookup.

Run `python -m findsee.app` for the local photo and video index, the demo scene (**載入示範場景**), the
detailed scan (**精細偵測並儲存**) and **我的物品** personal-item search. The CLI defaults to `--mode1 local` with
Small Fused ranking and synonym prompts (`--mode1-model small --mode1-rescue on`; ranking `fused` and prompts
`synonyms` follow from CLIP being on; user decision 2026-12-13, temporary for team demo testing). Use
`python -m findsee.app --mode1 demo` for built-in examples without weights. Local mode downloads missing weights on
its first start (about 380 MB, SHA-256 verified), refuses `--share`, and stops with an error if the weights cannot
be downloaded or fail verification. Startup reports the requested and effective backend and the Mode 1 options.

Both modes offer a Mode 2 video upload. Choose a time in the first 60 seconds and press **擷取影像**.
The first available frame at or after that time replaces the source, clearing previous enhancement and OCR.
The decoder caps the longer side at 1280 pixels. Gradio caches uploads locally. Mode 2 adds no sightings
and runs the existing still-image pipeline only when requested.

When the code and this file disagree, follow the code and correct this file (`CLAUDE.md` rule 5.13).

## Data flow

`python -m findsee.mode1 --voice` enables real microphone input and spoken audio
in the existing Mode 1 tab. The backend reuses Part A's sighting store and preserves the Mode 2 handoff.
Whisper inference and speech synthesis run locally. Vision-based wording is optional and uses a marked
crop sent to local Ollama with cloud disabled. Without it, the answer comes from sighting metadata.

The local browser camera preview passes single frames to the detector, returning numbered boxes and a legend
without writing a snapshot or updating the index. A scheduled camera serves its most recent annotated capture.
Only the scheduled capture or an explicit save creates a sighting. See [device selection](ENVIRONMENT.md#optional-cuda).

Both voice inputs transcribe locally on completion. The user can edit the words before submitting.
Mode 1 displays a short summary and the recorded description. Only the summary is synthesized for a hit.
Magnifier voice commands speak only fixed operation confirmations and prompts. They cannot initiate OCR playback.
In the local voice UI, a trusted OCR tap with automatic playback enabled authorizes one reading of the
visible result when it succeeds. Leaving the tab, replacing the source or disabling playback cancels it.
The separate speaker still works with autoplay off. The browser uses only an installed Mandarin voice,
speaks the medication disclaimer first and sends no OCR text or audio to a speech server.
Both tabs scroll the document. A read-only route serves the two packaged Taipei Sans TC web fonts
and their license, without adding binary assets to the Gradio configuration.
Selecting the magnifier prepares the pinned reader if all five local models exist. No image is processed by
that event. The first explicit OCR request can still initialize a reader if preparation was skipped.
The same presets and adjustments are mounted once for inline and floating views.
Mode 2 accepts a photo or the Mode 1 sighting crop. The lightweight demo uses built-in examples.

```
Mode 1 (find)                                                   Mode 2 (see)
camera ──► capture (A) ──► detect (A) ──► MemoryStore (A)       camera / photo ──► enhance(image, preset) (C)
                                              │                                         │
mic ──► asr (B) ──► intent (B) ──► last_seen(item) (A)                                  ▼
                                              │                                   display (D)
                                              ▼                                         ▲
                              describe_location (B, VLM, one call)                      │
                                              │                 "放大看" handoff (D): crop of the sighting box
                                              ▼                                         │
                                 tts (B) ──► speaker; boxed photo ──► app (D) ─────────┘
```

## Package layout

```
src/findsee/
  __init__.py
  config.py            # repository-relative paths, item labels and aliases, defaults, and data directory lookup
  types.py             # shared frozen records and Mode 2 Preset
  mode1/               # Part A
    __init__.py        # public Mode 1 exports
    __main__.py        # python -m findsee.mode1 (local viewer; optional --camera / --interval-seconds)
    backend.py         # LocalBackend: photo/video indexing, history browsing, text queries
    capture.py         # take_snapshot(), save_web_frame(), read_snapshot()
    detect.py          # Detector.detect() (YOLO-World; CLIP rescue, fused ranking, synonym prompts)
    memory.py          # MemoryStore (SQLite WAL, JPEG retention and orphan pruning)
    personal.py        # PersonalItems: local close-up registration and ORB/color matching
    personal_ui.py     # "我的物品" Gradio panel
    scene.py           # index_demo_scene() for "載入示範場景"
    ui.py              # Mode 1 local photo/video/history Gradio panel
    weights.py         # SHA-256 verified Mode 1 weight list and download helper
  voice/               # Part B (opt-in: python -m findsee.mode1 --voice)
    __init__.py        # package marker
    asr.py             # transcribe()
    backend.py         # VoiceBackend (LocalBackend subclass with ASR, TTS, optional local VLM)
    describe.py        # describe_location(), check_vision_model() (metadata + optional local Ollama)
    intent.py          # parse_query()
    tts.py             # speak()
  mode2/               # Part C
    __init__.py        # public enhancement, region-of-interest, preset, and medication disclaimer exports
    __main__.py        # python -m findsee.mode2
    cli.py             # photo enhancement and live camera commands
    live.py            # live camera view, size fitting, FPS measurements, and preset controls
    pipeline.py        # enhance()
    presets.py         # PRESETS, get_preset(), and make_custom() (Preset is in types.py)
    roi.py             # crop and enhance a Mode 1 detection box for the Mode 2 handoff
    safety.py          # medication disclaimer and OCR output formatting
  app/                 # Part D
    __init__.py        # public controller, result records, and Gradio app builder exports
    __main__.py        # python -m findsee.app
    controller.py      # offline demo backend, boxed answers, ROI handoff, enhancement, and OCR formatting
    main.py            # Gradio 6.32.0 UI builder and command-line launcher
    assets/            # packaged local CSS, HTML, recording, playback and controls
    camera.py          # loopback-only detection preview and scheduled monitor
    video.py           # still-frame extraction from a short uploaded video (Mode 2)
    viewer.js          # browser zoom/pan controls for the enhanced image
eval/                  # Part D (harness) + each part's evaluation script
  __init__.py          # evaluation package
  bench_mode2_camera.py # webcam throughput and optional records
  bench_mode2_fps.py    # synthetic-image enhancement throughput and optional records
  binary_probe.py      # paper and stroke deficits before adaptive thresholding
  dev_pilot.py         # roster and CER audit, variance estimates, and dev allocation
  eval_mode2_ocr.py     # three-arm CER evaluation, denoiser comparison, and session summaries
  legibility.py        # counterbalanced reader charts, schedules, score summaries, and paired audit
  manifest.py          # session splits, consent and hash validation, and manifest writing
  mode1_ap.py          # Mode 1 pooled/macro AP50 on E0 fixtures
  mode2_diagnostics.py # crop coverage, blue saturation, and binary speckle summaries
  mode2_visuals.py     # synthetic cards and comparison grids
  ocr.py               # PaddleOCR adapter, character error rate, and edit counts
  records.py           # result record writer (work/results/)
  simulate.py          # cataract / AMD simulation filters (versioned parameters)
  eval_mode1_detect.py # Mode 1 per-item detection recall/precision at IoU 0.5 (B-01); --verify clip
  eval_mode1_lastseen.py # Mode 1 last-seen accuracy on a scripted capture/question sequence (demo script)
  eval_voice.py        # Part B dev-split CER, intent/location accuracy and WAV-ready stage timing
tests/                 # pytest; fixtures are small, consented, committed images/audio under tests/fixtures/
```

## Shared types (`src/findsee/types.py`)

The records are frozen. Construction of the five Mode 1 and voice records raises `ValueError` for invalid fields.

| Type | Fields | Notes |
|---|---|---|
| `Snapshot` | `path: Path`, `taken_at: datetime`, `location: str`, `camera_id: str` | Timezone-aware timestamp and nonblank location and camera ID. Captured snapshots belong under git-ignored `data/runtime/snapshots/`. |
| `Detection` | `label: str`, `score: float`, `box: tuple[int, int, int, int]` | Nonblank label and finite score in [0, 1]. The half-open pixel box `(x1, y1, x2, y2)` has integer coordinates and positive width and height. |
| `Sighting` | `snapshot: Snapshot`, `detection: Detection` | Pairs a typed snapshot and detection. |
| `Transcript` | `text: str`, `language: str = "zh"`, `audio_seconds: float = 0.0`, `asr_seconds: float = 0.0` | Empty text represents silence. Language must be nonblank and durations finite and nonnegative. |
| `Query` | `item: str \| None`, `raw_text: str` | A matched item is nonblank. An unmatched query has `item=None` and retains the original text. |
| `Preset` | `name: str`, `zoom: float`, `denoise: str`, `clahe_clip: float`, `clahe_tile: int`, `sharpen_amount: float`, `display: str` ("binary_dark" \| "color_precomp" \| "plain"), `blue_gain: float` | class in `types.py` (validated, frozen); the named presets in `src/findsee/mode2/presets.py` |

## Shared configuration (`src/findsee/config.py`)

- `REPO_ROOT` anchors the default data, models, and cache paths. The data paths cover `raw/`, `runtime/`,
  `runtime/snapshots/`, `manifests/`, and `presets.json`. Importing the module creates no directories or files.
- `TARGET_ITEMS` holds the seven canonical labels from the work split. `ITEM_SYNONYMS` is a read-only mapping
  from canonical labels, Traditional Chinese synonyms, and lowercase English aliases to those labels.
- Defaults are 24 hours of snapshot retention, a 300-second snapshot cadence, and a detection score threshold of 0.30.
- `ENV_VAR_NAMES` lists configuration names. `get_data_dir()` reads only `FINDSEE_DATA_DIR` at call time,
  trims whitespace, and returns its path when set or the repository's `data/` path otherwise; derived path helpers
  (`get_raw_data_dir()`, `get_runtime_data_dir()`, `get_snapshots_dir()`, `get_manifests_dir()`, `get_private_data_dir()`,
  `get_presets_file()`) and `ensure_safe_derived_output()` all resolve from `get_data_dir()`. See [data policy](DATA_POLICY.md).

## Function contracts

| Part | Function | Input → output | Rules |
|---|---|---|---|
| A | `take_snapshot(camera_id, location) -> Snapshot` | camera → saved JPEG | never overwrites; filename `<UTC stamp>_<camera>.jpg` |
| A | `Detector(items).detect(image, *, score_threshold=None, detailed=False) -> list[Detection]` | BGR `uint8` HxWx3 → detections with `score >= score_threshold` | the item list is text (open-vocabulary); `None` uses `config.DEFAULT_DETECTION_SCORE_THRESHOLD` (0.30); other values must be finite in (0, 1] (`ValueError`); the evaluation passes a lower floor once and filters per threshold; `detailed=True` (**精細偵測並儲存**) uses a finer input grid for small items |
| A | `MemoryStore.record(snapshot, detections)`; `.last_seen(item) -> Sighting \| None`; `.prune(older_than)` | | newest sighting wins; retention per `DATA_POLICY.md` |
| A | `MemoryStore.uploads() -> list[Upload]`; `.delete(names) -> int`; `LocalBackend.uploaded_captures()`; `.delete_uploads(names=None) -> int`; `.upload_previews(names) -> list[(RGB uint8, caption)]` (at most 12, side <= 480 px) | manual captures only (`camera == "web"`: photo, webcam, video frames, demo scene) | hidden at once (`pending_delete`), file and row removed now or by the next prune if locked; fixed-camera captures only expire |
| A | `LocalBackend.index_photo(frame, location, *, detailed=False)`; `.index_video(path, location) -> VideoIndexResult` | uploaded photo or short video | video: 1 frame/s, first 60 s, frames scaled to 1280 px, best frame per item stored; optional `Detector(..., verifier=ClipVerifier(items))` relabels at CLIP p >= 0.9 (off by default) |
| B | `transcribe(audio_path, language="zh", *, model_dir=DEFAULT_MODEL) -> Transcript` | local recording → text and timing | local CTranslate2 Whisper weights (`local_files_only=True`), CPU int8; only `language="zh"` |
| B | `parse_query(text) -> Query` | text → item | Uses shared aliases with Simplified Chinese ASR variants. Multiple different items yield `None`. |
| B | `describe_location(sighting, *, model=None) -> str` | sighting metadata and optional marked crop → short zh-TW answer | at most one local Ollama inference per matched question |
| B | `speak(text, out_path) -> Path` | text → WAV file | slower Windows zh-TW voice, with eSpeak NG Mandarin as the offline fallback |
| C | `enhance(image, preset) -> image` | BGR `uint8` HxWx3 (H, W >= 8) → BGR `uint8` of the input shape; `preset` is a `Preset` or a name | pure function, no I/O; deterministic for a given input and preset; bad image `ValueError`, unknown name `KeyError` |
| C | `crop_box(image, box)`; `enhance_roi(image, box, preset)` | BGR `uint8` frame + detection box → BGR `uint8` crop or enhanced crop, with its source bounds | box coordinates are half-open `(x1, y1, x2, y2)`. Cropping pads and clamps the bounds. Enhancement accepts optional zoom and output size overrides. |
| D | `AppController.ask_mode1(question_text="", *, audio_path=None) -> Mode1Answer` | typed question or audio fallback → parsed query and answer | A found item includes its sighting, boxed image, and a separate source BGR image. Unmatched or unseen items produce a text fallback. |
| D | `AppController.handoff_to_mode2(answer, preset_name="cataract", ...) -> HandoffResult` | Mode 1 answer → sighting, clamped box, crop, enhanced image, preset, and disclaimer | Crops the original BGR source. Default padding is 0.15 and default ROI zoom override is 1.0. A missing sighting or source image raises `ValueError`. |
| D | `AppController.enhance_mode2(image_bgr, preset_name="cataract", ..., run_ocr=False) -> Mode2Result` | BGR photo → enhanced BGR image, preset, optional OCR text, and disclaimer | OCR runs lazily on the **raw center crop matching `preset.zoom`** (upscaled only if below `MIN_SIDE`) through an injected callable or `eval.ocr.read_text` (never enhanced/binarized pixels). Each OCR read-out goes through `format_ocr_output`. |
| D | `app.main.build_app(controller=None) -> gr.Blocks` | controller or default demo controller → Gradio app | Builds both tabs without launching. BGR processing and RGB display meet at callback boundaries. Interactive source uploads/edits/clears clear stale enhanced previews and OCR boxes without resetting Mode 1 handoff; `mode1_audio` is hidden when stubbed or when the backend has no audio support; `GRADIO_CACHE` targets `data/runtime/`. |
| D | `app.main.main(argv=None, *, controller=None) -> int` | command-line options → exit status | Defaults to `127.0.0.1:7860`. Accepts ports 1–65535. Refuses `--share` unless backed by a stub demo, scopes `GRADIO_TEMP_DIR` under `data/runtime/` with exit cleanup, and `--no-launch` builds without starting HTTP. |

The Gradio app shows a boxed Mode 1 sighting (local Mode 1 backend by default; `--mode1 demo` uses the offline
examples). The "放大看" action switches to Mode 2 with the original sighting crop and its enhanced version. Mode 2
can also load the sample drug bag, accept an uploaded image, or grab a frame from a short video. It exposes cataract
and AMD vision profiles with zoom (放大倍率), contrast (對比度), text sharpening (字體銳利化), display, denoise
(去除雜訊) and yellow compensation (減黃補償) controls. The medication disclaimer is visible in Mode 2 and
accompanies OCR text.

## Evaluation contracts

The [Mode 2 evaluation brief](MODE2_EVAL_BRIEF.md) freezes the primary AMD decision rules, dev and test session
allocation, counterbalanced reader plan, and audit fields before data collection. It follows the
[evaluation protocol](EVALUATION_PROTOCOL.md) and [data policy](DATA_POLICY.md).

- `eval/simulate.py` provides `simulate(image, condition, params_version) -> image`. Each record names the version
  from the parameter table.
- `eval/ocr.py` provides `read_text(image) -> str` with a fixed engine and language setting named in each record.
  `compute_cer_details(reference, hypothesis, *, ignore_whitespace=True, normalization=DEFAULT_CER_NORMALIZATION)` returns
  `cer`, `ref_len`, `edit_distance`, and `null_reason` (default `nfkc_no_whitespace`). An empty normalized reference gives a
  null CER and edit distance with reason `empty_normalized_reference`. `compute_cer(...)` returns the CER alone.
- `eval/eval_mode2_ocr.py` validates the entire manifest first via `eval/manifest.py` (`validate_manifest`, `utf-8-sig`,
  surplus-cell rejection, coded consent, neutral ASCII paths, zero EXIF), downscales oversized inputs cleanly to
  `--working-max-side 1280` (`INTER_AREA`), derives per-zoom `target_in_crop` when `target_box` is present, includes per-photo
  arm edit counts, session, crop coverage, and paired CER difference, and emits `session_summary` (`summarize_by_session`).
  On `--split dev` (and disallowed for `--split test` or `--tier E2`), `evaluate_sweep()` / `--sweep-json` runs multiple
  preset variants in one process with structural baseline reuse and in-memory pixel-SHA256 OCR memoization (leaving CER
  and audit outputs bit-identical while emitting zero-PII `"timing"` telemetry). `--split test` is gated to
  `--tier E2 --write-record` with registered presets only, a clean git commit (`get_git_revision` without `+dirty`),
  tracked clean `manifest_git_blob`, and `--supersedes` on re-runs. `--ground-truth-sidecar` resolves private `sha256:...`
  pointers for real medication bags. CLI preset overrides, `--sweep-json`, and `--denoisers` are restricted to E0/E1 (`dev`).
- `eval/bench_mode2_fps.py` and `eval/bench_mode2_camera.py` report Mode 2 synthetic CPU FPS (E0) and camera loop FPS (E1) across
  presets and denoisers, supporting opt-in `stage_breakdown=True` / `--stage-breakdown` (`False` by default) to attribute
  median/p90 latency and share across `validate_copy`, `crop`, `denoise`, `clahe`, `upscale`, `unsharp`, and `display` (plus
  camera `fit` and `draw_status`).
- `eval/dev_pilot.py` rejects `test`-split records and surplus CSV roster cells; it accepts E1 `dev` OCR metrics and an optional
  planned roster, reporting crop coverage, paired-win bounds, baseline/enhanced CER floors, session variance with LOSO
  sensitivity, and the first matching deterministic Row `1..7` action. It prints ASCII JSON and writes no files.
- `eval/binary_probe.py` measures Gaussian local mean minus pixel intensity on the enhanced grayscale plane before
  display. It reports threshold crossings and any separating cutoff range for marked paper and stroke boxes. Its
  CLI sweeps denoising, sharpening, and block sizes on an image or synthetic card and prints ASCII JSON without
  writing files.
- `eval/mode2_diagnostics.py` prints ASCII JSON with center-crop bounds, retained area, and luminance statistics.
  It adds blue-channel saturation metrics for color pre-compensation or connected-component counts for binary dark
  output. It accepts a file or a synthetic card and writes no files.
- `eval/legibility.py generate` writes four simulated form and arm combinations plus `answer_key.json` exclusively (`FileExistsError`
  on existing files). `audit_legibility_scores(entries, *, answer_keys=None)` enforces coded `^R[0-9]{2}$` reader IDs,
  unique `(reader_id, condition)` pairs, fixed `VALID_MISSING_REASONS`, numeric-only `ALLOWED_DISPLAY_SETUP_KEYS`,
  optional `--answer-key` verification, and separate `read`/`unreadable`/`missing` tracking. `score --tier E2 --write-record`
  requires a clean committed git tree (`git_commit` without `+dirty`).
- `eval/records.py` provides exclusive-create `write_record(dict) -> Path` (`"x"`, refusing `unknown`/`+dirty` at `E2`) plus
  `get_git_revision()` and `get_git_blob_sha()`. Records under `work/results/` are immutable.

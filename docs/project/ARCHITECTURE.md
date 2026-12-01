# Architecture and interfaces

**Status.** The Mode 2 pipeline, live camera view, demo CLI, camera benchmark, and evaluation tools are implemented.
This document records the implemented and planned interfaces between the four parts of
[`WORK_SPLIT.md`](WORK_SPLIT.md). Verify a path or symbol in the source before relying on it.
When the code and this file disagree, follow the code and correct this file (`CLAUDE.md` rule 5.13).

## Data flow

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
  config.py            # paths (data/, models/, .cache/), item list, presets file; reads env var NAMES only
  types.py             # the dataclasses below (shared by every part)
  mode1/               # Part A
    capture.py         # take_snapshot()
    detect.py          # Detector.detect()
    memory.py          # MemoryStore
  voice/               # Part B
    asr.py             # transcribe()
    intent.py          # parse_query()
    describe.py        # describe_location()  (VLM)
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
    main.py            # Gradio / Streamlit entry point
eval/                  # Part D (harness) + each part's evaluation script
  __init__.py          # evaluation package
  bench_mode2_camera.py # webcam throughput and optional records
  bench_mode2_fps.py    # synthetic-image enhancement throughput and optional records
  binary_probe.py      # paper and stroke deficits before adaptive thresholding
  dev_pilot.py         # roster and CER audit, variance estimates, and dev allocation
  eval_mode2_ocr.py     # three-arm CER evaluation, denoiser comparison, and session summaries
  legibility.py        # counterbalanced reader charts, schedules, score summaries, and paired audit
  manifest.py          # session splits, consent and hash validation, and manifest writing
  mode2_diagnostics.py # crop coverage, blue saturation, and binary speckle summaries
  mode2_visuals.py     # synthetic cards and comparison grids
  ocr.py               # PaddleOCR adapter, character error rate, and edit counts
  records.py           # result record writer (work/results/)
  simulate.py          # cataract / AMD simulation filters (versioned parameters)
  eval_mode1_detect.py, eval_voice.py  # planned Mode 1 and voice evaluation scripts
tests/                 # pytest; fixtures are small, consented, committed images/audio under tests/fixtures/
```

## Shared types (`src/findsee/types.py`)

| Type | Fields | Notes |
|---|---|---|
| `Snapshot` | `path: Path`, `taken_at: datetime` (UTC), `location: str` (e.g. "客廳"), `camera_id: str` | image file under `data/runtime/snapshots/` (git-ignored) |
| `Detection` | `label: str`, `score: float` (0-1), `box: tuple[int, int, int, int]` (x1, y1, x2, y2, pixels) | label from the item list in `config.py` |
| `Sighting` | `snapshot: Snapshot`, `detection: Detection` | what `last_seen` returns |
| `Transcript` | `text: str`, `language: str` ("zh"), `audio_seconds: float`, `asr_seconds: float` | |
| `Query` | `item: str \| None`, `raw_text: str` | `item` is None when no known item was named |
| `Preset` | `name: str`, `zoom: float`, `denoise: str`, `clahe_clip: float`, `clahe_tile: int`, `sharpen_amount: float`, `display: str` ("binary_dark" \| "color_precomp" \| "plain"), `blue_gain: float` | class in `types.py` (validated, frozen); the named presets in `src/findsee/mode2/presets.py` |

## Function contracts

| Part | Function | Input → output | Rules |
|---|---|---|---|
| A | `take_snapshot(camera_id, location) -> Snapshot` | camera → saved JPEG | never overwrites; filename `<UTC stamp>_<camera>.jpg` |
| A | `Detector(items).detect(image) -> list[Detection]` | BGR `uint8` HxWx3 → detections | the item list is text (open-vocabulary); score threshold in `config.py` |
| A | `MemoryStore.record(snapshot, detections)`; `.last_seen(item) -> Sighting \| None`; `.prune(older_than)` | | newest sighting wins; retention per `DATA_POLICY.md` |
| B | `transcribe(audio_path, language="zh") -> Transcript` | 16 kHz mono WAV → text | model name and size recorded with every result |
| B | `parse_query(text) -> Query` | text → item | synonyms table in `voice/intent.py` |
| B | `describe_location(sighting) -> str` | one image + one box → short zh-TW sentence | one VLM call per question; only the crop/annotated image is sent (review H4) |
| B | `speak(text, out_path) -> Path` | text → audio file | zh-TW voice; rate slower than default |
| C | `enhance(image, preset) -> image` | BGR `uint8` HxWx3 (H, W >= 8) → BGR `uint8` of the input shape; `preset` is a `Preset` or a name | pure function, no I/O; deterministic for a given input and preset; bad image `ValueError`, unknown name `KeyError` |
| C | `crop_box(image, box)`; `enhance_roi(image, box, preset)` | BGR `uint8` frame + detection box → BGR `uint8` crop or enhanced crop, with its source bounds | box coordinates are half-open `(x1, y1, x2, y2)`. Cropping pads and clamps the bounds. Enhancement accepts optional zoom and output size overrides. |
| D | `app.main` | wires the above; Mode 1 → Mode 2 handoff passes `sighting` crop + the user's preset | |

## Evaluation contracts

The [Mode 2 evaluation brief](MODE2_EVAL_BRIEF.md) freezes the primary AMD decision rules, dev and test session
allocation, counterbalanced reader plan, and audit fields before data collection. It follows the
[evaluation protocol](EVALUATION_PROTOCOL.md) and [data policy](DATA_POLICY.md).

- `eval/simulate.py` provides `simulate(image, condition, params_version) -> image`. Each record names the version
  from the parameter table.
- `eval/ocr.py` provides `read_text(image) -> str` with a fixed engine and language setting named in each record.
  `compute_cer_details(reference, hypothesis, *, ignore_whitespace=True)` returns `cer`, `ref_len`, `edit_distance`,
  and `null_reason`. An empty normalized reference gives a null CER and edit distance with reason
  `empty_normalized_reference`. `compute_cer(...)` returns the CER alone.
- `eval/eval_mode2_ocr.py` includes per-photo arm edit counts, session, crop coverage, and paired CER difference.
  Each preset result includes `session_summary` from `summarize_by_session(items)`. It averages defined differences
  within each size band, weights all three bands equally for complete sessions, and leaves the session mean and win
  status null if any band has no defined pair. Persisted dataset metadata includes `session_count`. The CLI accepts
  `--zoom`, `--clahe-clip`, `--sharpen`, `--display`, `--denoise`, and `--blue-gain` for preset overrides.
  `--denoisers` compares denoisers at fixed settings and is mutually exclusive with `--denoise`.
- `eval/dev_pilot.py` accepts OCR per-photo metrics and an optional planned roster, joined by file. It reports crop
  coverage and paired-win bounds, baseline and enhanced CER floors, and session variance with leave-one-session-out
  sensitivity. `evaluate_dev_pilot` returns the first matching dev allocation action from the ordered pilot rules.
  The CLI can select an OCR variant and filter the roster by split. It prints ASCII JSON and writes no files.
- `eval/binary_probe.py` measures Gaussian local mean minus pixel intensity on the enhanced grayscale plane before
  display. It reports threshold crossings and any separating cutoff range for marked paper and stroke boxes. Its
  CLI sweeps denoising, sharpening, and block sizes on an image or synthetic card and prints ASCII JSON without
  writing files.
- `eval/mode2_diagnostics.py` prints ASCII JSON with center-crop bounds, retained area, and luminance statistics.
  It adds blue-channel saturation metrics for color pre-compensation or connected-component counts for binary dark
  output. It accepts a file or a synthetic card and writes no files.
- `eval/legibility.py generate` writes four simulated form and arm combinations. `answer_key.json` contains the
  sheet hashes and the `sim_first` and `enhanced_first` schedules. `audit_legibility_scores(entries)` retains
  deidentified pair records with form, order, crop coverage, chart hashes, and display setup. It distinguishes read,
  unreadable, and missing charts and reports completed-pair wins by condition and presentation order. The `score`
  command publishes this audit alongside the legacy score summary and includes it in opted-in records.
- `eval/records.py` provides `write_record(dict) -> Path`. Records under `work/results/` are immutable.

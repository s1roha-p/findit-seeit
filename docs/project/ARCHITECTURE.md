# Architecture and interfaces

**Status.** The Mode 2 pipeline, live camera view, and evaluation tools are implemented. The layout marks the
additional Round 4 interfaces scheduled for integration. This document records the implemented and planned interfaces
between the four parts of [`WORK_SPLIT.md`](WORK_SPLIT.md). Verify a path or symbol in the source before relying on it.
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
    __init__.py        # public enhancement, preset, and medication disclaimer exports
    __main__.py        # python -m findsee.mode2 (Round 4 interface)
    cli.py             # photo enhancement and live camera commands (Round 4 interface)
    live.py            # live camera view, size fitting, FPS measurements, and preset controls
    pipeline.py        # enhance()
    presets.py         # PRESETS, get_preset(), and make_custom() (Preset is in types.py)
    safety.py          # medication disclaimer and OCR output formatting
  app/                 # Part D
    main.py            # Gradio / Streamlit entry point
eval/                  # Part D (harness) + each part's evaluation script
  __init__.py          # evaluation package
  bench_mode2_camera.py # webcam throughput and optional records (Round 4 interface)
  bench_mode2_fps.py    # synthetic-image enhancement throughput and optional records
  eval_mode2_ocr.py     # manifest-based three-arm CER evaluation and denoiser comparison
  legibility.py        # paired reader charts, schedules, and score summaries (Round 4 interface)
  manifest.py          # session splits, consent and hash validation, and manifest writing
  mode2_visuals.py     # synthetic cards and comparison grids
  ocr.py               # PaddleOCR adapter and character error rate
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
| D | `app.main` | wires the above; Mode 1 → Mode 2 handoff passes `sighting` crop + the user's preset | |

## Evaluation contracts

- `eval/simulate.py`: `simulate(image, condition, params_version) -> image`; parameters live in a versioned table in the
  same file; a record names the version.
- `eval/ocr.py`: `read_text(image) -> str` with one fixed engine and language setting, named in each record.
- `eval/records.py`: `write_record(dict) -> Path` under `work/results/`, refusing to overwrite (records are immutable).

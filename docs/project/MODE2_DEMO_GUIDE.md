# Mode 2 Demo & Evaluation Runbook (Part C + `eval/`)

Quick-reference guide for running Mode 2 (`findsee.mode2`), the `"放大看"` sighting-box handoff, and the Mode 2 evaluation/diagnostics scripts on the repo checkout.

---

## 1. Environment & Import Setup

All runs MUST use the project environment (`conda findsee` or `.venv`), never system Python.
Because `findsee` is configured for pytest via `pyproject.toml` (`pythonpath = ["src", "."]`) rather than an editable install, direct `python -m findsee.mode2` invocations need `src` on `PYTHONPATH`:

```powershell
# PowerShell (once per shell)
$env:PYTHONPATH = "src;."
```

Standalone scripts under `eval/` (`python eval/<script>.py ...`) bootstrap `src/` and the repo root automatically.

---

## 2. Live Camera Magnifier (`python -m findsee.mode2 live`)

Runs `open_camera -> fit_frame_size (720p cap) -> enhance -> draw_status -> cv2.imshow`. Camera frames stay strictly in memory (zero images or videos are ever written to disk).

```powershell
$env:PYTHONPATH = "src;."
conda run -n findsee --no-capture-output python -m findsee.mode2 live --preset cataract
```

Common options (`findsee.mode2.cli`):
- `--camera-index 0` (OpenCV camera index; no silent fallback to another index)
- `--width 1280 --height 720` (requested size; oversized captures are capped via `INTER_AREA` unless `--no-cap` is passed)
- `--preset cataract|amd` plus optional one-factor overrides: `--zoom`, `--clahe-clip`, `--sharpen`, `--display plain|binary_dark|color_precomp`, `--denoise none|median|bilateral|nlm`, `--blue-gain`

Interactive window hotkeys (`cv2.waitKey(1) & 0xFF`):
- `1`: switch to `cataract`
- `2`: switch to `amd`
- `0`: toggle raw unenhanced camera view (pressing `1` or `2` leaves raw mode)
- `q` or `Esc`: quit and log an in-memory per-mode FPS/latency summary

---

## 3. Still-Photo Enhancement & Medication-Safe OCR (`python -m findsee.mode2 photo`)

Enhances a still image file via `np.fromfile` / `cv2.imdecode` / `cv2.imencode` (safe on Unicode Windows paths) and optionally runs PP-OCR (`chinese_cht` by default) wrapped with the mandatory medication disclaimer from [`DATA_POLICY.md`](DATA_POLICY.md): `「僅供參考，以藥師說明為準」` (`findsee.mode2.MEDICATION_DISCLAIMER`).

```powershell
$env:PYTHONPATH = "src;."
conda run -n findsee --no-capture-output python -m findsee.mode2 photo `
  --input tests/fixtures/mode2_zh_synth/small_01.png `
  --output work/tmp/demo_out.png `
  --preset amd --denoise bilateral --ocr
```

Key Python safety exports (`findsee.mode2`):
- `MEDICATION_DISCLAIMER`: `"\u50c5\u4f9b\u53c3\u8003\uff0c\u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96"`
- `MEDICATION_DISCLAIMER_ASCII`: `"For reference only; follow pharmacist instructions."`
- `format_ocr_output(text, *, include_disclaimer=True, ascii_only=False)` (idempotent)

---

## 4. Mode 1 -> Mode 2 `"放大看"` Sighting-Box Handoff (`findsee.mode2.roi`)

For Part D `app.main` (`B-13`) handing a Mode 1 `Sighting` detection box `(x1, y1, x2, y2)` into Mode 2 enhancement without copying out-of-bounds bugs or double-cropping the already tight target:

```python
from findsee.mode2 import crop_box, enhance_roi

# Default preset zoom applies on top of the cropped box; pass zoom_override=1.0
# when the Mode 1 box is already tightly framed around the text/object.
enhanced_roi, clamped_box = enhance_roi(
    frame_bgr,
    sighting.detection.box,
    preset="cataract",
    pad_ratio=0.15,
    zoom_override=1.0,
    output_size=(640, 480),
)
```

Contracts (`src/findsee/mode2/roi.py`):
- `crop_box(image, box, *, pad_ratio=0.15, min_side=8)` validates integer half-open `(x1, y1, x2, y2)` intersecting `[0, W) x [0, H)`, clamps to frame bounds, adds symmetric `pad_ratio` padding, shifts off frame borders to guarantee at least `min_side`, and returns a new contiguous copy plus `(rx1, ry1, rx2, ry2)` without mutating `image`.
- `enhance_roi(...)` applies `enhance(crop, preset)` (with optional `zoom_override`) and optional resize (`INTER_CUBIC` when upscaling either axis, `INTER_AREA` otherwise).

---

## 5. Evaluation & Zero-PII Diagnostics CLI Cheatsheet

Note for PowerShell: **always quote comma-separated flag values** (e.g. `'raw,amd'`, `'none,median,bilateral'`) so PowerShell passes one string instead of splitting into an array.

### Dataset Manifest (`eval/manifest.py`, `B-12`)
```powershell
# Assign ~60/40 session-level splits once:
conda run -n findsee --no-capture-output python eval/manifest.py split-sessions --sessions 's1,s2,s3,s4,s5'

# Validate schema, consent, SHA-256 digests, and zero session leakage:
conda run -n findsee --no-capture-output python eval/manifest.py validate --manifest tests/fixtures/mode2_zh_synth/manifest.csv
```

### Three-Arm Simulated OCR & One-Factor Overrides (`eval/eval_mode2_ocr.py`, `B-09` / `B-11`)
```powershell
# Baseline denoiser sweep (stdout-only unless --write-record is passed):
conda run -n findsee --no-capture-output python eval/eval_mode2_ocr.py `
  --manifest tests/fixtures/mode2_zh_synth/manifest.csv --split dev --condition amd --denoisers 'median,bilateral,nlm' --tier E0

# Single-factor dev override example (cannot combine --denoise with --denoisers):
conda run -n findsee --no-capture-output python eval/eval_mode2_ocr.py `
  --manifest tests/fixtures/mode2_zh_synth/manifest.csv --split dev --condition amd --denoise bilateral --display plain --tier E0
```

### Human Legibility Charts & Audit (`eval/legibility.py`, `B-14`)
```powershell
# Generate all 4 counterbalanced Form A/B sheets + SHA-256 answer_key.json:
conda run -n findsee --no-capture-output python eval/legibility.py generate --condition amd --preset amd --out-dir work/tmp/charts_amd

# Score + audit reader entries (distinguishing read / unreadable / missing):
conda run -n findsee --no-capture-output python eval/legibility.py score --input reader_scores.json --tier E1
```

### Zero-PII Pipeline Diagnostics & Supplemental Probes (`eval/mode2_diagnostics.py`, `eval/binary_probe.py`)
```powershell
# Synthetic card sweep across denoisers (measures crop_box, luma, blue_clipping, binary_speckle; writes zero files):
conda run -n findsee --no-capture-output python eval/mode2_diagnostics.py --synthetic-card --preset amd --denoisers 'none,median,bilateral,nlm'

# Pre-marked blank-paper vs fine-stroke adaptive deficit probe (A-007 / T-5; writes zero files):
conda run -n findsee --no-capture-output python eval/binary_probe.py `
  --image tests/fixtures/mode2_zh_synth/small_01.png --preset amd `
  --denoisers 'median,bilateral' --sharpens '1.5,0.75' --blocks '21,31,45' `
  --paper-box '10,10,160,110' --stroke-box '470,250,490,270'
```

### Real `B-12` Dev Pilot Stop/Go Audit (`eval/dev_pilot.py`, `A-009`)
```powershell
# Compute baseline floors, target_in_crop missingness bounds, variance components, and ordered Row 1..7 decision (writes zero files):
conda run -n findsee --no-capture-output python eval/dev_pilot.py `
  --input path/to/ocr_dev_result.json --roster data/manifests/split.csv --split dev --variance-model heterogeneous
```

### Throughput Benchmarks (`eval/bench_mode2_fps.py`, `eval/bench_mode2_camera.py`, `B-10`)
```powershell
# E0 synthetic 720p CPU microbenchmark across denoisers (optional --write-record):
conda run -n findsee --no-capture-output python eval/bench_mode2_fps.py --preset both --denoisers 'none,median,bilateral' --frames 300 --warmup 30 --tier E0

# Real camera 0 capped-720p benchmark with optional --denoise override (frames stay in memory only):
conda run -n findsee --no-capture-output python eval/bench_mode2_camera.py --camera-index 0 --width 1280 --height 720 --frames 60 --warmup 10 --modes 'raw,amd' --denoise bilateral --tier E1
```

---

## 6. Interactive Part D App Shell (`python -m findsee.app`, `B-13`)

Runs the unified Gradio 6 web UI combining Mode 1 (by default local photo/short-video detection, **我的物品** registration and boxed sightings; pass `--mode1 demo` for the offline stub without weights) with the one-click `"放大看"` ROI handoff into Mode 2 (image upload or short-video frame grab, vision profile selector + sliders, and medication-safe PP-OCR output with `「僅供參考，以藥師說明為準」`).

```powershell
$env:PYTHONPATH = "src;."
# Build and launch locally on http://127.0.0.1:7860 (defaults to --mode1 local; downloads ~380 MB weights on first start):
conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860

# Offline weight-free headless smoke check (builds gr.Blocks without starting the HTTP server):
conda run -n findsee --no-capture-output python -m findsee.app --mode1 demo --no-launch
```

---

## 7. Protocol & Evidence Rules Before Collection

- Keep **E0** (synthetic/smoke), **E1** (real `dev` split, tuning allowed), and **E2** (sealed `test` split with frozen presets and `--write-record`) strictly separated per [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md).
- Keep all real `test` sessions sealed until dev preset choices are frozen by the user; primary confirmatory gates and audit requirements live in [`MODE2_EVAL_BRIEF.md`](MODE2_EVAL_BRIEF.md).
- Cover all personal fields on drug bags/slips before photographing (`DATA_POLICY.md`); never commit raw `data/raw/` files to git.

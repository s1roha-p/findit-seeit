# P-1 · Mode 2 Frame Budget and Code Optimization (720p Live & Single-Photo Path)

**Gemini Carbon RESEARCH ADVISOR (`gemini-4-carbon`) · 2026-12-03 UTC · Budget & Code Optimization · Parts C/D**  
*Source read at `58a7a5a` (`part-d/app-shell`); charter read at `0c2f2cf` (`main`). Scope `advisor/gemini/` kept by contract.*

## Actionable Summary

At capped `1280x720`, fast-filter `enhance()` (`median` / `bilateral`, `15.03-25.86 ms` median in saved E0/E1 records) already fits a single `31.4-32.0 fps` (`31.2-31.9 ms`) webcam period when cool (`20261129T234219Z`: `32.39 fps`, `p90 = 34.78 ms`), but spills across a camera frame slot under warm CPU or `bilateral` tail load (`20261129T184841Z`: `amd` `23.67 fps`; `20261129T234237Z`: `amd:bilateral` `p90 = 41.63 ms` before HighGUI). Internal stage shares inside `enhance()` are currently **unmeasured**, so per charter §5.6 MAIN must run `advisor/gemini/tmp/probe_p1_mode2_stage_budget.py` first (`A-001`) before landing code edits. Four **bit-identical** (`Identical`) removals of full-frame temporary copies, `float32` channel math, and boolean scatter (`C1`-`C4` + in-place owned `draw_status`) are derived to save `~3-7 ms/frame` at `720p` (`~35-85 ms` at `12 MP`, medium-high confidence, `A-002`), securing `>= 24 fps` p90 and `~30 fps` median headroom without touching preset outputs; meanwhile `cli.py --ocr` still reads `enhanced` instead of the raw center crop (`A-013` gap) and single-photo paths run uncapped at native camera resolution (`A-003`, `Decision: USER`).

---

## 1. End-to-End Budget, Saved Records, and Amdahl Ceiling

- **Machine & stack** `[Verified at docs/project/ENVIRONMENT.md:77]`: Windows 10 Home AMD64, 16 GB RAM, Intel Core i7-11370H (4C/8T, CPU-only), conda `findsee`, Python `3.11.18`, `numpy==2.3.5`, `opencv-contrib-python==4.10.0.84` (`cv2_num_threads=8`).
- **Target deadlines** `[Derived]`: `24 fps` -> `41.67 ms/frame`; `30 fps` -> `33.33 ms/frame` (`921,600` pixels = `2,764,800 B` = `2.637 MiB` per `1280x720x3` BGR `uint8` frame).
- **Saved measurements** `[Measured by MAIN]` (note pre-`A-003` commit errata in `work/results/README.md:14-22`):

| Record (`work/results/`) | Tier / Mode | Capture -> Process | Loop med / p90 (ms) | Loop fps | `enhance` med / p90 (ms) | `enhance` / Loop med |
|---|---|---|---:|---:|---:|---:|
| `20261129T165300Z_C_mode2-live-webcam` | E1 GUI (`amd` / `cataract` / `raw`) | `1920x1080` uncapped | `80.64/132.20` · `80.04/105.46` · `31.68/43.91` | `12.40` / `12.49` / `31.57` | `60.26` / `55.71` / `null` | `74.7%` / `69.6%` |
| `20261129T173429Z_C_mode2-fps-synthetic` | E0 CPU 300/30 (`amd` / `cat`) | `1280x720` synth | — | `41.17` / `47.84` | `24.29/31.08` · `20.90/26.28` | `100%` (CPU bench) |
| `20261129T184841Z_C_mode2-camera-bench` | E1 headless (`raw` / `cat` / `amd`) | `1920x1080 -> 1280x720` | `31.21/46.79` · `37.73/44.32` · `42.25/46.42` | `32.04` / `26.51` / `23.67` | `null` · `23.05/28.85` · `25.86/29.84` | — / `61.1%` / `61.2%` |
| `20261129T234000Z_C_mode2-fps-denoisers` | E0 CPU 300/30 (`none`/`med`/`bilat`) | `1280x720` synth | — | `amd`: `47.56`/`51.33`/`51.01`; `cat`: `79.44`/`66.54`/`64.48` | `amd`: `21.03`/`19.48`/`19.60`; `cat`: `12.59`/`15.03`/`15.51` | `100%` (CPU bench) |
| `20261129T234201Z_C_mode2-fps-denoisers` | E0 CPU 60/10 (`nlm`) | `1280x720` synth | — | `amd:nlm 1.54` / `cat:nlm 1.31` | `650.43/686.70` · `764.21/808.72` | `100%` (CPU bench) |
| `20261129T234219Z_...-median` | E1 headless (`raw` / `amd:median`) | `1920x1080 -> 1280x720` | `31.37/45.37` · `30.87/34.78` | `31.88` / `32.39` | `null` · `19.33/22.45` | `62.6%` |
| `20261129T234237Z_...-bilateral` | E1 headless (`raw` / `amd:bilateral`) | `1920x1080 -> 1280x720` | `31.85/44.30` · `32.46/41.63` | `31.40` / `30.81` | `null` · `20.67/25.28` | `63.7%` |
| `20261129T234342Z_...-nlm` | E1 headless (`raw` / `amd:nlm`) | `1920x1080 -> 1280x720` | `31.64/45.60` · `693.45/733.72` | `31.61` / `1.44` | `null` · `683.22/720.77` | `98.5%` |

- **Sensor-paced ceiling (Amdahl + queueing bound)** `[Derived, consistent with advisor/codex/reports/2026-11-30_T6_live-resampling-mtf-and-fps-tradeoff.md §3]`: Camera 0 delivers `1920x1080` frames at `T_cam ~= 31.2-31.9 ms` (`31.4-32.0 fps` median; `44.3-46.8 ms` raw p90 from MSMF/USB jitter). Because `capture.read()` blocks until the next hardware frame, `T_loop >= max(T_cam, T_cpu)` where `T_cpu = T_fit + T_enhance + T_status + T_gui`. Optimizing `enhance()` to `0 ms` **cannot** raise median live FPS above `~31.8 fps`; its real payoff is keeping `T_cpu` (`p90`) strictly below `T_cam (~31.5 ms)` so HighGUI (`cv2.imshow` + `cv2.waitKey(1)`, unmeasured at capped 720p, Codex `A-008`) does not push frames past a VSync/sensor boundary into `37.7-42.3 ms` (`23.7-26.5 fps`, `184841Z`).

---

## 2. Call Sequence, Stage Shares, and Per-Frame Memory/Copy Inventory

**Live loop (`src/findsee/mode2/live.py:540-595`) & `enhance()` (`src/findsee/mode2/pipeline.py:353-386`)** `[Verified at line]`:

| # | Stage (`file:line`) | Array work at `1280x720` (`cataract` `z=2` / `amd` `z=3`) | Peak new allocs / frame | Share of `enhance()` |
|---:|---|---|---:|---|
| L1 | `capture.read()` (`live.py:542`) | Driver buffer (`1920x1080x3`, `5.93 MiB`) + sensor wait | `5.93 MiB` | Outside `enhance()` (overlaps `T_cam`) |
| L2 | `fit_frame_size` (`live.py:549,263-265`) | `cv2.resize(..., INTER_AREA)` `1920x1080 -> 1280x720` | `2.64 MiB` | **Unknown** in isolation |
| S1 | Validate + defensive copy (`pipeline.py:354-360`) | `np.ascontiguousarray(image).copy()` (**copies full frame**; `2x` copy if strided!) | `2.64-5.27 MiB` | **Unknown** (wasted when `zoom > 1`) |
| S2 | `_crop_center` (`pipeline.py:141-153,363`) | Slice + `np.ascontiguousarray` copy (`640x360` = `0.66 MiB` / `427x240` = `0.29 MiB`) | `0.66` / `0.29 MiB` | **Unknown** |
| S3 | `_denoise` (`pipeline.py:156-184,365`) | `medianBlur(3)` / `bilateral(5,50,50)` / `fastNlMeans(7,21)` on crop | `0.66` / `0.29 MiB` (+ Lab in NLM) | `cat` med/bilat `~16-19%` (`+2.4-2.9 ms` `[Estimated from 234000Z]`); `nlm` **`98%`** (`~631-751 ms`); `amd` fast **Unknown** (`none` slower by `1.55 ms`!) |
| S4 | `_clahe_lab_l` (`pipeline.py:210-218,367`) | `BGR2LAB` + `cv2.split` (3 planes) + `createCLAHE` + `apply` + `cv2.merge` + `LAB2BGR` on crop | `~1.98` / `0.88 MiB` | **Unknown** |
| S5 | `_upscale_to` (`pipeline.py:233,369-370`) | `cv2.resize(..., INTER_CUBIC)` crop -> `1280x720x3` | `2.64 MiB` | **Unknown** |
| S6 | `_unsharp_mask` (`pipeline.py:250-252,372`) | `GaussianBlur(sigma=1.0)` + `addWeighted` on `1280x720x3` | `5.27 MiB` | **Unknown** |
| S7a | `_display_binary_dark` (`pipeline.py:284-300,377`) | `BGR2GRAY` + `adaptiveThreshold(block=31)` + `empty_like` + `mask == 255` bool (`0.88 MiB`) + 2D-on-3D tuple scatter | `~5.27 MiB` | **Suspected largest `amd` share (`>= 40%`, `>= 8.4 ms`)** `[Derived: amd:none 21.03 ms vs cat:none 12.59 ms despite 2.25x smaller crop]` |
| S7b | `_display_color_precomp` (`pipeline.py:317-325,380`) | `img.copy()` + `float32` cast + `* gain` + `np.rint` + `np.clip` + `uint8` cast on `921,600` blue pixels | **`~17.58 MiB`** (`4x 3.52 MiB` `f32` + copies) | **Unknown** (likely `~15-25%` of `cataract`) |
| L3 | `draw_status` (`live.py:181,571`) | `frame.copy()` (`2.64 MiB`) even though `shown` from `enhance()` is already private + `rectangle` + `putText` | `2.64 MiB` | **Unknown** |
| L4 | `cv2.imshow` + `cv2.waitKey(1)` (`live.py:575,594`) | Win32 GDI blit + message/timer sleep (`1..15.6 ms` depending on Windows timer period) | OS surface | **Unknown at capped 720p** (`A-008`) |

**Single-photo, ROI, and App boundary waste** `[Verified at line]`:
1. **`rgb_to_bgr` / `bgr_to_rgb` double-copy** (`src/findsee/app/controller.py:115,133`, `roi.py:298`, `pipeline.py:360`): `np.ascontiguousarray(image[..., ::-1]).copy()` copies **twice** because `image[..., ::-1]` has negative channel stride (`ascontiguousarray` allocates a fresh C-contiguous array, then `.copy()` copies it again).
2. **Double ROI crop on handoff** (`controller.py:796-809` -> `roi.py:348`): `handoff_to_mode2` calls `crop_box` and then `enhance_roi`, which calls `crop_box` a second time on identical inputs.
3. **Uncapped native-resolution single photos** (`controller.py:871`, `src/findsee/mode2/cli.py:201`): Unlike `eval/eval_mode2_ocr.py:582` (`working_max_side=1280`, Mythos `A-010`) and `live.py:549`, uploading a `4000x3000` (`12 MP`, `34.33 MiB` BGR, **`13.02x` 720p pixels**) phone photo runs full-size `enhance()` (`~228 MiB` transient `float32` traffic in `color_precomp`; `ADAPTIVE_BLOCK_SIZE=31` shrinks `3.1x` relative to glyph height!).
4. **Correctness/consistency defect (`Charter §1`)** `[Verified at src/findsee/mode2/cli.py:224-228]`: `enhance_image_file(..., ocr_lang=...)` passes `enhanced` (`1280x720` or `12 MP` binarized/sharpened) to `read_text`, missing Round 11 `A-013` (`controller.py:876-890`, which passes raw `_crop_center(image_bgr, preset.zoom)` because `amd` enhanced OCR had `0.668` median CER vs `0.000` raw in `20261129T174846Z` AND `zoom^2 = 4x-9x` fewer pixels).

---

## 3. Benchmark Recording Additions (`A-001`)

Before optimizing `pipeline.py` (Charter §5.6), add an **opt-in `--stage-breakdown` flag** (default `False`, keeping existing schemas and 1,145 tests unchanged) to:
- `eval/bench_mode2_fps.py`: record per-preset `stage_median_ms`, `stage_p90_ms`, and `stage_share` for `validate_copy`, `crop`, `denoise`, `clahe`, `upscale`, `unsharp`, `display`.
- `eval/bench_mode2_camera.py`: add 2 timestamps per frame when `--stage-breakdown` is set to separate `read_ms` (sensor wait + decode), `fit_ms` (`fit_frame_size`), `enhance_ms`, and `overlay_ms` (`draw_status`), and pair with one counterbalanced capped GUI `run_live` log (`A-008`) to isolate HighGUI `imshow + waitKey(1)`.
- **First probe to run now**: `conda run -n findsee --no-capture-output python advisor/gemini/tmp/probe_p1_mode2_stage_budget.py` (`warmup=30, frames=300` at `720p`, `warmup=3, frames=15` at `12 MP`).

---

## 4. Optimization Proposals (Gated on `probe_p1` Stage Shares)

Apply each `Identical` proposal **one at a time** only if `probe_p1_mode2_stage_budget.py` measures its stage share `>= 10%` (`delta_median_ms >= 1.5 ms` at `720p` or `>= 10.0 ms` at `12 MP`):

| ID | Target (`file:line`) | Change | Equivalence Class & Pinning Test First | Predicted Gain (`[Derived]` cost-model simulation) | Change Cost |
|---|---|---|---|---|---|
| **C2** | `_display_binary_dark` (`pipeline.py:296-300`) | Replace `empty_like` + `mask == 255` + `out[mask == 255] = (0,255,255)` with `cv2.merge((np.zeros_like(mask), mask, mask))` (`mask` is strictly `{0, 255}` `uint8`). | **`Identical`**. Test `np.array_equal` on `8x8`, `427x241`, `1280x720` seeded noisy frames before editing. | `~2.0-5.5 ms/frame` at `720p` (`~25-70 ms` at `12 MP`); bounded by S7a share (`<= ~45%` of `amd`). | 4 lines in `pipeline.py`, 1 test; zero readability loss. |
| **C3** | `_display_color_precomp` (`pipeline.py:317-325`) | Build a `(1, 256, 3)` `uint8` BGR LUT (`blue` computed on `np.arange(256, dtype=np.float32)` via exact `rint`+`clip`; G/R identity) and call `cv2.LUT(img, lut_bgr)`. Eliminates `17.6 MiB/frame` `float32` temporaries + `img.copy()`. | **`Identical`**. Exhaustive 256-value `uint8` ramp test across `blue_gain in {1.0, 1.3, 2.5, 255.0, 1e40}` first. | `~1.5-3.5 ms/frame` at `720p` (`~20-45 ms` at `12 MP`); bounded by S7b share (`<= ~25%` of `cataract`). | 10 lines in `pipeline.py`, 1 test; clearer than per-pixel `float32` casts. |
| **C1** | `enhance` + `_crop_center` (`pipeline.py:141-153,360-363`) + `rgb_to_bgr`/`crop_box` (`controller.py:115,133`, `roi.py:298`) | Slice crop window on `image` *before* copying (`np.array(view, dtype=np.uint8, copy=True, order="C")`), avoiding full-frame copy discarded at `zoom > 1` and eliminating double-copies on strided `::-1` views. | **`Identical`** + `not np.shares_memory(out, image)`. Test contiguous & strided `[:, :, ::-1]` views at `zoom in {1.0, 2.0, 3.0}`. | `~0.6-1.8 ms/frame` at `720p` (`~1.2-3.0 ms` strided); **`~15-35 ms`** on `12 MP` photos. | ~14 lines across `pipeline.py`, `roi.py`, `controller.py`; 2 aliasing/parity tests. |
| **L3-opt** | `run_live` (`live.py:571`) | Add private `_draw_status_inplace(shown, ...)` used in `run_live` when `shown` is freshly allocated by `enhance()` (keep public `draw_status` copying per contract). | **`Identical`** displayed pixels & public `draw_status` contract. | `~0.4-1.0 ms/frame` at `720p` (saves `2.64 MiB` copy). | ~12 lines in `live.py`, 1 test; apply only if GUI p90 misses `33.3 ms`. |
| **P-photo** | `AppController.enhance_mode2` (`controller.py:871`) & `cli.py:201,224-228` | (a) Align `cli.py --ocr` with `A-013` (raw `_crop_center` to `read_text`); (b) optional/default `max_long_side=1280` (`INTER_AREA`) matching `eval_mode2_ocr.py` (`A-010`). | **`Changes the output` -> `Decision: USER`** (alters `cli.py` OCR output and high-MP still output shape/scale; invalidates zero existing E0/E1 `work/results/` records). | On `12 MP` photos: cuts `enhance()` + Gradio PNG encode by **`~10-13x`** (`~250-500 ms -> ~20-35 ms`) and `cli --ocr` pixels by `4x-9x`. | ~20 lines + CLI/controller tests; requires user sign-off (`A-003`). |

---

## 5. Not Worth Doing Before Demo

1. **Early grayscale before `INTER_CUBIC` + `_unsharp_mask` in `binary_dark` (`C5` in `probe_p1`)**: Would cut upscale/unsharp channels `3 -> 1`, saving `~2-4 ms`, **but is NOT bit-identical** (`BGR2GRAY` rounding and per-channel `[0, 255]` clipping before vs after cubic/unsharp shift `d = M - y` by `1-3` levels right across `ADAPTIVE_C = 10`, flipping boundary stroke/speckle pixels -> `Changes the output`, `Decision: USER`, would require re-running `B-09`/`A-007`). Unnecessary if `C1-C3` hold `30 fps`.
2. **`_clahe_lab_l` `extractChannel`/`insertChannel` (`C4`) & caching `cv2.createCLAHE` (`pipeline.py:212-218`)**: `amd` crop is only `427x240` (`102,480` px); saving two `100 KiB` copies buys `< 0.3 ms/frame` (`< 1.5%` of frame time) and caching `CLAHE` risks thread-safety bugs. Skip unless `probe_p1` unexpectedly shows `>= 1.5 ms`.
3. **Optimizing `nlm` (`cv2.fastNlMeansDenoisingColored`) for live preview**: At `650-764 ms/frame` (`1.3-1.5 fps`), `21x21` patch search is `~20x` over the `33.3 ms` budget and tied `bilateral` at `0.000` median CER on E0 cards (`20261129T174212Z`, `174846Z`). Keep `nlm` off the live path (`T-6`).
4. **Native Cython/Numba/CUDA/OpenCL (`cv2.UMat`)**: New dependency or unverified GPU driver (`RTX 3060` PnP status Unknown, `ENVIRONMENT.md:77`) -> `Decision: USER` and high demo risk when CPU already reaches `30.8-32.4 fps` median.

---

## 6. Self-Critique

- **Least trusted number**: The predicted `~2.0-5.5 ms` gain of `C2` (`_display_binary_dark` merge vs boolean scatter). While `amd:none` (`21.03 ms`) minus `cataract:none` (`12.59 ms`) proves `_display_binary_dark` is `>= 8.4 ms` slower than `_display_color_precomp` + crop difference, `cv2.adaptiveThreshold`'s `31x31` Gaussian filter could own `7 ms` of that `8.4 ms` and NumPy boolean scatter only `1.4 ms`.
- **Assumption that would reverse the ranking**: If Windows HighGUI `cv2.imshow` + `cv2.waitKey(1)` sleeps a full `15.6 ms` OS timer quantum on the demo laptop (`A-008`), GUI overhead—not `enhance()`—will cap `run_live` near `20-25 fps` until camera read / display decouples or `waitKey` delay is addressed.
- **What to measure next**: MAIN runs `advisor/gemini/tmp/probe_p1_mode2_stage_budget.py` in conda `findsee` (`A-001`, `A-002`), then runs one counterbalanced capped-720p `run_live` GUI timing check once the webcam is back online (Codex `A-008`).

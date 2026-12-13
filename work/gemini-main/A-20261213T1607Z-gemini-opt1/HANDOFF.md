# Lead Handoff: Gemini MAIN -> Claude MAIN (`findsee-lead-claude`)

- **Timestamp:** 2026-12-13T16:08Z (2026-12-14T00:08+08:00)
- **From:** Gemini MAIN (`A-20261213T1607Z-gemini-opt1`) — handing off at 8% 5-hour Gemini usage window remaining per user instruction.
- **To:** `[findsee-lead-claude](t3-thread://v2/8323bb0f-911e-4955-8edd-10f5bec87894/85f59451-0444-4a39-ab03-ea85d3f0ea8d)`
- **Git state at handoff:** Branch `part-a/mode1`, clean working tree at `HEAD = 4343940f012b83f0ccc825f084140adf390b3213` (synced with `origin/part-a/mode1`; stray `cache/` removed; 396 Mode 1/app/eval tests previously verified passing with `FINDSEE_TEST_WORLD=1`).
- **Session status:** Only read-only profiling and read-only subagent audits were performed after `4343940`; no tracked files were modified. All Gemini subagents were terminated cleanly.

---

## 1. User's 4 Active Tasks & Standing Permissions

### Active Tasks (in user's requested order)
1. **CPU inference speedup** ("start to optimize, aim to speed up cpu inference time 999x faster"):
   - **Scientific honesty requirement:** Explain clearly that `999x` CPU speedup is physically impossible on fixed neural networks (`YOLOv8s-WorldV2` + `CLIP ViT-B/32` FLOPs). Squeeze out every legitimate, measured zero-dependency speedup across single-photo and video indexing, report exact before/after latencies and AP50 parity, and offer optional runtime upgrades (`openvino` or `onnxruntime` INT8) as a user-approved next step.
2. **Maximize Mode 1 AP50** ("oh and maximize AP later too"):
   - Apply principled, zero-latency AP50 improvements verified across E0 `web`, 4-angle `rotap`, and `synthetic` while keeping E0 limitations explicit (0 annotated `keys`, `wallet`, `drug_bag` instances in E0).
3. **Review and polish WebUI Traditional Chinese (`zh-TW`) expressions**:
   - Fix raw English exception leaks, typo/wording bugs, Mainland terms (`降噪`), alarming/jargony labels (`藍光增益`, snake_case identifiers), and bilingual clutter in `personal_ui.py` for Taiwan elderly / low-vision users. Full line-by-line audit & test constraints are included in Section 5 below.
4. **Docs review starting from `README.md` / `README.zh-TW.md`**:
   - Gemini's `Docs Reviewer` subagent was stopped mid-run at cutoff without waiting; dispatch a Claude worker to review `README.md`, `README.zh-TW.md`, `docs/project/`, and `docs/zh-TW/`.

### Standing User Constraints & Permissions
- **Authorized:** Discretionary commits and fast-forward pushes on `part-a/mode1` only (do NOT touch other branches or open/modify PRs without asking); weight downloads into git-ignored `models/`.
- **NOT authorized:** No `pip install` / `conda install` without explicit user approval. Do NOT commit `work/tmp/`, `models/`, `data/` private media, or secrets.
- **Defaults:** Keep **Small Fused** (`small`, `fused=True`) as the temporary local web demo default (`python -m findsee.app`) without degrading accuracy (`web 10/1, micro 0.8869, macro 0.9389`, `synthetic 3/0, micro 1.0000`).
- **Code rules:** Pure 7-bit ASCII Python (`\uXXXX` escapes for zh-TW), Google-style docstrings, detailed inline comments, conda env `findsee` (`C:\Users\user\miniconda3\envs\findsee\python.exe`), stay within `C:\git\findit-seeit`, reply in English.

---

## 2. Environment & Measured CPU Baseline (`findsee` conda env)

- **Hardware / Software:** Windows 10 AMD64, Intel Core i7-11370H (4 physical cores / 8 logical threads, Tiger Lake AVX-512 VNNI), Python `3.11.18`, PyTorch `2.15.0+cpu` (`mkldnn: True`, `qengines: ['onednn']`), OpenCV `4.10.0`, Ultralytics `8.4.235`, NumPy `2.3.5`.
- **Optional runtimes currently ABSENT:** `onnx=False`, `onnxruntime=False`, `openvino=False`, `intel_extension_for_pytorch=False`, `open_clip=False`, `timm=False`, `scipy=False`, `numba=False`.
- **`requirements.txt` pinned packages (7 only):** `numpy==2.3.5`, `opencv-contrib-python==4.10.0.84`, `pillow==13.0.0`, `pytest==9.2.0`, `paddlepaddle==3.3.1`, `paddleocr==3.7.0`, `gradio==6.32.0` (`docs/project/ENVIRONMENT.md:13-22` lists Part A manual installs; `onnxruntime`/`openvino` absent there too).
- **Local weights verified on disk (`models/`):** `yolov8s-worldv2.pt` (25.9 MB), `yolov8m-worldv2.pt`, `yolov8l-worldv2.pt`, `yolov8x-worldv2.pt`, `clip/ViT-B-32.pt` (354.0 MB).
- **Baseline stage breakdown (`Small Fused` `s640`, 9 `web` photos, 33 crops):**
  - YOLO `_predict` (`640`): `med = 110.6 ms`, `p90 = 125.7 ms`, `sum = 1000 ms` (**43.5%**)
  - `_square`: `med = 0.8 ms`, `sum = 8 ms` (**0.3%**)
  - CLIP (`detailed=True`): `med = 126.9 ms`, `p90 = 229.7 ms`, `sum = 1291 ms` (**56.2%**)
  - Total `detect()`: `med = 259.5 ms`, `p90 = 323.2 ms`, `sum = 2299 ms`
  - Warm `LocalBackend` (`change_log/2026-12-13_14-15_part-a-small-fused-demo.md`): `0.365/0.432 s` for `desk.png`; `2.686/2.865 s` for 10-frame static `desk.avi` (10 frames sampled).
- **Benchmarking caveats on this laptop:**
  - Tiger Lake drops PL2 -> PL1 thermal/power limits after ~10s sustained AVX-512 load. **Always run interleaved A/B/A/B timing rounds** (not back-to-back sequential loops) or later configs look artificially slower.
  - On Windows `conda run`, multi-line `-c` strings fail with `NotImplementedError`; pipe scripts via stdin (`... | C:\...\python.exe -u -B -`) or write temporary scripts under `work/tmp/<session>/`.

---

## 3. CPU Optimization Findings (Measured in Conda `findsee`)

### A. Threading
- `torch.set_num_threads(4)` + `cv2.setNumThreads(1)` is fastest for YOLO-World (`th=4: 1272.3 ms`, `th=6: 2820.4 ms`, `th=8: 1566.7 ms` over 9 `web` images in `task-2643`). Avoid oversubscribing HT threads.

### B. YOLO-World (`yolov8s-worldv2.pt`) — Interleaved 3-round timings (9 `web` images)
- `Ultralytics _predict`: `886.8 ms` (`98.5 ms/img`, `1.00x`).
- `Direct fused WorldModel` (`torch.inference_mode()`, OpenCV letterbox + `torchvision.ops.nms`): `873.5 ms` (`97.1 ms/img`, `1.02x`).
  - **Exact parity trap (`scale_boxes`):** `ultralytics.utils.ops.scale_boxes` computes **per-axis** `gain_x = new_w / img0_w` and `gain_y = new_h / img0_h` plus `pad_x = round((img1_w - new_w) / 2 - 0.1)`, `pad_y = round((img1_h - new_h) / 2 - 0.1)`. Using scalar `r` caused 1 px differences on several web photos; separating `gain_x, gain_y` + `clamp_(0, ow/oh)` fixes geometry (note remaining tiny `<1e-6` float diff comes only from predictor warmup/batch vs single).
- **Exact algebraic reparameterization (`1.07x` single-photo: `825.1 ms` / `91.7 ms/img`, raw tensor `max_diff=1.59e-3`):**
  1. Fuse `WorldDetect.cv3[i][-1]` (`Conv2d(c3->512, 1x1)`) + `WorldDetect.cv4[i]` (`BNContrastiveHead`: `BatchNorm2d(512)` + `F.normalize(txt_feats)` + `logit_scale.exp()` + `bias`) into a single `Conv2d(c3->nc, 1x1)` and call `cv4[i].fuse()`.
  2. Precompute `guide = orig.gl(txt_feats)` in all 4 `C2fAttn.attn` (`MaxSigmoidAttnBlock`) layers and fold `self.ec` (when `1x1` conv) + grouped dot-product `/ sqrt(hc)` + `bias` into a single `Conv2d(..., 1x1)` (`_FastMaxSigmoidAttn`). (Note: only fold once per finalized `txt_feats` inside `_load_world`/init after `set_classes`!).
- **Multi-frame batching (interleaved 8x `480x640`):**
  - `batch=1`: `752.9 ms` (`94.1 ms/frame`).
  - **`batch=4` eager reparam: `647.3 ms` (`80.9 ms/frame`, `1.16x` vs `batch=1`).**
  - `batch=8`: `859.3 ms` (`107.4 ms/frame`, `0.88x` — L3 cache thrashing). Use `batch_size = 4` when batching same-aspect video frames!
- **Dead ends to AVOID on PyTorch CPU:**
  - `torch.jit.trace(..., check_trace=False)` + `torch.jit.optimize_for_inference`: **slower** at `b=1` (`995.2 ms`, `0.89x`), `b=4` (`963.2 ms`, `0.78x`), `b=8` (`1282.0 ms`, `0.59x`).
  - `channels_last` (`nhwc`): slower (`1485.2 ms` vs `904.8 ms` on 9 images).
  - `torch.compile`: fails (`InductorError: InvalidCxxCompiler: Compiler: cl is not found`).
  - `torch.ao.quantization.quantize_fx`: fails (`TraceError: symbolically traced variables cannot be used as inputs to control flow` in `WorldModel`).
  - Because Conv2d FP32 is already near Tiger Lake AVX-512 ceiling, **optional user-approved `openvino` or `onnxruntime` INT8 export** is the path if user later wants another ~2x-4x on YOLO itself.

### C. CLIP `ViT-B/32` — Biggest Single-Photo CPU Winner (~2.6x–3.45x Faster)
- **Eager `_FastVisionTransformer` (zero-warning replacement for `clip.load(jit=True)`):**
  - `clip.load(..., device="cpu", jit=False)` -> build batch-first `_FastVisionTransformer` replacing `nn.MultiheadAttention` with explicit `qkv` (`3d`, copied from `in_proj_*`) + `F.scaled_dot_product_attention` + `proj` (`out_proj_*`), explicit `c_fc`/`c_proj`, QuickGELU `h * torch.sigmoid(1.702 * h)`.
  - Precompute normalized text embeddings `(n_prompts, 512)` once, then drop the CLIP text transformer (~63M params / ~240 MB) from memory! Eliminates `FutureWarning: torch.jit.load is deprecated`.
  - Parity vs `m_jit`: `fast_fp32_sq1280` has `max_abs=0.00000`, `top1=1.000`, `web 10/1 u=0.8869 m=0.9389`, and reduces CLIP 9-img time `1358.7 ms -> 1216.6 ms` (`f09: 1100.8 -> 851.1 ms`).
- **Direct `224x224` PIL BICUBIC letterbox (`_square_224`):**
  - Instead of creating up to `1280x1280` padded squares and shrinking in `preprocess()`, resize the crop directly to fit `224x224` (preserving aspect ratio, `114` pad) via `Image.Resampling.BICUBIC`.
  - **Critical test-hook caveat:** Keep `ClipRescue._square()` intact when `not self._builtin` so injected test mocks (`tests/mode1/test_history.py:101,112`) still receive `(40, 40, 3)` and `(1280, 1280, 3)`.
  - **Accuracy bonus:** `fast_fp32_sq224_pil` raised baseline E0 web AP50 from `0.8869 / 0.9389` to **`0.8906 / 0.9458`** (`syn 3/0 u=1.0000`)! (Wait: OpenCV `INTER_AREA/CUBIC` resize degraded `top1` to `0.939` in FP32 and dropped `qint8` AP50 to `0.8499`, so **stick with PIL BICUBIC** directly to `<=224`!)
- **Per-channel Dynamic INT8 Quantization (`onednn`):**
  - `torch.backends.quantized.engine = "onednn"` + `torch.ao.quantization.quantize_dynamic` with `PerChannelMinMaxObserver(dtype=torch.qint8, qscheme=torch.per_channel_symmetric)` on ALL `nn.Linear` layers of `FastViT` (both `qkv`/`proj`/`c_fc`/`c_proj` and `head`). (Per-tensor default `quantize_dynamic` was worse: `10/2, 0.8616`; per-channel is much more accurate AND faster!)
  - Suppress the `torch.ao.quantization` deprecation warning cleanly if using PyTorch 2.10+ ahead, or guard with `warnings.catch_warnings()` around initialization ONLY for that specific deprecation if tests run cleanly (remember `396 passed, 1 warning` was observed previously; eliminating warnings is clean).
  - Interleaved 3-round speed (`task-2673`):
    - `q8_all` (`f02`, 33 crops): **`516.6 ms`** (`57.4 ms/img`, vs `fp32_eager` `1089.8 ms`, vs baseline `jit_fp32_sq1280` `1358.7 ms`!).
    - `q8_all` (`f09`, 18 crops): **`362.4 ms`** (`40.3 ms/img`, vs baseline `1100.8 ms`, `139.2 ms/img` default -> **~3.45x speedup on CLIP!**).
- **Lossless `threshold**2` Pre-CLIP Crop Pruning (`Detector._rank`):**
  - In fused ranking, final score is `sqrt(det.score * p[label]) <= sqrt(det.score)` (since `p <= 1.0`).
  - Therefore, when `not detailed` and caller requests `score_threshold` (default `0.30` in app / `index_video`), ANY YOLO box with `det.score < score_threshold ** 2` (`0.09` at `0.30`) is mathematically incapable of reaching `score_threshold` and CANNOT participate in `>= threshold` suppression (`Detector._suppress` sorts descending by `score`).
  - When `eval` passes `score_threshold=0.02`, `0.02**2 = 0.0004 < 0.02` -> zero boxes pruned -> exact AP50 sweep preserved!
  - **CRITICAL GUARD:** Do **NOT** apply `score_threshold ** 2` pruning inside `_rank` when `detailed=True`, both because `scales[0]` keeps `< threshold` boxes whose overlap still runs in `_suppress` and can interact with `scales[1]` (even though L400 checks `>= 0.30`, `_suppress` checks any box), AND `tests/mode1/test_ranking.py:58-59` asserts `classify.call_count == 8` across two `detailed=True` calls (first at `0.02`, second at `0.30`, both evaluating all 4 boxes incl. `0.03`!). Notice when `not detailed`, skipping boxes `< score_threshold ** 2` MUST carefully check any `test_ranking.py` or `test_local.py` calls (`test_ranking.py` only calls `detailed=True` in existing tests!).
  - Impact at `0.30`: cuts `web` CLIP crops **`33 -> 18` (-45.5%)** with **0 difference** in final detections!

### D. Video, Backend & MemoryStore Findings (`mode1/backend.py`, `mode1/memory.py`, `mode1/capture.py`, `mode1/scene.py`)
Audited by `Mode 1 Caller Auditor` (`d21cc6de`):
1. **`LocalBackend.index_video` (`src/findsee/mode1/backend.py:119-160`):**
   - **Skip decoding discarded frames:** Currently calls `capture.read()` on every frame up to 60 s (~1,800 full frame decodes + BGR conversions) while keeping only 1/sec. Use `capture.grab()` for skipped frames and `capture.retrieve()` ONLY when the timestamp qualifies (`seconds + 1e-6 >= next_sample`)! Keep exact `pos_msec` / `fps` fallback logic identical so `tests/mode1/test_video_upload.py` passes identically. (Wait: verify `capture.get(CAP_PROP_POS_MSEC)` works identically after `grab()` vs `read()` on Windows MJPG/MP4 in conda `findsee`!).
   - **Conservative near-identical frame dedup + `batch=4` YOLO (`Detector.detect_batch`):**
     - `tests/mode1/test_video_upload.py:120,198,317` passes a `FakeDetector` that implements only `.detect(image)` and **asserts `len(fake.calls) == result.frames_sampled`**. Therefore, keep `for frame in frames: detected.append(detector.detect(frame))` whenever `not isinstance(detector, Detector)` (or `not hasattr(detector, "detect_batch")`)!
     - On real `Detector` (especially static uploads like `desk.avi`), consecutive sampled frames with tiny visual change (`64x64` grayscale thumbnail `mean_abs <= 0.8` and `max_abs <= 8`, OR exact `np.array_equal` / tighter check) can reuse the previous frame's detections without running neural networks, and genuinely distinct frames can run `Detector.detect_batch(frames, batch_size=4)` (`1.16x` YOLO throughput + single batched CLIP pass)! Verify that static `desk.avi` (10 frames) drops from `2.69 s` to **~`0.15–0.25 s` (>10x faster)**, and test dynamic/mixed-frame videos too so real moving scenes are never falsely deduplicated!
2. **`MemoryStore` (`src/findsee/mode1/memory.py`):**
   - `CREATE INDEX IF NOT EXISTS by_name ON detections(name)` or `(name, label)`: currently only `by_label(label, name)` exists (`memory.py:49`), hurting `DELETE FROM detections WHERE name=?` (`:113`) and `recent_frames` (`:171-174`).
   - Avoid calling redundant `prune()` + `iterdir()` `_sweep_orphans()` on read-only paths if already pruned very recently or keep contract semantics carefully (`test_memory_recovery.py` / `test_local.py` / `test_video_upload.py` may assert `prune` happens on `index_video` / `last_seen` / `recent_sightings`! Check `tests/mode1/test_memory_recovery.py` before throttling `prune()`).
3. **Caller inventory (do NOT break these hooks/mocks!):**
   - `eval/eval_mode1_lastseen.py:374,396,557-558` (`_default_detector_factory(TARGET_ITEMS)` -> `verify="none"`).
   - `tests/eval/test_eval_mode1_detect.py:1192-1220` (`test_default_factory_builds_requested_clip_parts` patches `findsee.mode1.detect.{ClipVerifier,ClipRescue,Detector}` and asserts `built.rescue.classify is shared`!).
   - `tests/mode1/test_local.py:53` (non-fused `Detector(model=model)` asserts `model.set_classes.call_args.args[0][1] == "prescription medicine bag"`!).
   - `tests/mode1/test_history.py:101,112` (asserts injected `ClipRescue` `classify` receives `(40, 40, 3)` and `(1280, 1280, 3)`).
   - `tests/mode1/test_ranking.py:58-59,89` (asserts exact `classify.call_count` in fused `detailed=True` mock tests).
   - `tests/app/test_mode1_rescue_flag.py:53` (monkeypatches `detect._clip_classifier`).
   - `tests/mode1/test_web.py:73` (asserts `detector.detect` receives post-JPEG decoded `bgr`, not raw input).

---

## 4. Mode 1 AP50 Maximization Findings (`task-2698` & `task-2710`)

### Root Causes on E0 (`s640` baseline: `web 10/1, u=0.8869, m=0.9389`, `rot=0.6238`, `syn 3/0, u=1.0000`)
- `web/phone_01.jpg`: phone partially occluded behind cup; primary cup box (`0.76`), partial phone box (`0.366`, IoU < 0.5 with GT phone -> 1 FP + 1 FN).
- `web/remote_04.jpg`: main remote `0.953`, second edge remote at `yolo=0.029`, `clip=0.697` -> `fused=0.140`; meanwhile background sofa wrongly detected as `cup` at `0.253` (`yolo=0.283`, `clip_glasses=0.359`, `clip_cup=0.251`, `bg_sum=0.121`), ranking the FP above the 2nd remote.
- `syn/desk_overlap.png`: both phone (`0.349`) and 2nd remote (`0.206`) are cleanly detected, AP = `1.0000` already (2nd remote misses `0.30` operating threshold -> `3/4 TP`, `0 FP`).

### Tested Zero-Latency Embedding & Scoring Improvements (`task-2710`, PIL `224x224` crops)
**Top candidate (`yolo_broad_ens`): average normalized CLIP text embeddings of 2 clean synonyms per item inside YOLO-World `txt_feats`:**
- `glasses`: `["glasses", "eyeglasses"]`
- `medicine bag`: `["medicine bag", "pill pouch"]`
- `remote control`: `["remote control", "television remote"]`
- `key`: `["key", "keys"]`
- `wallet`: `["wallet", "billfold"]`
- `smartphone`: `["smartphone", "cell phone"]`
- `cup`: `["cup", "mug"]`

| Config | `web` TP/FP | `web` micro AP50 | `web` macro AP50 | 4-angle `rotap` | `syn` TP/FP | `syn` micro AP50 |
|---|---:|---:|---:|---:|---:|---:|
| Baseline `jit_fp32_sq1280` + `yolo_orig` | `10 / 1` | `0.8869` | `0.9389` | *(0.6482)* | `3 / 0` | `1.0000` |
| `fast_fp32_sq224_pil` + `yolo_orig` | `10 / 1` | `0.8906` | `0.9458` | `0.6238` | `3 / 0` | `1.0000` |
| **`fast_fp32_sq224_pil` + `yolo_broad_ens`** | **`10 / 0`** | **`0.8988`** | **`0.9458`** | `0.6089` | `3 / 0` | `1.0000` |
| **`q8_pc_all_sq224_pil` + `yolo_broad_ens`** | **`10 / 0`** | **`0.8944`** | **`0.9458`** | `0.6118` | `3 / 0` | `1.0000` |
| `q8_pc_all_sq224_pil` + `yolo_orig` + `indoor` distractors | **`10 / 0`** | `0.8792` | `0.9458` | **`0.6458`** | `3 / 0` | `1.0000` |
| `fast_fp32_sq224_pil` + `yolo_broad_3` | `9 / 0` | `0.9167` | `0.9583` | `0.5890` | `3 / 0` | `1.0000` |

**Takeaway for Claude:**
- `yolo_broad_ens` + `q8_pc_all_sq224_pil` gets **`web 10/0` (drops the FP to 0!), `micro AP50 = 0.8944` (+0.0075 over baseline `0.8869`), `macro AP50 = 0.9458` (+0.0069), `syn 3/0 u=1.0000`**, at **ZERO extra inference FLOPs** (embedding averaging runs once at startup) AND **~3x faster CLIP**!
- Note `yolo_broad_3` dropped `TP` `10 -> 9` (worse recall) and `rotap` to `0.589`, so `yolo_broad_ens` (2 synonyms) is strictly better balanced. Also double-check `yolo_broad_ens` + CLIP prompt variants (e.g., `"tea cup"`/`"mug"` or `"television remote"` + multi-template CLIP, without overfitting the 9 web photos — remember `keys`, `wallet`, `drug_bag` have 0 E0 positives!) and check how standard (`fused=False`) behaves if `yolo_broad_ens` is used globally vs only `fused=True`.
- Note on `test_local.py:53` & Ultralytics `set_classes`: if implementing averaged synonym embeddings, still call `self.model.set_classes(prompts)` (or keep exact signature for mocks), and only replace `txt_feats` when `self.model` is a real YOLO-World model (no `Mock` breakage) + reparameterize AFTER `txt_feats` is finalized.

---

## 5. Complete WebUI Traditional Chinese (`zh-TW`) Audit (`WebUI zh-TW Reviewer` `0486fb10`)

Audited files: `src/findsee/app/{main,controller}.py`, `src/findsee/mode1/{ui,personal_ui,backend,scene,__main__}.py`, `src/findsee/mode2/safety.py`, `src/findsee/config.py`, plus all tests under `tests/`. Remember `main.py`, `controller.py`, `safety.py` MUST stay pure 7-bit ASCII (`\uXXXX` escapes).

### 5.1 Strictly Pinned / Frozen Strings in Tests & Policy (DO NOT BREAK)
- `src/findsee/mode2/safety.py:25` (`僅供參考，以藥師說明為準`): **FROZEN** (`DATA_POLICY.md:51`, `test_safety.py:13,25`, `test_controller.py:348,399,419-421`). Do NOT alter.
- `src/findsee/config.py:89-97` (`TARGET_ITEMS` 7 canonical items): **FROZEN** (`test_config_and_types.py:17-24,244`, `test_controller.py:30-35,155`). Do NOT alter.
- `src/findsee/config.py:102-130` (`ITEM_SYNONYMS` existing 24 keys): existing keys pinned (`test_config_and_types.py:247-269`); **adding** new everyday Taiwan keys (`鎖匙`, `馬克杯`, `保溫杯`, `茶杯`, `皮包`, `長夾`, `短夾`, `電話`, `行動電話`, `老花`, `mug`) is safe.
- `src/findsee/app/main.py:51-66` (`_PRESET_LABELS`, `_DISPLAY_LABELS`, `_DENOISE_LABELS`): `tests/app/test_option_labels.py:42-47` requires **every** choice label to contain both `[A-Za-z]` AND `[\u4e00-\u9fff]`, AND `"白內障" in label` for `"cataract"`.
- `src/findsee/app/main.py:224`: `tests/mode1/test_history.py:59` asserts `"2/5" in text`.
- `src/findsee/app/main.py:247`: `tests/app/test_main.py:200` checks `"Mode 2" in label`.
- `src/findsee/app/controller.py:559-562`: `tests/app/test_controller.py:38,223-225` asserts `location in desc`, `label in desc`, and any of `("demo","stub","示範","展示","演示","模擬","離線")` in `desc.casefold()`.
- `src/findsee/mode1/backend.py:227`: `"照片登錄"` / `"攝影機"` strictly pinned by `tests/mode1/test_web.py:69,91,92` (do not change unless updating tests intentionally, and check `ARCHITECTURE.md` / blind-test norms first).
- `src/findsee/mode1/backend.py:278-279`: `tests/mode1/test_history.py:57` asserts `"36%" in answer_text`; `tests/mode1/test_local.py:60` asserts `location in answer_text`.
- `src/findsee/mode1/ui.py:106,108`: `tests/mode1/test_web.py:57,117` asserts `CUP.label in message` and `"未偵測到" in message`.
- `src/findsee/mode1/scene.py:38-41`: `tests/mode1/test_scene.py:57-58` asserts `"5" in status`, labels in `status`, and any of `("?", "？", "哪")` in `status`.
- `src/findsee/mode1/__main__.py:26,34-35`: `"5 秒後重試"` and `"2 個物品"` strictly pinned by `tests/mode1/test_web.py:143-144` -> keep as-is!
- `src/findsee/mode1/personal_ui.py:71,111`: `tests/mode1/test_personal.py:93,149` strictly assert `saved[1].endswith("Registered")` and `"No similar item" in status` (only change those suffixes if also updating those 2 test lines in `test_personal.py`).

### 5.2 High-Priority Leaks & Typos to Fix
1. **`src/findsee/app/main.py:434`**: `f"Handoff error: {exc}"` -> pure English + leaks raw internal Python exception to browser UI. Replace with `"無法轉入智慧放大鏡，請重新查詢後再試。"` (and log `exc` if helpful).
2. **`src/findsee/app/main.py:515`**: `f"Mode 2 error: {exc}"` -> pure English + leaks raw exception. Replace with `"影像處理失敗，請確認影像或設定後再試。"` (test if `tests/app/` checks `"Mode 2 error"` first — reviewer noted no test asserts on L515, verify via `rg "Mode 2 error" tests/`).
3. **`src/findsee/app/controller.py:711-712`**: `{stub_prefix}目前找不到「{query.item}」的最近記錄，請稍後再試。` -> grammatical typo (`記錄` verb used as noun instead of `紀錄`); also `請稍後再試` misleads photo-upload users. Change to `{stub_prefix}目前沒有「{query.item}」的最近紀錄，請先上傳或拍攝照片後再查詢。`.
4. **`src/findsee/app/main.py:265,464`**: button is `增強影像` (`:355`), but prompts say `再按增強` / `請按增強` without `「」`. Change to `按「增強影像」` / `請按「增強影像」`.
5. **`src/findsee/app/main.py:440-441`**: `f"已轉入模式二：{label} －{preset_label}"` (asymmetric space before `－`, none after) -> `f"已轉入模式二：{label}（{preset_label}）"`.
6. **`src/findsee/mode1/backend.py:278-279`**: `{local_time}「{loc}」可能有「{lbl}」（分數 {score:.0%}），請確認標示框。` -> missing ` 在` (contrast `:287` ` 在「{loc}」`), plus ML jargon `分數` -> `{local_time} 在「{loc}」可能有「{lbl}」（把握度 {score:.0%}），請確認框起來的位置。`.
7. **`src/findsee/mode1/ui.py:106`** + **`scene.py:38-41`**: `ui.py:106` missing trailing `。`; `scene.py:40-41` has an extra half-width space after `。` and joins examples with ASCII space instead of `""` or `"、"`.

### 5.3 Elder Accessibility & Taiwan zh-TW Terminology Cleanups
- **`src/findsee/app/main.py`**:
  - `:59` `色彩預補償 (Color precompensation)` -> `減黃補償 (Color precompensation)` (or `色彩補償／減黃 (Color precompensation)`). Keeps English tag for `test_option_labels.py`.
  - `:62-65` (`降噪` is Mainland-influenced; `中值/雙邊濾波` / `非局部平均` is DSP jargon) -> `不處理 (None)`, `去顆粒雜點 (Median)`, `柔化並保留字邊 (Bilateral)`, `細緻去雜訊・較慢 (NLM)` (satisfies `test_option_labels.py` `[A-Za-z]` + `[\u4e00-\u9fff]`).
  - `:137` `> **DEMO 離線示範模式**：模式一目前使用內建示範資料。` -> `> **離線示範模式**：模式一目前使用內建示範照片。`
  - `:143` `...整合介面` -> `模式一（找東西）與模式二（智慧放大鏡）`
  - `:180` `查詢回答` -> `查詢結果`; `:185` `目擊畫面（含標示框）` -> `找到的照片（已框出物品）`; `:198` `放大看狀態` -> `轉入狀態`
  - `:207-208` `上一筆（較早）/ Older` -> `上一張（較早）`, `下一張（較新）` (or `(Older)`/`(Newer)`); `:209` `辨識有誤？...五張照片...` -> `找錯了嗎？可查看同一物品最近 5 張照片，再按「放大看」。`; `:224` `第 {position}/{count} 張｜{selected.answer_text}`
  - `:253,452,492` unify `樣本` -> `示範藥袋` (`載入示範藥袋`); `:255` `預設模式 (Preset)` -> `視覺模式 (Preset)` (`預設` = "default" in Taiwan, confusing when choosing cataract vs AMD).
  - `:296` `按住 Ctrl + 滾輪可縮放，拖曳可移動畫面`
  - `:313,320,327,335,340,345` **Remove raw Python snake_case identifiers** (`(zoom)`, `(clahe_clip)`, `(sharpen_amount)`, `(display)`, `(denoise)`, `(blue_gain)`) and Mainland `降噪` / alarming `藍光增益` (Taiwan seniors associate `藍光` with eye damage!):
    -> `放大倍率`, `對比度`, `字體銳利化`, `顯示模式`, `去除雜訊`, `減黃補償（白內障適用）` (check `tests/app/test_option_labels.py` — only inspects `.choices` of Radio/Dropdown, not slider labels, verify before editing!).
  - `:359,365` `OCR 辨識` -> `辨識文字 (OCR)` / `文字辨識結果 (OCR)`
  - `:512` `f"已完成文字辨識（{label}）。"` if `run_ocr` else `f"已完成影像增強（{label}）。"`
- **`src/findsee/app/controller.py`**:
  - `:559-562,689` `[DEMO 示範資料] ...（離線示範模式）。` -> `【離線示範】最後看到「{label}」的位置在「{location}」。` and `【離線示範】` (check `test_controller.py` tests!).
- **`src/findsee/mode1/ui.py`**:
  - `:31` `更新紀錄` -> `重新整理` (align with `personal_ui.py:46`)
  - `:33` `信心分數` -> `把握度`
  - `:83-85` -> `請確認照片已獲同意並遮住個人資料。照片只會儲存在這台電腦，保留 {N} 小時；紀錄時間以儲存時間為準。`
  - `:89` `小物件精細偵測並儲存（較慢）/ Detailed scan` -> `精細偵測並儲存（較慢，適合小物品）`
  - `:101` `偵測失敗，請確認照片與模型檔案是否正常。`; `:108` `照片已儲存，但畫面中未偵測到目標物品。`
  - `:134-140` remove `信心最高`, `登錄`, `data/runtime`, `拍入`; `:157-158` replace `取樣` -> `共檢查 {n} 張畫面，儲存 {m} 張；{found}。` (`test_video_upload.py:4` leaves wording unspecified).
- **`src/findsee/mode1/personal_ui.py`**:
  - Fix `改名` (`:65` means legal name change -> `這個名稱已經用過了，請換一個名稱。`), `填寫名稱、類別及至少一張近照` (`:70` verb-object mismatch -> `請輸入物品名稱、選擇類別，並上傳至少 1 張近照。`), `20 張場景` (`:111` -> `最近 20 張場景照片中，找不到相似的物品。`), `填滿畫面` (`:32` -> `盡量佔滿畫面`), `影像特徵`/`伺服器`/`存取` (`:41-42` -> plain language), `目擊紀錄` (`:25` -> `找東西的紀錄`), `{i}` missing in zh-TW half (`:37` `參考照片 {i}`), and unify `/ English` clutter into clean zh-TW (updating `tests/mode1/test_personal.py:93,149` ONLY if dropping the English suffix; confirm whether `test_personal.py` or keeping suffix is cleaner).
- **`src/findsee/mode1/backend.py:283-284`**: `登錄的` -> `上傳的` (`儲存的`).

---

## 6. Pending Docs Review Scope (`Docs Reviewer` stopped at quota cutoff)

Have a Claude worker audit starting from root READMEs down:
- `README.md`, `README.zh-TW.md`
- `docs/project/ARCHITECTURE.md`, `docs/project/ENVIRONMENT.md`, `docs/project/MODE1_PHOTO_GUIDE.md`, `docs/project/MODE2_DEMO_GUIDE.md`, `docs/project/B12_COLLECTION_GUIDE.md`, `work/BACKLOG.md`
- `docs/zh-TW/{README,REPO_GUIDE,ARCHITECTURE,ENVIRONMENT,MODE1_PHOTO_GUIDE,MODE2_DEMO_GUIDE,B12_COLLECTION_GUIDE}.md`
Check for: stale Mode 1 defaults (Small Fused default, My Items registration, Detailed scan, short video upload, updated WebUI wording/CPU speedups/AP50 improvements, accurate `ARCHITECTURE.md` package layout including `scene.py`/`personal.py`/`personal_ui.py`/`backend.py`, test counts, EN<->zh-TW parity, no Simplified Chinese). Note any `Decision: USER` items separately from factual `CLAUDE.md` rule 5.13 syncs.

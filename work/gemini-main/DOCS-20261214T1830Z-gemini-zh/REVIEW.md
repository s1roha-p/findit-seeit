# Documentation & Traditional Chinese (Taiwan) Review Report

- **Session ID:** `DOCS-20261214T1830Z-gemini-zh`
- **Role:** Gemini MAIN (read-only documentation & zh-TW review for Claude MAIN)
- **Branch / HEAD reviewed:** `part-a/mode1` at `f869c33` (`chore(ci): sync the CI change log with the merge-readiness review`)
- **Environment:** conda `findsee` (`conda run -n findsee --no-capture-output python ...`, Windows 10)
- **Scope audited:**
  1. `README.md` and `README.zh-TW.md` vs current code (`src/findsee/app/main.py`, `src/findsee/mode1/`, `src/findsee/mode2/`, `scripts/`, `eval/`).
  2. All 18 files in `docs/zh-TW/*.md` vs their 16 English counterparts in `docs/project/*.md` and current code (prioritising `MODE1_PHOTO_GUIDE`, `MODE2_DEMO_GUIDE`, `B12_COLLECTION_GUIDE`, `README`, `REPO_GUIDE`, `ENVIRONMENT`, `DATA_POLICY`, plus `ARCHITECTURE` and `work/BACKLOG.md`).
  3. Traditional Chinese (Taiwan) expression across all 19 zh-TW markdown files AND every decoded zh-TW UI string literal under `src/findsee/` (post-`59f1d07` / `change_log/2026-12-13_16-55_part-a-webui-zh-tw-wording.md`).
  4. Full re-verification of `work/gemini-main/A-20261213T1607Z-gemini-opt1/HANDOFF.md` section 6.

---

## Executive Summary

1. **Five broken or conflicting CLI commands in member-facing guides will fail if followed literally:**
   - `docs/project/B12_COLLECTION_GUIDE.md:125-127` and `docs/zh-TW/B12_COLLECTION_GUIDE.md:122-124` pass nonexistent `--raw-dir` / `--out-dir` flags to `scripts/build_manifest.py sanitize` (real flags: `--input-dir` / `--output-dir`).
   - `docs/project/B12_COLLECTION_GUIDE.md:209-211` passes nonexistent `--manifest` / `--ocr-record` flags to `eval/dev_pilot.py` (real flags: `--input` / `--roster`, which the zh-TW mirror gets right).
   - `docs/project/MODE1_PHOTO_GUIDE.md:79` and `docs/zh-TW/MODE1_PHOTO_GUIDE.md:60` call `build_manifest.py sanitize` on a flat session folder without `--default-session`, which raises `ValueError` in `discover_raw_images()` (`scripts/build_manifest.py:261-265`).
   - `docs/project/ENVIRONMENT.md:57` and `docs/zh-TW/ENVIRONMENT.md:45` tell users to run `pip install ... opencv-python ... ultralytics`, contradicting `requirements.txt` and lines 15–21/46 of the same file (`opencv-contrib-python` + `--no-deps ultralytics==8.4.235`).
   - `docs/project/MODE2_DEMO_GUIDE.md:152-160` and `docs/zh-TW/MODE2_DEMO_GUIDE.md:155-163` describe `python -m findsee.app` as the offline demo stub and show `python -m findsee.app --no-launch` as a headless smoke check; since `part-a/mode1` defaults to `--mode1 local`, omitting `--mode1 demo` now triggers YOLO-World + CLIP loading and a ~380 MB download.
2. **Root READMEs, `ARCHITECTURE.md`, `docs/zh-TW/README.md`, and `docs/zh-TW/REPO_GUIDE.md` have major staleness:**
   - `README.md` and `README.zh-TW.md` still claim `2026-12-01`, branch `part-d/app-shell`, `1094` tests, and "Part A (`mode1/`) planned/remaining", directly contradicting their own Getting Started blocks (updated in `407ab05`) and the 11 implemented files in `src/findsee/mode1/`.
   - `MODE1_PHOTO_GUIDE.md` is missing from `README.md`, `README.zh-TW.md`, and `docs/zh-TW/README.md` (both zh-TW indexes still say `14 份` when `docs/project/` has **16** files).
   - `ARCHITECTURE.md` (EN & zh-TW) omits **11** implemented files (`mode1/`: 8 files; `app/`: `video.py`, `viewer.js`; `eval/`: `mode1_ap.py`), misstates automatic first-start weight download as an error, and still refers to old Mode 2 UI labels (`降噪方式`, `藍光增益`) and an "offline Mode 1 sighting".
   - `README.zh-TW.md` (113 lines) is verbose and duplicates `docs/zh-TW/README.md` and `MODE2_DEMO_GUIDE.md`; shortening both READMEs is marked `Decision: USER`.
3. **Traditional Chinese (Taiwan) quality & WebUI follow-up:**
   - **Verified clean:** **0** Simplified Chinese characters anywhere in `README*.md`, all 18 `docs/zh-TW/*.md`, and all `src/findsee/**/*.py`; **0** broken relative markdown links; **0** `記錄` (verb) vs `紀錄` (noun) grammar errors.
   - **High-impact zh-TW mistranslations to fix:** `sidecar` translated as `側錄檔` ("covert recording" in Taiwan!) across `B12_COLLECTION_GUIDE.md`, `DATA_POLICY.md`, and `EVALUATION_PROTOCOL.md`; `OCR read-out` translated as `OCR 朗讀輸出` (Mode 2 has no speech readout); garbled row in `docs/zh-TW/DATA_POLICY.md:21` (`已清除 EXIF 之中繼資料原始照片與錄音檔`); Mainland terms (`報錯`, `本地`, `評測`, `模板`, `拉取請求`) and ASCII quotes (`"放大看"`) / `%` spacing (`60 %`).
   - **WebUI (`src/findsee/`):** Commit `59f1d07` fixed the bulk of Gemini's prior audit cleanly. Four small, elder-facing consistency items remain (`scene.py:38` `已登錄` — test-safe; `main.py:275` `本機`/`個資`; `ui.py:24` `本機紀錄`; `personal_ui.py:25,29` `參考照`/`個資`/numerals), plus two test-pinned items (`backend.py:263` `照片登錄`; `personal_ui.py:65` `已登記`).

---

## Re-Verification of `HANDOFF.md` Section 6

Source: `work/gemini-main/A-20261213T1607Z-gemini-opt1/HANDOFF.md:205-211`.

| Handoff §6 item | Verified status | Evidence on `part-a/mode1` (`f869c33`) |
|---|---|---|
| Stale Mode 1 defaults (`Small Fused` + synonyms, `--mode1 local`) | **Still valid** (partially fixed in README Getting Started) | `README.md:17-22,44` & `README.zh-TW.md:22-33` still say `part-d/app-shell` / `mode1/ planned`; `MODE2_DEMO_GUIDE.md:152,160` still says demo stub; `ARCHITECTURE.md:21-24,146` lacks `--mode1-model`/`--mode1-ranking`/`--mode1-rescue`/`--mode1-prompts` and still says "offline Mode 1 sighting". |
| My Items registration (`我的物品`, `personal.py`, `personal_ui.py`) | **Partially fixed** | Already added to `README.md:63-64` and `README.zh-TW.md:76` (`407ab05`/`59f1d07`), but still missing from `ARCHITECTURE.md` (EN & zh-TW), `docs/zh-TW/REPO_GUIDE.md`, and `work/BACKLOG.md`. |
| Detailed scan (`精細偵測並儲存`) | **Still valid** | Missing from `ARCHITECTURE.md` (EN & zh-TW) Mode 1 description and `Detector.detect` contract. |
| Short video upload (Mode 1 & Mode 2) | **Already fixed** (except `MODE2_DEMO_GUIDE.md` §6) | Documented in `README.md`, `README.zh-TW.md`, `ARCHITECTURE.md` (EN & zh-TW); omitted in `MODE2_DEMO_GUIDE.md` §6. |
| Updated WebUI wording (`59f1d07`) reflected in docs | **Partially fixed** | `README.md:63` (`我的物品`) and `docs/zh-TW/MODE2_DEMO_GUIDE.md:155` (`視覺模式選擇器`) were updated in `59f1d07`, but `docs/zh-TW/ARCHITECTURE.md:8,14,125` still uses `登錄`, `按下增強`, `降噪方式`, `藍光增益`, and `src/findsee/` has 4 small leftover UI inconsistencies. |
| CPU speedups & AP50 improvements (`6e054b2`, `ed908b7`) | **Still valid** (outside `PROGRESS.md`/`change_log/`) | Recorded in `PROGRESS.md` and `change_log/`, but absent from `ARCHITECTURE.md` (`eval/mode1_ap.py`, still-frame reuse) and `work/BACKLOG.md` (`B-01`, `B-03`). |
| Accurate `ARCHITECTURE.md` package layout (`scene.py`, `personal.py`, `personal_ui.py`, `backend.py`, etc.) | **Still valid** | Both EN (`L58-98`) and zh-TW (`L42-82`) still miss 11 implemented files (`mode1/`: 8 files; `app/`: `video.py`, `viewer.js`; `eval/`: `mode1_ap.py`). |
| Stale test counts | **Still valid** | `README.md:20,45`, `README.zh-TW.md:31`, `docs/zh-TW/REPO_GUIDE.md:16` say `1094`; `ENVIRONMENT.md:96` says `885`; `work/BACKLOG.md` says `1012`/`1145`/`1165`. Actual suite on `part-a/mode1`: `1531 passed, 1 skipped` (with torch, `59f1d07`) / `1530 passed, 2 skipped` (slim CI, `4bd7105`). |
| EN ↔ zh-TW parity | **Still valid** | Major divergence in `B12_COLLECTION_GUIDE.md` (Steps 5–8, flags, checklist), `README.md` vs `README.zh-TW.md`, `DATA_POLICY.md:21`, plus `側錄檔`/`朗讀輸出` mistranslations. |
| No Simplified Chinese | **Verified clean (no issues)** | Automated scan of `README.md`, `README.zh-TW.md`, all 18 `docs/zh-TW/*.md`, and all `src/findsee/**/*.py` found **0** Simplified Chinese characters. Mainland vocabulary items are listed separately below. |

---

## Findings (Ranked by Impact)

### 1. Broken `build_manifest.py sanitize` CLI flags (`--raw-dir` / `--out-dir`) in B-12 guide (EN & zh-TW)
- **Location:** `docs/project/B12_COLLECTION_GUIDE.md:125-127` and `docs/zh-TW/B12_COLLECTION_GUIDE.md:122-124`
- **Why:** `fact error vs code` — `scripts/build_manifest.py sanitize --help` defines `--input-dir` and `--output-dir`, NOT `--raw-dir` / `--out-dir`. Running the documented command exits with `unrecognized arguments`.
- **Current text (`docs/project/B12_COLLECTION_GUIDE.md:125-127`):**
  ```powershell
  python scripts/build_manifest.py sanitize `
    --raw-dir work/tmp/unsanitized_raw `
    --out-dir data/raw
  ```
- **Proposed replacement (`docs/project/B12_COLLECTION_GUIDE.md:125-127`):**
  ```powershell
  python scripts/build_manifest.py sanitize `
    --input-dir work/tmp/unsanitized_raw `
    --output-dir data/raw
  ```
- **Current text (`docs/zh-TW/B12_COLLECTION_GUIDE.md:122-124`):**
  ```powershell
  conda run -n findsee --no-capture-output python scripts/build_manifest.py sanitize `
    --raw-dir work/tmp/unsanitized_raw `
    --out-dir data/raw
  ```
- **Proposed replacement (`docs/zh-TW/B12_COLLECTION_GUIDE.md:122-124`):**
  ```powershell
  conda run -n findsee --no-capture-output python scripts/build_manifest.py sanitize `
    --input-dir work/tmp/unsanitized_raw `
    --output-dir data/raw
  ```

---

### 2. Broken `eval/dev_pilot.py` CLI flags (`--manifest` / `--ocr-record`) in English B-12 guide
- **Location:** `docs/project/B12_COLLECTION_GUIDE.md:209-211`
- **Why:** `fact error vs code`, `consistency` — `eval/dev_pilot.py --help` accepts `--input`, `--roster`, `--split`, and `--variance-model` (which `docs/zh-TW/B12_COLLECTION_GUIDE.md:206-210` and `MODE2_DEMO_GUIDE.md:135-136` use correctly). `--manifest` and `--ocr-record` do not exist and fail with `unrecognized arguments`.
- **Current text:**
  ```powershell
  python eval/dev_pilot.py `
    --manifest data/manifests/split.csv `
    --ocr-record work/results/<your_dev_amd_record>.json
  ```
- **Proposed replacement:**
  ```powershell
  python eval/dev_pilot.py `
    --input work/results/<your_dev_amd_record>.json `
    --roster data/manifests/split.csv `
    --split dev `
    --variance-model heterogeneous
  ```

---

### 3. Broken `build_manifest.py sanitize` invocation (missing `--default-session`) in Mode 1 Photo Guide (EN & zh-TW)
- **Location:** `docs/project/MODE1_PHOTO_GUIDE.md:79` and `docs/zh-TW/MODE1_PHOTO_GUIDE.md:60`
- **Why:** `fact error vs code` — `sanitize_raw_directory()` calls `discover_raw_images(in_root, default_session=default_session)` (`scripts/build_manifest.py:261-265, 322`). Because step 1 puts photos directly inside `data/raw/incoming/a01_livingroom/`, passing that leaf folder as `--input-dir` without `--default-session` raises `ValueError: direct image file ... found in ...; place photos inside <raw_dir>/<session>/ subdirectories or pass default_session`.
- **Current text (`docs/project/MODE1_PHOTO_GUIDE.md:79`):**
  ```text
  python scripts/build_manifest.py sanitize --input-dir data/raw/incoming/a01_livingroom --output-dir data/raw/a01_livingroom
  ```
- **Proposed replacement (`docs/project/MODE1_PHOTO_GUIDE.md:79`):**
  ```text
  python scripts/build_manifest.py sanitize --input-dir data/raw/incoming/a01_livingroom --output-dir data/raw/a01_livingroom --default-session a01_livingroom
  ```
- **Current text (`docs/zh-TW/MODE1_PHOTO_GUIDE.md:60`):**
  ```text
  python scripts/build_manifest.py sanitize --input-dir data/raw/incoming/a01_livingroom --output-dir data/raw/a01_livingroom
  ```
- **Proposed replacement (`docs/zh-TW/MODE1_PHOTO_GUIDE.md:60`):**
  ```text
  python scripts/build_manifest.py sanitize --input-dir data/raw/incoming/a01_livingroom --output-dir data/raw/a01_livingroom --default-session a01_livingroom
  ```

---

### 4. Conflicting example `pip install` command (`opencv-python` + bare `ultralytics`) in `ENVIRONMENT.md` (EN & zh-TW)
- **Location:** `docs/project/ENVIRONMENT.md:54-59` and `docs/zh-TW/ENVIRONMENT.md:42-47`
- **Why:** `fact error vs code`, `consistency` — Directly contradicts `requirements.txt:9-12, 23` and `ENVIRONMENT.md:15-22, 46`: installing `opencv-python` collides with `opencv-contrib-python` (needed by `paddleocr`), and bare `pip install ultralytics` pulls `opencv-python` and skips the CPU PyTorch index + `--no-deps ultralytics==8.4.235` + `CLIP` recipe verified in section "Mode 1 CPU detector".
- **Current text (`docs/project/ENVIRONMENT.md:54-59`):**
  ```bash
  conda create -n findsee python=3.11
  conda activate findsee
  pip install numpy opencv-python pillow pytest ultralytics faster-whisper gradio
  pip freeze > requirements.txt   # then trim to the packages above and commit
  ```
- **Proposed replacement (`docs/project/ENVIRONMENT.md:54-59`):**
  ```bash
  conda create -n findsee python=3.11.18
  conda activate findsee
  pip install -r requirements.txt
  # Then run the "Mode 1 CPU detector" commands above if using local Mode 1 detection.
  ```
- **Current text (`docs/zh-TW/ENVIRONMENT.md:42-47`):**
  ```bash
  conda create -n findsee python=3.11
  conda activate findsee
  pip install numpy opencv-python pillow pytest ultralytics faster-whisper gradio
  pip freeze > requirements.txt   # then trim to the packages above and commit
  ```
- **Proposed replacement (`docs/zh-TW/ENVIRONMENT.md:42-47`):**
  ```bash
  conda create -n findsee python=3.11.18
  conda activate findsee
  pip install -r requirements.txt
  # 若需使用本機模式一偵測，請再執行上方「模式一 CPU 偵測器」的三行指令。
  ```

---

### 5. Wrong `findsee.app` default backend & broken offline `--no-launch` smoke command in `MODE2_DEMO_GUIDE.md` (EN & zh-TW)
- **Location:** `docs/project/MODE2_DEMO_GUIDE.md:152-161` and `docs/zh-TW/MODE2_DEMO_GUIDE.md:155-164`
- **Why:** `fact error vs code` — In `src/findsee/app/main.py:717-795`, `python -m findsee.app` defaults to `--mode1 local` (Small Fused + synonym prompts, auto-downloading ~380 MB weights on first start), NOT the demo stub backend. Running `python -m findsee.app --no-launch` without `--mode1 demo` now initializes `Detector(download_weights=True, ...)` instead of doing a weight-free smoke check. Also omits Mode 2's short-video frame grab (`src/findsee/app/main.py:271-279`).
- **Current text (`docs/project/MODE2_DEMO_GUIDE.md:152-161`):**
  > Runs the unified Gradio 6 web shell combining Mode 1 (question / boxed sighting + demo stub backend) with the one-click `"放大看"` ROI handoff into Mode 2 (image upload, preset selector + parameter sliders, and medication-safe PP-OCR read-out with `「僅供參考，以藥師說明為準」`).
  >
  > ```powershell
  > $env:PYTHONPATH = "src;."
  > # Build and launch locally on http://127.0.0.1:7860:
  > conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860
  >
  > # Headless smoke check (builds gr.Blocks without starting the HTTP server):
  > conda run -n findsee --no-capture-output python -m findsee.app --no-launch
  > ```
- **Proposed replacement (`docs/project/MODE2_DEMO_GUIDE.md:152-161`):**
  > Runs the unified Gradio 6 web UI combining Mode 1 (local photo/short-video detection, **我的物品** registration, and boxed sightings by default; pass `--mode1 demo` for the offline stub without weights) with the one-click `"放大看"` ROI handoff into Mode 2 (image upload or short-video frame grab, vision profile selector + sliders, and medication-safe PP-OCR output with `「僅供參考，以藥師說明為準」`).
  >
  > ```powershell
  > $env:PYTHONPATH = "src;."
  > # Build and launch locally on http://127.0.0.1:7860 (defaults to --mode1 local; downloads ~380 MB weights on first start):
  > conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860
  >
  > # Offline weight-free headless smoke check (builds gr.Blocks without starting the HTTP server):
  > conda run -n findsee --no-capture-output python -m findsee.app --mode1 demo --no-launch
  > ```
- **Current text (`docs/zh-TW/MODE2_DEMO_GUIDE.md:155-164`):**
  > 啟動整合式 Gradio 6 網頁外殼，結合 Mode 1（提問／框選偵測結果與展示用替代後端）與一鍵 `"放大看"` ROI 交接至 Mode 2（圖片上傳、視覺模式選擇器與參數滑桿，以及附帶 `「僅供參考，以藥師說明為準」` 的用藥安全 PP-OCR 朗讀／辨識輸出）。
  >
  > ```powershell
  > $env:PYTHONPATH = "src;."
  > # Build and launch locally on http://127.0.0.1:7860:
  > conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860
  >
  > # Headless smoke check (builds gr.Blocks without starting the HTTP server):
  > conda run -n findsee --no-capture-output python -m findsee.app --no-launch
  > ```
- **Proposed replacement (`docs/zh-TW/MODE2_DEMO_GUIDE.md:155-164`):**
  > 啟動整合式 Gradio 6 網頁介面，結合 Mode 1（預設 `--mode1 local` 本機照片／短影片偵測、「我的物品」登記與框選查詢；不需下載權重時請加 `--mode1 demo`）與一鍵「放大看」ROI 交接至 Mode 2（圖片上傳或從短影片擷取畫面、視覺模式選擇器與參數滑桿，以及附帶「僅供參考，以藥師說明為準」的用藥安全 PP-OCR 文字辨識輸出）。
  >
  > ```powershell
  > $env:PYTHONPATH = "src;."
  > # 本機啟動（http://127.0.0.1:7860；預設 --mode1 local，首次啟動會自動下載約 380 MB 模型權重）：
  > conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860
  >
  > # 離線無權重冒煙檢查（僅建構介面，不啟動伺服器也不下載權重）：
  > conda run -n findsee --no-capture-output python -m findsee.app --mode1 demo --no-launch
  > ```

---

### 6. Stale status, branch, test count, and "Part A planned" claims in `README.md` and `README.zh-TW.md`
- **Location:** `README.md:17-25, 44-45` and `README.zh-TW.md:22-35`
- **Why:** `fact error vs code`, `consistency`, `clarity` — Both READMEs still report `2026-12-01`, branch `part-d/app-shell`, `1094` tests, and claim `Part A (mode1/)` is "planned / remaining", directly contradicting their own Getting Started sections (which instruct visitors to use Mode 1 photo/video upload, demo scene, and My Items) and the current `part-a/mode1` tree (11 implemented modules in `src/findsee/mode1/`, `eval/eval_mode1_{detect,lastseen}.py`, `eval/mode1_ap.py`, `scripts/annotate_mode1.py`, `scripts/fetch_mode1_weights.py`, `1531 passed, 1 skipped` in `findsee` with torch).
- **Current text (`README.md:17-25`):**
  > > **Status (2026-12-01, branch `part-d/app-shell`):** Part C Mode 2 enhancement (`src/findsee/mode2/`), shared contracts (`src/findsee/types.py`, `src/findsee/config.py`), Part D Gradio 6.32.0 app shell with offline demo backend and `"放大看"` ROI handoff (`src/findsee/app/`), evaluation harness & diagnostics (`eval/`), `B-12`/`B-14` field kits (`scripts/build_manifest.py`, `scripts/prepare_legibility_kit.py`), `1094/1094` tests in conda env `findsee`, plus Mythos `R-1`/`V-1` and Astra `T-4` advisor reports are complete and verified. Part A (`mode1/`), Part B (`voice/`), pre-`B-12` `[ACK]` fixes & `USER` policy decisions, and consented real-photo collection (`B-12` / `B-14`) remain. Start with [`docs/project/PROPOSAL_REVIEW.md`](docs/project/PROPOSAL_REVIEW.md), [`docs/project/MODE2_DEMO_GUIDE.md`](docs/project/MODE2_DEMO_GUIDE.md), [`docs/project/B12_COLLECTION_GUIDE.md`](docs/project/B12_COLLECTION_GUIDE.md), and [`work/BACKLOG.md`](work/BACKLOG.md).
- **Proposed replacement (`README.md:17-25`, concise):**
  > > **Status (2026-12-14, branch `part-a/mode1`):** Mode 1 local photo/video detection, last-seen memory, and **我的物品** search (`src/findsee/mode1/`), Mode 2 enhancement (`src/findsee/mode2/`), the unified Gradio 6.32.0 app (`src/findsee/app/`), and evaluation/collection tools (`eval/`, `scripts/`) are implemented (`1531 passed, 1 skipped` in conda `findsee`). Remaining: Part B voice (`src/findsee/voice/`), team-shot evaluation photos (`B-01`, `B-12`), human legibility tests (`B-14`), and final slides. See [`PROGRESS.md`](PROGRESS.md) and [`work/BACKLOG.md`](work/BACKLOG.md).
- **Current text (`README.md:44-45`):**
  > | `src/findsee/` | package: `mode2/` (C), `app/` (D), shared `types.py` and `config.py` implemented; `mode1/` (A) and `voice/` (B) planned |
  > | `eval/`, `tests/`, `scripts/` | simulation, PP-OCR, legibility, dev-pilot, FPS/camera benchmarks, 1094 pytest cases, `B-12`/`B-14` kits (`build_manifest.py`, `prepare_legibility_kit.py`), helper scripts |
- **Proposed replacement (`README.md:44-45`):**
  > | `src/findsee/` | package: `mode1/` (A), `mode2/` (C), `app/` (D), `types.py`, and `config.py` implemented; `voice/` (B) planned |
  > | `eval/`, `tests/`, `scripts/` | Mode 1 & Mode 2 evaluation scripts, 1,530+ pytest cases, and collection/weight helpers (`annotate_mode1.py`, `fetch_mode1_weights.py`, `build_manifest.py`, `prepare_legibility_kit.py`) |
- **Current text (`README.zh-TW.md:22-35`):**
  > ## 目前開發進度（2026-12-01，`part-d/app-shell` 分支）
  > *(13-line bulleted Round 8 summary claiming `Part A (src/findsee/mode1/)` is pending and `1094 passed`)*
- **Proposed replacement (`README.zh-TW.md:22-35`, concise — matches `README.md`):**
  > ## 目前開發進度（2026-12-14，`part-a/mode1` 分支）
  >
  > - **已完成：** Mode 1 本機照片／短影片偵測、記憶庫與「我的物品」個人比對（`src/findsee/mode1/`）、Mode 2 低視能影像增強（`src/findsee/mode2/`）、Gradio 6.32.0 整合網頁介面（`src/findsee/app/`），以及評估與資料蒐集工具（`eval/`、`scripts/`）；`conda` 環境 `findsee` 測試 `1531 passed, 1 skipped`。
  > - **待完成：** Part B 語音模組（`src/findsee/voice/`）、團隊自拍實測照片（`B-01`、`B-12`）、真人可讀性測試（`B-14`）與期末簡報定稿（詳見 [PROGRESS.md](PROGRESS.md) 與 [work/BACKLOG.md](work/BACKLOG.md)）。

---

### 7. Outdated `ARCHITECTURE.md` (EN & zh-TW): 11 missing files in package layout, wrong auto-download behaviour, and stale Mode 1/2 UI prose
- **Location:** `docs/project/ARCHITECTURE.md:21-25, 58-98, 131-133, 146-149` and `docs/zh-TW/ARCHITECTURE.md:8, 12, 14, 42-82, 110-112, 125`
- **Why:** `fact error vs code`, `language`, `consistency`
  1. **Package layout omits 11 implemented files:** `src/findsee/mode1/` has `__init__.py`, `__main__.py`, `backend.py`, `personal.py`, `personal_ui.py`, `scene.py`, `ui.py`, `weights.py` (only `capture.py`, `detect.py`, `memory.py` are listed); `src/findsee/app/` has `video.py` and `viewer.js`; `eval/` has `mode1_ap.py`.
  2. **Wrong startup weight behaviour (`EN L23`, `zh-TW L12`):** Claims local mode "reports missing weights as an error" (`缺少權重時會報錯` — also Mainland term `報錯`). In `src/findsee/app/main.py:780-794`, `Detector(download_weights=True, ...)` automatically downloads missing weights (SHA-256 verified) on first start, and only reports an error if offline or verification fails.
  3. **Missing current Mode 1 CLI flags & features (`EN L21-24`, `zh-TW L12`):** Omits `--mode1-model` (`small`), `--mode1-ranking` (`fused` with CLIP), `--mode1-rescue` (`on`), `--mode1-prompts` (`synonyms` with fused), **我的物品** personal registration, **載入示範場景**, and **精細偵測並儲存** (`detailed=True`).
  4. **Self-contradicting offline-only summary (`EN L146`, `zh-TW L125`) & old UI labels:** Still says "The Gradio app shows a boxed offline Mode 1 sighting" (`顯示已框選的離線模式一目擊影像`) and quotes old Mode 2 UI labels (`降噪方式`, `藍光增益`) instead of `去除雜訊`, `減黃補償（白內障適用）`. Also `zh-TW L8` uses `登錄時間`/`只登錄最佳一張` and `zh-TW L14` uses `按下增強後` (button is `增強影像`).
- **Current text (`docs/project/ARCHITECTURE.md:21-24`):**
  > Run `python -m findsee.app` for the local photo and video index. The CLI defaults to `--mode1 local` (user decision 2026-12-13, temporary for team demo testing). Use `python -m findsee.app --mode1 demo` for built-in examples without weights. Local mode loads both weights at startup, refuses `--share` and reports missing weights as an error. Startup reports the requested and effective backend.
- **Proposed replacement (`docs/project/ARCHITECTURE.md:21-24`):**
  > Run `python -m findsee.app` for the local photo/video index, demo scene loader (**載入示範場景**), detailed scan (**精細偵測並儲存**), and **我的物品** personal-item search. The CLI defaults to `--mode1 local` with Small Fused ranking and synonym prompts (`--mode1-model small --mode1-rescue on --mode1-ranking fused --mode1-prompts synonyms`; temporary team demo default, user decision 2026-12-13). Use `python -m findsee.app --mode1 demo` for built-in examples without weights. Local mode downloads missing weights automatically on first start (SHA-256 verified, ~380 MB), refuses `--share`, and stops with an error if weights are unavailable or fail verification. Startup prints the effective backend and Mode 1 options.
- **Current text (`docs/zh-TW/ARCHITECTURE.md:12`):**
  > 依使用者於 2026-12-13 的決定，為方便團隊展示測試，`python -m findsee.app` 暫時預設使用 `--mode1 local` 的本機照片與影片索引。執行 `python -m findsee.app --mode1 demo` 可使用不需權重的離線示範。本機模式啟動時載入兩個模型，缺少權重時會報錯，且禁止 `--share`。啟動時會顯示要求及實際使用的後端。
- **Proposed replacement (`docs/zh-TW/ARCHITECTURE.md:12`):**
  > 依使用者於 2026-12-13 的決定，為方便團隊展示測試，`python -m findsee.app` 暫時預設使用 `--mode1 local`（搭配 Small Fused 排序與同義詞提示詞：`--mode1-model small --mode1-rescue on --mode1-ranking fused --mode1-prompts synonyms`），提供本機照片／短影片偵測、「載入示範場景」、「精細偵測並儲存」與「我的物品」個人比對。執行 `python -m findsee.app --mode1 demo` 可使用不需權重的離線示範。本機模式首次啟動會自動下載缺少的權重檔（約 380 MB，經 SHA-256 驗證），離線或驗證失敗時才會回報錯誤，且禁止 `--share`。啟動時會顯示要求與實際使用的後端及模式一選項。
- **Proposed package layout additions (`docs/project/ARCHITECTURE.md:58-98` & `docs/zh-TW/ARCHITECTURE.md:42-82`):**
  ```text
    mode1/               # Part A
      __init__.py        # public Mode 1 exports
      __main__.py        # python -m findsee.mode1 (local viewer + optional --camera / --interval-seconds)
      backend.py         # LocalBackend (photo/video indexing, still-frame reuse, history browse, queries)
      capture.py         # take_snapshot(), save_web_frame(), read_snapshot()
      detect.py          # Detector (YOLO-World + CLIP rescue/fused ranking/synonym prompts)
      memory.py          # MemoryStore (SQLite WAL + JPEG retention and orphan pruning)
      personal.py        # PersonalItems (local close-up registration & ORB/color matching)
      personal_ui.py     # "我的物品" Gradio accordion panel
      scene.py           # index_demo_scene() for "載入示範場景"
      ui.py              # Mode 1 local photo/video/history Gradio panel
      weights.py         # SHA-256 verified Mode 1 weight manifest & download helper
  ```
  Plus under `app/`: `video.py` (Mode 2 short-video still extractor) and `viewer.js` (browser zoom/pan controls), and under `eval/`: `mode1_ap.py` (pooled/macro AP50 comparison on E0 fixtures).
- **Current text (`docs/zh-TW/ARCHITECTURE.md:125`):**
  > Gradio 應用程式會顯示已框選的離線模式一目擊影像。按下「放大看」會切換至模式二，並帶入原始目擊裁切圖與其增強結果。模式二亦可載入內建範例或接收使用者上傳影像，提供白內障與黃斑部病變預設組，以及縮放、CLAHE 截斷上限、銳化強度、顯示模式、降噪方式與藍光增益等控制項。用藥免責聲明於模式二中常駐顯示，並隨附於所有 OCR 輸出文字。
- **Proposed replacement (`docs/zh-TW/ARCHITECTURE.md:125`):**
  > Gradio 應用程式會顯示已框選的模式一目擊影像（預設使用本機模式一後端，`--mode1 demo` 則使用離線示範）。按下「放大看」會切換至模式二，並帶入原始目擊裁切圖與其增強結果。模式二亦可載入示範藥袋、上傳圖片或從短影片擷取畫面，提供白內障與老年性黃斑部病變視覺模式，以及放大倍率、對比度、字體銳利化、顯示模式、去除雜訊與減黃補償（白內障適用）等控制項。用藥安全提示於模式二中常駐顯示，並隨附於所有 OCR 輸出文字。
  *(Mirror the same factual update to `docs/project/ARCHITECTURE.md:146-149`.)*

---

### 8. `MODE1_PHOTO_GUIDE.md` missing from all three doc indexes + wrong file count (`14 份` vs 16)
- **Location:** `README.md:29-48`, `README.zh-TW.md:41-61`, `docs/zh-TW/README.md:15, 27-34, 45-62`
- **Why:** `fact error vs code`, `consistency` — `docs/project/` contains **16** markdown files (`MODE1_PHOTO_GUIDE.md` and `B12_COLLECTION_GUIDE.md` plus the original 14), and `docs/zh-TW/` mirrors all 16 plus `README.md` and `REPO_GUIDE.md` (= 18 files). None of the three index pages lists `MODE1_PHOTO_GUIDE.md`, and both `README.zh-TW.md:41` and `docs/zh-TW/README.md:45` still claim `14 份`. `docs/zh-TW/README.md:15` also still says `（part-d/app-shell）`.
- **Current text (`docs/zh-TW/README.md:15, 45-48`):**
  > - **[繁體中文入口 (README.zh-TW.md)](../../README.zh-TW.md)** — 專題目標、Mode 1 與 Mode 2 介紹、目前完成進度（`part-d/app-shell`）與啟動方式。
  > ...
  > ## 全部繁體中文鏡像清單（對應 `docs/project/` 14 份原檔）
  >
  > - 新增鏡像：**[B12_COLLECTION_GUIDE.md](B12_COLLECTION_GUIDE.md)** ← [英文原版](../project/B12_COLLECTION_GUIDE.md)（B-12 實地資料蒐集與清單建置操作指南）
- **Proposed replacement (`docs/zh-TW/README.md:15, 29, 45-48`):**
  - Line 15: replace `（part-d/app-shell）` with `（part-a/mode1）`.
  - Under `### 3. 操作 Demo、實測評估與修改簡報`, add:
    `- **[模式一拍照與框選指南 (MODE1_PHOTO_GUIDE.md)](MODE1_PHOTO_GUIDE.md)** — B-01 團隊自拍七類目標物品構圖規範、隱私檢查、場次切分與框選／評估指令。`
  - Line 45: change heading to `## 全部繁體中文鏡像清單（對應 \`docs/project/\` 16 份原檔）` and merge both `MODE1_PHOTO_GUIDE.md` and `B12_COLLECTION_GUIDE.md` cleanly into the numbered list `1..16`.
  - Add a matching row for `MODE1_PHOTO_GUIDE.md` in `README.md` (Repository map) and update `README.zh-TW.md:41` (`16 份`, or trim the duplicate table — see Finding #23 `Decision: USER`).

---

### 9. Heavily stale `docs/zh-TW/REPO_GUIDE.md` (`2026-12-01`, `part-d/app-shell`, `mode1/` unimplemented, `1094` tests, `P-1/P-2/P-5` pending)
- **Location:** `docs/zh-TW/REPO_GUIDE.md:10, 14-18, 34`
- **Why:** `fact error vs code`, `consistency` — Multiple factual contradictions against the current repository:
  - `L10`: says `2026-12-01（part-d/app-shell 分支）`.
  - `L14`: claims `mode1/（Part A）... 待實作` (actually 11 modules implemented).
  - `L15`: claims `eval_mode1_detect.py 與 eval_voice.py 待 Part A/B 完成後補上` (`eval_mode1_detect.py`, `eval_mode1_lastseen.py`, and `mode1_ap.py` are implemented; only `eval_voice.py` is pending).
  - `L16`: omits `tests/mode1/` and says `共 1094 項` (actually `1531 passed, 1 skipped` on `part-a/mode1`).
  - `L17`: omits `annotate_mode1.py` and `fetch_mode1_weights.py`.
  - `L18`: omits `data/private/`.
  - `L34`: claims `P-1–P-5 為提議、待指派` (`P-1`, `P-2`, `P-5` are `DONE` in `work/BACKLOG.md:56-60`).
- **Proposed replacement (`docs/zh-TW/REPO_GUIDE.md:10, 14-18, 34`):**
  - `L10`: `下表對應各目錄底下的 \`README.md\` 內容，並反映截至 **2026-12-14（\`part-a/mode1\` 分支）** 的實際程式碼狀態：`
  - `L14`: `專案主套件。目前 **\`mode1/\`（Part A 偵測、記憶庫、短影片、示範場景與「我的物品」）**、**\`mode2/\`（Part C 完整管線與即時模式）**、**\`app/\`（Part D Gradio 6.32.0 統一介面與控制器）**、共用 **\`types.py\`** 與 **\`config.py\`** 已實作；**\`voice/\`（Part B）** 依 [ARCHITECTURE.md](ARCHITECTURE.md) 規格待實作。`
  - `L15`: add `eval_mode1_detect.py`、`eval_mode1_lastseen.py`、`mode1_ap.py` to the implemented list; change tail to `僅 \`eval_voice.py\` 待 Part B 完成後補上。`
  - `L16`: add `tests/mode1/` and update count to `目前全套測試逾 1,530 項（\`part-a/mode1\` 為 \`1531 passed, 1 skipped\`）。`
  - `L17`: add `annotate_mode1.py`（Mode 1 框選與合併工具）、`fetch_mode1_weights.py`（Mode 1 套件檢查與權重驗證下載）.
  - `L18`: add `private/`（真實藥袋標準答案伴隨檔與由 `data/raw/` 衍生之影像，受 `.gitignore` 忽略）.
  - `L34`: replace `P-1–P-5 為提議、待指派` with `P-1`、`P-2`、`P-5` 已完成，`P-3`、`P-4` 待指派.

---

### 10. EN vs zh-TW drift & missing `--write-record` in `B12_COLLECTION_GUIDE.md` Step 5
- **Location:** `docs/project/B12_COLLECTION_GUIDE.md:189-202` vs `docs/zh-TW/B12_COLLECTION_GUIDE.md:191-201`
- **Why:** `fact error vs code`, `consistency` — In the English guide, Step 5 runs `--condition amd --preset amd --tier E1` and `--condition cataract --preset cataract --tier E1` **without `--write-record`**, so no JSON record is written into `work/results/` for Step 6 (`eval/dev_pilot.py --input work/results/<your_dev_amd_record>.json`)! Meanwhile, the zh-TW guide runs `--condition amd --denoisers 'median,bilateral' --tier E1 --write-record` (with `--write-record`, omitting `cataract`). Both guides should agree and include `--write-record` (and note `--variant` if passing a multi-denoiser record to `dev_pilot.py`).
- **Current text (`docs/project/B12_COLLECTION_GUIDE.md:189-201`):**
  ```powershell
  python eval/eval_mode2_ocr.py `
    --manifest data/manifests/split.csv `
    --split dev `
    --condition amd `
    --preset amd `
    --tier E1

  python eval/eval_mode2_ocr.py `
    --manifest data/manifests/split.csv `
    --split dev `
    --condition cataract `
    --preset cataract `
    --tier E1
  ```
- **Proposed replacement (`docs/project/B12_COLLECTION_GUIDE.md:189-201`):**
  ```powershell
  python eval/eval_mode2_ocr.py `
    --manifest data/manifests/split.csv `
    --split dev `
    --condition amd `
    --preset amd `
    --tier E1 `
    --write-record

  python eval/eval_mode2_ocr.py `
    --manifest data/manifests/split.csv `
    --split dev `
    --condition cataract `
    --preset cataract `
    --tier E1 `
    --write-record
  ```
  *(And align `docs/zh-TW/B12_COLLECTION_GUIDE.md:194-201` to include both the baseline `amd`/`cataract` `--write-record` run and, if sweeping `'median,bilateral'`, note `--variant <key>` when feeding a multi-variant record to `eval/dev_pilot.py`.)*

---

### 11. Misleading zh-TW mistranslation: `sidecar` translated as `側錄檔` ("covert recording")
- **Location:** `docs/zh-TW/B12_COLLECTION_GUIDE.md:50, 52, 150`, `docs/zh-TW/DATA_POLICY.md:12, 23, 28`, `docs/zh-TW/EVALUATION_PROTOCOL.md:28`
- **Why:** `language`, `clarity` — In Taiwan Traditional Chinese, `側錄` means covert/side audio, video, or screen recording — the exact opposite of a privacy-isolating companion JSON file (`--ground-truth-sidecar`). Using `側錄檔` inside `DATA_POLICY.md` and `B12_COLLECTION_GUIDE.md` will confuse or alarm teachers, TAs, and teammates.
- **Current text (examples):**
  - `docs/zh-TW/DATA_POLICY.md:23`: `| data/private/ | 真實藥袋標準答案側錄檔及由 data/raw/ 衍生之視覺影像 | **否** |`
  - `docs/zh-TW/B12_COLLECTION_GUIDE.md:50`: `- **原始照片與側錄檔存放位置**：`
  - `docs/zh-TW/EVALUATION_PROTOCOL.md:28`: `（真實藥袋則以 data/private/ 側錄檔保存）`
- **Proposed replacement:** Replace every occurrence of `側錄檔` (and `私有側錄檔`) with `伴隨對照檔` or `外掛對照檔（sidecar）` (e.g., `真實藥袋標準答案伴隨檔（sidecar）`, `原始照片與伴隨對照檔存放位置`, `私密伴隨對照檔`).

---

### 12. Garbled zh-TW translation in `docs/zh-TW/DATA_POLICY.md:21`
- **Location:** `docs/zh-TW/DATA_POLICY.md:21`
- **Why:** `language`, `clarity` — Translates `sanitized original photos and recordings` (`docs/project/DATA_POLICY.md:27`) as `已清除 EXIF 之中繼資料原始照片與錄音檔`, which reads ungrammatically as "metadata original photos whose EXIF was cleared".
- **Current text:**
  > | `data/raw/<session>/` | 已清除 EXIF 之中繼資料原始照片與錄音檔 | **否**（`.gitignore`） |
- **Proposed replacement:**
  > | `data/raw/<session>/` | 已清除 EXIF 等中繼資料的原始照片與錄音檔 | **否**（`.gitignore`） |

---

### 13. Misleading zh-TW translation: `OCR read-out` translated as `OCR 朗讀輸出`
- **Location:** `docs/zh-TW/MODE2_DEMO_GUIDE.md:155`, `docs/zh-TW/B12_COLLECTION_GUIDE.md:38`, `docs/zh-TW/DATA_POLICY.md:39`
- **Why:** `fact error vs code`, `language` — Mode 2 has NO text-to-speech (`朗讀`, reading aloud); it only displays PP-OCR recognized text on screen (`AppController.enhance_mode2(..., run_ocr=True)` / `findsee.mode2 photo --ocr`). In English, "OCR read-out" means displayed text readout, not audio speech.
- **Current text:**
  - `docs/zh-TW/MODE2_DEMO_GUIDE.md:155`: `...的用藥安全 PP-OCR 朗讀／辨識輸出`
  - `docs/zh-TW/B12_COLLECTION_GUIDE.md:38`: `應用程式中所有 OCR 朗讀輸出皆強制附帶「僅供參考，以藥師說明為準」`
  - `docs/zh-TW/DATA_POLICY.md:39`: `應用程式中任何 OCR 朗讀輸出皆須附帶標示「僅供參考，以藥師說明為準」`
- **Proposed replacement:**
  - `docs/zh-TW/MODE2_DEMO_GUIDE.md:155`: `...的用藥安全 PP-OCR 文字辨識輸出`
  - `docs/zh-TW/B12_COLLECTION_GUIDE.md:38`: `應用程式中所有 OCR 文字辨識輸出皆強制附帶「僅供參考，以藥師說明為準」`
  - `docs/zh-TW/DATA_POLICY.md:39`: `應用程式中任何 OCR 文字辨識輸出皆須附帶標示「僅供參考，以藥師說明為準」`

---

### 14. Stale status, test count (`885`), and unverified Part A / UI notes in `ENVIRONMENT.md` (EN & zh-TW)
- **Location:** `docs/project/ENVIRONMENT.md:3-6, 39-40, 50, 96` and `docs/zh-TW/ENVIRONMENT.md:6-7, 28, 38, 83`
- **Why:** `fact error vs code`, `consistency` — Header says `updated 2026-12-01` and machine table says `885/885 Round 7 tests`, while line 13 already documents the `2026-12-12` Part A verification (`torch==2.15.0+cpu`, `torchvision==0.29.2+cpu`, `ultralytics==8.4.235`, `CLIP`). Line 40 still says "confirm remaining Part A / B / UI wheels" and line 50 still says `gradio or streamlit` despite `D6` confirming `gradio==6.32.0`.
- **Current text (`docs/project/ENVIRONMENT.md:3, 40, 50`):**
  - `L3`: `**Status: partially verified (updated 2026-12-01; Part C + eval/ / PP-OCR + Part D gradio==6.32.0 pinned in requirements.txt).**`
  - `L40`: `(wheels exist on Windows, macOS, and Linux; confirm remaining Part A / B / UI wheels when installing).`
  - `L50`: `| D | gradio or streamlit; paddlepaddle + paddleocr ... |`
- **Proposed replacement (`docs/project/ENVIRONMENT.md:3, 40, 50` + matching zh-TW `L6, 28, 38` + machine table `L96`/`L83`):**
  - `L3`: `**Status: verified for Parts A, C, and D (updated 2026-12-14; Part C + eval/ + Part D gradio==6.32.0 pinned in requirements.txt; Part A CPU detector verified 2026-12-12).**`
  - `L40`: `(wheels exist on Windows, macOS, and Linux; confirm remaining Part B ASR/VLM/TTS wheels when installing).`
  - `L50`: `| D | gradio (confirmed gradio==6.32.0, D6); paddlepaddle + paddleocr ... |`
  - Machine table `L96` / `L83`: append Part A (`torch==2.15.0+cpu`, `torchvision==0.29.2+cpu`, `ultralytics==8.4.235`, `CLIP`) and update verified date/test count (`2026-12-13`, `1531 passed, 1 skipped`).

---

### 15. Slightly stale Mode 1 microphone visibility statement in `DATA_POLICY.md` (EN & zh-TW)
- **Location:** `docs/project/DATA_POLICY.md:43-44` and `docs/zh-TW/DATA_POLICY.md:34`
- **Why:** `fact error vs code` — `src/findsee/app/main.py:171` sets `visible=not active_controller.is_stub and getattr(active_controller.backend, "supports_audio", True)`, and `LocalBackend.supports_audio = False` (`src/findsee/mode1/backend.py:78`). Thus the microphone input is hidden in BOTH the offline stub demo AND local Mode 1 until Part B is wired.
- **Current text (`docs/project/DATA_POLICY.md:43-44`):**
  > ...and hides the Mode 1 microphone input while running the offline stub demo.
- **Proposed replacement (`docs/project/DATA_POLICY.md:43-44`):**
  > ...and hides the Mode 1 microphone input whenever the active backend does not support audio (both the offline stub demo and local Mode 1 before Part B is wired).
- **Current text (`docs/zh-TW/DATA_POLICY.md:34`):**
  > ...且於離線示範模式下隱藏模式一麥克風輸入元件。
- **Proposed replacement (`docs/zh-TW/DATA_POLICY.md:34`):**
  > ...且於後端尚未支援語音時（包含離線示範模式與 Part B 接入前的本機模式一）隱藏模式一麥克風輸入元件。

---

### 16. Remaining WebUI zh-TW inconsistency (test-safe): `已登錄` in `src/findsee/mode1/scene.py:38`
- **Location:** `src/findsee/mode1/scene.py:38`
- **Why:** `consistency`, `language` — Commit `59f1d07` removed `登錄` from `ui.py` and `backend.py:320` in favour of `儲存`/`上傳`, and noted `scene.py:38` as a skipped follow-up (`change_log/2026-12-13_16-55_part-a-webui-zh-tw-wording.md:101`). Verified against `tests/mode1/test_scene.py:57-58` (only asserts `"5" in status`, labels, and `("?", "？", "哪")`): changing `已登錄` to `已載入` matches the button label `載入示範場景` and breaks zero tests.
- **Current text (decoded):**
  > `已登錄 {len(captures)} 張示範照片。偵測結果：{found}。`
- **Proposed replacement (pure ASCII `\uXXXX` in file):**
  > `已載入 {len(captures)} 張示範照片。偵測結果：{found}。`
  > (`f"\u5df2\u8f09\u5165 {len(captures)} \u5f35\u793a\u7bc4\u7167\u7247\u3002\u5075\u6e2c\u7d50\u679c\uff1a{found}\u3002"`)

---

### 17. Remaining elder-facing WebUI consistency polish (`本機` / `個資` / `參考照` / numerals)
- **Location:** `src/findsee/app/main.py:275`, `src/findsee/mode1/ui.py:24`, `src/findsee/mode1/personal_ui.py:25, 29`
- **Why:** `language`, `consistency`, `clarity` — In `59f1d07`, Mode 1 privacy notices (`ui.py:84-85, 140-142`, `personal_ui.py:37`) were modernized to plain elder-friendly Taiwan wording (`這台電腦`, `個人資料`), and reference slots were renamed `參考照片 {i}` (`personal_ui.py:32`). Four neighbouring strings were missed:
  1. `src/findsee/app/main.py:275`:
     - **Current:** `影片會暫存在本機。請勿上傳人臉或個資。選取時間後擷取一張影像，再按「增強影像」。`
     - **Proposed:** `影片只會暫存在這台電腦。請勿上傳人臉或個人資料。選取時間後擷取一張影像，再按「增強影像」。`
  2. `src/findsee/mode1/ui.py:24`:
     - **Current:** `將示範照片加入本機紀錄，再試著提問。`
     - **Proposed:** `將示範照片加入這台電腦的紀錄，再試著提問。`
  3. `src/findsee/mode1/personal_ui.py:25`:
     - **Current:** `先登記物品，再上傳場景照片並儲存。參考照不算找東西的紀錄。`
     - **Proposed:** `先登記物品，再上傳場景照片並儲存。參考照片不算找東西的紀錄。`
  4. `src/findsee/mode1/personal_ui.py:29`:
     - **Current:** `上傳一至三張不同角度的近照，讓物品盡量佔滿畫面。請勿包含人物或個資。`
     - **Proposed:** `上傳 1 至 3 張不同角度的近照，讓物品盡量佔滿畫面。請勿包含人物或個人資料。` *(Aligns numeral style with `L64` `至少 1 張` and `main.py:217` `最近 5 張`, and `個人資料` with `ui.py:84, 142`.)*
- *(Note: all 4 files must remain pure 7-bit ASCII with `\uXXXX` escapes.)*

---

### 18. Minor WebUI strings currently pinned by unit tests (`照片登錄`, `已登記` missing `。`)
- **Location:** `src/findsee/mode1/backend.py:263` and `src/findsee/mode1/personal_ui.py:65, 76`
- **Why:** `consistency` —
  - `backend.py:263` still displays `照片登錄` in the sightings table `來源` column (inconsistent with `上傳`/`儲存` elsewhere), **pinned by `tests/mode1/test_web.py:69, 91, 92`**.
  - `personal_ui.py:65` (`已登記`) and `L76` (`已刪除登記`) omit the trailing `。` used by every other status message in `main.py` and `ui.py`; `L65` is **pinned by `tests/mode1/test_personal.py:94`** (`saved[1].endswith("已登記")`).
- **Proposed replacement (only if updating the pinned tests in the same commit):**
  - `backend.py:263`: `照片登錄` → `照片上傳` (update `tests/mode1/test_web.py:69, 91, 92`).
  - `personal_ui.py:65, 76`: `已登記` → `已登記。`, `已刪除登記` → `已刪除登記。` (update `tests/mode1/test_personal.py:94`).

---

### 19. Taiwan zh-TW punctuation & terminology cleanups in `docs/zh-TW/MODE2_DEMO_GUIDE.md` and `docs/zh-TW/README.md`
- **Location:** `docs/zh-TW/MODE2_DEMO_GUIDE.md:1, 6, 65, 90, 153, 155, 170` and `docs/zh-TW/README.md:29, 33`
- **Why:** `language`, `consistency`
  1. **ASCII quotes around Chinese UI button (`"放大看"`):** `MODE2_DEMO_GUIDE.md:6, 65, 155` and `docs/zh-TW/README.md:29` write `` `"放大看"` `` instead of Taiwan corner brackets `「放大看」` (note `MODE2_DEMO_GUIDE.md:48, 155` already use `「僅供參考，以藥師說明為準」`!).
  2. **`評測` vs `評估`:** `MODE2_DEMO_GUIDE.md:1, 6, 90, 170` uses Mainland-leaning `評測`, whereas `README.zh-TW.md:52`, `docs/zh-TW/README.md:29`, and `docs/zh-TW/EVALUATION_PROTOCOL.md` consistently use `評估`.
  3. **`應用程式外殼` / `網頁外殼`:** Literal calque of "app shell" (`MODE2_DEMO_GUIDE.md:153, 155`, `README.zh-TW.md:29`, `docs/zh-TW/ARCHITECTURE.md:6, 20`); more natural Taiwan phrasing is `整合網頁介面` (or `網頁主介面`).
  4. **`填空模板` (`docs/zh-TW/README.md:33`):** `模板` is Mainland-influenced; the very same line already uses the Taiwan term `範本` (`USR 範本`).
- **Proposed replacements:**
  - `` `"放大看"` `` → `「放大看」`
  - `評測` → `評估` (in `MODE2_DEMO_GUIDE.md`, and optionally `MODE2_EVAL_BRIEF.md:1,6` / `RESEARCH_ADVISOR*.md`)
  - `應用程式外殼` / `網頁外殼` → `整合網頁介面`
  - `docs/zh-TW/README.md:33`: `填空模板` → `填空範本`

---

### 20. Mainland-leaning technical vocabulary (`本地`, `拉取請求`) & redundant `個人個資` across `docs/zh-TW/` and `README.zh-TW.md`
- **Location:**
  - `本地` → `本機`: `docs/zh-TW/WORK_SPLIT.md:36`, `docs/zh-TW/EVALUATION_PROTOCOL.md:41`, `docs/zh-TW/PROPOSAL_REVIEW.md:21, 57, 86`, `docs/zh-TW/RESEARCH_ADVISOR_GEMINI.md:84`
  - `拉取請求（PR）` → `Pull Request（PR）`: `docs/zh-TW/WORK_SPLIT.md:73`, `docs/zh-TW/ORCHESTRATION_METHOD.md:40`
  - `個人個資` → `個人資料`: `README.zh-TW.md:113`
- **Why:** `language`, `consistency` — In Taiwan IT zh-TW, `本機` ("local machine/model") is standard and already used across `ENVIRONMENT.md`, `DATA_POLICY.md`, `ARCHITECTURE.md`, `B12_COLLECTION_GUIDE.md`, and `MODE1_PHOTO_GUIDE.md`; `拉取請求` is a Mainland calque (Taiwan teams use `Pull Request（PR）`); `個人個資` in `README.zh-TW.md:113` repeats `個人` ("personal personal-info").
- **Current text (`README.zh-TW.md:113`):**
  > > **安全提醒：** 切勿將 `.env`、`data/raw/` 原始照片／錄音、下載的模型權重，或含有人臉與個人個資之影像提交至 Git（詳見 [DATA_POLICY.md](docs/zh-TW/DATA_POLICY.md)）。
- **Proposed replacement (`README.zh-TW.md:113`):**
  > > **安全提醒：** 切勿將 `.env`、`data/raw/` 原始照片／錄音、下載的模型權重，或含有人臉與個人資料的影像提交至 Git（詳見 [DATA_POLICY.md](docs/zh-TW/DATA_POLICY.md)）。
- *(Note on `降噪`: per `change_log/2026-12-13_16-55_part-a-webui-zh-tw-wording.md:133`, `降噪` was deliberately left in technical DSP docs while WebUI labels use `去除雜訊`. Only `docs/zh-TW/ARCHITECTURE.md:125`, which describes the WebUI controls, needs `去除雜訊` — covered in Finding #7.)*

---

### 21. `docs/zh-TW/MODE1_PHOTO_GUIDE.md:49` spacing before `%` + clarifying `eval_mode1_detect.py` vs app defaults
- **Location:** `docs/zh-TW/MODE1_PHOTO_GUIDE.md:49, 92` and `docs/project/MODE1_PHOTO_GUIDE.md:117-118`
- **Why:** `language`, `clarity`
  1. `docs/zh-TW/MODE1_PHOTO_GUIDE.md:49` writes `60 %` and `40 %` with a space before `%` (copied from English), unlike `docs/zh-TW/EVALUATION_PROTOCOL.md:20` (`60%`, `40%`).
  2. `MODE1_PHOTO_GUIDE.md:118` / `docs/zh-TW/MODE1_PHOTO_GUIDE.md:92` says `compares the optional CLIP label re-check, which is off by default` (`比較預設關閉的 CLIP 標籤複查`). That is accurate for `eval/eval_mode1_detect.py` (`--verify none` default), which also supports `rescue` and `clip+rescue`, while `python -m findsee.app` defaults to Small Fused + synonyms. Adding two words ("in this evaluation script") prevents teammates from misreading it as the app's default.
- **Current text (`docs/zh-TW/MODE1_PHOTO_GUIDE.md:49`):**
  > - 分組**以場次為單位，不以單張照片為單位**，避免相似照片同時出現在兩組：約 **60 % 的場次為 `dev`，40 % 為 `test`**（`EVALUATION_PROTOCOL.md`）。
- **Proposed replacement (`docs/zh-TW/MODE1_PHOTO_GUIDE.md:49`):**
  > - 分組**以場次為單位，不以單張照片為單位**，避免相似照片同時出現在兩組：約 **60% 的場次為 `dev`，40% 為 `test`**（`EVALUATION_PROTOCOL.md`）。
- **Current text (`docs/zh-TW/MODE1_PHOTO_GUIDE.md:92`):**
  > 第一行得到目前門檻（0.30）下各物品的 E1 召回率與精確率，以及門檻掃描；第二行比較預設關閉的 CLIP 標籤複查。
- **Proposed replacement (`docs/zh-TW/MODE1_PHOTO_GUIDE.md:92`):**
  > 第一行得到目前門檻（0.30）下各物品的 E1 召回率與精確率，以及門檻掃描；第二行比較此評估腳本中預設關閉的 CLIP 標籤複查（亦可測試 `--verify rescue` 或 `--verify clip+rescue`；註：網頁 App 預設改採 Small Fused 排序）。

---

### 22. Missing 7th checklist item in `docs/zh-TW/B12_COLLECTION_GUIDE.md` §1.2 & stale `work/BACKLOG.md` / research charter statuses
- **Location:**
  - `docs/zh-TW/B12_COLLECTION_GUIDE.md:30-36` vs `docs/project/B12_COLLECTION_GUIDE.md:27-35`
  - `work/BACKLOG.md:24, 36` (`B-01`, `B-13`)
  - `docs/project/RESEARCH_ADVISOR_CODEX.md:68` & `docs/zh-TW/RESEARCH_ADVISOR_CODEX.md:68`
  - `docs/project/RESEARCH_ADVISOR_GEMINI.md:78` & `docs/zh-TW/RESEARCH_ADVISOR_GEMINI.md:78`
- **Why:** `consistency`, `fact error vs code`
  1. `docs/zh-TW/B12_COLLECTION_GUIDE.md:30-36` drops the 7th physical shutter check from EN `L33` (`No unconsented bystanders or faces visible anywhere in the frame`), replacing it with `redacted_checked`. Add `- [ ] **畫面中無未同意的路人或人臉**（若有入鏡須立即裁切或重拍）。` to §1.2 so teammates printing the checklist don't miss it.
  2. `work/BACKLOG.md:36` (`B-13`) still says `Awaiting Part A/B wiring` and `1145/1145` (Part A is wired as default `--mode1 local`; only Part B awaits wiring), and `B-01` omits fused ranking, `eval/mode1_ap.py`, synonym prompts, and `My Items`.
  3. `RESEARCH_ADVISOR_CODEX.md:68` (`none assigned yet` / `尚未正式指派`) and `RESEARCH_ADVISOR_GEMINI.md:78` (`none commissioned yet` / `尚未正式委託`) lag `work/BACKLOG.md:49-60` (`T-1`–`T-7` and `P-1`, `P-2`, `P-5` are `DONE`).

---

### 23. Conciseness & redundancy trim for `README.zh-TW.md` and `README.md` (`Decision: USER`)
- **Location:** `README.zh-TW.md:1-113` and `README.md:1-74`
- **Why:** `clarity`, `consistency` — **Decision: USER** (restructuring user-facing entry READMEs and trimming user-approved copy).
  - The user asked for short, non-redundant READMEs (already applied to the Getting Started block in `407ab05`).
  - Today `README.zh-TW.md` is **113 lines** (vs `README.md`'s 74 lines) because it:
    1. Repeats all 17 rows of `docs/zh-TW/README.md` in a full table (`L39-62`),
    2. Repeats Mode 2 `photo` / `live` CLI snippets (`L87-99`) already covered in `docs/zh-TW/MODE2_DEMO_GUIDE.md` (and absent from `README.md`),
    3. Keeps a verbose 13-line Round 8 progress log (`L22-35`) and an overly technical Mode 2 algorithm paragraph (`L16`) for first-time visitors.
  - **Proposed concise target (~55–65 lines each, parallel in EN and zh-TW):**
    1. Title + language switch + short 2-line project intro (Mode 1 & Mode 2 in plain language, keeping team names).
    2. 3-line current status (`part-a/mode1`, what works, what remains, link to `PROGRESS.md` & `work/BACKLOG.md`).
    3. Getting Started (keep the already-shortened `407ab05` quick-start block, optionally adding a 1-line note that if port `7860` is reserved on Windows, pass `--port 8860` per `PROGRESS.md:119`).
    4. Compact 6–8 row "Key docs" table linking to `docs/zh-TW/README.md` (or `docs/project/`) for the full 16-document index instead of duplicating all 16 files in the root README.

---

## Verified Clean Checks (No Issues Found)

- **Simplified Chinese scan:** 0 Simplified Chinese characters across `README.md`, `README.zh-TW.md`, all 18 `docs/zh-TW/*.md`, and all `src/findsee/**/*.py` (including decoded `\uXXXX` literals).
- **Relative Markdown links:** 0 broken relative links across `README.md`, `README.zh-TW.md`, all 16 `docs/project/*.md`, and all 18 `docs/zh-TW/*.md`.
- **`記錄` (verb) vs `紀錄` (noun):** 0 grammatical misuses found across all 19 zh-TW markdown files and `src/findsee/` (`controller.py:719` was already fixed in `59f1d07`).
- **`文件` vs `檔案`:** `文件` is used appropriately for "document" (e.g., `文件類型` = document type, `文件總覽` = documentation index), and `檔案` is used consistently for computer files.
- **Frozen policy / test strings untouched:** `MEDICATION_DISCLAIMER` (`僅供參考，以藥師說明為準`), `TARGET_ITEMS`, and `ITEM_SYNONYMS` (including the 11 new Taiwan everyday words added in `59f1d07`) are intact and accurate.

---

## What Was Not Checked

1. **Runtime execution of CLI commands, pytest, or the Gradio UI:** Per read-only review scope, CLI arguments were verified via `--help` and source code inspection (`scripts/`, `eval/`, `src/findsee/`), without executing `pytest`, running inference, launching the Gradio server, or running `sanitize` / `eval` on real data.
2. **Files outside the requested review scope:**
   - Subdirectory READMEs (`src/README.md`, `eval/README.md`, `tests/README.md`, `scripts/README.md`, `data/README.md`, `work/README.md`, `work/results/README.md`, `advisor/README.md`).
   - Full line-by-line prose diff of English vs zh-TW for `PROPOSAL_REVIEW.md`, `RESEARCH_ADVISOR.md`, `RESEARCH_ADVISOR_CODEX.md`, and `RESEARCH_ADVISOR_GEMINI.md` (their headings, terminology, Mainland terms, simplified chars, links, and section 7 statuses were checked, not every sentence of the advisor charters).
   - `work/WORKBOARD.md`, `advisor/*/advice.md`, `advisor/*/reports/*`, `.claude/`, `.agents/`, and `change_log/` files other than `2026-12-13_16-55_part-a-webui-zh-tw-wording.md`.
   - Inline Python docstrings/comments (English) and `src/findsee/app/viewer.js` internals (non-user-facing code).
3. **External deliverables:** Canva slide deck「多媒體報告」and any files outside `C:\git\findit-seeit`.

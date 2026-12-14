# Mode 2 展示與評估操作手冊（Part C + `eval/`）

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/MODE2_DEMO_GUIDE.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

本手冊為在專案程式碼儲存庫（repo）工作目錄中執行 Mode 2（`findsee.mode2`）、「放大看」偵測框交接流程，以及 Mode 2 評估與診斷腳本的快速操作指南。

---

## 1. 環境與模組匯入設定

所有執行皆**必須**使用專案環境（`conda findsee` 或 `.venv`），不可使用系統預設的 Python。
由於 `findsee` 係透過 `pyproject.toml`（`pythonpath = ["src", "."]`）供 pytest 使用，而非以可編輯模式安裝（editable install），因此直接執行 `python -m findsee.mode2` 時需將 `src` 加入 `PYTHONPATH`：

```powershell
# PowerShell (once per shell)
$env:PYTHONPATH = "src;."
```

位於 `eval/` 下的獨立腳本（`python eval/<script>.py ...`）會自動將 `src/` 與程式碼儲存庫根目錄加入路徑。

---

## 2. 即時攝影機放大鏡（`python -m findsee.mode2 live`）

執行流程為 `open_camera -> fit_frame_size (720p cap) -> enhance -> draw_status -> cv2.imshow`。攝影機畫面嚴格保留於記憶體中（絕不將任何圖片或影片寫入磁碟）。

```powershell
$env:PYTHONPATH = "src;."
conda run -n findsee --no-capture-output python -m findsee.mode2 live --preset cataract
```

常用選項（`findsee.mode2.cli`）：
- `--camera-index 0`（OpenCV 攝影機索引；不會靜默退回其他索引）
- `--width 1280 --height 720`（請求的解析度；若擷取畫面過大，除非傳入 `--no-cap`，否則一律以 `INTER_AREA` 限制上限）
- `--preset cataract|amd`，並可搭配選用的單一因子覆寫參數：`--zoom`、`--clahe-clip`、`--sharpen`、`--display plain|binary_dark|color_precomp`、`--denoise none|median|bilateral|nlm`、`--blue-gain`

互動視窗快捷鍵（`cv2.waitKey(1) & 0xFF`）：
- `1`：切換至 `cataract`
- `2`：切換至 `amd`
- `0`：切換未增強的原始攝影機畫面（按 `1` 或 `2` 可離開原始模式）
- `q` 或 `Esc`：結束並輸出各模式於記憶體中統計的 FPS／延遲摘要

---

## 3. 靜態照片增強與用藥安全 OCR（`python -m findsee.mode2 photo`）

透過 `np.fromfile` / `cv2.imdecode` / `cv2.imencode`（對 Windows Unicode 路徑安全）增強靜態圖片檔案，並可選用 PP-OCR（預設為 `chinese_cht`），輸出內容會自動附上 [`DATA_POLICY.md`](DATA_POLICY.md) 規定的強制用藥免責聲明：`「僅供參考，以藥師說明為準」`（`findsee.mode2.MEDICATION_DISCLAIMER`）。

```powershell
$env:PYTHONPATH = "src;."
conda run -n findsee --no-capture-output python -m findsee.mode2 photo `
  --input tests/fixtures/mode2_zh_synth/small_01.png `
  --output work/tmp/demo_out.png `
  --preset amd --denoise bilateral --ocr
```

核心 Python 安全匯出項目（`findsee.mode2`）：
- `MEDICATION_DISCLAIMER`：`"\u50c5\u4f9b\u53c3\u8003\uff0c\u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96"`
- `MEDICATION_DISCLAIMER_ASCII`：`"For reference only; follow pharmacist instructions."`
- `format_ocr_output(text, *, include_disclaimer=True, ascii_only=False)`（具冪等性）

---

## 4. Mode 1 -> Mode 2「放大看」偵測框交接（`findsee.mode2.roi`）

供 Part D 的 `app.main`（`B-13`）將 Mode 1 的 `Sighting` 偵測框 `(x1, y1, x2, y2)` 交接給 Mode 2 進行影像增強，避免複製越界錯誤或對原本就緊貼目標的框重複裁切：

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

介面規範（`src/findsee/mode2/roi.py`）：
- `crop_box(image, box, *, pad_ratio=0.15, min_side=8)` 會驗證與 `[0, W) x [0, H)` 相交的整數半開區間 `(x1, y1, x2, y2)`，裁限至畫面邊界內，加上對稱的 `pad_ratio` 留白，必要時自畫面邊緣平移以保證邊長至少為 `min_side`，並回傳一份新的連續記憶體複本以及 `(rx1, ry1, rx2, ry2)`，不更動原始 `image`。
- `enhance_roi(...)` 套用 `enhance(crop, preset)`（可選 `zoom_override`）以及選用的縮放（任一軸放大時使用 `INTER_CUBIC`，否則使用 `INTER_AREA`）。

---

## 5. 評估與零個人識別資訊（Zero-PII）診斷 CLI 速查表

PowerShell 注意事項：**以逗號分隔的參數值務必加上引號**（例如 `'raw,amd'`、`'none,median,bilateral'`），避免 PowerShell 將其拆分為陣列而非單一字串。

### 資料集清單（`eval/manifest.py`，`B-12`）
```powershell
# Assign ~60/40 session-level splits once:
conda run -n findsee --no-capture-output python eval/manifest.py split-sessions --sessions 's1,s2,s3,s4,s5'

# Validate schema, consent, SHA-256 digests, and zero session leakage:
conda run -n findsee --no-capture-output python eval/manifest.py validate --manifest tests/fixtures/mode2_zh_synth/manifest.csv
```

### 三臂模擬 OCR 與單一因子覆寫（`eval/eval_mode2_ocr.py`，`B-09` / `B-11`）
```powershell
# Baseline denoiser sweep (stdout-only unless --write-record is passed):
conda run -n findsee --no-capture-output python eval/eval_mode2_ocr.py `
  --manifest tests/fixtures/mode2_zh_synth/manifest.csv --split dev --condition amd --denoisers 'median,bilateral,nlm' --tier E0

# Single-factor dev override example (cannot combine --denoise with --denoisers):
conda run -n findsee --no-capture-output python eval/eval_mode2_ocr.py `
  --manifest tests/fixtures/mode2_zh_synth/manifest.csv --split dev --condition amd --denoise bilateral --display plain --tier E0
```

### 真人可讀性測試表與稽核（`eval/legibility.py`，`B-14`）
```powershell
# Generate all 4 counterbalanced Form A/B sheets + SHA-256 answer_key.json:
conda run -n findsee --no-capture-output python eval/legibility.py generate --condition amd --preset amd --out-dir work/tmp/charts_amd

# Score + audit reader entries (distinguishing read / unreadable / missing):
conda run -n findsee --no-capture-output python eval/legibility.py score --input reader_scores.json --tier E1
```

### 零個人識別資訊管線診斷與補充探測（`eval/mode2_diagnostics.py`、`eval/binary_probe.py`）
```powershell
# Synthetic card sweep across denoisers (measures crop_box, luma, blue_clipping, binary_speckle; writes zero files):
conda run -n findsee --no-capture-output python eval/mode2_diagnostics.py --synthetic-card --preset amd --denoisers 'none,median,bilateral,nlm'

# Pre-marked blank-paper vs fine-stroke adaptive deficit probe (A-007 / T-5; writes zero files):
conda run -n findsee --no-capture-output python eval/binary_probe.py `
  --image tests/fixtures/mode2_zh_synth/small_01.png --preset amd `
  --denoisers 'median,bilateral' --sharpens '1.5,0.75' --blocks '21,31,45' `
  --paper-box '10,10,160,110' --stroke-box '470,250,490,270'
```

### 真實 `B-12` 開發集先導試驗停走稽核（`eval/dev_pilot.py`，`A-009`）
```powershell
# Compute baseline floors, target_in_crop missingness bounds, variance components, and ordered Row 1..7 decision (writes zero files):
conda run -n findsee --no-capture-output python eval/dev_pilot.py `
  --input path/to/ocr_dev_result.json --roster data/manifests/split.csv --split dev --variance-model heterogeneous
```

### 吞吐量效能基準測試（`eval/bench_mode2_fps.py`、`eval/bench_mode2_camera.py`，`B-10`）
```powershell
# E0 synthetic 720p CPU microbenchmark across denoisers (optional --write-record):
conda run -n findsee --no-capture-output python eval/bench_mode2_fps.py --preset both --denoisers 'none,median,bilateral' --frames 300 --warmup 30 --tier E0

# Real camera 0 capped-720p benchmark with optional --denoise override (frames stay in memory only):
conda run -n findsee --no-capture-output python eval/bench_mode2_camera.py --camera-index 0 --width 1280 --height 720 --frames 60 --warmup 10 --modes 'raw,amd' --denoise bilateral --tier E1
```

---

## 6. 互動式 Part D 整合網頁介面（`python -m findsee.app`，`B-13`）

啟動整合式 Gradio 6 網頁介面，結合 Mode 1（預設 `--mode1 local` 本機照片／短影片偵測、「我的物品」登記與框選查詢；不需下載權重時請加 `--mode1 demo`）與一鍵「放大看」ROI 交接至 Mode 2（圖片上傳或從短影片擷取畫面、視覺模式選擇器與參數滑桿，以及附帶「僅供參考，以藥師說明為準」的用藥安全 PP-OCR 文字辨識輸出）。

```powershell
$env:PYTHONPATH = "src;."
# 本機啟動（http://127.0.0.1:7860；預設 --mode1 local，首次啟動會自動下載約 380 MB 模型權重）：
conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860

# 離線無權重冒煙檢查（僅建構介面，不啟動伺服器也不下載權重）：
conda run -n findsee --no-capture-output python -m findsee.app --mode1 demo --no-launch
```

---

## 7. 蒐集資料前的協定與證據規則

- 依 [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md) 嚴格區隔 **E0**（合成／冒煙測試）、**E1**（真實 `dev` 開發集，允許調參）與 **E2**（封存之 `test` 測試集，採凍結預設並搭配 `--write-record`）。
- 在使用者正式凍結 `dev` 預設選擇之前，所有真實 `test` 場次（session）一律維持封存；主要驗證性門檻與稽核要求詳見 [`MODE2_EVAL_BRIEF.md`](MODE2_EVAL_BRIEF.md)。
- 拍攝藥袋／看診單前務必遮蓋所有個人資料欄位（[`DATA_POLICY.md`](DATA_POLICY.md)）；絕不可將 `data/raw/` 原始檔案提交至 git。

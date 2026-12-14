# B-12 實地資料蒐集與清單建置操作指南

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/B12_COLLECTION_GUIDE.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

本指南對應 [`work/BACKLOG.md`](../../work/BACKLOG.md) 之 **`B-12`** 工作項目，完整說明模式二（低視能文字增強）真實照片的拍攝規範、實體去識別化檢核、場次設計，以及透過 [`scripts/build_manifest.py`](../../scripts/build_manifest.py) 建置標準化資料清單與銜接後續評估腳本的端到端 PowerShell 操作流程。

所有規範皆與 [`DATA_POLICY.md`](DATA_POLICY.md)、[`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md)、[`MODE2_EVAL_BRIEF.md`](MODE2_EVAL_BRIEF.md) 及 [`MODE2_DEMO_GUIDE.md`](MODE2_DEMO_GUIDE.md) 保持一致。

---

## 1. 目標文件類型與拍攝前實體遮蔽檢核表

### 1.1 目標文件類型（`doc_type`）

清單建置腳本支援以下五種文件類別（對應 `VALID_DOC_TYPES`）：

| `doc_type` 值 | 中文說明 | 常見拍攝素材範例 |
|---|---|---|
| `drug_bag` | 藥袋 | 醫院／診所藥袋、用藥說明標籤（優先使用排版逼真的列印模擬樣本） |
| `appointment_slip` | 看診單／預約單 | 門診預約單、領藥號碼單、檢驗通知單 |
| `menu` | 菜單 | 餐廳紙本菜單、飲料價目單、點餐單 |
| `price_tag` | 價格牌／價目表 | 超商／賣場貨架價格標示、商品成分與標價牌 |
| `other` | 其他 | 符合日常低視能閱讀情境之其他印刷文字 |

### 1.2 按下快門前實體遮蔽檢核表（必須於拍攝前完成）

依 [`DATA_POLICY.md`](DATA_POLICY.md) 規定，拍攝藥袋、看診單、菜單或任何日常文件前，**必須先以便利貼、紙條或實體遮罩完整蓋住所有個人資料欄位**，切勿先拍完再以軟體事後塗黑：

- [ ] **姓名**（病患姓名、家屬姓名、收件人姓名）已完全實體遮蔽。
- [ ] **身分證字號**或護照／居留證號已完全實體遮蔽。
- [ ] **出生年月日**已完全實體遮蔽。
- [ ] **病歷號**、健保卡號、看診流水號等個人識別碼已完全實體遮蔽。
- [ ] **電話號碼與住址**已完全實體遮蔽。
- [ ] **條碼與 QR Code**（凡可能編碼病患或個人資訊者）已完全實體遮蔽。
- [ ] **畫面中無未同意的路人或人臉**（若有入鏡須立即裁切或重拍）。
- [ ] 確認標註 CSV 中的 `redacted_checked` 欄位僅在完成上述檢核後才填寫 **`yes`**（凡非 `yes` 者，[`scripts/build_manifest.py`](../../scripts/build_manifest.py) 一律阻擋建置）。

> **用藥安全提醒**：模式二僅提供低視能視覺放大與對比增強，不會判讀處方內容；應用程式中所有 OCR 文字辨識輸出皆強制附帶「僅供參考，以藥師說明為準」，不得視為用藥劑量指示。

---

## 2. 同意紀錄與無路人入鏡規則

- **代碼化同意標記與中性識別碼（`A-004`）：**
  - 標註 CSV 的 `consent` 欄位**不可留白**，限填三種核可代碼：`self`、`resident-spoken` 或 `mockup`；真實姓名與日期一律離庫記錄於本組私人同意紀錄冊，該欄位絕不出現於終端機 JSON 摘要。
  - `session` ID（`^[a-z0-9][a-z0-9_-]*$`）與相對 `file` 路徑區段須全面使用中性小寫／ASCII 命名（不可含空白或真實姓名）。
- **雜湊前清除 EXIF／GPS（`A-005`）：** 計算雜湊與 `init-labels` 前，須先透過 `scripts/build_manifest.py sanitize` 將照片依旋轉標籤重編碼並剝除 EXIF／GPS／XMP；驗證器會拒絕仍含 EXIF 之原始照片。
- **零路人與人臉入鏡**：
  - 畫面中**禁止出現任何未同意者之人臉或旁觀者**；若不慎入鏡，須立即刪除並重拍。
- **原始照片與伴隨對照檔存放位置**：
  - 所有 sanitized 原始照片僅存放於本機 `data/raw/<session>/`（受 `.gitignore` 排除，絕不提交至 git），組員間請透過本組私人雲端硬碟共享。
  - `data/private/` 用於存放真實非模擬 `drug_bag` 的 `--ground-truth-sidecar` JSON 伴隨對照檔（sidecar）（`split.csv` 僅留存 `sha256:<64hex>`）以及由 `data/raw/` 衍生之影像（`ensure_safe_derived_output`，`A-007`）。
  - 若有組員或志願者撤回同意，依 [`DATA_POLICY.md`](DATA_POLICY.md) 立即自 `data/raw/`、`data/private/` 與私人雲端刪除檔案、以新清單移除對應列，並於 `PROGRESS.md` 留下紀錄。

---

## 3. 字級區間與中心裁切構圖規範

### 3.1 三種字級區間（`size_band`）

每個獨立場次皆須均衡涵蓋以下三種字級區間，並於標註 CSV 的 `size_band` 欄位填寫對應代碼：

| `size_band` | 適用文字規模 | 常見實例 |
|---|---|---|
| `small` | 小字印刷 | 藥袋細小警語與副作用說明、營養標示與成分表、小字備註 |
| `medium` | 中字印刷 | 用藥方式與頻率、菜單品項與價格、看診科別與日期 |
| `large` | 大字印刷 | 藥袋藥名標題、大型價格牌、大字品名或告示 |

### 3.2 中心裁切與 `target_in_crop` 構圖原則

模式二在啟用 `cataract`（預設 2 倍放大）與 `amd`（預設 3 倍放大）時，會以影像中心區域為基準進行裁切放大（詳見 [`eval/mode2_diagnostics.py`](../../eval/mode2_diagnostics.py) 與 [`eval/dev_pilot.py`](../../eval/dev_pilot.py)）：

1. **將目標文字置中**：拍攝時請將欲辨識的目標文字段落置於畫面中央安全區，避免文字過於貼近畫面四邊，以免 2x／3x 中心裁切後目標文字掉出視野。
2. **填寫 `target_box` 與如實記錄 `target_in_crop`**：建議填入來源像素座標 `target_box`（`"x1,y1,x2,y2"`），讓 [`eval/eval_mode2_ocr.py`](../../eval/eval_mode2_ocr.py) 依各預設縮放倍率自動計算幾何裁切覆蓋（`A-011`）。亦可手動填入 `true`、`false` 或 `unknown`，交由 [`eval/dev_pilot.py`](../../eval/dev_pilot.py) 的第 2 列構圖規則觸發 `prioritize_framing` 檢核，**切勿事後依 OCR 分數挑選或刪除照片**。
3. **撰寫標準答案（`ground_truth`）**：每張照片依由上而下、由左而右閱讀順序鍵入一次目標區域正確文字（UTF-8）。OCR 評分預設採 `--cer-normalization nfkc_no_whitespace` 自動正規化全形／半形標點與空白（`A-009`），且可僅於 `dev` 檢視 `cer_original` 排除鍵入錯誤。

---

## 4. 獨立場次設計、開發先導與封存測試集

依 [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md) 與 [`MODE2_EVAL_BRIEF.md`](MODE2_EVAL_BRIEF.md)（`A-004`、`A-006`、`A-009`）：

- **獨立場次定義（Session）**：
  - **`1 間房間 + 1 天 + 1 位拍攝者／場景 = 1 個獨立場次`**。
  - 請將同一場次拍攝的照片集中放於同一個子資料夾：`data/raw/<session>/<檔名>.jpg`（支援 `.jpg`、`.jpeg`、`.png`、`.webp`、`.bmp`，忽略隱藏檔與非影像檔）。
  - 切分一律**以場次為單位**，嚴禁同一場次或相同內容雜湊值（SHA-256）同時出現在 `dev` 與 `test`。
- **第一階段：開發集先導計畫（`dev` Pilot，`S = 2 -> 4`）**：
  - 先蒐集 **`S = 2` 個獨立 `dev` 場次**，每個場次在 `small`、`medium`、`large` 三個區間各拍 **`2` 張不同有效照片**（每個場次 6 張，合計 **`12` 張**）。
  - 跑完 `E1` 開發集 OCR 與 [`eval/dev_pilot.py`](../../eval/dev_pilot.py) 後，依凍結的第 1–7 列決策表決定下一步：補齊不足格位、先修正構圖、新增第 3–4 個獨立場次（最多 `24` 張），或在 `S = 4` 停止先導並保留代表性組合。
- **第二階段：確認性封存測試集（`test`，`S >= 6`）**：
  - 規劃 **`S >= 6` 個獨立且完整的 `test` 場次**（每場次皆含 `small`、`medium`、`large` 三區間），維持約 **`60/40`** 的 `dev/test` 場次比例（整體約 `>= 15` 個場次），使主決策家族的 `6/6` 單尾檢定（`1/64 = 0.015625 <= 0.025`）得以成立。
  - **測試集封存紀律**：在所有模式二預設參數於 `dev` 集定案並凍結之前，**絕不可對 `test` 切分進行調參或試跑**。`data/manifests/split.csv` 採寫入一次、不可覆寫原則；若日後確有必要修訂，必須建立新的 `split_v2.csv` 與全新評估紀錄。

---

## 5. 標準 PowerShell 操作流程

所有指令皆須於專案 conda 環境 `findsee` 中執行（切勿使用系統全域 Python）。在 PowerShell 中，凡含逗號的參數值（例如 `'median,bilateral'`）請務必以**單引號**包覆。

### 步驟 0：整理原始照片資料夾

將已實體遮蔽完成的原始照片依場次放妥（以下路徑為範例）：

```text
data/raw/
  s01_roomA_20261202/
    small_01.jpg
    small_02.jpg
    medium_01.jpg
    medium_02.jpg
    large_01.jpg
    large_02.jpg
  s02_roomB_20261203/
    ...
```

### 步驟 0.5：清除 EXIF／GPS 並套用旋轉方向（`sanitize`，`A-005`）

計算雜湊值與產出標註範本前，請先為所有實拍照片套用旋轉標籤並剝除 EXIF／GPS／XMP：

```powershell
conda run -n findsee --no-capture-output python scripts/build_manifest.py sanitize `
  --input-dir work/tmp/unsanitized_raw `
  --output-dir data/raw
```

### 步驟 1：產生標註範本 CSV（`init-labels`）

掃描 `data/raw/` 並驗證每張影像皆可由 Pillow 正常解碼、計算 SHA-256 雜湊值，同時回報重複檔案群組（`duplicate_sha256_groups`）：

```powershell
conda run -n findsee --no-capture-output python scripts/build_manifest.py init-labels `
  --raw-dir data/raw `
  --output work/tmp/b12_labels.csv
```

> 若原始照片暫時直接置於單一資料夾而未分子資料夾，可額外加上 `--default-session s01_desk`；若需重新產生同路徑範本，須明確加上 `--overwrite`。

### 步驟 2：人工填寫標註 CSV

以試算表（Excel、LibreOffice Calc）或文字編輯器開啟 `work/tmp/b12_labels.csv`（腳本支援讀取 Excel 匯出的 UTF-8 BOM 格式 `utf-8-sig`），逐列填妥下列欄位：

| 欄位名稱 | 必填／選填 | 填寫規則與範例 |
|---|---|---|
| `file` | 自動產生 | 相對於 `raw_dir` 之 POSIX 路徑（如 `s01_roomA_20261202/small_01.jpg`），勿改為絕對路徑或 `..` |
| `session` | 自動產生 | 獨立場次識別碼（如 `s01_roomA_20261202`） |
| `sha256` | 自動產生 | 64 字元小寫十六進位雜湊值（若清空則建置時自動重算；若留存須與檔案一致） |
| `consent` | **必填** | 限填代碼：`self`、`resident-spoken` 或 `mockup`（真實姓名另置庫外同意紀錄冊，`A-004`） |
| `size_band` | **必填** | 限填 `small`、`medium` 或 `large` |
| `ground_truth` | **必填** | 目標區域正確文字（UTF-8 繁體中文，不可留白；真實 `drug_bag` 請搭配伴隨對照檔） |
| `doc_type` | 選填 | 限填 `drug_bag`、`appointment_slip`、`menu`、`price_tag`、`other` |
| `redacted_checked` | **必填** | 完成實體遮蔽檢核後方可填 `yes`（其他值皆會被阻擋） |
| `target_in_crop` | 選填 | 限填 `true`、`false` 或 `unknown` |
| `target_box` | 選填 | 目標文字來源座標 `"x1,y1,x2,y2"`，供不同縮放倍率自動計算幾何裁切（`A-011`） |
| `notes` | 選填 | 拍攝光線、距離或異常狀況備註 |

> 若希望手動指定各場次的 `dev`／`test` 切分，可於標註 CSV 新增 `split` 欄位並為**每一列**填寫 `dev` 或 `test`（同一場次不可跨切分）；若未提供 `split` 欄位，下一步會自動呼叫 [`eval/manifest.py`](../../eval/manifest.py) 的 `assign_session_splits` 以預設 `60/40` 比例進行場次切分（新增場次時可加 `--pinned-dev` 鎖定既有 `dev` 場次，`A-008`）。

### 步驟 3：建置不可覆寫之資料清單（`build`）

將填妥的標註 CSV 驗證並建置為正式清單 `data/manifests/split.csv`（請先確認已取得使用者同意寫入 `data/`；若含真實非模擬 `drug_bag` 藥袋照片，請額外傳入 `--ground-truth-sidecar data/private/gt_sidecar.json`）：

```powershell
conda run -n findsee --no-capture-output python scripts/build_manifest.py build `
  --labels work/tmp/b12_labels.csv `
  --raw-dir data/raw `
  --output data/manifests/split.csv `
  --dev-ratio 0.6 `
  --seed 0
```

- 建置成功後，終端機僅輸出單行純 ASCII JSON 摘要（不含任何 `consent` 或 `ground_truth` 內容）。
- 若 `data/manifests/split.csv` 已存在，腳本一律回報 `FileExistsError` 拒絕覆寫；修訂清單時請改輸出至 `data/manifests/split_v2.csv`。

### 步驟 4：稽核先導與測試就緒度（`check-readiness`）

檢查目前清單是否已滿足 `S >= 2` 均衡開發先導（`pilot_ready`）與 `S >= 6` 完整確認性測試集（`confirmatory_test_ready`）：

```powershell
conda run -n findsee --no-capture-output python scripts/build_manifest.py check-readiness `
  --manifest data/manifests/split.csv `
  --min-dev-sessions 2 `
  --min-photos-per-dev-cell 2 `
  --min-test-sessions 6
```

確認回傳 JSON 中的 `deficient_dev_cells` 為空陣列、`cross_split_duplicate_sha256` 為空陣列，且 `pilot_ready` 為 `true` 後，即可進入 `E1` 開發集評估。

### 步驟 5：銜接 `E1` 開發集評估、先導決策與人工閱讀測試

1. **執行 `E1` 開發集三臂 OCR 評估（[`eval/eval_mode2_ocr.py`](../../eval/eval_mode2_ocr.py)，預設 `--working-max-side 1280` 與 `--cer-normalization nfkc_no_whitespace`；`--split test` 僅限乾淨提交下搭配 `--tier E2 --write-record`）：**

   ```powershell
   conda run -n findsee --no-capture-output python eval/eval_mode2_ocr.py `
     --manifest data/manifests/split.csv `
     --split dev `
     --condition amd `
     --preset amd `
     --tier E1 `
     --write-record

   conda run -n findsee --no-capture-output python eval/eval_mode2_ocr.py `
     --manifest data/manifests/split.csv `
     --split dev `
     --condition cataract `
     --preset cataract `
     --tier E1 `
     --write-record
   ```

   `--write-record` 會在 `work/results/` 寫入下一步要讀取的 JSON 紀錄。若改用 `--denoisers 'median,bilateral'` 在同一次執行中比較降噪方式，該紀錄會包含多個變體，餵給 `eval/dev_pilot.py` 時請加上 `--variant <變體名稱>` 指定其中一個。

2. **執行 `A-009` 開發先導停損／擴充稽核（[`eval/dev_pilot.py`](../../eval/dev_pilot.py)，零寫入、零個資）**：

   ```powershell
   conda run -n findsee --no-capture-output python eval/dev_pilot.py `
     --input work/results/<剛剛產生的_E1_紀錄檔>.json `
     --roster data/manifests/split.csv `
     --split dev `
     --variance-model heterogeneous
   ```

3. **執行 `A-007` 補充二值化赤字探針（[`eval/binary_probe.py`](../../eval/binary_probe.py)，於 `A-001` 比較完成後對首批 2 張小字實拍照片執行，須事前標記空白紙張框與細筆畫框）**：

   ```powershell
   conda run -n findsee --no-capture-output python eval/binary_probe.py `
     --image data/raw/<session>/<small_photo>.jpg `
     --preset amd `
     --denoisers 'median,bilateral' `
     --sharpens '1.5,0.75' `
     --blocks '21,31,45' `
     --paper-box '<x1,y1,x2,y2>' `
     --stroke-box '<x1,y1,x2,y2>'
   ```

4. **執行 `B-14` 人工可讀性視力表產生與計分稽核（[`eval/legibility.py`](../../eval/legibility.py)，目標 `R = 10` 位平衡對照獨立讀者）**：

   ```powershell
   # 產生 4 張平衡對照表（Form A/B × 模擬／增強）與含 SHA-256 的 answer_key.json
   conda run -n findsee --no-capture-output python eval/legibility.py generate `
     --condition amd `
     --preset amd `
     --out-dir work/tmp/charts_amd

   # 依讀者實測紀錄計分與稽核（區分 read / unreadable / missing；配合 --answer-key 核對表單雜湊）
   conda run -n findsee --no-capture-output python eval/legibility.py score `
     --input work/tmp/reader_scores.json `
     --answer-key work/tmp/charts_amd/answer_key.json `
     --tier E1
   ```

---

## 6. 常見阻擋原因與排錯速查

| 錯誤或警告情境 | 觸發原因 | 建議處置方式 |
|---|---|---|
| `redacted_checked` 驗證失敗 | 欄位空白或非 `yes` | 確認實體遮蔽已於拍攝前完成，將該列改填 `yes`；若未遮蔽請重拍 |
| `FileExistsError`（提及 `split_v2.csv`） | 目標清單檔已存在 | 依不可覆寫規範，保留原檔並改輸出至 `data/manifests/split_v2.csv` |
| 跨切分重複雜湊值錯誤 | 兩張完全相同影像分別落於 `dev` 與 `test` | 刪除重複檔案並重新整理場次（即使加 `--allow-duplicate-hashes` 亦絕不允許跨切分重複） |
| 同切分重複雜湊值錯誤 | 同切分內出現位元組完全相同的兩張照片 | 優先移除重複照片；僅在確認為蓄意保留時才於建置時加 `--allow-duplicate-hashes` |
| 頂層影像缺少場次錯誤 | 照片直接放在 `data/raw/` 根目錄 | 將照片移入 `data/raw/<session>/` 子資料夾，或於 `init-labels` 傳入 `--default-session` |
| 路徑越界或找不到影像 | `file` 含絕對路徑、`..` 或檔名拼錯 | 保持 `file` 為相對於 `raw_dir` 的純相對路徑，確認檔案存在且未損毀 |
| `pilot_ready: false` | 尚有 `deficient_dev_cells` 或不足 2 個均衡開發場次 | 依回傳的 `deficient_dev_cells` 補拍對應場次與字級區間照片（每格至少 2 張） |

# 評估協定

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/EVALUATION_PROTOCOL.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

本文件是證據層級、資料切分、評估指標與結果紀錄的唯一規範來源。`CLAUDE.md` 第 6 節與各顧問文件皆指向此處；切勿於其他地方另抄第二套規則。

## 1. 證據層級（`E0`–`E2`）

| 層級 | 意義 | 允許的敘述方式 |
|---|---|---|
| **E0** | 跑得動：單一範例，肉眼確認 | 「在範例上可正常執行」 |
| **E1** | 於**開發集（`dev`）**量測，參數仍可調整，單次執行 | 「在我們的開發集照片上，……」（僅限進度筆記使用） |
| **E2** | 在開啟**測試集（`test`）**前即凍結所有參數，於測試集上量測一次；基準組（baseline）以相同方式量測；若結果具隨機性則重複執行 | 可放上投影片與正式報告的數據 |

投影片或報告中出現的每一個數字都必須屬於 E2 層級並引用其紀錄編號（record id）。缺漏值一律記為 `null` 並附原因，絕不得填寫為 0。

## 2. 資料與切分方式

- 照片與錄音一律**依場次（session）切分**（同一房間、同一天、同一位受試者 = 一個場次），而非依單一檔案切分，避免高度相似的檔案同時出現在開發集與測試集。開發集（`dev`）約佔 60%，測試集（`test`）約佔 40% 的場次。
- 切分表一次寫入 `data/manifests/split.csv`（必填 7 欄：`file, session, split, sha256, consent, size_band, ground_truth`；選填：`target_in_crop, target_box`），採用中性 ASCII 場次與檔名及代碼化 `consent`（`self`、`resident-spoken`、`mockup`），首次執行 E2 後即不得修改；若日後確需異動，須另建 `split_v2.csv` 並產生新的結果紀錄。
- 調整參數（預設組、門檻值、提示詞）僅能使用開發集（`dev`；`eval/dev_pilot.py` 拒絕接受 `test` 切分紀錄）。`--split test` 僅限已凍結之正式預設組搭配 `--tier E2 --write-record` 執行（禁止參數覆寫或 `--denoisers` 掃描），同一清單與條件若需重跑 E2 須明確傳入 `--supersedes <prior_record_id>`。
- 知情同意與個資遮蔽規則見 [`DATA_POLICY.md`](DATA_POLICY.md)。

## 3. 評估指標

**模式二（Part C，評估框架由 D 建置）**
- 文字測試集：藥袋、看診單、菜單、價目牌；所有個資欄位須先遮蔽並於雜湊前清除 EXIF；於資料清單中標註 3 個字體大小區間（小 `small`、中 `medium`、大 `large`）；每張照片鍵入一次標準答案文字（真實藥袋則以 `data/private/` 伴隨對照檔（sidecar）保存）。
- 統一工作解析度：長邊超過 `1280` 像素之照片在計算三個比較組前一律以 `INTER_AREA` 縮放至長邊 `1280` 像素（於 `config.working_max_side` 記錄），避免手機相機解析度差異扭曲模擬模糊強度。
- 模擬條件：`cataract`（白內障）與 `amd`（黃斑部病變）模擬濾鏡（`eval/simulate.py`，於調參前即固定版控參數）。
- 每張照片的三個比較組（arms）：原圖（`original`）、模擬退化原圖（`simulate(original)`）、模擬退化增強圖（`simulate(enhance(original, preset))`）。
- 指標：預設採用 `nfkc_no_whitespace` 正規化（於 `config.cer_normalization` 具名記錄），以單一具名 OCR 引擎與語言設定計算各比較組、各字級區間的**字元錯誤率（CER）**；回報中位數以及增強後使 CER 下降的照片比例。OCR 僅為可讀性的代理指標，不等同於真實人眼——投影片上必須明講。
- 真人檢核：真人可讀性測試（6–10 位受測者，在有／無增強的情況下透過模擬退化視角判讀最小可正確讀出的行次，受測者間交替施測順序）。
- 執行速度：於展示用電腦上，以 1280x720 解析度執行 `enhance` 的每秒幀數（熱身 30 幀後取 300 幀之中位數）。

**模式一（Part A 與 B）**
- 測試快照上各項物品的偵測召回率與精確率（IoU ≥ 0.5 視為找到），並記錄偵測器名稱、模型檔案與分數門檻值。
- 最後一次看到（`last_seen`）準確率：腳本提問中，系統回答的位置符合標準答案的比例。
- 語音辨識（ASR）：錄音提問的 CER（華語；若有嘗試台語則分開回報），記錄模型名稱與規模。
- 意圖解析準確率：轉錄文字正確對應至目標物品的比例（分別以標準轉錄文字與 ASR 輸出計算）。
- 延遲：提問結束 → 語音回答開始播報之時間，至少 20 次提問之中位數與 p90，並拆解各階段佔比（ASR、查詢、VLM、TTS），同時註明 VLM 為雲端或本機。

## 4. 結果紀錄

每次評估於 `work/results/` 下產生一個 JSON 檔案，命名格式為 `<UTC stamp>_<part>_<slug>.json`，絕不覆寫（若需更正，須建立新紀錄並引用舊紀錄）。欄位如下：

```json
{
  "id": "20261205T101500Z_C_mode2-ocr-cataract",
  "part": "C",
  "tier": "E2",
  "git_commit": "<clean commit sha at E2; dirty trees append +dirty and fail E2 gate>",
  "machine": "<os, cpu, gpu or none>",
  "environment": "conda findsee | .venv, python <version>, key package versions",
  "dataset": {"manifest": "data/manifests/split.csv", "manifest_sha256": "...", "manifest_git_blob": "<committed git blob sha>", "split": "test", "n": 48},
  "config": {"preset": "cataract", "simulate_version": "v1", "ocr_engine": "<name and language>", "cer_normalization": "nfkc_no_whitespace", "working_max_side": 1280},
  "metrics": {"cer_original_sim": 0.41, "cer_enhanced_sim": 0.22, "improved_share": 0.83},
  "runs": 1,
  "limitations": "OCR proxy; simulated degradation only; 48 photos from 6 sessions",
  "command": "python eval/eval_mode2_ocr.py --split test --preset cataract"
}
```

（以上數值僅為展示格式的佔位範例，並非實際評估結果。）

## 5. 評估執行嚴禁事項

- 在測試集上調整參數，或反覆重跑測試集直到數字好看（每一次執行紀錄都必須保留並列出）。
- 在同一組比較中混用不同模擬版本、不同 OCR 引擎或不同資料切分。
- 從多次執行中只挑最好的一次引用；必須回報所有執行紀錄或其中位數。
- 未將知情同意記載於資料清單即使用個人資料。

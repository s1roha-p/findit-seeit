# FindSee — 幫長輩找得到也看得清（繁體中文入口）

[English](README.md)｜[繁體中文完整文件總覽](docs/zh-TW/README.md)｜[儲存庫資料夾導覽](docs/zh-TW/REPO_GUIDE.md)

> **閱讀對象聲明（僅供組員、授課教師、助教與訪客參考）：**
> 本入口頁面與 `docs/zh-TW/` 底下的繁體中文文件僅供**人工閱讀與團隊對齊**使用。
> AI 開發代理（Claude Code、Codex、Gemini CLI / Antigravity）與安全檢查鉤子仍以英文原版文件（`CLAUDE.md`、`AGENTS.md`、`GEMINI.md`、`AGENT_ADVISOR.md` 及 `docs/project/`）為唯一權威規範，不會依賴中文鏡像版運作。

---

## 專案簡介

《多媒體技術概論》（*Introduction to Multimedia Technology*）期末專題：**FindSee — 雙模式居家高齡輔助系統**。

- **Mode 1 · 找東西（外接視覺記憶）：** 在家中常見放置物品的位置定時拍攝快照，搭配開放詞彙物件偵測與「最後一次看到（`last_seen`）」記憶庫。長輩以語音發問（「我的老花眼鏡在哪裡？」），系統以簡短繁體中文語音回答（「在客廳茶几上，遙控器左邊」），並顯示框出目標物品的照片。
- **Mode 2 · 看得清（智慧放大鏡）：** 針對白內障與黃斑部病變（AMD）對影像進行視覺預補償——依序執行裁切放大、降噪、CLAHE 局部對比強化、雙立方插值放大、非銳化遮罩（Unsharp Mask）銳化，以及二擇一的最終顯示模式（高對比黃黑自適應二值化 `binary_dark`，或抗泛黃藍通道增益色彩預補償 `color_precomp`）——協助長輩看清藥袋、看診單與菜單上的小字。

**專題組員：** 賴聲愷 · 潘仲奇 · 廖彥翔 · 邱廷軒（Part A–D 分工定義見 [WORK_SPLIT.md](docs/zh-TW/WORK_SPLIT.md)，各組員認領欄位 `D7` 待確認）。

---

## 目前開發進度（2026-12-01，`part-d/app-shell` 分支）

- **已完成實作與驗證：**
  - **Part C（Mode 2 低視能影像增強）：** `src/findsee/mode2/` 已完成完整流水線（`enhance()`）、`cataract` / `amd` 預設參數與自訂調整（`make_custom()`）、視訊串流 720p 上限縮放與即時模式（`live.py`）、照片／相機 CLI（`cli.py`）、Mode 1 目標框裁切銜接（`roi.py` 的 `crop_box()` / `enhance_roi()`），以及用藥警語模組（`safety.py` 的 `「僅供參考，以藥師說明為準」`）。
  - **Part D（介面整合與評估工具）：**
    - 已確認介面框架 `D6` 為 `gradio==6.32.0`（記錄於 [requirements.txt](requirements.txt) 與 [ENVIRONMENT.md](docs/zh-TW/ENVIRONMENT.md)）。
    - 共用資料結構 `src/findsee/types.py` 與共用設定 `src/findsee/config.py` 已實作並完成測試。
    - 統一互動網頁殼層 `src/findsee/app/`（`AppController`、離線 `DemoBackend`、Mode 1 -> `「放大看」` ROI 銜接 -> Mode 2 參數滑桿與 PP-OCR 讀出、永久用藥警語橫幅 `B-17`）已完成無頭啟動與端對端冒煙驗證。
    - 完整評估與診斷工具鏈 `eval/` 已就緒（模擬濾鏡 `simulate.py`、PP-OCR 與 CER 計算 `ocr.py`、`eval_mode2_ocr.py`、資料清單與遮罩檢核 `manifest.py`、真人可讀性視力表與配對稽核 `legibility.py`、零個資管線診斷 `mode2_diagnostics.py`、二值化差距探針 `binary_probe.py`、`B-12` 開發集試行停走稽核 `dev_pilot.py`、CPU 與相機幀率基準 `bench_mode2_fps.py` / `bench_mode2_camera.py`），另備妥 `B-12` 實地蒐集建表腳本 [`scripts/build_manifest.py`](scripts/build_manifest.py) 與 `B-14` 主試包腳本 [`scripts/prepare_legibility_kit.py`](scripts/prepare_legibility_kit.py)。
  - **單元與契約測試：** `pytest -q` 在 `conda` 環境 `findsee` 執行 **`1094 passed`**（零失敗、零警告）。
- **待進行工作：**
  - **Part A（`src/findsee/mode1/`）** 與 **Part B（`src/findsee/voice/`）** 模組實作。
  - 在取得受試者同意並遮蔽個人資訊後，收集真實 `B-12` 藥袋／看診單／菜單照片與 `B-14` 6–10 位真人可讀性測試結果，作為最終簡報的 `E2` 實測依據。
  - 更新期末 Canva 簡報「多媒體報告」文字與 USR 成果頁（[DECK_FIXES_AND_USR_DRAFT.md](docs/zh-TW/DECK_FIXES_AND_USR_DRAFT.md)）。

---

## 繁體中文文件一覽表

全部 14 份 `docs/project/` 英文核心文件皆已提供完整的繁體中文對照版，外加總覽與資料夾指南：

| 繁體中文文件 | 英文原版 | 內容說明 |
|---|---|---|
| [繁體中文文件總覽](docs/zh-TW/README.md) | — | 依讀者身分（訪客、組員、簡報與評估、AI 協作）分類的導覽索引 |
| [儲存庫資料夾導覽](docs/zh-TW/REPO_GUIDE.md) | 各資料夾 `README.md` | `src/`、`eval/`、`tests/`、`scripts/`、`data/`、`work/`、`advisor/` 與即時追蹤檔閱讀教學 |
| [期中提案審查](docs/zh-TW/PROPOSAL_REVIEW.md) | [PROPOSAL_REVIEW.md](docs/project/PROPOSAL_REVIEW.md) | 簡報問題分級（H1–H5 / M1–M5 / L1–L3）、決策項目（D1–D6）與期末 Demo 範圍 |
| [四部分分工與時程](docs/zh-TW/WORK_SPLIT.md) | [WORK_SPLIT.md](docs/project/WORK_SPLIT.md) | Part A–D 各自負責範圍、交付項目、完成條件與第 1–4 週時程表 |
| [系統架構與函式介面](docs/zh-TW/ARCHITECTURE.md) | [ARCHITECTURE.md](docs/project/ARCHITECTURE.md) | 端到端資料流、套件目錄結構、共用型別、共用設定、函式契約與評估契約 |
| [評估協定（證據標準）](docs/zh-TW/EVALUATION_PROTOCOL.md) | [EVALUATION_PROTOCOL.md](docs/project/EVALUATION_PROTOCOL.md) | E0–E2 證據層級、session 切分規則、Mode 1/2 指標定義與結果 JSON 格式 |
| [Mode 2 統計評估計畫書](docs/zh-TW/MODE2_EVAL_BRIEF.md) | [MODE2_EVAL_BRIEF.md](docs/project/MODE2_EVAL_BRIEF.md) | 凍結版 AMD 主要驗證家族（FWER `<= 0.05`）、`B-12` 試行 1–7 號決策表與 `A-007` 探針 |
| [Mode 2 Demo 與評估操作手冊](docs/zh-TW/MODE2_DEMO_GUIDE.md) | [MODE2_DEMO_GUIDE.md](docs/project/MODE2_DEMO_GUIDE.md) | PowerShell 環境設定、即時相機、靜態照片 OCR、`「放大看」`、CLI 與 Gradio App 啟動指令 |
| [B-12 實地資料蒐集與清單建置操作指南](docs/zh-TW/B12_COLLECTION_GUIDE.md) | [B12_COLLECTION_GUIDE.md](docs/project/B12_COLLECTION_GUIDE.md) | B-12 實地拍攝流程、個資遮罩、同意書、字級分組、工作階段切分與就緒稽核指南 |
| [簡報修訂檢核表與 USR 範本](docs/zh-TW/DECK_FIXES_AND_USR_DRAFT.md) | [DECK_FIXES_AND_USR_DRAFT.md](docs/project/DECK_FIXES_AND_USR_DRAFT.md) | `B-16` 簡報用語修正對照與 `B-15` USR 利害關係人暨實測成效填寫範本 |
| [資料隱私與用藥安全政策](docs/zh-TW/DATA_POLICY.md) | [DATA_POLICY.md](docs/project/DATA_POLICY.md) | 同意與去識別化規則、資料存放位置、雲端 VLM 上傳限制、用藥警語與資料撤回 |
| [開發環境與套件說明](docs/zh-TW/ENVIRONMENT.md) | [ENVIRONMENT.md](docs/project/ENVIRONMENT.md) | `conda findsee`／`.venv`、已驗證套件版本、模型快取目錄與環境變數名稱清單 |
| [Claude Code 安全防護與限制](docs/zh-TW/HOOKS.md) | [HOOKS.md](docs/project/HOOKS.md) | 開發防護鉤子（R4–R10、git 詢問 R6）攔截範圍、誤判解法與自我測試方式 |
| [多代理編排與協作方法](docs/zh-TW/ORCHESTRATION_METHOD.md) | [ORCHESTRATION_METHOD.md](docs/project/ORCHESTRATION_METHOD.md) | MAIN 總控與工作代理分工、階段生命週期、平行雙編排與整合驗證流程 |
| [研究顧問章程：Claude Mythos](docs/zh-TW/RESEARCH_ADVISOR.md) | [RESEARCH_ADVISOR.md](docs/project/RESEARCH_ADVISOR.md) | 機制設計、對抗審查與關鍵安全漏洞審查顧問的角色規範與委託題目 |
| [理論研究顧問章程：Codex Astra](docs/zh-TW/RESEARCH_ADVISOR_CODEX.md) | [RESEARCH_ADVISOR_CODEX.md](docs/project/RESEARCH_ADVISOR_CODEX.md) | 統計設計、數學推導與文獻綜合研究顧問的角色規範、產出標準與查驗義務 |
| [效能最佳化研究顧問章程：Gemini 前沿模型](docs/zh-TW/RESEARCH_ADVISOR_GEMINI.md) | [RESEARCH_ADVISOR_GEMINI.md](docs/project/RESEARCH_ADVISOR_GEMINI.md) | 演算法複雜度、程式碼最佳化、記憶體效率、快取命中、I/O 效率與儲存複雜度研究顧問（Gemini Carbon / Neon）的角色規範、報告型態與 MAIN 實測義務 |

---

## 快速上手指令（Windows PowerShell）

### 1. 啟動統一互動介面（Gradio App Shell）

```powershell
$env:PYTHONPATH = "src;."
conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860
```

依使用者於 2026-12-13 的決定，為方便團隊展示測試，模式一暫時預設使用本機上傳功能。

**模式一偵測需要兩個不在 git 裡的模型權重檔**（約 380 MB），以及 CPU 偵測套件（見[環境設定](docs/zh-TW/ENVIRONMENT.md)）。App 第一次啟動時會自動從官方來源下載缺少的權重，SHA-256 相符才會載入。若仍有問題，請執行檢查（套件只會列出，不會自動安裝）：

```powershell
conda run -n findsee --no-capture-output python scripts/fetch_mode1_weights.py --check
```

`--mode1 demo` 無法偵測任何物品：它只用內建範例回答，也沒有上傳功能。

本機模式一暫時預設使用 **Small Fused** 供團隊展示（2026-12-13）。快速查詢只會查找畫面列出的七類物品的已儲存紀錄。要重新辨識舊照片，請再次上傳並儲存。

要找特定物品，請在上傳區下方展開「我的物品」，選擇七種類別之一，輸入暱稱，加入一至三張不同角度的近照，再按「登記物品」。
用原本的上傳功能儲存場景後，選取暱稱並按「尋找物品」。系統從最近保留的 20 張場景中列出最多三筆可能相符的結果，請自行確認。
即使類別偵測漏掉物品，也可能透過特殊圖案找到它。素色或外觀相似的物品容易漏判或誤判。
登記不會訓練模型或改變快速查詢。名稱與影像特徵保留在本機資料庫直到刪除，使用此伺服器的人都可存取。
請只使用已取得同意、沒有人物與個資的照片。「刪除登記」會保留場景紀錄。

畫面上的百分比是 YOLO 分數與 CLIP 支持度相乘後開平方根的排序分數，並非辨識正確的機率。低於 0.50 時會提示結果不確定。
加上 `--mode1-ranking standard` 可恢復原本的排序，或用 `--mode1-rescue off` 只使用 YOLO。
融合排序會把每個物品的兩個名稱（例如 cup/mug）平均使用（加上 `--mode1-prompts single` 可關閉）。在 E0 網路照片上 AP50 由 0.887 升到 0.904、沒有誤判，但旋轉後的照片表現較差；這是暫時的預設，待團隊實拍照片確認。
短影片中，若某張取樣畫面和上一張已偵測的畫面幾乎相同，會直接沿用上一張的結果。
E0 調整僅使用同一批九張網路照片，沒有鑰匙、錢包或藥袋的正例。合成圖片中的四個物品找到三個，原版找到四個，仍待團隊實拍驗證。
CPU 暖機後的處理時間中位數為每張照片 0.365 秒、每段十影格影片 2.686 秒。
請依[環境設定](docs/zh-TW/ENVIRONMENT.md)備妥套件。若暫時沒有權重，可改用離線示範。

```powershell
conda run -n findsee --no-capture-output python -m findsee.app --mode1 demo
```

在本機模式一按「載入示範場景」，將五張 [Wikimedia Commons 授權照片](tests/fixtures/mode1/web/SOURCES.md)加入本機紀錄，再問「遙控器在哪裡」。結果依實際偵測而定，較新的上傳紀錄可能優先顯示。

本機模式一可上傳照片或短影片，填寫地點並偵測儲存後再查詢。可試用 `tests/fixtures/mode1/desk.png` 查詢「遙控器」。
兩種啟動方式都能在模式二上傳圖片，或展開「從短影片擷取影像」，選擇前 60 秒內的時間，按「擷取影像」後再增強。請只使用經同意且已去除個資的素材。

使用 `python -m findsee.mode1 --camera 0 --location desk` 時，需另加 `--interval-seconds` 並指定秒數才會定時拍攝。設定檔中的 300 秒不會自動啟動計時器。Gradio 在本機暫存完整上傳檔案，正常結束時會嘗試清除；程式中斷時，即使目擊紀錄已過期，暫存檔仍可能留存。

若僅需確認離線示範介面可建置（不需權重，也不開啟本機 HTTP 伺服器）：

```powershell
$env:PYTHONPATH = "src;."
conda run -n findsee --no-capture-output python -m findsee.app --mode1 demo --no-launch
```

### 2. 執行單元與契約測試

```powershell
conda run -n findsee --no-capture-output pytest -q
```

### 3. Mode 2 靜態圖片增強與即時相機試跑

```powershell
$env:PYTHONPATH = "src;."
# 靜態合成藥袋小字卡增強並執行 PP-OCR（結果自動附上用藥警語）
conda run -n findsee --no-capture-output python -m findsee.mode2 photo `
  --input tests/fixtures/mode2_zh_synth/small_01.png `
  --output work/tmp/demo_out.png `
  --preset amd --denoise bilateral --ocr

# 即時相機放大鏡（需接上可用的攝影機；影像僅留存記憶體，不寫入硬碟）
conda run -n findsee --no-capture-output python -m findsee.mode2 live --preset cataract
```

---

## 即時進度與追蹤紀錄（英文原件）

下列檔案在每次開發回合都會即時更新，建議直接點選閱讀：

- **專案進度敘事：** [PROGRESS.md](PROGRESS.md)（最新開發里程碑、測試數量與實測紀錄 ID）
- **待辦事項與團隊決策：** [work/BACKLOG.md](work/BACKLOG.md)（`D1`–`D8`、`B-01`–`B-18`、`V-1`/`R-1`/`T-1`–`T-7`/`P-1`–`P-5` 狀態表）
- **檔案與裝置認領看板：** [work/WORKBOARD.md](work/WORKBOARD.md)（進行中與已釋放的工作認領）
- **套件版本鎖定：** [requirements.txt](requirements.txt)
- **變更紀錄：** `change_log/` 目錄（每次邏輯變更皆對應一份紀錄檔）

> **安全提醒：** 切勿將 `.env`、`data/raw/` 原始照片／錄音、下載的模型權重，或含有人臉與個人個資之影像提交至 Git（詳見 [DATA_POLICY.md](docs/zh-TW/DATA_POLICY.md)）。

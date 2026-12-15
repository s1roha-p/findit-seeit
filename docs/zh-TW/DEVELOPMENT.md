# FindSee 開發者指南（繁體中文）

[訪客入口 (README.zh-TW.md)](../../README.zh-TW.md)｜[English developer guide (DEVELOPMENT.md)](../../DEVELOPMENT.md)｜[繁體中文文件總覽](README.md)｜[儲存庫資料夾導覽](REPO_GUIDE.md)

> **閱讀對象：** 專題組員與開發者。本頁與 `docs/zh-TW/` 的繁體中文文件只供人工閱讀；AI 開發代理（Claude Code、Codex、Gemini CLI / Antigravity）與安全防護機制（hooks）仍以英文原版（`CLAUDE.md`、`AGENTS.md`、`GEMINI.md`、`AGENT_ADVISOR.md` 及 `docs/project/`）為唯一規範。

## 目前開發進度（2026-12-15，`main`）

- **已完成：** Mode 1 本機照片／短影片偵測、記憶庫與「我的物品」個人比對（`src/findsee/mode1/`）、Part B 語音找物模組（`src/findsee/voice/`，完整版本預設開啟，`--no-voice` 可關閉；已在一台 Windows 筆電上以上傳的合成語音檔實測 faster-whisper 與 SAPI，紀錄 `20261215T184132Z_B_voice`）、Mode 2 低視能影像增強（`src/findsee/mode2/`）、Gradio 6.32.0 整合網頁介面（`src/findsee/app/`）、評估與資料蒐集工具（`eval/`、`scripts/`），以及在以 `main` 為目標的合併請求（PR）上執行的 CI（`.github/workflows/`、`ci/README.md`）。
- **待完成：** 麥克風即時錄音與經同意的真人語音測試、團隊自拍實測照片（`B-01`、`B-12`）、真人可讀性測試（`B-14`）與期末簡報定稿（詳見 [PROGRESS.md](../../PROGRESS.md) 與 [work/BACKLOG.md](../../work/BACKLOG.md)）。

分工人選仍待確認（決策 D7）。模式一使用開放詞彙偵測，也可用 `python -m findsee.mode1 --camera <編號> --location <地點> --interval-seconds <秒>` 定時拍攝。模式二的處理流程為裁切放大、降噪、CLAHE 局部對比強化、雙立方插值放大、非銳化遮罩銳化，以及顯示模式（高對比 `binary_dark` 或色彩預補償 `color_precomp`）。

## 開發流程

1. 建立環境。最快的方式是 `python start.py setup`（包含語音套件與 Whisper 模型；加上 `--no-voice` 可略過）：
   - 先詢問 conda 環境名稱（按 Enter 即為 `findsee`），再使用或建立該環境（Python 3.11，conda-forge）；沒有 conda 時，改在專案資料夾建立 `.venv`。加上 `--yes` 或非互動執行時不會詢問，直接使用 `findsee`。
   - 安裝 `requirements.txt` 與[環境設定](ENVIRONMENT.md)列出的 CPU 偵測器套件。
   - 把結果記錄在 `.cache/findsee-setup.json`；之後只要需求檔有變更，就會重新設定。

   `python start.py check` 只顯示將會做什麼，不做任何變更。若要手動安裝，請依[環境設定](ENVIRONMENT.md)建立 conda `findsee` 環境（`requirements.txt`）或專案內的 `.venv`：要用真正的模式一偵測，請再安裝該頁列出的 CPU 偵測器套件；要用語音，請再安裝 `requirements-voice.txt`。`start.py` 裡鎖定的版本須與該頁保持一致。
2. 閱讀[四部分分工與時程](WORK_SPLIT.md)，認領負責的部分（Part A–D）並在負責人欄位填上姓名。
3. 在 `part-<a|b|c|d>/<主題>` 分支上開發；在 `work/WORKBOARD.md` 認領檔案；每個邏輯變更都在 `change_log/` 新增一份紀錄；向 `main` 開合併請求（PR），由另一位組員審查，且 CI 必須通過。
4. 使用 AI 開發代理時，請在專案資料夾內、已啟用環境的狀態下啟動。Claude Code 會載入 `CLAUDE.md` 與安全防護機制（hooks），Codex 讀 `AGENTS.md`，Gemini 讀 `GEMINI.md`。每台電腦先執行一次 `python .claude/hooks/selftest.py` 檢查防護機制。
5. 切勿將 `.env`、`data/raw/` 原始照片／錄音、下載的模型權重，或含有人臉與個人資料的影像提交至 Git（詳見[資料隱私與用藥安全政策](DATA_POLICY.md)）。

## 常用指令（Windows PowerShell）

### 1. 啟動整合網頁介面

```powershell
$env:PYTHONPATH = "src;."
conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860
```

接著開啟 http://127.0.0.1:7860（若 Windows 保留了這個連接埠，請改用其他連接埠，例如 `--port 8860`）。

- **模式一（找東西）**：上傳照片或短影片，填寫地點並儲存，再詢問物品在哪裡。想快速試用，可按「載入示範場景」後問「遙控器在哪裡」。「我的物品」可登記一至三張近照，找出某一件特定物品。畫面上的百分比只用來排序，不代表答對的機率。
- **模式二（智慧放大鏡）**：上傳圖片，或從短影片擷取一張畫面，再進行增強。
- 第一次啟動會下載模式一的模型權重（約 380 MB）。若無法偵測，請執行 `python scripts/fetch_mode1_weights.py --check`。沒有權重時可加上 `--mode1 demo`（模式一只用內建範例，不能上傳）。其他選項見 `python -m findsee.app --help`，詳細說明見[環境設定](ENVIRONMENT.md)。
- 語音找物：已安裝 faster-whisper 且有 `models/faster-whisper-small` 時預設開啟；否則應用程式只用文字啟動，並顯示 `Voice requested=auto effective=off (<原因>)`。加上 `--voice` 時缺少模型會直接報錯，`--no-voice` 則關閉語音；只有模式一的頁面為 `python -m findsee.mode1 --voice`（見 [Part B 語音找物](PART_B_VOICE.md)）。
- 請只使用經同意、沒有人物與個資的圖片。上傳的檔案只會留在這台電腦。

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

## 繁體中文文件一覽表

全部 16 份 `docs/project/` 英文核心文件皆已提供完整的繁體中文對照版，外加總覽、資料夾指南與 Part B 語音指南：

| 繁體中文文件 | 英文原版 | 內容說明 |
|---|---|---|
| [繁體中文文件總覽](README.md) | — | 依讀者身分（訪客、組員、簡報與評估、AI 協作）分類的導覽索引 |
| [儲存庫資料夾導覽](REPO_GUIDE.md) | 各資料夾 `README.md` | `src/`、`eval/`、`tests/`、`scripts/`、`data/`、`work/`、`advisor/` 與即時追蹤檔閱讀教學 |
| [期中提案審查](PROPOSAL_REVIEW.md) | [PROPOSAL_REVIEW.md](../project/PROPOSAL_REVIEW.md) | 簡報問題分級（H1–H5 / M1–M5 / L1–L3）、決策項目（D1–D6）與期末 Demo 範圍 |
| [四部分分工與時程](WORK_SPLIT.md) | [WORK_SPLIT.md](../project/WORK_SPLIT.md) | Part A–D 各自負責範圍、交付項目、完成條件與第 1–4 週時程表 |
| [系統架構與函式介面](ARCHITECTURE.md) | [ARCHITECTURE.md](../project/ARCHITECTURE.md) | 端到端資料流、套件目錄結構、共用型別、共用設定、函式契約與評估契約 |
| [評估協定（證據標準）](EVALUATION_PROTOCOL.md) | [EVALUATION_PROTOCOL.md](../project/EVALUATION_PROTOCOL.md) | E0–E2 證據層級、session 切分規則、Mode 1/2 指標定義與結果 JSON 格式 |
| [Mode 2 統計評估計畫書](MODE2_EVAL_BRIEF.md) | [MODE2_EVAL_BRIEF.md](../project/MODE2_EVAL_BRIEF.md) | 凍結版 AMD 主要驗證家族（FWER `<= 0.05`）、`B-12` 試行 1–7 號決策表與 `A-007` 探針 |
| [Mode 2 Demo 與評估操作手冊](MODE2_DEMO_GUIDE.md) | [MODE2_DEMO_GUIDE.md](../project/MODE2_DEMO_GUIDE.md) | PowerShell 環境設定、即時相機、靜態照片 OCR、`「放大看」`、CLI 與 Gradio App 啟動指令 |
| [模式一拍照與框選指南](MODE1_PHOTO_GUIDE.md) | [MODE1_PHOTO_GUIDE.md](../project/MODE1_PHOTO_GUIDE.md) | `B-01` 團隊自拍七類物品的構圖、隱私檢查、場次分組與框選／評估指令 |
| [Part B 語音找物](PART_B_VOICE.md) | 無（英文設定摘要見 [ENVIRONMENT.md](../project/ENVIRONMENT.md)） | 選用的語音查詢（`python -m findsee.mode1 --voice`）：安裝、開發集評估與兩分鐘展示流程 |
| [B-12 實地資料蒐集與清單建置操作指南](B12_COLLECTION_GUIDE.md) | [B12_COLLECTION_GUIDE.md](../project/B12_COLLECTION_GUIDE.md) | B-12 實地拍攝流程、個資遮罩、同意書、字級分組、工作階段切分與就緒稽核指南 |
| [簡報修訂檢核表與 USR 範本](DECK_FIXES_AND_USR_DRAFT.md) | [DECK_FIXES_AND_USR_DRAFT.md](../project/DECK_FIXES_AND_USR_DRAFT.md) | `B-16` 簡報用語修正對照與 `B-15` USR 利害關係人暨實測成效填寫範本 |
| [資料隱私與用藥安全政策](DATA_POLICY.md) | [DATA_POLICY.md](../project/DATA_POLICY.md) | 同意與去識別化規則、資料存放位置、雲端 VLM 上傳限制、用藥警語與資料撤回 |
| [開發環境與套件說明](ENVIRONMENT.md) | [ENVIRONMENT.md](../project/ENVIRONMENT.md) | `conda findsee`／`.venv`、已驗證套件版本、模式一偵測器、Part B 語音設定、模型快取目錄與環境變數名稱清單 |
| [Claude Code 安全防護與限制](HOOKS.md) | [HOOKS.md](../project/HOOKS.md) | 開發防護鉤子（R4–R10、git 詢問 R6）攔截範圍、誤判解法與自我測試方式 |
| [多代理編排與協作方法](ORCHESTRATION_METHOD.md) | [ORCHESTRATION_METHOD.md](../project/ORCHESTRATION_METHOD.md) | MAIN 總控與工作代理分工、階段生命週期、平行雙編排與整合驗證流程 |
| [研究顧問章程：Claude Mythos](RESEARCH_ADVISOR.md) | [RESEARCH_ADVISOR.md](../project/RESEARCH_ADVISOR.md) | 機制設計、對抗審查與關鍵安全漏洞審查顧問的角色規範與委託題目 |
| [理論研究顧問章程：Codex Astra](RESEARCH_ADVISOR_CODEX.md) | [RESEARCH_ADVISOR_CODEX.md](../project/RESEARCH_ADVISOR_CODEX.md) | 統計設計、數學推導與文獻綜合研究顧問的角色規範、產出標準與查驗義務 |
| [效能最佳化研究顧問章程：Gemini 前沿模型](RESEARCH_ADVISOR_GEMINI.md) | [RESEARCH_ADVISOR_GEMINI.md](../project/RESEARCH_ADVISOR_GEMINI.md) | 演算法複雜度、程式碼最佳化、記憶體效率、快取命中、I/O 效率與儲存複雜度研究顧問（Gemini Carbon / Neon）的角色規範、報告型態與 MAIN 實測義務 |

## 即時進度與追蹤紀錄（英文原件）

下列檔案在每次開發回合都會即時更新：

- **專案進度敘事：** [PROGRESS.md](../../PROGRESS.md)（最新開發里程碑、測試數量與實測紀錄 ID）
- **待辦事項與團隊決策：** [work/BACKLOG.md](../../work/BACKLOG.md)（`D1`–`D8`、`B-01`–`B-18`、`V-1`/`R-1`/`T-1`–`T-7`/`P-1`–`P-5` 狀態表）
- **檔案與裝置認領看板：** [work/WORKBOARD.md](../../work/WORKBOARD.md)（進行中與已釋放的工作認領）
- **套件版本鎖定：** [requirements.txt](../../requirements.txt)
- **變更紀錄：** `change_log/` 目錄（每次邏輯變更皆對應一份紀錄檔）

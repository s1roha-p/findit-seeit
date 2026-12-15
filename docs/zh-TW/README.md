# FindSee 繁體中文文件總覽

[回到繁體中文入口 (README.zh-TW.md)](../../README.zh-TW.md)｜[開發者指南 (DEVELOPMENT.md)](DEVELOPMENT.md)｜[English Docs (`docs/project/`)](../project/PROPOSAL_REVIEW.md)｜[English Root (`README.md`)](../../README.md)

> **人工閱讀專用說明：**
> 本目錄（`docs/zh-TW/`）的所有繁體中文文件皆是為了讓專題組員、授課教師、助教與訪客能夠無障礙快速閱讀而建立的完整鏡像。
> **AI 開發代理（Claude Code、Codex、Gemini）與自動化流程仍以英文原版文件（`CLAUDE.md`、`AGENTS.md`、`GEMINI.md`、`AGENT_ADVISOR.md`、`docs/project/`）為唯一規範來源。**

---

## 依閱讀目的快速導覽

### 1. 新訪客／老師／助教：快速了解專案與現況

- **[繁體中文入口 (README.zh-TW.md)](../../README.zh-TW.md)** — 給訪客的專題介紹：兩種模式在做什麼、如何試用、隱私與安全、目前進度。
- **[期中提案審查 (PROPOSAL_REVIEW.md)](PROPOSAL_REVIEW.md)** — 期中 Canva 簡報「多媒體報告」的逐項體檢、風險分級（`H1`–`H5`、`M1`–`M5`、`L1`–`L3`）與建議定案方向。
- **[專案進度敘事 (PROGRESS.md，英文即時紀錄)](../../PROGRESS.md)** — 從創庫至今每一個開發回合的成果、證據與紀錄編號。

### 2. 組員認領分工、開發架構與資料規範

- **[開發者指南 (DEVELOPMENT.md)](DEVELOPMENT.md)** — 開發進度、開發流程、常用指令、全部文件一覽表與即時追蹤檔（英文版見根目錄 `DEVELOPMENT.md`）。
- **[四部分分工與時程 (WORK_SPLIT.md)](WORK_SPLIT.md)** — Part A（尋物視覺與記憶）、Part B（語音互動與推理）、Part C（低視能影像增強）、Part D（整合、評估與成果）的責任範圍、交付項目與四週時程。
- **[系統架構與函式介面 (ARCHITECTURE.md)](ARCHITECTURE.md)** — 端到端資料流圖、完整檔案樹、共用型別（`types.py`）、共用設定（`config.py`）、各模組函式契約與 `eval/` 評估介面。
- **[開發環境與套件說明 (ENVIRONMENT.md)](ENVIRONMENT.md)** — `conda findsee`／`.venv` 建立方式、已驗證套件清單（含 `gradio==6.32.0` 與 `paddleocr==3.7.0`）、模型快取路徑與環境變數名稱。
- **[資料隱私與用藥安全政策 (DATA_POLICY.md)](DATA_POLICY.md)** — 居家拍攝與錄音同意原則、個資遮蔽項目、雲端 VLM 上傳界線、藥袋警語規定與資料撤回流程。
- **[儲存庫資料夾導覽 (REPO_GUIDE.md)](REPO_GUIDE.md)** — 彙整 `src/`、`eval/`、`tests/`、`scripts/`、`data/`、`work/`、`advisor/` 的用途與日常查看的即時檔案。

### 3. 操作 Demo、實測評估與修改簡報

- **[Mode 2 Demo 與評估操作手冊 (MODE2_DEMO_GUIDE.md)](MODE2_DEMO_GUIDE.md)** — 如何在 Windows PowerShell 啟動 Gradio 整合網頁介面（`python -m findsee.app`）、Mode 2 即時相機與靜態照片、「放大看」ROI 裁切銜接與各項診斷 CLI。
- **[模式一拍照與框選指南 (MODE1_PHOTO_GUIDE.md)](MODE1_PHOTO_GUIDE.md)** — `B-01` 團隊自拍七類目標物品的構圖規範、隱私檢查、場次分組與框選／評估指令。
- **[Part B 語音找物 (PART_B_VOICE.md)](PART_B_VOICE.md)** — 選用的語音查詢（`python -m findsee.mode1 --voice`）：安裝、開發集評估與兩分鐘展示流程。
- **[B-12 實地資料蒐集與清單建置操作指南 (B12_COLLECTION_GUIDE.md)](B12_COLLECTION_GUIDE.md)** — 實地拍攝目標文件類型、鏡頭前實體遮罩檢查清單、同意書紀錄、字級分組、工作階段切分及 `build_manifest.py` 操作步驟。
- **[評估協定（證據標準）(EVALUATION_PROTOCOL.md)](EVALUATION_PROTOCOL.md)** — `E0`／`E1`／`E2` 三級證據規則、session 切分方式、Mode 1 與 Mode 2 評估指標與 `work/results/*.json` 格式。
- **[Mode 2 統計評估計畫書 (MODE2_EVAL_BRIEF.md)](MODE2_EVAL_BRIEF.md)** — 凍結版 AMD 雙終點驗證規則（FWER `<= 0.05`）、`B-12` 開發集 2–4 session 試行停走決策表（`A-009`）與 `A-007` 自適應二值化診斷探針規範。
- **[簡報修訂檢核表與 USR 範本 (DECK_FIXES_AND_USR_DRAFT.md)](DECK_FIXES_AND_USR_DRAFT.md)** — `B-16` 投影片名詞修正（如 `抗噪性`、`系統設計`）與 `B-15` USR 利害關係人暨實測成果填空範本。

### 4. 了解本儲存庫的 AI 協作與安全護欄機制

- **[Claude Code 安全防護與限制 (HOOKS.md)](HOOKS.md)** — 說明 `.claude/hooks/guard.py` 如何阻擋越界存取、保護 `.env`、要求 Git 發布確認（`R6`）及常見誤擋排除方式。
- **[多代理編排與協作方法 (ORCHESTRATION_METHOD.md)](ORCHESTRATION_METHOD.md)** — MAIN 總控、工作代理、`LANES.md` 契約凍結合約與平行雙編排整合步驟。
- **[研究顧問章程：Claude Mythos (RESEARCH_ADVISOR.md)](RESEARCH_ADVISOR.md)** — 深度設計、機制診斷、對抗審查與關鍵安全漏洞審查規則。
- **[理論研究顧問章程：Codex Astra (RESEARCH_ADVISOR_CODEX.md)](RESEARCH_ADVISOR_CODEX.md)** — 統計檢定力設計、影像演算法數學推導與低視能文獻綜合規範。
- **[效能最佳化研究顧問章程：Gemini 前沿模型 (RESEARCH_ADVISOR_GEMINI.md)](RESEARCH_ADVISOR_GEMINI.md)** — Gemini Carbon / Neon 的演算法複雜度、程式碼最佳化、記憶體效率、快取命中、I/O 效率與儲存複雜度研究規範。

---

## 全部繁體中文鏡像清單（對應 `docs/project/` 16 份原檔）

1. [PROPOSAL_REVIEW.md](PROPOSAL_REVIEW.md) ← [英文原版](../project/PROPOSAL_REVIEW.md)
2. [WORK_SPLIT.md](WORK_SPLIT.md) ← [英文原版](../project/WORK_SPLIT.md)
3. [ARCHITECTURE.md](ARCHITECTURE.md) ← [英文原版](../project/ARCHITECTURE.md)
4. [EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md) ← [英文原版](../project/EVALUATION_PROTOCOL.md)
5. [MODE2_EVAL_BRIEF.md](MODE2_EVAL_BRIEF.md) ← [英文原版](../project/MODE2_EVAL_BRIEF.md)
6. [MODE2_DEMO_GUIDE.md](MODE2_DEMO_GUIDE.md) ← [英文原版](../project/MODE2_DEMO_GUIDE.md)
7. [DECK_FIXES_AND_USR_DRAFT.md](DECK_FIXES_AND_USR_DRAFT.md) ← [英文原版](../project/DECK_FIXES_AND_USR_DRAFT.md)
8. [DATA_POLICY.md](DATA_POLICY.md) ← [英文原版](../project/DATA_POLICY.md)
9. [ENVIRONMENT.md](ENVIRONMENT.md) ← [英文原版](../project/ENVIRONMENT.md)
10. [HOOKS.md](HOOKS.md) ← [英文原版](../project/HOOKS.md)
11. [ORCHESTRATION_METHOD.md](ORCHESTRATION_METHOD.md) ← [英文原版](../project/ORCHESTRATION_METHOD.md)
12. [RESEARCH_ADVISOR.md](RESEARCH_ADVISOR.md) ← [英文原版](../project/RESEARCH_ADVISOR.md)
13. [RESEARCH_ADVISOR_CODEX.md](RESEARCH_ADVISOR_CODEX.md) ← [英文原版](../project/RESEARCH_ADVISOR_CODEX.md)
14. [RESEARCH_ADVISOR_GEMINI.md](RESEARCH_ADVISOR_GEMINI.md) ← [英文原版](../project/RESEARCH_ADVISOR_GEMINI.md)
15. [B12_COLLECTION_GUIDE.md](B12_COLLECTION_GUIDE.md) ← [英文原版](../project/B12_COLLECTION_GUIDE.md)
16. [MODE1_PHOTO_GUIDE.md](MODE1_PHOTO_GUIDE.md) ← [英文原版](../project/MODE1_PHOTO_GUIDE.md)

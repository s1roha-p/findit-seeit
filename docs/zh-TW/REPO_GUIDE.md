# 儲存庫資料夾與即時追蹤檔導覽（組員與訪客專用）

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[繁體中文入口](../../README.zh-TW.md)｜[開發者指南](DEVELOPMENT.md)｜[繁體中文文件總覽](README.md)｜[English Root](../../README.md)
> 本頁整合了各子資料夾 `README.md` 的用途說明與日常協作時最常查看的即時追蹤檔；英文原版契約（`CLAUDE.md`、`AGENTS.md`、`GEMINI.md`、`AGENT_ADVISOR.md` 及各目錄 `README.md`）仍為 AI 代理的唯一規範。

---

## 1. 程式碼、測試與資料資料夾一覽

下表對應各目錄底下的 `README.md` 內容，並反映截至 **2026-12-15（`main`）** 的實際程式碼狀態：

| 目錄 | 英文說明檔 | 用途與目前實際內容 |
|---|---|---|
| `src/findsee/` | [src/README.md](../../src/README.md) | 專案主套件。目前 **`mode1/`（Part A 偵測、記憶庫、短影片、示範場景與「我的物品」）**、**`mode2/`（Part C 完整管線與即時模式）**、**`app/`（Part D Gradio 6.32.0 整合網頁介面與控制器）**、**`voice/`（Part B 選用語音找物，`python -m findsee.mode1 --voice`）**、共用 **`types.py`** 與 **`config.py`** 皆已實作。 |
| `eval/` | [eval/README.md](../../eval/README.md) | 評估工具與基準測試腳本（規則見 [EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md)）。已包含 `simulate.py`、`ocr.py`、`records.py`、`manifest.py`、`mode2_visuals.py`、`eval_mode2_ocr.py`、`bench_mode2_fps.py`、`bench_mode2_camera.py`、`legibility.py`、`mode2_diagnostics.py`、`binary_probe.py`、`dev_pilot.py`、`eval_mode1_detect.py`、`eval_mode1_lastseen.py`、`mode1_ap.py` 與 Part B 的 `eval_voice.py`。 |
| `tests/` | [tests/README.md](../../tests/README.md) | `pytest` 自動化測試，按模組分為 `tests/mode1/`、`tests/voice/`、`tests/mode2/`、`tests/eval/`、`tests/app/` 及共用 `tests/test_config_and_types.py`、`tests/test_build_manifest.py`、`tests/test_prepare_legibility_kit.py`、`tests/test_annotate_mode1.py`、`tests/test_fetch_mode1_weights.py`。`tests/fixtures/` 存放精簡的合成字卡與完全去識別化範例圖檔（最新測試數量見 `PROGRESS.md`）。 |
| `ci/`、`.github/workflows/` | [ci/README.md](../../ci/README.md) | GitHub Actions 自動化檢查、CPU A/B 效能比較、離線示範容器與桌面封裝。 |
| `scripts/` | [scripts/README.md](../../scripts/README.md) | 非核心應用的輔助腳本（包含 `annotate_mode1.py` 模式一框選與合併工具、`fetch_mode1_weights.py` 模式一套件檢查與權重驗證下載、`build_manifest.py` 實地資料清單建置與就緒稽核、`prepare_legibility_kit.py` 真人可讀性主試包、匯出 Demo 片段與簡報圖表），嚴禁寫入專案根目錄之外。 |
| `data/` | [data/README.md](../../data/README.md) | 遵循 [DATA_POLICY.md](DATA_POLICY.md)。`raw/`（原始照片與錄音）、`runtime/`（執行期快照與記憶庫）與 `private/`（真實藥袋標準答案伴隨對照檔與由 `data/raw/` 衍生之影像）受 `.gitignore` 忽略，組員間改以團隊私人雲端硬碟共享；`manifests/*.csv`（含檔名、session、split、sha256、同意備註、字級頻帶與標準答案文字）則納入 Git 追蹤。 |
| `work/` | [work/README.md](../../work/README.md) | 協作與證據核心目錄，包含 `WORKBOARD.md`、`BACKLOG.md`、`results/`（不變式 JSON 評估紀錄）、`claude-main/`、`codex-main/`、`gemini-main/`（工作紀錄）、`archive/`，以及不入版的 `tmp/` 與 `models/`。 |
| `work/results/` | [work/results/README.md](../../work/results/README.md) | 每次正式評估產生的單一 JSON 紀錄，命名為 `<UTC 時間戳>_<Part>_<簡稱>.json`。採不可覆寫原則（若需修正須產生引用舊紀錄的新紀錄檔），僅儲存數據、設定與雜湊，嚴禁放入人像或錄音。 |
| `advisor/` | [advisor/README.md](../../advisor/README.md) | `claude/`、`codex/`、`gemini/` 三組顧問工作區（包含 `advice.md`、`analysis.md`、`reports/`、`memory/advisor-state.md` 與暫存 `tmp/`）。顧問僅可寫入自己的顧問目錄；開發代理在 `advice.md` 以 `[ACK]`／`[DONE]`／`[REJECTED]` 與 `> main:` 回覆。現已有 Codex Astra 的理論研究報告 `T-1`–`T-7`，以及 Claude Mythos 的對抗與防呆審查 `R-1`、`V-1`（`A-001`–`A-026`）。 |

---

## 2. 組員平時最常查看的即時追蹤檔案

由於專案進度與分工狀態每回合都會變動，這些檔案維持英文原版並直接即時維護，建議搭配閱讀：

1. **[PROGRESS.md](../../PROGRESS.md)（專案進度日誌）**
   按時間由舊到新排列，記錄每一回合由哪個代理完成、做了什麼、測試與實測數據（含 `work/results/` 紀錄編號）以及對應的 `change_log/`。
2. **[work/BACKLOG.md](../../work/BACKLOG.md)（待辦項目與定案清單）**
   - **Decisions (`D1`–`D8`)：** 需要全體組員拍板的技術選項（目前 `D6` UI 框架已定案為 `Gradio 6.32.0`，其餘待確認）。
   - **Work items (`B-01`–`B-18`)：** 四個部分的工作清單與最新狀態（`OPEN` / `DOING` / `DONE`）。
   - **Research commissions：** 研究顧問任務追蹤（Codex Astra `T-1`–`T-7` 已完成；Claude Mythos `V-1`、`R-1` 已完成並進入主線審核與修復；Gemini 前沿模型的效能最佳化任務 `P-1`、`P-2`、`P-5` 已完成，`P-3`、`P-4` 仍為提議、待指派）。
3. **[work/WORKBOARD.md](../../work/WORKBOARD.md)（檔案與裝置認領看板）**
   顯示目前進行中與已結束的認領紀錄，確保多人在不同工作階段不互相覆蓋檔案或搶佔同一台攝影機／GPU。
4. **`change_log/`（變更紀錄資料夾）**
   每次程式碼或工具鏈的邏輯改動都會留下一筆帶有時間戳的 Markdown 紀錄（包含測試結果與檔案清單）。

---

## 3. 給 AI 代理看的根目錄合約檔（無需組員手動翻譯）

根目錄另外有四份英文合約檔專供 AI 開發工具啟動時自動讀取，**僅在此列出定位供組員了解，請勿修改或將中文版當作代理規範**：

| 檔案 | 讀取對象 | 主要功能 |
|---|---|---|
| [CLAUDE.md](../../CLAUDE.md) | 全體 MAIN 代理（Claude Code 入口） | 專案總規則、證據標準、驗收門檻、Git 規範（`R6`）與資料安全紅線 |
| [AGENTS.md](../../AGENTS.md) | 跨工具合約（Codex 入口） | 定義 `MAIN` 與 `ADVISOR` 的角色與寫入權限邊界 |
| [GEMINI.md](../../GEMINI.md) | Gemini CLI / Antigravity 入口 | Gemini 代理遵循同級規則、自主檢查與作業紀錄目錄規範 |
| [AGENT_ADVISOR.md](../../AGENT_ADVISOR.md) | 各類 `ADVISOR` 顧問工作階段 | 規定顧問只讀不跑測試、不改主程式，僅能寫入自己顧問資料夾的契約 |

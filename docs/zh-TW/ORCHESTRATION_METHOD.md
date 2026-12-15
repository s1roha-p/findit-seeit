# 協作編排方法 — MAIN 工作階段如何透過子代理執行較大型任務

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/ORCHESTRATION_METHOD.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

本方法不綁定特定代理工具：Claude 使用其 Agent 工具搭配 `.claude/agents/stage-runner.md`；Codex 與 Gemini 則改用各自的工作者機制（於 T3 Code 中為 `delegate_task`；見下方「平行編排者」）或自行執行該階段。若與 `CLAUDE.md` 及 `AGENTS.md` 衝突，以後兩者為準。

## 工作階段開始：確認角色與可用代理

沒有任何工作階段會自動閱讀本文件；`AGENTS.md`（「Role selection」）會指向這裡的第一條規則。

1. **詢問角色：** 使用者啟動的工作階段，若第一則訊息沒有指派角色（沒有寫明「你是 MAIN／主導者／ADVISOR」、不是主導者寫的任務文字、啟動時也沒有設定 `FINDSEE_AGENT_ROLE=ADVISOR`），須在認領工作前向使用者詢問一次：自己是否為 MAIN（在 T3 Code 中即主導者）。由主導者啟動的工作階段（`delegate_task` 子代理、以 `t3_thread_launch`／`t3_thread_send` 啟動或重用的執行緒）及其工作者，依任務文字取得角色，不必詢問。
2. **詢問可用代理：** 在 T3 Code 中擔任 MAIN／主導者、且尚未被告知可使用哪些其他供應商代理的工作階段，須在同一則訊息中詢問使用者：目前可用的供應商與模型（Claude、Codex、Gemini／Antigravity；用量額度會變動），以及要重用哪些現有執行緒（同儕編排者執行緒、研究顧問執行緒，例如 Codex Astra）。`orchestrator_capabilities` 只列出已設定的項目，不代表使用者希望使用哪些。請將回答記錄於工作階段資料夾（或泳道規劃檔），並據此規劃。


- **編排者（MAIN 工作階段）：** 確立事實、撰寫階段簡報（stage brief）、認領工作、為每個階段啟動一名工作者（worker）、從檔案查核交回結果、裁決工作者無權決定的事項、發布紀錄、清理暫存並向使用者回報。單一組員機器上同時最多執行兩名工作者，且其中至多一名使用 GPU 或攝影機。
- **工作者（Worker）：** 嚴格依階段簡報步驟執行、記錄所有細節，並以交回報告（hand-back）作結。不得擅改範圍、介面、預設參數或治具（harness）檔案，亦不得安裝套件、下載、commit 或 push。需要決策時，應於報告中發問並停止；由編排者裁決後繼續同一工作者。兩名工作者的上限在執行運算任務（測試、評估、應用程式、GPU、攝影機）時，涵蓋同機器上所有編排者合計；純編輯工作者之額度請見「平行編排者」。
- **使用者（Part 負責人）：** 決定安裝、下載、新增個人資料、影響其他 Part 的介面變更、git 發布與開發節奏。

## 階段生命週期

1. **先查事實：** 閱讀該階段所承接的紀錄；確認程式碼錨點（`ARCHITECTURE.md` 與實際程式碼之函式名稱與簽章）、輸入（清單、測試樣本、現有權重檔）與裝置狀態。
2. **撰寫簡報：** 存於 `work/<agent>-main/<session>/subagents/<STAGE>_<slug>.md`，內容包含：附有界線的標題、已定案事項（附出處）、具精確指令與判讀方式的編號步驟、紀錄檔與章節結構、禁止事項、交回格式。
3. **認領工作：** 登記於 `work/WORKBOARD.md`。
4. **啟動工作者：** 提供簡報路徑與常設規則（專案環境、禁止安裝或 git 發布、暫存置於 `work/tmp/<session>/<stage>/`、腳本寫入檔案後以路徑執行）。
5. **執行期間：** 回應使用者提問；不預先臆測執行結果。
6. **從檔案查核交回結果：** 重跑具名測試、開啟紀錄檔、檢查雜湊摘要。無法驗證的主張僅能標明為工作者主張，或不予發布。檢視顧問尚待處理的 HIGH 條目。
7. **裁決：** 處理工作者無法決定的事項、記錄理由，必要時延續同一工作者。
8. **發布：** 新增 `PROGRESS.md` 條目、更新待辦清單列位、釋放工作板認領、補齊變更紀錄。
9. **清理：** 移除該階段的暫存資料夾。
10. **回報使用者：** 先講結果，再附含證據層級的證據、未完成項目，以及需使用者拍板的事項。

## 平行編排者（多個 MAIN 同時負責同一 Part）

兩至三名 MAIN 編排者（Claude、Gemini，以及後續的 Codex）可同時在同一 Part 上協作，各自管理自己的工作者。首次試行紀錄：Part C，2026-11-22，`work/claude-main/C-20261122T1606Z-claude-0984/LANES.md`。

**主導者（Lead）：** 其中一名編排者為主導者（即使用者啟動的工作階段）。僅由主導者確立事實、撰寫泳道規劃檔（lanes file）、啟動其他編排者、撰寫 `PROGRESS.md`、待辦清單與 `docs/`、整合各泳道成果，並向使用者回報。其餘編排者於各自泳道內執行上述階段生命週期，並向主導者交回成果。

**泳道規劃檔** `work/<lead>-main/<session>/LANES.md`，須於任一泳道啟動前完成：

1. 各泳道所需之共通事實（現有狀態、環境與裝置狀態）。
2. 各泳道共同遵循的凍結介面：簽章、型別、數值範圍、錯誤行為、測試可檢核的不變量。各泳道依據此文字而非彼此程式碼撰寫測試，以便同步開工；測試泳道會被要求不得開啟實作檔。結尾須附上**「未指定項目（請勿斷言）」**清單——例如參數型別錯誤時的例外型別、四捨五入平手規則、內部濾波參數——避免泳道在契約保留空間上耗費判斷。後續輪次應附加新章節（2R、2S ...），不可修改已凍結章節。
3. 每個泳道一列：編排者、工作階段 ID、彼此**互斥（disjoint）**的可寫入檔案集合、工作者額度。為後續可能加入的編排者保留預留列；第三名編排者加入時只需填入該列，無須更動其餘內容。
4. 整合步驟。

**共用檔案：** 每名編排者僅可寫入所屬泳道的檔案、自己的 `work/<agent>-main/<session>/` 資料夾、自己的 `change_log/` 檔案，以及自己的工作板列位。主導者於啟動各泳道前先為每條泳道建立列位；非主導編排者僅能編輯自己那一列的**最後一格**（編輯前須立即重讀）以記錄交回狀態，並由主導者於整合時統一釋放列位（此為工作板自行釋放規則之例外）。同一台機器共用同一份工作目錄：任何人均不得切換分支、commit 或執行會觸發詢問的 git 指令。若各泳道需要獨立檢出（checkout），由主導者向使用者請示，完成後透過合併請求（PR）合回。

**工作者額度：** 僅編輯檔案的工作者，每名編排者至多兩名。執行運算的工作者則跨所有編排者共用「角色分工」一節之整機上限（兩名，其中至多一名使用 GPU 或攝影機）；具體額度由泳道規劃檔分配。

**T3 Code 啟動配方**（`delegate_task`；主導者須先呼叫一次 `orchestrator_capabilities`；任務文字必須自足，因為子代理不含父工作階段歷史）：

| 編排者 | 編排者目標 | 所屬工作者 |
|---|---|---|
| Claude | 使用者啟動的工作階段，或 `providerInstanceId: claudeAgent` | Agent 工具、`stage-runner`（`.claude/agents/stage-runner.md`） |
| Gemini | `providerInstanceId: antigravity`，模型 `gemini-pro-orchestrator-neon`，`thought_level: high` | `delegate_task` 至 `antigravity` / `gemini-4-neon`，`thought_level: medium` |
| Codex | `providerInstanceId: codex`，模型 `gpt-6.2-sol`，`reasoningEffort: high`（透過 `t3_thread_launch` `options: [{"id": "reasoningEffort", "value": "high"}]`；已於 2026-11-26 在 `C-20261126T0530Z-codex-7c2d` 驗證） | `delegate_task` 至 `codex` / `gpt-6.2-sol`，`options: {"reasoningEffort": "medium"}` |

**子任務或獨立執行緒：** 非主導編排者可以 `delegate_task` 子代理形式執行（完成時會自動喚醒主導者），或在需要使用者直接觀看與引導時，以獨立頂層 T3 執行緒執行（`t3_thread_launch` 搭配 `workspaceStrategy: root` 共用工作目錄，`modelSelection` 依上表編排者目標設定）。頂層執行緒結束時不會喚醒主導者，因此兩件事都要做：將交回內容寫入 `work/<agent>-main/<session>/HANDBACK.md`（並在最終回覆中重述），**同時**以 `t3_thread_send` 傳訊息給主導者（不可使用 `freshContext`，否則會清除主導者的脈絡），用幾行說明結果並附上 `HANDBACK.md` 路徑。主導者送給執行緒的每份任務文字都須附上自己的執行緒 ID（及 `environmentId`）。檔案是紀錄，訊息負責喚醒；若傳送失敗，執行緒須在 `HANDBACK.md` 與最終回覆中註明。主導者從檔案查核，仍可透過 `t3_thread_wait` 等待、以 `t3_thread_read` 讀取。研究顧問執行緒亦同，交回內容寫在各自的 `advisor/<agent>/` 資料夾。若要將執行中的子代理移至獨立執行緒，請先取消子代理（`task_cancel`，同時停止其執行中的 runner）、檢視其已寫入內容，再以相同工作階段 ID 啟動新執行緒並指示從該工作階段資料夾接續。為避免多輪次衍生過多頂層執行緒，應以 `t3_thread_send` 重用現有閒置的同儕編排者執行緒（展開獨立輪次或盲測輪次時傳入 `freshContext: true`，避免前期脈絡外洩至新契約）。研究顧問（Codex Astra RESEARCH ADVISOR、Claude Mythos RESEARCH ADVISOR，以及使用 Carbon 或 Neon 的 Gemini frontier RESEARCH ADVISOR）一律以獨立頂層平行 T3 執行緒啟動（`t3_thread_launch` 搭配 `workspaceStrategy: root`，跨委託時以 `t3_thread_send` 重用，獨立審查輪次加上 `freshContext: true`），不可作為 `delegate_task` 子代理啟動。

上述模型名稱為 2026-11-22 所提供之版本（Codex 於 2026-11-26 核對）；重複使用前請再次檢查 `orchestrator_capabilities`。子代理或執行緒的 `runtimeMode` 不得高於主導者本身（T3 會以 `runtime_mode_escalation_denied` 拒絕）；若需 `full-access` 編排者，使用者須先將主導執行緒切換為 full access。Antigravity 無 `auto` 模式：自 `auto` 主導者啟動的 Gemini 執行緒會繼承 `auto-accept-edits`。非 Claude 編排者不受守衛監控，因此其任務文字必須重申須依契約遵守的守衛規則（`docs/project/HOOKS.md`）。

**整合（主導者）：** 首先在不輕信交回報告的前提下進行稽核：比對 `git status --short` 與各泳道可寫入集合（集合外之任何路徑均列為異常），並掃描新增程式碼中的非 ASCII 位元組。接著逐一閱讀每條泳道的每個檔案，對照實作與泳道規劃檔核對每一條測試斷言；若不一致，依凍結介面判定為程式碼缺陷或測試缺陷，並由負責該檔案的泳道修正（延續該編排者處理，除非其已結束且泳道規劃檔另有授權，否則主導者不得代為修改其檔案）。最後依上述步驟 8–10 發布，並以 `(claude)`、`(gemini)`、`(codex)` 標註各編排者的重點條目。

# Claude Code 掛鉤（Hooks）— 守衛機制的功能與限制

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/HOOKS.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

相關檔案：`.claude/settings.json`（掛鉤設定與權限清單）、`.claude/hooks/guard.py`（檢查邏輯）、`.claude/hooks/selftest.py`（模擬負載測試）、`.claude/settings.local.example.json`。此守衛（guard）提供部分工具輸入檢查與提醒；它並非完整沙盒，且僅能監看 **Claude Code** 的工具呼叫。Codex 與 Gemini 則依專案契約遵守相同規則（`AGENTS.md`、`GEMINI.md`）。

變更紀錄：`change_log/2026-11-20_00-00_initial-pack.md`。

## 事件（Events）

| 事件 | 行為 |
|---|---|
| SessionStart | 印出專案規則、角色、環境狀態與閱讀順序 |
| PreToolUse Bash/PowerShell | 檢查根目錄外路徑、環境變數／機密參照、破壞性指令、安裝、角色範圍、治具（harness）寫入與環境；git 規則改為詢問（ASK） |
| PreToolUse Read/Glob/Grep | 檢查根目錄外路徑與禁止存取的檔名 |
| PreToolUse Write/Edit/MultiEdit/NotebookEdit | 檢查根目錄外路徑、ADVISOR 寫入範圍、治具與 git 相關路徑、產物檔案、內容機密；寫入 `data/` 會詢問 |
| PostToolUse writes | 提醒註解／docstring 與變更紀錄；檢查套件程式碼中的 `print()` |
| Stop | 若撰寫了程式碼卻尚未補上 `change_log/` 條目與 `work/WORKBOARD.md` 列位，阻擋一次 |

## 規則一覽

| 規則 | 拒絕（Deny） | 詢問（Ask） | 允許（Allow） |
|---|---|---|---|
| 1 專案根目錄 | 根目錄以外的路徑（`~/.claude` 下本專案資料夾除外） | | |
| 2 `.env`、`secrets/` | 一切讀取、寫入、印出 | | |
| 3 執行環境 | 未啟用或未指定 conda `findsee` 或專案 `.venv` 即啟動 Python | | `conda run -n findsee`、`.venv/bin/python`、`.venv\Scripts\python`、`uv run` |
| R4 治具（Harness） | `AGENT_ADVISOR.md`、`.mcp.json`、`.claude/`、`.agents/`、`.codex/`、`.gemini/`（任意深度） | `CLAUDE.md`、`AGENTS.md`、`GEMINI.md`、`CLAUDE.local.md`（任意深度） | 設定 `FINDSEE_ALLOW_HARNESS_EDIT=1` 時全部允許；位於 `work/tmp/` 下的治具資料夾 |
| R5 ADVISOR | 寫入 `advisor/claude/` 以外路徑；啟動應用程式、測試、`eval/`、`scripts/`、`src/`、MAIN 工作階段工具 | 變更性 git 操作（R6） | 讀取；僅寫入 `advisor/claude/tmp/` 的低成本檢查 |
| R6 Git | | push、pull、merge、rebase、cherry-pick、fetch --prune、reset --hard/--merge、clean、stash、filter-*、checkout/restore/switch、刪除分支／標籤、reflog expire、gc --prune、update-ref -d、`-C`/`--git-dir`/`--work-tree`、`GIT_DIR`/`GIT_WORK_TREE`、`git config` 寫入、`git -c`/`--config-env`、`GIT_CONFIG_*`、寫入 `.git/` 或 `.gitmodules`、commit | status、diff、log、show、add、apply、fetch、`checkout -b`/`switch -c`（不含 `-f`/`-m`）、`git config --get/--list` |
| R7 產物／資料 | 手動寫入 `models/`、`.cache/`、`runs/`、`work/models/`、權重檔、圖片、音訊、影片（`docs/`、`advisor/` 除外） | 所有針對 `data/` 的檔案工具寫入 | |
| R8 系統 | 遞迴刪除、`sudo`、GPU 重置、`pip`/`conda`/`uv` 套件變更、將下載內容管線導向 shell 執行 | 終止程序（process kills）、網路下載 | |
| R10 憑證 | 印出 `*KEY*`/`*SECRET*`/`*TOKEN*`/`*PASS*` | | |

## R6：git 詢問規則

凡守衛辨識到的 git 或 git 相關指令，皆會請求使用者確認，而非直接拒絕：

- 所有 git 規則——包含文字樣式、詞彙規則（縮寫選項、`git.exe`、位於 `bash -c`、`eval`、`trap`、`find -exec`、命令替換內的指令）、`git config` 寫入規則、單次組態規則，以及 `GIT_DIR` / `GIT_CONFIG_*` 指派規則——皆會產生一則**確認請求**，說明該指令的動作並以 `(R6)` 結尾。
- 透過檔案工具或 shell 重導向／`cp`／`mv`／`tee`／硬連結寫入 `.git` 資料夾（或 `.git` 指標檔）與 `.gitmodules` 同樣會詢問。ADVISOR 仍會因其寫入範圍限制而遭拒，此屬角色規則而非 git 規則。
- **git 確認絕不會放行任何被其他規則拒絕的指令列。** 守衛會先通過所有非 git 檢查，才彙整並詢問 git 理由：`git push; cat .env`、`git add . && rm -rf work/results`、`git -C /etc status`、`git config core.hooksPath /tmp/h`、`git push && pip install x` 一律拒絕。
- `.claude/settings.json` 將常見 git 指令列於 `permissions.ask`（而非 `deny`）：若設為 settings deny，會於掛鉤詢問前即遭拒絕。
- 所有角色一律拒絕的情況：巢狀深度超過三層的指令列（`eval`、`bash -c`、`$( )` 等）、過於複雜無法於限時內解析的指令列，以及因多次 `cd` 導致可能資料夾過多的指令列。這些屬解析器限制而非 git 規則；請展開撰寫或改寫為腳本檔案。

應核准哪些請求：你主動要求的 commit 與 push；絕不核准你未要求的 `core.hooksPath`、`core.fsmonitor`、alias、pager、editor 或 credential-helper 設定（每一項都會讓 Git 執行外部程式）；絕不核准寫入 `.git/hooks/`。

## 守衛可能誤擋的指令型態與改寫方式

| 被阻擋的指令型態 | 觸發規則 | 改寫方式 |
|---|---|---|
| 指令中出現任何 `..`，包含 `echo` 中的刪節號 `...` | 上層路徑掃描（parent-path scan） | 改用 `----` 作為分隔符號；使用相對於根目錄的路徑 |
| 行內程式碼中出現貌似絕對路徑的引號片段（`'/result.json'`） | 絕對路徑掃描（absolute-path scan） | 以 Write 工具將程式碼寫成腳本檔，再以引數傳入路徑 |
| 任何 `/tmp` 路徑，包含用戶端背景任務輸出 | 絕對路徑掃描 | 將日誌寫入 `work/tmp/<session>/` |
| `$HOME` 或 `${HOME}` | 外部變數掃描（outside-variable scan） | 維持於專案根目錄內 |
| 萬用字元後接路徑尾段（`x_*/manifest.json`） | 絕對路徑掃描 | 先 `cd` 進入上層資料夾，或使用 `find <dir> -name manifest.json` |
| Heredoc（`<<EOF ... EOF`） | 所有掃描規則皆套用於本文 | 以 Write 工具建立檔案並依路徑執行 |
| 未啟用環境時執行 `cat eval/x.py` 或含 `python` 字樣的 grep 樣式 | 直譯器啟動檢查 | 啟用或指定環境，或改用 Read / Grep 工具 |
| `cd <root>; ...`（根目錄絕對路徑緊接 `;`） | `cd` 目標檢查 | 省略 `cd`（shell 預設即於根目錄啟動），或改為 `cd <root> && ...` |
| ADVISOR 執行 `cat eval/...` 或 `grep ... scripts/...` | ADVISOR 提及規則 | 改用 Read / Grep 工具 |

## 已知限制

- 僅涵蓋 Claude Code。Codex 與 Gemini 需依賴各自的工具限制設定（`.codex/`、`.gemini/settings.json`，由使用者管理）或依契約遵守規則。
- 若以專案內非 `.venv` 的相對路徑呼叫直譯器（例如 `venv/bin/python`），環境檢查將無法辨識為 Python 啟動。
- Shell 讀取器屬啟發式分析，並非完整 shell 解析器：透過變數、別名、函式、腳本組裝的指令，或自行執行 git／刪除檔案的程式不會被偵測；Python 內的 `subprocess` 呼叫亦不會被偵測。
- 掛鉤逾時或啟動 shell 的 PATH 中缺少 `python`，可能導致用戶端將掛鉤視為非阻擋式；請於實際工作階段中以 `/hooks` 檢查。

## 設定與驗證

在專案根目錄下且已啟用專案環境時執行：

```bash
python .claude/hooks/selftest.py                               # MAIN
FINDSEE_AGENT_ROLE=ADVISOR python .claude/hooks/selftest.py    # ADVISOR
FINDSEE_ALLOW_HARNESS_EDIT=1 python .claude/hooks/selftest.py  # MAIN with harness edits allowed
```

每次執行都會在 `.claude/state/` 與 `work/tmp/` 下建立並移除少數測試暫存檔；請依序執行這三項，不可平行執行。2026-11-20 於裝有 Python 3.13 的 Linux 容器中（未接上實際 Claude Code 工作階段），三次執行均以 0 失敗通過（MAIN 與允許治具編輯模式各 843 個案例，ADVISOR 為 847 個案例；無跳過案例）。尚未驗證項目：組員本機的實際掛鉤接線、原生 Windows 與 macOS，以及以 PowerShell 作為掛鉤 shell。於 Windows 上，掛鉤指令需要 Claude Code 所啟動之 shell（已啟用環境）的 PATH 中存在 `python`。

MAIN 代理絕不可自行設定 `FINDSEE_ALLOW_HARNESS_EDIT`；使用者可在明確授權的治具維護工作階段中以該環境變數啟動。

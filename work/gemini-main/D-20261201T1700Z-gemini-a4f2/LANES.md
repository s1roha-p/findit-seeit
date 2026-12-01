# LANES.md — Round 9 Traditional Chinese (`zh-TW`) Documentation Entry & Mirror

- **Session ID:** `D-20261201T1700Z-gemini-a4f2`
- **Branch:** `part-d/app-shell` (base `7292ee7`, uncommitted Round 9 documentation only)
- **Lead:** Gemini MAIN (`gemini-pro-orchestrator-neon`)
- **Runners:** Two parallel `gemini-4-neon` edit-only subagents (`G8-S1`, `G8-S2`); **ZERO Codex**, **ZERO Claude**, **ZERO webcam/GPU runs**

---

## 1. Facts & Scope

- Canonical English documentation stays completely untouched in `docs/project/` (13 files) and root agent contracts (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `AGENT_ADVISOR.md`).
- Traditional Chinese (`zh-TW`) files exist **strictly for human team members, instructors/TAs, and repository visitors**, never as canonical instructions for AI coding agents.
- Every file under `docs/project/` (13 files) receives a faithful, complete Traditional Chinese mirror under `docs/zh-TW/<NAME>.md`.
- Lead writes the entry points and consolidated repository/folder guide (`README.md` switcher/status refresh, `README.zh-TW.md`, `docs/zh-TW/README.md`, `docs/zh-TW/REPO_GUIDE.md`), then verifies UTF-8, zero Simplified glyphs, link integrity, section parity, and `pytest -q` (`1012 passed`).

---

## 2. Shared Translation & Formatting Contract

### 2.1 Mandatory Audience Banner

Every mirrored file `docs/zh-TW/<NAME>.md` MUST open with its translated `# <Title>` followed immediately by:

```markdown
> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/<NAME>.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。
```

### 2.2 Completeness & Fidelity

- Translate every heading, paragraph, list item, table, blockquote, checklist, and source citation in full. Do NOT summarize, abridge, or drop any section.
- For `PROPOSAL_REVIEW.md`: preserve `## 繁中摘要（給組員）` verbatim and translate `## 1` through `## Sources` in full.

### 2.3 Taiwan Traditional Chinese (`zh-TW`) Glossary

Use natural Taiwan Mandarin (`zh-TW`) phrasing and strict Traditional Chinese glyphs (zero Simplified Chinese characters or Mainland terminology):

- repository -> 程式碼儲存庫（repo）
- folder / directory -> 資料夾；file -> 檔案
- branch -> 分支；pull request -> 拉取請求（PR）；commit -> 提交（commit）
- team member -> 組員；elder -> 長輩；visitor -> 訪客
- default -> 預設；threshold -> 門檻值（或閾值）；pixel -> 像素；memory (RAM) -> 記憶體；memory store -> 記憶庫；video -> 影片／視訊；text -> 文字；code -> 程式碼；software / hardware -> 軟體／硬體
- cataract -> 白內障；AMD -> 黃斑部病變（AMD）；drug bag -> 藥袋；appointment slip -> 看診單／預約單；reading glasses -> 老花眼鏡
- open-vocabulary detection -> 開放詞彙偵測；last-seen -> 最後一次看到（`last_seen`）；character error rate -> 字元錯誤率（CER）；bilateral filter -> 雙邊濾波；median filter -> 中值濾波；unsharp mask -> 非銳化遮罩（Unsharp Mask）；adaptive threshold -> 自適應二值化；pre-compensation -> 預補償；legibility test -> 真人可讀性測試；dev / test split -> 開發集（`dev`）／測試集（`test`）切分；evidence tier -> 證據層級（`E0`–`E2`）

### 2.4 Immutable Technical Tokens

Keep all of the following character-for-character unchanged:
- File paths, module names, function/class/field signatures, CLI flags and PowerShell/Bash code blocks, JSON keys/examples, environment variable names, record IDs, git SHAs, numbers and math formulas
- Tracking IDs (`D1`–`D8`, `B-01`–`B-18`, `H1`–`H5`, `M1`–`M5`, `L1`–`L3`, `A-001`–`A-009`, `T-1`–`T-7`, `V-1`, `R-1`–`R-3`, `V-2`, `R4`–`R10`)
- Team names (`賴聲愷 · 潘仲奇 · 廖彥翔 · 邱廷軒`), course name (`多媒體技術概論`), deck name (`「多媒體報告」`), and exact UI strings (`「僅供參考，以藥師說明為準」`, `「放大看」`, `「抗噪性」`, `「系統設計」`)

### 2.5 Relative Link Rules inside `docs/zh-TW/<NAME>.md`

- Sibling `docs/project/<OTHER>.md` references become sibling links `[...](<OTHER>.md)` inside `docs/zh-TW/`.
- Links outside `docs/project/` keep their 2-level relative path (`../../work/BACKLOG.md`, `../../work/WORKBOARD.md`, `../../PROGRESS.md`, `../../advisor/codex/reports/...`, `../../requirements.txt`, `../../README.zh-TW.md`, `../../README.md`), with `（英文技術報告）` noted beside English-only linked reports/trackers where helpful.

---

## 3. Lane Ownership (Strictly Disjoint Write Sets)

| Lane | Owner / Model | Write Set (Exclusive) | Compute |
|---|---|---|---|
| Lead | Gemini MAIN (`gemini-pro-orchestrator-neon`) | `README.md`, `README.zh-TW.md`, `docs/zh-TW/README.md`, `docs/zh-TW/REPO_GUIDE.md`, `work/gemini-main/D-20261201T1700Z-gemini-a4f2/**`, `change_log/2026-12-01_17-00_part-d-round9-zh-tw-docs-entry.md`, `PROGRESS.md`, `work/WORKBOARD.md` | Post-edit verification only |
| `G8-S1` | `gemini-4-neon` (`medium`) | `docs/zh-TW/PROPOSAL_REVIEW.md`, `docs/zh-TW/WORK_SPLIT.md`, `docs/zh-TW/ARCHITECTURE.md`, `docs/zh-TW/EVALUATION_PROTOCOL.md`, `docs/zh-TW/DATA_POLICY.md`, `docs/zh-TW/ENVIRONMENT.md`, `docs/zh-TW/DECK_FIXES_AND_USR_DRAFT.md` | **NONE (edit-only)** |
| `G8-S2` | `gemini-4-neon` (`medium`) | `docs/zh-TW/MODE2_DEMO_GUIDE.md`, `docs/zh-TW/MODE2_EVAL_BRIEF.md`, `docs/zh-TW/HOOKS.md`, `docs/zh-TW/ORCHESTRATION_METHOD.md`, `docs/zh-TW/RESEARCH_ADVISOR.md`, `docs/zh-TW/RESEARCH_ADVISOR_CODEX.md` | **NONE (edit-only)** |

---

## 4. Integration Steps

1. Audit `git status --short -u` against lane write sets.
2. Run a Python audit script in `conda findsee` checking 100% 1-to-1 file parity, UTF-8 without BOM, zero `\ufffd`, zero broken relative markdown links, presence of the audience banner, section heading count parity, and zero accidental Simplified Chinese characters.
3. Spot-check rendered markdown tables, banners, and code blocks; fix any issues directly.
4. Run `conda run -n findsee --no-capture-output pytest -q` (must remain `1012 passed`).
5. Close out `SESSION.md`, `change_log/`, `PROGRESS.md`, and `work/WORKBOARD.md`; leave uncommitted on `part-d/app-shell`.

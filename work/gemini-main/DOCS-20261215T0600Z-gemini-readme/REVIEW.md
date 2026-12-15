# PR #3 README Split & Developer Docs Review (`b0f3bdf`)

- **Reviewer:** Gemini MAIN (`DOCS-20261215T0600Z-gemini-readme`)
- **Reviewed head:** `b0f3bdf` (`origin/part-b/voice`, inspected read-only at `work/tmp/pb-wt`, compared against `b0f3bdf^:README.md`, `b0f3bdf^:README.zh-TW.md`, `src/findsee/app/main.py`, `src/findsee/app/controller.py`, `requirements.txt`, `ci/runtime.txt`, and `docs/project/DATA_POLICY.md`)
- **Verdict:** **NEEDS FIXES** — the visitor/developer split is clear, short, preserves all important developer content from the old READMEs, and has zero broken links (306/306 relative links valid across `README*`, `DEVELOPMENT.md`, and `docs/`), but four actionable issues (1 High, 3 Medium) should be fixed before merge: macOS-incompatible `requirements.txt` in the visitor demo block, an inaccurate "does not read" OCR wording in `README.md`, non-Taiwan GitHub terminology (`合併請求`) in `docs/zh-TW/DEVELOPMENT.md`, and a missing zh-TW button label in `README.md`.

---

## Numbered Findings

### 1. `README.md:27` & `README.zh-TW.md:18` — Severity: High (Visitor accuracy & cross-platform demo install)
- **Current (`README.md:27`):**
  ```powershell
  python -m pip install -r requirements.txt
  ```
- **Current (`README.zh-TW.md:18`):**
  ```powershell
  python -m pip install -r requirements.txt
  ```
- **Proposed (`README.md:27` + note on line 32):**
  ```powershell
  python -m pip install -r ci/runtime.txt
  ```
  Line 32:
  ```markdown
  Open <http://127.0.0.1:7860>. `ci/runtime.txt` installs only the four packages needed for the demo (Windows, macOS and Linux), and the `demo` option uses built-in Mode 1 examples with no model download.
  ```
- **Proposed (`README.zh-TW.md:18` + note on line 23):**
  ```powershell
  python -m pip install -r ci/runtime.txt
  ```
  Line 23:
  ```markdown
  開啟 <http://127.0.0.1:7860>。`ci/runtime.txt` 只會安裝試用所需的四個套件（支援 Windows、macOS 與 Linux），`demo` 選項使用內建的模式一範例，不需要下載模型。
  ```
- **Reason:** `requirements.txt` pins `paddlepaddle==3.3.1` and `paddleocr==3.7.0` (plus `pytest`), which `ci/runtime.txt:6-8` explicitly notes are large and lack wheels on all platforms (e.g. Apple Silicon macOS / arm64 Linux). Telling visitors right below the command that it works on macOS/Linux without model downloads will fail `pip install` on Apple Silicon MacBooks and also pull hundreds of MB of unnecessary OCR dependencies (which download PP-OCR models if the visitor clicks `辨識文字 (OCR)`). `ci/runtime.txt` is already CI-verified across all 5 native targets for `python -m findsee.app --mode1 demo`.

### 2. `README.md:48-49` — Severity: Medium (Factual accuracy vs Mode 2 code)
- **Current:**
  ```markdown
  - Mode 2 makes text easier to see. It does not read or interpret prescriptions: always check medicine with a
    pharmacist or doctor.
  ```
- **Proposed:**
  ```markdown
  - Mode 2 makes text easier to see; it does not interpret prescriptions or give dosage advice. Always check medicine
    with a pharmacist or doctor.
  ```
- **Reason:** Mode 2 includes a `辨識文字 (OCR)` button (`src/findsee/app/main.py:387`) that reads text from the photo (with the mandatory disclaimer `僅供參考，以藥師說明為準`). Saying "It does not read or interpret prescriptions" contradicts the UI and diverges from both `docs/project/DATA_POLICY.md:51` ("Mode 2 makes text easier to see; it does not interpret prescriptions") and `README.zh-TW.md:34` ("模式二只讓文字更容易看清楚，不會解讀處方內容").

### 3. `docs/zh-TW/DEVELOPMENT.md:9,16` — Severity: Medium (Taiwan Traditional Chinese terminology)
- **Current (`line 9`):**
  ```markdown
  以及每個合併請求（PR）都會執行的 CI（`.github/workflows/`、`ci/README.md`）。
  ```
- **Current (`line 16`):**
  ```markdown
  3. 在 `part-<a|b|c|d>/<主題>` 分支上開發；在 `work/WORKBOARD.md` 認領檔案；每個邏輯變更都在 `change_log/` 新增一份紀錄；向 `main` 開合併請求（PR），由另一位組員審查，且 CI 必須通過。
  ```
- **Proposed (`line 9`):**
  ```markdown
  以及每個 Pull Request（PR）都會執行的 CI（`.github/workflows/`、`ci/README.md`）。
  ```
- **Proposed (`line 16`):**
  ```markdown
  3. 在 `part-<a|b|c|d>/<主題>` 分支上開發；在 `work/WORKBOARD.md` 認領檔案；每個邏輯變更都在 `change_log/` 新增一份紀錄；向 `main` 發起 Pull Request（PR），由另一位組員審查，且 CI 必須通過。
  ```
- **Reason:** On GitHub in Taiwan software engineering, "PR" is called `Pull Request（PR）`; `合併請求` is the Chinese translation of GitLab's Merge Request (MR) and reads unnaturally next to `(PR)`.

### 4. `README.md:36-37` — Severity: Medium (Visitor clarity for zh-TW UI controls)
- **Current:**
  ```markdown
  - **Mode 1:** press a quick-query button or type "遙控器在哪裡", then press **放大看** to magnify the boxed item.
  - **Mode 2:** load the sample medicine bag or upload a picture, choose a vision mode and press **增強影像**.
  ```
- **Proposed:**
  ```markdown
  - **Mode 1:** press a quick-query button (e.g. **快速查詢：遙控器**) or type "遙控器在哪裡" and press **查詢位置**, then press **放大看** to magnify the boxed item.
  - **Mode 2:** press **載入示範藥袋** (load the sample medicine bag) or upload a picture, choose a vision mode (**視覺模式**) and press **增強影像**.
  ```
- **Reason:** The Gradio UI labels are in Traditional Chinese (`src/findsee/app/main.py:180,185,212,277,280,383`). Line 36 names **放大看** and line 37 names **增強影像**, but omits **載入示範藥袋** and **查詢位置**, making it harder for an English-reading visitor to locate the button in the app (whereas `README.zh-TW.md:26` names `載入示範藥袋` explicitly).

### 5. `README.zh-TW.md:8` — Severity: Low (Natural Taiwan Traditional Chinese)
- **Current:**
  ```markdown
  - **模式一・找東西：** 系統會檢查常放東西的地方所拍的照片或短影片，找出七種日常物品：老花眼鏡、藥袋、遙控器、鑰匙、錢包、手機和杯子。問「遙控器在哪裡？」，FindSee 會說出最後一次在哪裡、什麼時候看到它，並顯示框出物品的照片。「我的物品」可以用一至三張近照記住某一件特定物品。另有可選用的語音版本，可以直接開口問，並用語音回答。
  ```
- **Proposed:**
  ```markdown
  - **模式一・找東西：** 拍攝或上傳家中常放東西的地方的照片或短影片，系統會找出七種日常物品：老花眼鏡、藥袋、遙控器、鑰匙、錢包、手機和杯子。問「遙控器在哪裡？」，FindSee 會說出最後一次在哪裡、什麼時候看到它，並顯示框出物品的照片。「我的物品」可用 1 至 3 張近照記住某一件特定物品。另提供選用的語音版本，可以直接開口問，並用語音回答。
  ```
- **Reason:** "系統會檢查常放東西的地方所拍的照片或短影片" reads like a literal passive translation from English; active phrasing ("拍攝或上傳…") and "1 至 3 張近照" (matching `personal_ui.py:31`) and "另提供選用的語音版本" flow more naturally for Taiwan readers.

### 6. `README.zh-TW.md:38` — Severity: Low (Natural Taiwan Traditional Chinese & accuracy)
- **Current:**
  ```markdown
  兩種模式與網頁介面都已可使用，並在 Windows、macOS 和 Linux 上自動測試。仍在進行：用團隊自己拍的照片和真人閱讀測試評估偵測與可讀性、在組員電腦上驗證語音版本，以及期末簡報。每日進度紀錄見 [PROGRESS.md](PROGRESS.md)（英文）。
  ```
- **Proposed:**
  ```markdown
  兩種模式與網頁介面都已可使用，並已在 Windows、macOS 與 Linux 上通過自動化測試。仍在進行：用團隊自己拍的照片和真人閱讀測試評估偵測與可讀性、在組員電腦上驗證語音版本，以及期末簡報。開發進度紀錄見 [PROGRESS.md](PROGRESS.md)（英文）。
  ```
- **Reason:** "自動化測試" is standard Taiwan zh-TW (matching `docs/zh-TW/REPO_GUIDE.md:16`), and `PROGRESS.md` is a per-session / per-round log rather than strictly a daily ("每日") log.

### 7. `docs/zh-TW/DEVELOPMENT.md:5,15,17` — Severity: Low (Natural Taiwan Traditional Chinese)
- **Current (`line 5`):**
  ```markdown
  與安全檢查鉤子仍以英文原版
  ```
- **Current (`line 15`):**
  ```markdown
  2. 閱讀[四部分分工與時程](WORK_SPLIT.md)，認領一個部分並在負責人欄位填上名字。
  ```
- **Current (`line 17`):**
  ```markdown
  Claude Code 會載入 `CLAUDE.md` 與安全鉤子
  ```
- **Proposed (`line 5`):**
  ```markdown
  與安全防護機制（hooks）仍以英文原版
  ```
- **Proposed (`line 15`):**
  ```markdown
  2. 閱讀[四部分分工與時程](WORK_SPLIT.md)，認領負責的模組（Part A–D）並在負責人欄位填上姓名。
  ```
- **Proposed (`line 17`):**
  ```markdown
  Claude Code 會載入 `CLAUDE.md` 與安全防護機制（hooks）
  ```
- **Reason:** "安全鉤子" and "認領一個部分" are overly literal translations of "hooks" and "pick a part"; Taiwan developers use "防護機制（hooks）" (matching `docs/zh-TW/README.md:40`) and "認領負責的模組".

### 8. `docs/project/MODE1_PHOTO_GUIDE.md:13`, `docs/zh-TW/REPO_GUIDE.md:12-21`, `ci/README.md:5` & `ci/launch_demo.py:4`, `README.md:15` — Severity: Low (Minor link/parity/spelling polish)
- **Current (`docs/project/MODE1_PHOTO_GUIDE.md:13`):** ``(see `DEVELOPMENT.md`).``
  - **Proposed:** `(see [DEVELOPMENT.md](../../DEVELOPMENT.md)).`
  - **Reason:** Matches the clickable link in its Chinese mirror `docs/zh-TW/MODE1_PHOTO_GUIDE.md:7`.
- **Current (`docs/zh-TW/REPO_GUIDE.md:12-21`):** Table omits `ci/` and `.github/workflows/`.
  - **Proposed:** Add one row after `scripts/` or `advisor/`:
    `| \`ci/\`、\`.github/workflows/\` | [ci/README.md](../../ci/README.md) | GitHub Actions 自動化檢查、CPU A/B 效能對比、離線示範容器與桌面封裝腳本。 |`
  - **Reason:** Keeps `docs/zh-TW/REPO_GUIDE.md` aligned with the new `ci/, .github/workflows/` row in `DEVELOPMENT.md:41`.
- **Current (`ci/README.md:4-5` & `ci/launch_demo.py:4`):** `(see the top-level README)` / `(see README.md)`.
  - **Proposed:** `(see DEVELOPMENT.md)`.
  - **Reason:** Full local launch (`python -m findsee.app` without `--mode1 demo`) now lives in `DEVELOPMENT.md` rather than `README.md`.
- **Current (`README.md:15`):** `colour-corrected`
  - **Proposed:** `color-corrected`
  - **Reason:** Matches US English spelling used across the rest of `README.md` and `docs/project/`.

---

## Verification Checklist

1. **Visitors (`README.md`, `README.zh-TW.md`):** Concise (61 / 44 lines), free of internal jargon (`B-01`, `E0/E1/E2`, `SQLite`, `Gradio`), honest about status and unverified live voice engines, accurate on Mode 1 quick-query buttons / `放大看` / `載入示範藥袋` / `增強影像` and local privacy guarantees (`src/findsee/app/main.py`, `src/findsee/app/controller.py`), aside from Findings 1, 2, and 4 above.
2. **Developers (`DEVELOPMENT.md`, `docs/zh-TW/DEVELOPMENT.md`):** Compared line-by-line against `b0f3bdf^:README.md` and `b0f3bdf^:README.zh-TW.md` — **nothing important was lost** (all repository map entries, commands, workflow rules, agent pointers, document table rows, and live-tracking links were retained; `docs/zh-TW/DEVELOPMENT.md` gained the full developer workflow section previously only in English).
3. **Link integrity (automated check at `b0f3bdf`):** Verified all **167** relative Markdown links in the 8 changed documentation files and all **306** relative Markdown links across `README.md`, `README.zh-TW.md`, `DEVELOPMENT.md`, and `docs/**/*.md` -> **0 broken links**.

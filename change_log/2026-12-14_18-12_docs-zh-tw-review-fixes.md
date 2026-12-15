# 2026-12-14_18-12_docs-zh-tw-review-fixes — apply the Gemini docs and zh-TW review (findings 1-22)

- **Status:** DONE
- **Agent / part:** claude / docs, A, D
- **Backlog id:** B-01, B-13 (review `work/gemini-main/DOCS-20261214T1830Z-gemini-zh/REVIEW.md`, findings 1-22; 23 left to the user)
- **Commit(s):** uncommitted - lead commits
- **Baseline:** none (documentation and UI wording; no metric changes)

## Files
- `docs/project/B12_COLLECTION_GUIDE.md` — `sanitize --input-dir/--output-dir`; Step 5 `--write-record` + `--variant` note; Step 6 real `dev_pilot.py` flags.
- `docs/zh-TW/B12_COLLECTION_GUIDE.md` — same flags; Step 5 now the `amd`/`cataract` baseline runs with `--write-record` + `--variant` note; 7th shutter check (bystanders/faces); `側錄檔` -> `伴隨對照檔`; `OCR 朗讀輸出` -> `OCR 文字辨識輸出`.
- `docs/project/MODE1_PHOTO_GUIDE.md`, `docs/zh-TW/MODE1_PHOTO_GUIDE.md` — `--default-session a01_livingroom` on `sanitize`; CLIP re-check note scoped to the evaluation script; zh `60%`/`40%`.
- `docs/project/ENVIRONMENT.md`, `docs/zh-TW/ENVIRONMENT.md` — example setup now `python=3.11.18` + `-r requirements.txt` + pointer to the Mode 1 CPU detector commands; status line, Part B-only wheel note, D row `gradio` confirmed; machine table adds Part A packages and the 2026-12-14 test run.
- `docs/project/MODE2_DEMO_GUIDE.md`, `docs/zh-TW/MODE2_DEMO_GUIDE.md` — section 6: default `--mode1 local` (~380 MB first-start download), smoke check `--mode1 demo --no-launch`, Mode 2 short-video frame grab; zh: `「放大看」`, `評測` -> `評估`, `外殼` -> `整合網頁介面`, `朗讀` removed.
- `docs/project/ARCHITECTURE.md`, `docs/zh-TW/ARCHITECTURE.md` — app CLI paragraph (Small Fused + synonyms default, automatic verified download, demo scene, detailed scan, 我的物品); package layout adds the 8 missing `mode1/` files, `app/video.py`, `app/viewer.js`, `eval/mode1_ap.py`; `detect(..., detailed=False)` and `index_photo(..., detailed=False)`; `mode1_audio` hidden also when the backend has no audio; Mode 2 controls paragraph uses the current UI labels; zh `登錄` / `按下增強` / `外殼` / `評測` wording.
- `docs/project/DATA_POLICY.md`, `docs/zh-TW/DATA_POLICY.md` — microphone hidden whenever the backend lacks audio; zh: garbled `data/raw` row fixed, `側錄檔` -> `伴隨對照檔`, `OCR 朗讀輸出` -> `OCR 文字辨識輸出`.
- `docs/zh-TW/EVALUATION_PROTOCOL.md` — `側錄檔` -> `伴隨對照檔（sidecar）`; `本地` -> `本機`.
- `README.md`, `README.zh-TW.md` — stale 2026-12-01 / `part-d/app-shell` / `1094` / "Part A planned" status replaced by a short 2026-12-14 status (no test count); `src/` and `eval/` rows updated; `MODE1_PHOTO_GUIDE.md` row added; zh `14 份` -> `16 份`, `個人個資` -> `個人資料`.
- `docs/zh-TW/README.md` — `part-a/mode1`; MODE1_PHOTO_GUIDE entry; mirror list renumbered 1-16; `「放大看」`, `整合網頁介面`, `範本`.
- `docs/zh-TW/REPO_GUIDE.md` — date/branch, `mode1/` implemented, Mode 1 eval scripts, `tests/mode1/` + Part A script tests (count removed, points to `PROGRESS.md`), Part A scripts, `data/private/`, `P-1`/`P-2`/`P-5` done.
- `docs/zh-TW/WORK_SPLIT.md`, `PROPOSAL_REVIEW.md`, `RESEARCH_ADVISOR_GEMINI.md` (P-3 row), `ORCHESTRATION_METHOD.md`, `MODE2_EVAL_BRIEF.md` — `本地` -> `本機`, `拉取請求` -> `合併請求`, `評測` -> `評估` (terms only).
- `docs/project/RESEARCH_ADVISOR_CODEX.md`, `RESEARCH_ADVISOR_GEMINI.md` (+ zh-TW) — section 7 heading status only (T-1 to T-4 done; P-1, P-2, P-5 done; status in `work/BACKLOG.md`).
- `work/BACKLOG.md` — tagged (claude) status notes on B-01 (Fused + synonyms default, `eval/mode1_ap.py`, 我的物品) and B-13 (Part A wired; only Part B awaits wiring).
- `src/findsee/mode1/scene.py` — `已登錄` -> `已載入` (matches the button).
- `src/findsee/app/main.py` — Mode 2 video note: `這台電腦`, `個人資料`.
- `src/findsee/mode1/ui.py` — `本機紀錄` -> `這台電腦的紀錄`.
- `src/findsee/mode1/personal_ui.py` — `參考照片`, `1 至 3 張`, `個人資料`; `已登記。` / `已刪除登記。`.
- `src/findsee/mode1/backend.py` — sightings source column `照片登錄` -> `照片上傳`.
- `tests/mode1/test_web.py`, `tests/mode1/test_personal.py` — pinned strings updated.

## What and why
Applies the read-only Gemini MAIN review of the docs and zh-TW wording, each finding verified against the current code
first (`build_manifest.py sanitize --help`, `dev_pilot.py --help`, `eval_mode2_ocr.py --help`, `scripts/build_manifest.py`
`discover_raw_images`, `src/findsee/app/main.py` parser and `main()`, `src/findsee/mode1/weights.py` sizes, `requirements.txt`,
UI labels decoded from `main.py`). Five member-facing commands would have failed as written (findings 1-5).
Per finding:

| # | Result | Note |
|---|---|---|
| 1 | applied | flags confirmed by `sanitize --help` |
| 2 | applied | flags confirmed by `dev_pilot.py --help` |
| 3 | applied | `discover_raw_images` raises on direct files without `default_session`; output lands in `data/raw/a01_livingroom/` |
| 4 | applied | `requirements.txt` header gives the same rebuild commands |
| 5 | applied | parser default `--mode1 local`; weights 25.9 MB + 354.0 MB |
| 6 | adjusted | status text replaced, but without a test count (counts go stale; user wants short READMEs) |
| 7 | adjusted | layout and prose applied; flag list written as the two defaults the parser sets plus how ranking/prompts follow (they have no static default); also `detailed=False` in the two contract rows and the `mode1_audio` rule |
| 8 | applied | MODE1_PHOTO_GUIDE added to all three indexes; mirror list 1-16; README row added (one line) |
| 9 | adjusted | applied, but the test count removed instead of pinned; also lists `tests/test_annotate_mode1.py` and `tests/test_fetch_mode1_weights.py` |
| 10 | applied | EN and zh-TW now run the same two baseline records; `--variant` note for a `--denoisers` record |
| 11 | applied | `伴隨對照檔（sidecar）` on first use, `伴隨對照檔` after |
| 12 | applied | |
| 13 | applied | the three listed files only; `PROPOSAL_REVIEW.md` keeps `OCR 朗讀` because the proposal discusses reading aloud |
| 14 | applied | machine table uses this session's run (`1531 passed, 1 skipped`) |
| 15 | applied | matches `main.py` `visible=not is_stub and supports_audio`, `LocalBackend.supports_audio = False` |
| 16 | applied | no test pins the phrase |
| 17 | applied | all four strings |
| 18 | applied | tests updated in the same change |
| 19 | adjusted | MODE2_DEMO_GUIDE, docs/zh-TW/README, ARCHITECTURE, MODE2_EVAL_BRIEF, ORCHESTRATION_METHOD changed; `評測` left in the RESEARCH_ADVISOR*.md authority sentences (rule wording); ASCII-diagram `"放大看"` left as in the EN diagram |
| 20 | adjusted | `拉取請求` -> `合併請求（PR）` (lead glossary) rather than `Pull Request（PR）` |
| 21 | applied | EN sentence mirrored too |
| 22 | applied | checklist item; BACKLOG notes appended as (claude) text, older figures (`1145/1145`) left as history; charter headings status only |
| 23 | not applied | `Decision: USER` |

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| `pytest -q tests/app tests/mode1` (conda `findsee`, Windows 10) | - | 202 passed, 1 skipped | none | - | - |
| `pytest -q` full suite (conda `findsee`, Windows 10, 2026-12-14) | - | 1531 passed, 1 skipped (skip needs local YOLO-World + CLIP weights) | none | - | - |
| changed files: CRLF, UTF-8, relative Markdown links | - | 0 problems | none | - | - |
| touched `.py` files stay 7-bit ASCII (`\uXXXX` convention) | 0 non-ASCII bytes | 0 non-ASCII bytes | none | - | - |

## Interfaces touched
None. Documentation now states the existing `detailed=False` keyword of `Detector.detect` and `LocalBackend.index_photo`.
UI wording only; the two pinned tests were updated.

## Rollback
Restore the files listed above from the parent commit (`git checkout <parent> -- <files>`, asks the user); nothing depends on the new wording.

## Platform coverage
Windows 10 CPU: pass. macOS / Linux: untested (string and doc changes only).

## Comment discipline
Each changed UI line has a preceding comment (scene, main, personal_ui, backend); the `ui.py` value keeps the existing block comment above it. Docs carry no code.

## Notes / follow-ups
- Finding 23 (README restructure/trim) is the user's decision.
- `評測` remains in `docs/zh-TW/RESEARCH_ADVISOR.md`, `RESEARCH_ADVISOR_CODEX.md`, `RESEARCH_ADVISOR_GEMINI.md` inside authority sentences; changing it is a term-only edit but touches charter rule text, so left for the user.
- `README.zh-TW.md` heading 「Gradio App Shell」 left (finding 23 scope).

# FindSee — 幫長輩找得到也看得清

> **繁體中文入口 / Traditional Chinese Entry（組員與訪客專用）：** 請見 [README.zh-TW.md](README.zh-TW.md) 與 [繁體中文完整文件總覽](docs/zh-TW/README.md)。  
> *Note for coding agents (Claude / Codex / Gemini):* The Traditional Chinese mirror is strictly for human team members and visitors; coding agents MUST continue reading and following the canonical English contracts (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `AGENT_ADVISOR.md`, `docs/project/`).

Final project of *Introduction to Multimedia Technology* (多媒體技術概論). A dual-mode home assistant for elders:

- **Mode 1 · 找東西 (find things):** periodic snapshots of the places things are usually left, an open-vocabulary
  detector and a "last-seen" memory. The elder asks by voice ("我的老花眼鏡在哪裡？"); the system answers by voice
  ("在客廳茶几上，遙控器左邊") and shows the photo with the item boxed.
- **Mode 2 · 看得清 (see clearly):** a smart magnifier that pre-compensates the image for cataract and macular
  degeneration - crop and zoom, denoise, CLAHE, sharpening, and a high-contrast or color pre-compensated display - for
  drug bags, appointment slips and menus.

Team: 賴聲愷 · 潘仲奇 · 廖彥翔 · 邱廷軒 (parts in `docs/project/WORK_SPLIT.md`, owners to be confirmed).

> **Status (2026-12-01, branch `part-d/app-shell`):** Part C Mode 2 enhancement (`src/findsee/mode2/`), shared contracts
> (`src/findsee/types.py`, `src/findsee/config.py`), Part D Gradio 6.32.0 app shell with offline demo backend and
> `"放大看"` ROI handoff (`src/findsee/app/`), evaluation harness & diagnostics (`eval/`), `B-12`/`B-14` field kits
> (`scripts/build_manifest.py`, `scripts/prepare_legibility_kit.py`), `1094/1094` tests in conda env `findsee`, plus
> Mythos `R-1`/`V-1` and Astra `T-4` advisor reports are complete and verified. Part A (`mode1/`), Part B (`voice/`),
> pre-`B-12` `[ACK]` fixes & `USER` policy decisions, and consented real-photo collection (`B-12` / `B-14`) remain.
> Start with [`docs/project/PROPOSAL_REVIEW.md`](docs/project/PROPOSAL_REVIEW.md),
> [`docs/project/MODE2_DEMO_GUIDE.md`](docs/project/MODE2_DEMO_GUIDE.md),
> [`docs/project/B12_COLLECTION_GUIDE.md`](docs/project/B12_COLLECTION_GUIDE.md), and [`work/BACKLOG.md`](work/BACKLOG.md).

## Repository map

| Path | What |
|---|---|
| `README.zh-TW.md`, `docs/zh-TW/` | Traditional Chinese documentation entry, guide, and full mirror of `docs/project/` (for human team members and visitors only) |
| `docs/project/PROPOSAL_REVIEW.md` | review of the midterm proposal, issues ranked, decisions to take |
| `docs/project/WORK_SPLIT.md` | the four parts (A-D), deliverables, timeline |
| `docs/project/ARCHITECTURE.md` | package layout and the interfaces between parts |
| `docs/project/EVALUATION_PROTOCOL.md` | evidence tiers, splits, metrics, result records |
| `docs/project/MODE2_EVAL_BRIEF.md` | frozen pre-`B-12` Mode 2 statistical decision family, dev pilot stop/go rules, and collection plan |
| `docs/project/MODE2_DEMO_GUIDE.md` | quick-reference CLI and Gradio app runbook for Mode 2, ROI handoff, diagnostics, and evaluation |
| `docs/project/DECK_FIXES_AND_USR_DRAFT.md` | `B-16` slide wording checklist and `B-15` USR stakeholder/outcome template |
| `docs/project/DATA_POLICY.md` | consent, redaction, medication safety disclaimer, what may leave the machine |
| `docs/project/B12_COLLECTION_GUIDE.md` | `B-12` field collection, redaction checklist, consent, size bands, and readiness checks |
| `docs/project/ENVIRONMENT.md` | verified Python stack (`conda findsee`), caches, environment variable names |
| `docs/project/HOOKS.md`, `ORCHESTRATION_METHOD.md` | the Claude Code guard; how agents run stages and parallel lanes |
| `docs/project/RESEARCH_ADVISOR.md`, `RESEARCH_ADVISOR_CODEX.md`, `RESEARCH_ADVISOR_GEMINI.md` | research advisor roles: Claude Mythos (design, adversarial and vulnerability reviews), Codex Astra (statistics, theory, literature), Gemini frontier models Carbon / Neon (optimization: complexity, code, memory, caches, I/O, storage) |
| `src/findsee/` | package: `mode2/` (C), `app/` (D), shared `types.py` and `config.py` implemented; `mode1/` (A) and `voice/` (B) planned |
| `eval/`, `tests/`, `scripts/` | simulation, PP-OCR, legibility, dev-pilot, FPS/camera benchmarks, 1094 pytest cases, `B-12`/`B-14` kits (`build_manifest.py`, `prepare_legibility_kit.py`), helper scripts |
| `work/` | workboard, backlog, evaluation records (`work/results/`), agent session folders |
| `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `AGENT_ADVISOR.md` | canonical rules for coding agents (Claude Code, Codex, Gemini) |
| `advisor/` | review ledgers and technical reports of advisor sessions |

## Getting started

1. Clone, then create the environment (`docs/project/ENVIRONMENT.md`): conda env `findsee` (`requirements.txt`) or a `.venv` in the folder.
2. Read `docs/project/WORK_SPLIT.md`, pick a part, write your name in its owner cell.
3. Work on a branch `part-<a|b|c|d>/<topic>`; open a pull request to `main`; one other member reviews.
4. Launch the interactive Gradio app shell or run the test suite in PowerShell:
   ```powershell
   $env:PYTHONPATH = "src;."
   conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860
   conda run -n findsee --no-capture-output pytest -q
   ```
   Mode 1 defaults to local uploads (user decision 2026-12-13, temporary for team demo testing).
   **Mode 1 detection needs two weight files that are not in git** (about 380 MB) and the CPU detector packages
   (`docs/project/ENVIRONMENT.md`). The app downloads missing weights on its first start from their official
   sources and loads them only if their SHA-256 matches. If something is still wrong, run
   `conda run -n findsee --no-capture-output python scripts/fetch_mode1_weights.py --check`.
   `--mode1 demo` cannot detect anything: it answers from built-in examples and has no upload panel.
   Local Mode 1 temporarily defaults to **Small Fused** for team demos (2026-12-13).
   Quick search looks up saved results for the seven listed items. Upload old photos again to rescan them.
   For a specific object, open **My Items** below the upload controls. Pick one of the seven categories,
   enter a nickname, add one to three close-ups from different angles and choose **Register item**.
   Save a scene using the normal upload controls, then select the nickname and choose **Find item**.
   Review up to three suggestions from the latest 20 retained frames. Distinctive patterns can match
   even without a category detection. Plain or similar-looking items can be missed or confused.
   Registration does not train the detector or change Quick search. Names and visual features remain
   in the local database until deleted and are shared with everyone using this server. Use only
   consented images without people or personal details. **Delete registration** leaves scene history intact.
   Displayed percentages rank matches using `sqrt(YOLO score * CLIP support)`. They do not estimate
   the probability of a correct match. Scores below 0.50 trigger an uncertainty message.
   Use `--mode1-ranking standard` for the previous ranking or `--mode1-rescue off` for YOLO alone.
   Fused ranking averages two names per item, e.g. cup/mug (`--mode1-prompts single` turns this off). On the
   E0 web photos AP50 rose from 0.887 to 0.904 with no false hits, but rotated copies did worse; team photos
   will confirm this temporary default.
   In a short video, a frame that has not changed since the last detected one reuses its result.
   E0 tuning used one nine-photo web session without labeled keys, wallets or medicine bags.
   Fused found 3/4 synthetic objects versus 4/4 previously. Team validation is pending.
   Warm CPU medians were 0.365 s per photo and 2.686 s per ten-frame clip.
   Without the weights, run `conda run -n findsee --no-capture-output python -m findsee.app --mode1 demo`.
   For a weight-free startup check, use `python -m findsee.app --mode1 demo --no-launch` in conda `findsee`.
   In local Mode 1 click **載入示範場景** to index five [credited Wikimedia Commons photos](tests/fixtures/mode1/web/SOURCES.md)
   in local history, then ask **遙控器在哪裡**. The app uses real predictions. A more recent upload can take precedence.
   In local Mode 1 upload a photo or short video, enter a room, save and ask
   about an item. Try `tests/fixtures/mode1/desk.png` and ask for "remote". See [setup](docs/project/ENVIRONMENT.md).
   With either backend, Mode 2 accepts an image or a short video. Expand **從短影片擷取影像**, select a time
   within the first 60 seconds, press **擷取影像**, then enhance the still. Use only permitted, de-identified media.
   Timed camera capture requires an explicit `--interval-seconds` with `python -m findsee.mode1 --camera 0 --location desk`.
   The 300-second configuration constant does not start a timer. Gradio caches full uploads locally.
   Normal exit attempts cleanup. Interrupted sessions can leave cached files even after indexed snapshots expire.

5. Using a coding agent: launch it from the project folder with the environment active. Claude Code loads
   `CLAUDE.md` and the hooks; Codex reads `AGENTS.md`; Gemini reads `GEMINI.md`. Check the guard once per machine:
   `python .claude/hooks/selftest.py`.
6. Never commit `.env`, `data/raw/`, model weights, or photos/recordings of people (`docs/project/DATA_POLICY.md`).

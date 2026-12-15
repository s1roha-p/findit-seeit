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

> **Status (2026-12-15, `main`):** Mode 1 local photo/video detection, last-seen memory and
> **我的物品** search (`src/findsee/mode1/`), opt-in Part B voice search (`src/findsee/voice/`, contract-tested; live
> engines not yet verified on a team machine), Mode 2 enhancement (`src/findsee/mode2/`), the Gradio 6.32.0 app
> (`src/findsee/app/`) and the evaluation and collection tools (`eval/`, `scripts/`) are implemented. Remaining: live
> Part B engine checks and voice recordings, team photos for evaluation (`B-01`, `B-12`), reader tests (`B-14`) and
> the final slides. See [`PROGRESS.md`](PROGRESS.md) and [`work/BACKLOG.md`](work/BACKLOG.md).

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
| `docs/project/MODE1_PHOTO_GUIDE.md` | `B-01` team photos of the seven items: privacy checks, sessions, boxing and evaluation commands |
| `docs/zh-TW/PART_B_VOICE.md` | Part B opt-in voice search (`python -m findsee.mode1 --voice`): setup, dev evaluation, demo outline (Traditional Chinese; English setup summary in `ENVIRONMENT.md`) |
| `docs/project/B12_COLLECTION_GUIDE.md` | `B-12` field collection, redaction checklist, consent, size bands, and readiness checks |
| `docs/project/ENVIRONMENT.md` | verified Python stack (`conda findsee`), caches, environment variable names |
| `docs/project/HOOKS.md`, `ORCHESTRATION_METHOD.md` | the Claude Code guard; how agents run stages and parallel lanes |
| `docs/project/RESEARCH_ADVISOR.md`, `RESEARCH_ADVISOR_CODEX.md`, `RESEARCH_ADVISOR_GEMINI.md` | research advisor roles: Claude Mythos (design, adversarial and vulnerability reviews), Codex Astra (statistics, theory, literature), Gemini frontier models Carbon / Neon (optimization: complexity, code, memory, caches, I/O, storage) |
| `src/findsee/` | package: `mode1/` (A), `mode2/` (C), `app/` (D), opt-in `voice/` (B), shared `types.py` and `config.py` |
| `eval/`, `tests/`, `scripts/` | Mode 1, voice (`eval_voice.py`) and Mode 2 evaluation scripts, the pytest suite, collection and weight helpers (`annotate_mode1.py`, `fetch_mode1_weights.py`, `build_manifest.py`, `prepare_legibility_kit.py`) |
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
   Then open http://127.0.0.1:7860.
   - **Mode 1 (find things):** upload a photo or short video, enter the room, save, then ask about an item.
     To try it, click **載入示範場景** and ask **遙控器在哪裡**. **我的物品** (My Items) finds one particular object
     from one to three close-ups you register. Percentages rank matches; they are not the chance of being right.
   - **Mode 2 (magnifier):** upload an image, or take a still from a short video, and enhance it.
   - The first start downloads the Mode 1 weights (about 380 MB). If detection does not work, run
     `python scripts/fetch_mode1_weights.py --check`. Without the weights, add `--mode1 demo` (built-in Mode 1
     examples, no Mode 1 uploads). Options: `python -m findsee.app --help`; details in [ENVIRONMENT.md](docs/project/ENVIRONMENT.md).
   - Use only permitted images without people or personal details. Uploads stay on this computer.

5. Using a coding agent: launch it from the project folder with the environment active. Claude Code loads
   `CLAUDE.md` and the hooks; Codex reads `AGENTS.md`; Gemini reads `GEMINI.md`. Check the guard once per machine:
   `python .claude/hooks/selftest.py`.
6. Never commit `.env`, `data/raw/`, model weights, or photos/recordings of people (`docs/project/DATA_POLICY.md`).

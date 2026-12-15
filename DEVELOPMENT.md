# FindSee developer guide

For team members and coding agents. Visitors: see [README.md](README.md). Traditional Chinese version:
[docs/zh-TW/DEVELOPMENT.md](docs/zh-TW/DEVELOPMENT.md); full Chinese mirror of `docs/project/`:
[docs/zh-TW/README.md](docs/zh-TW/README.md).

Coding agents (Claude / Codex / Gemini) follow the canonical English contracts: `CLAUDE.md`, `AGENTS.md`,
`GEMINI.md`, `AGENT_ADVISOR.md` and `docs/project/`. The Traditional Chinese mirror is for people only.

## Status

> **2026-12-15 (`main`):** Mode 1 local photo/video detection, last-seen memory and **我的物品** search
> (`src/findsee/mode1/`), Part B voice search, on by default in the full app (`src/findsee/voice/`, `--no-voice` turns it off; live faster-whisper
> and SAPI checked on one Windows laptop with synthetic uploads, record `20261215T184132Z_B_voice`), Mode 2 enhancement (`src/findsee/mode2/`), the Gradio 6.32.0 app (`src/findsee/app/`)
> and the evaluation and collection tools (`eval/`, `scripts/`) are implemented. CI runs on pull requests that
> target `main` (`.github/workflows/`, `ci/README.md`). Remaining: live-microphone and consented human-speech voice tests, team photos for
> evaluation (`B-01`, `B-12`), reader tests (`B-14`) and the final slides. See [`PROGRESS.md`](PROGRESS.md) and
> [`work/BACKLOG.md`](work/BACKLOG.md).

Part ownership is still pending (decision D7). Mode 1 uses open-vocabulary detection and also supports scheduled
camera captures through `python -m findsee.mode1 --camera <index> --location <room> --interval-seconds <s>`.
Mode 2's pipeline is crop and zoom, denoise, CLAHE, bicubic upscaling, unsharp masking and a display mode
(`binary_dark` high contrast or `color_precomp` color pre-compensation).

## Repository map

| Path | What |
|---|---|
| `README.zh-TW.md`, `docs/zh-TW/` | Traditional Chinese visitor page, developer guide and full mirror of `docs/project/` (people only) |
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
| `docs/project/ENVIRONMENT.md` | verified Python stack (`conda findsee`), Mode 1 detector, Part B voice setup, caches, environment variable names |
| `docs/project/HOOKS.md`, `ORCHESTRATION_METHOD.md` | the Claude Code guard; how agents run stages and parallel lanes |
| `docs/project/RESEARCH_ADVISOR.md`, `RESEARCH_ADVISOR_CODEX.md`, `RESEARCH_ADVISOR_GEMINI.md` | research advisor roles: Claude Mythos (design, adversarial and vulnerability reviews), Codex Astra (statistics, theory, literature), Gemini frontier models Carbon / Neon (optimization: complexity, code, memory, caches, I/O, storage) |
| `src/findsee/` | package: `mode1/` (A), `voice/` (B), `mode2/` (C), `app/` (D), shared `types.py` and `config.py` |
| `eval/`, `tests/`, `scripts/` | Mode 1, voice (`eval_voice.py`) and Mode 2 evaluation scripts, the pytest suite, collection and weight helpers (`annotate_mode1.py`, `fetch_mode1_weights.py`, `build_manifest.py`, `prepare_legibility_kit.py`) |
| `ci/`, `.github/workflows/` | CI checks, CPU A/B timing, demo container and desktop packaging (`ci/README.md`) |
| `work/` | workboard, backlog, evaluation records (`work/results/`), agent session folders |
| `change_log/` | one record per logical code or harness change |
| `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `AGENT_ADVISOR.md` | canonical rules for coding agents (Claude Code, Codex, Gemini) |
| `advisor/` | review ledgers and technical reports of advisor sessions |

## Getting started

1. Clone, then create the environment. Quickest: `python start.py setup` (includes the voice packages and Whisper model; `--no-voice` skips them). It
   asks for the conda env name (Enter = `findsee`), then uses or creates that env (Python 3.11, conda-forge), or a
   `.venv` in the folder when there is no conda; `--yes` and non-interactive runs use `findsee` without asking,
   then installs `requirements.txt` and the CPU detector packages of `docs/project/ENVIRONMENT.md`. It records the
   result in `.cache/findsee-setup.json` and sets up again when a requirements file changes. `python start.py check`
   shows the plan without changing anything. Manual setup: `docs/project/ENVIRONMENT.md` (conda env `findsee` with
   `requirements.txt` or a `.venv`, the CPU detector packages for real Mode 1 detection, `requirements-voice.txt`
   for voice). Keep `start.py`'s pinned versions in step with that page.
2. Read `docs/project/WORK_SPLIT.md`, pick a part, write your name in its owner cell.
3. Work on a branch `part-<a|b|c|d>/<topic>`; claim files on `work/WORKBOARD.md`; add a `change_log/` entry for each
   logical change; open a pull request to `main`; one other member reviews; CI must pass.
4. Launch the app or run the tests in PowerShell:
   ```powershell
   $env:PYTHONPATH = "src;."
   conda run -n findsee --no-capture-output python -m findsee.app --host 127.0.0.1 --port 7860
   conda run -n findsee --no-capture-output pytest -q
   ```
   Then open http://127.0.0.1:7860 (if Windows reserves the port, use another, e.g. `--port 8860`).
   - **Mode 1 (find things):** upload a photo or short video, enter the room, save, then ask about an item.
     To try it, click **載入示範場景** and ask **遙控器在哪裡**. **我的物品** (My Items) finds one particular object
     from one to three close-ups you register. Percentages rank matches; they are not the chance of being right.
   - **Mode 2 (magnifier):** upload an image, or take a still from a short video, and enhance it.
   - The first start downloads the Mode 1 weights (about 380 MB). If detection does not work, run
     `python scripts/fetch_mode1_weights.py --check`. Without the weights, add `--mode1 demo` (built-in Mode 1
     examples, no Mode 1 uploads). Options: `python -m findsee.app --help`; details in [ENVIRONMENT.md](docs/project/ENVIRONMENT.md).
   - Voice search is on by default when faster-whisper and `models/faster-whisper-small` are present; otherwise
     the app starts text-only and prints `Voice requested=auto effective=off (<reason>)`. `--voice` makes a
     missing model an error, `--no-voice` turns it off; the Mode 1-only page is `python -m findsee.mode1 --voice`
     ([Part B voice search](docs/zh-TW/PART_B_VOICE.md)).
   - Mode 2 command line (photo enhancement with OCR, live camera): [MODE2_DEMO_GUIDE.md](docs/project/MODE2_DEMO_GUIDE.md).
   - Use only permitted images without people or personal details. Uploads stay on this computer.
5. Using a coding agent: launch it from the project folder with the environment active. Claude Code loads
   `CLAUDE.md` and the hooks; Codex reads `AGENTS.md`; Gemini reads `GEMINI.md`. Check the guard once per machine:
   `python .claude/hooks/selftest.py`.
6. Never commit `.env`, `data/raw/`, model weights, or photos/recordings of people (`docs/project/DATA_POLICY.md`).

## Live tracking

- [PROGRESS.md](PROGRESS.md): narrative of each round, test counts and result record ids.
- [work/BACKLOG.md](work/BACKLOG.md): open items and team decisions.
- [work/WORKBOARD.md](work/WORKBOARD.md): active and released file / device claims.
- [requirements.txt](requirements.txt): pinned packages.
- `change_log/`: one record per logical change.

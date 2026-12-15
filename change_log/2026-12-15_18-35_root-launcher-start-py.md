# 2026-12-15_18-35_root-launcher-start-py — one-command setup and launch (`python start.py`); full version by default in the README

- **Status:** DONE (pending PR)
- **Agent / part:** claude / D (app launch) + docs
- **Backlog id:** none (user request, 2026-12-15T18:32Z)
- **Commit(s):** branch `setup/launcher`
- **Baseline:** none

## Files
- `start.py` (new, project root) — stdlib-only launcher: picks the environment, installs on first run, records the
  setup, launches `python -m findsee.app` with the pass-through arguments.
- `tests/test_start_launcher.py` (new) — 27 tests; no real installs (every subprocess call is faked).
- `README.md`, `README.zh-TW.md` — "Try it" now leads with the full version via `python start.py --port 8860`; the
  light demo is the alternative; privacy line no longer says "the demo above".
- `DEVELOPMENT.md`, `docs/zh-TW/DEVELOPMENT.md` — step 1 names `python start.py setup` / `check`; manual setup kept;
  status and voice lines updated to PR #6 (`python -m findsee.app --voice`, record `20261215T184132Z_B_voice`).
- README pair (second commit) — a **Voice** paragraph (`python start.py --voice --port 8860`, what was and was not
  verified) and the status line (microphone and real speakers still to test).

## What and why
The user asked for a quick setup script or an automatic setup pipeline on the first start, conda-aware with a
fallback, at the project root, and for the README to default to the full version. A teammate had followed the
README's `--mode1 demo` quick start and found no upload.

`start.py` behaviour:
- environment (`--env auto`): the project env it already runs in (conda `findsee` with `conda-meta`, or the
  project `.venv`); otherwise conda (`$CONDA_EXE`, PATH, or the default Miniconda/Anaconda/Miniforge/Mambaforge
  folders in the home directory), using env `findsee` or creating it with `conda create -n findsee
  --override-channels -c conda-forge python=3.11` (conda-forge avoids the default channels' terms-of-service
  prompt that fails non-interactive creates); otherwise a `.venv` made with the running Python (>= 3.10, warns
  if not 3.11).
- profiles from the app arguments: `--mode1 demo` -> `ci/runtime.txt`; anything else -> full
  (`requirements.txt`, CPU torch/torchvision from the PyTorch CPU index except on macOS, Ultralytics' dependencies
  plus CLIP from git, `ultralytics==8.4.235 --no-deps`, exactly as ENVIRONMENT.md); `--voice` adds
  `requirements-voice.txt` and is passed on to the app.
- shows the plan and asks once (`--yes` skips; non-interactive without `--yes` refuses); needs git for the full
  version (checked first); verifies key imports; writes `.cache/findsee-setup.json` (plan version, env kind,
  interpreter, profiles, SHA-256 of the requirement files). Later runs launch directly; a changed requirement file,
  a missing interpreter or a newly requested profile triggers setup again in the same environment.
- `check` and `--dry-run` change nothing. Weights stay with the app (downloaded and SHA-256-checked on first full
  start).

Name: `findsee.py` (the user's example) would shadow the `src/findsee` package whenever `python -m findsee.app`
runs from the project folder (the current directory comes first on `sys.path` with `-m`), so the file is
`start.py`. Command word `setup`/`check` is recognised only as the first argument; a positional argparse argument
swallowed app values such as `8860`.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| launcher tests (conda `findsee`, Windows 10) | - | 27 passed | none | E0 | n/a |
| full suite in the worktree | 1562 passed, 1 skipped (main) | 1589 passed, 1 skipped | none | E0 | n/a |
| `python start.py check --port 8860` in conda findsee | - | plan shown: current env, full profile, 4 pip steps | none | E0 | n/a |

Not run: a real first-run install (the guard forbids agent package changes; the env here is already complete), a
conda create, the `.venv` fallback on a machine without conda, macOS/Linux.

## Interfaces touched
none (the app's CLI is unchanged; the launcher only passes arguments through)

## Rollback
Revert the commit; delete `.cache/findsee-setup.json` if a launcher run created it.

## Platform coverage
Windows: tests + check pass. macOS / Linux: code paths covered by unit tests with injected platform names only.

## Comment discipline
Every block, constant and variable in `start.py` and the tests is commented; all functions have docstrings.

## Notes / follow-ups
- Keep `TORCH_PINS`, `DETECTOR_EXTRAS`, `ULTRALYTICS_PIN` in step with `docs/project/ENVIRONMENT.md`; bump
  `PLAN_VERSION` when the steps change so existing setups rerun.
- `--voice` (follow-up after PR #6): installs `requirements-voice.txt` and, if `models/faster-whisper-small/model.bin`
  is missing, runs `huggingface_hub.snapshot_download('Systran/faster-whisper-small', revision=536b0662...,
  local_dir=models/faster-whisper-small, token=False)` with `HF_HOME=.cache/huggingface` (Codex hand-back
  `work/codex-main/B-20261215T1833Z-codex-7be4/HANDBACK.md`); a deleted model folder makes the record stale.
  `--voice` with the light demo is refused before installing (the app refuses it too). Tests: 30 passed.
- Follow-up (branch `setup/conda-env-name`, user request "ask in the start pipeline and record it"): a first setup
  that goes through conda asks `conda environment name (Enter = findsee)`, validates it (letters, digits, `_.-`,
  max 64, not `base`, 3 tries), plans/creates that env, prints a note when it already exists, and records it as
  `conda_env` in `.cache/findsee-setup.json`; later runs reuse the recorded interpreter and never ask. `--yes`,
  non-interactive runs, `check` and `--dry-run` use `findsee` without asking. 36 launcher tests.

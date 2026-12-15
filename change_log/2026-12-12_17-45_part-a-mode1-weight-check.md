# 2026-12-12_17-45_part-a-mode1-weight-check — the web app downloads the Mode 1 weights on first start

- **Status:** DONE
- **Agent / part:** claude (lead `A-20261212T1526Z-claude-08d5`) / A (one line in D's `app/main.py`)
- **Backlog id:** B-01 (member demos); user report "members cannot detect the objects in the web UI demo";
  user decision: "let the weights be downloaded automatically when start"
- **Commit(s):** see `git log -- src/findsee/mode1/weights.py`
- **Baseline:** `6c6ac52`

## Files
- `src/findsee/mode1/weights.py` (new) — the two weight files (relative path, official URL, SHA-256, size),
  `missing()`, and `download()` / `download_missing()`: each file goes to a same-folder `.part` file and becomes
  the model file (hard link, else checked replace) only if its SHA-256 matches; existing files are never
  overwritten; progress is logged at WARNING so it shows without logging setup; generic User-Agent.
- `src/findsee/mode1/detect.py` — `_load_world(download=False)` and `Detector(..., download_weights=False)`:
  download only when asked; a failed or mismatched download becomes `FileNotFoundError` naming the file, like a
  missing one. The camera CLI, evaluations and tests keep the offline rule (`test_missing_weights_fail_before_camera`).
- `src/findsee/app/main.py` — the local Mode 1 preflight uses `Detector(download_weights=True)`; the existing
  error and its `--mode1 demo` hint remain for offline machines.
- `scripts/fetch_mode1_weights.py` (new) — diagnostic: detector packages present (listed, never installed),
  SHA-256 of existing files, fetch of missing ones through the same module; `--check` never downloads.
- Tests: `tests/mode1/test_weights.py` (4), `tests/test_fetch_mode1_weights.py` (5); fake `urlopen`, no network.
- `README.md`, `README.zh-TW.md`, `docs/project/ENVIRONMENT.md`, `docs/zh-TW/ENVIRONMENT.md` — first-start
  download, the check command, and that `--mode1 demo` cannot detect anything.

## What and why
Members reported that nothing is detected in the web UI. Nothing in the setup said how to obtain the two weight
files, which git does not carry; without them the app stopped and suggested `--mode1 demo`, which has no upload
panel, so following that advice can never give a detection. The user asked for an automatic download at start.
(The user then added that several objects are hard to detect, i.e. low recall even with weights; handled
separately.)

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| fresh-clone E2E: `Detector(download_weights=True)` with `MODELS_DIR` pointed at an empty scratch folder | none | both files downloaded (Ultralytics v8.4.0, CLIP registry), SHA-256 verified, model loaded in 44.5 s total; `phone_04.jpg` -> phone 0.65; scratch removed | this log | E0 | 1 photo |
| HTTP HEAD of both URLs | none | 200; 25,923,032 and 353,976,522 bytes (equal to the verified local files) | this log | E0 | 2 URLs |
| new tests | none | 9 passed (an offline download first left a `.part` file because the descriptor was opened after `urlopen`; fixed by wrapping it first) | this log | E0 | fakes |
| `tests/app` + `tests/mode1`, `FINDSEE_TEST_WORLD=1`, conda `findsee` | 162 | 167 passed | this log | E0 | fakes + real weights |
| `fetch_mode1_weights.py --check` on this laptop | none | 4 packages ok, both weights verified, exit 0 | this log | E0 | this machine |

## Interfaces touched
`Detector.__init__` gains keyword-only `download_weights=False` (backward compatible). New module
`findsee.mode1.weights`.

## Rollback
Revert the commit; the app again stops when weights are missing.

## Platform coverage
Windows 10 (NTFS), conda `findsee`, CPU. Standard library only for the download; macOS / Linux untested.

## Comment discipline
Module, class and function docstrings; comments on constants and each step.

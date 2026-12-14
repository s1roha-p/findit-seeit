# 2026-12-14_16-59_ci-findsee-pipeline — FindSee CI/CD on free hosted runners (checks, CPU A/B, native images, desktop, inference)

- **Status:** DONE locally; committed on `ci/findsee` and `part-a/mode1` (user-approved 2026-12-14T17:33Z); hosted runs on draft PR #5: all 24 checks passed at 444ba36
- **Agent / part:** claude (lead), codex (patch 05 inference tools; independent review), gemini (patch 04 desktop) / all parts (CI only)
- **Backlog id:** none (user-assigned CI/CD lead task, starter bundle `work/tmp/FindSee-CI-Handoff`)
- **Commit(s):** see `git log` on `ci/findsee` (3 ci commits) and `part-a/mode1` (test fix + records)
- **Baseline:** origin/main 158c0fa (CI branch base); part-a/mode1 59f1d07 (demo branch)

## Files
On `ci/findsee` (all new; no application file changes):
- `.github/workflows/findsee-checks.yml` — PR lint (ruff E9/F63/F7/F82, actionlint), CI unit tests, pytest, UI build and real HTTP check on 3 OS; 5 OS when called; gate "FindSee verification"
- `.github/workflows/findsee-images.yml` — native amd64 image on PRs; amd64 + arm64 when called; no push
- `.github/workflows/findsee-delivery.yml` — plan job (merged / dispatch / CI-change rehearsal / skip), 5-OS verify, Mode 2 CPU A/B on 5 OS, both images
- `.github/workflows/findsee-desktop.yml` — unsigned PyInstaller one-folder builds (PR on packaging changes: 3 OS; dispatch: 1 host)
- `.github/workflows/findsee-inference.yml` — manual real-model CPU lane (Part A stack, verified weights, real-weight tests, E0 latency + AP50)
- `ci/__init__.py`, `ci/README.md` — package marker; companion documentation for every workflow
- `ci/launch_demo.py`, `ci/serve_check.py` — offline demo launcher (`--port`, loopback, `--mode1 demo`); cross-platform HTTP health check on a free port
- `ci/cpu.py`, `ci/test_cpu.py` — synthetic Mode 2 E0 timing, offline comparison, same-runner alternating A/B with consistent-regression warnings; 10 unit tests
- `ci/runtime.txt`, `ci/tests.txt`, `ci/torch-cpu.txt`, `ci/inference.txt` — dependency lists constrained by `requirements.txt` / ENVIRONMENT.md pins
- `ci/docker/{Dockerfile,Dockerfile.dockerignore,context.py,smoke.sh}` — digest-pinned offline image, tracked-file context, native smoke test
- `ci/package_demo.py` — generated PyInstaller spec (gradio as .py), asset checks, clean-folder and HTTP smoke tests, archive
- `ci/mode1_cpu.py`, `ci/device_probe.py` — Part A real-weight CPU timing (`--source`), accelerator probe
- `ci/publish/findsee-demo-publish.yml` — reviewed GHCR opt-in workflow, DISABLED (outside `.github/workflows/`)

On `part-a/mode1`:
- `tests/mode1/test_ranking.py` — `pytest.importorskip("torch")` in the synonym-averaging test (it failed on the slim CI install)

## What and why
Reviewed the six starter patches against the live branches and implemented them with these changes: a real HTTP
check of the server on every PR OS (no local Docker here); `--port` and free-port selection (Windows reserves
7779-7878 on the lead laptop, including 7860); exact `--mode1` detection; CI unit tests run in the lint job;
actionlint; pip caching and a conditional libGL install for the non-headless OpenCV wheel on Linux; base image
digest pin; a plan job so delivery also rehearses CI changes before merge and resolves the A/B baseline; CPU
regression analysis as a same-runner alternating A/B (informational warnings); desktop spec with
`module_collection_mode` for gradio and asset/HTTP checks (Gemini); Part A timing with `--source`, exit 3 when the
detector is absent, peak RSS, pinned inference stack and medium-weight verification (Codex). Publication stays
disabled; no repository settings changed.

## Evidence
All local runs: Windows 10, i7-11370H, conda `findsee` (Python 3.11.18). "ML hidden" = pytest plugin blocking torch,
ultralytics, CLIP, paddle* (simulates `ci/tests.txt`).

| what | result | tier | notes |
|---|---|---|---|
| main 158c0fa suite, ML hidden | 1166 passed | - | CI base |
| part-a 59f1d07 suite, ML hidden | 1 failed before fix; 1530 passed, 2 skipped after | - | the fix above |
| `ci/launch_demo.py --no-launch`, ML hidden | main pass; part-a pass (Mode 1 effective=demo) | - | |
| `ci/serve_check.py` (offline demo, free port) | main ok 47 components 8.2 s; part-a ok 55 components 7.2 s | E0 | |
| Real demo `python -m findsee.app.main` (local Mode 1, real weights) | port 7860: FAILS (Windows reserved range 7779-7878); port 8860: ok, 118 components, 21.4 s | E0 | deployment works; port is the issue |
| `ci/cpu.py` A/B, quick, 3 rounds, identical Mode 2 code | median +1.5 % / +6.8 %, no regression flagged | E0 | sanity of the A/B |
| CI unit tests | 10 passed; 15 after the review fixes | - | |
| Docker context staging | 35 tracked files, no data/models/tests | - | |
| smoke.sh arch/profile guards | arm64 on x86 exit 1; bad profile exit 2 | - | |
| Workflow structure (YAML, needs, inputs, local uses, SHA pins) | 5 workflows, no problems | - | scratch validator; actionlint not available |
| Undefined names / syntax (F821-like) | none in src tests eval scripts ci (both trees) | - | ruff not installed locally |
| Mode 1 CPU (Codex), small fused synonyms | synthetic p50 194.2 ms; web p50 230.7 / p90 376.5 ms; web detailed p50 760.6 ms; peak RSS ~2.0 GiB | E0 | `work/codex-main/CI-20261214T1659Z-codex-inf/RESULTS.md` |
| `ci/device_probe.py cuda:0` | CUDA unavailable (CPU torch build), exit 1 | - | RTX 3060 present, not usable without a CUDA torch |
| Docker build/run, GitHub runs, PyInstaller build, actionlint | NOT RUN | - | no Docker/PyInstaller/actionlint locally; no push yet |

### Independent review (Codex MAIN, `work/codex-main/CI-20261214T1659Z-codex-review/REVIEW.md`)
1 high, 5 medium, 2 low; all addressed:
- High: the committed Part A test needs torch on the slim install -> the `importorskip` fix above.
- A/B accepted changed preset settings -> presets whose `preset_config` differs are reported as `workload_changed`
  (no verdict); the strict offline comparison refuses them.
- Desktop HTTP probe ran from the source checkout -> a custom `serve_check.py` command inherits the caller's cwd.
- Dispatch baseline ref with `#` -> percent-encoded with `jq @uri` before the API call.
- Concurrency could discard queued manual runs -> per-run groups for dispatch, merge and called runs.
- A/B reducer validated pairs in isolation -> every round checked against round 1 per side (setup, settings,
  revision), provenance required, renamed presets give a reason instead of a KeyError.
- Summary/threshold -> absolute table is the median over rounds, warning wording precise, threshold finite and
  >= 0, decisions on unrounded values.
- Rename away from `ci/` missed -> `previous_filename` counted; PRs at the 3000-file API cap rehearse.
- Also from the review: the plan job no longer starts a runner for a PR closed without merging.
After the fixes: 15 CI unit tests pass; plan-job shell logic simulated for 6 scenarios (stubbed gh/jq), all correct;
A/B rerun (identical code) median -0.8 % / -2.9 %, none flagged. Still unverified: per-frame raw samples (the
benchmark does not emit them), real fork-merge payloads, desktop archive sizes.

### First hosted runs (draft PR #5)
- Run 1 (0c09254): two failures, fixed in 444ba36. actionlint typed `!inputs.revision && ...` in
  `cancel-in-progress` as a string, so it now compares two booleans. The Ubuntu desktop bundle failed at start-up in
  PyInstaller's pkg_resources runtime hook (`No module named 'backports'`), so the spec now excludes
  pkg_resources. Windows and macOS desktop builds had already passed.
- Run 2 (444ba36): **all 24 checks passed** (delivery run 49350485719).
  - pytest 1166 tests, 0 failures on ubuntu-24.04, ubuntu-24.04-arm, windows-2025, macos-26 and
    macos-26-intel.
  - Native images: amd64 is 1.10 GB, built in 47 s; arm64 is 0.99 GB, built in 38 s. Both run as user
    10001:10001, are healthy with no network, and serve `/config`.
  - Desktop bundles pass the UI-build and HTTP checks on Windows, macOS arm64 and Linux.

Mode 2 CPU A/B against the parent commit, quick profile, 3 rounds (E0, identical Mode 2 code on both sides):

| Runner | Median ms, amd / cataract | A/B median change, amd / cataract | Flagged |
|---|---|---|---|
| ubuntu-24.04 (EPYC 9V74) | 8.4 / 5.9 | -0.3 % / +0.3 % | none |
| ubuntu-24.04-arm | 12.2 / 8.5 | +1.0 % / -0.9 % | none |
| windows-2025 (EPYC 9V45) | 8.3 / 6.1 | -4.8 % / -3.3 % | none |
| macos-26 (M1, virtual) | 19.3 / 12.4 | +4.8 % / -12.1 % | none |
| macos-26-intel (i7-8700B) | 15.6 / 10.4 | +14.1 % / -7.5 % | none |

The macOS noise up to 14 % in this run looked covered by the every-round rule, but the next rehearsal (8c9a9e7, run
49352312593) flagged a false +31.8 % "regression" on macos-26 with identical code (rounds +31.8/+32.0/+11.6 %;
Gemini measured sd 24 % over 60 identical-code macOS rounds). Fixed after Gemini's review: the A/B now always uses the
standard profile (100 frames) with 4 alternating rounds, and a 15 % threshold on macOS (10 % elsewhere).

Follow-ups:
- The Linux arm64 CPU name is reported only as `aarch64`, because /proc/cpuinfo has no model name there.
- The images are about 1 GB, mostly ffmpeg, gradio and OpenCV.

## Interfaces touched
none (CI reads the app through `findsee.app.main._build_parser/main` and existing eval CLIs).

## Rollback
Delete the `ci/findsee` branch (or revert its commits); nothing else depends on it. Revert the one-line test change on
`part-a/mode1` if wanted (it only adds a skip).

## Platform coverage
Windows x64 local: pass (tests, UI, HTTP, CPU A/B, Mode 1 timing). GitHub-hosted (PR #5, 444ba36 and 8c9a9e7):
pass on ubuntu-24.04, ubuntu-24.04-arm, windows-2025, macos-26 and macos-26-intel (tests, CPU A/B); Docker amd64 and
arm64; desktop builds on Windows, macOS arm64 and Linux. Not yet run: the manual real-model lane on hosted runners,
fork-PR and real merge events. GPU: unsupported in the current torch build.

Merge-readiness reviews: Codex MAIN `work/codex-main/CI-20261214T1659Z-codex-review/REVIEW2.md` (MERGE; 5
non-blocking follow-ups, all applied before merge: complete Part A file check in the inference lane, job summary
renders incomparable series, exact-threshold tolerance, revision and preset settings required, README cost/trust
notes); Gemini MAIN `work/gemini-main/CI-20261214T1659Z-gemini-desk/REVIEW_PR5.md` (MERGE AFTER FIXES: B1 human
review - waived by the user; B2 A/B false positive and arm64 CPU name "unknown" - standard profile, 4 rounds, 15 %
on macOS, ARM implementer/part fallback; B3 desktop artifacts and three pip cache keys - archives uploaded only on
manual runs, one shared cache key; B4 ready_for_review re-runs - trigger removed; follow-ups applied: desktop
`paths` and GLib, smoke tests write to the probe folder, inference pip cache and GLib. Deferred: dropping ffmpeg or
using headless OpenCV in the image, desktop archive trimming and compression level, seeding main's caches). The user waived the
one-member human review for this PR (2026-12-14: "merge it if both reviews pass, team members are not reviewing").

## Comment discipline
Every new file has a module docstring; functions have docstrings; workflow steps and variables carry comments.

## Notes / follow-ups
- Demo day: start with `--port 8860` (or another port outside `netsh int ipv4 show excludedportrange protocol=tcp`).
- The owner sets required checks after the first passing PR run; GHCR publication needs the steps in `ci/README.md`.

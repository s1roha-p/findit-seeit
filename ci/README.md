# FindSee CI/CD

Continuous integration for FindSee on free, standard GitHub-hosted runners. These files only add checks: they do not
change the app, its defaults or the dependency pins. The normal local demo is still `python -m findsee.app.main`
(see the top-level README).

## What runs when

| Event | Workflow | Runs |
|---|---|---|
| PR to `main` opened or updated | `findsee-checks.yml` | Lint, CI unit tests, full pytest suite, UI build and a real HTTP check on Ubuntu x64, Windows x64 and macOS Apple Silicon. Gate check: **FindSee verification** |
| PR to `main` opened or updated | `findsee-images.yml` | Native Linux amd64 offline-demo image: build, UI build, health check, `/config`, synthetic CPU timing. Check: **Demo container on amd64** |
| PR merged into `main`, or **Run workflow** on *FindSee delivery* | `findsee-delivery.yml` | Plan, then checks on 5 native targets (adds Ubuntu arm64 and macOS Intel), synthetic Mode 2 CPU A/B on the same 5, and native amd64 + arm64 images |
| PR that changes `ci/` or a `findsee-*` workflow | `findsee-delivery.yml` | The same full delivery as a pre-merge rehearsal on the PR's merge commit (CPU baseline = the merge commit's first parent, i.e. the base branch tip) |
| PR closed without merging, direct push | none | Delivery is skipped; a PR closed without merging starts no runner at all (other PR updates run only the ~10 s plan job) |
| PR changing the packaging scripts, or manual run | `findsee-desktop.yml` | Unsigned one-folder desktop build (PyInstaller): Windows, macOS arm64 and Linux on PRs, or one chosen host |
| Manual run only | `findsee-inference.yml` | Real Mode 1 models on CPU: installs the Part A stack, fetches and SHA-256-checks the weights, real-weight tests, E0 latency and AP50 |

All workflows use a read-only token (`contents: read`; the delivery plan job also gets `pull-requests: read` to list a
PR's files), pin every action to a full commit SHA, and never use secrets or push anything. Fork PRs run on the same
standard runners with the same read-only rights.

## Cost

Zero on this public repository: only standard hosted runner labels (`ubuntu-24.04`, `ubuntu-24.04-arm`,
`windows-2025`, `macos-26`, `macos-26-intel`); no larger or GPU runners, no paid cache or storage. Artifacts expire:
test XML 7 days, CPU and container reports 14 days (a few kB each), desktop archives 1 day. Desktop archives are the
only large ones (about 110-170 MB per host; three hosts measured 421 MB together on 2026-12-14), so they are uploaded
only from manual runs; PR builds are smoke-tested and discarded. All workflows share one pip cache key
(`requirements.txt`, `ci/runtime.txt`, `ci/tests.txt`) so the free 10 GB Actions cache holds one copy per OS. If the
repository became private, minutes and artifact storage would count against the plan's quota (macOS minutes at a
multiplier); review before changing visibility.

Desktop archives are produced from the code they were built from: share only archives from a manual run on
reviewed `main`.

## Evidence rules

CPU timings from CI are tier **E0**: hosted runners are shared VMs. The delivery A/B times the candidate and its
baseline (the merge's first parent, or a chosen ref) on the same runner with the same interpreter and packages, so
it isolates code changes: the standard profile (100 frames per preset) in four alternating rounds, each side going
first twice. A preset is reported as a regression only when its median latency is worse than the threshold in every
round: 10 % on Linux and Windows, 15 % on the noisier macOS VMs (identical code showed up to ~32 % single-round noise
there with 10-frame runs). A regression produces a warning, never a failed build. Mode 1 numbers from
`findsee-inference.yml` are E0 on the 3 synthetic and 9 web fixtures; keep AP50, TP, FP and FN beside latency. Nothing
from CI goes on a slide without an E2 record (`docs/project/EVALUATION_PROTOCOL.md`).

## Local commands (project environment)

```sh
python -m unittest discover -s ci -t . -p "test_*.py"   # CI helper unit tests
python ci/launch_demo.py --no-launch                      # offline UI build
python ci/serve_check.py                                  # offline demo on a free port: GET / and /config
python ci/cpu.py --profile quick                          # synthetic Mode 2 timing (JSON on stdout)
python ci/cpu.py --profile quick --baseline-tree OTHER_CHECKOUT --output ab.json   # same-host A/B
python ci/mode1_cpu.py --split web --cycles 3             # Part A checkouts with verified weights only
python ci/device_probe.py cuda:0                          # accelerator probe (not a benchmark)
bash ci/docker/smoke.sh amd64 quick                       # needs Docker on a native Linux host
```

On Windows, Hyper-V/WSL can reserve port ranges (check `netsh int ipv4 show excludedportrange protocol=tcp`). If
`7860` is inside one, start the app with another port, for example `python -m findsee.app.main --port 8860`.

## Container image

`ci/docker/Dockerfile` builds the offline demo: Python 3.11 slim (digest-pinned), the four runtime packages at the
team's pins, `src/` and `eval/` sources staged from tracked files by `ci/docker/context.py`, user UID 10001,
health check on the container's loopback. It contains no weights, fixtures, data or credentials, and Mode 1 runs as
its demo stub. To try a locally built image: `docker run --rm -p 127.0.0.1:7860:7860 findsee-demo:local-amd64`
(keep the host side on loopback).

## Settings for the repository owner (not changed by these files)

After the checks have passed once on a real PR: require **FindSee verification** and **Demo container on amd64**,
require one approving review, dismiss stale approvals, block force pushes and limit bypasses on `main`. Add
`merge_group` to the checks and images triggers if a merge queue is enabled.

## Disabled until the owner authorizes

- Image publication to GHCR: the reviewed opt-in workflow `ci/publish/findsee-demo-publish.yml` is kept out of
  `.github/workflows/`, so it cannot run. It needs a protected
  `main`, a `findsee-demo` environment with required reviewers, the repository variable
  `FINDSEE_ENABLE_DEMO_PUBLISH=true` and an explicit confirmation input; image scanning, SBOM and provenance come first.
- GPU: GitHub has no free GPU runners. `ci/device_probe.py` checks CUDA or Apple MPS on a real machine; the detector
  itself is CPU-only today and needs explicit device and precision selection before any GPU benchmark.
- Signing, notarization and installers for the desktop prototype.

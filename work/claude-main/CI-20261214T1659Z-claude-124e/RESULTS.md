# CI-20261214T1659Z-claude-124e — FindSee CI/CD lead session (Claude MAIN)

Started 2026-12-14T16:59Z. User-assigned: own the FindSee CI/CD implementation from the starter bundle
`work/tmp/FindSee-CI-Handoff` (patches 01-06), keep publication and paid infrastructure disabled, keep the local demo
working, helpers allowed (Codex MAIN, Gemini MAIN).

## Where things are

- CI branch `ci/findsee` from origin/main 158c0fa, worktree `work/tmp/ci-wt`, all files UNCOMMITTED (awaiting the
  user's commit/push authorization). Change log: `change_log/2026-12-14_16-59_ci-findsee-pipeline.md`.
- Demo branch `part-a/mode1` (59f1d07): one uncommitted test fix, `tests/mode1/test_ranking.py` (`importorskip`).
- Scratch: `work/tmp/ci-sim/` (ML-import blocker plugin, F821-like scanner, workflow validator, plan-job simulation),
  `work/tmp/ci-a/` (detached part-a worktree used for slim-install runs; holds copied ci files, untracked).
- Helper records: Codex patch 05 `work/codex-main/CI-20261214T1659Z-codex-inf/RESULTS.md`; Codex review
  `work/codex-main/CI-20261214T1659Z-codex-review/REVIEW.md`; Gemini patch 04
  `work/gemini-main/CI-20261214T1659Z-gemini-desk/RESULTS.md`.

## Verification (Windows 10, i7-11370H, conda findsee, Python 3.11.18)

| Check | Result |
|---|---|
| main 158c0fa pytest, ML packages hidden (simulated CI install) | 1166 passed |
| part-a 59f1d07 pytest, ML hidden | 1 failed (torch import) -> fixed -> 1530 passed, 2 skipped |
| ranking test with real torch | 7 passed |
| UI build `ci/launch_demo.py --no-launch`, ML hidden | main pass; part-a pass (Mode 1 demo) |
| HTTP check `ci/serve_check.py` | main 47 components 8.2 s; part-a 55 components 7.2 s / 6.1 s |
| Real demo, local Mode 1, real weights | port 7860 FAILS (Windows reserved 7779-7878); port 8860 OK, 118 components, 21.4 s |
| CPU A/B quick x3, identical Mode 2 code | +1.5/+6.8 % then -0.8/-2.9 % median; nothing flagged (sanity) |
| CI unit tests | 15 passed |
| Plan job logic (stubbed gh/jq) | 6/6 scenarios correct |
| Workflow structure / undefined names / ASCII / bash -n | pass |
| Docker build/run, GitHub-hosted runs, actionlint, ruff, PyInstaller build | NOT RUN (not installed locally; no push) |
| GPU | RTX 3060 present; torch is the CPU build -> `device_probe.py cuda:0` reports CUDA unavailable |

Mode 1 CPU E0 (Codex; small, fused, synonyms; 59f1d07 + test fix): synthetic p50 194.2 ms; web p50 230.7 ms,
p90 376.5 ms; web detailed p50 760.6 ms; init 10-13 s; peak RSS ~2.0 GiB.

## Hosted runs (draft PR #5, https://github.com/s1roha-p/findit-seeit/pull/5)

- Run 1 (0c09254) had two failures: the actionlint expression type and Ubuntu desktop start-up (pkg_resources hook).
- Run 2 (444ba36), with both fixed, passed **all 24 checks**:
  - pytest 1166/0 failures on 5 native OS;
  - amd64 and arm64 images healthy;
  - desktop bundles on 3 OS;
  - CPU A/B on 5 OS, none flagged.
- Details are in the change log's "First hosted runs" section.

## Next

1. User approves commits (plan in the final report) and the push of `ci/findsee` + a PR to main; the PR itself runs
   checks (3 OS), the amd64 image, the full delivery rehearsal (5 OS, A/B, amd64+arm64 images) and the desktop builds.
2. Fix whatever the first hosted run reveals; then the owner sets required checks.
3. GHCR publication, GPU lane, signing: only with explicit authorization (see `ci/README.md`).

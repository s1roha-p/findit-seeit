# Claude MAIN takeover - Mode 1, 2026-12-12

Start as **Claude MAIN, Part A with Part D integration**, in `C:\git\findit-seeit`.
The user requested this handoff. Continue Mode 1 on `part-a/mode1`. The user authorized
weight downloads and discretion over when to commit and push. Follow your active guard.
No real camera collection, personal data, PR merge or default capture cadence was approved.

## Read first

1. Follow AGENTS.md and CLAUDE.md startup, including PROGRESS.md, work/WORKBOARD.md,
   work/BACKLOG.md and advisor ledgers. Take a fresh bounded claim. Codex's claim is released.
2. The user explicitly wants workers. Read docs/project/ORCHESTRATION_METHOD.md, write a brief,
   assign a disjoint worker task and verify its files and tests yourself. See subagents/W1_web.md
   and W1_record.md here. W1 is done. No worker is waiting for a response.
3. Run `git status --short --branch` and inspect the diff before editing. **Preserve the
   uncommitted Gemini Round 12 work** in the shared checkout. It includes advisor/gemini,
   the Dec 3 Carbon change log, eval, app/controller.py, mode2, their tests, both architecture
   guides, PROGRESS, BACKLOG and WORKBOARD. It predates this Mode 1 work. Avoid bulk staging,
   resets, cleanup of unknown files or switching this checkout. Stage only your own hunks.

## Branches and merge order

| Order | Branch and head at implementation | Next step |
|---|---|---|
| 1 | part-c/dual-orch-test 035ad15 | [PR #1](https://github.com/s1roha-p/findit-seeit/pull/1) into main. Draft at creation. Recheck documentation conflicts and resolve in isolation. |
| 2 | part-d/app-shell 5bc1e8f | [PR #2](https://github.com/s1roha-p/findit-seeit/pull/2) into Part C. Retarget to main after #1 lands and review the diff. |
| 3 | part-a/mode1 from 5bc1e8f | 61596b4 local detector/store, c00d57f web and timer. No Mode 1 PR opened. Compare against Part D until #2 lands. |

Recheck live PR state before acting. Preserve ancestry when possible. If a parent was squash
merged, check for duplicate commits before retargeting. The Part D sample HTTP 403 fix was
09e0588. Ctrl+wheel zoom, drag and reset work on the enhanced Mode 2 image.

## Run and verify locally

PowerShell in the project root. The existing conda findsee environment has the CPU packages.
See docs/project/ENVIRONMENT.md for rebuilding and change_log/2026-12-12_14-47_part-a-mode1.md
for both SHA-256 digests. Local ignored weights are models/yolov8s-worldv2.pt and
models/clip/ViT-B-32.pt. No extra install needed on this machine.

```powershell
$env:PYTHONPATH = 'src;.'
$env:GRADIO_ANALYTICS_ENABLED = 'False'
conda run -n findsee --no-capture-output python -B -m findsee.mode1 --port 7863
```

Open http://127.0.0.1:7863 and upload tests/fixtures/mode1/desk.png. Enter Desk, press
**偵測並儲存**, ask for phone or remote and hand each to Mode 2. This stores a synthetic
JPEG and metadata locally. Use a fresh project scratch FINDSEE_DATA_DIR for isolated runs.
The earlier 7863 test server was stopped. A separate offline demo may still run on 7862.
The ordinary findsee.app entry point uses a stub. Only the mode1 CLI enables local indexing.

For regression checks in a fresh shell set the same two environment variables, then run
`conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider tests/mode1 tests/app`.
Set `$env:FINDSEE_TEST_WORLD='1'` for the local-weight test. Use fresh in-project scratch
for pytest basetemp. The working tree passed 108 tests including W1's 16 and real CPU inference.
See change_log/2026-12-12_15-15_part-a-mode1-web.md for the HTTP check and original failures.
In a clean detached checkout of c00d57f the same two test directories passed 105 cases,
with one opt-in model test skipped. Two additional app cases exist only in the dirty tree.
The full repository suite has not been rerun for this branch.

## Next useful work

1. B-01. Build a repeatable per-item recall report on synthetic fixtures first. Follow
   docs/project/EVALUATION_PROTOCOL.md and DATA_POLICY.md before any E1 run on 20+ authorized
   photos. The three demo drawings had zero detections at 0.30. The synthetic desk passed
   after class-agnostic NMS at IoU 0.8. Check overlapping objects on dev before tuning.
2. B-03. Test the real timer only with permission. The optional CLI flags are
   `--camera 0 --location desk --interval-seconds 60`. Without the interval it captures once.
   Without any camera flags there is no automatic capture. A-006 quality 85 and 300 seconds
   remain a user decision. Review startup failure handling and storage after interruption.
3. Keep the shared backend contract stable. Mode 1 supports typed English and Traditional
   Chinese aliases, one latest sighting per label, JPEG/SQLite WAL storage, 24-hour pruning
   on use and Mode 2 crops. Part B voice and real-world accuracy are still pending.

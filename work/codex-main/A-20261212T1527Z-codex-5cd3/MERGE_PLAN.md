# C-A4 merge plan for Claude MAIN

Snapshot 2026-12-12 16:37 UTC, Dec 13 Taipei. Repository s1roha-p/findit-seeit.
Only git fetch origin --prune and inspection performed. No changes to PRs, checkout or index.
GitHub PR reads included checks, review threads and comments. Local numbers use fetched three-dot
diffs and git merge-tree --write-tree --name-only --no-messages. Rerun after any push.

## Decision

Keep both PRs open. Merge #1 into main with a **merge commit**, retain its branch, then retarget
#2 to main and use a **merge commit** again. Successful merges close the PRs. Never close them
as a substitute for integrating code. Disable automatic branch deletion or arrange retention
before #1. Check the actual base after each action. No merge is authorized by this report.

| Ref | SHA |
|---|---|
| M origin/main | 0c2f2cfda9151f1d530ad612fec00b99913d3f14 |
| C origin/part-c/dual-orch-test | 035ad15b2e2dfc196f5adb2a8ba14dd2987e831b |
| D origin/part-d/app-shell | 5bc1e8f6e4c4cd81fe0e1dfe7527f0eb108543a6 |
| A origin/part-a/mode1 (moving) | ebeda8be97805b5b5f6d9e96806b8659ea5a8d1e |

| PR | Base / head | GitHub state | Ahead / behind | Files | Lines added / removed |
|---|---|---|---|---:|---:|
| [#1](https://github.com/s1roha-p/findit-seeit/pull/1) | M / C | open draft, conflicting | 14 / 3 | 182 | 27692 / 40 |
| [#2](https://github.com/s1roha-p/findit-seeit/pull/2) | C / D | open ready, mergeable into C only | 7 / 0 | 99 | 12907 / 508 |

Both have auto-merge off, zero reported checks (0 passed, pending or failed), no review submissions,
comments or unresolved threads. No CI success can be inferred. D vs M is 21 ahead, 3 behind,
249 files +40143/-92. A descends directly from D, 7 ahead, 0 behind, 56 files +5630/-14.
Part B is outside this sequence.

## CLAUDE.md section 7

Neither passes yet. Both have change logs (17 and 8 changed entries respectively). #1 reports
885 historical passes. #2 reports 82 app passes with additional local edits. Neither proves
the final integrated tree. No tests executed in this inspection lane. Require one other team
member to review each final diff, resolve feedback and verify checks before merging.
An agent review alone does not establish this gate.

Static spot checks agree with the published ARCHITECTURE signatures. C pipeline.py:333 exposes
enhance(image, preset). Verify same-shape uint8 BGR, determinism, error types and ROI handling.
D app/main.py:72 builds Blocks and app/controller.py:652,737,819 implement query, original-source
handoff and OCR from the raw zoom crop. The run_ocr docstring incorrectly says enhanced image.
Correct it while reconciling D, preserve the actual raw crop and disclaimer tests. Full interface
compliance remains conditional on integrated tests and review.

## Conflicts to reconcile

- #1 against M, eight files. In PROGRESS.md, work/BACKLOG.md and work/WORKBOARD.md union records
  by ID, preserve newer statuses and both ownership histories. In docs/project/ARCHITECTURE.md,
  ENVIRONMENT.md and MODE2_DEMO_GUIDE.md keep verified C behavior and main's current setup.
  In docs/project/ORCHESTRATION_METHOD.md preserve main's Gemini research role and C lane guidance.
  For requirements.txt compare pins manually. Current main and D are identical, C lacks Gradio.
  Keep main's Gradio 6.32.0 and single contrib OpenCV provider. Preserve C's OCR dependencies.
- D directly against M, 17 files. The same three tracking files, README.md, README.zh-TW.md,
  docs/project/{ARCHITECTURE,MODE2_EVAL_BRIEF,ORCHESTRATION_METHOD}.md and
  docs/zh-TW/{ARCHITECTURE,DATA_POLICY,EVALUATION_PROTOCOL,MODE2_EVAL_BRIEF,
  ORCHESTRATION_METHOD,README,REPO_GUIDE,RESEARCH_ADVISOR,RESEARCH_ADVISOR_CODEX}.md.
  This is a forecast, not the conflict set after #1. Recompute then. Preserve main's three
  parallel documentation commits 89a5981, 04194f1, 0c2f2cf, D's actual app/eval contracts
  and updated bilingual links. Reconcile English first, then mirror in Traditional Chinese.
  Never take an entire side by default. No Python conflicts in these two simulations.

## Execution checklist for the lead

**Approval required** for each future mutation block below, including worktrees, staging,
commits, pushes, PR state/base changes, review requests, merges or branch deletion. Confirm
scope with the user and obey the active guard. Read-only inspection needs no approval.
Commands are PowerShell examples for the lead after approval. Use T3 PR tools for host actions
where available. The gh equivalents below specify exact arguments for a human operator.
Stop on any unexpected failure or moving head and refresh the plan. Never run integration
commands in the shared working tree. Never force-push.

### 1. Isolate the work and preserve Round 12

Read-only from shared root:

    git status --short --branch
    git rev-parse origin/main origin/part-c/dual-orch-test origin/part-d/app-shell origin/part-a/mode1
    git merge-tree --write-tree --name-only --no-messages origin/main origin/part-c/dual-orch-test
    git merge-tree --write-tree --name-only --no-messages origin/main origin/part-d/app-shell

Exit 1 with paths means conflicts. Exit >1 means inspect the error. Get Claude's stable handoff
before exporting anything. Keep the shared files untouched. **Approval required** for isolated
worktrees and patch export. Run from project root, use new unused paths:

    $root = (Get-Location).Path
    $lane = Join-Path $root 'work/tmp/C-A4-integration'
    New-Item -ItemType Directory -Path $lane -ErrorAction Stop
    $c = Join-Path $lane 'C'
    $d = Join-Path $lane 'D'
    git worktree add -b integrate/c-a4 $c origin/part-c/dual-orch-test
    git worktree add -b integrate/d-a4 $d origin/part-d/app-shell
    $patch = Join-Path $lane 'round12.patch'
    git diff --binary --output=$patch HEAD -- eval/bench_mode2_camera.py eval/bench_mode2_fps.py eval/eval_mode2_ocr.py src/findsee/app/controller.py src/findsee/mode2/live.py src/findsee/mode2/pipeline.py src/findsee/mode2/roi.py tests/app/test_controller.py tests/eval/test_bench_mode2_camera.py tests/eval/test_bench_mode2_fps.py tests/eval/test_eval_mode2_ocr.py tests/mode2/test_live.py tests/mode2/test_live_resize.py tests/mode2/test_pipeline.py tests/mode2/test_roi.py
    git apply --stat $patch
    git -C $d apply --check $patch

Inspect every patch hunk for A3 or other owners before applying. If mixed, export only reviewed
hunks manually in the isolated D tree. **Approval required** to apply and publish on D.
Copy only the Dec 3 Round 12 change log after review. Reconcile only matching tracking and
architecture hunks by hand. Leave advisor-owned files for their owners. Never copy entire
shared docs, add all, stash, reset or delete original edits. Verify the transferred diff with
Gemini's owner before any separately approved shared cleanup. Do not let A commits absorb D edits.

    git -C $d apply --index $patch
    $log = 'change_log/2026-12-03_19-30_part-cd-round12-carbon-opt-resolution.md'
    Copy-Item -LiteralPath $log -Destination (Join-Path $d $log) -ErrorAction Stop
    git -C $d add -- $log
    git -C $d add -p -- PROGRESS.md work/BACKLOG.md work/WORKBOARD.md docs/project/ARCHITECTURE.md docs/zh-TW/ARCHITECTURE.md
    git -C $d diff --cached --check
    git -C $d diff --cached --stat

Run the D tests below before committing. Keep this commit local until reconciliation.

    git -C $d commit -m "Integrate reviewed Round 12 Mode 2 optimizations"

### 2. Integrate C and merge #1

**Approval required** for merge, conflict edits, commit and push. If C moves, first reconcile
the new remote tip with its owner. A normal push will reject a non-fast-forward.

    git -C $c merge --no-ff --no-commit origin/main
    git -C $c diff --name-only --diff-filter=U
    git -C $c add -u -- PROGRESS.md work/BACKLOG.md work/WORKBOARD.md docs/project/ARCHITECTURE.md docs/project/ENVIRONMENT.md docs/project/MODE2_DEMO_GUIDE.md docs/project/ORCHESTRATION_METHOD.md requirements.txt
    git -C $c ls-files -u
    git -C $c diff --cached --check

Resolve before staging. Require empty ls-files -u. Run C suite below, then:

    git -C $c commit -m "Reconcile main documentation and requirements with Part C"
    git -C $c push origin HEAD:part-c/dual-orch-test
    $cSha = git -C $c rev-parse HEAD
    gh pr ready 1
    gh pr view 1 --json headRefOid,baseRefOid,mergeable,reviewDecision,reviews,statusCheckRollup
    gh pr merge 1 --merge --match-head-commit $cSha

**Approval required** for ready and merge separately. Pause between them for another member's
review, final SHA verification, successful tests and all required host checks. Keep C alive.
Updating C may temporarily change #2's diff. Do not merge #2 into C.

### 3. Retarget and integrate D

**Approval required** for refresh, retarget, merge, conflict edits and publication.
Verify #1 actually merged and C is an ancestor before proceeding.

    git fetch origin --prune
    git merge-base --is-ancestor $cSha origin/main
    gh pr edit 2 --base main
    git -C $d merge-tree --write-tree --name-only --no-messages HEAD origin/main
    git -C $d merge --no-ff --no-commit origin/main
    git -C $d diff --name-only --diff-filter=U

Resolve individually, use git -C $d add -- followed by each reviewed relative path, including
a change log for any new fixes. Verify staged contents and run D suite plus the demo checks.

    git -C $d ls-files -u
    git -C $d diff --cached --check
    git -C $d commit -m "Reconcile Part D with merged Part C and main"
    git -C $d push origin HEAD:part-d/app-shell
    $dSha = git -C $d rev-parse HEAD
    gh pr view 2 --json baseRefName,headRefOid,baseRefOid,mergeable,reviewDecision,reviews,statusCheckRollup
    gh pr merge 2 --merge --match-head-commit $dSha

**Approval required** for merge. #2 is already ready. Re-request member review after retarget
and final push, verify base main, expected head, CI and section 7 again. If either PR is
superseded, close unmerged only with separate explicit user approval and proven replacement.

### 4. Moving A and alternative methods

**Approval required** after #2 for refresh and any A integration. Coordinate with Claude before
touching A. Recheck its latest remote and unpublished work, then integrate in a new worktree:

    git fetch origin --prune
    git merge-base --is-ancestor $dSha origin/main
    git rev-list --left-right --count origin/main...origin/part-a/mode1
    git merge-tree --write-tree --name-only --no-messages origin/part-a/mode1 origin/main
    $a = Join-Path $lane 'A'
    git worktree add -b integrate/a-a4 $a origin/part-a/mode1
    git -C $a merge --no-ff --no-commit origin/main

Review Mode 1 app/main.py, requirements, both architecture guides and tracking carefully.
Run A tests before an approved commit/push. No A PR action requested here.
Merge commits retain C and D ancestry and do not rewrite collaborators' SHAs. Squash or GitHub
rebase of #1 can replay all C commits in #2. The same operation on #2 can replay C/D in A.
If policy mandates either, stop and obtain separate approval to restack on new branches.
For today's graph the D-only range starts after 035ad15 and A-only after 5bc1e8f.
Recompute those boundaries before replaying. Compare git range-diff oldBase..oldHead newBase..newHead
and rerun all gates. Do not rebase or force-push the shared branches.

### Test commands

Run from each isolated worktree with the project conda environment, using a fresh in-project
scratch directory each time. No new downloads, real camera or personal inputs. After each merge
repeat on the resulting main SHA in a clean worktree before moving to the next PR.

    $env:PYTHONPATH = 'src;.'
    $env:GRADIO_ANALYTICS_ENABLED = 'False'
    function Invoke-FindSeeIntegrationTests([string]$tree, [string[]]$targets) {
        Push-Location -LiteralPath $tree
        try {
            $tmp = Join-Path $lane ([guid]::NewGuid().ToString())
            $env:FINDSEE_DATA_DIR = Join-Path $tmp 'data'
            New-Item -ItemType Directory -Path $env:FINDSEE_DATA_DIR -ErrorAction Stop | Out-Null
            conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider --basetemp (Join-Path $tmp 'pytest') @targets
            if ($LASTEXITCODE -ne 0) { throw 'Stop integration and investigate failed tests' }
        } finally { Pop-Location }
    }
    Invoke-FindSeeIntegrationTests $c @('tests/mode2','tests/eval')
    Invoke-FindSeeIntegrationTests $d @('tests/app','tests/mode2','tests/eval')
    Invoke-FindSeeIntegrationTests $a @('tests/mode1','tests/app')
    Invoke-FindSeeIntegrationTests $c @('tests')
    Invoke-FindSeeIntegrationTests $d @('tests')
    Invoke-FindSeeIntegrationTests $a @('tests')

Use only the applicable pair at each stage. D demo smoke in its worktree with isolated data:
`conda run -n findsee --no-capture-output python -B -m findsee.app --port 7864`.
Check synthetic bag delivery, enhancement, Ctrl+wheel, reset, clearing and Mode 1 crop handoff.
For A repeat the synthetic desk and video checks in HANDBACK.md with verified local weights
available. Record skips, environment and SHAs. Section 7 feature and slide evidence gates remain
separate from PR acceptance.

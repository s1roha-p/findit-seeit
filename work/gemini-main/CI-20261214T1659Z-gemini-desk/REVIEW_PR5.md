# PR #5 Merge-Readiness Review — FindSee CI/CD

- **Reviewer:** Gemini MAIN (read-only CI merge-readiness review for Claude MAIN, CI/CD lead)
- **PR:** https://github.com/s1roha-p/findit-seeit/pull/5 (`ci/findsee` -> `main`, `draft: false`, `reviews: []`)
- **Reviewed SHA:** `8c9a9e7d1815e597bfbd12592240656a775ce6ed` (base `origin/main` `158c0fa98c792611a0e595f93a64680f4e02bf33`; 24 files added, +2,545 lines, zero app/eval/test files touched)
- **Hosted Evidence Inspected:** `444ba36` runs `49350485660`, `49350485645`, `49350485740`, `49350485719`; `8c9a9e7` runs `49351767801`, `49351767867`, `49351768042`, `49351768092` (cancelled by undrafting), `49352312598`, `49352312664`, `49352312593`; live Actions caches (13 entries) and artifacts (52 entries) via `gh api` (artifacts inspected in memory; zero tracked edits, zero GitHub writes)
- **Local Environment:** Windows 10 AMD64, conda env `findsee` (`conda run -n findsee --no-capture-output python`)

## Verdict: MERGE AFTER FIXES

**Summary:** Nothing in PR #5 touches application code, breaks `part-a/mode1`, risks the 2026-12-17 presentation demo, or incurs cost while the repository remains `PUBLIC` (all 24 hosted checks pass at both `444ba36` and `8c9a9e7`). However, PR #5 is **not yet merge-ready** because:
1. **Hard project gate blocker (`CLAUDE.md` §7):** PR #5 has **0 human teammate reviews** on GitHub (`reviews: []`); agent reviews do not satisfy "one other member reviewed the pull request."
2. **Small, already-reproduced operational defects worth fixing in the planned follow-up commit before landing on `main`:**
   - The Mode 2 CPU A/B rule (`quick` 10 frames + odd 3 rounds + 10% threshold) **already fired a live false-positive regression warning on identical code** in run `49352312593` (`macos-26`, `cataract +31.8%` median across rounds `+31.79% / +32.03% / +11.63%`), and `container-mode2.json` on `arm64` records `"cpu": "unknown"`, which breaks `ci/cpu.py --compare`.
   - `findsee-desktop.yml` uploads **401.25 MiB of archives per PR push** (PR #5 alone already holds **1,040.41 MiB** across 52 artifacts, contradicting `ci/README.md:26` and exceeding 2x the 500 MB private-repo free quota), while 3 mismatched `cache-dependency-path` keys created **1,724.84 MiB (13 caches)** of near-identical pip wheel caches.
   - `ready_for_review` in `checks`/`images`/`delivery` re-ran 21 jobs on unchanged SHA `8c9a9e7` and cancelled an in-flight delivery run mid-execution.

If the team is under demo-freeze time pressure, only **B1** (human teammate review) is an absolute merge-policy blocker; **B2–B4** are small (~25 lines total) and ideal to bundle into Claude MAIN's planned follow-up commit so noise, cache duplication, and 401 MiB PR uploads do not land on `main`.

---

## Ranked Findings

### Blocking (resolve before merge)

#### B1. [HIGH — Process Gate] No human teammate PR review on GitHub (`CLAUDE.md` §7)
- **Location:** PR #5 metadata (`reviews: []`); `CLAUDE.md:137-138`, `docs/project/WORK_SPLIT.md:97`.
- **Scenario:** `CLAUDE.md` §7 requires "one other member reviewed the pull request" before merging to `main`. Codex MAIN and Gemini MAIN are agents, not another human team member.
- **Fix:** Have one teammate (other than `s1roha-p`) review and approve PR #5 on GitHub before merging.

#### B2. [HIGH — Technical] Mode 2 CPU A/B already fired a live false positive on identical code (`macos-26`), and `arm64` container reports break `--compare`
- **Location:** `.github/workflows/findsee-delivery.yml:127,165`, `ci/cpu.py:41,58-79,136-137,223,237-245`, `change_log/2026-12-14_16-59_ci-findsee-pipeline.md:100`.
- **Scenario:**
  1. In hosted delivery run `49352312593` (`8c9a9e7` vs `158c0fa`, **bit-identical Mode 2 code**), `Mode 2 CPU on macos-26` emitted `##[warning]cataract: median latency change +31.8% vs baseline (median of rounds); slower than 10.0% in every round` (rounds: `+31.79%`, `+32.03%`, `+11.63%`). Across both hosted 5-OS runs (60 identical-code rounds), `macos-26` has `sd = 24.43%` (9/12 rounds `|delta| > 10%`, 5/12 `> +10%`) and `macos-26-intel` has `sd = 16.20%` (6/12 `|delta| > 10%`). Under `sd = 24%`, `all(3 > 10%)` yields a ~14.6% family-wise false-positive rate per merge across the 4 macOS preset checks while detecting only ~15% of true +12% regressions.
  2. Root causes: `quick` runs only `10` timed + `2` warmup frames (~40–190 ms active CPU per cold subprocess — shorter than one hypervisor steal burst — inside a 35–80 s job whose benchmark step is only 3–7 s!), and odd `--rounds 3` runs `(C,B), (B,C), (C,B)`, giving candidate 2 first-slot starts vs baseline's 1 (biasing the 3-round median under cold/thermal drift).
  3. In artifact `16791230920` (`container-arm64-1` from `49350485719`), `container-mode2.json` recorded `"cpu": "unknown"` because `/proc/cpuinfo` on Linux arm64 has no `model name`/`Hardware` and `platform.processor()` is empty in Debian slim. `ci/cpu.py:136` rejects `"unknown"`, so `ci/cpu.py --compare` **always fails** on arm64 container reports. Native `ubuntu-24.04-arm` reports only `"aarch64"` (ISA, not chip SKU), which fails to detect cross-SKU differences.
- **Fix:**
  - Switch `findsee-delivery.yml` A/B default to `--profile standard` (`100` frames, `10` warmup; adds only ~6–15 s to a 35–80 s job, almost zero extra billed minutes) or add an `ab` profile (`50` frames, `10` warmup), and set `--rounds 4` (balanced `CB, BC, CB, BC`).
  - Raise threshold to `15%` overall (or `20%` on macOS) and re-check empirical `sd` on `macos-26` after increasing frame count.
  - In `ci/cpu.py:cpu_name()`, fall back on Linux arm64 to `CPU implementer` + `CPU part` from `/proc/cpuinfo` (e.g. `arm64-impl-0x41-part-0xd49`) before `platform.processor()`, so both native and container arm64 emit a deterministic non-`"unknown"` hardware identifier.

#### B3. [HIGH — Cost / Storage / Cache] Desktop PRs upload 401 MiB per push (1.04 GiB already stored) and 3 mismatched pip cache keys duplicate 1.72 GiB
- **Location:** `.github/workflows/findsee-desktop.yml:61-63,79-86`, `.github/workflows/findsee-checks.yml:97-100`, `.github/workflows/findsee-delivery.yml:147-149`, `ci/README.md:26-29`.
- **Scenario:**
  1. `findsee-desktop.yml` uploads three archives on every PR push whose PR diff touches packaging scripts (including docs-only commit `8c9a9e7`!): `ubuntu-24.04` **164.81 MiB**, `windows-2025` **124.17 MiB**, `macos-26` **112.26 MiB** = **401.25 MiB/push**. PR #5 already has **52 artifacts totaling 1,040.41 MiB** (>2x GitHub's 500 MB private-repo free artifact allowance), contradicting `ci/README.md:26` ("Artifacts are small").
  2. `checks`, `delivery`, and `desktop` pass three different `cache-dependency-path` values (`requirements.txt + ci/runtime.txt + ci/tests.txt` -> `871ede55...`, `requirements.txt + ci/runtime.txt` -> `9d4c9241...`, and **reversed** `ci/runtime.txt + requirements.txt` -> `e1967be3...`). This created **13 pip caches totaling 1,724.84 MiB** for the exact same ~130–150 MiB wheel set (byte difference between `9d4c9241` and `e1967be3` is <3 KB!).
- **Fix:**
  - In `findsee-desktop.yml:79`, upload the 401 MiB prototype archive only on manual dispatch (`if: ${{ github.event_name == 'workflow_dispatch' }}`); PR runs still prove build, asset verification, `--no-launch`, and loopback HTTP without uploading 401 MiB/push (reduces PR #5 artifact total from `1,040 MiB` to `<0.5 MiB`).
  - Unify `cache-dependency-path` to the exact same ordered 3-line list (`requirements.txt`, `ci/runtime.txt`, `ci/tests.txt`) across `checks`, `delivery`, and `desktop` (cuts pip cache from **13 entries / 1.72 GiB** to **5 entries / ~0.66 GiB**, a ~62% reduction, and gives `native-cpu` and `desktop` direct primary-key hits from `checks`).
  - Update `ci/README.md:26-29` to reflect actual archive sizes (~112–165 MiB each) and accurate private-repo billing (all runners count against the $12/mo Free compute pool, with macOS at $0.062/min).

#### B4. [MEDIUM — Efficiency] `ready_for_review` re-triggers 21 jobs on unchanged SHAs and cancels in-flight delivery
- **Location:** `.github/workflows/findsee-checks.yml:15`, `.github/workflows/findsee-images.yml:13`, `.github/workflows/findsee-delivery.yml:18`.
- **Scenario:** Observed live on PR #5: marking PR #5 ready for review at `17:48:33Z` without pushing any new commit re-triggered `checks`, `images`, and `delivery` on the exact same SHA `8c9a9e7` (`49352312598`, `49352312664`, `49352312593`), cancelling the in-progress delivery run `49351768092` after 10.7 raw minutes (17 billed mins) and spending another 17.4 raw minutes (31 billed mins). `findsee-desktop.yml` already omits `ready_for_review`.
- **Fix:** Remove `ready_for_review` from `types:` in `findsee-checks.yml`, `findsee-images.yml`, and `findsee-delivery.yml` (checks already ran on `opened` / `synchronize` while draft).

---

### Follow-up (non-blocking; safe post-merge or post-demo)

#### F1. [MEDIUM — Cache Scoping] No workflow writes caches to `refs/heads/main`, so every new PR starts with a 100% cold pip cache
- **Location:** `.github/workflows/findsee-delivery.yml:16-18`, `.github/workflows/findsee-checks.yml:13-15`.
- **Scenario:** GitHub Actions scopes caches by `GITHUB_REF`. Both PR runs and `pull_request` `types: [closed]` (merged) runs execute under `refs/pull/<N>/merge`, not `refs/heads/main`. Because no workflow triggers on `push: branches: [main]`, `refs/heads/main` never receives a warm cache automatically; PR #6, #7, ... will cold-download ~130–150 MiB of wheels on all 3 OSes on their first push and duplicate caches in each PR scope.
- **Fix:** After PR #5 merges, run `FindSee delivery` once via `workflow_dispatch` on `main` to seed `refs/heads/main` (zero YAML change), or in a follow-up trigger `findsee-delivery.yml` on `push: branches: [main]` (or a lightweight cache-seed job) instead of `pull_request: [closed]` if `main` receives merges only via PRs.

#### F2. [MEDIUM — CI-PR Duplication] CI-changing PRs run `lint`, 3-OS tests, and `amd64` Docker twice per push
- **Location:** `.github/workflows/findsee-checks.yml:13-15`, `.github/workflows/findsee-images.yml:11-13`, `.github/workflows/findsee-delivery.yml:78-84,107-112,177-182`.
- **Scenario:** Any PR touching `ci/` or `findsee-*.yml` runs `findsee-checks.yml` (5 jobs) + `findsee-images.yml` (1 job) AND `findsee-delivery.yml` (which re-calls `findsee-checks.yml` for 7 jobs + `findsee-images.yml` for 2 jobs), wasting ~4.4 raw min (~10 billed min) of duplicate work on every push — even subsequent docs-only commits on the same PR.
- **Fix:** Acceptable as-is for simplicity (keeps required check names `FindSee verification` and `Demo container on amd64` stable on all PRs); if CI iteration increases, pass only the 2 delta OSes (`ubuntu-24.04-arm`, `macos-26-intel`) and `arm64` image during `mode == 'rehearsal'`.

#### F3. [MEDIUM — Docker Size & Speed] `apt-get` layer adds 473 MB (43% of the 1.10 GB image), mostly from `ffmpeg` and Mesa LLVM
- **Location:** `ci/docker/Dockerfile:22-24`.
- **Scenario:** Measured from amd64 job `151872028322` (`1,099,398,199 B` = 1.10 GB, 47 s build; arm64 `992,961,929 B` = 0.99 GB, 38 s): `apt-get install ... libgl1 ... ffmpeg` downloads 187 `.deb` packages (131 MB) unpacking to **473 MB** (407 MB on arm64) in 18.4 s — pulling `libllvm15` (23.7 MB .deb), `libflite1` speech synth (13.1 MB), `libicu72` (9.4 MB), `libcodec2` (8.2 MB), `libgl1-mesa-dri` (7.2 MB), `libz3-4` (7.2 MB), SDL2, Vulkan, Wayland, PulseAudio, and PocketSphinx. `main` has no `gr.Video` component, and `part-a/mode1:src/findsee/app/video.py` decodes uploads with `cv2.VideoCapture` (OpenCV's bundled FFmpeg), not system `ffmpeg`.
- **Fix:**
  - **Low-risk, zero Python pin change:** Drop `ffmpeg` from `Dockerfile:23` (verify only if AVI browser transcoding inside the container is needed on `part-a/mode1`). Saves **~280–310 MB** and ~10 s build time (`1.10 GB -> ~0.80 GB`).
  - **Optional trade-off (container-only pin divergence):** Installing `opencv-contrib-python-headless==4.10.0.84` in the container lets you also drop `libgl1`, `libsm6`, `libxext6`, `libxrender1` (eliminating `libgl1-mesa-dri` + `libllvm15` + `libz3-4` ~160 MB and bundled Qt5 ~25 MB), shrinking the image to **~550–620 MB**.
  - **Do NOT** blindly add `type=gha` Docker layer caching: 2 arches x ~1 GB would consume ~2 GB of the 10 GB repo cache budget; slimming the apt layer cuts build time cleanly without cache pressure.

#### F4. [MEDIUM — Desktop Packaging Speed, Size & Fragility] Slow gzip-9 archiving (49 s), 40 MB removable bloat, early port race, and `~/FindSee/data` pollution
- **Location:** `ci/package_demo.py:101-105,163-194,370-405,479-485`, `.github/workflows/findsee-desktop.yml:18-22,74`.
- **Scenario:**
  1. **Archive speed:** `shutil.make_archive(..., "gztar")` uses single-threaded Python `gzip` level 9 on compiled `.so` binaries -> `archive=48.79s` on Ubuntu (44% of the 110.93 s build!) and `27.33s` on macOS (28% of 95.98 s).
  2. **Bundle bloat (inspected `FindSeeDemo-Windows-AMD64.zip`: 291.80 MB uncomp / 123.31 MB comp, 4,144 files):** `gradio/templates/frontend/static/ffmpeg/ffmpeg-core.wasm` is **30.27 MB uncomp / 9.63 MB comp** (unused browser FFmpeg WASM), `hf_xet` is **9.74 MB uncomp / 3.78 MB comp** (dead under `HF_HUB_OFFLINE=1`), and `collect_all('gradio')` also pulls `gradio.test_data` (seen in PyInstaller logs).
  3. **TOCTOU port race:** `ci/package_demo.py:101-105` resolves `free_port()` inside `_parse_args()` **45–60 seconds before** `_run_smoke_tests()` binds it.
  4. **Home directory pollution:** `_run_smoke_tests()` does not pass `FINDSEE_DATA_DIR`, so `ci/launch_demo.py:44` writes into real `~/FindSee/data` during local/CI smoke tests instead of `probe_dir / "data"`.
  5. **Trigger & Linux library gaps:** `findsee-desktop.yml:18-22` `paths:` omits `requirements.txt`, `ci/runtime.txt`, and `src/findsee/app/viewer.js` (a Gradio bump won't trigger PR desktop verification); line 74 installs only `libgl1` (omitting `libglib2.0-0t64` unlike `checks`/`delivery`); and `render_readme()` does not note that the Linux bundle built on `ubuntu-24.04` requires glibc >= 2.39 and system `libGL.so.1`.
- **Fix:**
  - Replace `shutil.make_archive(..., "gztar")` with `tarfile.open(..., "w:gz", compresslevel=1)` (cuts Ubuntu archive from ~49 s to ~7 s, dropping Ubuntu from 3 -> 2 billed mins, with ~2–4% size delta).
  - Filter `ffmpeg-core.wasm` and `gradio/test_data` out of `a.datas` / `hiddenimports` and add `'hf_xet'`, `'pytest'`, `'tkinter'` to `excludes` in `render_spec()` (~40 MB uncomp / ~14 MB comp saved per OS).
  - Move `free_port()` from `_parse_args()` to right before `_run_smoke_tests()`, pass `env={**os.environ, "FINDSEE_DATA_DIR": str(probe_dir / "data")}` to both smoke subprocesses, add `requirements.txt` / `ci/runtime.txt` / `src/findsee/app/viewer.js` to `findsee-desktop.yml` `paths:`, and add `libglib2.0-0t64` to line 74.

#### F5. [LOW — Inference Workflow Efficiency] `findsee-inference.yml` lacks pip cache and duplicates OS-independent weights by `runner.os`
- **Location:** `.github/workflows/findsee-inference.yml:63-66,75,83-88`.
- **Scenario:** `setup-python` omits `cache: pip` (re-downloading >300 MB of `torch` CPU + `ultralytics` + runtime wheels on every manual run), `actions/cache` keys `models/` on `runner.os` even though `.pt` weights (`yolov8s-worldv2.pt` 25.9 MB, `ViT-B-32.pt` 354.0 MB, `yolov8m-worldv2.pt` 57.2 MB) are OS-independent (3x duplication across OSes, and `medium` duplicates the 354 MB CLIP file from `small`), and line 75 installs only `libgl1` without `libglib2.0-0t64`.
- **Fix:** Enable `cache: pip` keyed on `requirements.txt`, `ci/tests.txt`, `ci/torch-cpu.txt`, `ci/inference.txt`; drop `runner.os` from the `models/` cache key (`mode1-${{ inputs.model }}-${{ hashFiles('src/findsee/mode1/weights.py') }}`) with `restore-keys: mode1-small-${{ hashFiles('src/findsee/mode1/weights.py') }}` so `medium` reuses cached CLIP + small weights; add `libglib2.0-0t64` to line 75.

#### F6. [LOW — Documentation & Stale Notes] Minor doc drift in `change_log` and `Dockerfile` reproducibility note
- **Location:** `change_log/2026-12-14_16-59_ci-findsee-pipeline.md:3,78,100`, `ci/docker/Dockerfile:22`, `ci/docker/context.py:28`.
- **Scenario:** `change_log` line 100 claims "The macOS noise up to 14 % confirms that the every-round rule is needed" — now contradicted by run `49352312593` where the every-round rule false-positived on `macos-26` (`+31.8%` median). `change_log` lines 3/78 still call PR #5 a draft at `444ba36`. `Dockerfile:22` uses unpinned Debian apt versions (acceptable for a course repo, worth noting), and `context.py:28` stages only `.py`/`.js` under `src/`/`eval/` (safe today on both `main` and `part-a/mode1`, but future `.css`/`.json`/`.png` assets under `src/` would be silently omitted).
- **Fix:** Update `change_log` when pushing the follow-up commit; keep `context.py` asset extensions in mind when Part B/D add static files.

---

## Detailed Analysis by Focus Area

### 1. Efficiency, Runner Minutes, Caches, Artifacts & Zero-Cost Analysis

#### Measured Runner Minutes & Hypothetical Private-Repo Cost
All durations below are measured directly from hosted job timestamps (`444ba36`: runs `49350485660`, `49350485645`, `49350485740`, `49350485719`; `8c9a9e7`: runs `49351768042`, `49352312598`, `49352312664`, `49352312593`). GitHub rounds every job **up** to whole minutes. Private-repo estimates use GitHub's 2025/2026 standard rates (`ubuntu-24.04` $0.006/min, `ubuntu-24.04-arm` $0.005/min, `windows-2025` $0.010/min, `macos-26*` $0.062/min) against GitHub Free's **$12/month** included compute pool.

| Trigger | Jobs | Raw time (444ba36 / 8c9a9e7) | Billed ceil-min (by OS: lin / arm / win / mac) | Public repo cost | Private repo cost / run | Runs per $12/mo Free pool |
|---|---:|---:|---|---:|---:|---:|
| **Normal PR** (`checks` + `images` + `delivery` plan-skip) | 7 | 4.75m / 4.30m | **10m** (6 / 0 / 2 / 2) or **9m** (6 / 0 / 2 / 1) | **$0** | **$0.180** (or $0.118) | ~67 |
| **Merge to `main`** (`delivery`: plan + 5-OS verify + 5-OS CPU + 2 images) | 15 | 13.45m / 13.18m | **22m** (7 / 4 / 4 / 7) or **23m** (7 / 4 / 4 / 8) | **$0** | **$0.536 – $0.598** | ~20–22 |
| **CI-changing PR** (non-desktop: `checks` + `images` + full `delivery`) | 21 | 18.13m / 17.38m | **31m** (12 / 4 / 6 / 9) | **$0** | **$0.710** | ~17 |
| **Desktop-only PR delta** (`findsee-desktop.yml`, 3 OS) | 3 | 6.73m / 6.07m | **9m** (3 / 0 / 3 / 3) or **7m** (3 / 0 / 2 / 2) | **$0** | **$0.234** (or $0.162) | ~51–74 |
| **CI + Desktop PR** (like PR #5 per push) | 24 | 24.87m / 23.45m | **40m** (15 / 4 / 9 / 12) | **$0** | **$0.944** | ~13 |

- **Zero-cost verification (public repo):** `gh repo view` confirms `visibility: PUBLIC` (`isPrivate: false`). Every runner label across all 5 workflows (`ubuntu-24.04`, `ubuntu-24.04-arm`, `windows-2025`, `macos-26`, `macos-26-intel`) is a standard GitHub-hosted runner (free and unlimited on public repos). No larger runners, no GPU runners, no secrets, and `ci/publish/findsee-demo-publish.yml` sits outside `.github/workflows/`.
- **Silent cost traps if visibility ever changes to private:**
  1. **macOS accounts for 75–81% of private-repo compute cost** (`$0.062/min` vs Linux `$0.006/min`; a single merge burns 7–8 macOS mins = `$0.43–$0.50`!).
  2. **Artifact storage (500 MB Free cap):** PR #5 already accumulated **1,040.41 MiB** in 12 minutes from desktop archives alone (401.25 MiB/push, 1-day retention).
  3. **Cache storage (10 GB repo cap):** PR #5 already holds **1,724.84 MiB** (13 pip caches). Even on a public repo, unshared PR-scoped caches + 3x duplication + future `models/` caches (~437 MB/entry) could trigger premature LRU eviction if many PRs open concurrently.

#### Cache Inventory (Measured via `gh api`)
- `871ede55...` (`findsee-checks.yml`, 3 files): 5 OSes = **659.70 MiB** (149.0 + 125.0 + 120.5 + 130.1 + 135.0 MiB) — hit on subsequent PR #5 pushes.
- `9d4c9241...` (`findsee-delivery.yml`, `requirements.txt` then `ci/runtime.txt`): 5 OSes = **662.59 MiB** — missed `871ede55`, restored via prefix fallback then re-saved duplicate.
- `e1967be3...` (`findsee-desktop.yml`, `ci/runtime.txt` then `requirements.txt`): 3 OSes = **402.56 MiB** — missed both due to reversed file order, re-saved third identical copy.
- `findsee-inference.yml`: no pip cache; `models/` cache keyed on `runner.os` + `inputs.model` (untested hosted yet).

#### Artifact Inventory (Measured via `gh api`, 52 total = 1,040.41 MiB)
- `unsigned-demo-*` (1d retention): **1,039.95 MiB** (99.96% of all storage!) across 3 runs (`401.25 MiB` per full 3-OS run: Ubuntu 164.81 MiB, Windows 124.17 MiB, macOS 112.26 MiB).
- `tests-*` JUnit XML (7d retention): ~14.7–15.3 KB each (~0.35 MiB total across 24 files).
- `mode2-*` CPU A/B JSON (14d retention): ~1.7 KB each (~0.02 MiB total).
- `container-*` JSON + `image-info.txt` (14d retention): ~1.2 KB each (~0.01 MiB total).

---

### 2. CPU A/B Benchmark Design (`ci/cpu.py`) & Hosted Results

#### Observed Identical-Code Noise Across Two Full 5-OS Hosted Runs (60 Paired Rounds)
All measurements compare `444ba36` or `8c9a9e7` against `158c0fa` (**zero Mode 2 code changes**; `quick` profile = 10 timed / 2 warmup frames, 3 alternating rounds `C,B / B,C / C,B`).

| Runner | Run `49350485719` (`444ba36`) per-round % (amd \| cat) | Run `49352312593` (`8c9a9e7`) per-round % (amd \| cat) | Empirical `sd` (n=12) | Max `\|delta\|` | Rounds `> +10%` | Flagged |
|---|---|---|---:|---:|---:|---|
| `ubuntu-24.04` (EPYC 9V74 / 9V45) | `-0.34, +0.09, -0.42` \| `+0.41, +0.26, -0.53` | `+1.31, -2.59, +5.07` \| `+1.94, -1.30, +14.19` | **4.42%** | 14.19% | 1/12 | none |
| `ubuntu-24.04-arm` (`aarch64`) | `+0.96, +1.05, -0.81` \| `-0.95, +2.05, -2.50` | `-0.25, -0.59, +0.02` \| `+0.12, -0.71, +0.55` | **1.17%** | 2.50% | 0/12 | none |
| `windows-2025` (EPYC 9V45 / 7763) | `+0.62, -4.83, -9.41` \| `-0.88, -3.32, -7.54` | `-2.62, +0.81, -1.03` \| `+5.59, -0.99, -2.58` | **3.95%** | 9.41% | 0/12 | none |
| `macos-26` (Apple M1 Virtual, 3 vCPU) | `+35.19, -17.82, +4.83` \| `-32.64, -12.09, -0.69` | `-13.92, +1.56, +44.78` \| **`+31.79, +32.03, +11.63`** | **24.43%** | 44.78% | **5/12** | **`cataract` (FP!)** |
| `macos-26-intel` (i7-8700B, 4 vCPU) | `+20.25, -9.55, +14.14` \| `+25.94, -7.54, -23.61` | `+0.53, -1.58, +2.11` \| `+27.43, -14.38, -3.14` | **16.20%** | 27.43% | **4/12** | none |

- **Why the current rule is unsound:**
  - **Same-runner A/B itself IS validated:** Notice `ubuntu-24.04` ran on `EPYC 9V74` in run 1 (amd 8.4 ms), `EPYC 9V45` in run 2 (amd 6.0 ms), and `EPYC 7763` in the container (amd 11.5 ms) — a **~2x cross-VM spread** that would ruin cross-run comparisons.
  - **Window too short (`quick`):** Actual timed Mode 2 work is only **37–190 ms per preset per round** inside a 3–7 s step (while job setup takes 30–75 s). On virtualized macOS, a single host scheduling jitter shifts an entire 10-frame median by 20–45%.
  - **Odd-round asymmetry (`rounds=3`):** Candidate executes first in R0 and R2; baseline executes first only in R1. Any cold-start/thermal order bias skews 2/3 rounds and directly shifts the median `delta_percent`.
  - **Poor FPR/power tradeoff:** With `sd=24%`, `all(3 > 10%)` simultaneously has ~14.6% family-wise false alarm rate on macOS (confirmed live!) and only ~15% power to detect a real +12% slowdown (~29% for +20%).
- **Concrete recommendation:**
  1. **Profile:** Default `findsee-delivery.yml` A/B to `standard` (`100` frames, `10` warmup) or a 50-frame/10-warmup `ab` profile. At ~10 ms/frame, 100 frames × 2 presets × 8 runs (4 rounds) takes ~16 s total — adding ~12 s to a 35–80 s job (typically 0 extra billed minutes on Linux/macOS arm64!) while cutting sampling variance by ~√5–√10.
  2. **Rounds:** Change `--rounds` default from `3` to `4` (strictly even `CB, BC, CB, BC` balance).
  3. **Threshold:** Use `15%` (or keep `10%` on Linux/Windows and `20%` on macOS) with `all(4 > T)` (or `>=3/4` rounds + median `> T` once `standard` lowers macOS `sd` below ~10%, where `all(4 > 10%)` achieves <0.3% FWER and >64–91% power at +20%).

---

### 3. Docker Image (~1 GB) & Desktop Packaging (`ci/package_demo.py`)

#### Docker Image Anatomy (amd64 `1.10 GB`, 47 s; arm64 `0.99 GB`, 38 s)
- Base `python:3.11-slim-bookworm` (digest-pinned): ~130 MB uncompressed (2.4 s pull/extract).
- `apt-get` (`libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 libgomp1 ffmpeg`): **473 MB** amd64 / **407 MB** arm64 (187 packages, 18.4 s). Top `.deb` downloads: `libllvm15` (23.7 MB), `libflite1` (13.1 MB), `libicu72` (9.4 MB), `libcodec2-1.0` (8.2 MB), `libgl1-mesa-dri` (7.2 MB), `libz3-4` (7.2 MB), `libavcodec59` (5.2 MB), `libavfilter8` (3.7 MB).
- `pip install --no-cache-dir -r ci/runtime.txt`: ~490 MB uncompressed (145 MB wheels, 22.2 s): `opencv-contrib-python` 68.7 MB, `gradio` 31.4 MB, `numpy` 16.9 MB, `pandas` 12.4 MB, `pillow` 7.1 MB, `hf_xet` 4.4 MB, `pydantic_core` 2.3 MB.
- App sources (`context.py`): 35 files, 681 KB (<0.1%).
- Concrete low-risk improvements and fragilities: see **F3** and **B2** (`arm64` `cpu="unknown"`).

#### Desktop Packaging Anatomy (`ci/package_demo.py`, run `49350485740`)
- Timings:
  - `ubuntu-24.04`: `build=55.86s`, `no_launch=3.12s`, `http=3.12s`, **`archive=48.79s`**, `total=110.93s` -> **164.81 MiB** `.tar.gz`
  - `macos-26`: `build=60.55s`, `no_launch=4.48s`, `http=3.50s`, **`archive=27.33s`**, `total=95.98s` -> **112.26 MiB** `.tar.gz`
  - `windows-2025`: `build=45.26s`, `no_launch=3.77s`, `http=3.15s`, `archive=13.05s`, `total=65.27s` -> **124.17 MiB** `.zip`
- Byte-level breakdown of `FindSeeDemo-Windows-AMD64.zip` (`291.80 MB` uncomp / `123.31 MB` comp, 4,144 files):
  - `cv2`: 110.85 MB uncomp / 41.81 MB comp (`cv2.pyd` 85.65 MB, `opencv_videoio_ffmpeg4100_64.dll` 25.17 MB)
  - `gradio`: 72.60 MB uncomp / 29.35 MB comp (2,524 files — notably `ffmpeg-core.wasm` **30.27 MB / 9.63 MB**, `PlotlyPlot-*.js` 4.38 MB / 1.30 MB)
  - `numpy.libs` + `numpy`: 26.65 MB / 8.75 MB
  - `FindSeeDemo.exe` (embedded PYZ): 17.28 MB / 17.07 MB
  - `pandas`: 12.91 MB / 4.72 MB; `PIL`: 12.88 MB / 6.42 MB (`_avif.pyd` 7.52 MB / 4.13 MB)
  - `hf_xet`: **9.74 MB / 3.78 MB** (dead offline)
- Concrete low-risk improvements and fragilities: see **B3** and **F4**.

---

### 4. Merge Readiness Against `CLAUDE.md` §7 & Demo-Branch Impact

| Gate (`CLAUDE.md` §7) | Status | Evidence |
|---|---|---|
| Tests pass | **PASS** | All 24 hosted checks pass at `444ba36` and `8c9a9e7` (1,166 pytest + 15 CI unit tests on 5 OS, UI/HTTP, amd64/arm64 images, 3-OS desktop). |
| Interface in `ARCHITECTURE.md` holds | **PASS** | Zero edits to `src/`, `eval/`, `tests/`, `requirements.txt`, or `pyproject.toml`; read-only CLI invocation only. |
| `change_log/` entry exists | **PASS** | `change_log/2026-12-14_16-59_ci-findsee-pipeline.md` exists (update note for `8c9a9e7` / macOS FP in follow-up). |
| One other member reviewed PR | **FAIL (Blocking)** | `gh api pulls/5/reviews` returned `[]`; needs one human teammate approval. |
| Demo freeze (`2026-12-14`, proposed) & 2026-12-17 presentation safety | **SAFE** | Zero app/demo changes; `main` has no branch protection or rulesets (`404` / `[]`), so merging PR #5 cannot block demo merges. **Recommendation:** do not enable required-check branch protection until `part-a/mode1` passes a PR run (or after 2026-12-17). |

- **`part-a/mode1` (`faef217`) compatibility check:**
  - `change_log/2026-12-14_16-59_ci-findsee-pipeline.md` has identical Git blob SHA `5a8df185489a8fd055b1713b793e43a7e3cc7e4f` on both `origin/ci/findsee` and `origin/part-a/mode1` -> **zero merge conflict**.
  - `tests/mode1/test_ranking.py` on `part-a/mode1` already includes `pytest.importorskip("torch")` (commit `4bd7105`), and `src/findsee/mode1/*.py` has no top-level `torch`/`ultralytics`/`clip` imports -> slim CI install will pass.
  - Only non-`.py` asset in `src/`/`eval/` on `part-a/mode1` is `src/findsee/app/viewer.js` (plus READMEs) -> `ci/docker/context.py` and `ci/package_demo.py` stay compatible.
- **Open PR #3 (`part-b/voice`):** No conflicting workflow/CI files; once PR #5 lands on `main`, any new push to PR #3 will run `checks` + `images` (informational while branch protection is off).

---

## What Could Not Be Verified

1. **`findsee-inference.yml` hosted execution:** `workflow_dispatch` only runs once on the default branch (`main`), and `main` does not yet contain `src/findsee/mode1/detect.py` (Part A). Real-weight caching, CPU PyTorch + Ultralytics `--no-deps` installation across 4 hosted OSes, and `eval.mode1_ap` hosted output remain unverified on GitHub runners (verified locally on Windows by Codex).
2. **Real `pull_request` `closed` (`merged == true`) delivery run:** Only `rehearsal` mode ran on PR #5; actual post-merge `merge_commit_sha` / first-parent baseline resolution and fork-merge payloads remain unverified live (plan-job logic was simulated locally with stubbed `gh`/`jq`).
3. **Desktop builds on `macos-26-intel` and `ubuntu-24.04-arm`:** PR trigger tests only `windows-2025`, `macos-26`, and `ubuntu-24.04`; the other two manual-dispatch hosts are untested.
4. **Internal file breakdown of Linux/macOS desktop `.tar.gz` archives:** Only the Windows `.zip` (`16789661277`) central directory was inspected byte-by-byte in memory; Linux (164.81 MiB) and macOS (112.26 MiB) totals and timing breakdowns were verified from hosted API/logs.
5. **Local Docker / PyInstaller / `actionlint` execution:** Not installed locally; relied on hosted GitHub Actions logs and artifacts.
6. **PR #3 (`part-b/voice`) full test suite under slim `ci/tests.txt`:** Inspected test imports statically; did not execute PR #3's tests.

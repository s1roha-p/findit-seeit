# PROGRESS — narrative of the project

Newest entries at the end. Each entry: `## <UTC> - <title> (<Agent> MAIN, part <X>)`, one or two tagged bullets
(`(claude)`, `(codex)`, `(gemini)`), record ids, what is for the user. Keep each under about 600 bytes.

## 2026-11-20T05:30Z - Repository pack created; proposal reviewed (Claude, set-up)
- (claude) Documents, agent harness and hook guard in place (every git rule asks, R6; Gemini a MAIN agent; research
  advisor roles for Claude Mythos and Codex Astra); guard self-test 0 failures in all three launch states
  (`change_log/2026-11-20_00-00_initial-pack.md`).
- (claude) Proposal reviewed (`docs/project/PROPOSAL_REVIEW.md`); four parts proposed (`docs/project/WORK_SPLIT.md`).
  For the team: decisions D1-D8 and proposed research commissions V-1, R-1, T-1, T-2 in `work/BACKLOG.md`.

## 2026-11-22T16:38Z - Part C v1 built by two parallel orchestrators (Claude MAIN lead + Gemini MAIN, part C)
- (claude) Trial of parallel orchestrators on branch `part-c/dual-orch-test` (uncommitted): frozen contract in
  `work/claude-main/C-20261122T1606Z-claude-0984/LANES.md`; C1 wrote `enhance()`, presets, `make_custom`, `live.py`.
  182/182 tests pass, E0, conda `findsee`, Windows 10. E0 synthetic 720p CPU: cataract ~82 fps, amd ~61 fps (not a
  camera run). Method: `docs/project/ORCHESTRATION_METHOD.md` "Parallel orchestrators".
- (gemini) C2 wrote the contract tests and `eval/bench_mode2_fps.py` blind to the C1 code (two sessions, 1384 and
  1777, `gemini-4-neon` runners); they passed on first run against C1.

## 2026-11-26T05:45Z - Part C env recorded; LANES gaps closed (Gemini MAIN lead + Codex MAIN, part C)
- (gemini) Added `requirements.txt` (`numpy==2.4.6`, `opencv-python==5.1.0.95`, `pytest==9.2.0`; `pillow` absent) & laptop row in `docs/project/ENVIRONMENT.md`; 182/182 `tests/mode2` pass, E0, conda `findsee` (`change_log/2026-11-26_05-30_part-c-env-and-lanes-gaps.md`).
- (codex) Added `Unspecified (do not assert)` lists to `LANES.md` §1 & §2R using two `gpt-6.2-sol` medium runners (`work/codex-main/C-20261126T0530Z-codex-7c2d/HANDBACK.md`).

## 2026-11-29T17:12Z - Eval harness, Part C fixes, B-10 & PP-OCR E0 (Gemini + Codex, C/D)
- (gemini) Fixed Mode 2 bugs, recorded B-10 webcam E1 (1080p: 12.49/12.40/31.57 fps, 20261129T165300Z_C_mode2-live-webcam), E0-verified PP-OCR (enable_mkldnn=False, CER=0.0), pinned requirements.txt.
- (codex) Built eval/eval_mode2_ocr.py & blind tests/eval/ (128 cases); 317/317 pass in findsee (change_log/2026-11-29_15-35_part-cd-eval-harness-and-mode2-fixes.md).

## 2026-11-29T17:50Z - Mode 2 safety, 720p cap, manifest tool & zh-TW E0 OCR (Gemini + Codex, C/D)
- (gemini) Built safety/live-cap/manifest/visuals, 6 zh-TW synth cards & PNGs; E0 PP-OCR (`20261129T174212Z_C_mode2-ocr-cataract-denoisers`, `20261129T174846Z_C_mode2-ocr-amd-denoisers`: bilateral/nlm 0.000 vs median 0.318/0.668).
- (codex) Added bench `--write-record` (720p `20261129T173429Z_C_mode2-fps-synthetic`: 47.84/41.17 fps) & blind tests; 417/417 pass in `findsee`.

## 2026-11-29T18:54Z - Round 4 camera bench, CLI, legibility tool & Codex Astra T-1/T-2/T-3 (Gemini + Codex, C/D)
- (gemini) Built `bench_mode2_camera.py`, `mode2.cli`, `legibility.py`; E1 720p webcam `20261129T184841Z_C_mode2-camera-bench` (`raw 32.04`, `cataract 26.51`, `amd 23.67 fps`); `529/529` pass; triaged `A-001`–`A-006` (`A-003`–`A-006` `Decision: USER`).
- (codex) Cached `compare_denoisers` baselines (`(2+K)*N` OCR calls), synced `ARCHITECTURE.md`, wrote 111 blind tests (all passed); Codex Astra delivered `T-2`, `T-3`, `T-1` (`advisor/codex/reports/`).

## 2026-11-29T23:28Z - Round 5 A-003 reverse charts, A-005 zero-PII audits & MODE2_EVAL_BRIEF (Gemini + Codex, C/D)
- (gemini) Froze `docs/project/MODE2_EVAL_BRIEF.md` (`A-004`/`A-006`), added `compute_cer_details`, `summarize_by_session`, 4-sheet `legibility.py generate` (`A-003`) & `audit_legibility_scores` (`A-005`); `596/596` pass in `findsee`; E0 4-sheet & audit smoke pass; `A-003`–`A-006` `[DONE]` (`change_log/2026-11-29_19-00_part-cd-round5-a003-a005-audit-and-reverse-charts.md`).
- (codex) Wrote Round 5 blind tests (`test_{ocr,eval_mode2_ocr,legibility}.py`) & synced `ARCHITECTURE.md` (`change_log/2026-11-29_19-00_part-cd-round5-blind-tests-and-arch-sync.md`).

## 2026-11-30T00:05Z - Round 6 ROI handoff, diagnostics, denoiser FPS & Astra T-5/T-6/T-7 (Gemini + Codex, C/D)
- (gemini) Added `mode2.roi` (`crop_box`/`enhance_roi`), `mode2_diagnostics.py`, bench denoiser flags & `MODE2_DEMO_GUIDE.md`; E0/E1 720p timings (`20261129T234000Z`, `234201Z`, `234219Z`, `234237Z`, `234342Z`: `amd:bilateral` 30.81 fps vs `median` 32.39 vs `nlm` 1.44); E0 speckle/OCR sweeps; `740/740` pass (`change_log/2026-11-29_23-27_part-cd-round6-roi-diagnostics-and-denoiser-timing.md`).
- (codex) Added `eval_mode2_ocr.py` CLI overrides & 144 blind tests (`STAGED`); Astra delivered `T-5`–`T-7` (`A-007`–`A-009` `Decision: USER`, verified).

## 2026-11-30T16:08Z - Round 7 A-009 dev pilot & A-007 binary probe (Gemini + Codex, C/D)
- (gemini) User approved `A-009`/`A-007` (webcam offline -> `A-008` deferred). Froze `MODE2_EVAL_BRIEF.md` (`A-009` 7-row dev-pilot lookup, `A-007` probe), built `eval/{dev_pilot,binary_probe}.py`, verified E0 smokes (`evidence/{dev_pilot,binary_probe}_e0_smoke.json`); `885/885` pass (`ALL_ASCII_OK`, `change_log/2026-11-30_15-53_part-cd-round7-a009-dev-pilot-and-a007-binary-probe.md`).
- (codex) Wrote 145 blind contract tests (`tests/eval/test_{dev_pilot,binary_probe}.py`) & synced `ARCHITECTURE.md` (`STAGED`, `change_log/2026-11-30_15-53_part-cd-round7-blind-tests-and-arch-sync.md`).

## 2026-12-01T10:06Z - Round 8 Part D Gradio app shell, config, shared types & D6 (`part-d/app-shell`) (Gemini + Codex, D)
- (gemini) Committed & pushed Round 7 once (`035ad15`); pinned `gradio==6.32.0` (`D6`); built `types.py` (5 records), `config.py`, `findsee.app` (`AppController`, `DemoBackend`, Gradio UI + `"放大看"` handoff + `B-17`), `DECK_FIXES_AND_USR_DRAFT.md`, & E0 headless smokes; `1012/1012` pass (`change_log/2026-12-01_09-51_part-d-round8-app-shell-config-and-types.md`).
- (codex) Wrote 127 blind tests (`test_config_and_types.py`, `tests/app/test_{controller,main}.py`) & synced `ARCHITECTURE.md` (`change_log/2026-12-01_09-51_part-d-round8-blind-tests-and-arch-sync.md`).

## 2026-12-01T17:10Z - Round 9 Traditional Chinese entry & docs/zh-TW mirror (`part-d/app-shell`) (Gemini MAIN, D)
- (gemini) Added human-only `README.zh-TW.md`, `docs/zh-TW/{README,REPO_GUIDE}.md`, `README.md` switcher/status refresh, and complete Taiwan `zh-TW` mirrors of all 13 `docs/project/*.md` docs using two parallel `gemini-4-neon` runners (`G8-S1`, `G8-S2`; zero Codex/Claude calls; agents keep English canonical). Audited 1:1 parity, UTF-8/BOM, zero broken links, heading counts, and `zh-TW` glyphs; `1012/1012` pytest pass in `findsee` (`change_log/2026-12-01_17-00_part-d-round9-zh-tw-docs-entry.md`).

## 2026-12-01T18:45Z - Round 10 B-12/B-14 kits & advisor passes (`part-d/app-shell`) (Gemini + Codex, D)
- (gemini) Delivered `B-12` kit (`scripts/build_manifest.py`, 36 tests, `B12_COLLECTION_GUIDE.md`), committed Mythos `R-1`/`V-1` (`713ce5a`), ran `3/3` reproducers, recorded Astra `T-4`, noted `D4` Android option, triaged ledgers (`1094/1094`, `findsee`, `change_log/2026-12-01_18-15_part-d-round10-b12-b14-kits-and-advisor-passes.md`).
- (codex) Delivered `B-14` kit (`scripts/prepare_legibility_kit.py`, 46 tests, `change_log/2026-12-01_18-20_part-d-b14-legibility-proctor-kit.md`).

## 2026-12-01T19:50Z - Round 11 Mythos R-1 code fixes & user-approved policy/protocol gates (`part-d/app-shell`) (Gemini MAIN, D/C)
- (gemini) Implemented all `R-1` fixes (`A-001`–`A-018` `[DONE]`; `V-1` `A-019`–`A-026` `[OPEN]`): manifest/EXIF/consent/sidecar gates, sealed `--split test` & clean-tree E2 provenance, `nfkc_no_whitespace` + `1280` cap + `target_box`, `^R[0-9]{2}$` legibility hardening, exclusive image/manifest writers, raw-crop OCR, app source-reset & `--share`/cache guards, paired EN/`zh-TW` docs. `1145/1145` pass, `r1_a001` & `r1_a006` `FIXED`, conda `findsee` (`change_log/2026-12-01_19-15_part-d-round11-r1-fixes-and-policy-gates.md`).

## 2026-12-03T19:40Z - Round 12 Gemini Carbon optimization pass 1 & Part C/D fixes (`part-d/app-shell`) (Gemini MAIN, C/D)
- (gemini) Commissioned Carbon (`gemini-4-carbon`) `P-1`/`P-5`/`P-2`, ran 3 probes in `findsee`, and closed `A-001` (`--stage-breakdown`), `A-002` (bit-identical `C1`–`C3`/`L3-opt`: E0 720p `amd` `41.18->72.88 fps`, `cataract` `47.84->81.22 fps`), `A-004` (`dev` `evaluate_sweep`/pixel-SHA256 dedup, `E2` blocked), and `A-005` `[ACK]` (`B-03` SQLite WAL+JPEG); `A-003`/`A-006` `[OPEN]` `Decision: USER`. `1165/1165` pass (`change_log/2026-12-03_19-30_part-cd-round12-carbon-opt-resolution.md`).

## 2026-12-12T13:27Z - Mode 2 sample delivery (Codex MAIN, D)
- (codex) Fixed the Gradio cache mismatch that caused HTTP 403 on the offline bag image. Verified sample and enhancement downloads on port 7861 and 82 app tests in conda `findsee`. See `change_log/2026-12-12_13-19_part-d-sample-cache.md`.
## 2026-12-03T17:15Z - Gemini frontier RESEARCH ADVISOR role added (Claude MAIN, harness)
- (claude) Third research form of the ADVISOR role: a Gemini session on Carbon or Neon takes optimization jobs
  (complexity, code, memory, caches, I/O, storage); it measures nothing, MAIN runs its probes. Charter
  `docs/project/RESEARCH_ADVISOR_GEMINI.md`; `change_log/2026-12-03_17-02_gemini-research-advisor.md`.
- (claude) The user applied the harness patch named in that change log (guard R4), so `AGENT_ADVISOR.md` and the
  shared research skill and workflow name the role too; proposed commissions P-1 to P-5 are in `work/BACKLOG.md`.

## 2026-12-12T14:56Z - Mode 2 viewer and local Mode 1 (Codex MAIN, D/A)
- (codex) Published enhanced image zoom and pan in PR #2 above draft #1. Started one-shot Mode 1 capture, YOLO-World, SQLite lookup and handoff on `part-a/mode1`. 90 tests passed in conda findsee. CPU model returned no detections at 0.30 on the three synthetic demo scenes. Real-photo evaluation pending. See `change_log/2026-12-12_14-47_part-a-mode1.md`.

## 2026-12-12T15:15Z - Mode 1 photo indexing and scheduled capture (Codex MAIN, A/D)
- (codex) Added photo submission, recent sightings and optional fixed-camera intervals. E0 CPU web test found and fixed duplicate labels on the remote. Phone and remote queries now open distinct Mode 2 crops. W1 covers submission and timer behavior. Real photos, hardware and default cadence remain open. See `change_log/2026-12-12_15-15_part-a-mode1-web.md`.
- (codex) [Claude MAIN takeover notes](work/codex-main/A-20261212T1458Z-codex-2c76/HANDBACK.md) cover the branch stack, local edits, test evidence and next steps.

## 2026-12-12T15:45Z - Part B voice integration (Codex MAIN, B)
- (codex) Added opt-in Mandarin voice search and playback on `part-b/voice`, with local Whisper, shared item aliases, offline speech, optional local Ollama and a dev evaluation runner. Five unit tests passed in `.venv` on Windows. Network DNS blocked dependency and model provisioning. Browser, real speech and E1 are pending. See `change_log/2026-12-12_15-45_part-b-voice.md`.

## 2026-12-12T16:05Z - Mode 1 detection report and storage recovery (Claude MAIN, part A)
- (claude) Took over from Codex with Claude workers only (W2 harness, W3 and W4 blind tests). `eval/eval_mode1_detect.py` reports per-item recall/precision at IoU 0.5 (`8195c8d`); `MemoryStore.prune` now removes expired orphan JPEGs and survives locked files (`0479d6d`). 265 tests pass with local weights. E0 only: synthetic recall 0.75 (occluding remote missed); nine public web photos recall 0.50, precision 0.50, mostly remote/phone confusion (`20261212T155647Z_A_mode1-detect-web`). Own dev photos with boxes are needed for E1 (`change_log/2026-12-12_15-26_part-a-mode1-detect-report.md`).

## 2026-12-12T16:50Z - Mode 1 round A3: video upload, last-seen evaluation, box helper (Claude MAIN lead + Codex MAIN, part A)
- (claude) Short-video upload in the Mode 1 UI for member demos (`73c1504`), scripted last-seen evaluation and demo (`109f804`; oracle 8/8, model 7/8, `20261212T164346Z_A_mode1-lastseen-model-web`), box helper for dev photos (`262c5c7`), optional CLIP re-check (off by default; web 0.67/0.67, synthetic worse). 372 tests pass with local weights; E0 only (`change_log/2026-12-12_16-14_part-a-mode1-round-a3.md`).
- (codex) Loopback E2E of photo and MP4/AVI upload with Mode 2 handoff passed; 8 review findings, 7 applied (`work/codex-main/A-20261212T1527Z-codex-5cd3/HANDBACK.md`). PR merge plan for #1/#2 in `MERGE_PLAN.md` there, awaiting the user.

## 2026-12-12T17:20Z - Mode 1 round A4: photo guide for members, annotation helper fixes (Claude MAIN lead, part A)
- (claude) `docs/project/MODE1_PHOTO_GUIDE.md` (+ zh-TW) tells members what to photograph for B-01 E1 (seven items, home-camera framing, no people or personal data, sessions split 60/40 by session) and the exact box/merge/eval commands. `scripts/annotate_mode1.py` now claims a new annotation file atomically (Codex C-A3 #7) and gains `merge`; 36 annotation tests pass. `change_log/2026-12-12_16-57_part-a-mode1-round-a4.md`.
- (codex) Main app defaults to the local Mode 1 upload panel (user decision, temporary) and Mode 2 takes a short video frame (`a7e2676`, `4209355`). Codex advisor pass #1 opened A-014..A-024.

## 2026-12-13T14:50Z - Mode 1 My Items registration & S/M/L/X E0 comparison (`part-a/mode1`) (Gemini MAIN lead, part A)
- (codex+gemini) Codex implemented and Gemini hardened **My Items / 我的物品** local personal-item registration & ORB/color search (`mode1/{memory,personal,personal_ui,ui}.py`, `README*.md`); `396/396` tests pass in `findsee` (`FINDSEE_TEST_WORLD=1`). Small Fused stays web default.
- (codex+gemini) Finished S/M/L/X x 640/960/1280 + rotation/ensemble E0 comparison (`l640` best precision `.9038` `10/0`, `x640/960` best rotation `.784/.791`, `1280` hurts all sizes; no L/X deploy, `0` keys/wallet/drug_bag GT, `change_log/2026-12-13_14-50_part-a-personal-items-and-size-comparison.md`).

## 2026-12-13T16:35Z - Mode 1 CPU speed-ups and opt-in synonym prompts (Claude MAIN lead, part A)
- (claude) Took the lead from Gemini MAIN. Lossless fused pruning (CLIP crops 135 -> 84 on 48 E0 frames, same
  output), video still-frame reuse (10 s still clip 2.83 -> 0.75 s, same result) and opt-in `--mode1-prompts
  synonyms` (E0 web AP50 0.887 -> 0.904, 0 FP, but rotation mean 0.648 -> 0.614, so off). Int8 CLIP rejected
  (AP50 0.843). 1529 tests passed. `change_log/2026-12-13_16-10_part-a-mode1-cpu-speed-and-synonyms.md`.
- (claude) User decision: the web app now uses the synonym prompts with fused ranking (`--mode1-prompts single`
  restores one name per item); temporary until B-01 photos. 1532 passed.
  `change_log/2026-12-13_16-40_part-a-synonyms-app-default.md`.

## 2026-12-13T17:25Z - Web UI Traditional Chinese wording (Claude MAIN, A/D)
- (claude) Applied Gemini MAIN's zh-TW wording review (handoff section 5) with an Opus worker: no raw English
  errors in the browser, plain labels for elders (去除雜訊, 減黃補償, 把握度), zh-TW-only My Items panel, 11 new
  everyday item words. 1531 passed. `change_log/2026-12-13_16-55_part-a-webui-zh-tw-wording.md`.

## 2026-12-14T17:45Z - FindSee CI/CD on free hosted runners (Claude MAIN lead + Codex MAIN + Gemini MAIN, all parts)
- (claude) Reviewed and implemented the CI starter bundle on branch `ci/findsee` (worktree `work/tmp/ci-wt`, from
  origin/main 158c0fa; uncommitted, awaiting the user): PR checks on 3 OS (lint, CI unit tests, pytest, UI build,
  real HTTP check), native amd64 image check, delivery for merges/dispatch/CI-change rehearsals (5 OS, Mode 2 CPU
  same-runner A/B, native amd64+arm64 images), desktop PyInstaller prototype (Gemini), manual real-model CPU lane
  (Codex). GHCR publication kept disabled outside `.github/workflows/`. Simulated slim CI install: main 1166 passed;
  part-a needed one `importorskip` fix (1530 passed, 2 skipped). Codex review: 8 findings, all fixed. Docker,
  hosted runs and PyInstaller unverified locally. `change_log/2026-12-14_16-59_ci-findsee-pipeline.md`.
- (claude) Demo finding: Windows reserves TCP 7779-7878 on the lead laptop, so the app cannot bind 7860 today; the
  real-model app runs fine with `--port 8860` (118 components, 21.4 s).

## 2026-12-15T04:25Z - PR #3 Part B voice takeover and review fixes (Claude MAIN, B)
- (claude) User-assigned takeover of PR #3. Merged `part-a/mode1` and `main` into `part-b/voice` (no rebase) and
  fixed the five review findings: test split locked, duplicate audio digests refused, evaluation isolated in a
  fresh store seeded with the committed Part A fixture (location accuracy and hit/miss counts added), stale voice
  output cleared after every indexing action, vision tag checked at startup, setup docs in `ENVIRONMENT.md`.
  1552 passed, 1 skipped; live engines not exercised. `change_log/2026-12-15_04-25_part-b-pr3-review-fixes.md`.
- (claude) Hosted Windows CI found two real bugs (locale-dependent Chinese `strftime`; Part A snapshot names
  colliding within one Windows clock tick during video upload), both fixed. Codex and Gemini reviews: MERGE at
  `40fc8ca` after Gemini's PowerShell execution-policy and CP950 output fixes. Gemini docs/zh-TW review: 26 of 27
  applied (Whisper prompt rewrite deferred). 1562 passed, 1 skipped.

## 2026-12-15T10:45Z - Orchestration: role question at session start; threads message the lead (Claude MAIN, harness)
- (claude) User request: a session started with no role in its first message asks whether it is a MAIN (T3: the
  lead) and, if so, which other providers' agents are available; top-level threads now write `HANDBACK.md` and
  also `t3_thread_send` the lead. `docs/project/ORCHESTRATION_METHOD.md` (+ zh-TW), pointers in `AGENTS.md`,
  `GEMINI.md`. Docs only. `change_log/2026-12-15_10-35_orchestration-session-start-and-handback.md`.

## 2026-12-15T18:43Z - Part B local voice deployment
- (codex) `findsee.app --voice` on loopback, code 476329e. Windows 10 i7-11370H, conda findsee CPU.
  E0 B-voice-upload passed on one synthetic dev question with user-confirmed sound. Preview could not see
  a microphone. E1 `20261215T184132Z_B_voice` on 30 synthetic dev questions had 30 correct intents and
  locations, WAV-ready median 4.07 s. No human speech, playback latency, VLM or E2. 1567 passed, 1 skipped.
  See `change_log/2026-12-15_18-33_part-b-deploy.md`. Lead to review and merge.

## 2026-12-15T19:40Z - One-command setup `python start.py`; README leads with the full version (Claude MAIN, D)
- (claude) Root launcher `start.py`: current project env, else conda `findsee` (created from conda-forge), else a
  `.venv`; installs the full (or `--mode1 demo`, `--voice`) package lists of ENVIRONMENT.md after one prompt,
  fetches the pinned Whisper model for `--voice`, records `.cache/findsee-setup.json`, then launches
  `findsee.app`. 30 launcher tests; no real install run here. README pair now leads with it; voice lines updated
  to PR #6. `change_log/2026-12-15_18-35_root-launcher-start-py.md`.
## 2026-12-15T19:55Z - Mode 1: delete uploaded photos and videos on demand (Claude MAIN, part A)
- (claude) User request: new 「管理上傳的照片」 panel deletes selected or all manual captures (photos, webcam,
  video frames, demo scene) after a 「確認刪除」 tick; hidden at once, file and row removed (a locked file is
  finished by the next prune); fixed-camera captures still only expire. `MemoryStore.uploads/delete`,
  `LocalBackend.uploaded_captures/delete_uploads`. 1579 passed, 1 skipped (E0, conda findsee, Windows 10).
  `change_log/2026-12-15_18-50_part-a-delete-uploads.md`.

## 2026-12-15T20:30Z - Editable quick search; Mode 2 controls beside the preset; phone layout (Claude MAIN, D)
- (claude) User requests: 「編輯快速查詢」 edits the quick-search buttons (1-12 of the 7 targets, saved in
  data/runtime on the local backend, session-only in the demo); Mode 2: 載入示範藥袋 in its own row, preset +
  增強影像 / 辨識文字 (OCR) beside the six tuning controls, enhanced image + OCR + status in one result block
  (`scroll_to_output`); one responsive layout (min_width wrapping, `@media (max-width: 700px)` stacking);
  voice transcript label 「語音辨識結果（你說的話）」. 1595 passed, 1 skipped; demo serve check ok. Not visually
  verified. `change_log/2026-12-15_19-30_part-d-quick-list-and-mode2-layout.md`.

## 2026-12-15T19:17Z - Part B magnifier voice controls
- (codex) Private Mode 2 command listener under the preset buttons with `--voice`. Speech is limited to
  control confirmations and prompts. No OCR or medicine text is read aloud. Windows 10 i7-11370H CPU,
  conda findsee. E0 B-magnifier-upload at a2c05dc passed four synthetic dev WAVs at desktop and phone widths.
  E1 synthetic dev, same 25 cases tuned across runs, 23/25, 24/25, 25/25. Records and commits in
  `change_log/2026-12-15_18-48_part-b-magnifier-voice.md`. No human audio, physical phone or E2.
  After merging PR #10, 1685 tests passed and one gated detector test skipped. Demo and voice HTTP checks
  passed. Lead owns review and merge.

## 2026-12-15T19:40Z - Voice on by default; quick-search list; Mode 2 settings gear; upload preview (Claude MAIN, D)
- (claude) User requests. `findsee.app` turns voice on by default (local backend, loopback host, faster-whisper and
  `models/faster-whisper-small` present) and otherwise starts text-only, printing `Voice requested=auto
  effective=off (<reason>)`; `--voice` still fails when voice is unavailable, `--no-voice` turns it off. `start.py`
  installs the voice packages and Whisper model for the full version unless `--no-voice`. Mode 1 quick search is a
  「快速查詢」 list beside 查詢位置; Mode 2's six tuning controls hide behind 「⚙ 設定」 at the end of the preset row;
  「管理上傳的照片」 previews the selected uploads (up to 12). 1700 passed, 1 skipped (Windows, conda findsee).
  Not visually verified. `change_log/2026-12-15_19-36_part-d-voice-default-quick-list-gear-preview.md`.

## 2026-12-16T16:17Z - Responsive search and magnifier (Codex MAIN, part D)
- (codex) Both tabs have editable speech input, compact replay and global preferences. Camera preview, floating
  controls and optional CUDA on `part-d/elder-friendly-ui` (app f0c80b9). Windows conda findsee, 1769 tests and
  6 subtests passed. E0 `20261216T161100Z_D_voice-ui`, synthetic browser input only. Team review pending.
  See `change_log/2026-12-16_14-25_part-d-elder-friendly-ui.md`.

## 2026-12-16T17:08Z - Automatic GPU and responsive controls (Codex MAIN, part D)
- (codex) Verified RTX 3060 selection and CPU fallback, fixed first-use OCR on Windows, and checked light/dark
  themes, desktop panels, magnifier voice review, mobile help and reduced motion. Windows conda findsee,
  1780 tests + 6 subtests passed. E0 [session](work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md).
  Pushed to `part-d/elder-friendly-ui` for team review.

## 2026-12-16T17:38Z - Floating magnifier and search navigation (Codex MAIN, Part D)
- (codex) Both floating groups leave the rest of the canvas visible. Buttons match their panels.
  Added mode and result transitions, one open library section at a time, shorter phone layouts and
  a fix for closing the quick list. Tested with the T3 browser on Windows and conda findsee.
  1780 tests and 6 subtests passed. [E0 notes](work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md).

## 2026-12-16T18:05Z - Magnifier controls and feedback (Codex MAIN, Part D)
- (codex) Equal preset targets, mobile-only arrow, desktop tray, independent scrolling under the
  settings header, compact status, navy dark theme and motion fixes. The T3 browser covered
  both layouts and 42 focused tests passed. [Checks](work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md).

## 2026-12-16T18:22Z - Cached OCR and manual playback (Codex MAIN, Part D)
- (codex) Local voice mode has a manual, on-device speaker for OCR. A fully cached reader
  can initialize as the user chooses a photo. The search card follows scroll distance,
  and both modes slide under the masthead. 1789 tests and 6 subtests passed in conda findsee.
  [Sample timings and browser checks](work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md).

## 2026-12-16T18:38Z - Review corrections for PR 14 (Codex MAIN, Part D)
- (codex) Checked both reviews. Corrected tablet resizing, off-tab error visibility, search
  restoration, navigation and cancelled animations. Verified the five OCR model names.
  The final local run passed 1789 tests and 6 subtests plus Ruff E9,F63,F7,F82.
  [Reproductions and limitations](work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md).

## 2026-12-16T19:19Z - Search animation and compact controls (Codex MAIN, Part D)
- (codex) Made search rows and 「重新查詢」 resize together during scroll and manual
  actions. Shortened the phone caption to 「大」 and removed the Mode 2 status backgrounds.
  Verified phone and desktop layouts, midway reversal, a short landscape viewport and
  reduced motion. The conda suite passed 1789 tests and 6 subtests.
  [Browser checks and limitations](work/codex-main/D-20261216T1856Z-codex-8417/SESSION.md).

## 2026-12-17T02:35Z - Keyboard focus and voice controls during search motion (Codex MAIN, Part D)
- (codex) Addressed two findings from Claude's review of [PR 15](https://github.com/s1roha-p/findit-seeit/pull/15).
  Keyboard collapse now moves focus to 「重新查詢」 and transcription cannot unlock faded
  rows. Added a test exercising both scripts with synthetic events. The full suite
  passed 1790 tests and 6 subtests. [E0 checks](work/codex-main/D-20261216T1856Z-codex-8417/SESSION.md).

## 2026-12-17T04:53Z - Consistent navigation and spoken OCR (Codex MAIN, Part D)
- (codex) Both modes share the document scrollbar. Library headings and new photos
  scroll into view. Packaged Taipei Sans TC, rounded standalone actions and added
  soft blur behind image settings. New OCR reads honor autoplay and give the warning
  first. Reduced search animation writes and sped up packed RGB/BGR conversion.
  Conda passed 1794 tests and 6 subtests. [Browser and E0 checks](work/codex-main/D-20261217T0417Z-codex-e4ec/SESSION.md).
- (codex) Added desktop search, phone library and magnifier screenshots from the
  finished interface to [English](README.md) and [Traditional Chinese](README.zh-TW.md).

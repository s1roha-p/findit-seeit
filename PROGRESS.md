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

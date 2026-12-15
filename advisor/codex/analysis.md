# Advisor analysis — Codex regular pass 1 · 2026-12-12 UTC

Review target `part-a/mode1` at `4209355e5fcf3045c48b094c4515191bb330eb2a`, primarily `c9a9972..45cb37c` plus the C-A5 delta `45cb37c..4209355`. Earlier entries were research commissions and supplied no numbered HEAD marker. Read-only source and saved-record review with PowerShell and Git log/show/diff. No Python, app, tests, model, evaluation, download or device use. Environments and test outcomes below belong to MAIN.

## 1. State by part

| Part | What is supported | What is still open |
|---|---|---|
| A | Local camera/photo indexing, best frame per label for short clips, typed lookup, SQLite/JPEG retention, detection report, annotation helper and last-seen script. | Own boxed photos, consented split, D1, real camera, cadence and quality. A-014–A-019, A-022. |
| B | Shared aliases and typed fallbacks in A/D. T-4 arithmetic acknowledged by MAIN. | No voice package or voice result at the reviewed HEAD. B-04–B-07 and D2/D3/D5 are open. No evidence of Taigi recognition. |
| C | Presets, live processing and ROI handoff. Synthetic OCR and earlier camera timings. | No real B-12 photo comparison, capped GUI pair, real paper/ink counts or post-optimization camera evidence here. |
| D | Temporary local CLI default, explicit offline demo, Mode 2 video frame selection, consent and reader tools, simulation and record writer. | Human B-14 responses, spoken flow, final integration, member reviews, E2 and deck. A-020–A-024. |

Gemini Round 12 edits remain outside HEAD. C-A5 (`work/WORKBOARD.md`, session `A-20261212T1649Z-codex-cc51`) landed during review. It changed the default CLI and app video routing without changing either evaluator or adding Part A JSON records. Line numbers for app startup and architecture refer to the committed files.

## 2. Evidence table

Windows CPU, conda `findsee` as reported by MAIN. Each A record is E0, one run, one fixture group. YOLO-World uses the same weight digest in all model arms. The stored synthetic, web and script SHA-256 values matched the local fixture documents. The first two revisions are `0479d6d+dirty`, the next four `262c5c7+dirty`. See [B-01 decision note](reports/2026-12-12_pass1_B01-dev-decisions.md) for per-item findings and a paired dev plan.

| Record or MAIN evidence | Tier and sample | Reading |
|---|---|---|
| `20261212T155616Z_A_mode1-detect-synthetic` | E0 synthetic, 3 images, 4 boxes | At 0.30, 3 TP, 0 FP, 1 FN. Overlapping remote missed. |
| `20261212T155647Z_A_mode1-detect-web` | E0 web, 9 images, 12 boxes | 6 TP, 6 FP, 6 FN. No GT for keys, drug bags or wallets. |
| `20261212T164218Z_A_mode1-detect-web` | E0 same web set, CLIP | 8 TP, 4 FP, 4 FN. Two remote recoveries, two false wallet predictions. |
| `20261212T164255Z_A_mode1-detect-synthetic` | E0 same synthetic set, CLIP | 2 TP, 1 FP, 2 FN. Wrong relabel on overlap. |
| `20261212T164307Z_A_mode1-lastseen-oracle-web` | E0 web, 5 captures, 8 typed queries | 8/8 with annotation detections and fixed retention clock. |
| `20261212T164346Z_A_mode1-lastseen-model-web` | E0 same script, default detector | 7/8 including two null answers. 5/6 expected rooms. Failed glasses, repeated phone state. |
| `work/codex-main/A-20261212T1527Z-codex-5cd3/HANDBACK.md:10–39` | E0 loopback on shared A3 edits, one photo, two 10 s clips | HTTP delivery and phone crop passed. Both codecs sampled 10 frames and saved 3. Cold photo call 43.805 s. Browser playback unverified. |
| `change_log/2026-12-12_16-49_part-d-team-uploads.md:19–34` | E0 C-A5, synthetic desk and four-second clip | Local/default HTTP checks, remote changing rooms, selected frame at 2.4 s and stale-output reset passed per MAIN. The 468-test retry included unrelated Round 12 edits and excluded evaluation tests. |
| `change_log/2026-12-12_16-14_part-a-mode1-round-a3.md:44–51` | E0, one resized 720p frame, 20 timed calls per arm after 3 warm-ups | Detector median/p90 112.7/131.3 ms, with CLIP 211.8/255.5 ms. Day budgets are extrapolations. The q85 fsync probe differs from the q95 capture writer. |
| `20261129T174212Z_C_mode2-ocr-cataract-denoisers`, `20261129T174846Z_C_mode2-ocr-amd-denoisers` | E0, synthetic dev, six cards each, `1cc2da4`, simulation v1, PaddleOCR chinese_cht | Median-filter enhanced median CER 0.318/0.668, bilateral 0/0. Four AMD baselines at floor. No human endpoint. |
| `20261129T234219Z_C_mode2-camera-bench-median`, `20261129T234237Z_C_mode2-camera-bench-bilateral`, `20261129T234342Z_C_mode2-camera-bench-nlm` | E1 camera 0, `e331a76`, 1920×1080 captured, 1280×720 processed, 60 AMD frames per arm | Loop p90 34.78/41.63/733.72 ms. Excludes HighGUI. Precedes Round 12. |
| `C-20261130T1553Z-gemini-25c7/evidence/dev_pilot_e0_smoke.json` | E0, six synthetic cards, two sessions | Row 1, reconcile first. All six target flags unknown. No real pilot decision. |

**Earlier DONE checks.** A-003 verified both schedules in each Round 5 `work/gemini-main/C-20261129T1900Z-gemini-9e4b/evidence/legibility_*/answer_key.json`. All eight listed PNG digests matched. Even slots use A simulated then B enhanced, odd slots A enhanced then B simulated. Actual administrations remain unknown. A-004/A-006 are frozen plans in `docs/project/MODE2_EVAL_BRIEF.md:4–31,49`, first committed in `5434222`. A-005 reconstructs the Round 6 `ocr_ablations_e0.json:87–103` first AMD bilateral row from 1/12 vs 0/12 edits. `eval/legibility.py:795–813,1076–1088` separates missing/unreadable and validates supplied keys. A-009's approved seven rows are recorded in `035ad15`, brief lines 30–47 and the smoke above. These checks establish tools and decisions only.

## 3. Demo and integration risks

- An older correct room can be replaced by one new false positive. A3 catches cleanup errors but does not roll back earlier video database commits. A normal locked expired row is hidden and retried (`memory.py:123–141`). A locked winner from a failed import is a different case.
- `tests/mode1/test_memory_recovery.py:128–315` covers expiry, unknown names, orphan and locked file recovery. `test_video_upload.py:211–274,374–393` covers winners, earlier ties and ordinary cleanup. MAIN reports 372 passing targeted tests. The four earlier full-suite failures have no recorded passing full-suite replacement here.
- Keep the typed, staged fixture path available for a rehearsal. The first photo call includes model startup. The timer and uploads share an inference lock. One web-frame benchmark cannot size cold-start or live latency. No permission for camera collection or new media follows from these notes.
- The local graph supports merge commits in order #1 into main, retain C, retarget #2 to main, then integrate D. As of the inspected refs C `035ad15` and D `5bc1e8f` still match the plan. A moved from `ebeda8b` through `45cb37c` to `4209355`, 14 commits above D, 84 changed files. The plan’s PR state and conflict lists are historical. No live host query, fetch, merge simulation or PR action here.
- Preserve uncommitted Round 12 separately from committed C-A5. The D-only smoke command predates A’s `--mode1` option. After owner handoff and approval refresh the graph, isolate changes, review the actual final diffs and test merged trees. Empty checks are not proof of success. Another member’s review remains necessary under `CLAUDE.md:133–134`. No merge authorization inferred.

## 4. Assumptions

Session identity comes from the approved roster, never a filename alone. Every visible target needs a reviewed box or an explicit reason for exclusion. The dev/test division is by room, day and person. E0 fixture reuse is exploratory. E1 is progress evidence. Only a frozen E2 result with a baseline is eligible for slides. The proposed December 14 freeze and December 17 presentation remain unconfirmed (D8).

## 5. Untested combinations

- A real photo after browser JPEG encoding, the corresponding video frame before encoding, CLIP-assisted lookup, latest wrong-room replacement, and correct selected crop under multiple same-label detections.
- Real simultaneous camera and clip submissions, a locked file during failed import, stale caches after restart, microphone, network failure, spoken playback, demo hardware and non-Windows paths.
- Real per-zoom coverage and clinical-text redaction, OCR against reader outcomes, and both B-14 arm orders at both levels of prior exposure. With `target_box`, `eval/eval_mode2_ocr.py:566–579` checks geometry. A lone manual flag is reused across zooms.

## 6. Open hypotheses

H1 tests seven-item coverage and whether verification fixes more errors than it creates. H2 tests whether the correct newest room and crop survive clutter. H3/H4 require a speaker/session roster, paired true-transcript and ASR intent, then end-of-question to audible-start timing. H5 needs the approved bilateral/median dev pairing before the paper/ink probe. These remain questions. No B-04, B-07, real B-12, human B-14 or E2 result was present in the inspected result directory.

## 7. Document reconciliation

A-022 exact text for `docs/project/ARCHITECTURE.md:14–16,120,144`, `docs/project/DATA_POLICY.md:42–44` and their corresponding zh-TW paragraphs follows. “Timer capture requires an explicit interval. The configuration constant is 300 seconds.” “Gradio caches full uploads locally. Normal exit attempts cleanup. Interrupted sessions may leave files.” Match the notice in `src/findsee/mode1/ui.py:96–103`. See `src/findsee/mode1/__main__.py:54–66`, `src/findsee/app/main.py:724–735` and C-A3 `HANDBACK.md:46–49` (both complete videos remained after process termination). This is distinct from indexed-frame expiry. For weight-free examples use `python -m findsee.app --mode1 demo` and `python -m findsee.app --mode1 demo --no-launch` on A. Local startup constructs the store and prunes expired rows even before the headless return.

A-024 additionally covers two precise PR #2 wording fixes. In `src/findsee/app/controller.py:843` replace “on the enhanced image” with “on the raw center crop at preset.zoom” per lines 873–891. Keep the medication disclaimer. In the uncommitted `change_log/2026-12-03_19-30_part-cd-round12-carbon-opt-resolution.md:17` replace “via OpenCV channel flips (cv2.cvtColor)” with “via a contiguous NumPy copy of the ROI or channel-reversed view” per Round 12 `src/findsee/mode2/roi.py:298` and `src/findsee/app/controller.py:115,133`. Recheck the owner’s final hunks before transferring the log.

The branch's Gemini research workflow predates main's `04194f1` and `0c2f2cf`. Preserve their updates as already planned in `MERGE_PLAN.md:49–62`. The Claude ledger already covers HOOKS wording in its A-026. The C-A3 handback already flags concurrent annotation initialization. No duplicate entries for these.

## 8. Do not re-raise

No rejections or prior escalations. Keep the five verified entries in Recently Resolved for their first sync. Preserve MAIN replies verbatim. The next pass can archive with a digest before pruning. Revisit only with contrary evidence. A-021 concerns condition order after the verified reverse sheets. It does not reopen A-003.

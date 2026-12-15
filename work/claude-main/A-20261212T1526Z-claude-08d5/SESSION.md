# Session record - `A-20261212T1526Z-claude-08d5` (Claude MAIN, lead, Part A with Part D integration)

- **Task:** take over Mode 1 from Codex MAIN (`work/codex-main/A-20261212T1458Z-codex-2c76/HANDBACK.md`) on
  `part-a/mode1` and continue its next steps with workers. The user asked for Claude workers only this session
  (no Codex or Gemini usage).
- **Authorization relayed by the handback:** weight downloads, and discretion over when to commit and push. Not
  approved: real camera collection, personal data, PR merge, default capture cadence.
- **Branch / state at start:** `part-a/mode1` head `c9a9972`; uncommitted Gemini Round 12 Part C/D edits in the
  shared checkout (preserved; never staged by this session).
- **Environment:** conda `findsee`, Windows 10 19045, CPU; local weights `models/yolov8s-worldv2.pt`,
  `models/clip/ViT-B-32.pt` (digests in `change_log/2026-12-12_14-47_part-a-mode1.md`).

## Round A1 - B-01 per-item detection report

Contract `LANES.md`. Lanes: L (lead: `Detector.detect(score_threshold)`, fixtures, docs, integration, real-model
E0 run), W2 (`eval/eval_mode1_detect.py`), W3 (blind tests).

| UTC | Event |
|---|---|
| 15:26 | Startup reads; claim; LANES and briefs; W2 and W3 launched in parallel |
| 15:30 | L: `Detector.detect(image, *, score_threshold=None)` + `test_detect_score_threshold_override`; `tests/mode1` 26 passed, 1 skipped (opt-in weights) |
| 15:35 | L: `tests/fixtures/mode1/make_fixtures.py` -> `desk_overlap.png`, `empty.png`, `annotations.json` (boxes from pixel regions, not detector output); first overlap image had a faint ghost outline, fixed by erasing the whole old box |
| 15:38 | L: `ARCHITECTURE.md` EN + zh-TW Mode 1 rows (separate hunks from the Gemini Round 12 hunks) |
| 15:40 | W2 done (35/35 fake smoke). Round A2 (LANES 1R): lead changed `MemoryStore.prune` (orphan sweep, locked files no longer raise; `test_retry_failed_prune` updated deliberately); W4 launched |
| 15:42 | Dry real run, synthetic: TP 3 FP 0 FN 1; overlap probe: one `phone` box spans both objects (0.479), remote only 0.022, NMS not the cause |
| 15:45 | W3 done; 144/144 blind tests pass against W2 on first run |
| 15:50 | W4 done; 12/12 pass on first run. Integration: 265 passed (`tests/mode1`, `tests/app`, harness, recovery; `FINDSEE_TEST_WORLD=1`) |
| 15:51 | User: use only Claude runners; fetch real phone and remote photos if possible; decide commit/push timing myself |
| 15:52-16:00 | Wikimedia Commons search (generic user agent, no personal data sent); excluded 2 photos with hands and 1 ambiguous; 9 kept, hand-boxed on a grid, `tests/fixtures/mode1/web/` + `SOURCES.md` via `build_web_fixtures.py`; LANES 1S `web` split (E0 only) + one lead test (145 pass) |
| 15:53 | Commits `8195c8d` (B-01) and `0479d6d` (B-03); clean `git archive` export: 1325 passed, 4 failed (in-repo basetemp git/ignore tests, unrelated); working tree full suite: 1346 passed, same 4 failed |
| 15:56 | E0 records `20261212T155616Z_A_mode1-detect-synthetic`, `20261212T155647Z_A_mode1-detect-web` (git `0479d6d+dirty` from the preserved Gemini edits; model sha256 `9b2c17ab...` matches the 14-47 log) |

## Round A3 (LANES 3, 2026-12-12 16:14-16:50 UTC; user: do items 1-4, then video upload, then Codex lanes)

| UTC | Event |
|---|---|
| 16:14 | LANES 3.1-3.3, demo script fixture; W5 (last-seen eval) and W6 (box helper) launched |
| 16:15-16:25 | L: prompt variant (remote/phone wording) worse, dropped; CLIP re-check probe (`clip_probe.py`) -> `ClipVerifier` at p >= 0.9, off by default; budget probe (`budget_probe.py`): detect 112.7 ms, with CLIP 211.8 ms; JPEG q75/85/95 = 60/87/170 KB per 720p frame; write+fsync+record 35 ms |
| 16:24 | User: video upload for member demos -> LANES 3.4; W6 done (30 tests); W7 (blind video tests) launched; L implemented `index_video` + UI panel |
| 16:27 | User: Codex usage is back -> Codex lane C-A3 (LANES 3.5) sent to its thread; user: let Codex notify -> told it to message this thread |
| 16:28-16:35 | W5 done (54 tests, oracle demo 8/8); W7 done (19/19 against the implementation); model demo 7/8 (glasses at frame edge) |
| 16:36 | Codex C-A3: loopback E2E passed (photo, 10 s MP4 and AVI, handoff HTTP 200); 8 findings; 7 applied, #7 deferred; regression tests added |
| 16:37 | User: sync remote, check PRs, merge plan -> delegated to Codex (C-A4) at the user's request; Codex wrote `MERGE_PLAN.md` |
| 16:40-16:50 | Commits `73c1504`, `109f804`, `262c5c7`, `71eb783` (tagged subjects per the user's memory-only preference); records `20261212T164218Z`, `164255Z`, `164307Z`, `164346Z`; 372 tests pass with local weights |

## Round A4 (2026-12-12 16:57-17:20 UTC; user: "do" items 1, 2, 5 then 3 of the options list)

| UTC | Event |
|---|---|
| 16:50 | Codex ADVISOR pass launched on gpt-6.3-astra xhigh (user request); Codex MAIN lane C-A5 (main-app Mode 1 upload, Mode 2 video frame) sent, then authorized to commit/push; user decision: Mode 1 local upload is the temporary default |
| 16:56 | C-A5 pushed `45cb37c..4209355` (`a7e2676`, `4209355`), 468 tests, loopback ok |
| 16:57 | `annotate_mode1.py`: atomic `init` claim (Codex C-A3 #7) + `merge`; 4 race tests, 3 of which fail against the pre-fix function swapped in from `git show HEAD` (8 concurrent inits: 3 "won") |
| 17:05 | `MODE1_PHOTO_GUIDE.md` EN + zh-TW; 36 annotation tests pass |
| 17:10 | Codex advisor pass #1 done: A-014..A-024 (A-017 HIGH: failed video upload can stay searchable); user: Mode 1 demo scene like Mode 2's sample -> Codex lane C-A6 (may commit/push) |

| 17:20 | Codex C-A6 pushed `bc2b9ab..806be9d` (one-click demo scene); advisor A-017 fixed (`MemoryStore.record_many`, one transaction per video upload; scenario test fails on the old backend), pushed `806be9d..cb437e8` with the advisor pass |
| 17:30 | Item 3, missed glasses in `phone_08.jpg` (`glasses_probe.py`, E0, one public photo, no record): not an edge or NMS effect. YOLO-World already boxes the glasses (IoU 0.92) but as `keys` at 0.031; padding 10 % (0.051 keys), a right-half tile (0.044 keys) and input 1280 (0.115 remote, IoU 0.21) do not help; prompt "glasses" 0.106, "eyeglasses" 0.072 (both under 0.30). CLIP on the same box: reading glasses 1.000. So low-score proposals + CLIP confirmation would recover it; precision cost unknown, decide on dev photos (one change at a time). |

## Next

0. B-01 dev comparison candidate (after the baseline): "CLIP rescue" - keep boxes scoring 0.02-0.30 only when CLIP
   names an item with p >= 0.9, labelled by CLIP. From the 17:30 probe; measure recall gain and false alarms on dev.
1. Dev photos (B-01 E1): 20+ own consented photos of the seven items, boxed in the LANES 1.2 format with
   `split: dev`; first comparison: per-item prompt wording for remote vs phone (one change at a time).
2. Occlusion: the occluding remote (synthetic) and the phone behind a glass (web) were missed; check on dev photos.
3. B-03: real camera timer still needs the user's permission; A-006 cadence/quality is `Decision: USER`.

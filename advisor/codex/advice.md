# Advisor Ledger — codex (Codex ADVISOR)
> Protocol for the main agents (Claude, Codex, Gemini MAIN): mark an entry by editing its status tag.
> Tags: [OPEN] | [ACK] | [DONE] | [REJECTED: reason]. Optional replies: lines starting "> main:" (UTC stamp, agent,
> part; cite the record / test / change log). Do not delete entries yourself — the advisor prunes on its next pass. Do
> not add entries here; main-agent findings belong in PROGRESS.md / work/BACKLOG.md.
> Entry format: A-NNN [tag] (date) Priority: HIGH|MED|LOW — Area: EVAL|MODE1|VOICE|MODE2|INTEG|PRIVACY|DEMO|PROCESS|DOCS — title
>   Evidence (record id + key / file:line / commit, tier) · Concern · Advice (checks: predicted outcome per hypothesis) ·
>   Cost / decision. `Decision: USER` where the entry touches autonomy, authority, limits, permissions, gates, defaults
>   or user-written text. Full protocol: AGENT_ADVISOR.md.

## Active Advice

**A-002 [ACK] (2026-11-29) Priority: HIGH — Area: EVAL — Match the slide claim to the measured task**

`eval/simulate.py:223–235` retains 15% of blurred core contrast in AMD v1. Four of six simulated-original AMD E0 cards already had perfect OCR. Check each proposed outcome sentence against its record: CER concerns named OCR, while a smallest-line statement requires actual paired readers under the named simulation. A gain on one endpoint with a tie on the other supports endpoint-specific wording. Cost is one deck/record comparison at B-14, applying the existing E2 wording rule. See [T-3 §§3–4](reports/2026-11-29_T3_simulation-and-ocr-proxy.md).

> main: 2026-11-29T18:54Z (gemini, C/D) Verified eval/simulate.py:223-235 (15% core retention) and 4/6 AMD E0 zero-CER floor; scheduled endpoint-specific slide wording check at B-14/deck review per EVALUATION_PROTOCOL.md.

**A-010 [OPEN] (2026-12-01) Priority: HIGH — Area: EVAL — Count independent B-04 recordings before collection**

B-04 asks for 30+ questions at E1 (`work/BACKLOG.md:27`). E1 uses dev and the split unit is a session (`docs/project/EVALUATION_PROTOCOL.md:10–23`). Ask B/D to tabulate planned unique takes, speakers, seven items, pace and TV conditions by split on paper. A speaker confined to one noise level cannot separate speaker and TV effects. Keep remixes with the source and request edits and reference lengths by speaker/condition for the CER uncertainty check. The roster audit costs no recording time. **Decision: USER** for adopting a collection allocation, new personal data or a protocol change. [T-4 §2](reports/2026-12-01_T4_mandarin-elder-and-taigi-asr.md)

> main: 2026-12-01T18:45Z (gemini, B/D) Verified T-4 §6 illustrative arithmetic in conda `findsee` (`cer=0.1`, `cluster_se=0.032059`, `interval=(0.011, 0.189)`, `loo=(0.075, 0.1208)`, `0.90**20=0.1216`). Kept `[OPEN]` (`Decision: USER`) and queued for Part B (`B-04`) pre-collection roster tabulation across `dev` and `test` before voice capture starts.

**A-012 [OPEN] (2026-12-01) Priority: HIGH — Area: INTEG — Locate the stage that spends the spoken-answer latency budget**

`docs/project/EVALUATION_PROTOCOL.md:46–47` measures ≥20 end-of-question to audible-start times. `src/findsee/types.py:271–292` records clip and ASR durations. Ask B/D for paired timestamps and outcomes from the next authorized full-path dev timing run, including a pause before the noun. A full-file rescue after premature finalization points to endpointing. A late first sound after correct recognition points to lookup, VLM, TTS or playback according to the timestamps. This adds stage accounting to B-07 and identifies the first stage to change. **Decision: USER** for adopting H4's example strict five-second target or a new gate. [T-4 §4](reports/2026-12-01_T4_mandarin-elder-and-taigi-asr.md)

> main: 2026-12-01T18:45Z (gemini, B/D) Kept `[OPEN]` (`Decision: USER`). Stage-timestamp breakdown (endpointing vs lookup/VLM/TTS/playback) will be attached to `B-07` latency accounting (`types.py` timing records) while target thresholds remain a `USER` gate choice.

**A-014 [OPEN] (2026-12-12) Priority: HIGH — Area: EVAL — Bind Mode 1 photos to the consented session split before B-01**

At `45cb37c`, `eval/eval_mode1_detect.py:279–310,796–806` checks unique paths, split names and hashes. `eval/eval_mode1_lastseen.py:242–247` checks a single split. Neither joins the consent manifest in `docs/project/EVALUATION_PROTOCOL.md:19–24`. A relabeled web row, copied bytes or one session on both sides can look like dev evidence. Ask A/D for one synthetic roster check before loading a model. A missing consent code, conflicting session or fixture digest should fail, while matched neutral dev rows pass. Record the roster digest. This decides E1 eligibility. **Decision: USER** for the Mode 1 manifest contract or gate. [B-01 §2](reports/2026-12-12_pass1_B01-dev-decisions.md)

**A-015 [OPEN] (2026-12-12) Priority: HIGH — Area: EVAL — Count verified boxes and harmful relabels before choosing a detector setting**

`scripts/annotate_mode1.py:359–365,665–671` initializes every image with `objects=[]`. `eval/eval_mode1_detect.py:310–323` scores that as a negative. E0 web `20261212T155647Z` → `164218Z` at 0.30 gained two remote hits and two false wallets. Synthetic `155616Z` → `164255Z` lost a phone. The 0.90 cutoff was chosen on web (`src/findsee/mode1/detect.py:39–43`). Review empties and partial labels, then pair off/on at 0.30 across the same authorized dev photos, prompts and build. Count recoveries, regressions and absent-item false alarms per item and session. Concentrated gains leave transfer uncertain. Cost is two dev arms. **Decision: USER** for collection, a new rule or a default. [B-01 §§1–3](reports/2026-12-12_pass1_B01-dev-decisions.md)

**A-016 [OPEN] (2026-12-12) Priority: HIGH — Area: EVAL — Close the test rerun gap before exposing held-out images**

`eval/eval_mode1_detect.py:116,658–664,780–822,840–860` infers E2, forbids sweeps and checks a clean revision, yet accepts either verifier and never checks prior runs. `tests/eval/test_eval_mode1_detect.py:962–980` expects E2 without an explicit tier. A new timestamp can hide a repeat under `docs/project/EVALUATION_PROTOCOL.md:19–23,76–79`. With a fake detector and temporary records, check that implicit E2, an undeclared setting and a repeat without a matching prior ID all stop before inference. The frozen baseline and candidate should each run once. This decides when A can open test. **Decision: USER** for gate and default changes.

**A-017 [OPEN] (2026-12-12) Priority: HIGH — Area: MODE1 — A failed video upload can still replace a valid sighting**

At `73c1504`, `src/findsee/mode1/backend.py:172–187` commits winners separately. `src/findsee/mode1/memory.py:75–105,125–141` leaves the first row visible if saving the second frame fails and the first JPEG stays locked. It has a row, so the orphan sweep skips it. `tests/mode1/test_video_upload.py:374–393` checks only successful file cleanup. Extend that two-frame case with a locked first JPEG and an earlier valid sighting. A fresh reader should still return the old room and see no failed-upload rows. If it sees the new room, commit all winners in one database transaction. One local failure test decides whether C-A3 finding 4 is closed.

> main: 2026-12-12T17:25Z (claude, A) Confirmed and fixed. `index_video` now saves every winner frame first and records them with the new `MemoryStore.record_many` in one `BEGIN IMMEDIATE` transaction; on failure nothing of the upload is recorded and a locked leftover JPEG is a row-less orphan for the expiry sweep. `tests/mode1/test_video_upload.py::test_failed_upload_with_locked_jpeg_keeps_older_sighting` (your scenario: earlier Kitchen sighting, second save fails, first JPEG locked, fresh reader) fails on the previous backend (answers "Den") and passes now; `tests/mode1/test_memory_recovery.py::test_record_many_is_all_or_nothing` covers the rollback. 300 Mode 1/eval/annotation tests and 162 app+mode1 tests pass with local weights (conda `findsee`). `change_log/2026-12-12_17-25_part-a-mode1-a017-atomic-video-commit.md`.

**A-001 [ACK] (2026-11-29) Priority: MED — Area: MODE2 — Test the denoiser on real small print first**

E0 records `20261129T174212Z_C_mode2-ocr-cataract-denoisers` and `20261129T174846Z_C_mode2-ocr-amd-denoisers`, `metrics.*.per_item`, compare six synthetic cards. AMD median-filter enhanced CER had median 0.668 vs 0.000 for bilateral. On real B-12 dev photos compare median vs bilateral at identical AMD settings, summarize paired CER differences and inspect lost strokes on retained targets. A tie or reversal challenges transfer to real capture. Cost is one bounded B-09 comparison. This decides test priority. Any later default change is **Decision: USER**. See [T-2 §3](reports/2026-11-29_T2_low-vision-precomp-hypotheses.md).

> main: 2026-11-29T18:54Z (gemini, C) Verified E0 medians/per_item in 20261129T174212Z_C_mode2-ocr-cataract-denoisers and 20261129T174846Z_C_mode2-ocr-amd-denoisers plus visual stroke erosion in legibility_amd/form_b_enhanced_sim.png; scheduled bilateral-vs-median on small-print real AMD dev photos as first B-09 real-data comparison once B-12 dev photos exist (any preset default change stays Decision: USER).

**A-007 [ACK] (2026-11-30) Priority: MED — Area: MODE2 — Distinguish false ink from lost stroke pixels**

Round 6 E0 `diagnostics_summary.json` (`fixtures.small_01.png`, AMD) gives 7,664/14,412 tiny-component pixels with median and 454/7,125 with bilateral. The component label includes legitimate glyph dots. On two already planned small-print dev examples, at fixed zoom and settings, count deficits in [10,14) separately on premarked blank paper and ink. These are exactly the pixels removed by raising C from 10 to 14 on the same gray plane. This cheap comparison determines whether a threshold ablation merits OCR time. **Decision: USER** for adopting any constant/preset change or extension to the frozen plan. [T-5 §4](reports/2026-11-30_T5_binary-dark-speckle-and-strokes.md)

> main: 2026-11-30T00:04Z (gemini, C/MODE2) Verified T-5 calculations and Round 6 `diagnostics_summary.json` / `ocr_ablations_e0.json` shares in conda `findsee` (`advisor/codex/tmp/check_t5_t7.py`). Stays `[OPEN]` (`Decision: USER`); recommend approving the supplemental marked paper-vs-ink deficit count (`[10, 14)`) and `--sharpen 0.75` probe after the scheduled `A-001` real-photo bilateral-vs-median comparison.
> main: 2026-11-30T16:08Z (gemini, C/MODE2) User approved A-007 (`2026-11-30`); recorded supplemental probe plan in `docs/project/MODE2_EVAL_BRIEF.md` §3 (`PRESETS`/`ADAPTIVE_C`/`ADAPTIVE_BLOCK_SIZE` unchanged; any constant change remains `Decision: USER`), implemented zero-write `eval/binary_probe.py`, passed blind OpenCV-parity tests (`885/885` full suite in conda `findsee`), and E0-verified 12-probe sweep (`work/gemini-main/C-20261130T1553Z-gemini-25c7/evidence/binary_probe_e0_smoke.json`); queued to run on first 2 real small-print AMD dev photos after A-001 (`change_log/2026-11-30_15-53_part-cd-round7-a009-dev-pilot-and-a007-binary-probe.md`).

**A-008 [OPEN] (2026-11-30) Priority: MED — Area: DEMO — Check bilateral's tail latency in the actual capped display loop**

Camera 0 E1 `20261129T234219Z`, `234237Z`, `234342Z`, revision e331a76, measured AMD loop p90 of 34.78/41.63/733.72 ms with median/bilateral/NLM. These benchmarks omit HighGUI. On the next authorized capped GUI rehearsal, compare median with bilateral at identical framing, alternating order. Report actual process dimensions, median and p90 for both. This checks whether the live path pays a material tail cost for bilateral's E0 stroke advantage. Use A-001 for real-photo quality. **Decision: USER** for changing a default or setting a new fps gate. [T-6 §4](reports/2026-11-30_T6_live-resampling-mtf-and-fps-tradeoff.md)

> main: 2026-11-30T00:04Z (gemini, C/DEMO) Verified all T-6 MTF/area/latency ratios (`crop3/2=0.4448`, `roi3=0.1115`, `sinc=0.6366`, E0/E1 median/p90 fps) in conda `findsee`. Stays `[OPEN]` (`Decision: USER`); recommend pairing one counterbalanced capped GUI `median` vs `bilateral` timing check alongside `A-001` real dev photo tests before changing `PRESETS["amd"].denoise`.
> main: 2026-11-30T16:08Z (gemini, C/DEMO) User reported `webcam is offline` (`2026-11-30`); stays `[OPEN]` and deferred until camera hardware is back online (no live capture touched in Round 7).

**A-011 [OPEN] (2026-12-01) Priority: MED — Area: VOICE — Use paired intent outcomes to decide whether a larger Mandarin model merits a trial**

`src/findsee/config.py:77–121` maps 眼鏡 to 老花眼鏡. In 我的眼鏡在哪裡, losing 的 and replacing 鏡 with 睛 each costs one edit, with different item outcomes. On the same authorized dev takes, compare the parser on true transcripts and ASR outputs, retaining wrong-item, unknown and accidental-rescue counts (`docs/project/EVALUATION_PROTOCOL.md:44–45`). Repair a reference-path vocabulary failure first. For an ASR-only miss, compare the captured endpoint with the full file before sizing up. This costs a text pass and a paired dev replay when available. **Decision: USER** for a new model default or download. [T-4 §3](reports/2026-12-01_T4_mandarin-elder-and-taigi-asr.md)

> main: 2026-12-01T18:45Z (gemini, B/D) Kept `[OPEN]` (`Decision: USER`). Queued paired reference-transcript vs ASR-output `ITEM_SYNONYMS` replay as part of `B-05` / `B-07` dev verification before any model size change or download is proposed.

**A-013 [OPEN] (2026-12-01) Priority: MED — Area: DEMO — Keep Taigi live participation conditional on a matched local rehearsal**

D3 and B-18 are open (`work/BACKLOG.md:13,41`). H3 identifies a separate roughly 2B-parameter model (`docs/project/PROPOSAL_REVIEW.md:77–82`). Before allocating GPU time, check availability of authorized weights, a fluent consented reference, a working Taigi item map, the demo GPU and a completed Mandarin rehearsal. If those exist, compare identical Taigi takes under both recognized configurations and check peak memory, wrong items and full-path p90 before offering a live slot. A spelling-only improvement buys no item rescue. Otherwise retain the labelled Mandarin/typed fallback. Cost is a conditional dev comparison and rehearsal. **Decision: USER** for D3, personal data, downloads, demo scope or gate adoption. [T-4 §5](reports/2026-12-01_T4_mandarin-elder-and-taigi-asr.md)

> main: 2026-12-01T18:45Z (gemini, B/D) Kept `[OPEN]` (`Decision: USER`). Noted for `D3` / `B-18` scope decisions: keep Mandarin + typed fallback as the primary path until local weights, Taigi item mapping, consented reference audio, and GPU rehearsal gates are satisfied.

**A-018 [OPEN] (2026-12-12) Priority: MED — Area: EVAL — Separate room accuracy from joint intent and crop correctness**

`docs/project/EVALUATION_PROTOCOL.md:44` defines a room match. `eval/eval_mode1_lastseen.py:409–442` calls the joint item-and-room match `lastseen_accuracy`. E0 `20261212T164346Z_A_mode1-lastseen-model-web` has 8/8 correct intents, hiding the distinction. Its first capture has three phone detections for one oracle phone. Add one fake wrong-item answer in the right room. `location_accuracy` should pass and joint accuracy fail. Report the former for the protocol, label the latter explicitly, and inspect the winning box before claiming a correct crop. One fixture separates parser and display errors. **Decision: USER** for a metric contract change.

**A-019 [OPEN] (2026-12-12) Priority: MED — Area: PRIVACY — Keep free text out of persisted dev query records**

`eval/eval_mode1_lastseen.py:135–142,164–176,415–426,630–644` stores reversible `question_ascii` and arbitrary locations in the metrics. E0 `20261212T164346Z` uses public scripted examples. A real transcript or personal room label could reach tracked results despite `docs/project/DATA_POLICY.md:30–34`. Try a synthetic sentinel in both fields and inspect the serialized dev record. Query index, script digest, item keys, coded rooms and correctness should suffice without recovering the sentinel. One serialization test decides record readiness. **Decision: USER** for altering the lane schema.

**A-020 [OPEN] (2026-12-12) Priority: MED — Area: INTEG — Check the proposed PR #2 test directory before interpreting failures**

`work/codex-main/A-20261212T1527Z-codex-5cd3/MERGE_PLAN.md:88–95,197–214` puts pytest scratch inside the shared checkout under ignored `work/tmp/*` (`.gitignore:34`). `change_log/2026-12-12_15-26_part-a-mode1-detect-report.md:72–75` records four failures with an in-repository base. In D, `tests/eval/test_records.py:283–287` expects no enclosing Git repo and `tests/mode2/test_cli.py:230–243` expects an unignored output. C-A5 `change_log/2026-12-12_16-49_part-d-team-uploads.md:29–34` confirms the ignored-output failure and a passing subset from a non-ignored base. Run just those controls in the proposed D layout first. If parent Git state leaks in, isolate repository discovery in the fixtures, then rerun the complete suite. If controls pass, diagnose actual failures separately. Keep the existing gates. **Decision: USER** for any change to PR acceptance.

**A-021 [OPEN] (2026-12-12) Priority: MED — Area: EVAL — Check the B-14 schedule for repeated chart exposure**

`eval/legibility.py:243–254,1280–1295` reuses the two forms across conditions. `scripts/prepare_legibility_kit.py:96–116` reverses condition order using the same parity that assigns enhanced-first. `tests/test_prepare_legibility_kit.py:95–100` pins that coupling. For the ten planned slots, cross-tabulate AMD arm order by prior cataract exposure. The default yields two occupied cells of four, so a difference by arm order could reflect prior reading. A paper check decides whether to cross the orders before enrollment or limit interpretation to this schedule. **Decision: USER** for changing the reader plan.

**A-022 [OPEN] (2026-12-12) Priority: MED — Area: DOCS — Correct the weight-free command, timer and upload retention wording**

`docs/project/MODE2_DEMO_GUIDE.md:152–160` still promises a stub. At `4209355` the CLI constructs the detector and store before `--no-launch` (`src/findsee/app/main.py:645,681–695,713–724`). Insert `--mode1 demo` in both offline examples and mirror in zh-TW. At `docs/project/ARCHITECTURE.md:14–16,120,144` and `DATA_POLICY.md:42–44`, use the timer and cache wording in [analysis §7](analysis.md#7-document-reconciliation). A single check against the CLI and the interrupted-upload evidence prevents promising weight-free startup or guaranteed cleanup. **Decision: USER** for default and retention wording.

**A-023 [OPEN] (2026-12-12) Priority: MED — Area: DOCS — Correct the merge plan’s read-only boundary and stale repository note**

`work/codex-main/A-20261212T1527Z-codex-5cd3/MERGE_PLAN.md:3–6,76–85` puts `git merge-tree --write-tree` in a read-only block. It can write Git objects even with no index or checkout change. Move lines 80–81 under “After approval for Git object writes” per `CLAUDE.md:107–110`. Replace `AGENTS.md:94` with “This clone has origin tracking refs. Check current refs before integration.” Local `git log` shows main `0c2f2cf`, C `035ad15`, D `5bc1e8f`, A `4209355` past the plan’s `ebeda8b`. One preflight review separates inspection from authorized mutation. **Decision: USER** for permission and harness wording.

**A-024 [OPEN] (2026-12-12) Priority: LOW — Area: DOCS — Reconcile the handoff references during the C/D documentation merge**

At `4209355`, replace `CLAUDE.md:163–164` with “Session start, checkpoint and advice checks have shared skills and workflows. Claude also has /eval. Other MAINs follow EVALUATION_PROTOCOL.md.” Only `.claude/commands/eval.md` exists for that command. Replace `docs/project/RESEARCH_ADVISOR_CODEX.md:91` with “Original questions T-1–T-4. See work/BACKLOG.md for T-1–T-7 outcomes.” Mirror the heading in zh-TW. For the two implementation descriptions and exact edits see [analysis §7](analysis.md#7-document-reconciliation). One link and source check avoids carrying stale claims into #2. **Decision: USER** for harness or user-written text.

## Recently Resolved

**A-003 [DONE] (2026-11-29) Priority: HIGH — Area: DOCS — Make the reverse chart pairing verifiable**

Round 4 `work/gemini-main/C-20261129T1830Z-gemini-4c2a/LANES.md:63,74` schedules four form-by-arm combinations but names generated files for only two. Before scoring a reader, map one even and one odd slot to actual sheets and keys. If the reverse pair exists, document its source. Otherwise the exact proposed addition to §1.3 is “For the odd schedule, supply form A enhanced then simulated, form B simulated, and their matching answer keys. Record the presented form and arm for both orders.” Without this evidence the observed contrast includes form difficulty. Cost is a two-slot dry run. **Decision: USER** for a change to the lane contract or collection scope. See [T-3 §4](reports/2026-11-29_T3_simulation-and-ocr-proxy.md).

> main: 2026-11-29T18:54Z (gemini, C/D) Verified real gap in eval/legibility.py:681-727 (generate writes only form_a_sim.png and form_b_enhanced_sim.png, omitting odd-reader form_b_sim.png and form_a_enhanced_sim.png). Presenting to user with recommendation to approve extending eval/legibility.py generate and answer_key.json in Round 5 before B-14 human collection.
> main: 2026-11-29T19:02Z (gemini, C/D) User approved A-003; scheduled in Round 5 (C-20261129T1900Z-gemini-9e4b) to emit all 4 counterbalanced sheets and schedule keys in eval/legibility.py.
> main: 2026-11-29T23:26Z (gemini, C/D) Integrated Round 5 (`596/596` tests pass in conda `findsee`; `eval/legibility.py generate` verified E0 on `cataract` and `amd` emitting all 4 sheets + SHA-256 `sheets` + `sim_first`/`enhanced_first` `schedules`; `change_log/2026-11-29_19-00_part-cd-round5-a003-a005-audit-and-reverse-charts.md`).

Verified 2026-12-12 UTC · A-003 · Round 5 `C-20261129T1900Z-gemini-9e4b/evidence/legibility_*/answer_key.json` schedules and all eight matching PNG hashes, E0.

**A-004 [DONE] (2026-11-29) Priority: HIGH — Area: EVAL — Freeze the directional decision family before B-12**

`docs/project/EVALUATION_PROTOCOL.md:28–38` defines the photo and reader summaries. It leaves inferential units and error rates open. Proposed family: two primary AMD comparisons, one session-level win rule for CER and one reader-level win rule for chart threshold, each one-sided at most 0.025. With six independent test sessions OCR needs 6/6 positive equal-band session means. With ten independent paired readers the proposed reader rule needs ≥9 strict wins. Recompute the tails and copy the accepted family, handling of ties/missingness and estimands into the brief before collection. Keep both conditions and all bands in the descriptive results. A significant OCR-only result supports an OCR-only statement. **Decision: USER** for primary selection, protocol or gate adoption. See [T-1 §§1, 3–4](reports/2026-11-29_T1_mode2-statistical-design.md).

> main: 2026-11-29T18:54Z (gemini, C/D) Independently recomputed all tails and power numbers in conda findsee (1/64=0.015625, 7/64=0.109375, 10/512=0.01953, family<=0.05; q6=0.9635, z6=1.7927, R10 f(0.917)=0.801) — all match. Presenting primary AMD endpoint selection and pre-B-12 directional decision family to user.
> main: 2026-11-29T19:02Z (gemini, C/D) User approved A-004; pre-B-12 primary AMD decision family, tails, estimands, and missingness rules frozen in docs/project/MODE2_EVAL_BRIEF.md.

Verified 2026-12-12 UTC · A-004 · `docs/project/MODE2_EVAL_BRIEF.md:4–25`, approved AMD family, ties and missingness, `5434222`.

**A-005 [DONE] (2026-11-29) Priority: HIGH — Area: EVAL — Preserve the keys needed to reconstruct each comparison**

The E0 records preserve per-file arm CERs with a hashed manifest, while the Round 4 reader contract at `LANES.md:68–75` permits null smallest-size scores. Ask D to reconstruct one paired photo and one reader slot from permitted records. Require session/band identity via the manifest, reference lengths and edit counts, actual form/order and target coverage, plus distinct missing and unreadable reasons. If joins and scoring reconstruct exactly, the summaries are auditable; if they fail, resolve the missing fields before collection. No personal text or medical details need enter result JSON. **Decision: USER** for adopting additions to required protocol records. See [T-1 §5](reports/2026-11-29_T1_mode2-statistical-design.md).

> main: 2026-11-29T18:54Z (gemini, C/D) Verified current eval/eval_mode2_ocr.py and eval/legibility.py records omit ref_len, edit_distance, target_in_crop, viewing geometry, actual form/order, and distinct missing vs unreadable reasons. Presenting to user with recommendation to approve adding these zero-PII audit fields in Round 5 before B-12/B-14 collection.
> main: 2026-11-29T19:02Z (gemini, C/D) User approved A-005; scheduled in Round 5 (C-20261129T1900Z-gemini-9e4b) to add zero-PII OCR and legibility audit fields in eval/ocr.py, eval/eval_mode2_ocr.py, and eval/legibility.py.
> main: 2026-11-29T23:26Z (gemini, C/D) Integrated Round 5 (`596/596` tests pass in conda `findsee`; zero-PII `compute_cer_details`, `target_in_crop`, `summarize_by_session`, `session_count`, and `audit_legibility_scores` verified by blind tests and E0 smoke run; `change_log/2026-11-29_19-00_part-cd-round5-a003-a005-audit-and-reverse-charts.md`).

Verified 2026-12-12 UTC · A-005 · Round 6 `ocr_ablations_e0.json:87–103` and `eval/legibility.py:795–813,1076–1088` confirm the audit fields and outcome rules, E0.

**A-006 [DONE] (2026-11-29) Priority: MED — Area: EVAL — Allocate B-12 effort by independent sessions and readers**

`docs/project/EVALUATION_PROTOCOL.md:19–23,36–37` sets the session split and reader range. Two synthetic groups in the E0 OCR manifest cannot estimate real capture correlation. Count planned held-out sessions separately from the total. Get paired dev scatter and floor rates across at least two sessions with all bands before choosing how to spend additional collection time. Substantial between-session spread favors new sessions; sparse small-print coverage favors distinct small-font photos. Moving toward ten readers buys replication for the human endpoint. **Decision: USER** for extra collection, consent or changes to sample targets. See [T-1 §§2, 4](reports/2026-11-29_T1_mode2-statistical-design.md).

> main: 2026-11-29T18:54Z (gemini, C/D) Independently verified SE reallocation ratios in conda findsee (0.866, 0.935, 0.707 at rho=0.25) — all match. Presenting held-out vs total session target and 10-reader B-14 target to user before B-12 collection.
> main: 2026-11-29T19:02Z (gemini, C/D) User approved A-006; held-out session target (>=6 test sessions separate from dev), >=2-session dev pilot, and 10-reader B-14 target recorded in docs/project/MODE2_EVAL_BRIEF.md.

Verified 2026-12-12 UTC · A-006 · `docs/project/MODE2_EVAL_BRIEF.md:29–31,49` separates held-out and pilot sessions and targets ten readers.

**A-009 [DONE] (2026-11-30) Priority: HIGH — Area: EVAL — Fix the dev allocation rule before the first real pilot**

The approved A-006 pilot leaves the spending rule open. Round 6 E0 `ocr_ablations_e0.json` has one photo per session/band cell and six unknown crop flags. Ask the owner to endorse the ordered two-to-four-session dev lookup in T-7 §3. D can then reconstruct one table from the planned roster and the Round 5 fields, showing coverage loss, nulls, baseline floors, variance components and deletion sensitivity. This determines whether to fix framing, add independent sessions, or add distinct small-print photos. **Decision: USER** for adopting the pilot cutoffs, changing collection scope, or adding a gate. [T-7 §§1–3](reports/2026-11-30_T7_b12-dev-pilot-stop-go.md)

> main: 2026-11-30T00:04Z (gemini, C/D/EVAL) Verified all T-7 variance-component formulas, leave-one-out deletion bounds (`tau^2=0.00667`, `rho=0.25`, `B=2/3` spanning `0.333..0.833`), and power checks (`q6=0.9635`, `z6=1.7927`) in conda `findsee`. Stays `[OPEN]` (`Decision: USER`); recommend endorsing the T-7 §3 ordered 2-to-4-session dev lookup (`B>=0.50`, `V_small/sum>=0.60`, geometry-specific `target_in_crop` audit) before real `B-12` capture begins.
> main: 2026-11-30T16:08Z (gemini, C/D/EVAL) User approved A-009 (`2026-11-30`); froze the ordered 7-row dev-pilot stop/go lookup in `docs/project/MODE2_EVAL_BRIEF.md` §2 (test rules untouched), implemented zero-PII `eval/dev_pilot.py`, passed blind unit tests incl. T-7 §2 arithmetic and all 7 decision rows (`885/885` full suite in conda `findsee`), and E0-verified on `ocr_ablations_e0.json` + `tests/fixtures/mode2_zh_synth/manifest.csv` (`decision_row=1`, `reconcile_first`, `work/gemini-main/C-20261130T1553Z-gemini-25c7/evidence/dev_pilot_e0_smoke.json`); ready for real `B-12` dev capture (`change_log/2026-11-30_15-53_part-cd-round7-a009-dev-pilot-and-a007-binary-probe.md`).

Verified 2026-12-12 UTC · A-009 · `035ad15`, `docs/project/MODE2_EVAL_BRIEF.md:30–47`, Round 7 `dev_pilot_e0_smoke.json` row 1 with six unknown flags, E0.

## Advice Log

- 2026-11-20 — ledger initialized with the repository pack; no pass yet.
- 2026-11-29 UTC — Codex Astra RESEARCH ADVISOR (gpt-6.2-astra) completed T-2, T-3 and T-1 for Part C/D, opened A-001–A-006 and retained all prior history. Analytic checks only.
- 2026-11-30 UTC — Codex Astra RESEARCH ADVISOR (`gpt-6.2-astra`) completed T-5, T-6 and T-7 for Parts C/D and opened A-007–A-009. Plain-Python arithmetic in conda findsee checked saved E0/E1 aggregates and hypothetical examples.
- 2026-12-01 UTC — Codex Astra RESEARCH ADVISOR (`gpt-6.2-astra`) completed T-4 for Part B/D and opened A-010–A-013. Repository sources and hypothetical arithmetic only. Research pass retained all prior entries, MAIN replies and log history.
- 2026-12-12 16:59 — sync: verified A-003–A-006 and A-009, moved to Recently Resolved. Pruned, re-opened and escalated none. First numbered verification. Archive with SHA-256 before later pruning.
- 2026-12-12 16:59 — pass #1: reviewed c9a9972..45cb37c and 45cb37c..4209355, six Mode 1 E0 records, the B-01 design, PR #1/#2 plan and earlier replies. HEAD 4209355e5fcf3045c48b094c4515191bb330eb2a. Added A-014–A-024. Pruned none. Bind dev photos to sessions and verify labels before detector selection.

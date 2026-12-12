# Backlog — open items, decisions and their evidence

One row per item; refresh the status cell in place (status, tier, record ids) rather than appending. Sources:
`docs/project/PROPOSAL_REVIEW.md` (review ids H1-H5, M1-M5, L1-L3; decisions D1-D6) and `docs/project/WORK_SPLIT.md`.
Status: OPEN · DOING · DONE · DROPPED (with the reason).

## Decisions (the team decides; record the answer and the date)

| ID | Decision | Recommended default | Part | Status / answer |
|---|---|---|---|---|
| D1 | Mode 1 detector: open-vocabulary (YOLO-World / YOLOE) · fine-tuned YOLO · VLM only | open-vocabulary first, test on own photos | A | OPEN |
| D2 | VLM: cloud API · local small VLM; what is uploaded | cloud, crop-only, query-only, named on the slide | B | OPEN |
| D3 | ASR language: Mandarin (Whisper) · Taigi (Breeze-ASR-26) | Mandarin; Taigi stretch | B | OPEN |
| D4 | Demo platform and cameras | fixed USB/phone camera for Mode 1; phone photos or stream for Mode 2 (deferred mobile option: mobile-ready Gradio web UI over HTTPS [recommended] vs thin Android WebView APK vs native Android; Device hub currently disabled — members to decide later; cross-ref D6) | D | OPEN |
| D5 | TTS engine | online zh-TW neural voice + offline fallback | B | OPEN |
| D6 | UI framework | Gradio or Streamlit (mobile delivery options tracked with D4) | D | DONE - Gradio (`gradio==6.32.0`), confirmed 2026-12-01 (`requirements.txt`, `docs/project/ENVIRONMENT.md`) |
| D7 | Part owners | members choose A-D | all | OPEN |
| D8 | Final presentation date and demo freeze | 12/17 presentation, 12/14 freeze (confirm) | all | OPEN |

## Work items

| ID | Item | Review | Part | Status |
|---|---|---|---|---|
| B-01 | Test open-vocabulary detection on 20+ own photos of the target items; recall per item (E1) | H1 | A | OPEN |
| B-02 | Fallback plan if B-01 recall is poor: label ~100 photos per weak item and fine-tune, or VLM search | H1 | A | OPEN |
| B-03 | Memory store with `last_seen` and retention; snapshot cadence decided | H2, L3 | A | OPEN |
| B-04 | Record 30+ Mandarin test questions (slow speech, TV noise); ASR CER (E1) | H3 | B | OPEN |
| B-05 | Intent synonyms table and unknown-item answer | H2 | B | OPEN |
| B-06 | VLM location prompt (one call per question, zh-TW, short); privacy rule written on the slide | H2, H4 | B | OPEN |
| B-07 | Latency budget measured end to end (median, p90, stage shares) | H4 | B, D | OPEN |
| B-08 | Mode 2 pipeline in the reviewed order; `enhance(image, preset)` with `cataract` and `amd` presets | H5 | C | DOING - `enhance()`, presets, `make_custom`, `live`, `cli`, `roi`, `safety`, `MODE2_DEMO_GUIDE.md` + Round 12 Carbon `A-002` bit-identical `C1`–`C3` speedups (`720p` CPU E0: `amd` `13.72 ms`/`72.88 fps`, `cataract` `12.31 ms`/`81.22 fps`; `C5` skipped); `1165/1165` pytest pass in `findsee`; preset defaults & `A-003` (`cli.py` OCR/cap) await user sign-off / `B-12` dev photos |
| B-09 | Denoiser comparison on small characters (median / bilateral / NLM) by CER | H5 | C | DOING - `eval/eval_mode2_ocr.py`, `eval/mode2_diagnostics.py`, & `eval/binary_probe.py` (`A-007` approved `2026-11-30`); E0 PP-OCR (`20261129T174212Z`, `174846Z`, `ocr_ablations_e0.json`), speckle (`small_01` fg `median 53.18%` vs `bilateral 6.37%` vs `nlm 1.69%`), and E0 deficit probe (`binary_probe_e0_smoke.json`); `A-001`/`A-007` queued for real `B-12` dev photos |
| B-10 | Live Mode 2 on a camera stream; fps at 720p | M2 | C | DOING - `mode2/live.py` (720p cap + `L3-opt`), `bench_mode2_{fps,camera}.py` (Round 12 `A-001` `--stage-breakdown` + `A-002` `C1`–`C3` post-opt E0 720p: `amd` `72.88 fps` vs `41.18`, `cataract` `81.22 fps` vs `47.84`); E1 capped-720p webcam pre-opt (`20261129T234219Z`, `234237Z`, `234342Z`); post-opt E1 & `A-008` GUI check pending live webcam |
| B-11 | Simulation filters (cataract, AMD) with versioned parameters; OCR runner; record writer | M1 | D | DOING - `eval/{simulate,records,ocr,eval_mode2_ocr,mode2_visuals,mode2_diagnostics,binary_probe,dev_pilot}.py` (`1165/1165` pass in `findsee`); Round 11 closed `R-1` integrity gates & `nfkc_no_whitespace`/`1280` cap/`target_box`; Round 12 added `A-004` `dev`-only `evaluate_sweep()`/`--sweep-json` pixel-SHA256 dedup (E2/test blocked) & `A-001` `--stage-breakdown`; awaiting consented real E1/E2 runs (`B-12`) |
| B-12 | Data collection with consent and redaction; manifests; session split written once | M1, M5 | D | DOING - `eval/manifest.py`, `eval/dev_pilot.py`, `scripts/build_manifest.py` (`sanitize`, `init-labels`, `build`, `check-readiness`), blind `tests/test_build_manifest.py`, & `docs/{project,zh-TW}/B12_COLLECTION_GUIDE.md` ready; Round 11 closed `A-001`/`A-004`/`A-005`/`A-008` (`self`/`resident-spoken`/`mockup` codes, neutral ASCII IDs, EXIF strip & rejection, `data/private/` drug-bag sidecar, `--pinned-dev`); awaiting consented real capture |
| B-13 | App shell with both modes and the "放大看" handoff | M3 | D | DOING - `src/findsee/{types,config}.py` & `src/findsee/app/{__init__,controller,main,__main__}.py` (`gradio==6.32.0`, offline `DemoBackend` + `"放大看"` handoff + `B-17`), `1145/1145` pass in `findsee`; Round 11 closed `A-012`–`A-014` (source-reset clears stale preview/OCR, raw-crop OCR, stub-only `--share` & `data/runtime/` cache cleanup); 2026-12-12 fixed sample delivery, 82 app tests passed and both image URLs returned HTTP 200. Awaiting Part A/B wiring |
| B-14 | Legibility test (6-10 readers) | M1 | D | DOING - `eval/legibility.py`, `scripts/prepare_legibility_kit.py`, & `tests/test_prepare_legibility_kit.py` ready (`1145/1145` pass in `findsee`); Round 11 closed `A-006`/`A-016` (`^R[0-9]{2}$`, `VALID_MISSING_REASONS`, numeric `ALLOWED_DISPLAY_SETUP_KEYS`, unique `(reader_id, condition)`, `--answer-key`, write-once `generate`, `r1_a006` `FIXED`); awaiting 6-10 human readers (`R=10`) |
| B-15 | USR stakeholder and observed outcome; benefit slide rewritten | L1, L2 | D | DOING - stakeholder & measurable outcome template drafted in `docs/project/DECK_FIXES_AND_USR_DRAFT.md`; awaiting consented observation run |
| B-16 | Fix deck wording (抗躁性 → 抗噪性, 模型介紹 → 系統設計, VLM+TTS wording) | L2 | D | DOING - exact terminology, architecture & OCR-vs-human wording checklist written in `docs/project/DECK_FIXES_AND_USR_DRAFT.md`; awaiting slide deck edits |
| B-17 | Medication disclaimer in the app wherever OCR text is shown | M5 | C, D | DONE - `src/findsee/mode2/safety.py` implemented, re-exported in `findsee.mode2`, AND wired permanently into Part D Mode 2 UI banner + `AppController.enhance_mode2(..., run_ocr=True)` (`tests/app/test_controller.py`, `1012/1012` pass) |
| B-18 | Taigi questions with Breeze-ASR-26 (stretch, needs a GPU) | H3 | B | OPEN |

## Research commissions (proposed; the user commissions each pass)

| ID | Advisor | Form | Question or scope | Status |
|---|---|---|---|---|
| V-1 | Claude Mythos | Vulnerability review | The guard's R6 (git asks): can it let through a line that a non-git rule should refuse; are `.git/` confirmations clear (`RESEARCH_ADVISOR.md` section 7) | DONE (2026-12-01, claude-mythos-5-2, committed `713ce5a`; `advisor/claude/reports/2026-12-01_V1_guard-r6-vulnerability-review.md`; `A-019`–`A-026` `[OPEN]` `Decision: USER`; `17/17` payloads reproduced in `findsee`) |
| R-1 | Claude Mythos | Adversarial review | Part C's `enhance()` / presets and Part D's simulation and OCR harness, before the first E2 run | DONE (`2026-12-01`, `claude-mythos-5-2`, committed `713ce5a`; `advisor/claude/reports/2026-12-01_R1_pre-b12-adversarial-review.md`; `A-001`–`A-018` ALL `[DONE]` in Round 11, reproducers `r1_a001` & `r1_a006` verified `FIXED` exit `1`, `1145/1145` pytest pass in `findsee`) |
| T-1 | Codex Astra | Statistical design | What the test set, readers and queries can distinguish; paired decision rules; how much data to collect (`RESEARCH_ADVISOR_CODEX.md` section 7) | DONE (2026-11-29, gpt-6.2-astra; `advisor/codex/reports/2026-11-29_T1_mode2-statistical-design.md`; `A-004`–`A-006` `Decision: USER`) |
| T-2 | Codex Astra | Knowledge synthesis | Low-vision literature on pre-compensation for cataract and AMD, as hypotheses for the presets | DONE (2026-11-29, gpt-6.2-astra; `advisor/codex/reports/2026-11-29_T2_low-vision-precomp-hypotheses.md`; `A-001` `[ACK]`) |
| T-3 | Codex Astra | Derivation / critique | Simulation filters (cataract blur/contrast/yellowing/glare, AMD central scotoma) and what OCR CER can/cannot say vs human legibility (`RESEARCH_ADVISOR_CODEX.md` section 7) | DONE (2026-11-29, gpt-6.2-astra; `advisor/codex/reports/2026-11-29_T3_simulation-and-ocr-proxy.md`; `A-002` `[ACK]`, `A-003` `[DONE]`) |
| T-4 | Codex Astra | Statistical design / critique | Mandarin elder & Taigi ASR metrics, intent pairing, latency accounting, and Taigi live gating (`RESEARCH_ADVISOR_CODEX.md` section 7) | DONE (2026-12-01, gpt-6.2-astra; `advisor/codex/reports/2026-12-01_T4_mandarin-elder-and-taigi-asr.md`; `A-010`–`A-013` `[OPEN]` `Decision: USER`; §6 arithmetic verified in `findsee`) |
| T-5 | Codex Astra | Derivation | `binary_dark` adaptive threshold (`block=31`, `C=10`) + CLAHE + unsharp + denoiser interaction on background speckle confetti vs thin zh-TW strokes (`diagnostics_summary.json` / `ocr_ablations_e0.json`) | DONE (2026-11-30, gpt-6.2-astra; `advisor/codex/reports/2026-11-30_T5_binary-dark-speckle-and-strokes.md`; `A-007` `[ACK]` user-approved, `eval/binary_probe.py`) |
| T-6 | Codex Astra | Derivation | Spatial-frequency/MTF & pixel-pitch trade-off of `fit_frame_size` (`INTER_AREA`), `_crop_center`, `INTER_CUBIC`, `enhance_roi` vs v1 blur and E0/E1 denoiser FPS records | DONE (2026-11-30, gpt-6.2-astra; `advisor/codex/reports/2026-11-30_T6_live-resampling-mtf-and-fps-tradeoff.md`; `A-008` `[OPEN]` deferred, webcam offline) |
| T-7 | Codex Astra | Statistical design | 2-to-4-session real `B-12` dev pilot variance-component estimators (`tau^2`, `sigma^2`, `rho`), floor/coverage formulas & numeric stop/go allocation table (extending `T-1` / `A-006`) | DONE (2026-11-30, gpt-6.2-astra; `advisor/codex/reports/2026-11-30_T7_b12-dev-pilot-stop-go.md`; `A-009` `[DONE]` user-approved, `eval/dev_pilot.py`) |
| P-1 | Gemini Carbon | Mode 2 frame budget & code opt | Mode 2 `enhance()` & `run_live` internal stage budget (`benchmark`, `hotspot`, `equiv`), bit-identical `C1`–`C3`/`L3-opt` speedups, and `cli.py`/12 MP OCR alignment | DONE (2026-12-03, `gemini-4-carbon`; `advisor/gemini/reports/2026-12-03_P1_mode2-frame-budget-and-code-opt.md`; `A-001` & `A-002` `[DONE]`, `A-003` `[OPEN]` `Decision: USER`) |
| P-2 | Gemini Carbon | Storage layout & I/O | `B-03` `MemoryStore` storage layout (`JPEG + SQLite WAL` vs `JSONL` vs `SQLite BLOB`), two-phase pruning, JPEG `Q` & cadence budget (`< 100 MiB/cam/day`) | DONE (2026-12-03, `gemini-4-carbon`; `advisor/gemini/reports/2026-12-03_P2_mode1-memory-store-storage-io.md`; `A-005` `[ACK]`, `A-006` `[OPEN]` `Decision: USER`) |
| P-3 | Gemini frontier (Carbon / Neon) | Cache behaviour, memory efficiency | The models and engines the demo loads: load-once and lazy loading, cold against warm start, peak resident memory on the demo machine | proposed, when D2 and D4 are answered |
| P-4 | Gemini frontier (Carbon / Neon) | Budget, I/O efficiency | The Mode 1 answer path: stage shares, bytes uploaded per query, blocking calls, what can be prepared before the question | proposed, with B-07 |
| P-5 | Gemini Carbon | Eval harness complexity & caching | Profile `eval_mode2_ocr.py` (`PaddleOCR` vs `compute_cer_details`), in-process `dev` sweep dedup (`E2` cache-free), zero-PII `"timing"` | DONE (2026-12-03, `gemini-4-carbon`; `advisor/gemini/reports/2026-12-03_P5_mode2-eval-complexity-and-caching.md`; `A-004` `[DONE]`) |

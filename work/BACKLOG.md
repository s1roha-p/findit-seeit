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
| D4 | Demo platform and cameras | fixed USB/phone camera for Mode 1; phone photos or stream for Mode 2 | D | OPEN |
| D5 | TTS engine | online zh-TW neural voice + offline fallback | B | OPEN |
| D6 | UI framework | Gradio or Streamlit | D | OPEN |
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
| B-08 | Mode 2 pipeline in the reviewed order; `enhance(image, preset)` with `cataract` and `amd` presets | H5 | C | DOING - implemented on branch `part-c/dual-orch-test` (uncommitted); contract tests 182/182 pass, E0, conda `findsee`, Windows 10 (`work/claude-main/C-20261122T1606Z-claude-0984/evidence/`); preset values are drafts, untuned (needs B-09, B-11) |
| B-09 | Denoiser comparison on small characters (median / bilateral / NLM) by CER | H5 | C | DOING - `eval/eval_mode2_ocr.py` (`compare_denoisers`, now caching per-row original/simulated OCR baselines across variants for `(2+K)*N` calls) run E0 with real `paddleocr:chinese_cht` on 6 synthetic zh-TW cards (`20261129T174212Z_C_mode2-ocr-cataract-denoisers`, `20261129T174846Z_C_mode2-ocr-amd-denoisers`) + visuals (`work/gemini-main/C-20261129T1720Z-gemini-9a4e/evidence/`): cataract median CER 0.318 vs bilateral/nlm 0.000; amd median 0.668 vs bilateral/nlm 0.000; `A-001` scheduled (test bilateral vs median on small real AMD dev photos first once `B-12` dev photos exist) |
| B-10 | Live Mode 2 on a camera stream; fps at 720p | M2 | C | DOING - `mode2/live.py` (`fit_frame_size` + `cap_to_requested=True` 720p cap) + `eval/bench_mode2_fps.py` + `eval/bench_mode2_camera.py` + `findsee.mode2` CLI tested; OpenCV 4.10.0 / NumPy 2.3.5 E0 720p synthetic CPU bench `20261129T173429Z_C_mode2-fps-synthetic` (cataract 47.84 fps, amd 41.17 fps); real-camera E1 capped-720p webcam `20261129T184841Z_C_mode2-camera-bench` (`capture_size` 1920x1080 -> `process_size` 1280x720: raw 32.04 fps / 31.21 ms, cataract 26.51 fps / 37.73 ms, amd 23.67 fps / 42.25 ms, >2x uncapped 1080p `20261129T165300Z_C_mode2-live-webcam`); E2 (`300` frames) awaits frozen presets |
| B-11 | Simulation filters (cataract, AMD) with versioned parameters; OCR runner; record writer | M1 | D | DOING - `eval/simulate.py` (`v1`), `eval/records.py`, `eval/ocr.py` (PP-OCR `chinese_cht` with `enable_mkldnn=False`), and `eval/mode2_visuals.py` built and E0-verified on synthetic zh-TW cards (`529/529` tests pass in `findsee`); awaiting consented photo E1/E2 runs (`B-12`) |
| B-12 | Data collection with consent and redaction; manifests; session split written once | M1, M5 | D | DOING - `eval/manifest.py` (`assign_session_splits`, `validate_manifest`, `write_manifest`, CLI) built and tested (enforces consent, SHA-256, session-disjoint splits) + E0 fixture manifest `tests/fixtures/mode2_zh_synth/manifest.csv` (6 synthetic cards, zero personal data); awaiting consented team photo/audio collection |
| B-13 | App shell with both modes and the "放大看" handoff | M3 | D | OPEN |
| B-14 | Legibility test (6-10 readers) | M1 | D | DOING - `eval/legibility.py` built & unit-tested (55 blind tests pass in `findsee`); E0 sample charts generated in `work/gemini-main/C-20261129T1830Z-gemini-4c2a/evidence/`; `A-003` (`Decision: USER`) flags adding odd-reader reverse-paired charts (`form_b_sim.png`, `form_a_enhanced_sim.png`) and `A-005` (`Decision: USER`) audit fields before 6-10 human readers run |
| B-15 | USR stakeholder and observed outcome; benefit slide rewritten | L1, L2 | D | OPEN |
| B-16 | Fix deck wording (抗躁性 → 抗噪性, 模型介紹 → 系統設計, VLM+TTS wording) | L2 | D | OPEN |
| B-17 | Medication disclaimer in the app wherever OCR text is shown | M5 | C, D | DOING - `src/findsee/mode2/safety.py` (`MEDICATION_DISCLAIMER`, `MEDICATION_DISCLAIMER_ASCII`, `format_ocr_output`) implemented and re-exported from `findsee.mode2`, unit-tested against `DATA_POLICY.md` line 41; awaiting Part D UI app shell (`B-13`) wiring |
| B-18 | Taigi questions with Breeze-ASR-26 (stretch, needs a GPU) | H3 | B | OPEN |

## Research commissions (proposed; the user commissions each pass)

| ID | Advisor | Form | Question or scope | Status |
|---|---|---|---|---|
| V-1 | Claude Mythos | Vulnerability review | The guard's R6 (git asks): can it let through a line that a non-git rule should refuse; are `.git/` confirmations clear (`RESEARCH_ADVISOR.md` section 7) | proposed |
| R-1 | Claude Mythos | Adversarial review | Part C's `enhance()` / presets and Part D's simulation and OCR harness, before the first E2 run | proposed, after B-08 and B-11 |
| T-1 | Codex Astra | Statistical design | What the test set, readers and queries can distinguish; paired decision rules; how much data to collect (`RESEARCH_ADVISOR_CODEX.md` section 7) | DONE (2026-11-29, gpt-6.2-astra; `advisor/codex/reports/2026-11-29_T1_mode2-statistical-design.md`; `A-004`–`A-006` `Decision: USER`) |
| T-2 | Codex Astra | Knowledge synthesis | Low-vision literature on pre-compensation for cataract and AMD, as hypotheses for the presets | DONE (2026-11-29, gpt-6.2-astra; `advisor/codex/reports/2026-11-29_T2_low-vision-precomp-hypotheses.md`; `A-001` `[ACK]`) |
| T-3 | Codex Astra | Derivation / critique | Simulation filters (cataract blur/contrast/yellowing/glare, AMD central scotoma) and what OCR CER can/cannot say vs human legibility (`RESEARCH_ADVISOR_CODEX.md` section 7) | DONE (2026-11-29, gpt-6.2-astra; `advisor/codex/reports/2026-11-29_T3_simulation-and-ocr-proxy.md`; `A-002` `[ACK]`, `A-003` `Decision: USER`) |

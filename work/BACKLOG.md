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
| B-08 | Mode 2 pipeline in the reviewed order; `enhance(image, preset)` with `cataract` and `amd` presets | H5 | C | DOING - implemented (`enhance()`, `presets`, `make_custom`, `live`, `cli`, `roi` `crop_box`/`enhance_roi`, `safety`, `docs/project/MODE2_DEMO_GUIDE.md`) on branch `part-c/dual-orch-test` (uncommitted); `885/885` tests pass, E0, conda `findsee`; preset defaults remain drafts (`A-001`, `A-007`, `A-008` pending real `B-12` dev photos / webcam) |
| B-09 | Denoiser comparison on small characters (median / bilateral / NLM) by CER | H5 | C | DOING - `eval/eval_mode2_ocr.py`, `eval/mode2_diagnostics.py`, & `eval/binary_probe.py` (`A-007` approved `2026-11-30`); E0 PP-OCR (`20261129T174212Z`, `174846Z`, `ocr_ablations_e0.json`), speckle (`small_01` fg `median 53.18%` vs `bilateral 6.37%` vs `nlm 1.69%`), and E0 deficit probe (`binary_probe_e0_smoke.json`); `A-001`/`A-007` queued for real `B-12` dev photos |
| B-10 | Live Mode 2 on a camera stream; fps at 720p | M2 | C | DOING - `mode2/live.py` (720p cap) + `bench_mode2_{fps,camera}.py`; E0 720p CPU (`20261129T234000Z`, `234201Z`); E1 capped-720p webcam (`20261129T234219Z`, `234237Z`, `234342Z`: `raw ~31.4-31.9`, `amd:median 32.39`, `amd:bilateral 30.81`, `amd:nlm 1.44 fps`); `A-008` GUI p90 check deferred (webcam offline `2026-11-30`) |
| B-11 | Simulation filters (cataract, AMD) with versioned parameters; OCR runner; record writer | M1 | D | DOING - `eval/{simulate,records,ocr,mode2_visuals,mode2_diagnostics,binary_probe,dev_pilot}.py` built and E0-verified (`885/885` tests pass in `findsee`); `docs/project/MODE2_EVAL_BRIEF.md` frozen (`A-004`/`A-006`/`A-007`/`A-009`); awaiting consented photo E1/E2 runs (`B-12`) |
| B-12 | Data collection with consent and redaction; manifests; session split written once | M1, M5 | D | DOING - `eval/manifest.py` + E0 fixture manifest; `docs/project/MODE2_EVAL_BRIEF.md` freezes `S >= 6` test sessions + 2-to-4-session ordered dev pilot stop/go lookup (`A-006` & `A-009` `[DONE]`), implemented & E0-tested in `eval/dev_pilot.py` (`dev_pilot_e0_smoke.json`); awaiting consented real capture |
| B-13 | App shell with both modes and the "放大看" handoff | M3 | D | OPEN |
| B-14 | Legibility test (6-10 readers) | M1 | D | DOING - `eval/legibility.py` emits all 4 counterbalanced sheets + SHA-256 `answer_key.json` (`A-003` `[DONE]`) and `audit_legibility_scores` (`A-005` `[DONE]`, distinguishing `read`/`unreadable`/`missing`); `596/596` tests pass in `findsee`; E0 4-sheet charts & audit smoke verified (`work/gemini-main/C-20261129T1900Z-gemini-9e4b/evidence/`); awaiting 6-10 human readers (`R=10` target in `MODE2_EVAL_BRIEF.md`) |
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
| T-3 | Codex Astra | Derivation / critique | Simulation filters (cataract blur/contrast/yellowing/glare, AMD central scotoma) and what OCR CER can/cannot say vs human legibility (`RESEARCH_ADVISOR_CODEX.md` section 7) | DONE (2026-11-29, gpt-6.2-astra; `advisor/codex/reports/2026-11-29_T3_simulation-and-ocr-proxy.md`; `A-002` `[ACK]`, `A-003` `[DONE]`) |
| T-5 | Codex Astra | Derivation | `binary_dark` adaptive threshold (`block=31`, `C=10`) + CLAHE + unsharp + denoiser interaction on background speckle confetti vs thin zh-TW strokes (`diagnostics_summary.json` / `ocr_ablations_e0.json`) | DONE (2026-11-30, gpt-6.2-astra; `advisor/codex/reports/2026-11-30_T5_binary-dark-speckle-and-strokes.md`; `A-007` `[ACK]` user-approved, `eval/binary_probe.py`) |
| T-6 | Codex Astra | Derivation | Spatial-frequency/MTF & pixel-pitch trade-off of `fit_frame_size` (`INTER_AREA`), `_crop_center`, `INTER_CUBIC`, `enhance_roi` vs v1 blur and E0/E1 denoiser FPS records | DONE (2026-11-30, gpt-6.2-astra; `advisor/codex/reports/2026-11-30_T6_live-resampling-mtf-and-fps-tradeoff.md`; `A-008` `[OPEN]` deferred, webcam offline) |
| T-7 | Codex Astra | Statistical design | 2-to-4-session real `B-12` dev pilot variance-component estimators (`tau^2`, `sigma^2`, `rho`), floor/coverage formulas & numeric stop/go allocation table (extending `T-1` / `A-006`) | DONE (2026-11-30, gpt-6.2-astra; `advisor/codex/reports/2026-11-30_T7_b12-dev-pilot-stop-go.md`; `A-009` `[DONE]` user-approved, `eval/dev_pilot.py`) |
| P-1 | Gemini frontier (Carbon / Neon) | Budget, code optimization | Mode 2 per frame at 1280x720: which stages of `enhance()` and of the live loop own the frame time; what the fps benchmarks must record (`RESEARCH_ADVISOR_GEMINI.md` section 7) | proposed |
| P-2 | Gemini frontier (Carbon / Neon) | Storage complexity, I/O efficiency | Mode 1's snapshots and `MemoryStore`: bytes and files per day at the default cadence and retention; cost of `record`, `last_seen` and `prune`; the on-disk layout | proposed, before B-03 is implemented |
| P-3 | Gemini frontier (Carbon / Neon) | Cache behaviour, memory efficiency | The models and engines the demo loads: load-once and lazy loading, cold against warm start, peak resident memory on the demo machine | proposed, when D2 and D4 are answered |
| P-4 | Gemini frontier (Carbon / Neon) | Budget, I/O efficiency | The Mode 1 answer path: stage shares, bytes uploaded per query, blocking calls, what can be prepared before the question | proposed, with B-07 |
| P-5 | Gemini frontier (Carbon / Neon) | Complexity analysis, cache behaviour | The Mode 2 evaluation run: its size, the edit-distance cost, which intermediate results may be reused within a run | proposed, before the first E2 run |

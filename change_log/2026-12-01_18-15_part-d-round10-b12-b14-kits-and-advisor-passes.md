# Change Log — Part D Round 10: B-12/B-14 Collection Kits, Mythos R-1/V-1 & Astra T-4 Triage

- **Timestamp:** `2026-12-01T18:15Z` (released `2026-12-01T18:45Z`)
- **Author / Session:** Gemini MAIN (`D-20261201T1815Z-gemini-b12a`) integrating Gemini `G9-S1`/`G9-S2`, Codex MAIN `D-20261201T1820Z-codex-b14k`, Claude Mythos `R-1`/`V-1`, and Codex Astra `T-4`
- **Branch:** `part-d/app-shell`
- **Environment:** `conda` env `findsee` (CPU-only offline tests & reproducers; no real photos or human data captured)
- **Status:** STAGED (commit & push pending at end of Round 10)

## Deliverables

1. **B-12 Collection & Manifest Kit (`G9-S1` + blind `G9-S2`):**
   - `scripts/build_manifest.py` (1130 lines, pure ASCII): `discover_raw_images`, `init_label_template`, `build_manifest_from_labels`, `audit_pilot_readiness`, `main` (`init-labels`, `build`, `check-readiness`), write-once `split_v2.csv` / `output_csv` guards, mandatory `redacted_checked == "yes"` gate, cross-split duplicate SHA-256 rejection, and zero-PII stdout JSON.
   - `tests/test_build_manifest.py` (973 lines, blind-authored, pure ASCII): 36 pytest cases (`36 passed` in `conda` `findsee`).
   - `docs/project/B12_COLLECTION_GUIDE.md` (233 lines) & `docs/zh-TW/B12_COLLECTION_GUIDE.md` (241 lines, human-only banner, strict Taiwan `zh-TW`).
2. **B-14 Legibility Proctor Kit (`D-20261201T1820Z-codex-b14k`, Codex MAIN `C11`):**
   - `scripts/prepare_legibility_kit.py` (442 lines) & blind `tests/test_prepare_legibility_kit.py` (`46 passed` in `conda` `findsee`).
   - Handback and stage change log (`change_log/2026-12-01_18-20_part-d-b14-legibility-proctor-kit.md`).
3. **Advisor Passes & Reproducer Verification:**
   - **Claude Mythos `R-1` & `V-1`** committed at `713ce5a`: `advisor/claude/reports/2026-12-01_R1_pre-b12-adversarial-review.md`, `advisor/claude/reports/2026-12-01_V1_guard-r6-vulnerability-review.md`, `A-001`–`A-026`. Lead executed all 3 git-ignored reproducers in `advisor/claude/tmp/`: `r1_a001_manifest_bypass.py` (`5/5 REPRODUCED`), `r1_a006_legibility_reader_fields.py` (`4/4 REPRODUCED`), and `v1_guard_payloads.py` (`17/17 AS PREDICTED`). Marked `[ACK]` on `A-001`, `A-006` (code fix), `A-011`, `A-012`, `A-015`, `A-016`, `A-017` (non-harness items); kept all `Decision: USER` entries `[OPEN]`.
   - **Codex Astra `T-4`**: `advisor/codex/reports/2026-12-01_T4_mandarin-elder-and-taigi-asr.md` (`A-010`–`A-013`). Verified §6 illustrative arithmetic in `conda` `findsee` (`cer=0.1`, `cluster_se=0.032059`, `interval=(0.011, 0.189)`, `loo=(0.075, 0.1208)`, `0.90**20=0.1216`).
4. **Coordination, Backlog (`D4` Android Note) & Documentation Sync:**
   - Recorded deferred Android delivery options under `D4` (cross-referenced in `D6`) in `work/BACKLOG.md`, updated `B-08`/`B-12`/`B-13`/`B-14` and Research Commissions (`V-1`, `R-1`, `T-4`), released `WORKBOARD.md` claim, appended `PROGRESS.md`, and synced `README.md`, `README.zh-TW.md`, `docs/zh-TW/README.md`, and `docs/zh-TW/REPO_GUIDE.md` (`14` docs, `1094` tests).

## Verification Summary (Conda `findsee`)

- `pytest tests/test_build_manifest.py -q` -> `36 passed`
- `pytest -q` -> `1094 passed` (`0` failures, `0` warnings)
- Python ASCII scan across `src/`, `eval/`, `tests/`, `scripts/` -> pure 7-bit ASCII
- Doc parity/links/UTF-8/Simplified-glyph audit across `README*.md`, `docs/project/*.md`, `docs/zh-TW/*.md` -> `PARITY_OK: 14`, `LINKS_BAD: []`, `SIMP: []`

# Mode 2 Evaluation Brief (Frozen Pre-`B-12` Decision Family & Collection Plan)

- **Scope:** Part C (Mode 2 enhancement `B-08`, `B-09`, `B-10`) and Part D (`eval/` harness `B-11`, data collection `B-12`, human legibility `B-14`).
- **Status:** Frozen before real `B-12` / `B-14` collection (user approved `A-004` and `A-006` on 2026-11-29).
- **Authority:** Implements the statistical decision family and collection allocation under [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md) and [`DATA_POLICY.md`](DATA_POLICY.md) based on Codex Astra's reports [`T-1`](../../advisor/codex/reports/2026-11-29_T1_mode2-statistical-design.md), [`T-2`](../../advisor/codex/reports/2026-11-29_T2_low-vision-precomp-hypotheses.md), and [`T-3`](../../advisor/codex/reports/2026-11-29_T3_simulation-and-ocr-proxy.md).

## 1. Primary Directional Decision Family (`A-004`, Familywise Type I Error `<= 0.05`)

The primary confirmatory family evaluates the **frozen `amd` preset** vs its `v1` simulated baseline across two endpoints, each tested one-sided at `alpha_endpoint <= 0.025` (Bonferroni total `<= 0.05` without assuming independence between OCR and human readers):

1. **Primary Endpoint 1 — Session-level OCR CER (`eval/eval_mode2_ocr.py`):**
   - **Photo pairing:** For each valid photo `i`, `D_i = CER(simulate(I_i, "amd", "v1")) - CER(simulate(enhance(I_i, preset), "amd", "v1"))` (`D_i > 0` means enhancement reduced edit errors).
   - **Session estimand (`X_s`):** Within each independent held-out test session `s` containing all 3 size bands (`small`, `medium`, `large`), compute the mean of `D_i` within each band and take the unweighted arithmetic mean `X_s = (mean_small + mean_medium + mean_large) / 3`.
   - **Directional test & rule:** Null hypothesis `P(X_s > 0) <= 0.5`. Count only `X_s > 0` as a session win (ties count in denominator). For `S = 6` prespecified independent complete test sessions, reject the null **only at `6 / 6` positive session means** (exact one-sided binomial tail `1 / 64 = 0.015625 <= 0.025`).

2. **Primary Endpoint 2 — Paired Human Legibility (`eval/legibility.py`):**
   - **Reader pairing:** Allocate `R` independent readers across balanced counterbalanced slots (`sim_first`: A simulated then B enhanced; `enhanced_first`: A enhanced then B simulated, differing by at most 1 reader).
   - **Win / tie / loss rule (`T-1` §1):** A reader wins iff `smallest_enhanced_pt < smallest_sim_pt` OR the reader reads any enhanced line after reading none on the simulated chart (`sim = None`, `enhanced != None`). Two unreadable charts (`None, None`) tie. Unreadable enhanced after readable simulated is a loss. Unadministered/missing charts (`status="missing"`) are recorded separately with `missing_reason`, never coded as unreadable.
   - **Directional test & rule:** Null hypothesis mean win probability `p <= 0.5`. Reject **only at all wins for `R in {6, 7, 8, 9}`**, or **`>= 9 / 10` strict wins for `R = 10`** (conservative uneven-strata upper tail `<= 10 / 512 = 0.01953 <= 0.025`). At `R < 6`, report descriptively only.

3. **Descriptive Endpoints & Failure / Missingness Rules (`T-1` §3.4):**
   - Report **`cataract`** and all per-band medians, win/tie/loss counts, unreadable counts, and missing counts descriptively in full alongside the primary AMD inference.
   - If any planned test session lacks a band or a primary reader pair is missing, keep all descriptive results, report sensitivity bounds (missing treated as loss vs win), and **withhold the prespecified directional conclusion**.
   - A non-empty reference with empty OCR output has `CER = 1.0`; empty normalized reference yields `null` (`empty_normalized_reference`), never `0.0`.
   - Failure to reject permits `"inconclusive"`, never equivalence. Any change to the primary condition, presets, or decision rules after opening test data is exploratory and requires `split_v2.csv`.

## 2. Collection Allocation Plan (`A-006`)

- **Separate held-out test sessions from total (`B-12`):** Plan `S >= 6` independent **held-out test** sessions (separate rooms/days/capture sessions) in `data/manifests/split.csv`, keeping the `~60/40` dev/test split (`>= 15` total sessions overall) so `6/6` session wins remains achievable under `EVALUATION_PROTOCOL.md`.
- **Two-session dev pilot before scaling photo count:** Collect at least 2 independent real **dev** sessions covering all 3 font-size bands (`small`, `medium`, `large`) first; measure `SD(X)`, between-session spread, and the share of `simulated_original` cards already at `CER = 0.0` per band before deciding whether extra effort buys more sessions vs more distinct small-print photos.
- **Target `R = 10` counterbalanced readers (`B-14`):** Prefer 10 independent readers (which tolerates 1 tie/loss at `>= 9/10` for `80%` power at `q ~= 0.917`) using all four generated sheets (`form_a_sim.png`, `form_b_enhanced_sim.png`, `form_b_sim.png`, `form_a_enhanced_sim.png`).

## 3. Pre-Freeze Dev Preset Tuning Priority (`A-001` & `T-2` §3)

Hold the test split sealed until presets freeze. On real **dev** photos, test changes one factor at a time in priority order:
1. **Protect fine strokes (`B-09`):** `bilateral` vs `median` on small real AMD dev print (`cataract`/`amd` fixed).
2. **Enlarge a visible target:** `1x` vs `2x` (cataract) and `2x` vs `3x` (AMD), auditing `target_in_crop` explicitly.
3. **Local contrast (`CLAHE`):** `clahe_clip` `2.0` vs `3.0` on clean vs textured print.
4. **Display bundle:** `plain` vs `binary_dark` (noting hue + luminance + polarity move together).
5. **Blue gain:** `1.0` vs `1.3` in color mode (last; clip threshold `255 / 1.3 ~= 196`).

## 4. Zero-PII Audit Fields (`A-005`)

Every persisted OCR and legibility record retains the zero-PII provenance needed to reconstruct every paired comparison without storing personal text or medical details:
- **OCR (`eval/ocr.py`, `eval/eval_mode2_ocr.py`):** `session`, `ref_len`, per-arm `edit_distance`, `null_reason`, `target_in_crop`, `paired_diff`, and `session_summary` (`equal_band_mean_diff`, `has_all_bands`, `session_win`), plus manifest SHA-256 and `session_count`.
- **Legibility (`eval/legibility.py`):** all 4 counterbalanced sheets + SHA-256 digests in `answer_key.json`, and `audit_legibility_scores` tracking actual `sim_form`/`enhanced_form`, `sim_status`/`enhanced_status` (`read`/`unreadable`/`missing`), `missing_reason`, `outcome` (`win`/`tie`/`loss`/`missing`), `condition_order`, `target_in_crop`, `chart_sha256`, and `display_setup`.

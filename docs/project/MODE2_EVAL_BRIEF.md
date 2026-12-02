# Mode 2 Evaluation Brief (Frozen Pre-`B-12` Decision Family & Collection Plan)

- **Scope:** Part C (Mode 2 enhancement `B-08`, `B-09`, `B-10`) and Part D (`eval/` harness `B-11`, data collection `B-12`, human legibility `B-14`).
- **Status:** Frozen before real `B-12` / `B-14` collection (user approved `A-004` and `A-006` on 2026-11-29; user approved `A-009` (`T-7`) and `A-007` (`T-5`) on 2026-11-30; `A-008` GUI latency check deferred while webcam is offline).
- **Authority:** Implements the statistical decision family and collection allocation under [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md) and [`DATA_POLICY.md`](DATA_POLICY.md) based on Codex Astra's reports [`T-1`](../../advisor/codex/reports/2026-11-29_T1_mode2-statistical-design.md), [`T-2`](../../advisor/codex/reports/2026-11-29_T2_low-vision-precomp-hypotheses.md), [`T-3`](../../advisor/codex/reports/2026-11-29_T3_simulation-and-ocr-proxy.md), [`T-5`](../../advisor/codex/reports/2026-11-30_T5_binary-dark-speckle-and-strokes.md), and [`T-7`](../../advisor/codex/reports/2026-11-30_T7_b12-dev-pilot-stop-go.md).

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

## 2. Collection Allocation Plan (`A-006`, `A-009`)

- **Separate held-out test sessions from total (`B-12`):** Plan `S >= 6` independent **held-out test** sessions (separate rooms/days/capture sessions) in `data/manifests/split.csv`, keeping the `~60/40` dev/test split (`>= 15` total sessions overall) so `6/6` session wins remains achievable under `EVALUATION_PROTOCOL.md`. Use `--pinned-dev` (or an explicit pre-committed session map) so adding later held-out sessions never shifts tuned `dev` pilot sessions into `test`.
- **Two-to-four-session real `B-12` dev pilot stop/go decision lookup (`A-009` / `T-7`):**
  - Start with `S = 2` independent **dev** sessions and balanced cells of `2` distinct valid photos per size band per session (`12` photos at `S = 2`, up to `24` at `S = 4`). Keep confirmatory `test` rules (§1) and held-out sessions untouched.
  - Estimator definitions (automated with zero PII in `eval/dev_pilot.py`):
    - Per-band within-cell residual variance: `sigma^2_b = SSE_b / nu_b` (`nu_b = sum_s (n_sb - 1)`), common-variance alternative `sigma^2_common = sum_b SSE_b / sum_b nu_b`, equal-band average `sigma^2 = sum_b sigma^2_b / 3`.
    - Within-photo contribution to complete-session score `X_s`: `v_s = (1/9) * sum_b (sigma^2_b / n_sb)`, `mean_v = mean_s(v_s)`, per-band term `V_b = mean_s(sigma^2_b / n_sb)`, small-band share `V_small / sum_b V_b`.
    - Between-session variance & ratios: `tau^2_raw = s^2_X - mean_v`, `tau^2 = max(0, tau^2_raw)`, residual ICC `rho = tau^2 / (tau^2 + sigma^2)`, between-session share `B = tau^2 / (tau^2 + mean_v)`.
    - Sensitivity (`S >= 3`): leave-one-session-out deletion check; a threshold is `"stable"` iff `S >= 3`, every deletion produces a defined value, and every deletion stays on the same side of the cutoff.
  - Evaluate the ordered lookup table below after `S = 2`, `3`, and `4` (first matching row decides the next dev action):

| Order | Trigger measured on real `dev` pilot only | Bounded action |
|---:|---|---|
| 1 | Any absent planned roster row, undefined `paired_diff`, unknown geometry-specific `target_in_crop` flag, or incomplete session (`0` valid pairs in any band) | `reconcile_first`: reconcile roster/reference/coverage first (preserving original reasons) before variance-based allocation |
| 2 | Confirmed crop loss (`target_in_crop == False`) in `>= 2` distinct photos, OR `>= 20%` of known targets in any band with `known >= 4` across `>= 2` sessions | `prioritize_framing`: compare intended vs fully retained crop framing on the same permitted scene at fixed preset before adding volume |
| 3 | Fewer than `2` complete sessions, OR any complete session×band cell has `< 2` distinct valid photos | `complete_balanced_layout`: complete the deficient cells to `2` distinct photos per band across `>= 2` sessions |
| 4 | In `>= 2` sessions, `small`-band baseline floor (`cer_original_sim == 0`) is `>= 75%` in each AND pooled `small`-band floor is `>= 75%` | `audit_small_band_floor`: verify small-print category/size plan coverage (without selecting by OCR score); if covered, mark headroom-limited |
| 5 | `B >= 0.50` and `B >= 0.50` holds across every leave-one-session-out deletion (`S >= 3`) | `prioritize_new_session`: spend the next dev allocation on a new independent complete session |
| 6 | `B < 0.50` stable AND `V_small / sum_b V_b >= 0.60` stable across all deletions (`S >= 3`) | `add_small_band_photo_per_session`: add 1 additional distinct small-print photo per existing dev session |
| 7 | Fallback (`S = 2`, undefined ratio, unstable deletion, or neither precision trigger) | `continue_next_planned_session` if `S < 4` (balanced bands); `stop_pilot_retain_representative_mix` at `S = 4` |

- **Target `R = 10` counterbalanced readers (`B-14`):** Prefer 10 independent readers (which tolerates 1 tie/loss at `>= 9/10` for `80%` power at `q ~= 0.917`) using all four generated sheets (`form_a_sim.png`, `form_b_enhanced_sim.png`, `form_b_sim.png`, `form_a_enhanced_sim.png`).

## 3. Pre-Freeze Dev Preset Tuning Priority (`A-001`, `A-007`, `T-2` §3, `T-5` §4)

Hold the test split sealed until presets freeze. On real **dev** photos, test changes one factor at a time in priority order:
1. **Protect fine strokes (`B-09`):** `bilateral` vs `median` on small real AMD dev print (`cataract`/`amd` fixed).
2. **Enlarge a visible target:** `1x` vs `2x` (cataract) and `2x` vs `3x` (AMD), auditing `target_in_crop` explicitly.
3. **Local contrast (`CLAHE`):** `clahe_clip` `2.0` vs `3.0` on clean vs textured print.
4. **Display bundle:** `plain` vs `binary_dark` (noting hue + luminance + polarity move together).
5. **Blue gain:** `1.0` vs `1.3` in color mode (last; clip threshold `255 / 1.3 ~= 196`).

**Approved supplemental `binary_dark` diagnostic probes (`A-007` / `T-5` §4, zero-PII `eval/binary_probe.py`):** run on the first `2` small-print real AMD dev photos *after* the scheduled `A-001` bilateral-vs-median comparison, pre-marking blank-paper and fine-stroke boxes before viewing variants:
1. Count integer adaptive-threshold deficits (`d = M - y` on the post-unsharp grayscale plane) in `d >= 10` (`C = 10`), `d in [10, 14)` (exact pixels dropped at `C = 14`), `d in [6, 10)` (exact pixels added at `C = 6`), and linear separability `max_paper_deficit < min_stroke_deficit`.
2. Compare `--sharpen 0.75` vs `1.5` on the identical pre-marked paper and stroke regions.
3. Compare adaptive block sizes `21` / `31` / `45` on dense text and shadowed blank paper.
Module constants (`ADAPTIVE_C = 10.0`, `ADAPTIVE_BLOCK_SIZE = 31`) and `PRESETS` defaults stay frozen until explicit `Decision: USER` approval.

## 4. Provenance, Privacy & Pilot Tooling (`A-005`, `A-006`, `A-007`, `A-009`, `A-010`, `A-011`)

Every persisted OCR, legibility, dev-pilot, and binary-probe record retains the deidentified provenance needed to reconstruct every paired comparison without storing personal text or medical details (numeric OCR records hold zero transcripts; reader records allow coded IDs only):
- **OCR (`eval/ocr.py`, `eval/eval_mode2_ocr.py`):** `nfkc_no_whitespace` CER normalization by default (`cer_normalization` and `working_max_side: 1280` recorded in `config`; inspect `cer_original` on `dev` only to catch transcription typos), geometry-derived per-zoom `target_in_crop` when `target_box` is annotated, `session`, `ref_len`, per-arm `edit_distance`, `null_reason`, `paired_diff`, `session_summary`, repo-relative `manifest`, `manifest_sha256`, `manifest_git_blob`, and `session_count`.
- **Dev Pilot Audit (`eval/dev_pilot.py`):** accepts `dev` records only, runs roster reconciliation (`absent_files`, `unexpected_files`, `mismatched_metadata_files`), geometry-specific `target_in_crop` loss bounds, baseline floor counts, variance components with leave-one-session-out sensitivity, and deterministic Row `1..7` decisions.
- **Binary Deficit Probe (`eval/binary_probe.py`):** zero-write region deficit and `[10, 14)` / `[6, 10)` transition counts across pre-marked blank-paper and fine-stroke boxes.
- **Legibility (`eval/legibility.py`):** all 4 counterbalanced sheets + SHA-256 digests in `answer_key.json` (write-once `generate`), and `audit_legibility_scores` enforcing coded `^R[0-9]{2}$` reader IDs, unique `(reader_id, condition)`, fixed `missing_reason` codes, numeric-only whitelisted `display_setup` keys, and `--answer-key` form/hash verification alongside `sim_form`/`enhanced_form`, `outcome`, `condition_order`, and `target_in_crop`.

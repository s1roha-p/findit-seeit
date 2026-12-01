# Round 7 Lane Contract & Write-Set Freeze (`C-20261130T1553Z-gemini-25c7`)

- **Lead orchestrator:** Gemini MAIN `C-20261130T1553Z-gemini-25c7` (Part C + user-authorized Part D `eval/`)
- **Peer orchestrator:** Codex MAIN `C-20261130T1553Z-codex-ed35` (reused standing thread `mcp:launch:02eba735a4ba0e2eb814637d1c695d32eab8aacdf88ce60db4cdebfc449bfa95`, `freshContext: true`)
- **Authorization & Hardware Note (`2026-11-30`):** User approved `A-009` (`T-7`) and `A-007` (`T-5`) and reported **`webcam is offline`** (`A-008` live GUI latency check deferred; no runner or lead may open `cv2.VideoCapture` or run camera benchmarks).
- **Blind-room rule (`docs/project/ORCHESTRATION_METHOD.md`):**
  - Codex Lane C9 (`tests/eval/test_dev_pilot.py`, `tests/eval/test_binary_probe.py`, `docs/project/ARCHITECTURE.md`) MUST NOT inspect `eval/dev_pilot.py` or `eval/binary_probe.py` while writing blind tests, and MUST NOT run `pytest` against them.
  - Runners `G6-S1` and `G6-S2` MUST NOT inspect any `tests/` files, run shell commands/tests, or spawn subagents.

## §1. Frozen Public Interfaces & Invariants

All new/edited Python files MUST be strictly pure ASCII (`b < 128`, using `\uXXXX` escapes where non-ASCII text is needed), include standalone `sys.path` bootstrap (`_REPO_ROOT / "src"`, `_REPO_ROOT`) in `eval/` scripts, and follow `CLAUDE.md` rule 1.4 module/function docstrings plus detailed inline comments on every block, line, and variable. Zero PII and zero file writes in both new modules. Existing `__all__` exports of `findsee.mode2` and `eval.mode2_diagnostics` MUST NOT be altered.

### §1.1 `eval/dev_pilot.py` (Exclusive owner: `G6-S1`; blind tests: `tests/eval/test_dev_pilot.py` by `C9`)
- Pure Python stdlib (`argparse`, `csv`, `json`, `math`, `pathlib`, `sys`, `collections.abc`) + standalone `sys.path` bootstrap (`_REPO_ROOT = Path(__file__).resolve().parent.parent`; prepend `src` and repo root). Imports `SIZE_BANDS`, `_parse_target_in_crop`, `summarize_by_session` from `eval.eval_mode2_ocr`.
- Exact `__all__` (4 symbols):
  `["audit_pilot_coverage_and_floors", "compute_variance_components", "evaluate_dev_pilot", "main"]`
- **Shared item validation:**
  - `items` must be a `Sequence` (excluding `str`, `bytes`, `bytearray`) of `Mapping`s (`ValueError` otherwise).
  - Each item requires non-empty stripped `str` `"session"`, `"size_band"` in `SIZE_BANDS` (`("small", "medium", "large")`).
  - Optional `"file"`: if present and non-`None`, must be a non-empty stripped `str`, and duplicate `"file"` across `items` raises `ValueError`. When `roster is not None`, every item MUST carry a non-empty stripped `str` `"file"`.
  - Optional `"cer_original_sim"`, `"cer_enhanced_sim"`, `"paired_diff"`: each `None` or finite non-`bool` real number (`ValueError` otherwise). If `"paired_diff"` key is absent and both `cer_original_sim` and `cer_enhanced_sim` are finite numbers, compute `float(cer_original_sim - cer_enhanced_sim)`; if `"paired_diff"` key is explicitly present (including `None`), use it as given.
  - Optional `"target_in_crop"`: parsed via `_parse_target_in_crop` (`bool | None`, invalid raises `ValueError`).
  - Optional `"null_reason"`: `None` or `str` (`ValueError` otherwise).
- **`audit_pilot_coverage_and_floors(items: Sequence[Mapping[str, object]], *, roster: Sequence[Mapping[str, object]] | None = None) -> dict[str, object]`:**
  - If `roster is not None`: must be a `Sequence` (excluding `str`/`bytes`/`bytearray`) of `Mapping`s, each with non-empty stripped `str` `"file"`, non-empty stripped `str` `"session"`, `"size_band"` in `SIZE_BANDS`, and unique `"file"` (`ValueError` on invalid or duplicate).
  - Join by `"file"`: `absent_files` (sorted roster files missing from `items`), `unexpected_files` (sorted item files missing from `roster`), `mismatched_metadata_files` (sorted files in both whose `session` or `size_band` differs). Absent roster rows count toward `n_planned` and `unknown_count` (`U`) in their `(session, size_band)` cell and overall (`T-7` §1).
  - `coverage`: `{"overall": <cov>, "by_band": {b: <cov>}, "by_session": {sid: {b: <cov>}}}` where each `<cov>` has `n_planned`, `true_count`, `false_count`, `unknown_count`, `known_loss_rate` (`L / (T + L)` or `None`), `loss_bound_low` (`L / N` or `None`), `loss_bound_high` (`(L + U) / N` or `None`), plus `sessions_with_known_flags` (`int`) on `overall` and `by_band[b]`. Note: `sessions_with_known_flags` on `overall` counts distinct sessions with `T + L > 0` across any band; on `by_band[b]` counts distinct sessions with `T + L > 0` in band `b`.
  - `missingness`: `absent_count`, `undefined_pair_count`, `undefined_by_reason` (sorted dict mapping `null_reason or "unspecified"` -> count for items where `paired_diff is None`), `valid_by_coverage` (`{"true": int, "false": int, "unknown": int}` for items with finite `paired_diff`), `undefined_by_coverage` (`{"true": int, "false": int, "unknown": int}` for items where `paired_diff is None`, excluding absent roster rows which are already tracked by `absent_count` or included? Clarification: in missingness, count observed `items` in `valid_by_coverage` and `undefined_by_coverage`, and track `absent_count` separately; let `k` be count of finite `paired_diff > 0.0`, `win_bound_low = k / n_planned` or `None` if `n_planned == 0`, `win_bound_high = (k + absent_count + undefined_pair_count) / n_planned` or `None` if `n_planned == 0`), `t_only_session_summary` (`summarize_by_session` over items with `target_in_crop is True`).
  - `floors`: `{"by_band": {b: <fl>}, "by_session": {sid: {b: <fl>}}}` where each `<fl>` has `defined_baseline_count` (count of items with finite `cer_original_sim`), `baseline_zero_count` (count with `cer_original_sim == 0.0`), `baseline_floor_rate` (`baseline_zero_count / defined_baseline_count` or `None` if `defined_baseline_count == 0`), `max_improvable_share` (`1.0 - baseline_floor_rate` or `None`), `defined_enhanced_count` (count with finite `cer_enhanced_sim`), `enhanced_zero_count` (count with `cer_enhanced_sim == 0.0`), `enhanced_zero_rate` (`enhanced_zero_count / defined_enhanced_count` or `None`), `floor_to_worse_count` (count with finite `cer_original_sim == 0.0` and finite `cer_enhanced_sim > 0.0`). For `by_session`, include every session ID appearing across items and roster (empty cells have 0 counts and `None` rates).
  - Return keys: `n_planned`, `n_observed`, `absent_files`, `unexpected_files`, `mismatched_metadata_files`, `coverage`, `missingness`, `floors`.
- **`compute_variance_components(items: Sequence[Mapping[str, object]], *, variance_model: str = "heterogeneous") -> dict[str, object]`:**
  - `variance_model` in `("heterogeneous", "common")` (`ValueError` otherwise).
  - Uses finite `paired_diff` items; groups by `(session, size_band)` in sorted session order (also includes any session ID seen in `items`, even if it has zero finite `paired_diff` in a band, so incomplete sessions stay represented cleanly with `n_sb = 0` and `None` cell mean).
  - Per-band within-cell pooling across nonempty cells (`n_sb >= 1`): `sse_by_band[b] = sum_s sum_i (D_sbi - Dbar_sb)^2` (`0.0` if no nonempty cells), `df_by_band[b] = sum_s (n_sb - 1)` (`0` if no nonempty cells), `sigma2_by_band[b] = sse/df if df > 0 else None`, `sigma2_common = sum(sse)/sum(df) if sum(df) > 0 else None`, `sigma2_equal_band_avg = sum(sigma2_by_band[b] for b in SIZE_BANDS)/3 if all(sigma2_by_band[b] is not None for b in SIZE_BANDS) else None`. Effective `sigma2_effective = sigma2_common` (`"common"`) else `sigma2_equal_band_avg`; effective `sigma2_b_eff[b] = sigma2_common` (`"common"`) else `sigma2_by_band[b]`.
  - Complete sessions = sorted sessions with `n_sb >= 1` finite `paired_diff` in all 3 bands (`S = len(complete_sessions)`).
  - `cell_counts`: `{sid: {b: n_sb}}` across all sessions in `items` (sorted keys).
  - `cell_means`: `{sid: {b: Dbar_sb or None}}` across all sessions in `items` (sorted keys).
  - `session_scores`: `{sid: float(sum(Dbar_sb for b in SIZE_BANDS) / 3.0) for sid in complete_sessions}` (plus `None` for incomplete sessions? No: keep `session_scores[sid]` mapped across all sessions with `float` for complete sessions and `None` for incomplete sessions, or only complete sessions; let's define it clearly: `session_scores` maps every session in sorted order to `X_s` (`float`) if complete else `None`, so all sessions are inspected consistently, and `x_values = [session_scores[sid] for sid in complete_sessions]`).
  - `s2_X`: sample variance of `x_values` (`sum((x - mean_x)^2) / (S - 1)`) if `S >= 2` else `None`. `sd_X`: `math.sqrt(s2_X)` if `s2_X is not None` else `None`. `x_range`: `[min(x_values), max(x_values)]` if `S >= 1` else `None`.
  - When `S >= 1` and all `sigma2_b_eff[b]` are not `None`: for each complete session `s`, `v_s = (1.0 / 9.0) * sum(sigma2_b_eff[b] / cell_counts[s][b] for b in SIZE_BANDS)`; `mean_v = float(sum(v_s) / S)`; `v_by_band = {b: float(sum(sigma2_b_eff[b] / cell_counts[s][b] for s in complete_sessions) / S) for b in SIZE_BANDS}`; `sum_v_band = sum(v_by_band.values())`; `v_small_share = float(v_by_band["small"] / sum_v_band)` if `sum_v_band > 0.0` else `None`. Otherwise `v_by_band = {b: None for b in SIZE_BANDS}`, `mean_v = None`, `v_small_share = None`.
  - When `s2_X is not None` and `mean_v is not None`: `tau2_raw = float(s2_X - mean_v)`, `tau2 = float(max(0.0, tau2_raw))`, `B = float(tau2 / (tau2 + mean_v))` if `(tau2 + mean_v) > 0.0` else `None`, `icc = float(tau2 / (tau2 + sigma2_effective))` if `sigma2_effective is not None and (tau2 + sigma2_effective) > 0.0` else `None`, `icc_by_band = {b: (float(tau2 / (tau2 + sigma2_b_eff[b])) if sigma2_b_eff[b] is not None and (tau2 + sigma2_b_eff[b]) > 0.0 else None) for b in SIZE_BANDS}`. Otherwise `tau2_raw = None`, `tau2 = None`, `B = None`, `icc = None`, `icc_by_band = {b: None for b in SIZE_BANDS}`.
  - `leave_one_out`: when `S < 3`, `defined=False`, `by_dropped_session={}`, `B_min=None`, `B_max=None`, `icc_min=None`, `icc_max=None`, `v_small_share_min=None`, `v_small_share_max=None`, `any_B_undefined=True`, `any_v_small_share_undefined=True`, `B_ge_050_stable=False`, `B_lt_050_stable=False`, `v_small_share_ge_060_stable=False`. When `S >= 3`, recompute non-recursively on items excluding each complete session `sid` one at a time (still keeping any incomplete sessions' items? Wait: incomplete sessions do not affect `S` or `Dbar_sb` of other sessions, or exclude only complete session `sid`'s items — same effect on complete sessions' within-cell residuals and means because `sigma2_b` only pools complete sessions' cells or nonempty cells? Wait: in T-7 §2 step 4: "repeat the calculations deleting one complete session at a time". Deleting all items with `session == sid` cleanly deletes that complete session from the pilot dataset!); populate `by_dropped_session[sid]` with `{"s2_X", "mean_v", "tau2_raw", "tau2", "icc", "B", "v_small_share"}`, plus `defined=True`, `B_min`, `B_max`, `icc_min`, `icc_max`, `v_small_share_min`, `v_small_share_max` (over non-`None` deletion values, or `None` if empty), `any_B_undefined = any(v["B"] is None for v in by_dropped_session.values())`, `any_v_small_share_undefined = any(v["v_small_share"] is None for v in by_dropped_session.values())`, `B_ge_050_stable = (B is not None and B >= 0.50 and not any_B_undefined and all(v["B"] >= 0.50 for v in by_dropped_session.values()))`, `B_lt_050_stable = (B is not None and B < 0.50 and not any_B_undefined and all(v["B"] < 0.50 for v in by_dropped_session.values()))`, `v_small_share_ge_060_stable = (v_small_share is not None and v_small_share >= 0.60 and not any_v_small_share_undefined and all(v["v_small_share"] >= 0.60 for v in by_dropped_session.values()))`.
  - Return keys: `variance_model`, `n_complete_sessions`, `cell_counts`, `cell_means`, `session_scores`, `s2_X`, `sd_X`, `x_range`, `sse_by_band`, `df_by_band`, `sigma2_by_band`, `sigma2_common`, `sigma2_equal_band_avg`, `sigma2_effective`, `v_by_band`, `mean_v`, `v_small_share`, `tau2_raw`, `tau2`, `icc`, `icc_by_band`, `B`, `leave_one_out`.
- **`evaluate_dev_pilot(items: Sequence[Mapping[str, object]], *, roster: Sequence[Mapping[str, object]] | None = None, variance_model: str = "heterogeneous") -> dict[str, object]`:**
  - Computes `audit = audit_pilot_coverage_and_floors(items, roster=roster)`, `session_summary = summarize_by_session(items)`, and `variance = compute_variance_components(items, variance_model=variance_model)`.
  - Ordered 7-row lookup (`T-7` §3, first matching row wins):
    1. `1` / `"reconcile_first"` (`sub_action = None`): any `absent_files`, `unexpected_files`, `mismatched_metadata_files`, `missingness["undefined_pair_count"] > 0`, `coverage["overall"]["unknown_count"] > 0`, or `session_summary["n_complete_sessions"] < session_summary["n_sessions"]` (WAIT — per T-7 §3 Table Row 1 note: "Missing small-band replication with otherwise valid rows goes to row 3": having 1 valid photo per band vs 2 valid photos per band is *within-band replication* (`cell_counts[s][b] < 2`, which goes to Row 3!). An *incomplete session* is `n_complete_sessions < n_sessions`, i.e. 0 valid pairs in at least one band of a session, which IS Row 1!).
    2. `2` / `"prioritize_framing"` (`sub_action = None`): `coverage["overall"]["false_count"] >= 2` OR any band `b` has `known = T + L >= 4` and `sessions_with_known_flags >= 2` and `5 * L >= known` (`>= 20%`).
    3. `3` / `"complete_balanced_layout"` (`sub_action = None`): `variance["n_complete_sessions"] < 2` OR any complete session `s` and band `b` has `variance["cell_counts"][s][b] < 2`.
    4. `4` / `"audit_small_band_floor"` (`sub_action = None`): at least 2 sessions each have `floors["by_session"][s]["small"]["defined_baseline_count"] > 0` and `4 * baseline_zero_count >= 3 * defined_baseline_count` (`>= 75%`) AND pooled `floors["by_band"]["small"]["defined_baseline_count"] > 0` and `4 * baseline_zero_count >= 3 * defined_baseline_count` (`>= 75%`).
    5. `5` / `"prioritize_new_session"` (`sub_action = None`): `variance["leave_one_out"]["B_ge_050_stable"] is True`.
    6. `6` / `"add_small_band_photo_per_session"` (`sub_action = None`): `variance["leave_one_out"]["B_lt_050_stable"] is True` and `variance["leave_one_out"]["v_small_share_ge_060_stable"] is True`.
    7. `7` / `"continue_planned_or_stop_pilot"`: fallback; `sub_action = "continue_next_planned_session"` if `variance["n_complete_sessions"] < 4` else `"stop_pilot_retain_representative_mix"`.
  - `reasons`: non-empty list of concise ASCII reason strings explaining why `decision_row` triggered.
  - Return keys: `decision_row`, `action`, `sub_action`, `reasons`, `variance_model`, `session_summary`, `audit`, `variance`.
- **`main(argv: list[str] | None = None) -> int`:**
  - CLI:
    - `--input PATH` (required): JSON file supporting `{"metrics": {"per_item": ...}}`, `{"metrics": {<variant>: {"per_item": ...}}}`, `{"runs": {<variant>: {"metrics": {"per_item": ...}}}}`, `{"per_item": [...]}`, or raw JSON list `[...]`.
    - `--variant STR` (optional): selects a variant key when `--input` holds multiple variants in `metrics` or `runs` (if omitted and multiple variants exist, error cleanly via `parser.error`; if 1 variant exists and `--variant` is omitted, auto-select it).
    - `--roster PATH` (optional): UTF-8 CSV containing `file`, `session`, `size_band` (and optional `split`).
    - `--split {dev,test}` (optional): filter `--roster` rows by `split` (raises `parser.error` if `--split` is supplied without `--roster`, or if `--split` is requested on a roster CSV lacking a `split` column).
    - `--variance-model {heterogeneous,common}` (default `"heterogeneous"`).
  - Prints strict ASCII JSON (`json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False)`), writes zero files, and calls `parser.error(...)` (nonzero `SystemExit`) on missing/corrupt input files, invalid JSON/CSV, invalid rows, or invalid flags.

### §1.2 `eval/binary_probe.py` (Exclusive owner: `G6-S2`; blind tests: `tests/eval/test_binary_probe.py` by `C9`)
- Libraries: stdlib (`argparse`, `dataclasses`, `json`, `pathlib`, `sys`, `collections.abc`) + `cv2` + `numpy`, standalone `sys.path` bootstrap (`_REPO_ROOT / "src"`, `_REPO_ROOT`). Imports `ADAPTIVE_BLOCK_SIZE`, `MIN_SIDE`, `_resolve_preset`, `_validate_image`, `enhance` from `findsee.mode2.pipeline`, `build_preset_from_args` from `findsee.mode2.cli`, `DENOISE_METHODS`, `Preset`, `_is_real_number` from `findsee.types`, `render_synthetic_card` from `eval.mode2_visuals`. Do NOT import private helpers from `eval.mode2_diagnostics`.
- Exact `__all__` (4 symbols):
  `["DEFAULT_BLOCK_SIZES", "compute_adaptive_deficits", "probe_paper_and_strokes", "main"]`
- `DEFAULT_BLOCK_SIZES: tuple[int, ...] = (21, 31, 45)`
- **`compute_adaptive_deficits(gray: np.ndarray, *, block_size: int = ADAPTIVE_BLOCK_SIZE) -> tuple[np.ndarray, int]`:**
  - Validates `gray`: `np.ndarray`, `dtype == np.uint8`, `ndim == 2`, `H >= MIN_SIDE (8)` and `W >= MIN_SIDE (8)` (`ValueError` otherwise). Never mutates `gray`.
  - Validates `block_size`: non-`bool` `int >= 3` and odd (`block_size % 2 == 1`) (`ValueError` otherwise).
  - Effective block clamp matching `pipeline._adaptive_block_size`: `largest_odd = min(h, w) if min(h, w) % 2 == 1 else min(h, w) - 1`; `effective_block = max(3, min(block_size, largest_odd))`.
  - Computes Gaussian local mean via `cv2.GaussianBlur(gray.astype(np.float32), (effective_block, effective_block), 0, borderType=cv2.BORDER_REPLICATE | cv2.BORDER_ISOLATED)`, rounds half-to-even and clips via `np.clip(np.rint(local_mean_f32), 0, 255).astype(np.int16)`, and returns `(deficits, effective_block)` where `deficits = local_mean_i16 - gray.astype(np.int16)` (`np.ndarray`, `dtype == np.int16`, shape `(H, W)`).
- **`probe_paper_and_strokes(image: np.ndarray, preset: Preset | str, *, paper_boxes: Sequence[Sequence[int]], stroke_boxes: Sequence[Sequence[int]], block_size: int = ADAPTIVE_BLOCK_SIZE, c_low: int = 6, c_base: int = 10, c_high: int = 14) -> dict[str, object]`:**
  - Validates `image` (`_validate_image`), resolves `preset` (`_resolve_preset`), validates `block_size` (odd non-`bool` `int >= 3`), validates `c_low`, `c_base`, `c_high` (non-`bool` `int`s with `c_low < c_base < c_high`; `ValueError` otherwise). Never mutates `image`.
  - Validates `paper_boxes` and `stroke_boxes`: each must be a non-empty `Sequence` (excluding `str`/`bytes`/`bytearray`) of 4-element `Sequence`s `(x1, y1, x2, y2)` (also excluding `str`/`bytes`/`bytearray`) of non-`bool` `int`s with `0 <= x1 < x2 <= W` and `0 <= y1 < y2 <= H` (`ValueError` otherwise). Unions each group into boolean masks `paper_mask` and `stroke_mask` of shape `(H, W)` so overlapping boxes within a group never double-count pixels. Raises `ValueError` if `bool(np.any(paper_mask & stroke_mask))`.
  - Reconstructs exact pre-threshold grayscale plane `y` regardless of `resolved.display`:
    `plain_bgr = enhance(image, dataclasses.replace(resolved, display="plain"))`, `gray = cv2.cvtColor(plain_bgr, cv2.COLOR_BGR2GRAY)`.
  - Calls `deficits, effective_block = compute_adaptive_deficits(gray, block_size=block_size)`.
  - Region stats helper over `vals = deficits[mask]` (`n = int(vals.size)`):
    `{"pixel_count": n, "min_deficit": int(vals.min()), "max_deficit": int(vals.max()), "median_deficit": float(np.median(vals)), "count_ge_c_low": int(...), "count_ge_c_base": int(...), "count_ge_c_high": int(...), "share_ge_c_low": float(.../n), "share_ge_c_base": float(.../n), "share_ge_c_high": float(.../n), "count_in_base_to_high": int(np.count_nonzero((vals >= c_base) & (vals < c_high))), "share_in_base_to_high": float(.../n), "count_in_low_to_base": int(np.count_nonzero((vals >= c_low) & (vals < c_base))), "share_in_low_to_base": float(.../n)}`.
  - `separability`: let `P = paper["max_deficit"]`, `I = strokes["min_deficit"]`;
    `{"max_paper_deficit": P, "min_stroke_deficit": I, "is_linearly_separable": bool(P < I), "separating_c_range": ([P + 1, I] if P < I else None)}`.
  - Full-frame binary count at `c_base`: `full_fg = int(np.count_nonzero(deficits >= c_base))`, `full_fg_share = float(full_fg / deficits.size)`.
  - Return keys:
    `{"preset": resolved.name, "preset_config": dataclasses.asdict(resolved), "input_shape": [in_h, in_w, 3], "requested_block_size": int(block_size), "effective_block_size": int(effective_block), "thresholds": {"c_low": int(c_low), "c_base": int(c_base), "c_high": int(c_high)}, "paper_boxes": [[int(x) for x in b] for b in norm_paper], "stroke_boxes": [[int(x) for x in b] for b in norm_stroke], "paper": paper_stats, "strokes": stroke_stats, "separability": separability, "full_frame_foreground_pixels_at_base": full_fg, "full_frame_foreground_share_at_base": full_fg_share}`.
- **`main(argv: list[str] | None = None) -> int`:**
  - CLI:
    - Mutually exclusive required source: `--image PATH` OR `--synthetic-card` (with `--seed` int default `0`, `--font-size` int default `24`; renders via `render_synthetic_card(DEFAULT_DIAGNOSTIC_LINES, seed=args.seed, font_size=args.font_size, margin_ratio=0.34)` where `DEFAULT_DIAGNOSTIC_LINES` uses pure ASCII `\uXXXX` escapes).
    - Repeatable required box options: `--paper-box X1,Y1,X2,Y2` (`action="append", required=True`) and `--stroke-box X1,Y1,X2,Y2` (`action="append", required=True`).
    - Preset overrides: `--preset` (default `"amd"`), `--zoom`, `--clahe-clip`, `--blue-gain`, mutually exclusive `--denoise` / `--denoisers` (comma-separated unique `DENOISE_METHODS`), mutually exclusive `--sharpen` / `--sharpens` (comma-separated unique finite floats `>= 0.0`). Note: CLI `sharpens` defaults to `[resolved.sharpen_amount]` when omitted, `denoisers` defaults to `[resolved.denoise]` when omitted.
    - Threshold / block sweep options: `--blocks` (comma-separated unique odd ints `>= 3`, default `str(ADAPTIVE_BLOCK_SIZE)` = `"31"`), `--c-low` (int default `6`), `--c-base` (int default `10`), `--c-high` (int default `14`).
  - Runs ordered nested loop `for d in denoisers: for s in sharpens: for b in blocks:` building `dataclasses.replace(base_preset, denoise=d, sharpen_amount=s)` and appending `probe_paper_and_strokes(...)`.
  - Prints strict ASCII JSON `{"source": source_label, "n_probes": len(probes), "probes": probes}` (`ensure_ascii=True, allow_nan=False`), writes zero files, and calls `parser.error(...)` on invalid flags, conflicting options, invalid box coordinates/overlaps, or unreadable images.

### §1.3 Unspecified (do not assert)
- Exact wording of `ValueError`/`TypeError`/`SystemExit` messages.
- Private helper names not in `__all__`.
- Exact sample card dimensions unless read dynamically from the rendered image.

## §2. Disjoint Write Sets

- **`G6-S1` (`antigravity` / `gemini-4-neon`, `thought_level: medium`, edit-only, no commands/tests):**
  - `eval/dev_pilot.py`
- **`G6-S2` (`antigravity` / `gemini-4-neon`, `thought_level: medium`, edit-only, no commands/tests):**
  - `eval/binary_probe.py`
- **`Lane C9` (Codex peer `C-20261130T1553Z-codex-ed35`, standing thread `freshContext: true`):**
  - `tests/eval/test_dev_pilot.py`
  - `tests/eval/test_binary_probe.py`
  - `docs/project/ARCHITECTURE.md`
  - `work/codex-main/C-20261130T1553Z-codex-ed35/HANDBACK.md`
  - `change_log/2026-11-30_15-53_part-cd-round7-blind-tests-and-arch-sync.md`
  - Last cell of `C9` row on `work/WORKBOARD.md`
- **Lead (`C-20261130T1553Z-gemini-25c7`):**
  - `work/gemini-main/C-20261130T1553Z-gemini-25c7/**`
  - `docs/project/MODE2_EVAL_BRIEF.md`
  - `docs/project/MODE2_DEMO_GUIDE.md`
  - `advisor/codex/advice.md`
  - `change_log/2026-11-30_15-53_part-cd-round7-a009-dev-pilot-and-a007-binary-probe.md`
  - `PROGRESS.md`, `work/BACKLOG.md`, `work/WORKBOARD.md`

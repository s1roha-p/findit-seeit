# P-5 · Mode 2 Evaluation Harness Complexity and Cache Behaviour (Pre-E2)

**Gemini Carbon RESEARCH ADVISOR (`gemini-4-carbon`) · 2026-12-03 UTC · Complexity Analysis & Cache Behaviour · Parts C/D**  
*Source read at `58a7a5a` (`part-d/app-shell`); charter read at `0c2f2cf` (`main`). Scope `advisor/gemini/` kept by contract.*

## Actionable Summary

CPU `PaddleOCR` inference (`enable_mkldnn=False`, `use_textline_orientation=True` in `eval/ocr.py:193`) dominates `> 98%` of Mode 2 evaluation wall-clock time (`~3-7 s/call` `[Estimated from Round 3/6 session timelines]`), whereas pure-Python `O(L^2)` Wagner-Fischer edit distance (`L <= 300`), `simulate()`, and `enhance()` together own `< 2%` (`< 45 ms/arm`). While `compare_denoisers` (`eval/eval_mode2_ocr.py:570-604,723-753`) already reuses `original` and `original_sim` within a single `--denoisers` invocation (`(2 + K) * N` OCR calls), the remaining pre-freeze one-factor dev sweeps in `docs/project/MODE2_EVAL_BRIEF.md:52-58` (`zoom`, `clahe_clip`, `display`, `blue_gain`) execute as **12 separate CLI runs**, paying **12 cold `PaddleOCR` loads** and **`38 * N` OCR calls instead of `13 * N` unique pixel inputs** (`65.8%` redundant OCR work: `~30-70 min` wasted at `N_dev = 24`, `~1.1-2.6 h` at `N_dev = 54`). Adding an in-process multi-preset `dev` sweep mode (and, if cross-session `dev` reuse is desired, an opt-in pixel-SHA256 cache under git-ignored `data/private/` **hard-disabled at `--tier E2` and `--split test`**) cuts dev sweep wall time by **`~2.8x-3.1x`** (`Identical` CER outputs, high confidence, `A-004`).

---

## 1. Variables, Realistic Ranges, and Asymptotic vs Constant-Factor Regimes

- **Machine & stack** `[Verified at docs/project/ENVIRONMENT.md:77]`: Windows 10 Home, i7-11370H (4C/8T CPU-only), 16 GB RAM, conda `findsee`, `paddlepaddle==3.3.1`, `paddleocr==3.7.0` (`paddlex==3.7.2`, `enable_mkldnn=False`).
- **Workload parameters** `[Verified at docs/project/MODE2_EVAL_BRIEF.md:29-59, eval/eval_mode2_ocr.py:61-75]`:
  - `N`: photos in selected split — E0 fixture `N = 6`; real `B-12` dev pilot `N_dev = 12..24` (`S = 2..4` sessions); full `60%` dev split `N_dev ~= 54..72` (`S_dev >= 9`); confirmatory held-out test `N_test ~= 48..60` (`S_test >= 6`); total manifest rows `N_all = N_dev + N_test ~= 90..130`.
  - `P_work`: working pixels per image after `_resize_to_working_size(..., 1280)` (`eval_mode2_ocr.py:271-287,582`) — `<= 1280 x 960 = 1,228,800` px (`1280 x 720 = 921,600` px for 16:9).
  - `C`: simulated conditions `in {1, 2}` (`"amd"`, `"cataract"`).
  - `K` / `V`: denoiser variants `K in {2, 3}` (`median`, `bilateral`, optional `nlm`); total one-factor dev preset variants `V ~= 6` on `amd` and `V ~= 5` on `cataract` (`MODE2_EVAL_BRIEF.md:52-58`).
  - `L`: normalized zh-TW reference/hypothesis character count (`nfkc_no_whitespace`, `eval/ocr.py:274-275`) — `L in [10, 300]` (`L = 10..12` on E0 synth cards; `L ~= 40..180` typical drug bag/slip; `L = 300` upper bound).

| Component (`file:line`) | Time Complexity (as implemented) | Peak Live Auxiliary Space | Realistic Unit Cost on i7-11370H | Share of 1-Preset `N=50` Run |
|---|---|---|---:|---:|
| `validate_manifest` + `load_manifest` (`eval_mode2_ocr.py:355-389`, `manifest.py:539-591`) | `O(N_all * B_raw)` (reads CSV `3x` incl. `main:945`; reads **all `N_all` dev+test files `2x`** for EXIF + SHA-256) | `O(max B_raw)` (`read_bytes()` per file in `has_image_exif`, `~3-8 MiB`) | `~8-20 ms/file` (`~0.8-2.0 s` for `N_all=100`) `[Derived]` | `< 0.4%` |
| `_decode_image` + `_resize_to_working_size` (`eval_mode2_ocr.py:271-287,392-407,575-582`) | `O(N * P_raw)` per CLI run | `1` raw + `1` working BGR frame (`~36 + 3.5 MiB` freed each row) | `~10-30 ms/photo` (`~0.5-1.5 s` for `N=50`) `[Derived]` | `< 0.3%` |
| `enhance(original, chosen)` (`pipeline.py:333-386`, `eval_mode2_ocr.py:617`) | `O(N * V * (P_work / z^2 + P_work))` (`nlm`: `441` patch shifts on `P_work / z^2`) | `~18-24 MiB` transient per call (`P-1` §2) | Fast: `15-25 ms`; `nlm`: `650-764 ms` `[Measured: 234000Z, 234201Z]` | Fast `< 0.3%`; `nlm` `~5-9%` |
| `simulate(img, cond, "v1")` (`eval/simulate.py:132-285`, `eval_mode2_ocr.py:596,617`) | `O(N * (1 + V) * P_work)` (`float32` blur + `sqrt` radial grid in `amd`) | `~35-45 MiB` transient `float32` `(H, W, 3)` arrays | `~12-28 ms/call` (`~1.2-2.8 s` per `100` calls) `[Derived]` | `< 0.4%` |
| `PaddleOCR` cold init (`eval/ocr.py:166-215`) | `O(1)` per Python process (cached in `_OCR_INSTANCES[lang]`) | `~350-650 MiB` resident (det + orientation cls + `chinese_cht` rec models) | **`~5-15 s` per CLI invocation** `[Estimated from Round 3/6 logs; unmeasured in isolation]` | `1-3%` (`1` run) / **`10-15%` (`12` CLI runs)** |
| `read_text` warm CPU (`eval/ocr.py:253-269`) | `O(N_ocr * (P_work + B_lines * W_line))` (`3` neural nets/call, `enable_mkldnn=False`) | `~80-200 MiB` activation tensors per call | **`~3,000-7,000 ms/call`** `[Estimated: 20261129T174212Z -> 174846Z = 394 s; unmeasured per arm]` | **`96% - 99%`** |
| `compute_cer_details` (`eval/ocr.py:358-382`) | `O(L_ref * L_hyp)` time; `O(L_hyp)` live row space (`L_ref` transient `list`s) | `< 8 KiB` (`301` Python `int`s) | `L=12`: `~0.02 ms`; `L=80`: `~0.8 ms`; `L=300`: `~12 ms` `[Derived]` | **`< 0.05%` (`< 2 s` worst-case)** |
| `summarize_by_session` + `dev_pilot.py` LOO (`eval_mode2_ocr.py:423-545`, `dev_pilot.py:597-925`) | `O(N)` summary; `O(S * N)` leave-one-session-out (`S <= 15`, `N <= 100`) | `< 1 MiB` | `< 2 ms` total `[Derived]` | `< 0.001%` |

- **Where asymptotic order misleads** `[Derived]`: Asymptotically, `compute_cer_details` is quadratic `O(L^2)` while image operations are linear `O(P_work)`. At FindSee's domain `L <= 300` (`L^2 <= 90,000` CPython integer ops ~= `10-15 ms`) vs `P_work ~= 10^6` pixels through three unaccelerated FP32 convnets (`~4,000 ms`), the constant factor gap is **`~300,000x per unit`**. `O(L^2)` edit distance would not rival a single `read_text()` call until **`L ~= 5,500-6,500` characters** (`~20x` beyond any drug bag or menu).

---

## 2. Cache Inventory, Dev Sweep Waste, and Safe Reuse Rules

### 2.1 What is cached vs recomputed today `[Verified at line]`

1. **Model instance cache (`eval/ocr.py:48,179-214`)**: `_OCR_INSTANCES[lang]` caches `PaddleOCR` **within one Python process** (`100%` hit rate after photo 1 arm 1), but **evicts on process exit**. Every single-preset CLI override (`--zoom`, `--clahe-clip`, `--display`, `--blue-gain`, `--sharpen`) spawns a new process and pays cold model load again.
2. **Within-call baseline reuse (`eval/eval_mode2_ocr.py:570-604`)**: `_evaluate_presets` computes `original` and `original_sim` once per photo across `variants`, reducing `--denoisers median,bilateral,nlm` (`K = 3`) from `3*3*N = 9N` to `(2 + 3)*N = 5N` OCR calls (`44.4%` saved).
3. **Cross-sweep waste on `MODE2_EVAL_BRIEF.md` §3 (`52-58`)** `[Derived, simulated in advisor/gemini/tmp/probe_p5_eval_ocr_profile.py]`:
   - `eval_mode2_ocr.py:836-845` exposes **only `--denoisers`** as a multi-variant flag; `--zoom`, `--clahe-clip`, `--display`, `--sharpen`, and `--blue-gain` accept **only a single scalar**.
   - Executing the brief's pre-freeze dev comparisons (`AMD`: `median` vs `bilateral`, `zoom` `2x` vs `3x`, `clahe_clip` `2.0` vs `3.0`, `display` `plain` vs `binary_dark`; `Cataract`: `median` vs `bilateral`, `zoom` `1x` vs `2x`, `blue_gain` `1.0` vs `1.3`) requires **12 CLI invocations** (`2` two-denoiser sweeps + `10` single-preset runs):
     - **Today**: `2 * 4N + 10 * 3N = 38 * N` OCR calls (`912` calls at `N=24` -> **`~46-106 min`** at `3-7 s/call`; `2,052` calls at `N=54` -> **`~1.7-4.0 hours`**) + `12` cold loads! Notice Round 6 `ocr_ablations_e0.json` already paid this exact `5 * 3N = 15N` penalty on `N = 6`.
     - **True unique OCR images per photo**: `1` `original` (shared across *both* `amd` and `cataract`!) + `2` `original_sim` (`amd`, `cataract`) + `5` unique `amd` `enhanced_sim` presets (since `zoom=3.0`, `clahe_clip=2.0`, and `display=binary_dark` all repeat the base preset!) + `5` unique `cataract` `enhanced_sim` presets = **`13 * N` OCR calls** (`312` at `N=24`; `702` at `N=54`) -> **`65.8%` cache hit rate (`2.92x` fewer OCR calls)** + `1` cold load instead of `12`!
4. **Confirmatory E2 cost (`--split test --tier E2 --write-record`)**: Only `2` frozen runs (`amd` and `cataract`), `3 * N_test` calls each = `6 * 50 = 300` OCR calls total (`~15-35 min` one-time total). E2 needs **zero** cross-run caching.

### 2.2 Exact Cache Keys, Stale-Hit Risk, `DATA_POLICY.md`, and E2 Gate Rules

- **Why config-tuple caching is UNSAFE (stale-hit correctness hazard)**: Keying a persistent cache by `(file_sha256, arm, condition, preset_dict)` silently returns **stale wrong CERs with no error** if `src/findsee/mode2/pipeline.py` (e.g. `ADAPTIVE_C`) or `eval/simulate.py` changes without bumping `simulate_version`.
- **Safe content-addressed key (`Identical` output)**: Hash the **exact BGR input array passed to `read_text()`** plus the OCR runtime identity:
  `K_ocr = sha256("v1" || ocr_engine_spec || paddleocr_ver || paddle_ver || ctor_flags || H,W,C,dtype || contiguous_bgr_bytes)`.
  - Hashing `1280x720x3` (`2.64 MiB`) in OpenSSL `hashlib.sha256` costs **`~2-4 ms`** vs **`~3,000-7,000 ms`** for `read_text()` (`> 1,000x` cheaper).
  - Any 1-bit change in decode, `working_max_side` downscale, `enhance()`, or `simulate()` produces a new pixel digest and invalidates automatically; conversely, `original` across `amd`/`cataract`, `original_sim` across one-factor sweeps, and identical `Preset` parameter tuples (ignoring `Preset.name`) hit with **zero cross-configuration leakage**.
- **Privacy & E2 protocol guardrails** `[Verified at docs/project/DATA_POLICY.md:12-15,29-34, EVALUATION_PROTOCOL.md:75-79]`:
  1. **Preferred primary solution (zero disk cache, zero `DATA_POLICY` surface)**: Extend `eval_mode2_ocr.py` (`dev` / `E0`/`E1` only) with a multi-variant batch flag (e.g. `--sweep-json` or comma-separated `--zooms` / `--clahe-clips` / `--displays` / `--blue-gains`, plus an in-memory `dict[pixel_sha256, str]` inside `_evaluate_presets` cleared after each photo!). Stores **zero OCR text on disk**, eliminates duplicate `Preset` evaluations and baseline recomputations in one process, and leaves `E2` completely untouched.
  2. **Optional cross-invocation `dev` disk cache (`Decision: USER` for `DATA_POLICY.md`)**: Because cached OCR strings from real `data/raw/` drug bags can contain clinical text (`A-004`), any persistent `--ocr-cache-dir` MUST (a) require explicit user approval, (b) resolve strictly inside git-ignored `data/private/` (`ensure_safe_derived_output`), and (c) raise `parser.error` if combined with `--split test` or `--tier E2`.

---

## 3. Proposals and Measurement Probe (`A-004`)

1. **Run `probe_p5_eval_ocr_profile.py` first (`A-004`)**:
   - Command: `conda run -n findsee --no-capture-output python advisor/gemini/tmp/probe_p5_eval_ocr_profile.py` (uses committed `tests/fixtures/mode2_zh_synth/manifest.csv`, writes zero files; pass `--skip-paddle` for `< 2 s` non-OCR check).
   - Measures: `PaddleOCR` cold init (`ms`), `paddle.get_num_threads()`, warm `read_text` `median_ms`/`p90_ms` per arm, `compute_cer_details` for `L = 10..300`, `pixel_sha256` key time, and `MODE2_EVAL_BRIEF` §3 call reduction (`38N -> 13N`).
   - **Pre-registered decision rule**: If warm `read_text` `median_ms >= 500 ms` (expected `~3,000-7,000 ms`), implement Proposal P5-A before `B-12` dev tuning begins.
2. **Proposal P5-A — In-memory multi-variant `dev` sweep + per-photo pixel-digest memo in `eval/eval_mode2_ocr.py`**:
   - **Equivalence class**: **`Identical`** — produces bit-for-bit identical `cer_*`, `edit_distance_*`, `paired_diff`, and `session_summary` dicts as separate `evaluate_preset` calls, while adding zero-PII `timing_ms` (`manifest_load_ms`, `ocr_cold_init_ms`, `ocr_calls`, `ocr_cache_hits`, `total_ms`) to stdout/record `config` or `metrics`.
   - **Output-pinning test first**: In `tests/eval/test_eval_mode2_ocr.py`, assert that evaluating `[preset_a, preset_b, preset_a_renamed]` in one batch yields byte-identical result dicts to three standalone `evaluate_preset` calls while invoking the injected `ocr_backend` **at most `4 * N` times** (not `9 * N`), and assert `--tier E2` / `--split test` rejects sweep flags (`A-002` gate preserved).
   - **Predicted gain**: Cuts a 12-step `B-12` dev sweep from `38N` to `13N-14N` OCR calls and `12 -> 1-2` cold loads (**`~63%-66%` wall-time reduction**: saves `~30-70 min` at `N=24`, `~1.1-2.6 h` at `N=54`).
   - **Cost of change**: `~55-75` lines in `eval/eval_mode2_ocr.py`, `~30` lines of unit tests; zero new dependencies, zero `DATA_POLICY.md` risk.

---

## 4. Not Worth Doing

1. **Replacing pure-Python Wagner-Fischer DP (`eval/ocr.py:358-382`) with `rapidfuzz` / Cython / Myers bit-parallel DP**: Saves `< 2 s` across an entire `150`-arm `L=300` run (`< 0.2%` of runtime) while adding a third-party dependency (`Decision: USER`).
2. **Caching `_simulate_amd` radial `alpha` masks (`eval/simulate.py:212-230`)**: Saves `~10-15 ms/call` (`~1-1.5 s` per `50`-photo run, `< 0.2%`), and `simulate()` is never called on the live camera path.
3. **Deduplicating `enhance()` across `--blocks 21,31,45` in `eval/binary_probe.py:874-893` or double `enhance()` in `eval/mode2_diagnostics.py:371,385`**: Saves `~160 ms/photo` on fast denoisers across the `2` planned `A-007` dev photos (`0.32 s` total).
4. **Streaming JPEG APP1 header-only reads in `eval/manifest.py:141` (`has_image_exif`)**: Replacing `file_path.read_bytes()` with a 64 KiB marker reader saves `~0.3-0.8 s` per `100`-photo validation (`< 0.1%` of an OCR run). Keep in mind only if `N_all` grows past `1,000` photos.

---

## 5. Self-Critique

- **Least trusted number**: Per-call warm CPU `read_text()` latency (`~3-7 s/call`), because existing E0 OCR records (`20261129T174212Z`, `174846Z`) logged no timing fields and `394 s` between record IDs includes command-dispatch gap and pre-`C6` `54`-call overhead. `probe_p5_eval_ocr_profile.py` resolves this directly on the 6 committed fixtures.
- **Assumption that would reverse the ranking**: Two effects could shift priorities: (a) dense multi-line real `B-12` drug bags (`10-20` text boxes/photo vs `3` lines on E0 fixtures) scale `PaddleOCR`'s orientation + recognition stages linearly with detected line count `B_lines`, making `read_text()` **even slower** (`~8-15 s/photo`, strengthening P5-A further!); (b) if `paddle.get_num_threads()` defaults to `1` under `enable_mkldnn=False`, tuning CPU thread count (if verified output-equivalent) could yield an orthogonal `2x-3x` speedup on every uncached call too (`probe_p5` logs `paddle_num_threads` to check).
- **What to measure next**: MAIN runs `advisor/gemini/tmp/probe_p5_eval_ocr_profile.py` in conda `findsee` (`A-004`).

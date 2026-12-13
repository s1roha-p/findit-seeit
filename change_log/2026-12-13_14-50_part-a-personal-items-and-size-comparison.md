# 2026-12-13 14:50Z — Part A Personal Item Registration (`My Items`) & Four-Size (`S/M/L/X`) E0 Comparison

- **Session / Claim:** `A-20261213T1430Z-codex-b187` (started by Codex MAIN, transferred to Gemini MAIN lead on `part-a/mode1`, following `40dffd4`).
- **Scope:** Completed local personal-item registration across the seven canonical categories (`My Items / 我的物品`), hardened feature geometry & UI/DB edge cases, finished the E0 four-size (`S/M/L/X` × `640/960/1280`) + rotation + ensemble comparison, kept **Small Fused** as the temporary web demo default (no L/X deployment), and kept all scratch (`work/tmp/`) and git-ignored weights (`models/`) out of Git.

---

## 1. Named Personal-Item Registration & Visual Search (`My Items / 我的物品`)

### Files
- [src/findsee/mode1/memory.py](file:///C:/git/findit-seeit/src/findsee/mode1/memory.py): added `MemoryStore.recent_frames(item, limit=20)` returning retained scenes and all detections for a label (including empty frames so ORB feature matching can still recover textured personal objects).
- [src/findsee/mode1/personal.py](file:///C:/git/findit-seeit/src/findsee/mode1/personal.py): implemented `PersonalItems` (`personal_items` SQLite table storing normalized unique names, category, ORB keypoints/descriptors, and 48×48 Lab color/layout histograms/grids — zero saved reference JPEGs outside Gradio cache, shared with local server users until deletion), `_features`, `_appearance`, `_reference`, `_locate` (RANSAC affine + convex-hull area filter), `_similarity`, and bounded `search()` over the latest 20 frames (up to 3 suggestions).
- [src/findsee/mode1/personal_ui.py](file:///C:/git/findit-seeit/src/findsee/mode1/personal_ui.py), [src/findsee/mode1/ui.py](file:///C:/git/findit-seeit/src/findsee/mode1/ui.py): wired the bilingual **My Items / 我的物品** accordion (register 1–3 close-ups under a canonical category, search retained scenes with boxed previews for manual confirmation, confirm-gated delete leaving scene history intact). Generic Quick Search remains unchanged on the seven canonical labels.
- [README.md](file:///C:/git/findit-seeit/README.md), [README.zh-TW.md](file:///C:/git/findit-seeit/README.zh-TW.md): added bilingual usage and privacy/limitation instructions for **My Items / 我的物品**.
- [tests/mode1/test_personal.py](file:///C:/git/findit-seeit/tests/mode1/test_personal.py): 6 tests covering registration isolation from snapshots/recent_sightings, two-wallet disambiguation & reopen persistence, rotated textured-pattern localization without detector boxes, Gradio UI register/find/delete callbacks, corrupt/missing file skipping across 20-frame cap, and odd-dimension coordinate clamping + post-search corrupt-JPEG UI resilience.

### Gemini MAIN Review & Hardening
- Returned original `(height, width)` from `_features` and clamped `_locate` unscaled bounding boxes strictly inside `(orig_w, orig_h)` with `len(pair) == 2` guarding `knnMatch` pairs.
- Routed `PersonalItems` DB access through `self.store._connect()` (`PRAGMA foreign_keys=ON`), caught `(FileNotFoundError, ValueError, OSError)` on snapshot reads in both `personal.py` and `personal_ui.py`, clamped preview rectangle bounds, and logged `sqlite3.Error` cleanly without leaking server paths.

### Verification (`conda` env `findsee`, `FINDSEE_TEST_WORLD=1`)
- Command: `pytest -q --tb=short -p no:cacheprovider tests/mode1 tests/app tests/eval/test_eval_mode1_detect.py tests/eval/test_eval_mode1_lastseen.py` (with isolated `FINDSEE_DATA_DIR`, `YOLO_OFFLINE=True`).
- Result: **`396 passed, 1 warning in 49.22s`** (one `torch.jit.load` deprecation warning).
- Hygiene: `PY_NON_ASCII: []`, `MD_BOM: []`, `ZH_TW_SIMP: []`, `git diff --check` exit `0`.

---

## 2. Four-Size (`S/M/L/X` × `640/960/1280`) & Ensemble E0 Comparison

Paired offline E0 evaluation across `yolov8s/m/l/x-worldv2.pt` (all SHA-256 verified) under the production fused path (`floor = 0.02`, operating threshold `0.30`, top-12 CLIP batch per frame, CPU Windows i7-11370H, conda `findsee`). Note: timings are approximate (concurrent development load) and `peak` is cumulative process working set (MiB) after all 4 orientations per `(model, size)`.

### 2.1 Single-Scale Unrotated (`-0`) & Rotation Sensitivity (`rotap`)
Evaluation sets: **9 public web photos (`12` annotated objects)** and **3 synthetic fixtures (`4` annotated objects)**, 1 session each (`rotap` = mean web micro AP50 over 0°/90°/180°/270°; rotations are dependent perturbations of the same photos, never independent samples). Zero labeled `keys`, `wallet`, or `medicine bag` (`drug_bag`) instances exist in either fixture set.

| Model × Size | Web micro AP50 | Web macro AP50 | Web TP / FP (R @ `0.30`) | Synth TP / FP | Rot mean AP (`rotap`) | CPU med / p90 (s) | Cumul. peak (MiB) |
|---|---:|---:|---|---:|---:|---:|---:|
| `s640` | `0.8869` | `0.9389` | `10 / 1` (`0.833`) | `3 / 0` | `0.6482` | `0.312 / 0.515` | `1899` |
| `s960` | `0.7754` | `0.8746` | `8 / 5` (`0.667`) | `1 / 0` | `0.5149` | `0.550 / 0.856` | `1899` |
| `s1280` | `0.5700` | `0.5451` | `7 / 13` (`0.583`) | `0 / 0` | `0.3678` | `0.735 / 1.193` | `1899` |
| `m640` | `0.8963` | `0.9583` | `9 / 0` (`0.750`) | `3 / 0` | `0.7780` | `0.428 / 0.609` | `1816` |
| `m960` | `0.8875` | `0.9545` | `7 / 1` (`0.583`) | `2 / 0` | `0.7080` | `0.774 / 0.961` | `1816` |
| `m1280` | `0.5718` | `0.7604` | `7 / 4` (`0.583`) | `2 / 0` | `0.5246` | `2.061 / 2.440` | `1816` |
| `l640` | `0.9038` | `0.9514` | `10 / 0` (`0.833`) | `4 / 0` | `0.7210` | `0.733 / 0.931` | `1817` |
| `l960` | `0.8912` | `0.9514` | `9 / 1` (`0.750`) | `3 / 1` | `0.7377` | `1.458 / 1.886` | `1817` |
| `l1280` | `0.6814` | `0.6729` | `8 / 3` (`0.667`) | `3 / 0` | `0.5552` | `2.181 / 2.673` | `1817` |
| `x640` | `0.8843` | `0.9464` | `10 / 2` (`0.833`) | `4 / 0` | `0.7836` | `1.038 / 1.403` | `2235` |
| `x960` | `0.8644` | `0.8139` | `11 / 3` (`0.917`) | `4 / 0` | `0.7910` | `1.752 / 2.410` | `2235` |
| `x1280` | `0.5925` | `0.6354` | `6 / 6` (`0.500`) | `2 / 0` | `0.6171` | `3.074 / 4.439` | `2424` |

### 2.2 Per-Angle Breakdown & Simulated Rotation / Two-Model Ensembles
Simulated from cached single-run predictions (`rot-max`/`rot-average`, `s+l`/`s+x` `max`/`average`/`fallback` at `IoU > 0.5`); ensemble memory and latency were not measured directly:

- **Per-angle web micro AP50 (`0° / 90° / 180° / 270°`) & rotation ensembles (`rot-max`, `rot-average`):**
  - `s640`: `0.8869 / 0.3973 / 0.7292 / 0.5792` -> `rot-max 0.8098` (`10/15`, syn `3/1`), `rot-avg 0.7550` (`7/3`, syn `2/0`).
  - `m640`: `0.8963 / 0.7047 / 0.7500 / 0.7612` -> `rot-max 0.8576` (`10/4`, syn `3/1`), `rot-avg 0.8716` (`8/0`, syn `1/0`).
  - `l640`: `0.9038 / 0.5833 / 0.6470 / 0.7500` -> `rot-max 0.9167` (`11/0`, syn `3/1`), `rot-avg 0.9097` (`8/0`, syn `3/1`).
  - `x640`: `0.8843 / 0.7500 / 0.6667 / 0.8333` -> `rot-max 0.9667` (`11/2`, syn `3/1`), `rot-avg 0.9167` (`9/0`, syn `3/1`).
  - `x960`: `0.8644 / 0.7500 / 0.7324 / 0.8174` -> `rot-max 0.8669` (`11/5`, syn `3/1`), `rot-avg 0.8796` (`9/0`, syn `3/1`).
- **Simulated cross-model ensembles on `-0` (`max` / `average` / `fallback`):**
  - `s+l640`: `max 0.9097` (`11/1`, syn `4/0`), `avg 0.9021` (`9/1`, syn `4/0`), `fallback 0.8869` (`10/1`, syn `4/0`).
  - `s+x640`: `max 0.9552` (`11/2`, syn `4/0`), `avg 0.9367` (`10/1`, syn `4/0`), `fallback 0.8797` (`10/2`, syn `4/0`).
  - `s+l960`: `max 0.8145` (`10/5`, syn `3/1`), `avg 0.8654` (`9/2`, syn `2/0`), `fallback 0.7782` (`9/5`, syn `3/1`).
  - `s+x960`: `max 0.8205` (`11/6`, syn `4/0`), `avg 0.8508` (`10/3`, syn `3/0`), `fallback 0.7667` (`9/6`, syn `4/0`).
  - `s+l1280`: `max 0.6194` (`8/15`, syn `3/0`), `avg 0.6234` (`6/8`, syn `0/0`), `fallback 0.5671` (`7/14`, syn `3/0`).
  - `s+x1280`: `max 0.6156` (`7/18`, syn `2/0`), `avg 0.6107` (`6/7`, syn `1/0`), `fallback 0.5595` (`7/16`, syn `2/0`).

### 2.3 Takeaway & Limitations
- At `640`, `s640` remains the best default for interactive CPU demos (`0.312 s` median, `0.8869` web AP50, `10/1`), while `l640` improves precision (`0.9038`, `10/0`, synth `4/0`) at ~2.3× CPU latency (`0.733 s`), and `x` improves rotation robustness (`rotap 0.7836/0.7910` vs `s640 0.6482`) at 3.3–5.6× CPU latency (`1.04–1.75 s`) and `~2.2–2.4 GiB` peak working set.
- Scaling single-pass resolution to `1280` degrades web AP50 across **all** four model sizes (`0.57–0.68`) and multiplies FPs.
- **No deployment change:** Small Fused stays default (`python -m findsee.app`); L/X and ensembles are not deployed pending real consented `B-01` dev photos covering all 7 items.

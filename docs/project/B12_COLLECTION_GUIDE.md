# B-12 Field Collection & Manifest Guide (Mode 2 Real-World Text Set)

This guide is the practical field handbook for collecting real-world Mode 2 text photos (`B-12`), redacting personal information before pressing the shutter, building the write-once split manifest with [`scripts/build_manifest.py`](../../scripts/build_manifest.py), and running the dev-pilot and evaluation workflow.

It implements the rules in [`DATA_POLICY.md`](DATA_POLICY.md), [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md), and [`MODE2_EVAL_BRIEF.md`](MODE2_EVAL_BRIEF.md). See [`MODE2_DEMO_GUIDE.md`](MODE2_DEMO_GUIDE.md) for live demo setup and [`work/BACKLOG.md`](../../work/BACKLOG.md) for current task status.

---

## 1. Target Document Types & Physical Redaction Checklist

Collect realistic everyday text surfaces that low-vision users struggle to read. Record each photo's category in the `doc_type` column using one of the five allowed values:

| `doc_type` | Examples | Notes |
|---|---|---|
| `drug_bag` | Pharmacy prescription envelopes, clinic medicine packets | Prefer printed mock-ups with realistic fonts and layouts; redact all patient/clinic identifiers physically before capture |
| `appointment_slip` | Hospital/clinic follow-up slips, queue tickets | Cover patient, chart, and barcode fields physically before capture |
| `menu` | Restaurant menus, drink boards, café table cards | Natural indoor lighting and varied paper/laminate textures |
| `price_tag` | Supermarket shelf tags, convenience-store labels, receipts without personal/card info | Great source of `small` and `medium` print |
| `other` | Household labels, appliance panels, transit timetables | Use only when none of the four primary types fits |

> **Medication safety (`DATA_POLICY.md`):** Mode 2 makes text easier to see; it does not interpret prescriptions. Any OCR read-out in the app carries the label 「僅供參考，以藥師說明為準」 and is never presented as a dosage instruction.

### Mandatory Physical Redaction Checklist (Before Pressing the Shutter)

Every personal field must be **physically covered** (with opaque paper, sticky notes, or tape) **before** taking the photo. Do not rely on post-hoc digital blurring. Check every item below before setting `redacted_checked` to `yes`:

- [ ] **Patient / recipient name** covered completely
- [ ] **National ID / health insurance ID number** covered completely
- [ ] **Date of birth** covered completely
- [ ] **Medical chart / record number** covered completely
- [ ] **Phone number and home address** covered completely
- [ ] **Personal barcodes or QR codes** that encode patient/account identifiers covered completely
- [ ] **No unconsented bystanders or faces** visible anywhere in the frame (crop or retake immediately)

`scripts/build_manifest.py build` **blocks any row** whose `redacted_checked` value is not `yes` (case-insensitive).

---

## 2. Consent, Privacy & Storage Rules

Follow [`DATA_POLICY.md`](DATA_POLICY.md) strictly:

- **Who may be photographed / recorded:** Photos must be taken in a team member's own home or a staged desk/shelf scene by a member who lives there or with the resident's **spoken consent**. Never capture a non-consenting person's face.
- **Coded consent & neutral identifiers (`A-004`):** Fill the `consent` column with one of the three policy codes (`self`, `resident-spoken`, or `mockup`) while keeping full participant names/dates off-repository in the private consent log. Use neutral lowercase ASCII `session` IDs (`^[a-z0-9][a-z0-9_-]*$`) and neutral ASCII relative filenames (`^[A-Za-z0-9][A-Za-z0-9._-]*$`).
- **Strip EXIF/GPS before hashing (`A-005`):** Always sanitize raw camera photos (`scripts/build_manifest.py sanitize`) to bake pixel orientation and strip EXIF/GPS/XMP metadata before running `init-labels` or `build`. Validators reject raw images carrying EXIF/XMP metadata.
- **Where files live:**
  - `data/raw/<session>/` holds sanitized original photos and is **git-ignored** — never commit raw photos to git. Share raw photos and private sidecars between teammates via the team's private drive only.
  - `data/private/` holds `--ground-truth-sidecar` JSON files (required for real non-mockup `drug_bag` ground truth, leaving only `sha256:<64hex>` in `split.csv`) and any derived visual images created from `data/raw/` (`ensure_safe_derived_output`, `A-007`).
  - `data/manifests/split.csv` holds the write-once 7-column manifest (`file, session, split, sha256, consent, size_band, ground_truth` plus optional metadata) and **is** tracked in git once verified.
  - `scripts/build_manifest.py` never writes under `data/` automatically; you always pass `--output` explicitly, and CLI JSON output never prints `ground_truth` or `consent` strings.
- **Consent withdrawal:** If any member or volunteer withdraws consent, delete their files from `data/raw/`, `data/private/`, and the private drive, remove their rows in a new versioned manifest (`split_v2.csv`), mark affected result records as superseded with a new record, and log the action in `PROGRESS.md`.

---

## 3. Font-Size Bands & Center-Crop Framing (`target_in_crop`)

### Three Font-Size Bands (`size_band`)

Every photo must be labelled with exactly one `size_band` value (`small`, `medium`, or `large`):

- **`small`**: Fine print that becomes hard to read under blur or low contrast (e.g., drug-bag dosage warnings, fine ingredient/price sub-lines, small clinic notes).
- **`medium`**: Standard body text (e.g., main medication name/instructions, menu item names, standard appointment details).
- **`large`**: Headings, prices, aisle/menu titles, or bold high-visibility labels.

Type the exact visible target text once into `ground_truth` (UTF-8, matching the screen/card line reading order top-to-bottom). OCR scoring defaults to `--cer-normalization nfkc_no_whitespace` so full-width and half-width punctuation/digits normalize consistently (`A-009`), and you should review `cer_original` on `dev` only to catch ground-truth transcription mistakes. Avoid leaving `ground_truth` blank or punctuation-only, because an empty normalized reference yields `null` (`empty_normalized_reference`) rather than a valid CER score (`MODE2_EVAL_BRIEF.md` §1).

### Framing for Center-Crop Retention (`target_in_crop` & optional `target_box`)

Mode 2 enlargement (`1x` / `2x` / `3x`) zooms into the **center** of the frame (`eval/mode2_diagnostics.py` / `eval/dev_pilot.py`). If the target text sits near an edge or corner, `2x` or `3x` zoom will clip it out of the enhanced image.

- **Field framing rule:** Center the target text block in the middle third of the camera frame, hold the camera roughly parallel to the surface to minimize perspective skew, and avoid harsh specular glare.
- **Record `target_box` / `target_in_crop`:** Prefer annotating `target_box` (`"x1,y1,x2,y2"` in source pixels) so `eval/eval_mode2_ocr.py` derives `target_in_crop` geometrically for each preset zoom (`2x` vs `3x`, `A-011`). You can also set manual `target_in_crop` (`true` / `false` / `unknown`); `eval/dev_pilot.py` Rule 1 requires resolving `unknown` flags before variance-based allocation.

---

## 4. Session Independence & Collection Allocation Plan

### What Counts as One Independent Session (`session`)

Per [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md) §2:

> **1 room + 1 day + 1 person = 1 session**

Organize raw photos into one depth-1 folder per session under `data/raw/`, using a clear, collision-free folder name such as `s01_20261202_roomA_m1`:

```text
data/raw/
  s01_20261202_roomA_m1/
    img_001.jpg
    img_002.jpg
    ...
  s02_20261203_roomB_m2/
    img_001.jpg
    ...
```

- Splitting is performed **by session**, never by individual photo, so near-duplicate shots of the same scene never leak across `dev` and `test`.
- Do **not** copy the same photo file into two sessions: `scripts/build_manifest.py` blocks identical SHA-256 content hashes across `dev` and `test` unconditionally (and blocks within-split duplicates by default).

### Phased Collection Target (`MODE2_EVAL_BRIEF.md` §2)

1. **Phase 1 — Real `dev` Pilot (`S = 2 -> 4` dev sessions, `A-009` / `T-7`):**
   - Start with **`S = 2` independent `dev` sessions**, each containing a **balanced layout of `2` distinct valid photos per size band** (`small`, `medium`, `large`) = **`6` photos/session (`12` dev photos at `S = 2`, up to `24` at `S = 4`)**.
   - Run `eval/dev_pilot.py` after `S = 2`, `3`, and `4` to follow the frozen 7-row stop/go decision lookup table (reconcile coverage -> fix framing/crop loss -> complete balanced cells -> audit small-band floor -> add new session vs add small-band photo).
2. **Phase 2 — Confirmatory Held-Out `test` Set (`S >= 6` complete test sessions, `A-006`):**
   - Maintain an approximate **`60% dev / 40% test`** session split (`>= 15` total independent sessions overall) so at least **`S >= 6` complete held-out `test` sessions** (each having `>= 1` valid photo in every band: `small`, `medium`, `large`) are reserved for the confirmatory `6/6` AMD sign test (`MODE2_EVAL_BRIEF.md` §1).
   - **Keep `test` sealed:** Do not tune presets, thresholds, or prompts on `test` photos. Open `test` once only after presets are frozen.
   - **Write-once `split.csv`:** Once `data/manifests/split.csv` is created, never overwrite it. Any later dataset revision must write a new file (e.g. `data/manifests/split_v2.csv`) and produce new evaluation records.

---

## 5. End-to-End PowerShell Workflow (Windows, `conda` env `findsee`)

Run all commands from the repository root (`C:\git\findit-seeit`) with the project conda environment active:

```powershell
conda activate findsee
```

### Step 0.5: Strip EXIF/GPS Metadata & Apply Orientation (`sanitize`, `A-005`)

Before hashing or labeling camera photos, re-encode every raw image with EXIF/GPS/XMP stripped and orientation tags baked into pixels:

```powershell
python scripts/build_manifest.py sanitize `
  --input-dir work/tmp/unsanitized_raw `
  --output-dir data/raw
```

### Step 1: Discover Raw Photos & Generate the Labels Worksheet (`init-labels`)

Scans `data/raw/<session>/`, verifies every image decodes cleanly with Pillow, computes SHA-256 digests, reports any exact duplicate hashes, and writes a clean UTF-8 CSV template:

```powershell
python scripts/build_manifest.py init-labels `
  --raw-dir data/raw `
  --output work/tmp/b12_labels.csv
```

*(If you are testing a single flat folder without `<session>/` subdirectories, pass `--default-session s01_20261202_roomA_m1`. Pass `--overwrite` only when regenerating a draft labels template.)*

### Step 2: Fill In the Labels CSV

Open `work/tmp/b12_labels.csv` in a UTF-8 editor or Excel (UTF-8 BOM is handled automatically by `build`) and fill in every row:

- `consent` — coded provenance value: `self`, `resident-spoken`, or `mockup` (required, `A-004`)
- `size_band` — `small`, `medium`, or `large` (required)
- `ground_truth` — exact visible target text (required, non-empty; use `--ground-truth-sidecar` in `build` when `doc_type=drug_bag` with real photos)
- `doc_type` — `drug_bag`, `appointment_slip`, `menu`, `price_tag`, or `other` (recommended)
- `redacted_checked` — `yes` **only after** verifying every personal field is physically covered (required)
- `target_in_crop` — `true`, `false`, or `unknown` (recommended for `eval/dev_pilot.py`)
- `target_box` — optional pixel bounding box `"x1,y1,x2,y2"` in source coordinates for per-zoom crop geometry (`A-011`)
- `notes` — optional capture notes (lighting, surface glare, etc.)

Do **not** edit `file`, `session`, or `sha256` unless you re-run `init-labels` after moving/replacing a file.

### Step 3: Build the Write-Once Split Manifest (`build`)

Validates redaction, coded consent, neutral ASCII paths, EXIF-free files, Pillow decoding, SHA-256 integrity, and cross-split duplicate blocking, assigns deterministic session splits (`--dev-ratio 0.6 --seed 0`; pass `--pinned-dev` to keep existing pilot dev sessions pinned when adding new sessions, `A-008`), writes `data/manifests/split.csv` once, and prints a zero-PII readiness JSON summary:

```powershell
python scripts/build_manifest.py build `
  --labels work/tmp/b12_labels.csv `
  --raw-dir data/raw `
  --output data/manifests/split.csv `
  --dev-ratio 0.6 `
  --seed 0
```

For non-mockup `drug_bag` photos, also pass `--ground-truth-sidecar data/private/gt_sidecar.json` so plaintext references stay in `data/private/` (`A-004`). If `data/manifests/split.csv` already exists, `build` refuses to overwrite it (`FileExistsError`). For a revised split, write to `data/manifests/split_v2.csv`.

### Step 4: Audit Dev Pilot & Confirmatory Test Readiness (`check-readiness`)

Re-validates the manifest and checks whether `pilot_ready` (`>= 2` balanced dev sessions with `>= 2` photos/band and zero cross-split duplicate hashes) and `confirmatory_test_ready` (`>= 6` complete test sessions) are satisfied:

```powershell
python scripts/build_manifest.py check-readiness `
  --manifest data/manifests/split.csv `
  --min-dev-sessions 2 `
  --min-photos-per-dev-cell 2 `
  --min-test-sessions 6
```

### Step 5: Run E1 Mode 2 OCR Evaluation on `dev` (`eval/eval_mode2_ocr.py`)

Run **dev only** while tuning presets (`--split dev`). Keep `--split test` sealed until presets freeze and require a clean git commit plus `--tier E2 --write-record`. Default flags evaluate at working size `--working-max-side 1280` (`A-010`) with `--cer-normalization nfkc_no_whitespace` (`A-009`):

```powershell
python eval/eval_mode2_ocr.py `
  --manifest data/manifests/split.csv `
  --split dev `
  --condition amd `
  --preset amd `
  --tier E1 `
  --write-record

python eval/eval_mode2_ocr.py `
  --manifest data/manifests/split.csv `
  --split dev `
  --condition cataract `
  --preset cataract `
  --tier E1 `
  --write-record
```

`--write-record` saves the JSON record under `work/results/` that Step 6 reads. If you instead compare denoisers in one run (`--denoisers 'median,bilateral'`), the record holds several variants; pass `--variant <key>` to `eval/dev_pilot.py` to pick one.

### Step 6: Run the `A-009` / `T-7` Dev Pilot Stop/Go Audit (`eval/dev_pilot.py`)

Feed the dev manifest and the E1 OCR record produced in Step 5 into `eval/dev_pilot.py` to get the deterministic Row `1..7` collection action (`reconcile_first`, `prioritize_framing`, `complete_balanced_layout`, `audit_small_band_floor`, `prioritize_new_session`, `add_small_band_photo_per_session`, or `continue_next_planned_session` / `stop_pilot_retain_representative_mix`):

```powershell
python eval/dev_pilot.py `
  --input work/results/<your_dev_amd_record>.json `
  --roster data/manifests/split.csv `
  --split dev `
  --variance-model heterogeneous
```

### Step 7: Run Supplemental `binary_dark` Deficit Probes (`eval/binary_probe.py`, `A-007`)

After running the scheduled `A-001` `bilateral` vs `median` comparison on real dev photos, run the zero-write adaptive-threshold deficit probe on the first `2` small-print real AMD dev photos with pre-marked blank-paper and fine-stroke boxes (`MODE2_EVAL_BRIEF.md` §3):

```powershell
python eval/binary_probe.py --help
```

*(Supply the target small-print dev image path, pre-marked `--paper-box` / `--stroke-box` coordinates, and compare `--sharpen 0.75` vs `1.5` and adaptive block sizes `21` / `31` / `45`. Keep module constants `ADAPTIVE_C = 10.0`, `ADAPTIVE_BLOCK_SIZE = 31`, and `PRESETS` frozen unless explicitly approved by the user.)*

### Step 8: Run Paired Human Legibility Evaluation (`eval/legibility.py`, `B-14`)

Generate the 4 counterbalanced reading sheets (`form_a_sim.png`, `form_b_enhanced_sim.png`, `form_b_sim.png`, `form_a_enhanced_sim.png`) and `answer_key.json`, administer them to `R = 6..10` independent readers (target `R = 10` counterbalanced `sim_first` / `enhanced_first` slots), and audit the recorded scores:

```powershell
python eval/legibility.py --help
```

Follow the exact win/tie/loss and missingness rules in [`MODE2_EVAL_BRIEF.md`](MODE2_EVAL_BRIEF.md) §1 (`R = 6..9`: all wins required; `R = 10`: `>= 9/10` strict wins required; record unadministered charts with `status="missing"` and `missing_reason`, never as unreadable).

---

## 6. Quick Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `build` rejects `redacted_checked` | Value is blank or not `yes` | Physically verify all PII fields are covered on the photo, then set `redacted_checked` to `yes` |
| `build` raises `FileExistsError` mentioning `split_v2.csv` | Output manifest already exists (write-once policy) | Never overwrite a frozen split; write to a new filename such as `data/manifests/split_v2.csv` |
| `build` rejects `file` path traversal | `file` is absolute or contains `..` escaping `--raw-dir` | Keep paths relative to `--raw-dir` (e.g. `s01_20261202_roomA_m1/img_001.jpg`) |
| `build` rejects cross-split duplicate SHA-256 | Exact same photo bytes appear in both `dev` and `test` | Remove the duplicate file from one session so dev and test remain strictly disjoint |
| `check-readiness` reports `pilot_ready: false` | Fewer than `2` dev sessions have `>= 2` photos in all 3 bands | Check `deficient_dev_cells` in the JSON output and capture the missing band(s) |
| `check-readiness` warns about `target_in_crop` | Column is absent or has blank/`unknown` entries | Fill `target_in_crop` (`true`/`false`) before running `eval/dev_pilot.py` |

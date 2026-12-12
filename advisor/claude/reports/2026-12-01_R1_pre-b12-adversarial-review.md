# R-1 — Adversarial review before `B-12` collection and the first real E1/E2 runs

- **Role:** Claude Mythos RESEARCH ADVISOR, model `claude-mythos-5-2`. Form: adversarial review, combined with the
  charter's section 6 classes named in the commission (personal data leaving the machine or entering tracked files,
  record and manifest corruption or overwrite, wrong results without an error).
- **Written:** 2026-12-01 UTC, branch `part-d/app-shell`, HEAD `bb90e06`. Source lines are cited as read on that date.
- **Launch state:** `FINDSEE_AGENT_ROLE` was **not set** in this session (the start hook reported `Role: MAIN`). The
  ADVISOR write scope was kept by contract: this pass wrote only under `advisor/claude/`.
- **Commission (as received):** "Perform an Adversarial Review (combined with the relevant §6 critical vulnerability
  classes: PII/personal-data leakage, record/manifest corruption or overwrites, and silent
  format/coordinate/crop/split/OCR/safety bugs) across: (1) `B-12` data, manifest and pilot audit tooling; (2) `R-1`
  Mode 2 pipeline and `eval/` harness; (3) Part D shared contracts and app boundary; (4) saved records and fixtures."
  The commission reached this session through a MAIN agent's thread, not from the user directly; the charter
  (`RESEARCH_ADVISOR.md` sections 2–3) says the user commissions each pass. Entry `A-018` asks the user to confirm it.

## 0. Summary for a teammate

The image pipeline and the colour handling are sound: I found no BGR/RGB, range or box-order error in `enhance`, the
ROI helpers or the Gradio boundary. The problems are around the pipeline, in the parts that decide **which photos are
scored, under what identity, and what gets committed**:

1. The OCR evaluator reads the manifest with its own loader and never calls the validator. A session in both splits, a
   blank consent cell, a duplicate file or a mistyped split value all pass, and a comma typed inside the ground truth
   shortens the reference text without an error (`A-001`).
2. Nothing gates the test split: `--split test` runs with the default tier, with overrides, without a record (`A-002`).
3. Nine of the ten saved records name a commit that does not contain the code or the data their own command used, and
   the two OCR records cite a manifest hash that matches no committed file (`A-003`).
4. Personal data has four open routes into tracked files: free-text consent and real ground truth in the manifest,
   file and session names in records, reader names and free text in legibility records, and EXIF position data in
   shared photos (`A-004`, `A-005`, `A-006`, `A-007`).
5. The split tool can move the pilot's tuned sessions into the test split (`A-008`).
6. In the app, the OCR read-out of a previous image stays on screen after a new image is loaded (`A-012`).

Each can be closed with a small change before the first real photo is taken. `A-001`, `A-006` have reproducers.

## 1. Scope

**Read in full (2026-12-01):** `eval/manifest.py`, `eval/records.py`, `eval/dev_pilot.py`, `eval/eval_mode2_ocr.py`,
`eval/simulate.py`, `eval/ocr.py`; `src/findsee/mode2/{pipeline,presets,roi,safety,cli}.py`;
`src/findsee/{types,config}.py`; `src/findsee/app/{controller,main}.py`; `tests/fixtures/mode2_zh_synth/manifest.csv`;
`EVALUATION_PROTOCOL.md`, `DATA_POLICY.md`, `MODE2_EVAL_BRIEF.md`, `ARCHITECTURE.md`; both advisor ledgers.

**Read in part:** `eval/legibility.py` (lines 596–1385: audit, generate, score; the chart renderer and the legacy
summary were not read line by line); `src/findsee/mode2/live.py` (lines 428–629 and every I/O and resampling call);
`eval/binary_probe.py` (467–651 and the coordinate help text); `eval/mode2_diagnostics.py` (155–207);
`eval/bench_mode2_fps.py` (560–629). Codex reports T-1, T-3, T-6 were searched for overlap, not re-derived.

**Records opened:** `20261129T174212Z_C_mode2-ocr-cataract-denoisers` and
`20261129T174846Z_C_mode2-ocr-amd-denoisers` (both E0, dev split of the synthetic fixture, n = 6, 2 sessions); the
`id`, `git_commit` and `command` fields of all ten records under `work/results/`. No test-split data exists yet; none
was opened.

**Not read:** `tests/` (only file names and three line matches), `eval/mode2_visuals.py`, `eval/bench_mode2_camera.py`,
the installed third-party packages (PaddleOCR, PaddleX, Gradio, OpenCV — outside the project root), `.env` files,
`scripts/build_manifest.py` (claimed on the workboard at 2026-12-01T18:15Z; not present when this pass read
`scripts/`). Parts A and B do not exist.

**Not run:** no project script, test, evaluation, model, app, install or download. The two reproducers under
`advisor/claude/tmp/` were written, not executed.

**Marks used below.** **[V]** verified at the named line or record. **[A]** new analysis of files on record, with the
command in section 7. **[H]** hypothesis with its test. **[S]** suspected behaviour of third-party code I could not
read; MAIN verifies before acting.

## 2. Trust boundaries and inputs

| Input | Written by | Read by | Trusted for |
|---|---|---|---|
| `data/manifests/*.csv` (hand-edited or tool-written CSV, tracked) | members | `validate_manifest`, `load_manifest`, `_load_roster_csv` | which photos are scored, split, session, consent, reference text, crop flag |
| Photos under `data/raw/` (phone JPEGs with metadata, untracked) | members | `_decode_image` | pixels; orientation |
| Record JSON under `work/results/` (tracked, public remote) | four writer scripts | slides, `dev_pilot.py`, advisors | code and data identity of every number |
| Reader score sheet JSON | operator | `legibility.py score` | reader identity, outcomes |
| Gradio uploads and microphone clips | app user | `app/main.py` callbacks | image content shown beside a medication read-out |
| CLI arguments | member or agent | every script | split, tier, overrides, output paths |

Three different CSV readers parse the same manifest with three sets of rules — the weakest one feeds the evaluation.

## 3. Findings

### 3.1 The evaluator's manifest loader bypasses the validator — `A-001` (HIGH, wrong results without an error)

- **[V]** `eval/eval_mode2_ocr.py:51` — `MANIFEST_FIELDS` has no `consent`. `:136-191` — `load_manifest` never imports
  or calls `validate_manifest` (the only call sites are `eval/manifest.py:549` and tests).
- **[V]** `:161-162` — `if row["split"] != split: continue` runs before any check, so a row whose split is `Dev`,
  `test ` or empty belongs to neither split and disappears silently; `n` shrinks with no message.
- **[V]** No duplicate-file check and no cross-split session check exist in the loader; `manifest.py:336-340` has
  both, but only inside the validator.
- **[V]** `csv.DictReader` puts surplus cells under the key `None`. `manifest.py:201-208` checks only the required
  columns and `eval_mode2_ocr.py:186` drops the `None` key, so `...,small,每日三次,飯後服用` (comma not quoted) is
  scored against the reference `每日三次`. Both readers accept it.
- **[V]** The readers disagree on normalisation: `manifest.py:225` exact match, `eval_mode2_ocr.py:161` exact match
  with silent skip, `dev_pilot.py:1302,1317,1325-1327` strip plus `utf-8-sig`. A manifest saved by Excel as "CSV
  UTF-8" (with a byte-order mark) fails the first two with `missing columns: file` and passes the third.
- **Trigger:** any hand edit of the manifest. **Impact:** a test session that was tuned on, photos without recorded
  consent, a shortened reference text, or a smaller `n`, in an E1/E2 number, with exit status 0.
- **Confidence:** shown by reading; reproducer `advisor/claude/tmp/r1_a001_manifest_bypass.py` for MAIN.
- **Proposed fix:** `load_manifest` first calls `validate_manifest(path, verify_hashes=..., require_consent=True)` on
  the **whole** file, then filters; both readers reject a row with a `None` key; one shared reader with `utf-8-sig`.
- **Failing-first test:** the reproducer's five cases, each asserting `ValueError` from `load_manifest`.

### 3.2 The test split is not gated — `A-002` (HIGH, evaluation validity) — Decision: USER

- **[V]** `eval/eval_mode2_ocr.py:534,548` — `--split test` is accepted with the default `--tier E1`.
  `:553-555` — the only gate is in the other direction (E2 needs the test split and hash checks).
- **[V]** `:549,589` — a record is written only with `--write-record`; without it a test-split run prints its metrics
  and leaves no trace. `EVALUATION_PROTOCOL.md:75` requires every run kept and listed.
- **[V]** `:537-545` — every preset override and the `--denoisers` sweep are available on the test split, at E2 too.
  A three-way denoiser comparison on test is selection on the test set (`EVALUATION_PROTOCOL.md:23,75,77`).
- **[V]** `eval/dev_pilot.py:1385-1391` with `:1200-1278` — the pilot auditor accepts any record and ignores
  `dataset.split`; `--split` filters only the roster (`:1315-1318`). Feeding it a test record puts test variance,
  floors and win bounds into a tuning decision.
- **[V]** `:641-645` — the record is written after all OCR calls and the metrics are printed after the write. If the
  write fails, a completed test run leaves nothing, and repeating it opens the test set a second time.
- **Proposed fix:** `--split test` requires `--tier E2 --write-record`, a registered preset name with no override and
  no sweep (or a frozen-configuration file whose hash is recorded); the script lists existing E2 records for the same
  manifest hash and condition and refuses a second one without `--supersedes <id>`; metrics are printed before the
  write; `dev_pilot.py` refuses a payload whose `dataset.split` is not `dev`. Making these a gate is the user's call.
- **Failing-first test:** `main(["--split","test","--condition","amd"])` must exit non-zero before reading the manifest.

### 3.3 Saved records cite commits that do not hold what ran — `A-003` (HIGH, evidence standard)

- **[V]** All four record writers take `git rev-parse HEAD` and nothing else: `eval/eval_mode2_ocr.py:508-521`,
  `eval/bench_mode2_fps.py:528`, `eval/bench_mode2_camera.py:384`, `eval/legibility.py:1049-1062`. None checks for
  uncommitted changes; `"unknown"` also passes `validate_record` (`eval/records.py:238-244`).
- **[A]** Of the ten records, nine cannot be reproduced from the commit they name, and the tenth says `+dirty`:

| Record | Cited commit | What that commit lacks |
|---|---|---|
| `20261129T165300Z_C_mode2-live-webcam` | `0a3077e+dirty` | marked dirty (hand-assembled, `python -c` command) |
| `20261129T173429Z_C_mode2-fps-synthetic` | `1cc2da4` | `--write-record` is absent from `bench_mode2_fps.py` |
| `20261129T174212Z_C_mode2-ocr-cataract-denoisers` | `1cc2da4` | `tests/fixtures/mode2_zh_synth/` (only `.gitkeep`) |
| `20261129T174846Z_C_mode2-ocr-amd-denoisers` | `1cc2da4` | same |
| `20261129T184841Z_C_mode2-camera-bench` | `de01852` | `eval/bench_mode2_camera.py` does not exist |
| `20261129T234000Z`, `234201Z` (`fps-denoisers`) | `e331a76` | `--denoisers` absent from `bench_mode2_fps.py` |
| `20261129T234219Z`, `234237Z`, `234342Z` (`camera-bench-*`) | `e331a76` | `--denoise` absent from `bench_mode2_camera.py` |

- **[A]** Both OCR records store `manifest_sha256 = a5a8b8c5…5a1e`. The fixture manifest has one committed version
  (`de01852`), whose bytes hash to `b2d6124d…320b` (`94ae5946…ccf8` with CRLF line ends). Neither matches: the
  manifest those two runs read was changed before it was committed, and its content cannot be recovered.
- **Impact today:** low for the claims (all E0/E1, none on a slide), but Codex `A-001`, `A-002`, `A-007` and backlog
  `B-09` reason from the per-item numbers of exactly these records. **Impact at E2:** a slide number whose code and
  dataset identity cannot be shown, which `CLAUDE.md` section 6 forbids.
- **Proposed fix:** one shared helper returns `<sha>` or `<sha>+dirty` (from `git status --porcelain`) and the blob id
  of the manifest at HEAD; tier E2 refuses a dirty tree and a manifest that is untracked or differs from HEAD (a gate:
  **Decision: USER**); `validate_record` rejects `"unknown"` at E2. For the ten existing records MAIN writes one
  erratum (a new record or a paragraph in `work/results/README.md`) with the table above; the records stay untouched.
- **Failing-first test:** a test that modifies a tracked file in a temporary clone and asserts `+dirty` in the record.

### 3.4 What the tracked manifest and the records carry — `A-004` (HIGH, personal data) — Decision: USER

- **[V]** `DATA_POLICY.md:23` puts the consent note and the ground-truth text in the tracked manifest. The repository
  has a GitHub remote (section 7). `manifest.py:240-242` accepts any non-blank consent text, so a note such as a
  relative's name and the date is valid and committed.
- **[V]** `DATA_POLICY.md:10-12` lists the patient's fields to cover. A typed ground truth of a real drug bag still
  holds the drug names, doses, the clinic or pharmacy and its phone, the prescriber and the date — health information
  tied to a session ("one room, one day, one person", `EVALUATION_PROTOCOL.md:19`).
- **[V]** The manifest's `file` and `session` strings are copied into every record: `eval_mode2_ocr.py:405-407`
  (`per_item.file`, `session`), `:617` (`dataset.manifest`, an absolute path when the default manifest is used, since
  `:45` builds it from the repository root), `:638` (`command`). A folder named after a person or an address is then
  in `work/results/` for good, because records are immutable.
- **Proposed decisions (before the first capture):** (a) `consent` becomes a code from a short list (for example
  `self`, `resident-spoken`, `mockup`) checked by the validator, with the consent log kept outside the repository;
  (b) session and file names must match a neutral pattern such as `^[a-z0-9][a-z0-9_-]*$`, checked by the validator,
  which also closes the whitespace and case variants of a session id that the leak check treats as different
  sessions (`manifest.py:221,252-255`); (c) ground truth of real medication documents: either mock-ups only (the
  policy already prefers them), or a git-ignored sidecar keyed by sha256 with only its hash tracked; (d) records store
  the manifest path relative to the repository root.
- **Failing-first tests:** `validate_manifest` rejects a consent value outside the list and a session id with a space.

### 3.5 Photo metadata — `A-005` (HIGH, personal data) — Decision: USER

- **[V]** No project document or source file mentions EXIF, GPS or orientation (search in section 7). Phone photos
  of a home normally carry position, time and device fields. `data/raw/` is not tracked, but `DATA_POLICY.md:27`
  shares raw files through the team drive, and `DATA_POLICY.md:24` allows redacted photos as tracked fixtures.
- **[V]** The manifest pins the sha256 of the file bytes (`manifest.py:349-355`). Removing metadata later changes the
  digest, so it must happen before the manifest is written — or the split file has to be re-issued.
- **[H]** Orientation: `eval_mode2_ocr.py:202` decodes with `cv2.imdecode(..., IMREAD_COLOR)` and the app receives
  arrays from Gradio (`app/main.py:189-193`). If one path applies the EXIF rotation and the other does not, a portrait
  photo is scored sideways in one of them with no error. Stripping metadata after baking the rotation into the pixels
  removes the question. Test: one portrait phone photo through both paths; compare the array shapes.
- **Proposed decision:** the collection step re-encodes every photo with orientation applied and all metadata removed
  before hashing; the validator refuses a JPEG that still has an EXIF segment.

### 3.6 Legibility records hold reader identity and free text — `A-006` (HIGH, personal data; MED, validity)

- **[V]** `eval/legibility.py:894-900,1010` — `reader_id` is any non-blank string and is copied into
  `audit["records"]`; `:936-944,1019` — `missing_reason` is free text; `:989-1000,1024` — `display_setup` keeps
  arbitrary keys and values. `:1313-1316,1337,1347` — `score --write-record` stores the whole audit under
  `work/results/`. The docstring (`:865`) and `MODE2_EVAL_BRIEF.md:72` call these records deidentified; nothing
  enforces it. A reader's name beside "could not read" lines, or a health remark as a missing reason, would be
  committed.
- **[V]** `:887-1028` — no check that a reader appears once per condition. The same person entered twice counts as
  two wins towards the `R = 10`, `>= 9` rule (`MODE2_EVAL_BRIEF.md:19`), which assumes independent readers.
- **[V]** `:954-960,987` — `sim_form`, `enhanced_form` and `chart_sha256` are optional and are not compared with the
  schedule in `answer_key.json` (`:1240-1259`), so a mis-recorded order or a regenerated sheet is not detected.
- **[V]** `DATA_POLICY.md:6-15` covers photos and voices; it says nothing about people who take the reading test.
- **Confidence:** shown by reading; reproducer `advisor/claude/tmp/r1_a006_legibility_reader_fields.py` for MAIN.
- **Proposed fix:** `reader_id` must match `^R[0-9]{2}$`; `missing_reason` from a fixed list; `display_setup` limited
  to named numeric keys; one row per `(reader_id, condition)`; with `--answer-key`, forms and hashes are checked
  against the key. Whether reader participation needs a consent line in the policy is the user's decision.

### 3.7 Derived images of real photos have no home — `A-007` (MED, personal data) — Decision: USER

- **[A]** Twenty-two images are tracked today; sixteen are session evidence under `work/gemini-main/*/evidence/`
  (comparison grids and reader sheets). All are synthetic. `.gitignore` ignores `data/raw/`, `data/runtime/` and
  `data/private/` only.
- **[V]** Three tools write images to any path given: `mode2/cli.py:204-206` (`photo --output`),
  `eval/legibility.py:1069,1180-1190`, `eval/mode2_visuals.py:649-650`. With `B-12` inputs, the habit of saving a grid
  as session evidence commits a picture of a member's home or drug bag.
- **Proposed decision:** one sentence in `DATA_POLICY.md` — images derived from `data/raw/` are written only under
  `data/private/` — and the three tools refuse an output path outside git-ignored folders when the input lies under
  `data/raw/` (a `git check-ignore` call, argument list, no shell).

### 3.8 The split procedure can move tuned sessions into test — `A-008` (HIGH, evaluation validity) — Decision: USER

- **[V]** `MODE2_EVAL_BRIEF.md:31` starts collection with two to four **dev** pilot sessions; `:53` tunes on them.
  `eval/manifest.py:119-136` assigns splits by shuffling the sorted set of all session ids with a seed. It has no way
  to keep a session in dev, so running it on the full list afterwards can place a pilot session in test.
- **[V]** `:119-122` — the assignment depends on the whole set: adding or removing one id can change every other
  session's split. `:561-573` — the CLI prints the mapping and stores neither the seed nor the list, and nothing
  records that it ran once.
- **[V]** `:130` with 15 sessions gives 9 dev and 6 test, exactly the 6 the rule needs
  (`MODE2_EVAL_BRIEF.md:14,29`). One test session that loses a band, or one withdrawn consent
  (`DATA_POLICY.md:45-46`), withholds the conclusion (`MODE2_EVAL_BRIEF.md:23`). The brief states the rule for `S = 6`
  only; 17 planned sessions give 7 test sessions and no rule.
- **Proposed decisions:** (a) generate the split over the **planned** abstract ids (`s01`…`s15+`) with a seed written
  down beforehand, commit the result before the first capture, and collect the dev-labelled ids first; or add a
  `pinned_dev` argument and record seed, list and command beside `split.csv`; (b) state the rule for the planned
  number of test sessions and name which sessions count when there are more than six (Codex Astra's domain to size;
  the gap is in the frozen text).
- **Check for MAIN (no data needed):** print the mapping for the planned ids with and without one extra id.

### 3.9 The CER metric is not fully defined — `A-009` (MED, evaluation validity) — Decision: USER

- **[V]** `eval/ocr.py:308-313` removes whitespace and nothing else. Full-width and half-width digits and punctuation
  (`１２` / `12`, `：` / `:`), which Traditional Chinese documents and input methods mix freely, count as errors in
  every arm. The record does not name the normalisation (`eval_mode2_ocr.py:623-631`).
- **[V]** `eval/ocr.py:152-156` joins recognised lines in the engine's order; the reference is one typed string
  (`EVALUATION_PROTOCOL.md:30`). On a two-column drug bag the engine's line order can differ from the typist's, and
  can differ **between arms** when blur changes the detected boxes; the edit distance then measures order.
  Codex T-3 line 37 notes this as a caveat; no rule or entry settles it.
- **[V]** Nothing defines what text a reference contains (all visible text, or the target lines only) or how covered
  fields are treated. With a 3x crop the enhanced arm can only contain the centre ninth of the photo.
- **[V]** `cer_original` (arm 1, no simulation) exists per photo (`eval_mode2_ocr.py:373-377`) and is the natural check
  of a reference, but no rule uses it.
- **Proposed decision (before any ground truth is typed):** a one-paragraph reference convention in the collection
  guide (which text, reading order, punctuation), a named normalisation (for example NFKC plus whitespace removal)
  stored in `config`, and a dev-only review of `cer_original` to find reference mistakes — fixed before the test
  split is opened, never applied as a selection rule on test.

### 3.10 Simulation strength depends on photo resolution — `A-010` (MED, evaluation validity) — Decision: USER

- **[V]** `eval/simulate.py:62,82` — the cataract and AMD blurs are 1.4 and 0.6 **pixels**; `:84-86,219-221` — the
  scotoma scales with the image. `eval_mode2_ocr.py:368-391` applies them to the decoded photo at its native size;
  no arm is resized first.
- **[H]** The E0 records come from the six fixture cards. A phone photo has several times more pixels per character,
  so a 1.4-pixel blur removes far less of a stroke: the simulated baseline is milder on real photos, and it differs
  between phones. That raises the share of photos already at zero baseline error (the floor that row 4 of the pilot
  table audits) and mixes camera resolution into the between-session variance. Codex T-6 treats sampling for the live
  path; no entry covers stills.
- **Test (dev only, two photos):** score the three arms at native size and after resizing the long side to 1280 px
  (the demo's processing size); compare `cer_original_sim − cer_original`.
- **Proposed decision:** evaluate at one stated working size, written into the brief before the pilot. This changes a
  frozen plan, so it is the user's call.

### 3.11 `target_in_crop` is typed by hand and ignores the zoom — `A-011` (MED, wrong results without an error)

- **[V]** `eval_mode2_ocr.py:170-171,367,418` — the flag is one optional manifest cell per photo, copied to every
  variant. `MODE2_EVAL_BRIEF.md:55` compares 2x with 3x on the same photos, and `:41` calls the flag
  "geometry-specific"; one cell cannot be right for both crops (centre half against centre third of each side).
- **[V]** `eval/mode2_diagnostics.py:155-207` already computes the exact crop rectangle; nothing joins it to a target.
- **Proposed fix:** an optional manifest column with the target rectangle in source pixels; the evaluator derives the
  flag per effective zoom and stores it per variant; the hand-typed cell stays as a cross-check.
- **Failing-first test:** one row, target inside the centre half but outside the centre third; expect `True` at
  zoom 2 and `False` at zoom 3.

### 3.12 A stale read-out stays on screen — `A-012` (HIGH, medication safety, wrong result without an error)

- **[V]** `src/findsee/app/main.py:436-518` wires every event. The Mode 2 source image has no change, upload or clear
  handler. `:481-485` — loading the sample updates the source image and the status only.
- **Trigger:** read bag A with OCR, then upload or load bag B. **Impact:** the enhanced picture and the OCR text of
  bag A remain beside the picture of bag B until a button is pressed. For a user who cannot read the small print,
  the text is the content.
- **[V]** Other paths clear correctly: the handoff (`:310,326,334`), the enhance button (`:380-382`), errors (`:384`).
- **Proposed fix:** a source-image change handler that empties the enhanced image, the OCR box and the status; the
  sample loader returns the same three empty values.
- **Failing-first test:** in `tests/app/test_main.py`, assert that the built app has an event triggered by the source
  image whose outputs include the OCR box. Manual check: the two steps above.

### 3.13 The app reads text from the enhanced image — `A-013` (MED, medication safety) — Decision: USER

- **[V]** `src/findsee/app/controller.py:871-882` — OCR runs on `enhanced_bgr`. For the `amd` preset that is the
  centre third of each side, binarised.
- **[V]** Record `20261129T174846Z_C_mode2-ocr-amd-denoisers`, `metrics.median` (E0, n = 6 synthetic cards, the
  preset's own denoiser): `cer_original` 0.0 on every card, `cer_enhanced_sim` median 0.668. That arm includes the
  simulation, so it bounds the app's path rather than measuring it.
- **[H]** OCR of the unprocessed picture is at least as accurate as OCR of the display picture, and with a zoom above
  1 the display picture cannot contain text outside the crop. **Test (E0, six fixtures):** `read_text(image)` against
  `read_text(enhance(image, "amd"))`.
- **Proposed decision:** read the text from the source picture restricted to the displayed crop. This changes the
  contract at `ARCHITECTURE.md:114`.

### 3.14 Network exposure and upload retention — `A-014` (MED, personal data) — Decision: USER

- **[V]** `src/findsee/app/main.py:549-554,588-592` — `--share` opens a public Gradio tunnel and `--host` accepts any
  bind address; there is no authentication. With a real Mode 1 backend this would serve home snapshots, which
  `DATA_POLICY.md:33-34` says never leave the machine.
- **[S]** Gradio keeps uploaded images, generated output images and microphone clips (`:129-133,189-199`) as files in
  its cache folder under the system temporary directory, outside `data/` and outside the 24-hour retention the slides
  will claim. The demo backend ignores the audio (`controller.py:565-580`), so a voice clip is stored for nothing.
  **Check for MAIN:** upload one image and record one clip, close the app, list Gradio's temporary folder.
- **Proposed decisions:** refuse `--share` unless the backend is the stub (or remove it); point Gradio's cache at
  `data/runtime/` and clear it on exit; hide the microphone until Part B uses it.

### 3.15 Two sources of truth for the data folder — `A-015` (MED, integration, before Part A)

- **[V]** `src/findsee/config.py:46-58` fixes `DATA_DIR`, `SNAPSHOTS_DIR`, `MANIFESTS_DIR` at import from the
  repository root; `:145-163` returns a different folder when `FINDSEE_DATA_DIR` is set.
  `eval/eval_mode2_ocr.py:45` uses the repository root as well.
- **Impact once Part A exists:** a capture step that uses the constant and a store that uses the function (or the
  reverse) write and prune different folders. Retention then deletes nothing, with no error — the privacy claim on
  the slide fails silently.
- **Proposed fix:** helper functions (`get_snapshots_dir()` and the like) derived from `get_data_dir()`; the constants
  become defaults used by nothing else. One test sets the variable and checks every path.

### 3.16 Silent overwrites — `A-016` (MED, destruction of the team's work)

- **[V]** `src/findsee/mode2/cli.py:204-206` writes the output with no existence check; `--output` equal to `--input`
  replaces an original under `data/raw/` with its enhanced version, and the manifest digest then fails for a photo
  that can no longer be restored.
- **[V]** `eval/legibility.py:1069,1180-1264` overwrites the four sheets and `answer_key.json` in an existing folder;
  doing so after readers were tested replaces the hashes their scores refer to.
- **[V]** `eval/manifest.py:404-407,461` — the existence check and the open in `"w"` mode are separate steps, and
  `overwrite=True` exists although the split file is written once (`EVALUATION_PROTOCOL.md:21-22`).
  `eval/records.py:288` uses exclusive creation; the manifest writer should too.
- **Proposed fix:** exclusive creation in all three; the photo command refuses an output that resolves to its input.

### 3.17 Lesser findings — listed, not chased (no ledger entry)

- **[V]** `eval/ocr.py:185-203` tries four constructor signatures and records none; the record holds
  `paddleocr:chinese_cht` and the package version only (`eval_mode2_ocr.py:596,629`). **[S]** the model files are
  fetched on first use into `.cache/paddlex/` (`ENVIRONMENT.md:50`), unpinned. Record the effective constructor
  arguments and model names, and pre-fill the cache on the demo machine — the first OCR click must not download.
- **[V]** `controller.py:879` and `mode2/cli.py:212` import `eval.ocr` from package code; `eval/` is importable only
  when the process starts in the repository root. `app/main.py:383` does not catch `ImportError`.
- **[V]** `controller.py:749,785-816` — the handoff applies zoom 1.0 but returns the preset carrying the slider's
  zoom; `app/main.py:330-333` then always shows `custom`. Requested and effective settings differ in the result.
- **[V]** `mode2/safety.py:78-79` — if the OCR text itself contains the disclaimer sentence, no separate label line
  is added. The permanent banner (`app/main.py:176`) covers the app.
- **[V]** `mode2/cli.py:295-299` — `--no-disclaimer` removes the label from a read-out; `DATA_POLICY.md:40-41`
  requires it for the app. Keep the flag out of any demo script.
- **[V]** `controller.py:514-519` matches aliases as substrings: the one-character alias for medicine matches any
  question containing it, and `key` matches `keyboard`. Demo parser only; Part B replaces it.
- **[V]** `controller.py:289-325` falls back to a synthetic card when the fixture cannot be read and reports nothing
  (`CLAUDE.md` rule 5.8).
- **[V]** `eval/binary_probe.py:708,715` — boxes are in **output** coordinates; the brief asks to mark them before
  viewing variants (`MODE2_EVAL_BRIEF.md:60`). Boxes marked on the original photo land on other content at zoom 3,
  with no error. Mark them on the `--display plain` output of the same zoom.
- **[V]** `eval/manifest.py:139-167` and `eval_mode2_ocr.py:173-178` follow absolute and `..` paths from the manifest;
  the hash check limits the effect to reading and hashing a file the member named.
- **[V]** `eval/records.py:113-157` — ids have one-second resolution; two writes of one slug in a second collide, and
  the second run's result is lost (see 3.2).

## 4. Classes looked for and found clean

- **Channel order and ranges.** `pipeline.py` treats every array as BGR `uint8` throughout; the Lab round trip
  (`:210-218`), the blue gain on channel 0 (`:317-325`) and the yellow foreground `(0, 255, 255)` (`:65`) are
  consistent. `simulate.py:150-153,168-170` uses the same order. Every Gradio callback converts once in and once out
  (`app/main.py:280,290,328-329,339,367,379`); `image_mode="RGB"` gives three-channel `uint8`.
- **Box order and clamping.** `roi.py:54-92,273-301` — half-open `(x1, y1, x2, y2)`, clamped, padded, minimum span
  enforced inside the frame; `controller.py:162-176` draws inside the frame; `types.py:225-236` validates.
- **Resize argument order.** `pipeline.py:233` and `roi.py:363` pass `(width, height)`.
- **Text of people in records.** The OCR evaluator stores counts and rates only; neither the reference nor the OCR
  output is logged or persisted (`eval_mode2_ocr.py:369-420`; `ocr.py` logs shapes at DEBUG).
- **Record overwrite.** `records.py:276-290` validates first and creates exclusively.
- **Uploads from project code.** No network call exists in the reviewed source; `analytics_enabled=False`
  (`app/main.py:101`); the default bind is loopback (`:43`).
- **Camera frames.** `live.py:540-575` keeps frames in memory and logs requested, effective and processing sizes.
- **Pilot arithmetic.** `dev_pilot.py:597-782` follows the estimators in `MODE2_EVAL_BRIEF.md:33-36`, and the row
  order at `:961-1162` follows the table. I did not re-derive the statistics (Codex Astra's T-7).
- **Paired outcome rule.** `legibility.py:731-773` matches `MODE2_EVAL_BRIEF.md:18`.
- **Keys and secrets.** `config.py` lists variable names and reads one non-secret variable; no key appears in the
  reviewed files.

## 5. Claims the evidence does not carry

- **"Zero-PII records"** (`MODE2_EVAL_BRIEF.md:66-72`): true for the OCR evaluator's numbers; not true for the
  legibility audit (3.6), and conditional on neutral file and session names (3.4).
- **The record's `git_commit` identifies the code** (`EVALUATION_PROTOCOL.md:59`): false for nine of ten (3.3).
- **"`E0`-verified on … `manifest.csv`"** for the two OCR records: the manifest they hashed is not the committed one.
- **AMD reader endpoint. [A]** (hand calculation from `legibility.py:128,275-276,379-380` and
  `simulate.py:84-86,219-221`). The chart is 960 x 540 with a 0.34 margin on all four sides, chosen so that the 3x
  crop keeps all lines. Its text box reaches at most 154 px sideways and 86 px up or down from the centre (176 px at
  the corners). The mask has a 108 px core and fades out at 173 px. In the simulated-only sheet the whole text box
  therefore lies under the mask (centre of every line in the core, line ends in the fade). In the enhanced sheet the
  same box is three times larger (462 px by 258 px from the centre): the outer lines are clear of the mask and the
  others extend well past it. A reader win therefore shows "three-times magnification of centre-framed text under a
  mask fixed to the image", not an effect of the denoiser, contrast or binarisation steps. Codex `A-002` already asks
  for endpoint-specific wording; this is the geometry behind it. No new entry.

## 6. Predictions (scored at the next pass)

| # | Statement | P |
|---|---|---|
| P1 | MAIN's run of `r1_a001_manifest_bypass.py` on `bb90e06` prints `REPRODUCED` on all five lines | 0.93 |
| P2 | MAIN's run of `r1_a006_legibility_reader_fields.py` prints `REPRODUCED` on all four lines | 0.93 |
| P3 | With no gate added, the first real E1 record is written from a tree with uncommitted changes | 0.85 |
| P4 | On native-size phone photos (8 MP or more), the cataract baseline arm is within 0.05 CER of the unsimulated arm for at least half of the dev photos | 0.60 |
| P5 | With whole-photo references and the `amd` preset at zoom 3, `paired_diff <= 0` for at least 80 % of real dev photos whose text extends beyond the centre third | 0.85 |
| P6 | Gradio 6.32.0 leaves an uploaded image and a microphone clip in its temporary folder after the app closes | 0.80 |
| P7 | A portrait phone photo has the same array shape through `_decode_image` and through the Gradio upload | 0.75 |

No earlier advice of mine exists, so there are no corrections to list.

## 7. Analyses of files on record (commands, read-only)

```
git cat-file -t 1cc2da4;  git ls-tree -r --name-only 1cc2da4 tests/fixtures/      # only .gitkeep
git ls-tree --name-only de01852 eval/                                            # no bench_mode2_camera.py
git show 1cc2da4:eval/bench_mode2_fps.py   | grep -c -- "write-record"           # 0
git show e331a76:eval/bench_mode2_fps.py   | grep -c -- "--denoise"              # 0
git show e331a76:eval/bench_mode2_camera.py | grep -c -- "--denoise"             # 0
git log --format='%h' -- tests/fixtures/mode2_zh_synth/manifest.csv              # de01852 only
git show de01852:tests/fixtures/mode2_zh_synth/manifest.csv | sha256sum          # b2d6124d...320b
git ls-files | grep -iE '\.(png|jpe?g|webp|wav|mp3|mp4)$'                        # 22 files, all synthetic
git remote -v                                                                    # a GitHub origin exists
grep -rniE 'exif|gps|orientation' docs/project eval src                          # no match
grep -n 'dirty\|status --porcelain' eval/*.py                                    # no match
```

`sha256sum` and `git` were the only programs run; no project interpreter was started.

## 8. Self-critique

- **Weakest point:** 3.5, 3.14 and the model-download note rest on what OpenCV 4.10, Gradio 6.32.0 and PaddleOCR 3.7
  do. I could not read those packages, and my knowledge of these exact versions is indirect. They are marked [H] or
  [S] with a five-minute check each; if a check comes back clean, drop that part of the entry.
- **3.10** is a mechanism argument, not a measurement. I do not know the fixture cards' pixel size per character or
  how PP-OCR rescales its input; if it downsizes large photos internally before detection, the effect on the
  recognised text may be smaller than argued. The two-photo test settles it.
- **3.3** shows that commits lack files or flags. It does not show that any number is wrong.
- **Breadth.** Sixteen findings is many. If time allows only a few before capture starts, the order is `A-004`,
  `A-005`, `A-008` (they cannot be repaired after photos exist), then `A-001`, `A-002`, `A-003`, `A-006`, `A-012`.
- **Not covered:** the tests' own adequacy, `mode2_visuals.py`, the chart renderer, the new `scripts/build_manifest.py`
  and its guide. If this report is wrong somewhere, the next read is `tests/eval/test_eval_mode2_ocr.py` (to see
  which of the loader behaviours are pinned by a test and would resist the fix) and the collection guide once written.

## 9. Proposed next question

A design pass, once `scripts/build_manifest.py` exists: "one manifest reader and one collection step for `B-12` —
neutral ids, coded consent, metadata removal before hashing, pinned split — against `ARCHITECTURE.md`", so that
`A-001`, `A-004`, `A-005` and `A-008` are closed by one specification instead of four patches.

## 10. Commit handoff for MAIN (the advisor ran no `git add`, `git commit` or `git push`)

A second pass (V-1) was queued behind this one in the same session, so one combined commit covers both. The same
plan and message close `advisor/claude/reports/2026-12-01_V1_guard-r6-vulnerability-review.md` (section 11).

**Files to stage** (tracked paths under `advisor/claude/` only; `advisor/claude/tmp/` is git-ignored and stays out):

```
advisor/claude/advice.md
advisor/claude/memory/advisor-state.md
advisor/claude/reports/2026-12-01_R1_pre-b12-adversarial-review.md
advisor/claude/reports/2026-12-01_V1_guard-r6-vulnerability-review.md
```

**Commit message** (the trailer was requested by the commissioning message as the user's instruction; `CLAUDE.md`
rule 5.11 says commit messages carry no attribution lines, so the user confirms it when the commit asks — `A-018`):

```
docs(advisor): Mythos R-1 pre-B-12 adversarial review and V-1 guard R6 review

R-1 (adversarial review before B-12 collection and the first E1/E2 runs):
- eval harness: manifest loader bypasses the validator, test split is not
  gated, saved records cite commits that lack the code or data they used
- personal data: tracked manifest and record contents, photo metadata,
  reader identity in legibility records, derived images
- split procedure, CER definition, simulation scale, crop flag
- app: stale OCR read-out, OCR source, sharing and upload retention

V-1 (vulnerability review of the guard's R6):
- ordering of refusals before git confirmations verified
- git's own writers (apply, --output, checkout of paths) get around the
  harness, scope and delete rules; commit and other mutating forms unasked
- credential printing, permission mode, tools outside the hook matcher,
  confirmation wording

Ledger entries A-001 to A-026, two reports, advisor state updated.
Reproducers for MAIN are under the git-ignored advisor/claude/tmp/.

Co-Authored-By: Claude Mythos 5.2 <noreply@anthropic.com>
```

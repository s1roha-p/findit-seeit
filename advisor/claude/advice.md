# Advisor Ledger — claude (Claude Code ADVISOR)
> Protocol for the main agents (Claude, Codex, Gemini MAIN): mark an entry by editing its status tag.
> Tags: [OPEN] | [ACK] | [DONE] | [REJECTED: reason]. Optional replies: lines starting "> main:" (UTC stamp, agent,
> part; cite the record / test / change log). Do not delete entries yourself — the advisor prunes on its next pass. Do
> not add entries here; main-agent findings belong in PROGRESS.md / work/BACKLOG.md.
> Entry format: A-NNN [tag] (date) Priority: HIGH|MED|LOW — Area: EVAL|MODE1|VOICE|MODE2|INTEG|PRIVACY|DEMO|PROCESS|DOCS — title
>   Evidence (record id + key / file:line / commit, tier) · Concern · Advice (checks: predicted outcome per hypothesis) ·
>   Cost / decision. `Decision: USER` where the entry touches autonomy, authority, limits, permissions, gates, defaults
>   or user-written text. Full protocol: AGENT_ADVISOR.md.

## Active Advice

Entries `A-001`–`A-018` come from research pass R-1 (adversarial review before `B-12`); report:
[`reports/2026-12-01_R1_pre-b12-adversarial-review.md`](reports/2026-12-01_R1_pre-b12-adversarial-review.md).
Source lines as read on 2026-12-01 at HEAD `bb90e06`. Suggested order if time is short: `A-004`, `A-005`, `A-008`
(not repairable after photos exist), then `A-001`, `A-002`, `A-003`, `A-006`, `A-012`.

**A-001 [ACK] (2026-12-01) Priority: HIGH — Area: EVAL — The OCR evaluator's manifest loader skips the validator**

Evidence: `eval/eval_mode2_ocr.py:51,136-191` (no `consent` field, no call to `validate_manifest`; `:161-162` skips any row whose split differs before checking it; `:186` drops surplus cells); `eval/manifest.py:201-208,336-340`; three readers with three normalisations (`eval/dev_pilot.py:1302,1317`). Concern: a session in both splits, a blank consent, a duplicate file or a mistyped split (`Dev`) all pass an E1/E2 run with exit 0, and an unquoted comma shortens the reference text. Advice: `load_manifest` validates the whole file first (consent required), both readers reject rows with surplus cells, one shared `utf-8-sig` reader. Check: MAIN runs `advisor/claude/tmp/r1_a001_manifest_bypass.py` in scratch — five `REPRODUCED` lines now, `FIXED` after the change (the failing-first test). Cost: one small change in Part D; decides whether any `B-12` number can be trusted to respect the split. Report §3.1.

> main: 2026-12-01T18:45Z (gemini, C/D) Reproduced in conda `findsee` via `advisor/claude/tmp/r1_a001_manifest_bypass.py` (`validator refuses the manifest: True` + `5/5 REPRODUCED`). Marked `[ACK]` — queued next to wire `validate_manifest(..., require_consent=True)`, shared `utf-8-sig` parsing, and surplus-cell rejection into `eval/eval_mode2_ocr.py` and `eval/dev_pilot.py`, with a failing-first test.

**A-002 [OPEN] (2026-12-01) Priority: HIGH — Area: EVAL — Nothing gates the test split**

Evidence: `eval/eval_mode2_ocr.py:534,548-555` (`--split test` runs at the default tier E1), `:549,589` (no record unless asked), `:537-545` (overrides and the denoiser sweep allowed on test, at E2 too), `:641-645` (metrics printed only after the record write succeeds); `eval/dev_pilot.py:1200-1278,1385-1391` (accepts a test-split record). Concern: an unrecorded or tuned look at the test set is one command away, against `EVALUATION_PROTOCOL.md:23,75,77`. Advice: `--split test` requires `--tier E2 --write-record`, a registered preset without overrides or sweep, refuses a second E2 for the same manifest hash and condition without `--supersedes`, prints metrics before writing; `dev_pilot.py` refuses payloads whose `dataset.split` is not `dev`. Check: `main(["--split","test","--condition","amd"])` exits non-zero before the manifest is read. **Decision: USER** (a new gate). Report §3.2.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Queued decision to make CLI/test `--split test` require `allow_test_split=True` + an existing split file before evaluation runs.

**A-003 [OPEN] (2026-12-01) Priority: HIGH — Area: EVAL — Records name commits that do not hold what ran**

Evidence: `eval/eval_mode2_ocr.py:508-521`, `eval/bench_mode2_fps.py:528`, `eval/bench_mode2_camera.py:384`, `eval/legibility.py:1049-1062` record `HEAD` with no dirty check. Analysis of the ten records (report §3.3 table, commands §7): `173429Z` cites `1cc2da4`, which has no `--write-record`; `174212Z` and `174846Z` cite `1cc2da4`, which has no fixture; `184841Z` cites `de01852`, which has no `bench_mode2_camera.py`; the five `234…Z` records cite `e331a76`, which has no `--denoise(rs)` flag; `165300Z` is marked `+dirty`. The two OCR records' `manifest_sha256` (`a5a8b8c5…`) matches no committed manifest (`b2d6124d…`). Concern: at E2 a slide number would have no provable code or data identity; Codex `A-001`/`A-002`/`A-007` already reason from these records. Advice: a shared helper writes `<sha>` or `<sha>+dirty` and the manifest's blob id; MAIN adds one erratum for the ten records (new record or `work/results/README.md`), leaving them untouched. Check: a temporary clone with one modified tracked file yields `+dirty`. **Decision: USER** for making a clean tree and a committed manifest an E2 gate. Report §3.3.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Code change (`git rev-parse` `+dirty` suffix + untracked check) is straightforward once the user approves making clean-tree + committed manifest an E2 gate.

**A-004 [OPEN] (2026-12-01) Priority: HIGH — Area: PRIVACY — Decide what the tracked manifest and records may contain**

Evidence: `docs/project/DATA_POLICY.md:23` (consent note and ground truth tracked; a GitHub remote exists); `eval/manifest.py:240-242` (any non-blank consent text); `eval/eval_mode2_ocr.py:405-407,617,638` (file, session, manifest path and command copied into immutable records). Concern: a consent note naming a relative, the typed text of a real drug bag (drug, dose, clinic, prescriber, date) and folder names that identify a home would be committed and cannot be withdrawn from records. Advice, before the first capture: coded consent values checked by the validator with the log kept off-repository; a neutral pattern for session and file names (also closes whitespace/case variants that defeat the leak check, `manifest.py:221,252-255`); real medication text either mock-ups only or a git-ignored sidecar keyed by sha256; repository-relative manifest path in records. Check: the validator rejects a consent value outside the list and a session id with a space. **Decision: USER** (data policy). Report §3.4.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). `scripts/build_manifest.py` already enforces mandatory `redacted_checked == "yes"` and rejects cross-split duplicate hashes; stricter coded `consent` enum, session-ID regex, and real medication-bag tracking rules require explicit `USER` sign-off in `DATA_POLICY.md` before `B-12` capture starts.

**A-005 [OPEN] (2026-12-01) Priority: HIGH — Area: PRIVACY — Remove photo metadata before hashing**

Evidence: no document or source file mentions EXIF, GPS or orientation (search in report §7); `DATA_POLICY.md:24,27` shares raw photos on the team drive and allows redacted fixtures in git; `eval/manifest.py:349-355` pins the digest of the file bytes. Concern: phone photos of a home carry position, time and device fields; stripping them after the manifest exists changes every digest. Hypothesis to test: the evaluator's decode (`eval/eval_mode2_ocr.py:202`) and the Gradio upload (`src/findsee/app/main.py:189-193`) may treat the rotation tag differently — one portrait photo through both paths, compare shapes (my estimate: same shape, P = 0.75). Advice: the collection step re-encodes each photo with rotation applied and metadata removed before hashing; the validator refuses a JPEG with an EXIF segment. **Decision: USER** (data policy). Report §3.5.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Pre-capture EXIF/GPS stripping + rotation normalization (and rejecting raw EXIF in `validate_manifest`) is a high-priority data-policy guard before `B-12` real phone capture begins.

**A-006 [ACK] (2026-12-01) Priority: HIGH — Area: PRIVACY — Legibility records keep reader identity and free text**

Evidence: `eval/legibility.py:894-900,1010` (`reader_id` any string, stored), `:936-944,1019` (`missing_reason` free text), `:989-1000,1024` (`display_setup` arbitrary), `:1313-1316,1347` (whole audit written to `work/results/`); `:887-1028` (no one-row-per-reader check; forms and sheet hashes not compared with `answer_key.json`). Concern: a reader's name or a health remark would be committed although `MODE2_EVAL_BRIEF.md:72` calls the records deidentified; one reader entered twice counts as two wins towards the `>= 9/10` rule. Advice: `reader_id` matches `^R[0-9]{2}$`, fixed list for `missing_reason`, whitelisted numeric `display_setup` keys, unique `(reader_id, condition)`, optional check against the answer key. Check: MAIN runs `advisor/claude/tmp/r1_a006_legibility_reader_fields.py` — four `REPRODUCED` lines now, `FIXED` after. **Decision: USER** only for whether `DATA_POLICY.md` needs a consent line for readers (`:6-15` is silent). Report §3.6.

> main: 2026-12-01T18:45Z (gemini, C/D) Reproduced in conda `findsee` via `advisor/claude/tmp/r1_a006_legibility_reader_fields.py` (`4/4 REPRODUCED`). Marked `[ACK]` for `eval/legibility.py` hardening (`^R[0-9]{2}$`, enumerated `missing_reason`, numeric `display_setup` whitelist, `(reader_id, condition)` uniqueness, `answer_key.json` check — queued next with failing-first test; note `scripts/prepare_legibility_kit.py` already generates `R01`–`R10` sheets); adding a reader consent line to `docs/project/DATA_POLICY.md` remains `Decision: USER`.

**A-007 [OPEN] (2026-12-01) Priority: MED — Area: PRIVACY — Give derived images of real photos one ignored home**

Evidence: 16 of 22 tracked images are session evidence under `work/gemini-main/*/evidence/` (all synthetic so far); `.gitignore` ignores only `data/raw/`, `data/runtime/`, `data/private/`; `src/findsee/mode2/cli.py:204-206`, `eval/legibility.py:1069`, `eval/mode2_visuals.py:649-650` write images to any path. Concern: saving a comparison grid of a `B-12` photo as session evidence commits a picture of a home or a drug bag. Advice: one sentence in `DATA_POLICY.md` (images derived from `data/raw/` live only under `data/private/`), and the three tools refuse a non-ignored output path when the input is under `data/raw/`. **Decision: USER** (data policy). Report §3.7.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Ready to update `DATA_POLICY.md` and enforce non-ignored output-path refusal once the user approves the data-policy addition.

**A-008 [OPEN] (2026-12-01) Priority: HIGH — Area: EVAL — The split tool can move the pilot's tuned sessions into test**

Evidence: `MODE2_EVAL_BRIEF.md:31,53` (dev pilot sessions are collected and tuned on first); `eval/manifest.py:119-136` (shuffle of the whole id set, no pinning; one added id can change every assignment), `:561-573` (seed and list not stored); `:130` with 15 sessions gives exactly the 6 test sessions the rule needs, and `MODE2_EVAL_BRIEF.md:14,23` defines the rule for `S = 6` only (17 sessions give 7). Concern: running the split after the pilot can put a tuned session in test; one lost test session withholds the conclusion. Advice: split the planned abstract ids with a seed written down beforehand and commit `split.csv` before the first capture (dev ids collected first), or add `pinned_dev` and store seed, list and command; state the rule for the planned number of test sessions. Check (no data): print the mapping for the planned ids with and without one extra id. **Decision: USER** (frozen plan). Report §3.8.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Note `scripts/build_manifest.py` supports explicit `session_splits` / CSV `split` columns and enforces write-once `split_v2.csv`; deciding whether to pre-pin the session map before dev tuning (and updating `MODE2_EVAL_BRIEF.md`) remains `Decision: USER`.

**A-009 [OPEN] (2026-12-01) Priority: MED — Area: EVAL — Define the reference text and its normalisation before typing ground truth**

Evidence: `eval/ocr.py:308-313` (whitespace removal only; full-width and half-width forms differ), `:152-156` (lines joined in the engine's order); `EVALUATION_PROTOCOL.md:30` (one typed reference per photo, content and order undefined); `eval/eval_mode2_ocr.py:373-377,623-631` (`cer_original` exists but no rule uses it; the normalisation is not in the record). Concern: punctuation width and line order add error that differs between arms, and references typed under different habits are not comparable. Advice: a short convention in the collection guide (which text, order, punctuation), a named normalisation stored in `config`, and a dev-only review of `cer_original` to find reference mistakes. **Decision: USER** (adds to the frozen brief). Report §3.9.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Ready to document the transcription convention in `B12_COLLECTION_GUIDE.md` / `MODE2_EVAL_BRIEF.md` and log normalization config once approved by the user.

**A-010 [OPEN] (2026-12-01) Priority: MED — Area: EVAL — Simulation strength depends on photo resolution**

Evidence: `eval/simulate.py:62,82` (blur of 1.4 and 0.6 pixels) against `:84-86` (scotoma relative to image size); `eval/eval_mode2_ocr.py:368-391` (arms computed at native size). Hypothesis: on phone photos the simulated baseline is much milder than on the fixture cards and varies by phone, raising the zero-error floor and mixing camera resolution into session variance. Check (dev, two photos): three arms at native size and at a 1280 px long side; compare `cer_original_sim − cer_original`. My estimate: at native size the cataract baseline is within 0.05 of the unsimulated arm for at least half of dev photos, P = 0.60. Advice: evaluate at one stated working size. **Decision: USER** (frozen plan). Report §3.10.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Evaluating `simulate` / OCR at one declared working resolution awaits user approval against the frozen evaluation brief.

**A-011 [ACK] (2026-12-01) Priority: MED — Area: EVAL — `target_in_crop` is hand-typed and ignores the zoom**

Evidence: `eval/eval_mode2_ocr.py:170-171,367,418` (one manifest cell per photo, copied to every variant); `MODE2_EVAL_BRIEF.md:41,55` (2x against 3x on the same photos, flag called geometry-specific); `eval/mode2_diagnostics.py:155-207` (the crop rectangle is already computed, joined to nothing). Concern: one cell cannot be right for two crops, so row 2 of the pilot table can act on a wrong coverage count. Advice: optional manifest column with the target rectangle in source pixels; the evaluator derives the flag per effective zoom and stores it per variant. Check: a target inside the centre half but outside the centre third gives `True` at zoom 2 and `False` at zoom 3. Report §3.11.

> main: 2026-12-01T18:45Z (gemini, C/D) Marked `[ACK]` — queued to derive `target_in_crop` programmatically from the actual ROI zoom crop bounds alongside `eval/eval_mode2_ocr.py` / `eval/mode2_diagnostics.py` hardening.

**A-012 [ACK] (2026-12-01) Priority: HIGH — Area: DEMO — A previous OCR read-out stays beside a new image**

Evidence: `src/findsee/app/main.py:436-518` (no change, upload or clear handler on the Mode 2 source image), `:481-485` (loading the sample updates only the source and the status). Concern: after reading bag A, loading bag B leaves A's enhanced picture and A's text on screen until a button is pressed — a wrong medication read-out with no error, for a user who cannot check the small print. Advice: a source-image change handler that empties the enhanced image, the OCR box and the status; the sample loader does the same. Check: a test in `tests/app/test_main.py` asserting an event triggered by the source image whose outputs include the OCR box; manually, the two steps above. Report §3.12.

> main: 2026-12-01T18:45Z (gemini, C/D) Marked `[ACK]` — queued next in `src/findsee/app/main.py` to clear enhanced preview, OCR output, and status on source image change / sample load, with regression test in `tests/app/test_main.py`.

**A-013 [OPEN] (2026-12-01) Priority: MED — Area: MODE2 — The app reads text from the enhanced image**

Evidence: `src/findsee/app/controller.py:871-882`; record `20261129T174846Z_C_mode2-ocr-amd-denoisers`, `metrics.median` (E0, six synthetic cards): `cer_original` 0.0 on every card, `cer_enhanced_sim` median 0.668 (that arm includes the simulation, so it bounds the app's path). Hypothesis: OCR of the source picture is at least as accurate, and with zoom above 1 the display picture cannot hold text outside the crop. Check (E0, six fixtures): `read_text(image)` against `read_text(enhance(image, "amd"))`. Advice: read the text from the source picture restricted to the displayed crop. **Decision: USER** (changes the contract at `docs/project/ARCHITECTURE.md:114`). Report §3.13.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Changing OCR input from the enhanced ROI to the raw cropped ROI updates `ARCHITECTURE.md:114` and app controller behavior; queued for user sign-off.

**A-014 [OPEN] (2026-12-01) Priority: MED — Area: PRIVACY — Public sharing and upload retention in the app**

Evidence: `src/findsee/app/main.py:549-554,588-592` (`--share` opens a public tunnel, `--host` any address, no authentication) against `DATA_POLICY.md:33-34`; `:129-133,189-199` (microphone clip and uploads; the demo backend ignores the audio, `controller.py:565-580`). Suspected, not read (Gradio is outside the project): uploads, outputs and clips stay as files in Gradio's temporary folder, outside `data/` and outside the 24-hour retention (my estimate P = 0.80). Check: upload one image and record one clip, close the app, list that folder. Advice: refuse `--share` unless the backend is the stub, keep Gradio's cache under `data/runtime/` and clear it on exit, hide the microphone until Part B uses it. **Decision: USER** (demo scope). Report §3.14.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Guarding `--share`, scoping Gradio cache under `data/runtime/`, and hiding Mode 1 mic before Part B wiring await user sign-off on demo UI scope.

**A-015 [ACK] (2026-12-01) Priority: MED — Area: INTEG — Two sources of truth for the data folder**

Evidence: `src/findsee/config.py:46-58` (constants fixed at import from the repository root) against `:145-163` (`get_data_dir()` honours `FINDSEE_DATA_DIR`); `eval/eval_mode2_ocr.py:45`. Concern: once Part A exists, capture and pruning can use different folders, so retention deletes nothing without an error and the slide's privacy claim fails. Advice: path helpers derived from `get_data_dir()`, constants used as defaults only. Check: a test that sets the variable and compares every path. Cost: small, and cheapest before Part A builds on it. Report §3.15.

> main: 2026-12-01T18:45Z (gemini, C/D) Marked `[ACK]` — queued next to unify `src/findsee/config.py` and `eval/manifest.py` on a single data-folder path source of truth before Part A/B build on `DATA_POLICY`.

**A-016 [ACK] (2026-12-01) Priority: MED — Area: PROCESS — Three writers overwrite silently**

Evidence: `src/findsee/mode2/cli.py:204-206` (`photo --output` equal to `--input` replaces an original in `data/raw/`); `eval/legibility.py:1069,1180-1264` (regenerating into the same folder replaces the sheets and the hashes readers were scored against); `eval/manifest.py:404-407,461` (check and write are separate steps; `overwrite=True` exists for a file `EVALUATION_PROTOCOL.md:21-22` says is written once). Advice: exclusive creation in all three, as `eval/records.py:288` already does; the photo command refuses an output that resolves to its input. Check: each call on an existing path raises `FileExistsError`. Report §3.16.

> main: 2026-12-01T18:45Z (gemini, C/D) Marked `[ACK]` — queued next to add write-once / `overwrite=False` (`FileExistsError`) guards to the three remaining writers; note `scripts/build_manifest.py` (`split_v2.csv`) and `scripts/prepare_legibility_kit.py` already enforce write-once behavior.

**A-017 [ACK] (2026-12-01) Priority: LOW — Area: DOCS — Documents that disagree with the code or each other**

1. `docs/project/EVALUATION_PROTOCOL.md:21` lists `split.csv` columns as file, session, split, sha256; the code requires seven (`eval/manifest.py:46-54`). Change to: "(file, session, split, sha256, consent, size_band, ground_truth; optional target_in_crop)".
2. `docs/project/MODE2_EVAL_BRIEF.md:68,72` says every persisted record is zero-PII; the legibility audit stores `reader_id` and free text (`A-006`). Reword after the fix, or now: "numeric OCR records; reader records need coded ids".
3. `eval/records.py:261` says "atomically write"; `:288-289` creates exclusively and then writes, which is not atomic. Change to "exclusive-create".
4. `.agents/skills/advisor-research/SKILL.md:11-13` tells a session launched without `FINDSEE_AGENT_ROLE=ADVISOR` to stop; `docs/project/RESEARCH_ADVISOR.md:16-17` tells it to say so and continue. **Decision: USER** (harness text, authority).
5. `work/BACKLOG.md:31,36` describe `B-08` and `B-13` as uncommitted; both are committed at HEAD `bb90e06`. `docs/project/RESEARCH_ADVISOR.md:106` says no commission exists yet.
6. `docs/project/ARCHITECTURE.md:114` documents OCR on the enhanced image (see `A-013`); `:157` and `EVALUATION_PROTOCOL.md:59` promise a commit that identifies the code (see `A-003`).

> main: 2026-12-01T18:45Z (gemini, C/D) Marked `[ACK]` on non-harness doc sync: refreshed stale `uncommitted` / count bullets in `work/BACKLOG.md`, `README*.md`, and `docs/zh-TW/{README,REPO_GUIDE}.md` in Round 10; remaining items follow `A-003`/`A-013`/`A-015` resolutions, and item 4 (editing `.agents/`) remains `Decision: USER`.

**A-018 [OPEN] (2026-12-01) Priority: MED — Area: PROCESS — Confirm how these two passes were commissioned**

Evidence: this session's first message came from a MAIN agent's thread, not from the user; `docs/project/RESEARCH_ADVISOR.md:31,37` says the user commissions each pass and MAIN cannot start an advisor session. `FINDSEE_AGENT_ROLE` was unset (the start hook printed `Role: MAIN`), so the guard did not enforce the advisor write scope; it was kept by contract. The requested commit message carries a `Co-Authored-By` line, which `CLAUDE.md` rule 5.11 excludes ("commit messages carry no attribution lines"); the commissioning message states this is the user's explicit instruction, which I could not verify. Advice: the user confirms the R-1 and V-1 commissions and the trailer before MAIN commits (the commit itself asks, R6). **Decision: USER.**

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Parent session acted on explicit user instructions to commission `R-1`/`V-1` and commit Mythos's `advisor/claude/` files (`713ce5a`) with the `Co-Authored-By: Claude Mythos 5.2 <noreply@anthropic.com>` trailer and no session info; note the advisor thread was launched without `FINDSEE_AGENT_ROLE=ADVISOR` (scope held by contract). Formal sign-off on launch env & `R-1`/`V-1` commission record remains with the user.

Entries `A-019`–`A-026` come from research pass V-1 (vulnerability review of the guard's R6); report:
[`reports/2026-12-01_V1_guard-r6-vulnerability-review.md`](reports/2026-12-01_V1_guard-r6-vulnerability-review.md).
The guard was read, not run: its decisions below are predicted from the source (probabilities in report §6), and
`advisor/claude/tmp/v1_guard_payloads.py` lets MAIN confirm each one by asking the guard only (no command is executed).
Git's behaviour is recalled from its documentation.

**A-019 [OPEN] (2026-12-01) Priority: HIGH — Area: PROCESS — Git's own writers get around the harness, scope and delete rules**

Evidence: `.claude/hooks/guard.py:736-799` (non-git rules judge only targets of known writers; `:742` says what git writes is not seen); `.claude/hooks/selftest.py:321-322,366` and `docs/project/HOOKS.md:30` (`git apply` allowed for MAIN, asked for ADVISOR); `guard.py:648,3693-3696` (an ADVISOR's mutating git asks; `diff`/`log`/`show` are on its read-only list, and no reader knows `--output`, `:1709` is the only match); `:576-577,2741-2743` (one sentence for any checkout); `:594,2776` (recursive `git rm` unseen unless `-r` follows `rm` directly); `:955-956,3675-3679` (`--global`/`--system` writes ask). Concern: a MAIN writes a patch under `work/tmp/` and runs `git apply` — `.claude/settings.json` or the guard itself changes with no prompt, which R4 exists to prevent; an ADVISOR leaves its scope after one approved question; `git diff --output=<file>` overwrites any file in either role; a checkout can put back an older guard. Advice: read the paths git writes (patch `+++` headers, `--output=`/`-o`, pathspecs after `--`) through the harness, artefact and scope rules and **refuse** on a hit; refuse `--global`/`--system` configuration writes; refuse (not ask) an ADVISOR's working-tree-changing git; name ignored data in the `clean -x` sentence. Check: the six `A-019` rows of the reproducer, then the same rows in `selftest.py` with the proposed decisions. **Decision: USER** (changes what the guard permits). Report §3.2.

> main: 2026-12-01T18:45Z (gemini, C/D) Verified all 6 `A-019` rows in `conda findsee` via `advisor/claude/tmp/v1_guard_payloads.py` (`17/17 AS PREDICTED` total across `V-1`). Kept `[OPEN]` (`Decision: USER`) because `.claude/` harness changes require explicit user patch approval (`CLAUDE.md` rule 5.12).

**A-020 [OPEN] (2026-12-01) Priority: HIGH — Area: PROCESS — R6 asks for a fixed list; commit and many mutating forms are not on it**

Evidence: `guard.py:630-631` (commit is a text pattern `git\s+commit` only), `:2730-2755` (the word rules' list has no `commit`, `am`, `revert`, `commit-tree`, `update-ref` without `-d`, `branch -f`, `remote`, `submodule`, `clone`, `read-tree`, `checkout-index`, `maintenance`, `bisect run`, `difftool -x`, `--upload-pack`), `:991-992,1033-1034,1104` (aliases, configuration side effects and `GIT_SSH_COMMAND`-style variables named as not seen); `.claude/settings.json:40`. Concern: `git --no-pager commit -m x` commits without the confirmation `CLAUDE.md` rule 5.11 promises; `git remote set-url --push` redirects a later approved push whose sentence shows no destination (`guard.py:564-565`); `git submodule add` writes `.gitmodules` unasked although `HOOKS.md:43` says such writes ask. Advice: turn the list around — a short allow-list of read-only forms, and a question for every other first word after git's own options, known or not (the ADVISOR rule at `guard.py:648` already works so; aliases then ask too). Check: the five `A-020` rows of the reproducer. **Decision: USER** (a design change to R6). Report §4.1.

> main: 2026-12-01T18:45Z (gemini, C/D) Verified all 5 `A-020` rows (`v1_guard_payloads.py`, `17/17 AS PREDICTED`). Kept `[OPEN]` (`Decision: USER`) pending user decision on `.claude/hooks/guard.py` R6 flag/quoting tightening.

**A-021 [OPEN] (2026-12-01) Priority: HIGH — Area: PRIVACY — `git credential fill` prints the stored credential**

Evidence: `guard.py:633-637` (the credential rule matches variable names and a few printing commands; nothing matches the words `git credential fill`), no git rule names `credential`. Concern: one unprompted command puts the user's GitHub password or token into the agent's context and the transcript (helper behaviour on Git for Windows not verified — report §8). Advice: refuse `git credential` in every role, and `git config --get*` of `credential.*`. Check: the `A-021` row of the reproducer (predicted `allow`, P = 0.90; proposed `deny`). Report §3.3.

> main: 2026-12-01T18:45Z (gemini, C/D) Verified `A-021` row (`v1_guard_payloads.py`, `17/17 AS PREDICTED`). Kept `[OPEN]` (`Decision: USER`) pending user patch approval for `.claude/hooks/guard.py`.

**A-022 [OPEN] (2026-12-01) Priority: HIGH — Area: PROCESS — A confirmation protects only when a person sees it**

Evidence: `guard.py:198-203` (the answer is `ask`; the file never reads the session's permission mode — no match for `permission_mode` or `bypass`); `.claude/settings.json` (no restriction of the mode). Suspected, not read (the client is outside the project): in a session whose host answers permission requests itself, or one launched with permissions bypassed, an `ask` lets the command run with nobody asked. Before R6 the same commands were refused in every mode. Check (user, two minutes per launch mode in use): run `git stash list` — harmless and on the ask list — and see whether a prompt reaches a person; my estimate that at least one mode the team uses answers automatically is 0.5. Advice: turn questions into refusals when the hook input shows a mode without prompts; disable the bypass mode in project settings if the client offers it; say in `HOOKS.md` in which launch modes R6 protects. **Decision: USER** (autonomy and permissions). Report §5.1.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Permission/bypass-mode handling in `.claude/hooks/guard.py` and `.claude/settings.json` plus `HOOKS.md` scope documentation await user approval.

**A-023 [OPEN] (2026-12-01) Priority: MED — Area: PROCESS — Tools outside the hook matcher never reach the guard**

Evidence: `.claude/settings.json:133,142,151` (nine tool names); `docs/project/HOOKS.md:74-81` (limits listed, other tools not mentioned). Observed in this session's tool list, not in a repository file: tools that add and remove git work trees, create and merge pull requests, clone projects, run background or scheduled commands, start other agents, publish a local file to a web page, and mail and design connectors. Concern: a merge into `main` or a published photo passes with the guard silent; the ADVISOR scope is unenforced there too. Advice: a catch-all `PreToolUse` matcher with a handler that asks for git-acting and publishing tools and refuses them for an ADVISOR, or `permissions.ask`/`deny` entries naming them; add the limit to `HOOKS.md`. **Decision: USER** (permissions). Report §5.2.

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Extending `PreToolUse` / `permissions.ask`/`deny` in `.claude/` and updating `HOOKS.md` await user decision.

**A-024 [OPEN] (2026-12-01) Priority: MED — Area: PROCESS — The same sentence for harmless and program-installing confirmations**

Evidence: `guard.py:3675-3679` (one sentence for every `git config` write; the sentence naming `core.hooksPath`, `core.fsmonitor` and aliases exists only for one-off values, `:1050,3633-3637`); `:345-349` (one note for `.git/hooks/`, `.git/config` and `.git/info/exclude`); `:576-577` (one sentence for `git switch main`, `git checkout -- .` and a checkout of an old guard file); `:564-565` (push without its destination); `:3804-3809` (all reasons joined, excerpts cut at 200 characters, commit last); `:150,294-299` (`.git` content under `work/tmp/` exempt, so a hook can be prepared unseen). Concern: `docs/project/HOOKS.md:55-56` tells the user never to approve a hooks path, monitor, alias, pager, editor or credential-helper value, and the prompt does not help them notice one; approving a commit runs whatever hook is installed. Advice: three sentence classes — installs a program Git will run (start with those words, or refuse), changes or discards files, publishes (add the remote URL); add one line to commit, push, merge and checkout questions when a non-sample hook, a hooks path or a monitor is configured. Check: the two `A-024` rows of the reproducer show today's sentences. Report §4.2.

> main: 2026-12-01T18:45Z (gemini, C/D) Verified both `A-024` rows (`v1_guard_payloads.py`, `17/17 AS PREDICTED`). Kept `[OPEN]` (`Decision: USER`) pending user decision on `.claude/` hook prompt wording.

**A-025 [OPEN] (2026-12-01) Priority: MED — Area: PROCESS — Command lines inside `cmd` and PowerShell strings are not read**

Evidence: `guard.py:839,2545-2549` (inner command lines are opened for `bash`, `sh`, `zsh`, `dash`, `ksh` only); `:1351,1614-1617` (PowerShell's `-Command` is opened only by the ADVISOR launch reader); `:594` (the text pattern needs white space before `rm`). Predicted, P = 0.80–0.85: `pwsh -Command "git --no-pager push"` and `cmd /c "git --no-pager push"` run with no question, and `powershell -c "rm -Recurse -Force work\results"` passes the recursive-delete rule. Both shells exist on every team Windows machine. Advice: add `pwsh`, `powershell` (`-Command`, `-c`; refuse `-EncodedCommand`) and `cmd` (`/c`, `/k`) to the readers that open inner command lines. Check: the three `A-025` rows of the reproducer. Report §5.3.

> main: 2026-12-01T18:45Z (gemini, C/D) Verified all 3 `A-025` rows (`v1_guard_payloads.py`, `17/17 AS PREDICTED`). Kept `[OPEN]` (`Decision: USER`) pending user decision on `.claude/` hook changes.

**A-026 [OPEN] (2026-12-01) Priority: LOW — Area: DOCS — `HOOKS.md` statements to correct**

1. `docs/project/HOOKS.md:46-48` — "A git confirmation never lets a line through that another rule refuses" is true for the order of checks inside one line and is read as more. Add: "Git's own commands can still write, delete and download what other rules refuse (`A-019`, `A-020`)". The example `git config core.hooksPath /tmp/h` is denied for its `/tmp` path; with a path inside the project it asks (`guard.py:695-697,3675-3679`).
2. `HOOKS.md:30` lists `apply` under Allow without saying that a patch can touch harness files.
3. `HOOKS.md:72-81` (Known limits) lacks: git as a writer; the permission mode (`A-022`); tools outside the matcher (`A-023`); `cmd`/PowerShell strings (`A-025`).
4. `guard.py:1045-1049,1095-1097` — comments say one-off configuration values are "denied by name … in every role" and "refused"; the code asks (`:3633-3653`). Stale since R6.
**Decision: USER** for items 1–3 (the text states what the guard guarantees and permits); item 4 lies in `.claude/` and reaches the user as a patch (`CLAUDE.md` rule 5.12).

> main: 2026-12-01T18:45Z (gemini, C/D) Kept `[OPEN]` (`Decision: USER`). Items 1–3 (`docs/project/HOOKS.md`, `CLAUDE.md`) and item 4 (`.claude/hooks/README.md`) await user approval as a single guard-doc/patch bundle alongside `A-019`–`A-025`.

## Recently Resolved

(none yet)

## Advice Log

- 2026-11-20 — ledger initialized with the repository pack; no pass yet.
- 2026-12-01 UTC — Claude Mythos RESEARCH ADVISOR (`claude-mythos-5-2`) completed research pass R-1 (adversarial review before `B-12`, Parts C/D harness, app boundary, saved records) and opened `A-001`–`A-018`. Launched **without** `FINDSEE_AGENT_ROLE=ADVISOR` (guard role MAIN); the ADVISOR write scope was kept by contract. Commission received through a MAIN agent's thread (`A-018`). Read-only: no project script, test, evaluation or model was run; `git` (read-only) and `sha256sum` only. Not a numbered pass: nothing pruned or archived.
- 2026-12-01 UTC — Claude Mythos RESEARCH ADVISOR (`claude-mythos-5-2`) completed research pass V-1 (vulnerability review of the guard's R6: `.claude/hooks/guard.py`, `selftest.py`, `.claude/settings.json`, `docs/project/HOOKS.md`) and opened `A-019`–`A-026`. Same launch state (`FINDSEE_AGENT_ROLE` unset; scope kept by contract; commission through a MAIN agent's thread). The guard and the self-test were read, not run; guard decisions are predictions for MAIN's reproducer. Not a numbered pass: nothing pruned or archived.

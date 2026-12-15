# Part B voice: PR #3 takeover, branch sync and review fixes

- **Session:** `B-20261215T0340Z-claude-5b31` (Claude MAIN, user-assigned takeover of PR #3 from its author).
- **Branch:** `part-b/voice` (worktree `work/tmp/pb-wt`), merged with `origin/part-a/mode1` (`47e7ea6`) and then
  `origin/main` (`f361584`); no rebase, no force-push. Part A is not on `main` yet, so PR #3 now carries Part A's
  current branch as well; the three early Part A commits the branch had are ancestors of `part-a/mode1` and were not
  replayed.
- **Environment:** conda `findsee`, Python 3.11.18, Windows 10 (i7-11370H, CPU). `faster-whisper` is not installed
  here: no live recognition, microphone, Windows/eSpeak voice or Ollama call was exercised; engines are mocked.

## Merge resolution

- `PROGRESS.md`, `work/WORKBOARD.md`: both sides' entries kept.
- `docs/project/ARCHITECTURE.md`, `docs/zh-TW/ARCHITECTURE.md`: Part A's `index_photo`/`index_video` row and eval
  list kept, Part B's implemented voice rows kept; "voice integration pending" and "on `part-b/voice`" removed.
- `src/findsee/mode1/ui.py`: Part A's empty-photo message kept with Part B's extra voice outputs.

## Review findings (review `PRR_kwDOV1Kv-88AAAABeF89sw`, 2026-12-12)

1. **Test-split access (high).** `eval/eval_voice.py` refuses `--split test` before reading the manifest, with or
   without `--write-record`. The manifest now hashes every row (both splits) and refuses a repeated audio digest, so
   a copy under another name or session cannot sit in both splits. Tests: `tests/eval/test_eval_voice.py`.
2. **Evaluation isolation (high).** Each run uses a fresh store in a temporary folder under `work/tmp/`
   (`FINDSEE_DATA_DIR` set and restored), seeded with the committed Part A fixture
   `tests/fixtures/mode1/lastseen_demo.json` (Wikimedia Commons photos, annotation boxes as score-1.0 sightings) and
   a fixed clock. The operator store is never opened or pruned; a vision model only sees fixture crops. New metrics:
   `location_accuracy` (answered room = newest fixture room of the expected item), `lookup_hits`, `lookup_misses`;
   the record adds the fixture script and annotation SHA-256. Test: an expired sentinel in the operator store
   survives a run, and the caller's `FINDSEE_DATA_DIR` is restored.
3. **Stale voice output (medium).** The demo scene, detailed photo, video upload and history browsing now clear the
   transcript, the spoken answer and the voice status, as the photo upload already did. Test:
   `tests/mode1/test_voice_ui.py::test_indexing_actions_clear_the_previous_voice_answer`.
4. **Vision configuration (medium).** `findsee.voice.describe.check_vision_model` rejects empty, `cloud`, `/` and
   `@` tags; `python -m findsee.mode1` calls it before the detector, store or camera, `VoiceBackend` before
   pruning, the evaluator before the manifest. A failing local service still returns the metadata answer and logs
   only the exception class. Tests: `tests/voice/test_voice_startup.py`.
5. **Setup and evidence (medium).** `docs/project/ENVIRONMENT.md` and its zh-TW mirror gain a "Part B voice
   search" section (requirements, model folder, Windows zh-TW SAPI / eSpeak NG, cloud-disabled Ollama via
   `OLLAMA_NO_CLOUD=1` or `disable_ollama_cloud`, CLI flags) linking `docs/zh-TW/PART_B_VOICE.md`; the guide and the
   document indexes are updated. Timing stays labelled WAV-ready; time to audible start still needs a browser
   measurement (WORK_SPLIT B).

Smaller points: stage comments in the evaluation loop; the voice callback logs transcription and synthesis failures
by exception class only (no transcript, room or path). Part B Python files converted to 7-bit ASCII with `\uXXXX`
escapes (prompt text verified identical). The metadata answer for uploaded photos says 上傳 (upload), matching the
Part A UI wording.

## Verification

- Full suite: 1552 passed, 1 skipped (local YOLO-World/CLIP test), 6 subtests.
- Slim CI simulation (torch, ultralytics, clip, paddle hidden): 1551 passed, 2 skipped.
- `ruff check --select E9,F63,F7,F82 .` clean; CI unit tests OK; `git diff --check` clean for this session's
  edits (against `main`, the inherited Part A record `work/codex-main/CI-20261214T1659Z-codex-inf/RESULTS.md`
  ends with a blank line; left as is).
- Real HTTP start: `ci/serve_check.py -- python -m findsee.mode1 --voice --port 8871` ok (122 components, 5.2 s);
  offline demo ok (55 components).

## Hosted CI round 1 (e8c6fca): two Windows-only failures, fixed

- `describe_location` built its time with `strftime("%m月...")`; on the Windows runner (non-Chinese C locale) that
  raises `UnicodeEncodeError`. Pre-existing in `4b7f2a6`. The time is now formatted from the numeric fields.
  Test: `tests/voice/test_voice_startup.py::test_answer_time_does_not_depend_on_the_c_locale`.
- Part A `capture._save_frame` names snapshots by microsecond; the Windows runner's clock returned the same
  microsecond for two best frames of one video, so `index_video` raised `FileExistsError` (first time Part A ran on
  hosted Windows). A taken name now moves the capture 1 us later (at most 1000 tries; never overwrites; stored time
  equals the name). Test: `tests/mode1/test_capture_names.py`. Local suite: 1554 passed, 1 skipped.

## Codex re-review (work/codex-main/B-20261215T0430Z-codex-review/REVIEW.md)

- Blocking 1-2 = the two Windows failures above (fixed in `c995f7b`).
- 3: `http.client.HTTPException` (e.g. `IncompleteRead`) from the local vision server now falls back to the
  metadata answer too; test added.
- 4: the record's command shows `--vision-model <local tag>` when one was used (the tag itself is in `config`).
  Aggregate counts of vision fallbacks are not recorded (deferred; the vision path is opt-in and unmeasured).
- 5: verification wording above qualified; new test: a voice answer followed by older-photo selection clears the
  voice outputs. Local suite: 1556 passed, 1 skipped.

## Gemini review (work/gemini-main/B-20261215T0430Z-gemini-review/REVIEW_PR3.md)

- Blocking 1: Windows PowerShell is started with `-ExecutionPolicy Bypass` (this child process only; fixed ASCII
  script), so the zh-TW SAPI voice works on stock Windows clients whose policy is Restricted.
- Blocking 2: `tts._run` sends the text as UTF-8 bytes and discards engine stdout/stderr unread, so CP950 error
  text no longer raises `UnicodeDecodeError` and the eSpeak NG fallback still runs.
- 3: `location_accuracy` now requires the right item as well as the right room (a failed parse that finds nothing
  no longer counts as a correct miss); the record's limitations state that the fixture covers 4 of the 7 items.
- 4: decoder exceptions outside OSError/ValueError/RuntimeError (PyAV on a corrupt upload) are re-raised as
  `RuntimeError` naming only the class, so the UI's sanitized fallback handles them.
- 5: manifest rows with surplus cells or a blank path are refused with a clean `ValueError`.
- 6c: a punctuation-only model reply adds no empty clause.
- Deferred (low): Simplified aliases for the newer Taiwan synonyms, low-confidence hedging in the voice wording,
  WSL `powershell.exe` interop, macOS `say`, extra UI fallback tests.
- Tests added for each fix. Local suite 1562 passed, 1 skipped; slim CI simulation 1561 passed, 2 skipped.

## Merge verdicts and docs / zh-TW review

- Codex: MERGE at `40fc8ca` (follow-up in its REVIEW.md). Gemini: MERGE at `40fc8ca` (follow-up in REVIEW_PR3.md).
  Hosted CI on `40fc8ca`: 13/13 checks passed.
- Docs and Traditional Chinese review by a Gemini 4 Neon subagent
  (`work/gemini-main/DOCS-20261215T0500Z-gemini-zh/REVIEW.md`, 27 findings): 26 applied, #21 deferred (rewriting
  the Whisper `initial_prompt` changes recognition and needs a measurement first).
  - Spoken answers: no leading zeros and 整 on the hour ("4月5日8點整"); camera answers say "最後一次看到手機，
    是…在客廳。"; the vision clause says 照片裡看起來…; the vision prompt asks for a short position without
    mentioning the red box and says 畫面外 instead of the contradictory 框外. Voice status 無法播放語音.
  - Simplified ASR spellings of the newer Taiwan synonyms (锁匙, 皮夹, 长夹, 短夹, 电话, 马克杯, 保温杯).
  - Docs: 普通話 → 華語（`cmn`）, 依賴 → 相依套件, unverified-engine note in the zh-TW guide, metric names and the
    4-of-7 fixture scope, the seven `expected_item` labels, demo step back to the Mode 1 tab, `voice/` package
    tree and `transcribe` signature in both ARCHITECTURE files, README status banners (the reviewer marked the
    banners and the spoken wording "Decision: USER"; applied under the user's instruction to finish and merge
    without waiting).
- Local suite after the docs commit: 1562 passed, 1 skipped.

## README split: visitors vs developers (user request, 2026-12-15)

- `README.md` and `README.zh-TW.md` are now visitor pages: what FindSee does, how to try it (`--mode1 demo`, no
  model download), privacy and medication safety, status in plain words, team.
- New `DEVELOPMENT.md` (English) and `docs/zh-TW/DEVELOPMENT.md` hold the developer material moved from the old
  READMEs: status with part details, repository map, getting started and workflow, commands (app, tests, voice,
  Mode 2 CLI), coding agents, data rules, document table, live tracking files.
- Pointers updated: `docs/zh-TW/README.md`, `docs/zh-TW/REPO_GUIDE.md` (also its stale "voice pending" lines),
  both `MODE1_PHOTO_GUIDE.md`. Relative links in the changed files checked: none broken.
- This also settles the earlier README restructure item (#23 of the 2026-12-14 docs review), now requested.
- Reviews of the split: Codex MERGE at `b0f3bdf` with four suggestions (follow-up in its REVIEW.md); Gemini NEEDS
  FIXES, no blocker (`work/gemini-main/DOCS-20261215T0600Z-gemini-readme/REVIEW.md`). Applied: the visitor install
  uses `ci/runtime.txt` (the demo's four packages; `requirements.txt` pulls PaddlePaddle, which lacks wheels on
  some platforms), the full install and optional OCR are described separately; privacy bullet limited to what the
  shown launch guarantees (local address, no public sharing, Ollama cloud off before photo descriptions); OCR can
  make mistakes and FindSee gives no prescription or dosage advice; exact button names for the first query and the
  Mode 2 sample; zh-TW wording (拍攝或上傳…, 1 至 3 張, 自動化測試, 安全防護機制（hooks）); developer guides regain
  D7, scheduled camera capture flags and the Mode 2 pipeline names, and say CI runs on pull requests to `main`;
  REPO_GUIDE gains a `ci/` row; CI docs and the photo guide point at `DEVELOPMENT.md`. Not applied: Gemini's
  "Pull Request（PR）" for 合併請求（PR） (the zh-TW docs use 合併請求（PR） throughout since the 2026-12-14 review).

## Not verified / rollback

- Live faster-whisper, SAPI/eSpeak output, Ollama and the browser microphone; no consented recordings exist yet.
- Roll back at runtime by omitting `--voice`; the text path is unchanged.

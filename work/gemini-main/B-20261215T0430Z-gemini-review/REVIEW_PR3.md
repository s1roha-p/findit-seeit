# PR #3 (Part B Voice Search) Merge-Readiness Review

- **Reviewer:** Gemini MAIN (`B-20261215T0430Z-gemini-review`)
- **PR:** https://github.com/s1roha-p/findit-seeit/pull/3 (`part-b/voice` -> `main`)
- **Reviewed head:** `e97a812` (`origin/part-b/voice`, inspected read-only at `work/tmp/pb-wt`, including `bf53537`, `1a91a69`, `e8c6fca`, `c995f7b`, `e97a812`)
- **Verdict:** **DO NOT MERGE** — two small, concrete subprocess portability bugs remain in `src/findsee/voice/tts.py` (`-ExecutionPolicy Bypass` missing for Windows PowerShell `-File`, and strict UTF-8 decoding of unused subprocess stderr/stdout raising `UnicodeDecodeError` on non-UTF-8 output such as CP950 on zh-TW Windows). Once those two lines and a regression test are added, PR #3 is ready to merge.

---

## Severity-Ranked Findings

### Blocking

1. **Blocking · Windows default PowerShell policy blocks the primary TTS path (`src/findsee/voice/tts.py:64`)**
   - `speak()` runs `[powershell, "-NoProfile", "-NonInteractive", "-File", str(script), str(source), str(wav)]` without `-ExecutionPolicy Bypass`.
   - On stock Windows 10/11 client machines, Windows PowerShell 5.1 defaults to `ExecutionPolicy = Restricted` (the lead dev laptop has `LocalMachine = Unrestricted`, which masks this locally). Under `Restricted`, `-File speak.ps1` exits `1` immediately because running `.ps1` files is disabled.
   - `docs/zh-TW/PART_B_VOICE.md:17` and `docs/project/ENVIRONMENT.md:41` instruct teammates to rely on the built-in Windows `zh-TW` SAPI voice out of the box without running `Set-ExecutionPolicy`, so primary Windows TTS will fail on teammates' default Windows setups.
   - **Fix:** Pass `"-ExecutionPolicy", "Bypass"` before `"-File"` in `src/findsee/voice/tts.py:64` (scoped to this single child process; the script is a fixed ASCII literal and answer text travels strictly as UTF-8 file data in `text.txt`). Add a unit test in `tests/voice/test_voice.py` verifying the PowerShell argv list.

2. **Blocking · Strict UTF-8 capture in `tts._run()` triggers `UnicodeDecodeError` on non-UTF-8 stderr/stdout (`src/findsee/voice/tts.py:30-36`)**
   - `_run()` runs `subprocess.run(command, input=text, encoding="utf-8", capture_output=True, timeout=30, check=False)` and never reads `result.stdout` or `result.stderr`, yet forces strict UTF-8 decoding (`errors="strict"`) on both pipes while only catching `(OSError, subprocess.TimeoutExpired)`.
   - **Reproduced** in conda `findsee` on Windows against `tts._run`: feeding CP950 (Big5) stderr bytes — the exact encoding zh-TW Windows PowerShell 5.1 writes for errors such as the `Restricted` execution-policy failure — produced an unhandled `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xb5 in position 0: invalid start byte` traceback in `subprocess._readerthread`.
   - On POSIX (Linux/macOS), `subprocess._communicate` decodes in the calling thread rather than a background reader thread, so any non-UTF-8 subprocess output raises `UnicodeDecodeError` (a `ValueError` subclass, not `OSError`) directly out of `_run()`, aborting the `espeak-ng` fallback and crashing `eval/eval_voice.py:192`.
   - **Fix:** Remove `encoding="utf-8"` and pass binary `input=None if text is None else text.encode("utf-8")` with `capture_output=True` (or pass `errors="replace"`), since stdout/stderr are discarded. Add a regression test feeding invalid UTF-8 stderr bytes to `tts._run()` and asserting a clean `False` return with no exception/thread traceback.

### Non-Blocking

3. **Non-blocking (Medium · Evaluation validity) · `location_accuracy` credits wrong ASR on unseeded items, and the fixture covers only 4 of 7 target items (`eval/eval_voice.py:209-214`, `tests/fixtures/mode1/lastseen_demo.json`)**
   - `tests/fixtures/mode1/lastseen_demo.json` seeds 4 of the 7 `TARGET_ITEMS` (`手機`, `遙控器`, `杯子`, `老花眼鏡`), leaving `藥袋`, `鑰匙`, and `錢包` unseeded (`expected_rooms.get(expected) is None`).
   - At `eval/eval_voice.py:213`, `correct_location += answered_room == (expected_rooms.get(expected) if expected else None)` does not require `answer.query.item == expected` (unlike Part A's `eval/eval_mode1_lastseen.py:423-425`, which reports `lastseen_accuracy = intent_ok and location_ok`).
   - Consequently, if ASR fails completely (`answer.query.item is None`) or confuses one unseeded item (`鑰匙`) for another (`錢包`), `answered_room == None` still increments `correct_location`. Additionally, queries for `藥袋`/`鑰匙`/`錢包` always count as `lookup_misses` and never exercise `--vision-model`.
   - **Suggestion (before E1/E2 collection):** Require `answer.query.item == expected` for `location_accuracy` (or add a joint `lastseen_accuracy`), and document the 4/7 fixture coverage in `limitations` or seed all 7 items when freezing E2.

4. **Non-blocking (Low · Robustness / privacy hardening) · `_on_voice_ask` does not catch PyAV decode errors on corrupt uploads (`src/findsee/app/main.py:433`)**
   - `mode1_audio` accepts `"upload"` (`src/findsee/app/main.py:171`). When `faster-whisper` decodes a corrupt or non-audio upload via PyAV, `av.error.InvalidDataError` / `av.FFmpegError` inherits from `Exception`, not `(OSError, ImportError, RuntimeError, ValueError)`.
   - An unhandled PyAV error escapes `_on_voice_ask`, bypassing the sanitized class-only log at `main.py:434` (allowing server tracebacks that may contain the temp upload path) and leaving prior voice outputs uncleared.
   - **Suggestion:** Convert decoder errors inside `asr.transcribe()` to `ValueError` / `RuntimeError` or handle unexpected decode exceptions in `_on_voice_ask` with class-name-only logging.

5. **Non-blocking (Low · Manifest validation) · `_manifest()` does not reject surplus CSV cells or blank `file` entries (`eval/eval_voice.py:107-116`)**
   - Unlike Mode 2's `eval/manifest.py`, `_manifest()` does not check `if None in row:`; an unquoted comma in `reference` can shift columns when `expected_item` is blank.
   - An empty `file` (`""` or `"."`) resolves to `base` (passing `is_relative_to(base)`) and fails inside `file_sha256` with `IsADirectoryError`/`PermissionError` instead of a clean `ValueError`.

6. **Non-blocking (Low · NLU & wording consistency)**
   - `src/findsee/voice/intent.py:11-12`: `_ASR_ALIASES` covers core items but omits Simplified equivalents of the Taiwan synonyms added in Part A (`src/findsee/config.py:119-130`: `皮夹`, `长夹`, `短夹`, `电话`, `行动电话`, `马克杯`, `保温杯`, `锁匙`).
   - `src/findsee/voice/describe.py:118-123`: unlike `LocalBackend.describe_location` (`src/findsee/mode1/backend.py:314-317`), `voice/describe.py` does not hedge low-confidence sightings (`0.30 <= score < 0.50`) with uncertainty phrasing.
   - `src/findsee/voice/describe.py:136`: if an Ollama reply consists only of Chinese sentence punctuation (e.g. `"。"`), `detail.rstrip(...)` becomes `""` after the `if detail` check, yielding `"照片中可能是。"`; strip punctuation before testing truthiness.

7. **Non-blocking (Low · Portability notes & test coverage)**
   - `src/findsee/voice/tts.py:58`: on WSL (`sys.platform == "linux"`), `shutil.which("powershell.exe")` can find Windows PowerShell via WSL interop and make a wasted failing call with POSIX paths before falling through to `espeak-ng`. (If guarded with `sys.platform == "win32"`, update `tests/voice/test_voice.py:91`, which currently assumes two `shutil.which` calls on every platform.)
   - `src/findsee/voice/tts.py`: macOS does not ship `powershell.exe` or `espeak-ng` by default (`say` is not wired), so macOS users need `espeak-ng` installed on `PATH`; `docs/project/ENVIRONMENT.md:41` documents this requirement accurately.
   - `tests/mode1/test_voice_ui.py`: covers happy-path voice query, all four indexing actions clearing voice outputs, and `older_sighting` history clearing, but does not yet cover `_on_voice_ask` typed-text precedence, ASR failure/empty-speech/TTS failure fallbacks (and class-only logs), `newer_sighting`, or quick-button clearing of voice outputs.

---

## Audit Summary by Focus Area

### 1. Commits `bf53537`, `c995f7b`, and `e97a812`
- **Previous `CHANGES_REQUESTED` fixes (`bf53537`, `1a91a69`, `e8c6fca`):** All five items are properly implemented:
  - Test split refused before reading the manifest with or without `--write-record` (`eval/eval_voice.py:261-262`); full-manifest hashing and cross-split duplicate-digest refusal (`eval/eval_voice.py:95-125`).
  - Isolated evaluation store under `work/tmp/voice-eval-*` via `_isolated_data_dir`, seeded from `tests/fixtures/mode1/lastseen_demo.json` with a fixed retention clock, restoring `FINDSEE_DATA_DIR` in `finally` (`eval/eval_voice.py:135-169,232-248`).
  - Voice outputs (`transcript`, `audio`, `voice_status`) cleared on demo scene, photo, detailed photo, video (`src/findsee/mode1/ui.py:18-27,58-63,120-134,174-179`), history browse (`src/findsee/app/main.py:244-256`), and quick buttons (`src/findsee/app/main.py:461,648-659`). Verified against Gradio 6.32.0 that `gr.Textbox.postprocess(None) -> None` and `gr.Audio.postprocess(None) -> None` clear both component types cleanly, and `gr.Audio.postprocess((16000, read_only_int16))` succeeds cleanly.
  - Vision tag validated at startup (`check_vision_model`) in `mode1/__main__.py:63-71`, `VoiceBackend.__init__` before `super().__init__` pruning (`voice/backend.py:34-35`), `eval/eval_voice.py:263-267`, and `describe_location` (`voice/describe.py:127`).
  - Setup docs added in `docs/project/ENVIRONMENT.md:30-62`, `docs/zh-TW/ENVIRONMENT.md:21-41`, `docs/zh-TW/PART_B_VOICE.md`, `README.md`, `README.zh-TW.md`, `docs/zh-TW/README.md`.
- **Windows CI fix (`c995f7b`):**
  - `src/findsee/voice/describe.py:115-116`: numeric `local.month/day/hour/minute` formatting eliminates C-locale `strftime` `UnicodeEncodeError`. Confirmed via repo grep that all remaining `strftime` calls across `src/` and `eval/` use ASCII-only format strings.
  - `src/findsee/mode1/capture.py:14-15,59-79`: 1 us collision stepping (up to 1000 retries) keeps `"xb"` exclusive creation (never overwrites), preserves `Snapshot.taken_at == filename timestamp` (required by `MemoryStore._sweep_orphans`), preserves chronological order across back-to-back video frames, and closes before unlink on write error.
- **Codex follow-ups (`e97a812`):**
  - `src/findsee/voice/describe.py:5,130` catches `http.client.HTTPException` (e.g. `IncompleteRead`) cleanly with class-only warning.
  - `eval/eval_voice.py:291-293` includes `--vision-model <local tag>` in the E1 record `command` when set.
  - All 16 Part B / touched Python files verified pure 7-bit ASCII (0 bytes >= 128).

### 2. Privacy & Security
- **No external transmission of personal data:** `asr.py` validates local `model.bin` and `tokenizer.json` and passes `local_files_only=True` (`vad_filter=True` uses bundled Silero ONNX in `faster-whisper==1.2.1`); `describe.py` talks only to `http://127.0.0.1:11434/api/chat` with `ProxyHandler({})` and `_NoRedirect()`, sending only a bounded (<= 640 px) cropped RGB JPEG (no EXIF, no audio) when `--vision-model` is explicitly opted in; `app/main.py` keeps `analytics_enabled=False`, `--share` disabled for non-stub backends (`VoiceBackend.is_stub` is `False`), and scopes `GRADIO_TEMP_DIR` to `data/runtime/gradio_tmp-*` cleaned on exit.
- **Sanitized logs and records:** `_on_voice_ask` (`app/main.py:434,447`) and `describe_location` (`voice/describe.py:132`) log only `type(exc).__name__` (no transcripts, rooms, or paths). `eval/eval_voice.py` prints aggregate numbers only and writes redacted command placeholders and basename-only `asr_model_dir` in E1 records.

### 3. Part A Behavior & CI Workflow Preservation
- `git diff --name-status origin/part-a/mode1 origin/part-b/voice` confirms zero unintended changes to Part A files (only `app/main.py`, `mode1/__main__.py`, `mode1/ui.py`, and the Windows bugfix in `mode1/capture.py`, plus `ci/` and `.github/` brought cleanly from `origin/main` `f361584` with zero diff against `origin/main` under `.github/` or `ci/`).
- `src/findsee/app/main.py` CLI parser and `main()` (`lines 742-888`) are unchanged from `origin/part-a/mode1`: `python -m findsee.app` preserves default `--mode1 local` (Small Fused + CLIP rescue + synonyms) and `--mode1 demo` (55 components, `mode1_audio` hidden, no `voice_outputs`).
- All CI workflows (`findsee-checks.yml`, `findsee-delivery.yml`, `findsee-desktop.yml`, `findsee-images.yml`, `findsee-inference.yml`) and `ci/` helpers (`launch_demo.py`, `serve_check.py`, `package_demo.py`, `cpu.py`, `mode1_cpu.py`, `docker/context.py`) remain intact and compatible.

---

## Verification Performed (Read-Only, `work/tmp/pb-wt`, conda `findsee`, Python 3.11.18, Windows 10)

- **Focused suite at `e97a812`:**
  `PYTHONPATH="src;." conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider tests/voice tests/eval/test_eval_voice.py tests/mode1 tests/app`
  -> **227 passed, 1 skipped** (`tests/mode1/test_local.py:184`, local YOLO-World/CLIP opt-in), **6 subtests passed** (28.14 s).
- **Slim-CI simulation** (blocking `torch`, `ultralytics`, `clip`, `paddle`, `paddleocr`, `paddlex`, `faster_whisper`):
  -> **224 passed, 2 skipped, 6 subtests passed** (25.62 s).
- **Lint (`ruff check --select="E9,F63,F7,F82" src tests eval scripts ci`):** All checks passed (exit 0).
- **7-bit ASCII check across all 16 Part B / touched Python files:** 0 non-ASCII bytes.
- **Offline demo & CI unit tests:**
  - `python -B ci/launch_demo.py --no-launch` -> `Mode 1 requested=demo effective=demo` (exit 0).
  - `python -B -m findsee.app --mode1 demo --no-launch` -> `Mode 1 requested=demo effective=demo` (exit 0).
  - `python -B -m unittest discover -s ci -t . -p "test_*.py"` -> 15 tests OK (exit 0).
- **Reproducer probe (read-only) for Finding 2:**
  Invoked `tts._run([sys.executable, "-c", ...])` writing CP950 bytes (`b"\xb5L\xaak\n"`) to stderr -> reproduced `Exception in thread Thread-2 (_readerthread): UnicodeDecodeError: 'utf-8' codec can't decode byte 0xb5 in position 0: invalid start byte`.
- **Not exercised live:** `faster-whisper` (not installed in `findsee`), microphone capture, live SAPI/eSpeak synthesis, live Ollama, and browser playback timing.

---

## Follow-up at `40fc8ca`

- **Reviewed head:** `40fc8ca` (`origin/part-b/voice`, clean read-only `work/tmp/pb-wt`)
- **Updated verdict:** **MERGE** — both blocking findings and four non-blocking items are cleanly resolved with unit tests and no regressions observed.

### Disposition of fixed items
- **Blocking 1 — Resolved** (`src/findsee/voice/tts.py:74-76`, test `tests/voice/test_voice_startup.py:106-124`): PowerShell runs with `"-ExecutionPolicy", "Bypass"` before `"-File"` (scoped to the child process, fixed ASCII script); unit test pins both argument order and value.
- **Blocking 2 — Resolved** (`src/findsee/voice/tts.py:37-44`, test `tests/voice/test_voice_startup.py:127-136`): `_run()` sends `text.encode("utf-8")` when given and routes `stdout`/`stderr` to `subprocess.DEVNULL` unread. Re-ran the CP950 stderr reproducer probe -> `CP950_PROBE_RETURNED: False` with zero `UnicodeDecodeError` or reader-thread traceback.
- **Finding 3 — Resolved** (`eval/eval_voice.py:218-220,293-297`, test `tests/eval/test_eval_voice.py:177-190`): `location_accuracy` now requires `item_ok and room_ok` (matching Part A's last-seen accuracy), and record `limitations` explicitly notes 4 of 7 fixture items.
- **Finding 4 — Resolved** (`src/findsee/voice/asr.py:43-52`, test `tests/voice/test_voice_startup.py:139-154`): non-standard decoder exceptions (such as PyAV `InvalidDataError`) are re-raised as `RuntimeError` naming only `type(exc).__name__`, keeping paths/details out of logs and allowing `_on_voice_ask`'s sanitized fallback to catch them.
- **Finding 5 — Resolved** (`eval/eval_voice.py:108-118`, test `tests/eval/test_eval_voice.py:160-174`): `_manifest()` rejects surplus CSV cells (`None in row`), blank / `.` / `..` paths, and non-file targets as `ValueError`.
- **Finding 6c — Resolved** (`src/findsee/voice/describe.py:135-139`, test `tests/voice/test_voice_startup.py:157-164`): trailing sentence punctuation is stripped before testing truthiness, so punctuation-only replies add no empty clause.
- **Deferred (acceptable, non-blocking):** 6a (Simplified aliases for newer Taiwan synonyms), 6b (low-confidence hedging in voice wording), 7 (WSL `powershell.exe` interop, macOS `say`, extra UI fallback tests).

### Verification at `40fc8ca` (conda `findsee`, Python 3.11.18, Windows 10)
- `PYTHONPATH="src;." conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider tests/voice tests/eval/test_eval_voice.py tests/mode1 tests/app`: **233 passed, 1 skipped** (`tests/mode1/test_local.py:184`), **6 subtests passed** (27.40 s).
- `ruff check --select="E9,F63,F7,F82" src tests eval scripts ci`: All checks passed (exit 0).
- 7-bit ASCII check on all 7 files touched by `40fc8ca`: 0 non-ASCII bytes.
- CP950 stderr reproducer against `tts._run`: clean `False`, no exception or traceback.
- Nothing new broken.

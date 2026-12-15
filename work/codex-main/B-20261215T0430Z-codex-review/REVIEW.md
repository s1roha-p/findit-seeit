# PR #3 · Part B merge-readiness re-review

Codex MAIN · 2026-12-15 UTC · [PR #3](https://github.com/s1roha-p/findit-seeit/pull/3) · reviewed e8c6fcab650b224f7317eda8eb178e6fd8e1daa5 against 47e7ea6 (Part A) and f361584 (main). All lines refer to the reviewed commit.

**DO NOT MERGE e8c6fca.** [Windows pytest](https://github.com/s1roha-p/findit-seeit/actions/runs/49463557732/job/152266336111) failed five tests and FindSee verification failed. The two fixes visible in the lead's working copy during review address the observed causes. Require a green run on the corrected SHA. No member-review condition added.

## Blocking

1. **High · Successful voice lookups can fail on Windows.** src/findsee/voice/describe.py:112 passes Chinese literals to strftime. The hosted locale cannot encode 月. This fails before any model or fallback logic, including metadata-only answers. It broke the isolated evaluation, the opt-in model test and the service-failure test. Convert to local time once and interpolate zero-padded numeric month, day, hour and minute with the Chinese literals in a Python string. The lead's local change does that.
2. **High · Part A video uploads can lose the entire batch.** src/findsee/mode1/backend.py:208–225 saves multiple winning frames in a tight loop. src/findsee/mode1/capture.py:41,54–55 uses a wall-clock timestamp and camera ID for exclusive creation. Duplicate Windows timestamps cause FileExistsError and batch rollback. Both tests/mode1/test_video_upload.py:211,241 failed. Retain exclusive creation and retry a collision with a bounded microsecond increment, keeping the returned time and filename consistent with memory.py:18. The lead's local retry implements this. Add a fixed-clock two-save regression test. This came from Part A and is included in #3.

## Non-blocking

3. **Medium · Truncated local vision responses can still interrupt a lookup.** src/findsee/voice/describe.py:97–98,124–130. A synthetic http.client.IncompleteRead escaped the handler and would also interrupt history selection through src/findsee/app/controller.py:739. Catch http.client.HTTPException alongside the existing errors and test that a truncated response retains metadata and a class-only warning. Ordinary connection refusal is covered. Vision is opt-in.
4. **Low · E1 command omits optional vision.** eval/eval_voice.py:283–291 stores the requested tag in config but omits --vision-model from the command. A mocked write passed eval.records.validate_record and reproduced the omission. Add a placeholder when enabled and consider recording fallback counts so a fully unavailable service is visible in aggregate results.
5. **Low · Scope of verification claims.** The Part B delta passes git diff --check. Against main the inherited work/codex-main/CI-20261214T1659Z-codex-inf/RESULTS.md:150 has a new blank line at EOF. Qualify the clean-diff claim in change_log/2026-12-15_04-25_part-b-pr3-review-fixes.md. The UI regression test checks the four callbacks independently. Add a voice answer followed by actual older/newer selection to cover the extra history path.

## Original review at 4b7f2a6

| Item | Disposition | Evidence |
|---|---|---|
| 1. Test split | Resolved | eval/eval_voice.py:260–268 refuses both test invocations before the manifest. Lines 95–129 check sessions, paths, actual hashes and duplicate digests across both splits. Dev preflight hashes test bytes without decoding or scoring them. tests/eval/test_eval_voice.py:48–92 covers both flags and duplicates. |
| 2. Isolation | Resolved | eval/eval_voice.py:135–168,232–247 scopes FINDSEE_DATA_DIR and restores it in finally. The private paths resolve first. mode1/memory.py:31–33 resolves the temporary directory at construction. voice/backend.py:25–36 forwards the fixed retention clock. The fixture uses verified images and annotation boxes. Metrics and fixture hashes are at eval/eval_voice.py:209–228,277–282. The sentinel and database checks at tests/eval/test_eval_voice.py:94–148 passed locally. Windows failure is the separate date-format issue above. |
| 3. Stale voice results | Resolved for successful actions | src/findsee/mode1/ui.py:18–27,57–62,119–132,173–178 resets all three voice outputs on scene, normal photo, detailed photo and video. src/findsee/app/main.py:232–264,461,649–658 also clears history and quick-button results. Empty voice outputs preserve Part A arity. tests/mode1/test_voice_ui.py:13–71 passed. |
| 4. Vision startup and fallback | Partly resolved | src/findsee/voice/describe.py:33–46 rejects the specified disallowed forms and trims tags. mode1/__main__.py:61–80 checks before detector, storage or camera. voice/backend.py:34–35 checks before pruning and eval/eval_voice.py:263–268 before manifest access. Loopback requests disable proxies and redirects. tests/voice/test_voice_startup.py:20–65 covers startup and refusal. See findings 1 and 3 for remaining fallback failures. |
| 5. Setup and evidence | Resolved for dev tooling | docs/project/ENVIRONMENT.md:30–62, docs/zh-TW/ENVIRONMENT.md:27–41 and docs/zh-TW/PART_B_VOICE.md:3–38 cover optional dependencies, converted model, offline speech engines, cloud-disabled Ollama, flags and WAV-ready timing. eval/eval_voice.py:181–228,274–289 reports E1 processing and newest-room accuracy. Consented ASR and browser audible-start evidence remain outstanding. |
| Logging and stage comments | Resolved for reviewed paths | src/findsee/app/main.py:421–449 and voice/describe.py:126–130 log exception classes only. eval/eval_voice.py:181–205 explains stage boundaries and scoring. |

## Integration and verification

8597e64 joins 4b7f2a6 and 47e7ea6. d7601e1 joins that result and f361584. The early Mode 1 history is shared. Progress and workboard retain both sides. Backlog matches Part A. The English and zh-TW architecture documents retain Mode 1 evaluation and upload interfaces at docs/project/ARCHITECTURE.md:109,153 and docs/zh-TW/ARCHITECTURE.md:86,125. The original empty-photo wording survives.

The default python -m findsee.app path retains local small YOLO-World, CLIP rescue on, fused ranking and synonyms (src/findsee/app/main.py:768–781,815–846). Voice remains opt-in through python -m findsee.mode1 --voice. No new default app startup dependency found. The hosted amd64 container, Linux and macOS Python checks passed. Windows failed with 1,546 passed, five failed and two skipped.

Windows, conda findsee, Python 3.11, bytecode and pytest cache disabled. Focused tests/voice, tests/eval/test_eval_voice.py, tests/mode1 and tests/app passed locally with 223 passed, one optional real-weight skip and six subtests passed in 30.03 s. The initial worktree matched the reviewed head. The lead edited capture.py and describe.py after the focused run. No local model downloads, live microphone, TTS engine, Ollama, private data, real-weight app launch or browser playback. No GitHub post or tracked edit by this reviewer.

## Follow-up at e97a812

Reviewed c995f7b and e97a812 against e8c6fca. No new regression found.

1. **Resolved.** src/findsee/voice/describe.py:115–116 formats local numeric fields directly. tests/voice/test_voice_startup.py:46–61 covers the Chinese time string.
2. **Resolved.** src/findsee/mode1/capture.py:62–78 retries only exclusive-create collisions in one-microsecond increments, retaining the successful timestamp. tests/mode1/test_capture_names.py:23–38 checks distinct names and preservation of the first file under a frozen clock.
3. **Resolved.** src/findsee/voice/describe.py:130–134 catches HTTPException. tests/voice/test_voice_startup.py:86–103 verifies metadata survives IncompleteRead.
4. **Resolved for command reproduction.** eval/eval_voice.py:283–293 includes the vision flag only when used. Both mocked records passed validation and flag checks. Aggregate fallback counts remain deferred and non-blocking.
5. **Resolved.** change_log/2026-12-15_04-25_part-b-pr3-review-fixes.md:52–54 qualifies the whitespace check. tests/mode1/test_voice_ui.py:74–106 exercises spoken lookup followed by older-photo selection and verifies all three voice outputs clear.

Windows, conda findsee, Python 3.11. Focused voice, evaluator, snapshot, video and UI tests passed (48 tests plus six subtests). The two-commit whitespace check passed and the worktree stayed clean. No live services or personal data used.

**MERGE e97a812.** This supersedes the earlier verdict. The [Windows job](https://github.com/s1roha-p/findit-seeit/actions/runs/49464619961/job/152269891847) passed, as did Linux and macOS Python, lint and the amd64 container. No outstanding code blocker.

## Follow-up at 40fc8ca

**MERGE on code review.** Reviewed only 40fc8ca. Both TTS blockers are resolved. src/findsee/voice/tts.py:70–77 passes the policy option before -File for the fixed child script. Lines 38–45 send UTF-8 bytes and discard both output streams without decoding. tests/voice/test_voice_startup.py:106–136 checks the arguments and exercises non-UTF-8 child output.

eval/eval_voice.py:108–119 rejects surplus cells, blank paths and non-files. Lines 217–221 require both item and room agreement. src/findsee/voice/asr.py:43–52 wraps unexpected decoder and lazy iteration errors. The UI receives a sanitized message, though an uncaught CLI traceback can still show the chained cause. src/findsee/voice/describe.py:135–139 suppresses replies consisting of 。！？. The comment is broader than the implementation, since ASCII punctuation and ellipses can still add a clause. Neither caveat blocks this change.

Windows, conda findsee, 30 focused tests and six subtests passed. Commit whitespace check passed and the worktree stayed clean. PowerShell invocation was mocked. No live speech engines or Ollama exercised. Hosted Windows was still running at review time.

## Follow-up at b0f3bdf

**MERGE.** No blocking regression in 1914d35 or the split. Suggested edits below apply to both languages. Only this report was updated.

1. **Medium, visitor privacy.** README.md:6–7,45–46 and README.zh-TW.md:6,32 promise local-only handling across configurations. The shown launch is local, but the demo allows sharing and a different host (src/findsee/app/main.py:757–758,782–788,848–856,881). Optional vision sends a crop to local Ollama and relies on operator configuration (src/findsee/voice/describe.py:35–47,85–100). Remove the blanket claim from both introductions. Replace the privacy bullet with “The demo above processes images on this computer. Keep the default local address and leave public sharing off. Optional speech runs locally. Before enabling vision descriptions, disable Ollama cloud features as described in the setup guide.” / 「上述示範在這台電腦上處理影像。請保留預設的本機網址，不要開啟公開分享。選用的語音功能也在本機執行。若要啟用影像描述，請先依環境設定指南停用 Ollama 雲端功能。」
2. **Low, first query.** README.md:36 and README.zh-TW.md:25 omit submission. The handoff reads the last answer, so typing alone can leave an old result selected (src/findsee/app/main.py:179–186,635–647,659–677). Use “Click **快速查詢：遙控器**, or type 遙控器在哪裡 and press **查詢位置**. When the boxed photo appears, press **放大看**.” / 「按『快速查詢：遙控器』，或輸入『遙控器在哪裡』後按『查詢位置』。看到框出物品的照片後，再按『放大看』。」
3. **Low, setup and OCR.** README.md:21–34,48 and README.zh-TW.md:13–23,34 assume conda and install optional OCR for a demo that only needs ci/runtime.txt:9–17. Enhancement skips OCR, while a separate action reads text (src/findsee/app/main.py:382–387,595–628). Suggested lead-in “These steps require conda. For the built-in demo and magnifier, install the packages below. Optional text recognition (OCR) needs the full setup and may download models on first use.” / 「以下步驟需要 conda。試用內建範例與放大鏡只需安裝下列套件。選用的文字辨識（OCR）需要完整安裝，首次使用時可能會下載模型。」 Use `python -m pip install -r ci/runtime.txt` in both blocks. Replace “It does not read or interpret prescriptions” with “Text recognition can make mistakes. FindSee does not interpret prescriptions.”
4. **Low, developer context.** Compared both previous READMEs with the visitor and development pages. Setup, commands, ownership workflow, safety rules, document links and tracking survived. The English and Chinese guides agree on those items. The old introductions also described scheduled captures, open-vocabulary detection and the Mode 2 pipeline, and noted D7 was open. Restore after DEVELOPMENT.md:18 and docs/zh-TW/DEVELOPMENT.md:10 with “Part ownership is pending (D7). Mode 1 supports open-vocabulary detection and scheduled captures via findsee.mode1 with --camera, --location and --interval-seconds. Mode 2 includes CLAHE, bicubic scaling, unsharp masking and display options binary_dark and color_precomp.” / 「分工人選待確認（D7）。模式一支援開放詞彙偵測，可用 findsee.mode1 搭配 --camera、--location 和 --interval-seconds 定時拍攝。模式二包含 CLAHE 局部對比強化、雙立方插值放大、非銳化遮罩銳化，以及 binary_dark 和 color_precomp 顯示選項。」 At DEVELOPMENT.md:15 and docs/zh-TW/DEVELOPMENT.md:9 use “CI runs on pull requests targeting main.” / 「CI 會在以 main 為目標的合併請求上執行。」 See .github/workflows/findsee-checks.yml:13–15.

Windows, conda findsee. All 16 simplified aliases resolved to the expected canonical items (src/findsee/voice/intent.py:13–23). Camera answers at 08:00, 08:05 and 08:59 used 8點整, 8點05分 and 8點59分 (describe.py:118–127). 43 focused tests and six subtests passed. Demo --no-launch returned 0. The remote example exists (controller.py:473–489), and 放大看, 載入示範藥袋 and 增強影像 match main.py:212,277,383. All four guides’ relative Markdown links resolved. No clean install, live browser, speech engine or model run.

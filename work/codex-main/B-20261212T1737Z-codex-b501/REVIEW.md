# C-B1 Part B review, 2026-12-12 17:39 UTC

**Needs changes.** [PR #3](https://github.com/s1roha-p/findit-seeit/pull/3) already exists.
Open, ready for review, conflicting against main, no reported checks or reviews at inspection.
No PR action or branch publication. Head 4b7f2a6f692186e67120ae6be14e0bd8eb823171,
parent c9a9972. The member commit changes 19 files (+733/-21) and includes a change log.
Against origin/main 0c2f2cf the Git three-dot comparison spans 25 commits and 276 files
(+42062/-97), including inherited C/D/A work. Review the single commit for authorship.

## Ranked findings

1. **High, test-set access.** eval/eval_voice.py:140-156 allows a clean checkout to run
   --split test without a record and refuses test with --write-record. This exposes test results
   repeatedly without the frozen E2 protocol (EVALUATION_PROTOCOL.md:20-23,76). Reject test before
   reading the manifest until the E2 path exists. Add tests for both flag combinations and assert
   no decoder or manifest call. At lines 63-88 only paths are deduplicated. Identical audio copied
   under another filename and session can cross splits. Reject duplicate digests across splits too.
2. **High, evaluation isolation.** eval/eval_voice.py:154-156 and src/findsee/mode1/backend.py:25-37.
   Constructing the normal MemoryStore prunes expired user snapshots. A dev recording can retrieve an
   unrelated household image and, with vision enabled, send its crop to the configured local service.
   Lookup hit rates and timings depend on the laptop's recent history. Use a fresh isolated runtime
   seeded with approved, fixed sightings, keeping the private audio root separate. Test that a sentinel
   in the operator store is untouched. Record the sighting fixture digest and hit/miss counts.
3. **Medium, merged UI.** src/findsee/mode1/ui.py:18 and src/findsee/app/main.py:198-201.
   The simulated A+B merge clears voice outputs after a photo, but the later scene and video
   handlers omit them (merged ui.py:52,111,154). A newly indexed room can leave an old transcript
   and playable answer visible. Include clear_outputs in both events and reset the same number
   of values. Test a voice query followed by each indexing action.
4. **Medium, optional vision.** src/findsee/voice/describe.py:80-86 and mode1/__main__.py:47-62.
   An invalid tag is rejected only after a successful lookup, outside the fallback handler. Validate
   at CLI startup before opening storage or camera. Keep metadata answers on service failure.
   The tag filter alone cannot establish an offline server. Require the documented cloud-disabled
   Ollama configuration before using real photos. No actual forwarding was observed or tested.
5. **Medium, installation and evidence.** requirements-voice.txt:3 pins faster-whisper 1.2.1.
   docs/project/ENVIRONMENT.md:6,42,73-75 remains generic. Link docs/zh-TW/PART_B_VOICE.md
   from the English setup guide and document the separate optional requirements, converted model,
   Windows zh-TW SAPI or eSpeak NG Mandarin, optional local Ollama and CLI flags. The evaluator
   reports WAV-ready timing only (eval/eval_voice.py:107-135,167-170). Keep it labeled as such.
   WORK_SPLIT.md:40-51 still needs consented ASR evidence, location correctness and audible-start
   timing. Add evaluator tests before collecting data. No eval tests were added in this commit.

## Contract and evidence

ARCHITECTURE.md:124-127 signatures match. VoiceBackend subclasses LocalBackend and sets
supports_audio=True. AppController.ask_mode1 accepts audio_path when text is blank
(controller.py:652-682). The Gradio voice wrapper transcribes first to display the transcript
and calls the text path with no audio (main.py:342-359). It avoids double decoding but the UI test
does not prove the direct controller audio path. Add a test for typed precedence and one decode.
Voice activation is python -m findsee.mode1 --voice, not the new main CLI default.

No committed audio, automatic downloads, shell=True or external voice transmission found.
ASR checks model.bin and tokenizer.json and loads local_files_only. TTS uses argument lists,
timeouts and temporary output. VLM receives only an optional marked crop over loopback with
redirects and proxies disabled. Browser microphone/upload still passes audio to the local Gradio
server. Keep loopback binding and temporary cache guidance explicit. Rule 4 comments are sparse
in the evaluation loop and UI exceptions are silently converted into status strings. Add stage
comments and sanitized logging without transcripts, room names or paths.

E0 on Windows CPU, conda findsee. Detached work/tmp/C-B1/part-b at 4b7f2a6. PYTHONPATH pointed
to its src and root. Analytics disabled, HF_HUB_OFFLINE=1, FINDSEE_TEST_WORLD=0, runtime and
Gradio temp directories under its work/tmp. Command from the detached root:

    conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider --tb=short --basetemp work/tmp/pytest-b1 tests/voice tests/app tests/mode1

111 passed, 6 subtests passed, 1 skipped in 15.39 s. The opt-in YOLO-World/CLIP scene test was
skipped. All five added voice tests and the added UI test ran. faster_whisper was absent in findsee.
Tests mock ASR/TTS and use generated silence. No live transcription, microphone, system voice,
Ollama, personal media, installation or download. Clean detached worktree removed after inspection.

## Merge path

git merge-tree --write-tree --name-only --no-messages against origin/main 0c2f2cf produced these 20:

    PROGRESS.md
    README.md
    README.zh-TW.md
    docs/project/ARCHITECTURE.md
    docs/project/ENVIRONMENT.md
    docs/project/MODE2_EVAL_BRIEF.md
    docs/project/ORCHESTRATION_METHOD.md
    docs/zh-TW/ARCHITECTURE.md
    docs/zh-TW/DATA_POLICY.md
    docs/zh-TW/ENVIRONMENT.md
    docs/zh-TW/EVALUATION_PROTOCOL.md
    docs/zh-TW/MODE2_EVAL_BRIEF.md
    docs/zh-TW/ORCHESTRATION_METHOD.md
    docs/zh-TW/README.md
    docs/zh-TW/REPO_GUIDE.md
    docs/zh-TW/RESEARCH_ADVISOR.md
    docs/zh-TW/RESEARCH_ADVISOR_CODEX.md
    requirements.txt
    work/BACKLOG.md
    work/WORKBOARD.md

Against origin/part-a/mode1 df42630, merge base c9a9972, only PROGRESS.md,
docs/project/ARCHITECTURE.md, docs/zh-TW/ARCHITECTURE.md and work/WORKBOARD.md conflict.
This is a simulation. No merged code executed. After #1 and #2 merge with ancestry preserved,
refresh main and rerun both comparisons. Prefer landing A by merge commit first. Its ancestry
already includes all three early A commits. Have the B owner merge updated main into B on an
isolated checkout, combine tracking by ID, preserve current A defaults and bilingual guidance,
and add voice contracts. Verify only the intended B changes remain in #3. If A is pending,
review B against A first and defer final integration. Avoid replaying the early A commits.
Recheck the scene/video resets, current detector configuration, voice CLI and share gate, rerun
the above suites plus eval tests, and obtain teammate review before merging. No duplicate PR.

## Draft review for approval only

Thanks for keeping speech local and providing synthetic tests. Please block unrecorded test-split
runs, reject duplicate audio across splits, and isolate the evaluation store from live sightings
before merging. Please add regressions for those cases, validate vision configuration at startup
and clear stale voice playback after video or scene imports when syncing with A. The detached
suite passed 111 tests with one optional detector skip. Live speech still needs separate evidence.

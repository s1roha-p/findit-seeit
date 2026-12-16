# D-20261216T1622Z-codex-bde6 — Local startup and interface

Codex MAIN, Part D. Branch `part-d/elder-friendly-ui`, base `a8a4b4b`. User requested automatic GPU selection,
softer colored surfaces, consistent expanded panels, a light/dark switch and a compact preset gear.

## Automatic device selection

Windows 10, conda `findsee` Python 3.11.18, Gradio 6.32.0. CPU torch 2.15.0 and torchvision 0.29.2 remain
installed. The existing ignored `.cache/findsee-cu130` has torch 2.14.1+cu130 and torchvision 0.29.1+cu130.
No installs or driver changes. Startup uses the NVIDIA RTX 3060 Laptop if its CUDA operator check succeeds.
PaddlePaddle 3.3.1 is CPU-only on this host. Speech and OCR decide independently at first use.

E0 only. No recordings, camera access, corpus or evaluation split. Commands used
`conda run -n findsee --no-capture-output python` with `PYTHONPATH=src;.`, `PYTHONUTF8=1`,
`GRADIO_ANALYTICS_ENABLED=False`, `HF_HUB_OFFLINE=1` and `FINDSEE_DATA_DIR` under the session scratch folder.

| Arguments | Result |
|---|---|
| `start.py check` | full + voice setup current |
| `start.py --no-launch` | real YOLO-World small and CLIP initialized, device=auto->cuda, voice on |
| same with process-only `CUDA_VISIBLE_DEVICES=-1` | device=auto->cpu, no visible CUDA device, voice on |
| `-m findsee.app --no-launch` | direct module found the isolated pair, device=auto->cuda |
| `start.py --device cpu --no-launch` | CPU environment loaded, voice on |
| `-m pytest -q tests/test_start_launcher.py tests/app/test_mode1_rescue_flag.py tests/app/test_upload_modes.py tests/mode1/test_camera_preview.py tests/mode1/test_web.py tests/mode1/test_detect_device.py tests/voice/test_voice_startup.py --tb=short` | 144 passed |

One initial launch overlapped an edit to the backend constructors and mixed the two signatures, raising
TypeError for detector_device. Fresh processes after both files landed passed the checks above. Upstream
torch.jit.load emitted a FutureWarning. These startup checks do not measure inference speed or accuracy.

## Browser and application checks

Used `-m findsee.mode1 --voice --port 8872` with the same conda settings and empty scratch data.
The shared preview timed out twice trying to click the offscreen quick editor. Closed the tab and switched to
a separate headless Edge profile under session scratch, limited to the loopback app. No installed tools changed.

- At 1280×810 the video and manage buttons stayed at (73,848) and (640,848) with 553×68 dimensions when
  one or both panels opened. Both bodies were 1120 px wide. At 390×844 each panel stayed in its own column.
  Checked dark theme retention on reload, the quick editor, the management form, and the preset gear at
  1280×800, 1060×725 large print, 390×844 and 360×710. The dialog and controls stayed within the mobile width.
- Generated a local WAV using `findsee.voice.tts.speak("放大三倍", ...)`. Uploaded the synthetic file twice
  with file controls enabled and autoplay off. Recognition showed 放大三倍。 at the top. Cancel left zoom at 2.
  Edited the next transcript to 放大四倍. Confirming set zoom to 4 and left the confirmation player paused.
- With no detector loaded, the first real sample OCR failed because Paddle imported before torch and
  ModelScope hit WinError 127 loading shm.dll. The controller now imports an available Windows torch runtime
  immediately before Paddle on the real OCR path. The same camera CLI with no camera and no prior model then
  showed the pending message, focused the violet result and included the disclaimer. The command status stayed
  empty. Added tests for loader order, optional modules and error redaction. No OCR text enters speech.
- `-m pytest -q tests/app --tb=short` passed 176 tests before the Windows fix. With the fix,
  `FINDSEE_TEST_WORLD=1` and `-m pytest -q --tb=short` passed 1780 tests and 6 subtests in 81.53 seconds.
  `-m ruff check --select E9,F63,F7,F82 src tests eval ci scripts start.py` and `git diff --check` passed.
  The upstream torch.jit.load warning remains. Paddle also reported that its optional compiler cache was absent.

No physical phone, live camera, microphone, human recordings, personal files, or medication decisions were used.

## Compact controls and motion

The same loopback browser verified the changes after `558d597`. At 1060×725 with large print both desktop
groups went from 76 to 58 to 76 px on scroll down and back. Initially the labels wrapped in the shorter
desktop window. After adjusting the proportions, both groups shared one row and the settings sheet opened
upwards from the preset side. At 390×844 and 320×700 the controls went from 72 to 58 to 72 px. Button
centers hit their intended targets. The 320 px sheet had no horizontal overflow.

The headless test browser reported reduced motion by default. With that preference, opening the guide
and folding the search card created no animations. With motion enabled in the browser test, the card
height passed through 109 px between 406 and 56 px. The 320 px action bar passed through 64 px. A
short desktop page initially returned to scroll position zero after folding and reopened. Keeping a
viewport of space below the header let the page stay folded at scroll position 144 and reopen at zero,
verified at 1280×820 with either motion setting and at 390×844 with motion enabled.

At 1280×820 the help control showed its icon and 使用說明 in both automatic and desktop layouts. PC phone
mode and a 390×844 window showed only a 44 px question-mark button with the same accessible name. Verified
the help dialog opened in both cases. No overlap with the tab strip or horizontal document overflow.

Final checks used the same conda findsee command prefix.

- Full suite with `FINDSEE_TEST_WORLD=1` passed 1780 tests and 6 subtests in 102.18 s with the same upstream
  warning. After the short-page CSS adjustment `-m pytest -q tests/app --tb=short` passed 181 tests.
  After the last desktop caption change `-m pytest -q tests/app/test_quick_items.py --tb=short` passed
  28 tests. The project Ruff selection and whitespace checks passed.
- `ci/serve_check.py --port 8874 --timeout 180 -- python -m findsee.app --port 8874` passed with 172
  components in 40.21 s. The demo check on port 8873 with `--timeout 120` and `--mode1 demo` passed
  with 86 components in 7.75 s. Times are local startup checks only.
- Reviewed open HIGH items in all three ledgers. Dataset consent, evaluation allocation, held-out testing,
  atomic video indexing and harness permissions have no change in this UI pass.
- Closed the temporary browser and stopped the test servers. Verified the project and scratch paths,
  checked for redirected entries and removed 411 generated files and 112 directories in this session only.

## Follow-up at 2026-12-16T17:12Z — full canvas and panel colors

Same Windows conda findsee command prefix and E0 conditions. The new height regression check failed on
ae8093a. With a full-height scroller the 181 app tests passed, but the T3 browser at 528×716 showed
the last card could still end under the buttons. Gradio's outer flex wrapper stopped at the viewport.
Moved the measured end padding to the tab content itself and checked the result again.

- Used `-m findsee.app --mode1 demo --port 8872` followed by `-m findsee.mode1 --voice --port 8872`
  with empty scratch data. On the second run at 528×716, content passed behind the controls,
  each action received its own hit test and the final card ended 12 px above them at maximum scroll.
  At 1280×766 the left and right groups floated over the two columns, both with 4 px backdrop blur
  and 74% surface opacity. All four controls received the intended hit. No physical phone or recordings.
- Read computed styles for the photo, video, personal items and quick editor buttons. The main actions
  followed their respective mint, lavender, rose and teal surfaces. Open panels still coexisted here.
- `-m pytest -q tests/app/test_quick_items.py --tb=short` passed 28 tests after the final adjustment.

## Follow-up at 2026-12-16T17:22Z — transitions and quick search

Baseline f408d6c. Windows 10, T3 browser, Gradio 6.32.0. Same project environment, scratch data and
`-m findsee.mode1 --voice --port 8872`. All checks are E0 without a dataset, people or a live camera.

- Reproduced a 144 px page movement at 320×700 on dismissing the quick picker. The input event sent an
  empty value and still started the search UI. A failing test for changing the binding to select passed
  after that change, but Enter stopped submitting. Kept input, guarded both hooks, suppressed native arrow
  key page scrolling, and ignored duplicate starts on pointer selection. A tap outside with an existing
  answer kept scroll at zero and focus in the text field. Selecting 手機 and using ArrowDown and Enter
  for 老花眼鏡 each gave one start and one finish on the final build.
- Native smooth scrolling completed in zero frames on this host despite the no-preference motion setting.
  With the shared 290 ms animation the final 390×844 search had intermediate positions from 7 to 143 px,
  ending at 144 px. Interrupting result navigation with a wheel event held the position at 698 px.
  The reduced-motion path uses native instant scrolling. The browser reported no preference in this pass.
- A first accordion transition let contents spill out while unfolding. Clipping until the height settles
  fixed it. Nine panel changes 38 ms apart left only the final panel visible, with a synthetic draft preserved.
  Rapid tab switching ended on the correct tab with the other controls hidden. Checked 320×620 large print,
  390×844, 1280×800 and its dark phone preview. Both mobile introductions were hidden, the upload switch
  remained usable when enabled, and the medication warning remained visible. No horizontal overflow.
- Enhancement with no image focused the guidance. The built-in sample showed progress before real OCR,
  then focused the text. Status ended at 681 px, above the controls at 709 px. No command speech was produced.
- `FINDSEE_TEST_WORLD=1` and `-m pytest -q --tb=short` passed 1780 tests and 6 subtests in 74.38 s.
  Same upstream torch warning. The first unquoted Ruff selector was split by PowerShell and failed.
  `-m ruff check --select "E9,F63,F7,F82" src tests eval ci scripts start.py` and `git diff --check` passed.

## PR 14 at b199ac6 — integration and Claude review

Closed the temporary incognito tab and stopped the test server. Verified and removed the three new
scratch entries. A desktop check at 1366×768 confirmed that Escape dismissed the quick list, clicking
the search button from the open list submitted once, and a help click animated for 180 ms.

Claude flagged evaluation of Python 3.10 union annotations in the bootstrap interpreter. An added
Python 3.8 syntax and deferred-annotation check also caught the package initializer's list annotation.
Synthetic CUDA engine tests exposed an uncaught prediction error. Both imports now defer annotations.
Auto retries a failed GPU prediction with a fresh CPU input and remembers the successful engine.
Strict CUDA, initialization errors and existing CPU requests still propagate failures. A rejected
redirected overlay now logs one diagnostic without paths. The ASR timeout remains 120 s because no
cold-start failure was measured. No GPU accuracy claims are added.

Windows conda findsee E0, no data. Four tests failed before the fixes. Afterward
`-m pytest -q tests/test_start_launcher.py tests/eval/test_ocr_device.py tests/eval/test_ocr.py tests/app/test_main.py --tb=short`
passed 119 tests. No real Python 3.8/3.9 launch or Paddle GPU available. Native aborts outside Python
exception handling remain untested.

## 18:05Z controls and status

Windows, conda findsee, loopback 8872, T3 browser E0. The 390 by 844 view initially put the
details in a second column 666 px across. With wrapping off, the presets and all six controls
share one scroll area under the 65 px header. At scroll offset 400 its top and the header
bottom both measured 79 px. A first-open measurement also found a panel expanding to just
18 px before its fields mounted. Waiting one animation frame gave a 722 px target and a
partial 220 px opening. Closing, switching siblings, reversing the search card motion and
switching tabs all exercised the actual controls. The search went from 226 px to 56 px and back.

After deduplicating the controls, both presets measured 256 by 48 at 360 by 780 and 280 by 48
at 390 by 844. The desktop pair measured 266 by 56 at 1280 by 800 with the tray retained, no
arrow, and focus returning to the gear after resizing the open phone sheet. Checked both themes.
Successful sample enhancement left status folded at 44 px. No source opened the guidance.
The first app test run had one stale selector assertion. After updating the responsive layout
checks, `-m pytest -q tests/app/test_quick_items.py tests/app/test_main.py --tb=short` passed 42.
No physical phone, camera, human recording or real prescription was used.

## 18:22Z OCR preparation, manual listening and scroll distance

Windows 10, RTX 3060 laptop, conda findsee, CPU Paddle 3.3.1 and PaddleOCR 3.7.0. E0 only.
One synthetic bundled sample at 2x zoom, default center crop 480 by 270. No evaluation split.
The T3 browser timed the OCR action from click until the pending state cleared. Before
preparation the first click took 18.99 s and the repeat 4.11 s. A direct probe measured
torch import at 5.94 s, PaddleOCR import at 3.48 s, model construction at 7.32 s, first
prediction at 3.44 s. Additional runs with four, two and one CPU threads gave no reliable
improvement. The regular reader retained its default settings.

Preparation now runs in the magnifier select listener with no image or output. The local
five-model constructor and the original reader returned identical text for this sample.
A direct preparation took 16.42 s. In two fresh browser runs the first click after spending
time in the tab took 7.53 s and 3.89 s. A repeat took 3.55 s. Setup overlaps other activity
and is still payable on an immediate click. These are individual observations on one
computer, without a change in preprocessing or a general accuracy or speed claim.

Manual OCR playback is a user-requested addition separate from command TTS. The initial
speaker target was covered by Gradio's label at z-index 40. With the icon above that label
in its own layer, a real browser press changed the synthesizer to speaking, a second press
stopped it, and switching modes also stopped it. Three local zh-TW voices were offered.
No human listening assessment. Only the sample was read, with the mandatory warning first.

At 360 by 780, scroll offsets 24, 25, 48, 65, 92, 112, 140 and 180 produced card heights of
220, 220, 208, 188, 145, 111, 72 and 56 px. Returning to zero restored 220 px. The quick menu
remained usable midway. During the slide towards Mode 2 the pill moved from x=5 through 68
and 130 to 144. The content moved from x=-89 through -43 and 2 to 12. The masthead stayed at
x=12. The reverse slide and a phone-sized light-theme blur were also checked.

The two preparation checks failed before wiring. Then `FINDSEE_TEST_WORLD=1` with
`-m pytest -q --tb=short` passed 1789 tests and 6 subtests in 72.21 s, with the existing
torch.jit.load warning. Ruff E9,F63,F7,F82 passed. Additional F401/F841 checks reported nine
baseline findings in eval/eval_mode2_ocr.py, controller.py, personal.py and test_scene.py.

## 18:37Z review and interruption checks for PR 14

Claude reviewed the automatic device selection and then approved the new local OCR and playback
path at 1e6989d. Gemini requested four corrections after reviewing that head. Windows 10, conda
findsee, T3 loopback browser, synthetic sample only. The following E0 checks were run on the actual UI.

| Interaction | Reproduction and correction |
|---|---|
| Open the gear at 875 px wide, then widen to 1280 | The tray originally reached 354 px above the screen. After the change its height was 76 px, top 688, gear collapsed, with all settings retained. |
| Switch to search immediately after OCR starts without a source | The 14-character guidance was hidden before the change. Afterwards it opened off-tab and stayed visible on return without taking focus from search. A visible failure still focused the disclosure. |
| Scroll down 260 px, reopen and search | Previously a programmatic upward scroll left a partially resized form. At widths 875 and 390 the card now ended at 56 px, the result started at 82 px and no sizing flag remained. Keyboard focus in the partly folded quick picker restored the full form. |
| Cancel the real closing animation in the browser | The original desktop picker stayed inert and the video panel kept its resizing flag. After cancellation the desktop gear remained enabled and the closed library panel went back to display none without a resizing flag. |
| Switch back at the top | A previous 56 px card at the top now reopens to 369 px at 1140 or 234 px at 390 in large print without focusing the input. Returning partway through folding also works. |

The default 3.7.0 reader's merged PaddleX configuration for `chinese_cht` reported precisely
`PP-LCNet_x1_0_doc_ori`, `UVDoc`, `PP-LCNet_x1_0_textline_ori`, `PP-OCRv6_medium_det` and
`PP-OCRv6_medium_rec`. These names matched the local preparation options. A first enhancement
requested 824 ms after entering the magnifier took 1163 ms on the synthetic sample during preparation.
A subsequent OCR took 3906 ms. A simulated online-only voice list kept playback off and showed a
local-voice prompt. Restoring local voices allowed play. Starting enhancement stopped the reading.
No listening assessment or physical phone testing. Browser playback stays gated with local voice
controls, and no-command or programmatic tab visits can still incur cold initialization.

`ci/serve_check.py --port 0` passed with 91 components in 8.21 s. The same script with
`--port 8893 -- python -m findsee.app --voice --port 8893` passed with 178 components in 31.6 s.
These startup checks ran at 1e6989d. The interruption fixes were served separately from the
working tree with `-m findsee.mode1 --voice --port 8872`. Both browser sessions were closed.
After the corrections, `FINDSEE_TEST_WORLD=1` and `-m pytest -q --tb=short` passed 1789 tests
and 6 subtests in 73.18 s with the same upstream warning. Ruff E9,F63,F7,F82 passed.

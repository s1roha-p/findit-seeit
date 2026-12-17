# Part D search motion and compact controls

**E0 record** D-20261216T1856Z-codex-8417-search. Codex MAIN lead on Windows 10 in conda `findsee`.
Baseline `71cef64`, with the code in the commit containing this record on
`part-d/smooth-search`. No evaluation split or performance benchmark. The app used
a fresh local data directory, one typed object name and the built-in sample image.
No camera, microphone, human recordings or personal uploads.

## Reproduction and fixes

The T3 browser reported `prefers-reduced-motion: reduce` as false. On the baseline
the entire form disappeared when progress passed 0.56, and the title changed back at
0.44. A search also hid the form immediately while the card was still tall. The
first crossfade put the reopen label over the microphone. An early desktop version
let the illustration extend past the card. Separating the rows and measuring the
available space above the new button fixed both. In a short landscape window the
original 88 px internal scroll became zero at the start of the gesture. Retaining
that offset through the transition kept the microphone at the same vertical position.

## Browser checks

Run `conda run -n findsee --no-capture-output python -m findsee.mode1 --voice --port 8872`
with `PYTHONPATH=src;.`, `GRADIO_ANALYTICS_ENABLED=False`, `HF_HUB_OFFLINE=1` and a
session-only `FINDSEE_DATA_DIR`. Use the local app in an incognito T3 tab.

- At 390 × 844, scroll to 0, 95, 96, 97 and 168 CSS pixels. During the development
  sweep the measured card heights were 226, 142.4, 141, 139.6 and 56 px. Reversing
  through 96 returned to the same height. The full height varies with textbox
  wrapping and font metrics. The input was still visible at the midpoint.
- Search for 眼鏡. The form retracted above the result, whose top settled at 82 px
  with 16 px clearance. Reopening preserved the text and focused the input.
  Opening and dismissing quick search left the scroll position and height unchanged.
- With the motion preference simulated as reduced in the test tab, pressing to fold
  and reopen immediately reached the two endpoints. The override was restored.
- On the final assets, sample each direction at 16.67 ms steps in the rendered DOM
  and reverse midway. Each full trip took 26 simulated frames. No visible row or
  illustration crossed the card edge or the incoming label in the sampled frames.
  The T3 tab sometimes ran in the background, so these controlled frame samples
  check geometry and reversal, not real-time frame rate.

| Browser dimensions | Large print | Open, CSS px | Closed, CSS px | Size caption |
|---|---|---:|---:|---|
| 320 × 720 | on | 228 | 56 | 大 |
| 390 × 844 | off | 234 | 56 | 大 |
| 820 × 1000 | on | 461.85 | 56 | 大字 |
| 1280 × 800 | off / on | 391 / 413.3 | 56 | 大字 |

At 844 × 390, scroll to the microphone inside the card and then scroll the page.
The internal offset held at 88 px. For Mode 2, enhancing without an image opened
the guidance. Enhancing the synthetic sample left the note folded. Tapping the
status label exposed the message, and the label, wrapper and text all had
transparent backgrounds. The local server and temporary browser tab were closed.
These are browser viewport checks. No physical phone or external browser was tested.

## Local checks

- `python -m pytest -q tests/app --tb=short --disable-warnings` passed 183 tests.
- With `FINDSEE_TEST_WORLD=1`, `python -m pytest -q --tb=short` passed 1789 tests
  and 6 subtests in 91.45 s. One upstream TorchScript deprecation warning.
- `node --check src/findsee/app/assets/search.js`, the ASCII Python check and
  `git diff --check` passed. PowerShell first split the Ruff selector at commas.
  Quoting `'--select=E9,F63,F7,F82,F401,F841'` fixed the invocation and Ruff passed.

## PR 15 review follow-up, 2026-12-17

**E0 record** D-20261216T1856Z-codex-8417-focus. Windows 10, conda `findsee` and Node.js 16.20.2.
Baseline `4fc0478`, with the corrections in the commit containing this entry.
No dataset split. The synthetic events include no audio or personal information.

Claude approved the change and identified two regressions. After correcting the
test fixture's connected state, `node tests/app/search_motion.js` failed first
because a voice completion unlocked the faded rows, then because a keyboard
collapse lost focus. Both failures passed after correcting the client scripts.
The test also checks that transcription protects editing, a user who moves away
keeps focus and reduced motion reaches both endpoints without requesting a frame.
The Python suite runs the script when Node.js is installed. Its small DOM fixture
simulates geometry and focus. It does not test browser paint or physical audio.

With `FINDSEE_TEST_WORLD=1`, `HF_HUB_OFFLINE=1` and a separate test data directory,
`python -m pytest -q --tb=short` passed 1790 tests and 6 subtests in 224.88 s.
The existing TorchScript deprecation warning remained. Node syntax checks, Ruff
E9,F63,F7,F82,F401,F841 on the changed Python file and the ASCII scan passed.

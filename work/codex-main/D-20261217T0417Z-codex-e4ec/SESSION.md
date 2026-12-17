# D-20261217T0417Z-codex-e4ec · Part D

Codex MAIN lead, Windows, branch `part-d/consistent-navigation`, baseline
`a476011`. The user requested desktop and phone checks, two optimization
workers, progress pushes, Claude review and merge after green checks.
All checks here are E0 with synthetic inputs and no evaluation split.

## Packed pixel conversion

The backend worker changed the app controller and its tests. In conda
`findsee`, `python -m pytest -q tests/app/test_controller.py` passed all
76 cases. Packed and strided inputs preserve the reference bytes and return
independent, writable buffers. The OCR docstring now describes the original
center crop that the code actually reads.

The first timing harness could not import FindSee until `src` was on the
process import path. On a synthetic 1920 by 1080 packed frame, seven batches
of ten conversions produced medians of 31.92 ms for the NumPy channel copy
and 3.49 ms for OpenCV. The worker used NumPy 2.3.5 and OpenCV 4.10.0 with
eight threads. This measures one conversion only. It cannot predict OCR or
end-to-end speed, and no weights, human audio or private photos were needed.

## Interaction and navigation

The UI worker retained the reversible search motion and recording locks.
Node.js 16.20.2 ran `tests/app/search_motion.js` against synthetic DOM objects.
The initial counter test observed 108 style writes. The identical 12-frame
fold to 120/144 used 55 after caching already painted values. Lock writes
went from 65 to 5 excluding mount, and one reset control took a single
repair instead of five writes. These are call counts, not frame times.

On this Windows machine the local voice app ran from conda `findsee` via
`python -m findsee.mode1 --voice --port 8872` with `src;.` on the import
path, offline model access and an isolated data directory under this
session's scratch folder. T3 browser checks used generated canvas images,
the synthetic sample, and a temporary incognito tab only.

| E0 browser check | Observation |
| --- | --- |
| Desktop at 1280 by 800 | Synthetic file upload and replacement put the source card at 8 CSS px from the top. The last library entry came to 84 px, below the 56 px folded search at 8 px. |
| Desktop phone setting at 1280 by 800 | Both tabs used a 370 px frame, 368 px inside, the same 1265 px document client width and a single document scrollbar. |
| Phone at 390 by 844 | Upload and sample each settled at 8 px. The video chooser preceded the demo button. Both outer edges of the image tools were 0 px. The library heading stayed below the compact card. |
| Image settings | The sheet and actions had the same masked 4 px blur. The preset labels were equal widths. The long controls scrolled inside the sheet. |
| Width changes | No horizontal page overflow at widths 320, 960 and 1280. Dock sizing was deferred to the next frame after an earlier browser resize-observer warning. |
| Speech | The browser exposed three local zh-TW voices. With synthesis volume set to zero in the test tab, two trusted OCR taps produced one local reading with autoplay on and no additional reading with it off. The speaker added a second reading with autoplay off. Both had the warning first. Audible quality and other browsers were not tested. |

The initial Gradio change listener ran before the new image loaded, missing
the scroll. Capturing the actual source image load fixed both layouts.
The shared browser can throttle animation when hidden. Checks used the
settled visible page, including a retry after a probe ran before mount.
The Node playback test uses a synthetic voice and checks untrusted taps,
disabled playback, hidden pages, cancellation, empty results and rejection
of remote-only voices. Voice commands never send OCR to a speech endpoint.

## Offline type

Downloaded the regular and bold TrueType files from the
[supplied Taipei Sans TC Beta folder](https://drive.google.com/drive/u/0/folders/1OJOOly6jo9RID3EE2f7S3N7T-8ZWPv6N)
with PowerShell `Invoke-WebRequest`, using the public Drive download URL
for each file id. The embedded license names SIL OFL 1.1. The bundled notice
includes the license from [Source Han Sans](https://github.com/adobe-fonts/source-han-sans/blob/release/LICENSE.txt).
The conda environment already had fontTools 4.69.1 and Brotli 1.2.1.
The first multiline inline conda command failed. A scratch Python script
using `fontTools.ttLib.woff2.compress(src, dst)` succeeded. It compared
the complete best cmap, family and license fields before and after conversion.

| Face | Drive file id | Original SHA-256 | WOFF2 bytes | Mapped characters |
| --- | --- | --- | --- | --- |
| Regular | 1eGAsTN1HBpJAkeVM57_C7ccp7hbgSz3_ | 8cc967e1e428c552701c461e8169e6ae76c7a23694ea1a6a786d6746adec53c4 | 7,215,352 | 32,731 |
| Bold | 1Om8izPz02Msc15onhS_ki1lrlAIf05Pd | 5249d3bdda9c9f4c62840e804b4d2530b7f4dfab6d68fb508c120b0e7e600419 | 7,803,872 | 32,732 |

The first font test and browser request for bold failed while conversion was
still running. After conversion both requests returned HTTP 200 on localhost
and the browser reported both faces loaded. Staging the tracked Docker context
produced 78 files including both faces and the license. The desktop spec also
contained all three. Neither a Docker image nor a frozen executable was built
locally. No extra packages or system fonts were installed.

## Integration checks

The full offline suite used `FINDSEE_TEST_WORLD=1` with the existing local
detector weights. Both runs of `python -m pytest -q --tb=short` passed
1,794 tests and 6 subtests, with one torch.jit.load deprecation warning.
The second run included a two-frame interlock that prevents a second tap
from claiming a previous result. A final browser run verified that missing
input opened the status with no speech, then a synthetic upload and a new
OCR action started one local zh-TW reading and re-enabled the dock.

The repository Ruff gate E9, F63, F7, F82 passed. An additional F401/F841
scan initially reported nine existing findings. Removed the two unused
controller imports. The stricter rules passed on changed Python files.
The other seven were outside this change. The changed Python files passed
the ASCII scan, Node syntax and both behavioral scripts passed, and
`git diff --check` passed. A few exploratory ripgrep searches used a
nonexistent test path or a wildcard unsupported by PowerShell. Scoped file
lookups replaced those searches. Servers were stopped with Ctrl+C, which
produced the expected conda KeyboardInterrupt.

## README captures

A fresh incognito view of `ce34788` supplied three unedited PNG screenshots.
The desktop start page used 1280 by 762 CSS pixels. The dark photo library
and the magnifier with the built-in sample and preset sheet each used 412
by 835 CSS pixels. The browser rendered the phone captures at 1.25 scale.
No camera or microphone was opened. Both READMEs use the same files with
localized text. No stored user content or browser chrome appears in them.

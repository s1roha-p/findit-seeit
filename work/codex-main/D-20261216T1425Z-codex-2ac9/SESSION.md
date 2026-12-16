# FindSee desktop and mobile interface
Codex MAIN lead, D-20261216T1425Z-codex-2ac9, Part D. User requested a clearer interface for older users, clean logging,
and browser verification at desktop and phone widths. Claude and Gemini available for review.
Origin main 6ca75ee. Windows, conda findsee Python 3.11.18, Gradio 6.32.0, NumPy 2.3.5, pytest 9.2.0.
The local hand-backs from both previous sessions were present at startup and are unrelated.
No human recordings, personal data, model downloads or public hosting. Runtime and synthetic media used the
session scratch folder. The user requested regular commits and pushes on `part-d/elder-friendly-ui`.

## Outcome

The latest app source is `f0c80b9d2b03d292642fbff0e3bfa7d0a824f3df`. The default remains CPU.
The user authorized an isolated local CUDA pair. The conda packages, setup pins and driver were left intact.
The Claude detector worker and the packaging, logging, camera, OCR and voice workers handed back their changes.
Review findings addressed include visible sample-history risk, quick-picker wording, early inference feedback,
large type, result focus, stale voice answers, dock clearance and phone layout. See the change log for commits.

## Verification on Windows

The test browser used loopback, an isolated FINDSEE_DATA_DIR, offline model loading and synthetic media only.
The integrated smoke record is `work/results/20261216T161100Z_D_voice-ui.json` (E0, two synthetic utterances).

| Check | Observation |
|---|---|
| T3 desktop and responsive views | Checked 1366×768, 1280×820, 390×844, 390×650 and 320×700, including large print and the desktop phone view. |
| Search | Submission folds the card and focuses the answer. Scroll down past the header to fold, return to the top to expand. A 390×650 scene label previously covered the bar. After isolation, hit testing returns the bar above the label. |
| Speech | Synthetic SAPI streams populated both boxes. At 390×844 both controls stayed 56 CSS pixels tall on the final check. Correcting a 3× command to 4× set zoom to 4. With autoplay off the audio remained paused at zero and replay started manually. Upload defaults off. |
| Results | A sample hit showed 遙控器最後出現在客廳。 and a second dated line. Only the first went to TTS. Older photos clear playback. |
| Camera | A synthetic canvas of the public desk fixture produced numbered boxes for the remote and phone through the local detector. Stopping and switching tabs ended the preview. No physical camera or microphone used. |
| Magnifier | Loaded the sample, ran real PaddleOCR on CPU, saw the pending message before completion and focused text afterwards. Missing input led to guidance. The settings arrow showed the actual preset and six adjustments. The fixed bar had zero hit-test failures on desktop and phone outside busy periods. |
| Test suite | `FINDSEE_TEST_WORLD=1`, 1769 passed and 6 subtests passed. A torch.jit.load FutureWarning remains. Demo and CUDA voice HTTP checks both passed. |

## Commands

Run from the repository root with conda `findsee`. The first line is the approved one-time package installation.
No global environment changes were made. The launcher adds the overlay to the child only for auto/cuda.

```powershell
conda run -n findsee --no-capture-output python -m pip --isolated install --disable-pip-version-check --no-deps --no-cache-dir --only-binary=:all: --target .cache/findsee-cu130 --index-url https://download.pytorch.org/whl/cu130 torch==2.14.1+cu130 torchvision==0.29.1+cu130 --timeout 120 --retries 3 --progress-bar off
$env:PYTHONPATH = 'src;.'
$env:HF_HUB_OFFLINE = '1'
$env:GRADIO_ANALYTICS_ENABLED = 'False'
$env:FINDSEE_DATA_DIR = "$PWD\work\tmp\D-20261216T1425Z-codex-2ac9\data"
$env:FINDSEE_TEST_WORLD = '1'
conda run -n findsee --no-capture-output python -m pytest -q --tb=short -o "console_output_style=count"
conda run -n findsee --no-capture-output python -m ruff check --select 'E9,F63,F7,F82' src tests eval ci scripts start.py
conda run -n findsee --no-capture-output python ci/serve_check.py --port 8873 --timeout 150 -- python -m findsee.app --mode1 demo --port 8873
conda run -n findsee --no-capture-output python start.py check --device cuda --port 8860
conda run -n findsee --no-capture-output python start.py --device cuda --port 8860 --no-launch
$env:PYTHONPATH = "$PWD\src;$PWD;$PWD\.cache\findsee-cu130"
conda run -n findsee --no-capture-output python ci/serve_check.py --port 8874 --timeout 180 -- python -m findsee.app --voice --device cuda --port 8874
```

The existing CPU pair was torch 2.15.0+cpu and torchvision 0.29.2+cpu. With NVIDIA RTX 3060 Laptop 6144 MiB
and driver 621.01 the isolated pair cleared the GPU NMS probe. In the single desk.png check, the CPU and CUDA
boxes matched for both items. CPU remote/phone confidences were 0.879/0.609 and CUDA 0.880/0.607. This is
one example, with different library versions. It does not measure equivalence, speed or accuracy. A separate
strict CUDA call recognized a synthetic 手機在哪裡 question with faster-whisper 1.2.1 and CTranslate2 4.9.3.
PaddlePaddle 3.3.1 is CPU-only. The camera and voice controls have no dependency on Ollama.

## Failures, limits and open reviews

An early Gradio placeholder, tests for the old log format and an obsolete classifier mock failed and were fixed.
Browser checks caught CSS container rules dropped by the launch path, a blank settings button, a hidden-tab mount
race, a mislabeled audio action, a microphone waveform changing height and an overlapping label. Each was corrected
and rechecked. The project Ruff selection passed. An optional F401/F841 sweep reported nine pre-existing findings
across eval/eval_mode2_ocr.py, app/controller.py, mode1/personal.py and tests/mode1/test_scene.py. No unrelated
cleanup was included. All 27 changed Python files were ASCII and git diff --check passed.

Open HIGH ledger items reviewed for this scope. Codex A-010/A-012 stay open for consented session accounting
and an audible-start latency study. A-014 through A-016 stay open for split, labeling and held-out-run controls.
No collection, test split or detector threshold changes. A-017 (video write atomicity) remains separate from
the preview, which does not write sightings. Claude A-019 through A-022 are guard and approval decisions outside
this UI task. No harness or authority changes. No physical-device, elder, macOS, Linux, installer or container
validation in this session. No E1/E2 conclusions or merge request.

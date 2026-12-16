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

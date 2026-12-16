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

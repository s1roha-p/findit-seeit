# 2026-12-16_14-55_part-a-detector-cuda-device — Mode 1 detector device selection (cpu / cuda / auto)

- **Status:** Integrated with launcher and application device options on `part-d/elder-friendly-ui`
- **Agent / part:** claude (assigned by the Codex MAIN lead under claim D-20261216T1425Z-codex-2ac9) / A
- **Backlog id:** none (lead assignment 2026-12-16)
- **Commit(s):** Enable opt-in CUDA for local detection, speech and OCR
- **Baseline:** none (no evaluation run; CPU default unchanged)

## Files
- `src/findsee/mode1/detect.py` — `DEVICE_CHOICES`, `CudaUnavailableError(RuntimeError)`, `_cuda_problem()` probe,
  `resolve_device()`; `Detector(device="cpu"|"cuda"|"auto")` with `.device`, `.requested_device`,
  `.device_reason`; model moved before `set_classes`; `predict(device=...)`; CLIP on the same device
  in FP32 (`ClipRescue` / `ClipVerifier` `device=` keyword, `_clip_classifier(prompts, device)`).
- `tests/mode1/test_detect_device.py` — 19 synthetic tests (no model, weights or GPU).

## What and why
The lead asked for an optional CUDA path for Mode 1 (RTX 3060 Laptop on the team machine). Default stays `"cpu"`,
so evaluation callers and their records are unchanged. `"auto"` uses CUDA only when torch and torchvision are both
CUDA builds, torch sees a device and one `torchvision.ops.nms` call on GPU 0 works; otherwise it falls back to
the CPU and keeps the reason. An explicit `"cuda"` raises `CudaUnavailableError` before any weight is loaded or
downloaded (CLAUDE.md 5.8). The YOLO-World network is moved before `set_classes` so its CLIP text encoder runs on
the GPU. Predictions use the FP32 default. The rescue CLIP model is cast to FP32 because `clip.load` returns FP16
weights on CUDA and the 0.9 thresholds were chosen on FP32 CPU scores.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| full pytest, Windows 10, conda `findsee` (torch 2.15.0+cpu) | - | 1755 passed, 1 skipped, 1 failed (see notes) | none | E0 | n/a |

The initial worker run was model-free. The lead then checked the actual detector on the synthetic desk
fixture using CPU and an isolated GPU pair. Both found the same remote and phone with identical boxes.

## Interfaces touched
`Detector`, `ClipRescue`, `ClipVerifier`: new keyword `device` (default `"cpu"`, additive). New public
`resolve_device`, `CudaUnavailableError`, `DEVICE_CHOICES`. CLI wiring belongs to the lead.

## Rollback
Restore `src/findsee/mode1/detect.py` and delete `tests/mode1/test_detect_device.py`.

## Platform coverage
Windows CPU and RTX 3060 Laptop CUDA, synthetic desk fixture only. See the Part D session record.

## Comment discipline
Every added block, line and variable is commented; new functions and classes have docstrings; files are ASCII.

## Notes / follow-ups
- The lead fixed the one-argument classifier test double and added CLI handling for `CudaUnavailableError`.
  The device, launcher, app and voice integration rerun passed 327 tests and 6 subtests.

# 2026-12-16_14-25_part-d-elder-friendly-ui — FindSee on desktop and mobile

- **Status** DONE on `part-d/elder-friendly-ui`, awaiting team review
- **Agent / part** Codex MAIN lead / D with Part A, B and OCR integration
- **Backlog id** B-13
- **Commits** 39f5d08, 19922a0, a1b27dc, 376f4b0, 7cb89e5, 2cb4170, 1b5f165, 94596ac, a3f2bc0, f0c80b9
- **Baseline** origin/main 6ca75ee, no evaluation baseline

## Files

- `src/findsee/app/{main,controller,camera}.py` and `assets/` provide the two views, local controls, feedback and previews.
- `src/findsee/mode1/{__main__,backend,detect,ui,personal_ui}.py` provide detector selection, previews and labeled panels.
- `src/findsee/voice/{asr,backend}.py` and `eval/ocr.py` support optional independent GPU selection.
- `start.py`, `ci/package_demo.py` and `ci/docker/context.py` cover launch, log output and bundled assets.
- App, launcher, detector, audio and OCR tests exercise wiring, error handling, privacy boundaries and device choices.
- README, architecture and environment guides in both languages, the Traditional Chinese voice guide and session evidence.

## What and why

The two tabs emphasize the next action. Search folds when scrolling or submitting and opens again at the top.
Pale panels keep their own color while open. The sample warning is visible before loading. Numbered preview boxes
and an optional fullscreen view support local demonstrations without indexing browser frames. A fixed bottom dock
reserves space for magnification and OCR, jumps to progress immediately, then focuses the result. The arrow exposes
the same presets and six controls as the inline settings. Global preferences cover layout, autoplay and file inputs.

Both recorders return to one button after filling editable text. Submitting a search speaks the short location
and keeps the original dated sentence on screen. Magnifier commands speak only bounded confirmations or prompts,
never OCR or medicine text. Logs omit user text and sensitive paths on handled failures. CPU remains the default.
See the companion Part A change log and the session record for the user-authorized isolated CUDA installation.

## Evidence

| Check | Result | Record | Tier | Input |
|---|---|---|---|---|
| Typed, recorded and edited queries and commands | Recognized both synthetic inputs and applied a corrected 4× command | 20261216T161100Z_D_voice-ui | E0 | Synthetic, n=2 |
| Desktop, phone, large print, dock and camera | Verified overlap fixes, real detection on simulated camera, CPU PaddleOCR | D-20261216T1425Z-codex-2ac9 | E0 | Public desk fixture and built-in samples |
| Local suite | 1769 passed and 6 subtests passed, one upstream torch warning | D-20261216T1425Z-codex-2ac9 | E0 | No held-out data |
| HTTP smoke checks | Demo and local CUDA voice returned HTML and Gradio config | D-20261216T1425Z-codex-2ac9 | E0 | Loopback |

Full reproduction notes and failed intermediate checks are in
[SESSION.md](../work/codex-main/D-20261216T1425Z-codex-2ac9/SESSION.md).

## Interfaces touched

The user requested the layout and optional CUDA. Local CLIs accept `--device cpu|auto|cuda`.
`Mode1Answer` retains `answer_text` and adds display and speech properties. Browser recorder callbacks are private.
The detector, ASR and OCR device arguments default to CPU. Data formats and evaluation defaults are unchanged.

## Rollback

Revert this branch's listed commits newest first, including the packaging changes with their assets.
Omitting the device flag bypasses the isolated pair without changing the conda environment.

## Platform coverage

Windows 10, conda findsee, CPU and RTX 3060 Laptop. No human recordings, physical camera, phone hardware,
macOS, Linux, GPU Paddle, final installer or container build. No E1/E2 claim.

## Comment discipline

The changed Python files are ASCII. Docstrings and comments describe the new callback, privacy and device boundaries.

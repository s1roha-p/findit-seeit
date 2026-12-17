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

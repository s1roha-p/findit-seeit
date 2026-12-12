# Round 6 Lane C8 session

- **Role and claim:** Codex MAIN peer, Part C and Part D evaluation, `C-20261129T2327Z-codex-a9ce`, `part-c/dual-orch-test`.
- **UTC:** Claimed at 2026-11-29T23:27Z. Verification completed at 2026-11-29T23:36Z.
- **Contract:** [Round 6 frozen lane specification](../../gemini-main/C-20261129T2327Z-gemini-e722/LANES.md), sections 1.1–1.6 and 2.
- **Environment:** Windows 10 (19045), conda `findsee`, Python 3.11.18, NumPy 2.3.5, OpenCV 4.10.0, pytest 9.2.0. Used CPU and synthetic test fixtures with injected OCR, including a probe for the early CLI validation path.
- **Coordination:** The existing Round 5 working-tree edits were the baseline. The three advisor ledgers contained no open HIGH entries. The lead owns the integrated test run and claim release.

## Work

- OCR CLI now calls the shared Mode 2 preset builder before manifest hashing or loading. The six overrides can be applied independently, and a non-denoiser override can also hold a setting constant across a denoiser sweep. A fixed denoiser and a sweep are mutually exclusive.
- ROI tests cover source coordinates, clamp-before-pad behavior, minimum extent, independent BGR crop ownership, override zoom, output sizing, and package exports.
- Diagnostics tests cover retained area, threshold versus rounded saturation, 8-connected speckle, display-specific metrics, input validation, ASCII JSON, and unchanged input and working-directory files.
- FPS and camera tests cover custom settings, early validation, denoiser metadata and record slugs. The camera tests use synthetic capture and deterministic ticks.
- Architecture now lists both new modules and describes the ROI handoff and OCR override interface.

## Verification history

| Check | Outcome |
|---|---|
| Conda environment and package probe | Passed in `findsee` with the versions above. |
| `conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider tests/eval/test_eval_mode2_ocr.py` | First run passed 63 tests in 1.05 s. The final run included the preset lookup error test and passed 64 in 1.03 s. |
| Inline ASCII and `py_compile` check in conda `findsee` | The first syntax-check command stopped on a wrong standard-library attribute. The retry used the importlib bytecode writer and intercepted it in memory. Both checks passed for all six lane Python files. |
| `git diff --check` for tracked lane files | Passed. |
| ROI, diagnostics, FPS, and camera test execution | Assigned to lead integration. Peer implementation sources were kept out of the blind test review. |

A startup command targeted an unrelated installed skill with a zero-line read. No file content was captured and no
file was written by that command. The applicable project skills were read from the repository.

No evaluation record IDs were generated. [Handback](HANDBACK.md)

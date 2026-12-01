# Round 8 Part D blind tests and architecture sync

- **Status** Ready for lead integration
- **Agent / part** Codex MAIN C10 (`D-20261201T0951Z-codex-4c07`) / D
- **Backlog** B-13 (app shell) and B-17 (medication OCR disclaimer)
- **Baseline** `035ad15` on `part-d/app-shell`
- **Commit** Unstaged and uncommitted
- **Contract** [Round 8 frozen interfaces](../work/gemini-main/D-20261201T0951Z-gemini-c68b/LANES.md)

## Files and purpose

- [Config and types tests](../tests/test_config_and_types.py) cover the shared public exports, configuration paths
  and defaults, item aliases, and validated frozen types while checking existing Mode 2 preset behavior.
- [Controller tests](../tests/app/test_controller.py) exercise offline demo queries, independent image copies,
  ROI handoff using the source image, and medication disclaimer formatting with injected OCR.
- [App tests](../tests/app/test_main.py) exercise app construction, the headless path, and CLI launch arguments.
- [Architecture](../docs/project/ARCHITECTURE.md) records the Part D modules and documents the frozen interfaces.
- [Handback](../work/codex-main/D-20261201T0951Z-codex-4c07/HANDBACK.md) and the C10 workboard cell record the
  integration status and verification.

## Evidence and platform coverage

In conda `findsee` on Windows 10 with Python 3.11.18, in-memory `py_compile` passed for 3 of 3 test files and the
ASCII byte check passed for 3 of 3. The bytecode writer was intercepted on each compile. Pytest and runtime
verification are lead integration work. No evaluation record was generated. macOS and Linux remain untested.

## Interfaces and rollback

The tests and documentation follow the shared config, types, controller, and Gradio entry-point interfaces
frozen for Round 8. To roll back C10, remove its three test files and two lane records, reverse its architecture
hunks, and restore the previous last cell of the C10 workboard row. The production implementation belongs to
lanes G7-S1 and G7-S2.

The tests document their fixtures, synthetic inputs, and expected behavior with docstrings and inline comments.

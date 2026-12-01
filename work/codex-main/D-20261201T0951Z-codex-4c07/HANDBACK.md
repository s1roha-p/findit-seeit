# Round 8 lane C10 handback

Codex MAIN, Part D, `D-20261201T0951Z-codex-4c07`. The changes are unstaged and uncommitted on `part-d/app-shell`.
The [frozen lane contract](../../gemini-main/D-20261201T0951Z-gemini-c68b/LANES.md) is the basis for the tests and
architecture update.

| Deliverable | Coverage |
|---|---|
| [Config and types tests](../../../tests/test_config_and_types.py) | Public exports, path defaults and override, canonical items and immutable aliases, existing preset behavior, and the five validated frozen records. |
| [Controller tests](../../../tests/app/test_controller.py) | RGB/BGR conversion and frame ownership, box clipping, offline demo matching and audio fallback, found and unseen items, original-frame ROI handoff, preset overrides, and injected OCR with the B-17 label. |
| [App tests](../../../tests/app/test_main.py) | Gradio construction, injected controller, launch suppression, port bounds and launch arguments, and package entry-point exit status. |
| [Architecture](../../../docs/project/ARCHITECTURE.md) | Gradio package layout, validated shared records, the data-directory override, and the offline backend, handoff, OCR and CLI contracts. |

## Verification

Windows 10, conda `findsee`, Python 3.11.18. A single inline `python -B -c` invocation intercepted all three
`py_compile` writes and confirmed that every source byte was below 128.

| File | In-memory `py_compile` | Non-ASCII bytes |
|---|---|---:|
| `tests/test_config_and_types.py` | Pass | 0 |
| `tests/app/test_controller.py` | Pass | 0 |
| `tests/app/test_main.py` | Pass | 0 |

C10 did not inspect or execute the concurrently written implementation. Pytest, real Gradio callbacks, and
runtime integration results remain pending lead verification. The test harness uses synthetic arrays, fake
OCR, and a mocked launcher. The first app-test patch invocation failed to parse before writing the file.
The corrected invocation applied the file before the three-file verification.

[Change log](../../../change_log/2026-12-01_09-51_part-d-round8-blind-tests-and-arch-sync.md)

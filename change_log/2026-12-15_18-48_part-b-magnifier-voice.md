# Magnifier voice controls

B-20261215T1848Z-codex-93c7, Codex MAIN, Part B, 2026-12-15 UTC. Base ebabb4f.

One recording drives one operation. Whole-phrase matching rejects mixed and unrelated requests.
The immutable Preset carries all six controls. Selecting a profile resets all six and adjusting yellow
compensation selects color_precomp so the gain is visible. Slider values follow the UI grid and limits.
The trusted response vocabulary includes labels and bounded numbers. No medication text, OCR output,
image content or arbitrary transcript can be read aloud. The two image operations need UI success checks.
The existing Mode 1 prompt stays separate. The guides use the new Mode 1 transcript label and keep the
Mode 2 OCR button name. Omit `--voice` to disable both voice interfaces.

## Synthetic dev checks

Windows 10 build 19045, i7-11370H CPU only, conda findsee Python 3.11.18. No new dependencies.
Run the following in PowerShell from the root with the existing small model and SAPI Hanhan Desktop.
Each invocation uses the same 25 WAVs in one synthetic session and creates a separate aggregate record.

```powershell
$env:PYTHONPATH='src;.'
$env:PYTHONUTF8='1'
$env:GRADIO_ANALYTICS_ENABLED='False'
$env:HF_HUB_OFFLINE='1'
$env:FINDSEE_DATA_DIR="$PWD\work\tmp\B-20261215T1848Z-codex-93c7\data"
conda run -n findsee --no-capture-output python work/codex-main/B-20261215T1848Z-codex-93c7/commands_dev.py
```

E1 on dev only. Exact command and argument, including two expected rejections. No people, E2, OCR,
legibility, browser playback timing or elder speech claim. All three records retain +dirty because of the prior
local hand-back and, on the second run, pending documentation. Evaluated code was committed before each run.

- 46a0698, `20261215T185253Z_B_magnifier-commands`, 23/25 correct, CER 4.10%. Rows 17 and 21 misheard
  the bilateral denoise label and sample loader. The next prompt includes those full labels.
- cdd416a, `20261215T185459Z_B_magnifier-commands`, same input digest sequence, 24/25 correct, CER 1.64%.
  Row 21 still substituted 再入 for 載入. Accept that exact sample phrase without relaxing the whole-command rule.
- 931cca4, `20261215T185722Z_B_magnifier-commands`, 25/25 correct, CER 1.64%. Same ordered WAV digest
  across all runs. Median ASR time 2.50 s, p90 3.31 s. Tuned on these dev cases.
- Phase 1 validation passed 55 voice tests and 6 subtests before adding a prompt-isolation test, then
  38 command tests and 39 with the homophone regression. Ruff E9,F63,F7,F82 and ASCII scan passed.

## Gradio integration

The new private listener under the preset buttons in `findsee.app --voice` accepts one recording and the
current controls and source image. It has no OCR or status input. Sample and enhance reuse the existing
callbacks. Enhancement runs with OCR off. An unexpected OCR payload is discarded. The preset listener now
responds to manual input so a programmatic preset change cannot undo a subsequent voice adjustment.
Recognition errors get a fixed message. If synthesis fails, the settings still apply and old audio clears.

E0 B-magnifier-upload, code a2c05dc, Gradio 6.32.0 on the same Windows laptop. Four synthetic dev uploads
from commands01 on port 8871. Browser navigation first failed during detector startup, then succeeded.
The preview reported no microphone, so the test used the upload input. q21 loaded the 960x540 sample,
q05 set zoom to 3, q23 returned a 960x540 enhanced image and q24 (request to read text) got only spoken
help. OCR stayed empty and the enhanced result remained. The confirmation player advanced. No independent
speaker check or physical phone test. At 1280x800 the preset and tuning columns were side by side, at
390x844 they stacked with no horizontal overflow. The later portrait rule from PR #10 was merged after
these browser checks. The server was stopped by Ctrl+C (conda KeyboardInterrupt).

The only merge conflict was the workboard after PR #9. Both sides' claims were retained. The portrait
merge was clean. Five focused UI checks passed, including the OCR sentinel and manual-override checks.

At ca2be6d after PR #10, conda findsee `python -m pytest -q --tb=short` passed 1685 tests and 6 subtests,
one opt-in detector skip. Ruff E9,F63,F7,F82 passed. Both `python ci/serve_check.py --port 8871` (79 demo
components) and the same command with `-- python -m findsee.app --voice --port 8871` (159 components)
passed before and after merging the portrait rule. Session scratch removed after verification.
The skipped detector test passed separately with FINDSEE_TEST_WORLD=1 (torch.jit.load deprecation warning).

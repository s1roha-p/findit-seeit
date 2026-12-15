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
legibility, browser playback timing or elder speech claim. Both records retain +dirty because of the prior
local hand-back and, on the second run, pending documentation. Evaluated code was committed before each run.

- 46a0698, `20261215T185253Z_B_magnifier-commands`, 23/25 correct, CER 4.10%. Rows 17 and 21 misheard
  the bilateral denoise label and sample loader. The next prompt includes those full labels.
- cdd416a, `20261215T185459Z_B_magnifier-commands`, same input digest sequence, 24/25 correct, CER 1.64%.
  Row 21 still substituted 再入 for 載入. Accept that exact sample phrase without relaxing the whole-command rule.
- Phase 1 validation passed 55 voice tests and 6 subtests before adding a prompt-isolation test, then
  38 command tests. Ruff E9,F63,F7,F82 and ASCII scan passed.

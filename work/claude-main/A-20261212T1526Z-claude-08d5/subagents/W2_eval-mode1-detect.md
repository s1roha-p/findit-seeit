# W2 - implement eval/eval_mode1_detect.py (B-01 per-item detection report), bound: one module

Lead: Claude MAIN A-20261212T1526Z-claude-08d5. Contract: work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md
sections 0, 1.2 and 1.3 (frozen; follow it exactly; where it is silent, choose and record the choice).

1. Read AGENTS.md, the LANES file, eval/records.py, eval/dev_pilot.py (top: sys.path bootstrap, CLI style),
   src/findsee/config.py (TARGET_ITEMS, ITEM_SYNONYMS, DEFAULT_DETECTION_SCORE_THRESHOLD),
   src/findsee/types.py (Detection), src/findsee/mode1/detect.py.
2. Write only eval/eval_mode1_detect.py. The lead is changing Detector.detect to accept score_threshold
   (LANES 1.1) in parallel; do not edit detect.py. Never load the real model.
3. Smoke with a fake detector only: write a scratch script under work/tmp/A-20261212T1526Z-claude-08d5/W2/ and run it
   by path with `conda run -n findsee --no-capture-output python -B <script>` (PowerShell: set
   $env:PYTHONPATH='src;.' first). Use tests/fixtures/mode1/desk.png plus a scratch annotation JSON. Do not write
   work/results; use --results-dir inside your scratch for any --write-record check.
4. ASCII-only source, module docstring, docstrings on every function, detailed comments on every block and variable.
5. Record in work/claude-main/A-20261212T1526Z-claude-08d5/subagents/W2_record.md: file sha256, smoke commands and
   outputs, choices beyond the contract, limits.

Must not: edit other files, open tests/eval/test_eval_mode1_detect.py, install, download, run git commands that ask,
touch data/ or work/results/. Hand back: path, sha256, smoke results, deviations.

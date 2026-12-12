# W3 - blind contract tests for eval/eval_mode1_detect.py (B-01), bound: one test file

Lead: Claude MAIN A-20261212T1526Z-claude-08d5. Contract: work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md
sections 0, 1.2 and 1.3. Test against that text only. Do NOT open eval/eval_mode1_detect.py (it is being written in
parallel by W2); do not assert anything listed in section 1.3.

1. Read AGENTS.md, the LANES file, eval/records.py (record validation you can rely on), src/findsee/config.py,
   src/findsee/types.py (Detection), and one existing eval test for style (tests/eval/test_dev_pilot.py, top only).
2. Write only tests/eval/test_eval_mode1_detect.py. Import the module as `from eval import eval_mode1_detect as m`.
   Use tmp_path, synthetic numpy images written with cv2.imencode + bytes, and a fake detector object whose
   detect(image, *, score_threshold) returns given Detections and records its calls. No real model, camera,
   network. For --write-record use --results-dir under tmp_path and assert on the record file content.
3. Cover: load_annotations accept/reject cases (each bullet of 1.2), box_iou (overlap, touch, containment,
   identity), match_image (greedy by score, tie rules, duplicate detections -> FP, wrong-label overlap ->
   confusion), summarize (None ratios, "all"), evaluate (single detect call per image with min threshold, operating
   threshold always present, per-threshold filtering, every item key present, sha256 mismatch, out-of-bounds box,
   missing file, unknown detection label), main (exit codes and tier/split rules, stdout is one JSON object, record
   written with part A and required fields, nothing written on error, detector_factory called once after
   validation and not at all when validation fails).
4. Verify with `conda run -n findsee --no-capture-output python -B -m py_compile tests/eval/test_eval_mode1_detect.py`
   (PowerShell, $env:PYTHONPATH='src;.'). Do not try to run the tests against the missing module; collection errors
   are expected until the lead integrates. Scratch only in work/tmp/A-20261212T1526Z-claude-08d5/W3/.
5. ASCII-only, docstring per test, detailed comments. Record in
   work/claude-main/A-20261212T1526Z-claude-08d5/subagents/W3_record.md: test count, sha256, what each group asserts,
   contract ambiguities you found.

Must not: edit other files, install, download, run git commands that ask, touch data/ or work/results/.

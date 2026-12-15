# A-20261213T1609Z-claude-36ad - Claude MAIN lead after Gemini handoff (part A)

Took the lead from Gemini MAIN (`work/gemini-main/A-20261213T1607Z-gemini-opt1/HANDOFF.md`, kept as Gemini's record,
including its WebUI zh-TW and docs review in sections 5-6, which the user asked to keep as is and not act on now).

- Done: lossless fused pruning, faster video indexing with still-frame reuse, opt-in synonym prompts.
  Full write-up and numbers: `change_log/2026-12-13_16-10_part-a-mode1-cpu-speed-and-synonyms.md`.
- `e0_mode1_ap_fused_prompts.jsonl`: `python -m eval.mode1_ap --ranking fused --prompts single|synonyms` output.
- `probes/`: the scratch scripts behind the numbers. `clip_bench.py` and `ap_variants.py` import
  `findsee.mode1.clip_fast`, an eager/int8 CLIP tower tried in this session and removed because it gave no speed-up
  (fp32) or lost accuracy (int8); they no longer run against the committed tree.
- Stopped on user instruction: a WebUI wording worker (its unfinished edits were discarded with its worktree) and a
  docs reviewer (report not acted on). Workers from now on: Opus, medium effort.

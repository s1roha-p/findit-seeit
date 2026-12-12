---
description: Gemini RESEARCH ADVISOR pass on a frontier model (Carbon or Neon) — one or several commissioned optimization jobs (complexity, code, memory, caches, I/O, storage, budget), one report each in advisor/gemini/reports/ plus ledger entries. Writes only inside advisor/gemini/.
---
1. Only in a session the user assigned ADVISOR and commissioned for optimization research. Read `GEMINI.md` (ADVISOR
   paragraphs), `AGENT_ADVISOR.md` and `docs/project/RESEARCH_ADVISOR_GEMINI.md` in full; announce `Gemini Carbon
   RESEARCH ADVISOR` or `Gemini Neon RESEARCH ADVISOR` (the model you run on) with your model ID.
2. Take the jobs from the user's message: each names its path, workload and form. If one is missing, ask - do not
   guess.
3. Follow `.agents/skills/advisor-research/SKILL.md` end to end with `<agent>` = `gemini`. No app runs, tests,
   evaluations, benchmarks or profilers: write each probe under `advisor/gemini/tmp/` for MAIN to run.
4. A question outside optimization belongs to the other research roles - Claude Mythos
   (`docs/project/RESEARCH_ADVISOR.md`) or Codex Astra (`docs/project/RESEARCH_ADVISOR_CODEX.md`): name it for a
   commission there instead of answering it.
5. Finish with the skill's ≤ 10-line chat report.

# 2026-12-03_17-02_gemini-research-advisor — Gemini frontier RESEARCH ADVISOR role (optimization)

- **Status:** DONE (documents and entry files); STAGED (the harness patch below waits for the user's `git apply`)
- **Agent / part:** claude / harness and documents (no part); session `H-20261203T1702Z-claude-1371`
- **Backlog id:** none (role set-up; it proposes the commissions P-1 to P-5)
- **Commit(s):** committed on `main` together with this entry
  (`git log -- change_log/2026-12-03_17-02_gemini-research-advisor.md`)
- **Baseline:** none (documents only)

## Files
- `docs/project/RESEARCH_ADVISOR_GEMINI.md` — new charter: the optimization research form of the Gemini ADVISOR role
  on a frontier model (Carbon, Neon)
- `docs/zh-TW/RESEARCH_ADVISOR_GEMINI.md` — its Traditional Chinese reading mirror
- `CLAUDE.md` (section 3), `AGENTS.md` (research advisors), `GEMINI.md` (ADVISOR, research form) — the role in the
  three entry files
- `docs/project/RESEARCH_ADVISOR.md`, `docs/project/RESEARCH_ADVISOR_CODEX.md` and their `docs/zh-TW/` mirrors — the
  third role in the cross-references, the "not for" lists and the division-of-work tables
- `docs/project/ORCHESTRATION_METHOD.md` and its mirror — the Gemini research advisor is launched as its own
  top-level thread, like the other two
- `advisor/README.md`, `README.md`, `README.zh-TW.md`, `docs/zh-TW/README.md`, `docs/zh-TW/REPO_GUIDE.md` — indexes
- `work/BACKLOG.md` — proposed commissions P-1 to P-5
- `work/claude-main/H-20261203T1702Z-claude-1371/harness_gemini-research-advisor.patch` — the same role in
  `AGENT_ADVISOR.md`, `.agents/skills/advisor-research/SKILL.md` and `.agents/workflows/advisor-research.md`, as a
  patch (the guard denies an agent's write to these, R4)

## What and why
The user asked for a research advisor role for Gemini's frontier models whose jobs are optimization. The project had
two research forms of the ADVISOR role - Claude Mythos (mechanism, design, adversarial and vulnerability review) and
Codex Astra (statistics, derivation, literature) - and neither covers the cost of a path. The new charter gives the
Gemini role seven report forms: complexity analysis, code optimization, memory efficiency, cache behaviour, I/O
efficiency, storage complexity, and a budget across a whole path.

The role keeps the ADVISOR contract unchanged, so it runs no benchmark or profiler. Three standards follow from that:
a predicted gain is a simulation until MAIN measures it on a named machine; every predicted gain names the probe that
would confirm it (an existing benchmark, or a script under `advisor/gemini/tmp/` that MAIN runs); every proposal
states whether the output stays identical, stays within a stated tolerance, or changes - and a change of output is a
preset, parameter or interface change for the user, not an optimization.

## Evidence
| what | result |
|---|---|
| `git apply --check --verbose` of the harness patch on this tree | exit 0; 3 files, 39 insertions, 20 deletions |
| `selftest.py`, MAIN, conda `findsee`, Windows 10 | 0 failures |

The patch changes Markdown only; the guard does not load these three files. The ADVISOR and harness-edit self-test
states were not run: their launch variables are the user's to set.

## Interfaces touched
none (no product code)

## Rollback
Revert the commit. If the patch was applied: `git apply -R` with the same patch file.

## Platform coverage
Documents only. Self-test: Windows 10, MAIN state, pass; other platforms and launch states untested in this session.

## Comment discipline
No code written.

## Notes / follow-ups
- **For the user:** apply the harness patch from the project root, then commit it:
  `git apply work/claude-main/H-20261203T1702Z-claude-1371/harness_gemini-research-advisor.patch`. Until then
  `.agents/workflows/advisor-research.md` still says the research roles are not for Gemini; its own fallback (keep
  `advisor/gemini/`, ask which charter to follow) and the first-message commission in the charter's section 9 work
  without the patch.
- `part-d/app-shell` edits the backlog's research table, `PROGRESS.md`, the workboard and the `docs/zh-TW/` indexes
  too: its next merge to `main` needs a keep-both resolution there, and the mirror count in `README.zh-TW.md` and
  `docs/zh-TW/README.md` becomes 15 once `B12_COLLECTION_GUIDE.md` and this charter are both on `main`.
- The charter names the models Carbon and Neon as the user gave them and records no model ID; check
  `orchestrator_capabilities` when launching (`ORCHESTRATION_METHOD.md`).

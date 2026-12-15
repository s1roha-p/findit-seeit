# 2026-12-15_10-35_orchestration-session-start-and-handback — role question at session start; threads message the lead

- **Status:** DONE
- **Agent / part:** claude / harness (all parts)
- **Backlog id:** none (user request, 2026-12-15)
- **Commit(s):** see `git log -- docs/project/ORCHESTRATION_METHOD.md` (pushed to `main` on the user's instruction)
- **Baseline:** none

## Files
- `docs/project/ORCHESTRATION_METHOD.md` — new section "Session start: role and available agents"; the top-level
  thread hand-back rule now requires both `HANDBACK.md` and a `t3_thread_send` message to the lead.
- `docs/zh-TW/ORCHESTRATION_METHOD.md` — the same two changes in the reading copy.
- `AGENTS.md` ("Role selection") — one sentence pointing to the new start-of-session rule (guard asked; user-requested).
- `GEMINI.md` — one sentence: a session with no role in the first message asks first.

## What and why
The user asked for two contracts. (1) A session the user starts without a role in its first message asks once
whether it is a MAIN (in T3 Code, the lead); a MAIN/lead that was not told which other providers' agents are
available asks that too, because `orchestrator_capabilities` shows what is configured, not what the user wants used
(usage limits, threads to reuse). Sessions launched by a lead take their role from the task text. (2) A top-level
thread did not wake the lead (it only wrote `HANDBACK.md` and its final message); it now also sends the lead a short
`t3_thread_send` message (never `freshContext`) naming the file. The lead includes its thread id in task texts.

No session reads `ORCHESTRATION_METHOD.md` automatically (it is not in the start-of-session reading list of
`CLAUDE.md` section 8, the `main-session-start` skill or the SessionStart hook; only `AGENTS.md` points to it), so
the role rule is also pointed to from `AGENTS.md` and `GEMINI.md`, which every session reads at start.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| docs only | - | - | none | n/a | n/a |

## Interfaces touched
none (no code)

## Rollback
Revert the commit; nothing depends on it.

## Platform coverage
n/a (documentation)

## Comment discipline
No code changed.

## Notes / follow-ups
- Not changed (harness-denied, rule 12): `.agents/skills/main-session-start/SKILL.md` step 2 still says "Announce
  `<Agent> MAIN` (unless the user assigned ADVISOR)", and the SessionStart hook banner prints `Role: MAIN` (that is
  the guard's permission scope, not the session's job). Step 1 of the skill reads `AGENTS.md`, so the new rule is
  reached; a one-line skill patch can follow if the user wants it.

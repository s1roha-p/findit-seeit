# 2026-12-01_17-00_part-d-round9-zh-tw-docs-entry — Round 9 Traditional Chinese (`zh-TW`) Entry & Full `docs/zh-TW/` Mirror

- **Status:** STAGED
- **Agent / part:** gemini (`D-20261201T1700Z-gemini-a4f2`: Lead `gemini-pro-orchestrator-neon` + two `gemini-4-neon` edit-only runners `G8-S1`, `G8-S2`) / D
- **Backlog id:** Part D docs (user request: Traditional Chinese entry + full mirror strictly for human team members and visitors, keeping English canonical for agents)
- **Commit(s):** uncommitted on `part-d/app-shell` (base `7292ee7`)
- **Baseline:** `7292ee7` (`1012 passed`)

## Files
- `README.md` — Added top switcher banner linking `README.zh-TW.md` and `docs/zh-TW/README.md` (explicitly scoped to human readers; agents stay on English canonical contracts), refreshed `2026-12-01` status summary and repository map, and added PowerShell quick-launch commands.
- `README.zh-TW.md` — Added complete Taiwan Traditional Chinese entry page for team members, instructors/TAs, and visitors (`Mode 1`/`Mode 2` overview, current `part-d/app-shell` status, full document table, PowerShell quick-start, and live tracker links).
- `docs/zh-TW/README.md` — Added structured Traditional Chinese documentation hub by reader role plus 13-file mirror index.
- `docs/zh-TW/REPO_GUIDE.md` — Added consolidated Traditional Chinese folder/tracker guide covering `src/`, `eval/`, `tests/`, `scripts/`, `data/`, `work/`, `work/results/`, `advisor/`, `PROGRESS.md`, `work/BACKLOG.md`, `work/WORKBOARD.md`, `change_log/`, and root agent file orientation.
- `docs/zh-TW/*.md` (13 mirrored files matching `docs/project/*.md` 1:1):
  - Lane `G8-S1` (7): `PROPOSAL_REVIEW.md`, `WORK_SPLIT.md`, `ARCHITECTURE.md`, `EVALUATION_PROTOCOL.md`, `DATA_POLICY.md`, `ENVIRONMENT.md`, `DECK_FIXES_AND_USR_DRAFT.md`.
  - Lane `G8-S2` (6): `MODE2_DEMO_GUIDE.md`, `MODE2_EVAL_BRIEF.md`, `HOOKS.md`, `ORCHESTRATION_METHOD.md`, `RESEARCH_ADVISOR.md`, `RESEARCH_ADVISOR_CODEX.md`.
- `work/gemini-main/D-20261201T1700Z-gemini-a4f2/` — `LANES.md`, `SESSION.md`, `briefs/{G8-S1,G8-S2}.md`.

## What and why
Provides human team members, instructors, TAs, and visitors with a complete, easy-to-navigate Taiwan Traditional Chinese entry point and faithful 1:1 translation of every document under `docs/project/` and folder guide, while explicitly keeping English canonical files untouched for coding agents and hooks.

## Evidence
| what | result | record / evidence path | tier | n |
|---|---|---|---|---|
| `docs/zh-TW/` 1:1 parity, UTF-8, link, banner & heading audit (`findsee`) | `PARITY_OK`, `ENC_BAD: []`, `LINKS_BAD: []`, `BANNERS_BAD: []`, `HEADINGS_BAD: []`, zero Simplified glyphs | `D-20261201T1700Z-gemini-a4f2/SESSION.md` | E0 | 18 docs (`README.md`, `README.zh-TW.md`, 16 under `docs/zh-TW/`) |
| Full `pytest` suite (`findsee`) | `1012 passed in 13.90s` (`0` failures/warnings) | `D-20261201T1700Z-gemini-a4f2/SESSION.md` | E0 | n=1012 |

## Interfaces touched
None (human documentation only; canonical agent rules, `docs/project/`, Python source, `eval/`, and tests untouched).

## Rollback
Restore `README.md` (`git checkout -- README.md`) and remove `README.zh-TW.md`, `docs/zh-TW/`, `work/gemini-main/D-20261201T1700Z-gemini-a4f2/`, and this change-log entry.

## Platform coverage
Windows 10 Home (AMD64, conda `findsee`, Python 3.11.18): UTF-8 link/parity/glyph audit and full `1012/1012` pytest run passed.

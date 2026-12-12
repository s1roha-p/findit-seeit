# 2026-12-12_16-57_part-a-mode1-round-a4 — annotation init race fix, merge subcommand, member photo guide

- **Status:** DONE
- **Agent / part:** claude (lead `A-20261212T1526Z-claude-08d5`, no workers) / A
- **Backlog id:** B-01 (dev photos for E1)
- **Commit(s):** see `git log -- scripts/annotate_mode1.py docs/project/MODE1_PHOTO_GUIDE.md` (round A4)
- **Baseline:** `262c5c7` (annotation helper as delivered by W6)

## Files
- `scripts/annotate_mode1.py` — `_write_document(..., exclusive=True)` now claims the target name atomically with
  `open(path, "x")` (`O_CREAT | O_EXCL`) before `os.replace`, and removes its own empty placeholder if the move
  fails. The old `path.exists()` check followed by `os.replace` let two concurrent `init` runs both pass and the
  later one overwrite the earlier file (Codex C-A3 review finding #7, deferred in round A3). New `merge`
  subcommand: one new annotation file from several per-session files, input order kept, raw labels kept, a photo
  listed twice refused, never over an existing file or an input.
- `tests/test_annotate_mode1.py` — 6 new tests: rival file during validation kept; a rival exclusive create right
  before the move is refused (the discriminating test); failed move leaves no placeholder or temp file; 8 threads
  `init` the same file and exactly one wins; `merge` order/labels/splits; `merge`'s three refusals.
- `docs/project/MODE1_PHOTO_GUIDE.md`, `docs/zh-TW/MODE1_PHOTO_GUIDE.md` — member guide for B-01 dev photos: the
  seven items and their `--label`, framing like a fixed home camera (overview, small items, occlusion, frame edge,
  remote next to phone, about 1 in 10 empty photos), what must never be in a photo (people, reflections, personal
  data, unredacted drug bags), sessions and the 60/40 dev/test split by session decided up front, and the commands
  (`sanitize`, `init`, `draw`/`add`/`remove`, `status`, `preview`, `merge`, `eval_mode1_detect.py --split dev`).

## What and why
The user asked what else Part A can do while no webcam is connected and another member works on Part B. B-01 E1
is blocked only on the team's own boxed photos, so members get a guide and the tool gets the one missing step
(merging per-session files). The init race was the one open finding from the round A3 Codex review.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| `tests/test_annotate_mode1.py` (conda `findsee`) | 30 passed | 36 passed | this log | E0 | tmp_path fixtures |
| new race tests against the committed (pre-fix) `_write_document`, swapped in from `git show HEAD` | none | the 3 race tests that reach it fail as expected (8 concurrent inits: 3 "won"; rival create before the move succeeded and was overwritten; no claim made); the 4th fails only because the swapped function does not see the test's validator hook | this log | E0 | scratch, removed |

No detection numbers changed; no record written.

## Interfaces touched
`scripts/annotate_mode1.py`: new `merge` subcommand (additive). LANES 3.2 behaviour of the other subcommands is
unchanged except that a concurrent `init` loser now always gets the "already exists" error.

## Rollback
Revert the commit; the old exists-then-replace path returns and `merge` disappears. The guides only describe
commands.

## Platform coverage
Windows 10 (NTFS), conda `findsee`, CPU. `open(path, "x")` is atomic on local NTFS, ext4 and APFS; network drives
were not tested. macOS / Linux untested.

## Comment discipline
Docstrings and comments on every new block and variable (lead-written).

## Notes / follow-ups
- Concurrent `add`/`draw` on the same file can still lose an update (read-modify-write). The guide keeps one file
  per session and one member per session, so this was not changed.

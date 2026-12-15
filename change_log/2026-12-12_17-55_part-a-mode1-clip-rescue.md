# 2026-12-12_17-55_part-a-mode1-clip-rescue — optional CLIP rescue of low-score boxes (members: objects hard to detect)

- **Status:** DONE (option, off by default; enabling it in the app is a user decision)
- **Agent / part:** claude (lead `A-20261212T1526Z-claude-08d5`) / A
- **Backlog id:** B-01; user report "they find several objects hard to be detected"
- **Commit(s):** see `git log -- src/findsee/mode1/detect.py` (this change)
- **Baseline:** `20261212T155647Z_A_mode1-detect-web`, `20261212T155616Z_A_mode1-detect-synthetic` (no CLIP)

## Files
- `src/findsee/mode1/detect.py` — `ClipRescue` and `Detector(..., rescue=None)`. With a rescue, the model is asked
  down to `RESCUE_FLOOR` (0.02); boxes scoring in [0.02, 0.30) (at most the 30 highest, sides >= 8 px) are shown to
  CLIP, and one becomes a detection only when CLIP's top item has probability >= 0.9 (label and score from CLIP).
  Unconfirmed candidates keep their raw label and score; a rescued box duplicating a kept box of the same item
  (IoU > 0.5) is dropped; the caller's threshold is applied last. Without a rescue nothing changes.
- `eval/eval_mode1_detect.py` — `--verify {none,clip,rescue,clip+rescue}`; both CLIP parts share one model;
  record `config.verify` (effective) and `config.rescue` (band, min_prob, max_candidates).
- Tests: `tests/mode1/test_local.py::test_clip_rescue_confirms_only_confident_low_score_boxes` (fake model and
  classifier), `tests/eval/test_eval_mode1_detect.py::test_default_factory_builds_requested_clip_parts` (4 cases).

## What and why
The threshold sweep shows that lowering the threshold does not help: web recall stays 0.50 even at 0.05 while
false phones grow (record `155647Z`). The misses are boxes the model draws around the right object with a tiny
score and a wrong label (the glasses probe: "keys" 0.031, CLIP "reading glasses" 1.000). A confident CLIP answer
on those crops recovers them.

## Evidence
All E0, at the app threshold 0.30, `git_commit` dirty (Gemini Round 12 edits in the tree), CPU, conda `findsee`.
| what | none | clip | rescue | clip+rescue | record ids | split, n |
|---|---|---|---|---|---|---|
| web recall / precision | 0.50 / 0.50 | 0.67 / 0.67 | 0.58 / 0.54 | 0.75 / 0.69 | `155647Z`, `164218Z`, `172435Z`, `172538Z` (`_A_mode1-detect-web`) | web, 9 images, 12 objects |
| synthetic recall / precision | 0.75 / 1.00 | 0.50 / 0.67 | 1.00 / 1.00 | 0.75 / 0.75 | `155616Z`, `164255Z`, `172458Z`, `172558Z` (`_A_mode1-detect-synthetic`) | synthetic, 3 images, 4 objects |
| `Detector.detect` time, 4 web photos x 3 runs | median 118.4 ms (max 144.1) | - | median 237.9 ms (max 302.2) | - | this log | 12 runs each |
| tests (`tests/mode1`, `tests/app`, Mode 1 eval tests, `FINDSEE_TEST_WORLD=1`) | 368 passed (+4 factory cases) | | | | this log | fakes + real weights |

Rescue alone adds the glasses (web) and the occluding remote (synthetic) with no new false alarm on either set;
the CLIP relabel is what costs on the synthetic drawings (drawn phone -> remote). Sets are tiny and public or
synthetic: no claim beyond E0; the team's own dev photos decide (B-01 E1, `MODE1_PHOTO_GUIDE.md`).

## Interfaces touched
`Detector.__init__` gains keyword-only `rescue=None`; new `ClipRescue`, `RESCUE_*` constants (additive).
`ARCHITECTURE.md` not updated in this commit (the file holds uncommitted Gemini Round 12 hunks); follow-up.

## Rollback
Revert the commit; `rescue=None` is the old behaviour.

## Platform coverage
Windows 10, conda `findsee`, CPU. macOS / Linux untested.

## Comment discipline
Docstrings on the class, method and helper; comments on constants and each step.

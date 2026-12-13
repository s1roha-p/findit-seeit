# 2026-12-13_16-40_part-a-synonyms-app-default — Web app uses synonym prompts with fused ranking

- **Status:** DONE
- **Agent / part:** claude / A (flag in Part D's `app/main.py`)
- **Backlog id:** B-01
- **Commit(s):** this commit on `part-a/mode1` (parent 18cfd53)
- **Baseline:** `change_log/2026-12-13_16-10_part-a-mode1-cpu-speed-and-synonyms.md` (single prompts)

## Files
- `src/findsee/app/main.py` — `--mode1-prompts` has no fixed default: omitted means synonyms with fused ranking and
  single with standard ranking (so `--mode1-rescue off` still works); explicit synonyms with standard stays an error.
- `src/findsee/mode1/detect.py` — `PROMPT_SYNONYMS` comment records where the option is on.
- `tests/app/test_mode1_rescue_flag.py` — default, explicit single, rescue off and standard ranking cases.
- `README.md`, `README.zh-TW.md` — the note now describes the default and how to turn it off.

## What and why
User decision 2026-12-13 ("1." to "turn the two-name prompts on by default now"), temporary like the Small Fused
default until the B-01 team photos. `Detector(synonyms=False)` stays the library default, so evaluations, the camera
CLI and injected callers are unchanged.

## Evidence
E0 numbers are in the baseline change log (web AP50 0.8869 -> 0.9038, 10/1 -> 10/0; rotation mean 0.6482 -> 0.6142).
Start-up with local weights (`python -m findsee.app --no-launch`, src on path, scratch data dir) printed
`Mode 1 prompts synonyms` with ranking fused, small, rescue on. `FINDSEE_TEST_WORLD=1` full suite: 1532 passed.

## Interfaces touched
CLI default of the web app only.

## Rollback
Revert this commit, or run with `--mode1-prompts single`.

## Platform coverage
Windows 10 CPU: pass. macOS / Linux: untested.

## Comment discipline
Changed lines are commented.

## Notes / follow-ups
Recheck on the team's dev photos (B-01 E1) with `eval/mode1_ap.py --prompts single|synonyms` once it can read them.

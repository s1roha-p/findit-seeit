# 2026-11-29_19-00_part-cd-round5-a003-a005-audit-and-reverse-charts — Round 5 A-003 reverse charts, A-005 zero-PII audit fields, and MODE2_EVAL_BRIEF

- **Status:** STAGED
- **Agent / part:** gemini (lead `C-20261129T1900Z-gemini-9e4b`) + codex (Lane C7 `C-20261129T1900Z-codex-5a8c`) / C, D (`eval/`)
- **Backlog id:** B-09, B-11, B-14, T-1, T-3
- **Commit(s):** uncommitted - user commits
- **Baseline:** `e331a76` (`529 passed`)

## Files
- `docs/project/MODE2_EVAL_BRIEF.md` — Frozen pre-`B-12` primary AMD decision family (`A-004`), collection allocation plan (`A-006`), dev tuning priority (`A-001`/`T-2` §3), and zero-PII audit contract (`A-005`).
- `eval/ocr.py` — Added `compute_cer_details` (returning `cer`, `ref_len`, `edit_distance`, `null_reason`), exported in `__all__`; `compute_cer` delegates to it.
- `eval/eval_mode2_ocr.py` — Added `_parse_target_in_crop`, 8 zero-PII `per_item` audit fields (`session`, `ref_len`, per-arm `edit_distance_*`, `null_reason`, `target_in_crop`, `paired_diff`), `summarize_by_session` (equal-band session mean & win rule), `"session_summary"` on preset results, `"session_count"` in `record["dataset"]`, and `__all__`.
- `eval/legibility.py` — Extended `generate` (`A-003`) to render and hash all 4 counterbalanced sheets (`form_a_sim.png`, `form_b_enhanced_sim.png`, `form_b_sim.png`, `form_a_enhanced_sim.png`) plus `"sheets"` and `"schedules"` (`sim_first`/`enhanced_first`) in `answer_key.json`; added `audit_legibility_scores` (`A-005`) and wired `"audit"` into `score` stdout and opted-in `record["metrics"]`.
- `advisor/codex/advice.md` — Marked `A-004`/`A-006` and integrated `A-003`/`A-005` as `[DONE]`.
- (Lane C7 by Codex MAIN `C-20261129T1900Z-codex-5a8c`: `tests/eval/test_{ocr,eval_mode2_ocr,legibility}.py`, `docs/project/ARCHITECTURE.md`, `change_log/2026-11-29_19-00_part-cd-round5-blind-tests-and-arch-sync.md`).
- Evidence outputs: `work/gemini-main/C-20261129T1900Z-gemini-9e4b/evidence/{legibility_cataract,legibility_amd}/`.

## What and why
Implements the user-approved Codex Astra recommendations before real `B-12`/`B-14` collection: freezes the primary AMD inferential family and collection targets (`MODE2_EVAL_BRIEF.md`), ensures odd-order human legibility readers (`enhanced_first`) have counterbalanced PNG sheets and hashes (`A-003`), and records every zero-PII audit field required to reconstruct paired photo/session/reader comparisons (`A-005`).

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| Full `pytest` suite (`findsee`) | `529 passed` (`e331a76`) | `596 passed in 4.42s` (incl. C7 blind tests) | `C-20261129T1900Z-gemini-9e4b/SESSION.md` | E0 | synthetic + fakes, n=596 |
| `eval/legibility.py generate` | 2 sheets (`cataract`/`amd`) | 4 counterbalanced PNGs + SHA-256 `sheets` + `schedules` | `C-20261129T1900Z-gemini-9e4b/evidence/` | E0 | synthetic charts, n=2 conditions |
| `eval/legibility.py score` audit | legacy summary only | `completed_pairs=1, wins=1, missing_pairs=1, unreadable_enhanced=1, missing_sim=1, record_id=null` | `C-20261129T1900Z-gemini-9e4b/SESSION.md` | E0 | 2-row synthetic audit JSON |

## Interfaces touched
Per `work/gemini-main/C-20261129T1900Z-gemini-9e4b/LANES.md` §1 (`eval/ocr.py`, `eval/eval_mode2_ocr.py`, `eval/legibility.py`) and synchronized in `docs/project/ARCHITECTURE.md`.

## Rollback
Remove `docs/project/MODE2_EVAL_BRIEF.md`, `work/gemini-main/C-20261129T1900Z-gemini-9e4b/`, `work/codex-main/C-20261129T1900Z-codex-5a8c/`, and Round 5 change logs; restore `eval/{ocr,eval_mode2_ocr,legibility}.py`, `tests/eval/test_{ocr,eval_mode2_ocr,legibility}.py`, `docs/project/ARCHITECTURE.md`, `advisor/codex/advice.md`, `PROGRESS.md`, and `work/{BACKLOG,WORKBOARD}.md` to `e331a76`.

## Platform coverage
Windows 10 Home (AMD64, conda `findsee`, Python 3.11.18, NumPy 2.3.5, OpenCV 4.10.0, Pillow 13.0.0): `596/596` pytest pass and E0 legibility 4-sheet/audit smoke pass.

## Comment discipline
Verified `0` non-ASCII bytes (`>= 128`) across all 6 Round 5 Python files, with module/function docstrings and detailed inline comments per `CLAUDE.md` rule 1.4.

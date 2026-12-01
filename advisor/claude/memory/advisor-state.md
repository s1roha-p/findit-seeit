# Advisor state — claude

- Last numbered pass: none (ledger initialized 2026-11-20). HEAD at last numbered pass: none.
- Research passes (not numbered passes; nothing pruned or archived):
  - R-1, 2026-12-01 UTC, HEAD `bb90e06`, branch `part-d/app-shell` — adversarial review before `B-12`: entries
    `A-001`–`A-018`, report `reports/2026-12-01_R1_pre-b12-adversarial-review.md`.
  - V-1, 2026-12-01 UTC, HEAD `bb90e06` — vulnerability review of the guard's R6: entries `A-019`–`A-026`, report
    `reports/2026-12-01_V1_guard-r6-vulnerability-review.md`.
  - Both ran in one session launched **without** `FINDSEE_AGENT_ROLE=ADVISOR` (guard role MAIN; scope kept by
    contract) and were commissioned through a MAIN agent's thread; `A-018` asks the user to confirm.
- Next ID: A-027.
- Seeded open hypotheses (from `docs/project/PROPOSAL_REVIEW.md`, to be checked against evidence, not assumed):
  - H1: a COCO-pretrained detector misses the target items; an open-vocabulary detector finds them on the team's photos.
  - H3: Whisper's Mandarin CER on the team's recorded questions is low enough for the demo; Taigi needs another model.
  - H4: the end-to-end latency budget is dominated by the VLM call.
  - H5: median filtering hurts small-character OCR more than bilateral / NLM denoising.
    (R-1 note, not a verdict: the only evidence is E0 on six synthetic cards, records `20261129T174212Z` and
    `20261129T174846Z`, whose cited commit and manifest hash do not identify what ran — `A-003`.)
- Do not re-raise: (none yet)

## What the next numbered pass still owes

1. **Everything a numbered pass does and these passes did not:** rewrite `analysis.md` (still the empty template),
   the garbage collection of marks, pruning and archiving, the full document review (R-1 and V-1 recorded only the
   inconsistencies met on the way: `A-017`, `A-026`).
2. **Process marks and replies** on `A-001`–`A-026`; verify each `[DONE]` against evidence (a failing-first test or a
   rejection with evidence for the HIGH entries, charter section 6).
3. **Score the predictions** and list refutations under "corrections to my own earlier advice":
   - R-1 report §6, P1–P7 (reproducer outcomes, dirty-tree record, baseline floor on native-size photos, AMD paired
     difference with whole-photo references, Gradio temporary files, portrait-photo shapes).
   - V-1 report §6, the seventeen guard decisions (`advisor/claude/tmp/v1_guard_payloads.py`).
4. **Read what these passes did not:** `scripts/build_manifest.py` and the `B-12` collection guide (claimed on the
   workboard 2026-12-01T18:15Z, absent when R-1 read `scripts/`); `tests/` (which loader behaviours are pinned by a
   test); `eval/mode2_visuals.py`, `eval/bench_mode2_camera.py`, the chart renderer in `eval/legibility.py`;
   `guard.py` 1330–2433 and 2836–3566 and the rest of `selftest.py`.
5. **Re-check after the first real data exists:** whether `data/manifests/split.csv` was written once, before the
   first capture, with a recorded seed (`A-008`); whether any tracked file holds a name, a consent note in free text
   or a derived image of a real photo (`A-004`, `A-006`, `A-007`); whether new records carry `+dirty` or a clean
   commit that contains their code and manifest (`A-003`).
6. **Parts A and B do not exist yet.** Proposed commissions R-2, R-3 and V-2 stay proposed; nothing was reviewed or
   assumed about that code.

## Proposed next questions (the user picks, changes or drops them)

- Design: one manifest reader and one collection step for `B-12` — neutral ids, coded consent, metadata removal before
  hashing, pinned split (closes `A-001`, `A-004`, `A-005`, `A-008` with one specification).
- Design: R6 as an allow-list, with target readers for `git apply` / `--output` / pathspecs, three classes of
  confirmation sentence and a permission-mode rule, delivered as a patch under `work/tmp/` for the user to apply
  (closes `A-019`, `A-020`, `A-022`, `A-024`).

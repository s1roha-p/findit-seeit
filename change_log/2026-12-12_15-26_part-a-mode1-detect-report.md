# 2026-12-12_15-26_part-a-mode1-detect-report — Mode 1 per-item detection report (B-01) and prune recovery (B-03)

- **Status:** DONE
- **Agent / part:** claude (lead `A-20261212T1526Z-claude-08d5`, `stage-runner` workers W2, W3, W4) / A
- **Backlog id:** B-01, B-03
- **Commit(s):** `8195c8d` (B-01 report and fixtures), `0479d6d` (B-03 prune recovery); docs and records in the following commits
- **Baseline:** none (first Mode 1 detection record)

## Files
- `src/findsee/mode1/detect.py` — `Detector.detect(image, *, score_threshold=None)`; `None` keeps 0.30; invalid
  values raise `ValueError` before inference.
- `eval/eval_mode1_detect.py` (W2) — new: annotation loader, IoU, greedy per-label matching with label-confusion
  counts, recall/precision (`None` when undefined), one detector call per image at the lowest threshold, per-threshold
  report, CLI with split/tier gates and an optional immutable record (`eval/records.py`).
- `tests/eval/test_eval_mode1_detect.py` (W3, blind to the module) — 53 tests, 144 cases.
- `tests/fixtures/mode1/make_fixtures.py`, `annotations.json`, `desk_overlap.png`, `empty.png` — new synthetic
  fixtures; boxes measured from pixel regions of `desk.png`, never from detector output.
- `tests/fixtures/mode1/web/` — nine openly licensed Wikimedia Commons photos with no people (user request for real
  phone and remote photos), scaled to at most 1280 px, re-encoded without metadata, boxed by hand; `SOURCES.md` lists
  author, license and link. New split `web` (E0 only, sha256 required; LANES 1S) keeps them apart from B-01 dev/test.
  Builder: `work/claude-main/A-20261212T1526Z-claude-08d5/build_web_fixtures.py`.
- `src/findsee/mode1/memory.py` — `prune` no longer raises on a locked file (logs, keeps the retry marker) and
  removes expired orphan JPEGs that have a snapshot name but no row.
- `tests/mode1/test_local.py` — new `test_detect_score_threshold_override`; `test_retry_failed_prune` now expects no
  exception (deliberate contract change, LANES 1R).
- `tests/mode1/test_memory_recovery.py` (W4, blind to `memory.py`) — orphan sweep and locked-file tests.
- `docs/project/ARCHITECTURE.md`, `docs/zh-TW/ARCHITECTURE.md` — `Detector.detect` row and the `eval/` tree line.

## What and why
B-01 needs a repeatable per-item recall/precision report (EVALUATION_PROTOCOL.md: IoU >= 0.5, detector, model file
and threshold named) before any authorized dev photos are measured. The harness runs the detector once at a low floor
and filters per threshold, which is equivalent to separate runs because a box kept at threshold t can only be
suppressed by a higher-scoring box that is also kept at t (up to the model's max-detections cap). B-03: a crash
between writing a snapshot JPEG and inserting its row left a file that the row-driven prune never removed, past the
24-hour retention (DATA_POLICY.md); and a single locked JPEG made every lookup raise because lookups prune first.
Built as two parallel-orchestration rounds (`work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md` 1.2 and 1R).

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| blind contract tests for the harness | none | 144 passed on first run; 145 with the lead's `web` test | this log | E0 | fakes |
| `tests/mode1/test_memory_recovery.py` (blind) | none | 12 passed on first run | this log | E0 | tmp_path |
| `tests/mode1`, `tests/app`, harness and recovery tests with local weights | 108 (Codex handback) | 265 passed | this log | E0 | fakes + one real-model test |
| full suite, working tree with `FINDSEE_TEST_WORLD=1` | not run on this branch | 1346 passed, 4 failed (see notes) | this log | E0 | - |
| `tests/mode1` | 25 passed, 1 skipped | 26 passed, 1 skipped (before W4's file) | this log | E0 | fakes |
| real YOLO-World report, synthetic fixtures | none | at 0.30: TP 3, FP 0, FN 1 (recall 0.75, precision 1.0); same at 0.05-0.20; desk phone + remote found; overlap: occluding remote missed; empty: nothing | `20261212T155616Z_A_mode1-detect-synthetic` | E0 | synthetic, 3 images, 4 objects |
| real YOLO-World report, public web photos | none | at 0.30: TP 6, FP 6, FN 6 (recall 0.50, precision 0.50); phone 4/6, remote 1/4, glasses 0/1, cup 1/1; confusions remote->phone 2, phone->remote 1 | `20261212T155647Z_A_mode1-detect-web` | E0 | web, 9 images, 12 objects |

Overlap probe (`work/tmp/.../L/overlap_probe.py`, scratch): at conf 0.01 the model proposes one `phone` box
(0.479) spanning phone and remote (IoU 0.80 with the phone box) and the remote only at 0.022 (IoU 0.92 with its box);
identical with and without class-agnostic NMS, so NMS is not the cause.

## Interfaces touched
`Detector.detect` gains a keyword-only argument (backward compatible). `MemoryStore.prune` no longer raises
`OSError` for undeletable files. Part D's controller and app are unchanged.

## Rollback
Revert the commits; delete the new fixtures and harness. No runtime data format changed.

## Platform coverage
Windows 10, conda `findsee`, CPU: pass. macOS / Linux: untested.

## Comment discipline
Read by the lead: docstrings on every function, comments on blocks and variables in every new or changed file.

## Notes / follow-ups
- Web photo errors at 0.30 (scratch contact sheet, not tracked): two product-style remote photos detected as
  `phone` (0.51, 0.82) and a black flip-case phone as `remote` (0.75); phone behind a drinking glass missed (glass
  found as `cup` 0.78); notebook and laptop as `phone` (0.40, 0.31); pen holder as `cup` (0.58); glasses and a
  second remote cut by the frame edge missed. A tiny distant phone was found (0.84). Remote/phone confusion is the
  first thing to test on dev photos (prompt wording per item, one change at a time).
- The 4 full-suite failures (`tests/eval/test_records.py` non-repo revision, two `ignored` checks in
  `tests/mode2/test_cli.py`/`tests/test_build_manifest.py`, and one more in `test_build_manifest.py`) come from the
  in-project pytest basetemp (`work/tmp/`, inside the git repo and ignored), which those tests assume is outside a
  repository; the same 4 fail on a clean export of `0479d6d`. They touch no Mode 1 code; not fixed here.
- Occlusion: the occluding object was missed on the synthetic overlap. Check overlapping real objects on dev photos
  before tuning the threshold; lowering it to about 0.02 would admit clutter.
- Real recall needs 20+ authorized dev photos with boxes (B-01 E1); annotation format in LANES 1.2.

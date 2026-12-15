# 2026-12-12_16-14_part-a-mode1-round-a3 — Mode 1 last-seen evaluation, box helper, CLIP re-check, capture budget

- **Status:** DONE
- **Agent / part:** claude (lead `A-20261212T1526Z-claude-08d5`, `stage-runner` workers W5, W6, W7); codex (lane
  C-A3 `A-20261212T1527Z-codex-5cd3`: loopback E2E and review) / A
- **Backlog id:** B-01, B-03 (A-006 input), P-3
- **Commit(s):** `73c1504` (video upload, CLIP re-check, review fixes), `109f804` (last-seen evaluation), `262c5c7`
  (annotation helper); docs, records and coordination in the following commits
- **Baseline:** `20261212T155616Z_A_mode1-detect-synthetic`, `20261212T155647Z_A_mode1-detect-web`

## Files
- `src/findsee/mode1/detect.py` — optional `ClipVerifier` (`Detector(..., verifier=...)`): relabels a detection
  when local CLIP ViT-B/32 names a different item with probability >= `CLIP_RELABEL_MIN_PROB` (0.9). Off by default.
- `eval/eval_mode1_detect.py` — `--verify {none,clip}`; record `config.verify`, `config.clip_relabel_min_prob`.
- `tests/mode1/test_local.py` — `test_clip_verifier_relabels_only_confident_disagreements` (fake classifier).
- `tests/fixtures/mode1/lastseen_demo.json` — scripted demo on the web photos (5 captures, 8 questions).
- `src/findsee/mode1/backend.py`, `ui.py` — `LocalBackend.index_video` and a short-video upload panel (user request:
  member demos without a webcam): 1 frame/s, first 60 s, frames scaled to 1280 px, best frame per item indexed;
  `LocalBackend(clock=...)` for evaluations. `tests/mode1/test_video_upload.py` (W7, blind, 19 tests).
- `eval/eval_mode1_lastseen.py` + `tests/eval/test_eval_mode1_lastseen.py` (W5) — last-seen accuracy through the app.
- `scripts/annotate_mode1.py` + `tests/test_annotate_mode1.py` (W6) — box annotation helper for dev photos.
- Codex review C-A3 (`work/codex-main/A-20261212T1527Z-codex-5cd3/HANDBACK.md`) applied: #1 last-seen run uses its
  own exclusive subfolder (regression test added); #2 UI and architecture text now say the upload stays in Gradio's
  local cache under `data/runtime/`; #3 fixed retention clock in the evaluation (regression test); #4 rollback unlink
  errors logged, never masking the original error; #5 CLIP loaded from the checked local file path; #6 records hold
  `verify_requested` and effective `verify`; #8 sampling always advances. #7 (concurrent `init` race in the
  annotation helper) deferred as low risk.

## What and why
The web photos showed remote/phone confusion as the main detection error. Two single changes were probed (E0, web
only, no tuning claim): clearer prompts for remote and phone ("TV remote control with buttons", "smartphone") made
it worse (the one found remote became "phone", more false phones), so they were dropped; a CLIP second opinion on
each box fixed both product-style remotes (CLIP 1.00 and 0.94) while leaving correct phones and cups alone. The 0.9
threshold kept a tiny distant phone that CLIP misread as glasses (0.78). It stays off by default: on the synthetic
drawings it relabels the drawn phone as a remote. Dev photos decide (B-01 E1).

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| web photos at 0.30, CLIP re-check | recall 0.50, precision 0.50 (`verify none`) | recall 0.67, precision 0.67; remote 3/4; confusions: phone->wallet 1 | `20261212T164218Z_A_mode1-detect-web` | E0 | web, 9 images, 12 objects |
| synthetic at 0.30, CLIP re-check | recall 0.75, precision 1.0 | recall 0.50, precision 0.67 (drawn phone -> remote) | `20261212T164255Z_A_mode1-detect-synthetic` | E0 | synthetic, 3 images |
| last-seen demo, oracle detections | none | 8/8 correct (intent 1.0) | `20261212T164307Z_A_mode1-lastseen-oracle-web` | E0 | web, 5 captures, 8 questions |
| last-seen demo, model detections | none | 7/8 correct; glasses at the frame edge not detected | `20261212T164346Z_A_mode1-lastseen-model-web` | E0 | web, 5 captures, 8 questions |
| Codex loopback E2E (Gradio 6.32, port 7864) | none | photo and 10 s mp4v/MJPG videos uploaded over HTTP, each video sampled 10 and saved 3 frames, phone/remote/cup answered, keys not found, phone handoff to Mode 2 HTTP 200 | Codex HANDBACK | E0 | synthetic video from web photos |
| tests (`tests/mode1`, `tests/app`, harness, last-seen, annotation) with local weights | 265 | 372 passed | this log | E0 | fakes + one real-model test |
| `Detector.detect` CPU time, 1280x720 photo frame, 7 torch threads | none | median 112.7 ms (p90 131.3); with CLIP 211.8 ms (p90 255.5); n=20 after 3 warm-up | this log | E0 | 1 frame |
| JPEG size per 720p photo frame / storage per camera-day | none | q75 60 KB (82.5 / 16.5 / 8.2 MiB at 60 / 300 / 600 s); q85 87 KB (119.9 / 24.0 / 12.0); q95 170 KB (233.7 / 46.7 / 23.4) | this log | E0 | 1 frame |
| encode q85 + write + fsync + `MemoryStore.record` | none | median 35.0 ms (p90 37.9), n=20 | this log | E0 | scratch store |

`capture._save_frame` uses OpenCV's default JPEG quality (95). At a 60 s interval that is about 234 MiB per camera
per day, above the `< 100 MiB/cam/day` budget in Gemini's P-2 report; q85 at 300 s (A-006's proposal) is about
24 MiB. The default is a user decision (A-006); nothing changed here.

## Interfaces touched
`Detector.__init__` gains keyword-only `verifier=None` (backward compatible).

## Rollback
Revert the commit; `verifier=None` is the old behaviour.

## Platform coverage
Windows 10, conda `findsee`, CPU. macOS / Linux untested.

## Comment discipline
Docstrings and comments on every new block and variable (lead-read).

## Notes / follow-ups
- On dev photos, compare `--verify none` vs `--verify clip` (one change), and check small objects, where CLIP crops
  are only a few dozen pixels.

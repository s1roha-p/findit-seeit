# Temporary Small Fused web default

A-20261213T1415Z-codex-cde9 based on 2f793e4. User decision on 2026-12-13
conditional on Gemini review. Gemini requested changes, then approved the
revised temporary default for local team demos pending B-01 validation.
The app defaults to small with fused ranking. Pass --mode1-ranking standard
to restore the previous behavior or --mode1-rescue off alone for YOLO only.
Explicit fused with rescue off remains an error. Standalone Detector, demo,
injected controllers and evaluation defaults are unchanged. Old snapshots
are not rescored. The table percentage and uncertainty threshold of 0.50
use sqrt(YOLO score * CLIP support), an uncalibrated ranking score.

## E0 review and verification

On Windows CPU with conda findsee, eval.mode1_ap.report at floor 0.02 and
operating score 0.30 gave identical ordinary and detailed results for small.
One web session (9 photos, 12 labels) had 10 TP and 1 FP, pooled AP50 0.8869,
macro 0.9389. No positive keys, wallets or medicine bags. Broad cup/wallet
prompts and the revised crop path traded some pooled AP (previously 0.9462)
for broader coverage without changing ordinary TP/FP. On three synthetic
fixtures both scans had 3/4 hits, 0 FP, AP50 1.0 versus 4/4 for standard.
The earlier detailed scan lost primary hits and raised web FP to four.
It now retains primary scores and adds only new, confirmed labels.

CLIP processes up to twelve distinct crops per scale in one batch, skipping
sides below eight pixels. Warm LocalBackend indexing median/p90 across ten
runs was 0.365/0.432 s for desk.png and 2.686/2.865 s for a ten-frame MJPG
video of the same scene at one fps, ten frames sampled. Timing excludes startup.

390 tests passed with FINDSEE_TEST_WORLD=1 on tests/mode1, tests/app and
tests/eval/test_eval_mode1_{detect,lastseen}.py. One torch.jit.load warning.
In-process default CLI smoke with launch intercepted indexed the five demo
photos and located the remote in the living room. No personal media in git.

# Mode 1 recent sightings and optional detailed photo scan

Session A-20261213T1336Z-codex-7ec3 on part-a/mode1, based on e8c2308.
The team reported a 0.36 remote prediction on a charm obscuring earlier answers.
The local UI can now step through five distinct retained frames per label. The
selected frame drives Mode 2. Scores below 0.50 are shown as uncertain.
Retention, ordinary uploads and the small model default are unchanged.

Run python -m findsee.app --mode1-model medium in findsee with src on PYTHONPATH.
The selected medium weight is downloaded on first use with size and SHA-256 checks.
Detailed scan uses 640 plus 960 for a single photo. With default CLIP rescue,
it checks marginal accepted boxes against targets and distractors and requires
agreement on new labels at the second scale. The base threshold stays at 0.30.

## Local E0 observations

Windows CPU, conda findsee. On the nine web fixtures with 12 labeled objects,
using eval.eval_mode1_detect.match_image, the small model gave 7 TP, 6 FP,
5 FN and medium gave 8 TP, 4 FP, 4 FN. Detailed scan matched the respective
counts and took about twice as long. Both modes and sizes got 4 TP and no
errors on the three drawn fixtures. Earlier single-scale 1280 trials combined
with a seven-label weak-box recheck gave 25 FP for small and 15 FP for medium
on web. This comparison does not isolate resolution. No keys or wallet ground
truth is present. The actual team photo was unavailable. The charm case is
simulated in tests. G1.md records hypotheses before the experiment.

Loopback Gradio on 7864 with both checkpoints registered desk.png first as
Desk (ordinary) then Kitchen (detailed). Asking for remote and browsing older
then newer returned Kitchen, Desk, Kitchen with HTTP 200 image responses.
The server was closed. A final padding cap limits memory for panoramic crops.

Rollback by using standard uploads and --mode1-model small. Reverting this
change removes navigation and the optional model without a database migration.

With FINDSEE_TEST_WORLD=1, pytest tests/mode1 tests/app tests/eval/test_eval_mode1_detect.py
tests/eval/test_eval_mode1_lastseen.py passed 381 tests with one torch.jit.load warning.

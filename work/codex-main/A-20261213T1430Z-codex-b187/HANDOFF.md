# Mode 1 transfer to Gemini MAIN, 2026-12-13 14:40 UTC

User wants Gemini to lead now. Only AGY/Gemini is available. Reply in English.
Use the existing shared checkout on part-a/mode1, HEAD 40dffd4. No other branch or PR work.
Do not discard pending changes. Small Fused remains temporary web default (already pushed).
The user approved weight downloads and discretionary commits and pushes for Mode 1.
Follow GEMINI.md, CLAUDE.md, project data rules and the conda findsee environment.
The workboard row for A-20261213T1430Z-codex-b187 hands the scope to Gemini.

## Pending work in this checkout

User chose personal items within the existing seven categories, named and with reference photos.
Review the unstaged README pair, src/findsee/mode1/{memory,ui,personal,personal_ui}.py and
tests/mode1/test_personal.py. The last three new files are untracked (personal.py,
personal_ui.py and the tests). No new dependencies. Persistence uses a separate SQLite
table with names and ORB + color/layout descriptors, no saved reference JPEG apart from
Gradio cache. Shared by local server users until deletion. Find item compares up to three
references to the latest 20 retained frames, including multiple boxes per label, and can
locate a textured object by feature geometry even if no category was found. Review only,
up to three suggestions. No generic history changes, no model training. Low-texture items
may need category hits. Ordinary quick queries still use seven canonical labels.

Initial four tests passed. In-process Gradio client over loopback port 7864 successfully
registered a synthetic pattern, submitted a rotated scene with an injected detector
returning no boxes, found the expected room, fetched the preview HTTP 200, deleted and
closed the server. I then added skip-corrupt handling and a fifth test, not yet rerun.
Run from root in PowerShell with PYTHONPATH=src;. and FINDSEE_TEST_WORLD=1, isolated
FINDSEE_DATA_DIR under the session scratch, GRADIO_ANALYTICS_ENABLED=False, YOLO_OFFLINE=True.

    conda run -n findsee --no-capture-output python -B -m pytest -q --tb=short -p no:cacheprovider --basetemp work/tmp/A-20261213T1430Z-codex-b187/t2 tests/mode1 tests/app tests/eval/test_eval_mode1_detect.py tests/eval/test_eval_mode1_lastseen.py

Fix regressions, write change log, check git diff --check, staged stat and ASCII. Commit
only this feature's files and records, fast-forward push part-a/mode1 unless remote moved.
No PR actions. Keep private scratch and model files out of Git. Tell user how to try it.

## Four-size experiment

Session scratch work/tmp/A-20261213T1430Z-codex-b187/. All S/M/L/X and CLIP SHA-256 verified
with fetch.py, L and X from official v8.4.0 release digests. Keep weights in models/.
No need to install anything. Files run.py, summary.py, bench JSONs, web.py are scratch.
Never commit scratch. User authorized only the specific screenshot photo crop for local
testing, excluding chat and avatar. run.py uses that crop in memory only. Do not read
any other attachment or file outside root. Do not put crop or private predictions into git.

Run one model per process with the above conda environment, e.g. python -B -u run.py x
(using script path under scratch, cwd repository root). Each makes 12 files named
{s,m,l,x}{640,960,1280}_{0,1,2,3}.json, one per scale/orientation. Check for
x1280_3.json before concluding. Do not launch a duplicate if Codex's X is still advancing.
If interrupted, resume only missing files by skipping existing results in run.py.
After all 48 exist, from root run conda run -n findsee --no-capture-output python -B -u work/tmp/A-20261213T1430Z-codex-b187/summary.py
to refresh scores.json. Previous scores.json is partial. Report ordinary web pooled AP50,
macro AP, TP/FP/recall at 0.30, synthetic TP/FP, rotation sensitivity, CPU median/p90
and cumulative peak process working set MiB. 9 public photos (12 annotations), 3 synthetic
(4 annotations) E0, one session each, never count rotations as independent. No labeled
keys, wallets or medicine bags on those panels. i7-11370H CPU, timings approximate,
some concurrent development load. Raw crop is separate from aggregate benchmarks.
Report crop qualitative glasses/wallet detections to user only. Also inspect scores.json
for s+l and s+x max-NMS, averaged support and fallback for missing/weak labels, and rotation
ensembles. Fallback is simulated from predictions, no measured ensemble memory/latency.
Check desk extra detections. Keep defaults unchanged. The user asked for tests, no deployment
of L/X yet. Record aggregate results, clean this session scratch once done, release board.
Current partial web: S640 AP .8869 10/1, M640 .8963 9/0, L640 .9038 10/0. S960 finds
both desk objects but more web false positives. The script overrides one inference size
at a time, so single 960 is different from the app's Detailed scan.

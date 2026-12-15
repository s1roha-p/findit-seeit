# Opt-in Mode 1 joint ranking and AP50

Session A-20261213T1351Z-codex-5f39 on part-a/mode1 based on 9143980. Windows CPU,
conda findsee. Gemini independently suggested checking score inversion,
cross-scale support and absent classes. No test split or personal photos used.

Run python -m findsee.app --mode1-ranking fused with src on PYTHONPATH.
Omit the flag to return to standard ranking. Existing sightings are unchanged.
Fused ranks up to 12 proposals per scale from a 0.02 detector floor using the
geometric mean of YOLO and square-crop CLIP scores. A confident distractor
can reject a box. This score is not a probability. Detailed scan averages
support at 640 and 960. Single-scale proposals get half weight in that mode.

## Reproduction and limitations

Run python -m eval.mode1_ap --model small --ranking fused and repeat for
small/medium and standard/fused. Per-class output is in
work/codex-main/A-20261213T1351Z-codex-5f39/ap50.jsonl.
The metric pools predictions across images and labels at IoU >= 0.50,
grouping ties and summing precision times recall increments with no envelope.
Macro AP excludes classes without positives. Counts below use 0.30.
The legacy detailed mode depends on the requested threshold and is excluded.

| Nine web photos, 12 objects | Micro AP50 | Macro AP50 | TP | FP |
|---|---:|---:|---:|---:|
| Small standard | .5591 | .7354 | 7 | 6 |
| Small fused | .9462 | .9815 | 10 | 1 |
| Small fused detailed | .8719 | .9392 | 10 | 4 |
| Medium standard | .6036 | .5996 | 8 | 4 |
| Medium fused | .9038 | .9583 | 9 | 0 |
| Medium fused detailed | .9171 | .9686 | 9 | 1 |

Exploration included 480/640/960/1280, alternate and expanded label sets,
crop context, prompt averaging, multiple score rules and checkpoint/scale
agreement. The same single web session informed selection. These are E0
development results, not a held-out estimate. Keys, wallets and medicine
bags lack positives. The three synthetic fixtures have four objects. All
configurations reached AP50 1.0 there but both fused models found only
three at 0.30 versus four standard. Detailed fused found one for small and
two for medium. Keep standard as default pending independent team scenes.

386 tests passed with FINDSEE_TEST_WORLD=1 on tests/mode1, tests/app,
tests/eval/test_eval_mode1_detect.py and tests/eval/test_eval_mode1_lastseen.py.
One torch.jit.load deprecation warning. Fused --no-launch reported local,
small and CLIP on. No extra weights or packages required.

# 2026-12-13_16-10_part-a-mode1-cpu-speed-and-synonyms — Mode 1 CPU speed-ups and opt-in synonym prompts

- **Status:** DONE
- **Agent / part:** claude / A (small Part D flag in `app/main.py`)
- **Backlog id:** B-01 (detector quality and speed); follows Gemini handoff `work/gemini-main/A-20261213T1607Z-gemini-opt1/HANDOFF.md`
- **Commit(s):** this commit on `part-a/mode1` (parent 4343940)
- **Baseline:** 4343940 Small Fused (`change_log/2026-12-13_14-15_part-a-small-fused-demo.md`)

## Files
- `src/findsee/mode1/detect.py` — fused single-scale path asks YOLO for boxes >= threshold**2 only (lossless pruning
  before CLIP); `PROMPT_SYNONYMS` and `Detector(synonyms=False)` with `_average_synonyms`.
- `src/findsee/mode1/backend.py` — `index_video` grabs every frame but converts only sampled ones (`grab()` +
  `retrieve()`), and a sample unchanged from the last detected frame (`VIDEO_REUSE_MAX_DIFF` = 12 levels per BGR
  channel on a quarter-size thumbnail) reuses its detections.
- `src/findsee/app/main.py` — `--mode1-prompts single|synonyms` (default single; synonyms needs fused ranking),
  printed as the effective option.
- `eval/mode1_ap.py` — `--prompts single|synonyms`, and the prompt set in each output line.
- `tests/mode1/test_video_upload.py` — reuse off in the 60 s truncation test (its 2 fps frames differ by 8 levels);
  new tests: still clip runs the detector once, a 12 px patch breaks reuse, the difference limit itself.
- `tests/mode1/test_ranking.py`, `tests/app/test_mode1_rescue_flag.py` — synonym averaging maths, fused-only refusal,
  app flag reaches `Detector(synonyms=...)` and conflicts with standard ranking.
- `README.md`, `README.zh-TW.md` — one note each on the flag and on video frame reuse.

## What and why
The user asked for "999x faster" CPU inference and then higher AP. A 999x speed-up is not possible with the same two
networks on this CPU: per photo the small fused path is about 110 ms of YOLO-World and the rest CLIP ViT-B/32 on up
to 12 crops, both already running PyTorch's AVX-512 kernels with 4 threads (`torch.get_num_threads()` = 4 = physical
cores, so Gemini's thread tip is the default). What remains without new packages is avoiding work:
1. Pruning: the fused score sqrt(yolo * clip) <= sqrt(yolo), so a box with yolo < 0.30**2 = 0.09 can never reach the
   app threshold and can only suppress boxes ranked below it. Not asking for those boxes removes them from CLIP.
   The detailed path keeps the 0.02 floor because its low 640 px boxes decide which 960 px boxes are new.
2. Video: unsampled frames are no longer converted to BGR, and a still scene costs one inference, not one per second.
   The reuse test is strict and fails safe (any shake, light change or small object reruns the detector).
3. Synonym prompts (Gemini task-2710): averaging two CLIP text embeddings per item is standard prompt ensembling and
   costs nothing per frame, but it is opt-in because the rotation check went the other way (below).

Tried and rejected (session `work/claude-main/A-20261213T1609Z-claude-36ad/`):
- Eager batch-first CLIP tower with fused attention: identical output (max |dp| 1.8e-6) but no measurable speed-up.
- Per-channel dynamic int8 CLIP: web AP50 0.8869 -> 0.8433, false hits 1 -> 2 (0.8785 with synonyms). Not adopted.
- Direct 224 px letterbox for CLIP crops: 0.8906 vs 0.8869, within noise of 9 photos; not worth a behaviour change.
- YOLO reparameterisation and batching (Gemini: 1.07x / 1.16x) were not attempted; small gain for the risk.

## Evidence
E0 only: 9 public web photos (12 objects, no keys, wallets or medicine bags) and 3 synthetic fixtures, one session
each; Windows 10, i7-11370H CPU, conda `findsee`, torch 2.15.0+cpu, Ultralytics 8.4.235, small YOLO-World, fused.
Timings are interleaved rounds on a laptop whose power limit drifts; for orientation only, not slide numbers.

| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| fused output at 0.30, pruning on vs off | - | 48/48 frames same labels, boxes, order; max score diff 1.3e-6 (CLIP batch size) | probes/prune_check.py | E0 | web+synthetic x 4 rotations, 48 |
| CLIP crops per 48 frames | 135 | 84 | same | E0 | 48 |
| photo detect(), 12 upright fixtures, 3 rounds | total 4.01 s, median 299 ms | total 3.65 s, median 300 ms | same | E0 | 12 |
| still 10 s 720p MJPG clip (desk.png), index_video median | 2.83 s | 0.75 s (3.8x), same detections | probes/video_bench.py | E0 | 1 clip x 3 |
| shaky 10 s clip (random 0-6 px shift per frame) | 2.78 s | 2.55 s (1.1x), same detections | same | E0 | 1 clip x 3 |
| web AP50 micro / macro, TP/FP at 0.30, single prompts | 0.8869 / 0.9389, 10/1 | unchanged | e0_mode1_ap_fused_prompts.jsonl | E0 | web, 9 |
| same, synonym prompts | - | 0.9038 / 0.9583, 10/0 | same | E0 | web, 9 |
| synthetic, both prompt sets | 1.0, 3/0 | 1.0, 3/0 | same | E0 | synthetic, 3 |
| web micro AP50 at 0/90/180/270 deg, single | 0.8869 / 0.5792 / 0.7292 / 0.3973 (mean 0.6482) | - | probes/ap_variants.py | E0 | web, 9 x 4 |
| same, synonyms | - | 0.9038 / 0.3953 / 0.7417 / 0.4162 (mean 0.6142) | same | E0 | web, 9 x 4 |

Tests: `FINDSEE_TEST_WORLD=1 YOLO_OFFLINE=True pytest -q -p no:cacheprovider tests` -> 1529 passed, 1 warning
(the existing `torch.jit.load` deprecation notice from `clip.load`).

## Interfaces touched
`Detector.__init__` gains keyword `synonyms=False` (default keeps every caller unchanged). `VideoIndexResult.frames_sampled`
now counts sampled frames whether detected or reused (the field and type are unchanged). No ARCHITECTURE contract
changes otherwise.

## Rollback
Revert this commit. Nothing else depends on `synonyms`, `--mode1-prompts` or the reuse constants.

## Platform coverage
Windows 10 CPU: pass. macOS / Linux: untested (OpenCV `grab`/`retrieve` and `CAP_PROP_POS_MSEC` are the same API).

## Comment discipline
Every changed block, constant and test has a comment or docstring.

## Notes / follow-ups
- User decision: keep `--mode1-prompts single` as the default, or switch to synonyms after the team's dev photos
  (B-01 E1). The rotation drop is on dependent copies of the same 9 photos; real uploads are usually upright.
- More speed needs a different runtime (OpenVINO or ONNX Runtime with int8 YOLO-World and CLIP, roughly 2-4x on
  this CPU by Gemini's estimate, unmeasured here). That is a package install and needs the user's approval, and the
  int8 CLIP result above means accuracy has to be re-measured for any quantized model.

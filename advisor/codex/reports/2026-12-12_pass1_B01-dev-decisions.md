# B-01 decision note for MAIN · regular pass 1 · 2026-12-12 UTC

**Use the first 20+ authorized, boxed dev photos to find failure modes and compare candidates.** Keep 0.30 with verification off as the reference. The current records give no reason to switch the app default. The next choice is whether a particular change merits a frozen comparison on unseen sessions. Collection, changes to defaults and new acceptance rules remain **Decision: USER**.

Scope is `c9a9972..45cb37c` on `part-a/mode1`. This is a review of saved evidence and code. No detector, evaluation, application or test ran in this pass.

## 1. What the six E0 records show

The detection records use CPU YOLO-World, Windows, conda `findsee`, one run, IoU ≥ 0.5, the same YOLO digest beginning `9b2c17ab` and matching annotation hashes within each pair. The baseline revision is `0479d6d+dirty`, the verifier revision `262c5c7+dirty`. The records do not pin the CLIP file digest. Counts below come from `metrics.thresholds["0.30"]`.

| Record in work/results | Images / objects | TP / FP / FN | What changed |
|---|---:|---:|---|
| `20261212T155647Z_A_mode1-detect-web` | 9 / 12 | 6 / 6 / 6 | Remote 1/4, phone 4/6, glasses 0/1, cup 1/1 |
| `20261212T164218Z_A_mode1-detect-web` | 9 / 12 | 8 / 4 / 4 | Remote 3/4, phone still 4/6. Wallet false positives rose from 0 to 2 |
| `20261212T155616Z_A_mode1-detect-synthetic` | 3 / 4 | 3 / 0 / 1 | The overlapping remote was missed |
| `20261212T164255Z_A_mode1-detect-synthetic` | 3 / 4 | 2 / 1 / 2 | The overlapping phone also became a miss and a false remote |

- The web gains come from `remote_02.jpg` and `remote_03.jpg` in `metrics.per_image`. Ten of twelve web boxes are phones or remotes. There are no positive drug bags, keys or wallets. Correctly omitted recall for those items is undefined. A false wallet can still replace a valid older sighting.
- At 0.20 instead of 0.30, each web arm adds three false positives without a new true positive. No tested lower threshold adds a true positive on either fixture set. That pattern is specific to these fixtures.
- The nine web photos were used to pick the 0.90 cutoff (`src/findsee/mode1/detect.py:39–43`). The comparison reuses those examples. A 0.90 softmax over seven prompts is relative to that list. It does not establish a 90% chance the object has that label. The replacement keeps the detector's original score and box (`:71–83,106–120`). It cannot recover an absent proposal.
- `20261212T164307Z_A_mode1-lastseen-oracle-web` and `20261212T164346Z_A_mode1-lastseen-model-web` are one typed script over five captures, one fixture group, at `262c5c7+dirty`. The oracle gets 8/8, the model 7/8. Of six room requests, five are correct. The two nulls are an unseen item and an unrelated question. Queries 1 and 5 ask for the same phone state. The model misses glasses on query 4. Each arm has perfect intent here, so location and joint accuracy coincide. These are dependent scripted checks.

## 2. Before opening predictions

1. **Reconcile the roster.** Use neutral file and session IDs, coded consent and hashes in the approved split manifest. Keep each room/day/person session in one split. Check session overlap and duplicate hashes across files and against the public and synthetic fixtures. Compare just the roster metadata for held-out sessions. Keep test pixels, boxes and outcomes sealed from the tuning team. A per-folder annotation JSON alone cannot establish the split. The shared validator also requires text-specific fields (`eval/manifest.py:57–71,464–466`). Agree with D on the Mode 1 mapping before capture. Avoid invented OCR labels.
2. **Count coverage.** Tabulate dev images, distinct sessions, ground-truth instances per item, images with the item, and images without it. Identify empty scenes and confusers such as phone cases, remote controls and wallets. Keep all visible targets, including multiple instances and partial objects, under one written boxing rule. Mark small or occluded targets before seeing scores. Twenty photos can contain zero examples of a class. Three boxes would make one miss worth one third of that item's recall, even if the images came from one session.
3. **Check completion.** `scripts/annotate_mode1.py:359–365,665–671` initializes every file with an empty list and reports those files. `eval/eval_mode1_detect.py:310–323` scores them as negatives. Review every preview against the roster, explicitly distinguishing a verified empty scene from unfinished work. Also check partially labeled positives. If a missed phone label is the only difference, a correct phone detection becomes a false positive and the recall denominator shrinks by one. Freeze the reviewed annotation bytes and retain the digest.
4. **Resolve the first comparison.** The lead's `work/claude-main/A-20261212T1526Z-claude-08d5/SESSION.md:48–49` names prompt wording first. The A3 log `change_log/2026-12-12_16-14_part-a-mode1-round-a3.md:31–35,67–68` proposes verification first. Use unchanged prompts and compare verification off/on at 0.30 and cutoff 0.90 on the same dev images, in the same revision. Treat any prompt experiment separately.

## 3. One paired dev comparison

Keep the same selected bytes, item list, weights, preprocessing, IoU and NMS. Record both model digests, the exact prompts and effective verifier. For each item retain TP/FP/FN, recall and precision with numerators and denominators, and a reason for undefined ratios. Separate per-image false alarms on item-absent scenes from duplicate boxes on positive scenes. Keep all thresholds in the report.

| Question | Bounded comparison for MAIN | How to use the result |
|---|---|---|
| Does CLIP repair labels? | Pair detections by image and original box. Count wrong→right, right→wrong, wrong→different wrong, and false alarms by destination item and session. Inspect corrected remotes and all new wallets. | A benefit confined to one session, or a trade of wrong phone answers for wrong wallets, is inconclusive. A consistent gain with limited collateral errors supports taking the candidate to a demo rehearsal. |
| Would a lower score help? | Hold verification fixed. Compare each lower point against 0.30. For each new detection count recovered boxes, duplicate predictions, background hits and latest wrong-room answers. | Only extra false positives favors retaining 0.30. A new correctly localized item suggests a score issue. No overlapping proposal at the floor calls for a framing, occlusion or model check. |
| Will the selected crop work? | Use one positive→absent sequence and one image with multiple same-label candidates. Inspect the selected detection's IoU and the original-source handoff. | A correct room with an incorrect box isolates ranking or crop trouble. A new false positive replacing a true older room isolates a last-seen regression. |

The existing report saves only aggregate per-item counts and per-image totals at 0.30 (`eval/eval_mode1_detect.py:575–611`). Those totals cannot reconstruct every paired transition. Use a small dev-only audit keyed by neutral image ID and box index. If limited to existing records, state which transitions remain unknown. Review results by session and inspect whether removing one session changes the direction. A single session cannot demonstrate between-session stability.

The detection report decodes the annotated source. The photo app and last-seen script detect on re-encoded JPEGs. Video uses scaled frames before saving, and only the highest score per label survives (`eval/eval_mode1_detect.py:566–576`, `eval/eval_mode1_lastseen.py:384–398`, `src/findsee/mode1/backend.py:147–177,192–203`). Check the chosen setting on the intended path. The last-seen CLI currently constructs its detector without a verifier (`eval/eval_mode1_lastseen.py:553–558`). Its existing score supplies no evidence for a CLIP-assisted handoff.

**Interpretation.** E1 can describe these dev sessions, identify poorly covered items and prioritize B-02 checks. It cannot certify seven-item reliability in other homes, decide that fine-tuning is necessary from a handful of misses, estimate speech or camera performance, or supply a slide number. If the choice depends on the relative cost of a missed sighting and a confidently wrong room, show both counts to the owner. Avoid choosing a trade-off after inspecting test data. Freeze a selected configuration and baseline before opening held-out sessions under the existing E2 protocol.

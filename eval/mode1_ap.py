"""Measure pooled, non-interpolated detection AP50 on Mode 1 development fixtures.

Use the same greedy matching as eval_mode1_detect. A detection task has no
canonical count of true negative boxes, so ROC area is undefined here.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence

from eval.eval_mode1_detect import match_image
from findsee.types import Detection


def average_precision(
    samples: Iterable[tuple[Sequence[tuple[str, Sequence[int]]], Sequence[Detection]]],
) -> float | None:
    """Integrate precision over recall jumps at distinct scores, pooling all labels.

    Each sample contains one frame's ground truth and predictions. Count every
    annotated object in the denominator, including those with no proposals.
    Unreached recall contributes zero. Without positives AP is undefined.
    """
    # Keep counts per score across frames so equal scores enter the curve together.
    jumps: dict[float, list[int]] = defaultdict(lambda: [0, 0])
    positives = 0
    for objects, detections in samples:
        positives += len(objects)
        ranked = sorted(detections, key=lambda prediction: -prediction.score)
        previous = 0
        for end, det in enumerate(ranked, start=1):
            jumps[det.score][1] += 1
            if end < len(ranked) and ranked[end].score == det.score:
                continue
            # A greedy higher-scoring match cannot be displaced by a later box.
            # Reuse the evaluator at each local boundary to preserve its tie rules.
            counts = match_image(objects, ranked[:end])["counts"]
            hits = sum(row["tp"] for row in counts.values())
            jumps[det.score][0] += hits - previous
            previous = hits

    if not positives:
        return None
    hits = predictions = 0
    area = 0.0
    for score in sorted(jumps, reverse=True):
        gained, submitted = jumps[score]
        hits += gained
        predictions += submitted
        area += (gained / positives) * (hits / predictions)
    return area


def report(samples: list) -> dict:
    """Include absent-class false positives and the actual app operating point."""
    from eval.eval_mode1_detect import ITEM_KEYS
    from findsee.config import DEFAULT_DETECTION_SCORE_THRESHOLD

    # Macro averaging excludes unlabeled classes. Micro AP still includes their predictions.
    per_item = {}
    tp = fp = 0
    for label, key in ITEM_KEYS.items():
        subset = [([(name, box) for name, box in objects if name == label],
                   [det for det in boxes if det.label == label]) for objects, boxes in samples]
        hits = errors = 0
        for objects, boxes in subset:
            kept = [box for box in boxes if box.score >= DEFAULT_DETECTION_SCORE_THRESHOLD]
            counts = match_image(objects, kept)["counts"].get(label, {})
            hits += counts.get("tp", 0)
            errors += counts.get("fp", 0)
        tp += hits
        fp += errors
        per_item[key] = dict(gt=sum(len(o) for o, _ in subset), ap50=average_precision(subset),
                             tp=hits, fp=errors)
    defined = [row["ap50"] for row in per_item.values() if row["ap50"] is not None]
    return dict(images=len(samples), micro_ap50=average_precision(samples),
                macro_ap50=sum(defined) / len(defined) if defined else None,
                threshold=DEFAULT_DETECTION_SCORE_THRESHOLD, tp=tp, fp=fp, items=per_item)


def main() -> None:
    """Compare both paths on checked-in E0 fixtures only, using local weights."""
    import argparse
    import json

    from eval.eval_mode1_detect import _read_image, load_annotations
    from findsee.config import REPO_ROOT
    from findsee.mode1.detect import Detector

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("small", "medium"), default="small")
    parser.add_argument("--ranking", choices=("standard", "fused"), default="standard")
    # Fused only: averaged synonym prompts (findsee.mode1.detect.PROMPT_SYNONYMS) instead of one per item.
    parser.add_argument("--prompts", choices=("single", "synonyms"), default="single")
    args = parser.parse_args()
    fused = args.ranking == "fused"
    detector = Detector(medium=args.model == "medium", rescue=True, fused=fused,
                        synonyms=args.prompts == "synonyms")
    # Keep the proposal floor fixed and the synthetic and web panels separate.
    fixtures = REPO_ROOT / "tests" / "fixtures" / "mode1"
    for split, folder in (("web", fixtures / "web"), ("synthetic", fixtures)):
        rows = load_annotations(folder / "annotations.json", image_root=REPO_ROOT)
        if not rows or any(row["split"] != split for row in rows):
            raise ValueError("Expected only the named E0 split")
        # Legacy detailed mode uses the requested threshold to select new
        # labels, so filtering one low-floor run would misstate app counts.
        for detailed in ((False, True) if fused else (False,)):
            pairs = [(row["objects"], detector.detect(_read_image(row), score_threshold=0.02,
                                                      detailed=detailed)) for row in rows]
            print(json.dumps(dict(split=split, model=args.model, ranking=args.ranking, prompts=args.prompts,
                                  detailed=detailed, floor=0.02,
                                  **report(pairs))), flush=True)


if __name__ == "__main__":
    main()

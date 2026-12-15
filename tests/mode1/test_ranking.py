"""Regression checks for pooled detection AP and the experimental ranking mode."""

import math
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from eval.mode1_ap import average_precision, report
from findsee.config import TARGET_ITEMS
from findsee.mode1.detect import ClipRescue, Detector
from findsee.types import Detection


def test_ap_counts_unreached_recall_ties_and_absent_classes():
    """A tied false alarm enters with the hit, and a missed object halves recall."""
    target, other = TARGET_ITEMS[:2]
    box = (0, 0, 10, 10)
    truth = [(target, box)]
    correct = Detection(target, 0.6, box)
    wrong = Detection(other, 0.6, box)
    samples = [(truth, [correct, wrong]), (truth, [])]
    assert average_precision(samples) == 0.25
    assert average_precision(reversed(samples)) == 0.25
    assert average_precision([([], [wrong])]) is None
    assert average_precision([(truth, [])]) == 0
    summary = report(samples)
    assert summary["macro_ap50"] == 0.5
    assert summary["fp"] == summary["tp"] == 1


def test_ap_duplicate_and_iou_boundary():
    """A duplicate costs precision at the next recall jump. Exactly half overlap counts."""
    name = TARGET_ITEMS[0]
    box = (0, 0, 20, 20)
    first = Detection(name, 0.8, (0, 0, 10, 20))
    duplicate = Detection(name, 0.6, box)
    last = Detection(name, 0.4, box)
    assert average_precision([([(name, box)], [duplicate, first]),
                              ([(name, box)], [last])]) == pytest.approx(0.5 + 1 / 3)


def test_fused_rank_handles_multiple_instances_and_distractors():
    """High raw scores can be wrong. Low raw scores must not inherit CLIP's near-one score."""
    model = Mock()
    boxes = SimpleNamespace(xyxy=np.array([[0, 0, 20, 20], [20, 0, 40, 20],
                                          [40, 0, 60, 20], [60, 0, 80, 20]]),
                            conf=np.array([0.82, 0.71, 0.36, 0.03]), cls=np.array([5, 2, 2, 2]))
    model.predict.return_value = [SimpleNamespace(boxes=boxes)]
    # Two actual remotes, a charm (first distractor), and a weak proposal.
    classify = Mock(side_effect=[np.eye(8)[i] for i in (2, 2, 7, 2)] * 2)
    rescue = ClipRescue(TARGET_ITEMS, classify=classify)
    detector = Detector(model=model, rescue=rescue, fused=True)
    frame = np.zeros((20, 80, 3), np.uint8)
    ranked = detector.detect(frame, detailed=True, score_threshold=0.02)
    assert len(ranked) == 3 and all(d.label == TARGET_ITEMS[2] for d in ranked)
    assert ranked[0].score > ranked[1].score > 0.3 > ranked[2].score
    assert detector.detect(frame, detailed=True) == ranked[:2]
    assert classify.call_count == 8  # Reuse identical boxes within a call, never across frames.


def test_fused_requires_clip():
    """Reject incompatible configurations before loading weights."""
    from findsee.app.main import main

    with pytest.raises(ValueError, match="CLIP"):
        Detector(fused=True)
    with pytest.raises(SystemExit) as error:
        main(["--mode1-ranking", "fused", "--mode1-rescue", "off", "--no-launch"])
    assert error.value.code == 2


def test_detailed_keeps_primary_scores_and_rejects_shifted_duplicates():
    """Keep both remotes and add a distinct fine-scale target without penalizing either."""
    model = Mock()
    first = SimpleNamespace(xyxy=np.array([[0, 0, 20, 20], [30, 0, 50, 20]]),
                            conf=np.array([0.36, 0.25]), cls=np.array([2, 2]))
    second = SimpleNamespace(xyxy=np.array([[10, 0, 30, 20], [60, 0, 80, 20], [81, 0, 83, 20]]),
                             conf=np.array([0.81, 0.16, 0.92]), cls=np.array([2, 5, 5]))
    model.predict.side_effect = [[SimpleNamespace(boxes=first)], [SimpleNamespace(boxes=second)]]
    classify = Mock(side_effect=[np.eye(7)[k] for k in (2, 2, 2, 5)])
    rescue = ClipRescue(TARGET_ITEMS, classify=classify)
    detector = Detector(model=model, rescue=rescue, fused=True)
    # The two-pixel sliver never reaches CLIP, even though it ranks first by raw score.
    hits = detector.detect(np.zeros((20, 84, 3), np.uint8), detailed=True, score_threshold=0.02)
    assert [hit.score for hit in hits] == pytest.approx([0.6, 0.5, 0.4])
    assert hits[0].box == (0, 0, 20, 20)
    assert hits[-1].label == TARGET_ITEMS[5]
    assert classify.call_count == 4
    assert [call.kwargs["conf"] for call in model.predict.call_args_list] == [0.02, 0.02]


def test_synonym_prompts_average_unit_text_features() -> None:
    """synonyms=True replaces txt_feats with renormalised per-item means of the synonyms' embeddings."""
    # Skip, rather than fail, on the slim CI install (ci/runtime.txt) that has no PyTorch; the averaging
    # maths runs on real torch tensors, so it is exercised wherever the Mode 1 stack is installed.
    torch = pytest.importorskip("torch")

    model = Mock()
    texts_seen = []

    def get_text_pe(texts):
        """Return one distinct unit vector per text, shape (1, n, 4)."""
        texts_seen.extend(texts)
        eye = torch.eye(4)
        return torch.stack([eye[i % 4] for i in range(len(texts))])[None]

    model.model.get_text_pe.side_effect = get_text_pe
    built = Detector(("cup", "custom thing"), model=model, rescue=ClipRescue(
        ("cup", "custom thing"), classify=lambda crop: np.array([0.5, 0.5])), fused=True, synonyms=True)
    # The cup prompt expands to its two synonyms; an unknown item keeps its literal text.
    assert texts_seen == ["cup", "mug", "custom thing"]
    feats = model.model.txt_feats
    assert tuple(feats.shape) == (1, 2, 4)
    expected_cup = torch.tensor([1.0, 1.0, 0.0, 0.0]) / math.sqrt(2)
    assert torch.allclose(feats[0, 0], expected_cup) and torch.allclose(feats[0, 1], torch.eye(4)[2])
    assert built.synonyms is True


def test_synonym_prompts_need_fused_ranking() -> None:
    """Synonyms only change the fused proposal prompts, so other configurations refuse them."""
    with pytest.raises(ValueError, match="fused"):
        Detector(model=Mock(), synonyms=True)

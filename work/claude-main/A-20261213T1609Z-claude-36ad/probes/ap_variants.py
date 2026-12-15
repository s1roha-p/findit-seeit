"""Scratch: E0 AP50 of the fused small detector under CLIP / prompt variants (web 9 photos, synthetic 3).

Usage: python -B ap_variants.py VARIANT [VARIANT ...]; variants: ref, fast_lb, q8_lb, ens, ens_q8.
Prints one JSON line per (variant, split) with mode1_ap.report fields at floor 0.02, detailed=False.
"""

import json
import sys

import numpy as np
import torch

sys.path[:0] = ["src", "."]  # Working-tree package and eval helpers.

from eval.eval_mode1_detect import _read_image, load_annotations  # noqa: E402
from eval.mode1_ap import report  # noqa: E402
from findsee.config import MODELS_DIR, REPO_ROOT  # noqa: E402
from findsee.mode1 import clip_fast  # noqa: E402
from findsee.mode1.detect import Detector  # noqa: E402

fixtures = REPO_ROOT / "tests" / "fixtures" / "mode1"
splits = {"web": load_annotations(fixtures / "web" / "annotations.json", image_root=REPO_ROOT),
          "synthetic": load_annotations(fixtures / "annotations.json", image_root=REPO_ROOT)}
images = {s: [_read_image(r) for r in rows] for s, rows in splits.items()}  # Decoded once.

detector = Detector(rescue=True, fused=True)
rescue = detector.rescue
ref_classify = rescue.classify  # Committed builtin classifier.
ref_score = rescue.score_crops  # Committed bound score_crops (square pad + preprocess).

import clip  # noqa: E402

model, _ = clip.load(str(MODELS_DIR / "clip" / "ViT-B-32.pt"), device="cpu", jit=False)
model.eval()
prompts = ["glasses", "medicine bag", "television remote", "set of keys", "wallet", "smartphone", "cup",
           "keychain charm", "notebook", "laptop computer", "empty desk", "decorative pendant"]
with torch.no_grad():
    text = model.encode_text(clip.tokenize([f"a photo of a {p}" for p in prompts])).float()
    text /= text.norm(dim=-1, keepdim=True)
towers = {"fp32": clip_fast.FastVisionTransformer(model.visual).eval()}
towers["q8"] = clip_fast.quantize_linear(clip_fast.FastVisionTransformer(model.visual).eval())


def letterbox_scorer(tower):
    """score_crops replacement: raw crops -> letterbox 224 -> tower -> softmax over all 12 prompts."""
    def score(image, boxes):
        if not boxes:
            return []
        tensors = [clip_fast.letterbox_224(image[d.box[1]:d.box[3], d.box[0]:d.box[2]]) for d in boxes]
        with torch.inference_mode():
            feature = tower(torch.stack(tensors)).float()
            feature /= feature.norm(dim=-1, keepdim=True)
            return (100.0 * feature @ text.T).softmax(dim=-1).numpy()
    return score


# Synonym ensemble for YOLO-World's text features (Gemini task-2710 candidate).
SYNONYMS = [["glasses", "eyeglasses"], ["medicine bag", "pill pouch"], ["remote control", "television remote"],
            ["key", "keys"], ["wallet", "billfold"], ["smartphone", "cell phone"], ["cup", "mug"]]
original_feats = detector.model.model.txt_feats.clone()  # (1, 7, 512) from set_classes.


def ensemble_feats():
    """Average unit text embeddings over each item's synonyms, renormalised: (1, 7, 512)."""
    flat = [w for group in SYNONYMS for w in group]
    feats = detector.model.model.get_text_pe(flat)[0]  # (n, 512), unit rows.
    out, start = [], 0
    for group in SYNONYMS:
        mean = feats[start:start + len(group)].mean(0)
        out.append(mean / mean.norm())
        start += len(group)
    return torch.stack(out)[None]


ens = ensemble_feats()
for variant in sys.argv[1:]:
    rescue.score_crops = {"ref": ref_score,
                          "fast_lb": letterbox_scorer(towers["fp32"]), "q8_lb": letterbox_scorer(towers["q8"]),
                          "ens": ref_score,
                          "ens_q8": letterbox_scorer(towers["q8"]),
                          "ens_lb": letterbox_scorer(towers["fp32"])}[variant]
    detector.model.model.txt_feats = ens if variant.startswith("ens") else original_feats
    detector.model.predictor = None  # Rebuild the predictor so it sees the new text features.
    for split, rows in splits.items():
        pairs = [(row["objects"], detector.detect(img, score_threshold=0.02)) for row, img in zip(rows, images[split])]
        r = report(pairs)
        print(json.dumps(dict(variant=variant, split=split, tp=r["tp"], fp=r["fp"],
                              micro=round(r["micro_ap50"], 4), macro=round(r["macro_ap50"], 4))), flush=True)

# Rotation check (dependent perturbations of the same 9 web photos): mean web micro AP50 over 0/90/180/270.
import cv2  # noqa: E402


def rotate(image, objects, k):
    """Rotate image k quarter turns clockwise and map (x1, y1, x2, y2) boxes accordingly."""
    h, w = image.shape[:2]
    if k == 0:
        return image, objects
    codes = {1: cv2.ROTATE_90_CLOCKWISE, 2: cv2.ROTATE_180, 3: cv2.ROTATE_90_COUNTERCLOCKWISE}
    maps = {1: lambda b: (h - b[3], b[0], h - b[1], b[2]),
            2: lambda b: (w - b[2], h - b[3], w - b[0], h - b[1]),
            3: lambda b: (b[1], w - b[2], b[3], w - b[0])}
    return cv2.rotate(image, codes[k]), [(n, maps[k](b)) for n, b in objects]


for variant in ("ref", "ens"):
    rescue.score_crops = ref_score
    detector.model.model.txt_feats = ens if variant == "ens" else original_feats
    detector.model.predictor = None
    per_angle = []
    for k in range(4):
        pairs = []
        for row, img in zip(splits["web"], images["web"]):
            rimg, objs = rotate(img, row["objects"], k)
            pairs.append((objs, detector.detect(rimg, score_threshold=0.02)))
        r = report(pairs)
        per_angle.append((round(r["micro_ap50"], 4), r["tp"], r["fp"]))
    print(json.dumps(dict(rot=variant, per_angle=per_angle,
                          mean=round(sum(a for a, _, _ in per_angle) / 4, 4))), flush=True)

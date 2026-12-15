"""Scratch: parity and timing of the fast CLIP image tower against the committed classifier (E0 fixtures only).

Run from the repo root: conda run -n findsee --no-capture-output python -B work/tmp/<session>/clip_bench.py
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path[:0] = ["src", "."]  # Import the working-tree package and eval helpers without installing.

from eval.eval_mode1_detect import _read_image, load_annotations  # noqa: E402
from findsee.config import MODELS_DIR, REPO_ROOT  # noqa: E402
from findsee.mode1 import clip_fast  # noqa: E402
from findsee.mode1.detect import RESCUE_MIN_SIDE, ClipRescue, Detector  # noqa: E402

detector = Detector(rescue=True, fused=True)  # Committed small fused path.
rescue = detector.rescue
fixtures = REPO_ROOT / "tests" / "fixtures" / "mode1"
rows = (load_annotations(fixtures / "web" / "annotations.json", image_root=REPO_ROOT)
        + load_annotations(fixtures / "annotations.json", image_root=REPO_ROOT))
# Per image: the crops the fused 640 pass would classify (eligible, top 12 by YOLO score).
groups = []
for row in rows:
    image = _read_image(row)
    boxes = detector._predict(image, rescue.floor, 640)
    eligible = [d for d in boxes if min(d.box[2] - d.box[0], d.box[3] - d.box[1]) >= RESCUE_MIN_SIDE]
    chosen = sorted(eligible, key=lambda d: -d.score)[:12]
    groups.append((image, chosen))
print("crops per image", [len(c) for _, c in groups], "total", sum(len(c) for _, c in groups))

import clip  # noqa: E402

model, preprocess = clip.load(str(MODELS_DIR / "clip" / "ViT-B-32.pt"), device="cpu", jit=False)
model.eval()
descriptions = ["glasses", "medicine bag", "television remote", "set of keys", "wallet", "smartphone", "cup"]
distractors = ["keychain charm", "notebook", "laptop computer", "empty desk", "decorative pendant"]
with torch.no_grad():
    text = model.encode_text(clip.tokenize([f"a photo of a {p}" for p in descriptions + distractors])).float()
    text /= text.norm(dim=-1, keepdim=True)
fast = clip_fast.FastVisionTransformer(model.visual).eval()
q8 = clip_fast.quantize_linear(clip_fast.FastVisionTransformer(model.visual).eval())


def probs(visual, tensors):
    """Softmax over all 12 prompts for a stacked batch."""
    with torch.inference_mode():
        feature = visual(torch.stack(tensors)).float()
        feature /= feature.norm(dim=-1, keepdim=True)
        return (100.0 * feature @ text.T).softmax(dim=-1).numpy()


def ref(image, dets):
    """Committed path: builtin classifier on _square crops (preprocess resize + center crop)."""
    return np.asarray(rescue.score_crops(image, dets))


def eager_square(image, dets):
    """Fast tower on the committed preprocessing (pure tower-equivalence check)."""
    from PIL import Image
    import cv2
    t = [preprocess(Image.fromarray(cv2.cvtColor(ClipRescue._square(image, d), cv2.COLOR_BGR2RGB))) for d in dets]
    return probs(fast, t)


def crops(image, dets):
    return [image[d.box[1]:d.box[3], d.box[0]:d.box[2]] for d in dets]


def fast_lb(image, dets):
    return probs(fast, [clip_fast.letterbox_224(c) for c in crops(image, dets)])


def q8_lb(image, dets):
    return probs(q8, [clip_fast.letterbox_224(c) for c in crops(image, dets)])


variants = {"ref": ref, "fast_square": eager_square, "fast_lb": fast_lb, "q8_lb": q8_lb}
outputs = {name: [fn(img, d) if d else np.zeros((0, 12)) for img, d in groups] for name, fn in variants.items()}
base = np.concatenate(outputs["ref"])
report = {}
for name in variants:
    other = np.concatenate(outputs[name])
    report[name] = dict(max_abs=float(np.abs(other - base).max()),
                        top1=float((other.argmax(1) == base.argmax(1)).mean()))
print(json.dumps(report))
# Interleaved timing rounds (thermal drift on laptops): total ms over all images per variant.
times = {name: [] for name in variants}
for _ in range(3):
    for name, fn in variants.items():
        start = time.perf_counter()
        for img, d in groups:
            if d:
                fn(img, d)
        times[name].append((time.perf_counter() - start) * 1000)
print(json.dumps({k: [round(x, 1) for x in v] for k, v in times.items()}))

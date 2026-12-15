"""Scratch E0 probe for the remote/phone confusion on the web reference photos (no tuning claim).

For each image: run the detector at 0.30 with a prompt variant, then classify every detection crop with the local
CLIP ViT-B/32 among the seven item prompts. Print detector label, CLIP label + probability and the ground-truth label
of the best-overlapping annotated object (IoU >= 0.5), in ASCII. Writes nothing.
"""

import sys  # Prompt variant from the command line.

import clip  # OpenAI CLIP package (installed), weights loaded from models/clip only.
import cv2  # Decode and crop.
import numpy as np  # Byte buffers.
import torch  # CLIP inference on CPU.
from PIL import Image  # CLIP preprocessing expects PIL RGB images.

from eval.eval_mode1_detect import ITEM_KEYS, box_iou, load_annotations  # ASCII names, IoU, annotations.
from findsee.config import MODELS_DIR, TARGET_ITEMS  # Weights folder and canonical items.
from findsee.mode1 import detect  # Detector and its prompt table.

VARIANT = sys.argv[1] if len(sys.argv) > 1 else "default"  # Which prompt wording to test.
# Variant wording: only the remote and phone prompts change ("one change at a time").
if VARIANT == "remote_phone":
    detect._PROMPTS[TARGET_ITEMS[2]] = "TV remote control with buttons"
    detect._PROMPTS[TARGET_ITEMS[5]] = "smartphone"

model, preprocess = clip.load("ViT-B/32", device="cpu", download_root=str(MODELS_DIR / "clip"))
# Text features of "a photo of a <prompt>" for the seven items, L2-normalised (7, 512).
texts = clip.tokenize([f"a photo of a {detect._PROMPTS[item]}" for item in TARGET_ITEMS])
with torch.no_grad():
    text_features = model.encode_text(texts).float()
    text_features /= text_features.norm(dim=-1, keepdim=True)

detector = detect.Detector()  # Uses the (possibly modified) prompt table.
images = load_annotations("tests/fixtures/mode1/web/annotations.json", image_root=".")
for image in images:
    frame = cv2.imdecode(np.fromfile(image["path"], dtype=np.uint8), cv2.IMREAD_COLOR)
    name = image["file"].rsplit("/", 1)[1]  # Short file name for printing.
    for det in detector.detect(frame):
        x1, y1, x2, y2 = det.box
        crop = Image.fromarray(cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2RGB))
        with torch.no_grad():
            feature = model.encode_image(preprocess(crop).unsqueeze(0)).float()
            feature /= feature.norm(dim=-1, keepdim=True)
            probs = (100.0 * feature @ text_features.T).softmax(dim=-1)[0]  # (7,) class probabilities.
        best = int(probs.argmax())  # CLIP's item index.
        # Ground truth: label of the annotated object with the highest IoU, if >= 0.5.
        overlaps = [(box_iou(det.box, box), label) for label, box in image["objects"]]
        iou, gt = max(overlaps, default=(0.0, None))
        gt_key = ITEM_KEYS[gt] if gt is not None and iou >= 0.5 else "-"
        print(f"{VARIANT:12s} {name:14s} det={ITEM_KEYS[det.label]:15s} {det.score:.2f} "
              f"clip={ITEM_KEYS[TARGET_ITEMS[best]]:15s} {float(probs[best]):.2f} gt={gt_key}")

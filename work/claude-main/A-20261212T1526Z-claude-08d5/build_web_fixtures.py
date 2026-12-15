"""Build tests/fixtures/mode1/web/ from downloaded Wikimedia Commons photos (session record copy).

Run once from the repository root in conda findsee, with the downloads in the session scratch folder:

    python -B work/claude-main/A-20261212T1526Z-claude-08d5/build_web_fixtures.py

Inputs: work/tmp/A-20261212T1526Z-claude-08d5/L/final/<name>.jpg (untrusted downloads; only decoded by OpenCV)
and the picks*.tsv rows (name, thumb URL, license, author, file page). Ground-truth boxes were drawn by the lead
by eye on a 50 px grid on the downloaded pixels and checked on a contact sheet; never from detector output.

Transform: decode, scale so the longer side is at most 1280 px (INTER_AREA), encode JPEG quality 90 (drops all
EXIF/XMP metadata), scale boxes by the same factor rounding outward and clipping to the image.
Outputs: web/<name>.jpg, web/annotations.json (split "web", session "commons01"), web/SOURCES.md.
"""

from __future__ import annotations

import hashlib  # Digest of each written JPEG for the annotation file.
import json  # Annotation file.
import math  # Outward rounding of scaled boxes.
from pathlib import Path  # Portable paths.

import cv2  # Decode, resize, encode.
import numpy as np  # Byte buffers.

# Scratch folder with the chosen downloads and the download metadata.
SCRATCH = Path("work/tmp/A-20261212T1526Z-claude-08d5/L")
# Destination fixture folder (tracked).
OUT = Path("tests/fixtures/mode1/web")
# Longest side in pixels after scaling (same cap as the Mode 2 evaluation working size).
MAX_SIDE = 1280
# Hand-drawn ground truth in downloaded-pixel coordinates: name -> [(alias label, [x1, y1, x2, y2])].
BOXES = {
    "phone_01": [("phone", [250, 420, 1036, 728]), ("cup", [250, 0, 842, 900])],
    "phone_02": [("phone", [203, 336, 907, 701])],
    "phone_04": [("phone", [233, 443, 730, 668])],
    "phone_05": [("phone", [477, 150, 846, 668])],
    "phone_06": [("phone", [282, 490, 420, 538])],
    "phone_08": [("phone", [30, 400, 265, 720]), ("glasses", [1035, 462, 1280, 700])],
    "remote_02": [("remote", [45, 45, 1202, 2200])],
    "remote_03": [("remote", [74, 82, 1188, 1250])],
    "remote_04": [("remote", [72, 515, 410, 1280]), ("remote", [0, 435, 68, 760])],
}


def main() -> int:
    """Write the scaled JPEGs, annotations.json and SOURCES.md; print one line per image."""
    OUT.mkdir(parents=True, exist_ok=True)
    # Download metadata rows: name -> (thumb URL, license, author, file page URL).
    meta = {}
    for tsv in ("picks.tsv", "picks2.tsv"):
        for line in (SCRATCH / tsv).read_text(encoding="utf-8").splitlines():
            name, url, lic, author, page = line.split("\t")
            meta[name] = (url, lic, author, page)
    images = []  # Annotation entries in name order.
    sources = []  # SOURCES.md table rows.
    for name, objects in sorted(BOXES.items()):
        raw = (SCRATCH / "final" / f"{name}.jpg").read_bytes()
        image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
        height, width = image.shape[:2]  # Downloaded size in pixels.
        scale = min(1.0, MAX_SIDE / max(height, width))  # Never upscale.
        if scale < 1.0:
            image = cv2.resize(image, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
        out_h, out_w = image.shape[:2]  # Fixture size in pixels.
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            raise RuntimeError(f"cannot encode {name}")
        data = encoded.tobytes()  # Exact fixture bytes.
        (OUT / f"{name}.jpg").write_bytes(data)
        scaled = []
        for label, (x1, y1, x2, y2) in objects:
            # Outward rounding keeps the whole object inside the box; clip to the fixture bounds.
            box = [max(0, math.floor(x1 * scale)), max(0, math.floor(y1 * scale)),
                   min(out_w, math.ceil(x2 * scale)), min(out_h, math.ceil(y2 * scale))]
            scaled.append({"label": label, "box": box})
        images.append({"file": f"tests/fixtures/mode1/web/{name}.jpg", "split": "web", "session": "commons01",
                       "sha256": hashlib.sha256(data).hexdigest(), "objects": scaled})
        url, lic, author, page = meta[name]
        sources.append(f"| `{name}.jpg` | {author} | {lic} | <{page}> | {width}x{height} -> {out_w}x{out_h} |")
        print(name, out_w, out_h, [o["box"] for o in scaled])
    (OUT / "annotations.json").write_text(
        json.dumps({"version": 1, "images": images}, indent=2, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n"
    )
    header = [
        "# Mode 1 web reference photos - sources and licenses",
        "",
        "Openly licensed photos from Wikimedia Commons with no people in them, used only as E0 reference images for",
        "`eval/eval_mode1_detect.py --split web` (LANES 1S of session `A-20261212T1526Z-claude-08d5`). They are not",
        "B-01 dev or test data. Modifications: scaled so the longer side is at most 1280 px and re-encoded as JPEG",
        "quality 90 (metadata dropped). Ground-truth boxes were drawn by hand on the pixels, not by the detector.",
        "Photos with hands or people (two candidates) and one with an ambiguous second device were excluded.",
        "CC BY-SA files remain under CC BY-SA in their modified form.",
        "",
        "| File | Author | License | Source | Size (original -> fixture) |",
        "|---|---|---|---|---|",
    ]
    (OUT / "SOURCES.md").write_text("\n".join(header + sources) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

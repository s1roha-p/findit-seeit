"""Scratch: old (HEAD 4343940) vs new LocalBackend.index_video on two synthetic MJPG clips from desk.png.

still.avi: 10 s at 30 fps of the same scene (tripod / webcam case).
shaky.avi: 10 s at 30 fps, each frame shifted by a random 0..6 px (hand-held case; no reuse expected).
Same Small Fused detector for both; interleaved rounds; separate temporary stores; detections compared.
"""

import importlib.util
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

sys.path[:0] = ["src", "."]
here = Path(__file__).parent
from findsee.config import REPO_ROOT  # noqa: E402
from findsee.mode1 import backend as new_backend  # noqa: E402
from findsee.mode1.detect import Detector  # noqa: E402
from findsee.mode1.memory import MemoryStore  # noqa: E402

spec = importlib.util.spec_from_file_location("backend_old", here / "backend_old.py")
old_backend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old_backend)

scene = cv2.imread(str(REPO_ROOT / "tests" / "fixtures" / "mode1" / "desk.png"))
scene = cv2.resize(scene, (1280, 720), interpolation=cv2.INTER_CUBIC)  # 720p working size.
rng = np.random.default_rng(0)
clips = {}
for name in ("still", "shaky"):
    path = here / f"{name}.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (1280, 720))
    for _ in range(300):
        if name == "still":
            frame = scene
        else:
            dx, dy = rng.integers(0, 7, size=2)
            frame = cv2.warpAffine(scene, np.float32([[1, 0, dx], [0, 1, dy]]), (1280, 720),
                                   borderMode=cv2.BORDER_REPLICATE)
        writer.write(frame)
    writer.release()
    clips[name] = path

detector = Detector(rescue=True, fused=True)  # App default: Small Fused.
results, times = {}, {}
with tempfile.TemporaryDirectory(dir=here) as tmp:
    for round_ in range(3):
        for name, path in clips.items():
            for label, module in (("old", old_backend), ("new", new_backend)):
                store_dir = Path(tmp) / f"{label}-{name}-{round_}"
                import os
                os.environ["FINDSEE_DATA_DIR"] = str(store_dir)
                store = MemoryStore()
                backend = module.LocalBackend(store, detector=detector)
                start = time.perf_counter()
                result = backend.index_video(path, "Den")
                times.setdefault((label, name), []).append(time.perf_counter() - start)
                results[(label, name)] = [(d.label, round(d.score, 6), d.box) for d in result.detections], \
                    result.frames_sampled, result.frames_saved
for name in clips:
    print(json.dumps(dict(clip=name, same_result=results[("old", name)] == results[("new", name)],
                          old=results[("old", name)][1:], new=results[("new", name)][1:],
                          old_s=[round(x, 3) for x in times[("old", name)]],
                          new_s=[round(x, 3) for x in times[("new", name)]],
                          speedup=round(statistics.median(times[("old", name)])
                                        / statistics.median(times[("new", name)]), 2))))
    if results[("old", name)] != results[("new", name)]:
        print(results[("old", name)][0], results[("new", name)][0])

"""Scratch E0 probe (P-3 / A-006): Mode 1 per-capture CPU time and storage on this laptop.

Measures, on one 1280x720 frame made from a web reference photo (no people):
- Detector.detect time, without and with the CLIP re-check (3 warm-up, 20 timed runs each);
- JPEG encode time and size at quality 75 / 85 / 95 (cv2 default is 95), and write+fsync time;
- MemoryStore.record time (SQLite WAL) in a scratch FINDSEE_DATA_DIR.
Prints ASCII JSON. Also derives storage per camera-day at 60 / 300 / 600 s intervals.
"""

import json  # Output.
import os  # FINDSEE_DATA_DIR for the scratch store, fsync.
import statistics  # Median and quantiles.
import time  # perf_counter timing.
from datetime import datetime, timezone  # Snapshot timestamps.
from pathlib import Path  # Paths.

import cv2  # Decode, resize, encode.
import numpy as np  # Byte buffers.

SCRATCH = Path("work/tmp/A-20261212T1526Z-claude-08d5/L/budget_store")  # Scratch data root.
os.environ["FINDSEE_DATA_DIR"] = str(SCRATCH)  # Must be set before MemoryStore() resolves its paths.

from findsee.mode1.detect import ClipVerifier, Detector  # noqa: E402  Real local models.
from findsee.mode1.memory import MemoryStore  # noqa: E402  SQLite index.
from findsee.types import Snapshot  # noqa: E402  Snapshot record.


def timed(fn, runs: int, warmup: int) -> dict:
    """Run ``fn`` ``warmup`` times untimed, then ``runs`` times; return median and p90 in milliseconds."""
    for _ in range(warmup):
        fn()
    samples = []  # Milliseconds per call.
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return {"median_ms": round(statistics.median(samples), 1),
            "p90_ms": round(statistics.quantiles(samples, n=10)[-1], 1), "n": runs}


source = cv2.imdecode(np.fromfile("tests/fixtures/mode1/web/phone_04.jpg", np.uint8), cv2.IMREAD_COLOR)
frame = cv2.resize(source, (1280, 720), interpolation=cv2.INTER_AREA)  # Typical 720p camera frame.
out = {"frame": "web phone_04 resized to 1280x720", "cpu_threads_torch": None}

detector = Detector()  # Default app configuration.
out["detect_default"] = timed(lambda: detector.detect(frame), runs=20, warmup=3)
detector.verifier = ClipVerifier(detector.items)  # Same model plus the optional CLIP re-check.
out["detect_with_clip"] = timed(lambda: detector.detect(frame), runs=20, warmup=3)
detections = detector.detect(frame)  # Real detections for the record() timing.
import torch  # noqa: E402  Thread count actually used by inference.
out["cpu_threads_torch"] = torch.get_num_threads()

SCRATCH.mkdir(parents=True, exist_ok=True)
store = MemoryStore()  # Fresh scratch store.
for quality in (75, 85, 95):
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    data = encoded.tobytes()
    out[f"jpeg_q{quality}"] = {
        "bytes": len(data),
        "encode": timed(lambda q=quality: cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, q]), 20, 2),
        # Storage per camera per day (MiB) at a fixed interval, ignoring the SQLite rows (tens of bytes each).
        "mib_per_day": {f"{s}s": round(len(data) * 86400 / s / 2**20, 1) for s in (60, 300, 600)},
    }

counter = iter(range(10**6))  # Unique microsecond offsets for snapshot file names.


def write_and_record() -> None:
    """Write one JPEG (q=85) with fsync and index it, as a capture would."""
    taken = datetime.now(timezone.utc).replace(microsecond=next(counter) % 10**6)
    path = store.directory / f"{taken:%Y%m%dT%H%M%S%f}Z_0.jpg"
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    with path.open("xb") as fh:
        fh.write(encoded.tobytes())
        fh.flush()
        os.fsync(fh.fileno())
    store.record(Snapshot(path, taken, "desk", "0"), detections)


out["encode_write_fsync_record_q85"] = timed(write_and_record, runs=20, warmup=2)
print(json.dumps(out, indent=2))

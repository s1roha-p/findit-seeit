"""Capture a single local camera frame as an exclusively created snapshot."""

from datetime import datetime, timedelta, timezone

import cv2
import numpy as np

from findsee.config import get_snapshots_dir
from findsee.mode2.pipeline import _validate_image
from findsee.types import Snapshot

# Name-collision handling in _save_frame: each retry moves the capture time by one microsecond (the finest unit
# in the file name). 1000 tries cover 1 ms, far more than a burst of frames saved in one coarse clock tick.
_NAME_STEP = timedelta(microseconds=1)
_MAX_NAME_RETRIES = 1000


def take_snapshot(camera_id: str | int, location: str) -> Snapshot:
    """Read a numbered camera once and save its frame under the runtime snapshot directory."""
    # Accept only local device indices. Camera identifiers also become filename suffixes.
    camera = str(camera_id)
    if not camera.isascii() or not camera.isdecimal() or int(camera) > 2**31 - 1:
        raise ValueError("camera_id must be a non-negative local camera index")
    if not isinstance(location, str) or not location.strip():
        raise ValueError("location must be a non-empty room label")

    # Release the handle on failed reads as well as successful ones.
    device = cv2.VideoCapture(int(camera))
    try:
        if not device.isOpened():
            raise RuntimeError(f"could not open camera {camera}")
        ok, frame = device.read()
        if not ok or frame is None:
            raise RuntimeError(f"could not read camera {camera}")
        taken_at = datetime.now(timezone.utc)
    finally:
        device.release()

    return _save_frame(frame, location, camera, taken_at)


def save_web_frame(frame: np.ndarray, location: str) -> Snapshot:
    """Store only decoded BGR pixels, using submission time for browser-provided photos."""
    if not isinstance(location, str) or not location.strip():
        raise ValueError("location must be a non-empty room label")
    return _save_frame(frame, location, "web", datetime.now(timezone.utc))


def _save_frame(frame: np.ndarray, location: str, camera: str, taken_at: datetime) -> Snapshot:
    """Keep local camera and web submissions in the same exclusive JPEG layout."""
    # Validate the pipeline's uint8 BGR shape before allocating a file on disk.
    _validate_image(frame)
    # Encode before opening the destination. Exclusive creation protects simultaneous captures.
    ok, encoded = cv2.imencode(".jpg", frame)
    if not ok:
        raise RuntimeError("snapshot JPEG encoding failed")
    directory = get_snapshots_dir().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    # Windows clocks can return the same microsecond for frames saved back to back (a video upload stores
    # several best frames in one loop), so an existing name moves this capture 1 us later instead of failing.
    # Exclusive creation still never overwrites; the stored time stays equal to the time in the file name.
    for _ in range(_MAX_NAME_RETRIES):
        path = directory / f"{taken_at:%Y%m%dT%H%M%S%fZ}_{camera}.jpg"
        try:
            stream = path.open("xb")
        except FileExistsError:
            taken_at += _NAME_STEP
            continue
        with stream:
            try:
                stream.write(encoded.tobytes())
                stream.flush()
            except OSError:
                # Windows requires closing the newly created file before unlinking it.
                stream.close()
                path.unlink(missing_ok=True)
                raise
        return Snapshot(path, taken_at, location.strip(), camera)
    raise FileExistsError(f"no free snapshot name after {_MAX_NAME_RETRIES} attempts")


def read_snapshot(snapshot: Snapshot) -> np.ndarray:
    """Decode exactly the saved JPEG in BGR order for both detection and display."""
    encoded = np.frombuffer(snapshot.path.read_bytes(), dtype=np.uint8)
    image = cv2.imdecode(encoded, cv2.IMREAD_COLOR) if encoded.size else None
    if image is None:
        raise ValueError("snapshot is not a decodable image")
    return image

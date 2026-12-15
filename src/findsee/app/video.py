"""Decode a user-selected still from a short local Gradio video upload."""

import math
from pathlib import Path

import cv2
import numpy as np

from findsee.mode1.backend import VIDEO_MAX_SECONDS, VIDEO_MAX_SIDE, _fit_side


def extract_frame(path: str | Path, seconds: float) -> np.ndarray:
    """Return the first BGR frame at or after the requested time, or raise ValueError.

    Sequential decoding avoids inaccurate keyframe seeks. Only one decoded frame is
    needed at a time. The upload remains owned by Gradio and no still is written here.
    """
    if not path or not math.isfinite(seconds) or not 0 <= seconds <= VIDEO_MAX_SECONDS:
        raise ValueError("Select a video and a time within the first minute")

    # Restrict OpenCV to local files. Never treat an input string as a stream or device.
    source = Path(path)
    if not source.is_file():
        raise ValueError("Video upload is unavailable")
    capture = cv2.VideoCapture(str(source))
    try:
        if not capture.isOpened():
            raise ValueError("Cannot open the uploaded video")
        # Mirror Mode 1's frame-index fallback when container timestamps stall.
        fps = capture.get(cv2.CAP_PROP_FPS)
        fps = fps if math.isfinite(fps) and fps > 0 else 30.0
        previous_ms = -1.0
        index = 0
        while True:
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            timestamp = capture.get(cv2.CAP_PROP_POS_MSEC)
            elapsed = timestamp / 1000 if timestamp > 0 and timestamp > previous_ms else index / fps
            previous_ms = max(previous_ms, timestamp)
            if elapsed > VIDEO_MAX_SECONDS:
                break
            if elapsed + 1e-6 >= seconds:
                return _fit_side(frame, VIDEO_MAX_SIDE)
            index += 1
    finally:
        # Release the file handle on successful return, end of stream and decoder errors.
        capture.release()
    raise ValueError("No frame available at the selected time")

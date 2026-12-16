"""Connect the local snapshot index to the Part D text-query and crop paths."""

from collections.abc import Callable  # Injectable retention clock.
from datetime import datetime, timedelta, timezone
import logging  # Rollback problems after a failed video upload.
from pathlib import Path  # Uploaded video file paths.
import re
from threading import Lock
from typing import NamedTuple  # Small immutable result of a video upload.

import cv2  # Video decoding and frame downscaling.
import numpy as np

from findsee.config import DEFAULT_RETENTION_HOURS, ITEM_SYNONYMS, TARGET_ITEMS
from findsee.mode1.capture import read_snapshot, save_web_frame, take_snapshot
from findsee.mode1.detect import Detector
from findsee.mode1.memory import MemoryStore
from findsee.types import Detection, Query, Sighting, Snapshot

_LOGGER = logging.getLogger(__name__)  # Package code logs instead of printing (CLAUDE.md rule 9).

# Prefer longer aliases and avoid matching short English names inside unrelated words.
_ALIASES = sorted(ITEM_SYNONYMS, key=len, reverse=True)

# Short demo videos (LANES 3.4): one sampled frame per second, at most one minute read, frames scaled to the
# same 1280 px working size the evaluation uses so stored JPEGs stay small.
VIDEO_SAMPLE_SECONDS: float = 1.0  # Seconds between sampled frames.
VIDEO_MAX_SECONDS: float = 60.0  # Frames later than this are not read (result marked truncated).
VIDEO_MAX_SIDE: int = 1280  # Longer side of a sampled frame in pixels after downscaling.
# A sampled frame reuses the detections of the last frame the detector actually ran on when every pixel of the
# two quarter-size thumbnails differs by at most this many levels (0..255) in every BGR channel. Static tripod
# or webcam clips then cost one inference instead of one per second. The test is strict on purpose: a hand-held
# clip, a pan, a light change or an object a few pixels across entering the frame exceeds it, and the detector
# runs as before.
VIDEO_REUSE_MAX_DIFF: int = 12
VIDEO_REUSE_SCALE: int = 4  # Thumbnail = working frame downscaled by this factor per side (INTER_AREA).
# Upload-deletion previews: at most this many selected photos are shown, each at most this many px on its
# longer side, so a large selection stays quick to decode and light to send to the browser.
PREVIEW_MAX_COUNT: int = 12
PREVIEW_MAX_SIDE: int = 480
CAMERA_MAX_SIDE = 960  # Longest preview edge in pixels, independent of the upload gallery size.


class VideoIndexResult(NamedTuple):
    """Outcome of ``LocalBackend.index_video``."""

    detections: list[Detection]  # Best detection per label, labels in first-seen order.
    frames_sampled: int  # Frames sampled; each was detected or reused an unchanged predecessor's detections.
    frames_saved: int  # Frames stored as snapshots (each holds at least one winning detection).
    truncated: bool  # True when the video was longer than VIDEO_MAX_SECONDS.


def _fit_side(frame: np.ndarray, max_side: int) -> np.ndarray:
    """Downscale a BGR frame with INTER_AREA so its longer side is at most ``max_side`` (never upscale)."""
    height, width = frame.shape[:2]
    scale = max_side / max(height, width)  # < 1 only for frames larger than the working size.
    if scale >= 1:
        return frame
    size = (max(1, round(width * scale)), max(1, round(height * scale)))  # cv2 wants (width, height).
    return cv2.resize(frame, size, interpolation=cv2.INTER_AREA)


def _camera_overlay(frame: np.ndarray, detections: list[Detection], taken: datetime) -> tuple[np.ndarray, str]:
    """Draw numbered boxes on a separate RGB image and return its plain zh-TW legend."""
    # Convert after shrinking so the RGB copy is bounded and drawing never changes detector input.
    rgb = cv2.cvtColor(_fit_side(frame, CAMERA_MAX_SIDE), cv2.COLOR_BGR2RGB)
    height, width = rgb.shape[:2]  # Actual output dimensions include independent rounding on each axis.
    source_h, source_w = frame.shape[:2]  # Detector coordinates are in the original BGR pixel grid.
    lines = [taken.astimezone().strftime("%Y/%m/%d %H:%M:%S")]  # Local time without source metadata.
    if not detections:
        lines.append("\u76ee\u524d\u6c92\u6709\u5075\u6e2c\u5230\u7269\u54c1\u3002")  # No items yet.

    # Yellow with a black outline stays legible over both dark and light household objects.
    yellow, black = (255, 235, 0), (0, 0, 0)  # RGB drawing colours.
    badges = []  # Draw numbers last so crossing box outlines cannot cut through a digit.
    for number, detection in enumerate(detections, start=1):
        # Convert half-open detector bounds to inclusive OpenCV corners, rounding outwards.
        left, top, right, bottom = detection.box
        x = left * width // source_w
        y = top * height // source_h
        end = ((right * width - 1) // source_w, (bottom * height - 1) // source_h)
        cv2.rectangle(rgb, (x, y), end, black, 6)
        cv2.rectangle(rgb, (x, y), end, yellow, 3)
        # Never echo personal labels or arbitrary detector strings into the legend.
        label = ITEM_SYNONYMS.get(detection.label, "\u7269\u54c1")
        lines.append(f"{number}. {label}  {detection.score:.0%}")
        badges.append((str(number), x, y))

    # Numeric glyphs need no platform-specific font. Prefer space above each box, then inside.
    font = cv2.FONT_HERSHEY_SIMPLEX
    occupied = np.zeros((height, width), dtype=np.uint8)  # Bounded mask of previously drawn badges.
    for digits, x, y in badges:
        (tw, th), _ = cv2.getTextSize(digits, font, 0.8, 2)  # Pixel extent above the baseline.
        bx = max(0, min(x, width - tw - 10))  # Move right-edge badges back onto the image.
        by = y - th - 10 if y >= th + 10 else max(0, min(y, height - th - 10))
        # Slide along the top edge when nearby targets share a corner. Try right, then left.
        step = tw + 10  # Badge width includes padding on both sides of the number.
        for candidate in (*range(bx, width - step + 1, step), *range(bx - step, -1, -step)):
            area = occupied[by:by + th + 10, candidate:candidate + step]
            if not area.any():
                area[:] = 1  # Reserve the badge before drawing the next number.
                bx = candidate
                break
        cv2.rectangle(rgb, (bx, by), (bx + tw + 9, by + th + 9), black, cv2.FILLED)
        cv2.putText(rgb, digits, (bx + 5, by + th + 4), font, 0.8, yellow, 2, cv2.LINE_AA)
    return rgb, "\n".join(lines)


def _thumbnail(frame: np.ndarray) -> np.ndarray:
    """Return a BGR uint8 thumbnail (H / VIDEO_REUSE_SCALE, W / VIDEO_REUSE_SCALE, 3) for the unchanged-frame test.

    Area averaging suppresses codec noise while an object a few pixels across still changes its thumbnail pixel.
    Colour is kept: a grey conversion would hide an object that differs from its background only in hue.
    """
    height, width = frame.shape[:2]
    size = (max(1, width // VIDEO_REUSE_SCALE), max(1, height // VIDEO_REUSE_SCALE))  # cv2 wants (w, h).
    return cv2.resize(frame, size, interpolation=cv2.INTER_AREA)


def _unchanged(a: np.ndarray, b: np.ndarray) -> bool:
    """True when two thumbnails have the same shape and no channel of any pixel differs by > VIDEO_REUSE_MAX_DIFF."""
    return a.shape == b.shape and int(cv2.absdiff(a, b).max()) <= VIDEO_REUSE_MAX_DIFF


class LocalBackend:
    """Find items from recorded detections only, using local room and time metadata."""

    is_stub = False
    supports_audio = False  # Part B transcription is independent of the camera pipeline.

    def __init__(self, store: MemoryStore, *, detector: Detector | None = None, detector_device: str = "cpu",
                 clock: Callable[[], datetime] | None = None) -> None:
        """Use a persistent index and clear expired captures on startup.

        Args:
            store: the SQLite/JPEG snapshot index.
            detector: shared detector; ``None`` loads one lazily on the first submission.
            detector_device: device for that lazy load. Library callers and evaluations retain CPU by default.
            clock: returns the timezone-aware "now" used for retention; ``None`` is the real UTC clock.
                Evaluations pass a fixed time so results do not depend on CPU speed.
        """
        self.store = store
        self._clock = clock or (lambda: datetime.now(timezone.utc))  # Retention reference time.
        # Browser submissions and timer captures share one model and its mutable predictor.
        self._detector = detector
        self._detector_device = detector_device  # Never move a detector supplied by the caller.
        self._inference_lock = Lock()
        self.camera_status = ""  # Non-empty only for the opt-in fixed-camera timer.
        self.camera_revision = 0  # One writer, the CLI camera loop, advances this after each commit.
        # Keep only one committed preview. Serialize expiry and replacement separately from slow inference.
        self._preview_lock = Lock()
        self._preview: tuple[datetime, tuple[np.ndarray, str]] | None = None
        self.prune_expired()

    @property
    def camera_preview(self) -> tuple[np.ndarray, str] | None:
        """Return the latest retained RGB preview and legend, or clear them at expiry."""
        with self._preview_lock:
            if self._preview is None:
                return None
            taken, preview = self._preview  # Timestamp belongs to the snapshot, not the last UI poll.
            if self._clock() >= taken + timedelta(hours=DEFAULT_RETENTION_HOURS):
                self._preview = None
                return None
            return preview

    def _get_detector(self) -> Detector:
        """Load once under the caller's inference lock for still images, video and live preview."""
        if self._detector is None:
            self._detector = Detector(device=self._detector_device)
        return self._detector

    def preview_frame(self, frame_bgr: np.ndarray) -> tuple[np.ndarray, str]:
        """Detect on one transient H x W x 3 uint8 browser frame without indexing or caching it."""
        # Reject non-colour and non-byte inputs before loading a model or drawing into an invalid format.
        if (not isinstance(frame_bgr, np.ndarray) or frame_bgr.dtype != np.uint8
                or frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3 or not frame_bgr.size):
            raise ValueError("Expected a nonempty uint8 BGR frame")
        taken = self._clock()  # Timestamp the request before any wait for the shared detector.
        with self._inference_lock:
            detections = self._get_detector().detect(frame_bgr)  # Share the first-use policy with photos.
        return _camera_overlay(frame_bgr, detections, taken)

    def prune_expired(self) -> int:
        """Enforce the configured retention window at startup, capture, and lookup."""
        cutoff = self._clock() - timedelta(hours=DEFAULT_RETENTION_HOURS)
        return self.store.prune(cutoff)

    def capture_once(self, detector: Detector, camera_id: int, location: str) -> int:
        """Index one camera frame and return the number of qualifying detections."""
        try:
            self.prune_expired()
            snapshot = take_snapshot(camera_id, location)
            count = len(self._index(snapshot, detector, publish_preview=True))
        except Exception:
            # A failed tick must not leave an earlier image looking current. Preserve the original error.
            with self._preview_lock:
                self._preview = None
            raise
        # A repeated count can still mean that a different item or location was seen.
        self.camera_revision += 1
        return count

    def index_photo(self, frame: np.ndarray, location: str, *, detailed: bool = False) -> list[Detection]:
        """Index an explicitly submitted photo, leaving browsing independent of model loading."""
        self.prune_expired()
        return self._index(save_web_frame(frame, location), detailed=detailed)

    def index_video(self, path: str | Path, location: str) -> VideoIndexResult:
        """Index a short uploaded video by keeping, per item, only the frame where it scored highest.

        Frames are sampled about once per ``VIDEO_SAMPLE_SECONDS`` up to ``VIDEO_MAX_SECONDS`` and
        downscaled to ``VIDEO_MAX_SIDE``. Each frame holding at least one per-label winner is saved once
        (like a photo submission) with only its winning detections. The video file itself is never kept.
        A sample that is unchanged from the last detected one (``VIDEO_REUSE_MAX_DIFF``) reuses its detections
        instead of running the model again; only frames at sampled times are converted to BGR pixels.

        Args:
            path: local video file path (for example Gradio's temporary upload).
            location: non-empty room label recorded with every saved frame.

        Returns:
            ``VideoIndexResult`` with the winning detections, sampled and saved frame counts, and whether
            reading stopped at the time limit.

        Raises:
            ValueError: blank location, or a file OpenCV cannot open or decode.
        """
        if not isinstance(location, str) or not location.strip():
            raise ValueError("location must be a non-empty room label")
        self.prune_expired()
        frames: list[np.ndarray] = []  # Sampled, downscaled BGR frames, in time order.
        detected: list[list[Detection]] = []  # Detections per sampled frame (same index as frames).
        truncated = False  # True when the video is longer than VIDEO_MAX_SECONDS.
        capture = cv2.VideoCapture(str(path))
        try:
            if not capture.isOpened():
                raise ValueError("could not open the video file")
            fps = capture.get(cv2.CAP_PROP_FPS)  # Frames per second; may be 0 for some containers.
            fps = fps if fps > 0 else 30.0  # Assume 30 fps when the container does not say.
            index = -1  # Index of the frame just read.
            last_ms = -1.0  # Previous frame time, to detect unusable container timestamps.
            next_sample = 0.0  # Next sample time in seconds.
            decoded_any = False  # Distinguishes an unreadable file from an empty result.
            while True:
                # grab() advances (and decodes) without the BGR conversion; only sampled frames are retrieved.
                if not capture.grab():
                    break
                index += 1
                ms = capture.get(cv2.CAP_PROP_POS_MSEC)  # Container time after this read, in ms.
                # Prefer container timestamps; fall back to the frame index when they are missing or stall.
                seconds = ms / 1000 if ms > 0 and ms > last_ms else index / fps
                last_ms = max(last_ms, ms)
                if seconds > VIDEO_MAX_SECONDS:
                    truncated = True
                    break
                if seconds + 1e-6 < next_sample:
                    continue
                ok, frame = capture.retrieve()  # BGR pixels of the grabbed frame, only for sampled times.
                if not ok or frame is None:
                    break
                decoded_any = True  # The first frame is always sampled, so this matches the old read() test.
                # Advance past this frame's time by whole intervals; at least one interval even when the
                # tolerance admitted a frame just before next_sample (Codex review C-A3 #8).
                steps = max(1, 1 + int((seconds - next_sample) // VIDEO_SAMPLE_SECONDS))
                next_sample += VIDEO_SAMPLE_SECONDS * steps
                frames.append(_fit_side(frame, VIDEO_MAX_SIDE))
            if not decoded_any:
                raise ValueError("the video has no decodable frames")
        finally:
            capture.release()

        # Detect on every sampled frame with the shared model, reusing the result for an unchanged frame.
        reference: np.ndarray | None = None  # Thumbnail of the last frame the detector actually ran on.
        with self._inference_lock:
            detector = self._get_detector()  # All frames in the clip use the same resolved device.
            for frame in frames:
                thumb = _thumbnail(frame)
                if reference is not None and _unchanged(reference, thumb):
                    # Same scene: equal scores, so the earlier frame stays the winner (strict ">" below) and
                    # no extra snapshot is saved. Compared with the last *detected* frame so slow drift adds up.
                    detected.append(list(detected[-1]))
                    continue
                detected.append(detector.detect(frame))
                reference = thumb

        # Per label, the highest score wins; strict ">" keeps the earlier frame on ties.
        winners: dict[str, tuple[int, Detection]] = {}  # label -> (frame index, detection)
        for frame_index, detections in enumerate(detected):
            for item in detections:
                best = winners.get(item.label)
                if best is None or item.score > best[1].score:
                    winners[item.label] = (frame_index, item)
        by_frame: dict[int, list[Detection]] = {}  # frame index -> its winning detections
        for frame_index, item in winners.values():
            by_frame.setdefault(frame_index, []).append(item)

        saved: list[Snapshot] = []  # Snapshots created by this call, for cleanup on failure.
        try:
            # Write every winning frame first, then make them visible together in one transaction, so a
            # failure part-way never leaves some frames of this upload searchable (Codex advisor A-017).
            for frame_index in sorted(by_frame):
                saved.append(save_web_frame(frames[frame_index], location))
            self.store.record_many(
                (snapshot, by_frame[frame_index]) for snapshot, frame_index in zip(saved, sorted(by_frame), strict=True)
            )
        except Exception:
            # Nothing of this upload was recorded, so only its files need removing. A file that cannot be
            # removed (e.g. locked) has no row: last_seen never sees it and the expired-orphan sweep deletes
            # it later. Logged, never masking the original error (Codex review C-A3 #4).
            for snapshot in saved:
                try:
                    snapshot.path.unlink(missing_ok=True)
                except OSError:
                    _LOGGER.warning("Could not remove %s after a failed video upload", snapshot.path.name)
            raise
        return VideoIndexResult(
            [item for _, item in winners.values()], len(frames), len(saved), truncated,
        )

    def _index(self, snapshot: Snapshot, detector: Detector | None = None, *, detailed: bool = False,
               publish_preview: bool = False) -> list[Detection]:
        """Use the saved pixels for inference and clean up failed captures before propagating errors."""
        try:
            frame = read_snapshot(snapshot)
            with self._inference_lock:
                if detector is None:
                    detector = self._get_detector()  # A supplied camera detector still takes precedence.
                # Detailed inference applies only to this explicit photo submission.
                detections = detector.detect(frame, detailed=True) if detailed else detector.detect(frame)
            # Index empty frames as well so normal retention covers every capture.
            self.store.record(snapshot, detections)
        except Exception:
            # Discard this newly created JPEG if inference or persistence fails.
            snapshot.path.unlink(missing_ok=True)
            raise
        # Only explicit camera captures publish. Keep rendering outside the JPEG rollback region.
        if publish_preview:
            try:
                preview = _camera_overlay(frame, detections, snapshot.taken_at)
            except Exception:
                # The index is already committed. Suppress exception details that might contain private data.
                _LOGGER.warning("Camera preview rendering failed after capture")
                preview = None
            with self._preview_lock:
                self._preview = (snapshot.taken_at, preview) if preview is not None else None
        return detections

    def recent_sightings(self) -> list[list[str]]:
        """Show one row per available item in time order without reading the JPEGs."""
        self.prune_expired()
        sightings = [self.store.last_seen(item) for item in TARGET_ITEMS]
        available = [sighting for sighting in sightings if sighting is not None]
        available.sort(key=lambda sighting: sighting.snapshot.taken_at, reverse=True)
        rows = []
        for sighting in available:
            snapshot = sighting.snapshot
            rows.append([
                sighting.detection.label,
                snapshot.location,
                snapshot.taken_at.astimezone().strftime("%m/%d %H:%M:%S"),
                # Source column: browser photo/video uploads ("web") vs a local camera capture.
                "\u7167\u7247\u4e0a\u50b3" if snapshot.camera_id == "web" else "\u651d\u5f71\u6a5f",
                f"{sighting.detection.score:.0%}",
            ])
        return rows

    def uploaded_captures(self) -> list[tuple[str, str]]:
        """List the manually added captures as ``(label, value)`` choices for the delete selector.

        Expired captures are pruned first, as for every other lookup. Each label reads like
        ``12/15 14:03 <room>\uff1a<item>\u3001<item>`` in local time (or ``\u672a\u5075\u6e2c\u5230\u7269\u54c1``,
        "no item detected", for an empty capture); the value is the snapshot file name that
        ``delete_uploads`` accepts. No JPEG is read.

        Returns:
            Choices newest first; an empty list when no upload is retained.
        """
        self.prune_expired()
        choices = []  # (visible label, snapshot name) pairs for a gr.Dropdown.
        for upload in self.store.uploads():
            # Minute precision is enough to tell uploads apart in the list; seconds stay in the recent table.
            stamp = upload.taken.astimezone().strftime("%m/%d %H:%M")
            # Items joined with the ideographic comma, or "no item detected" for an empty capture.
            items = "\u3001".join(upload.labels) if upload.labels else "\u672a\u5075\u6e2c\u5230\u7269\u54c1"
            # Full-width colon between the room and its items, as in the other zh-TW status lines.
            choices.append((f"{stamp} {upload.location}\uff1a{items}", upload.name))
        return choices

    def upload_previews(self, names: list[str] | None) -> list[tuple[np.ndarray, str]]:
        """Small RGB previews of the selected uploads, so the user sees what will be deleted (user request).

        Only names that ``uploaded_captures`` still lists are shown (retained, manual, not being deleted);
        unknown, expired, fixed-camera or unreadable captures are skipped. At most ``PREVIEW_MAX_COUNT``
        previews, each downscaled so its longer side is at most ``PREVIEW_MAX_SIDE`` px (uint8 RGB, H x W x 3).

        Args:
            names: snapshot file names from the selector (its values), in selection order.

        Returns:
            ``(rgb_image, caption)`` pairs for a ``gr.Gallery``; the caption is the selector's own label.
        """
        captions = {value: label for label, value in self.uploaded_captures()}  # name -> list label (prunes first)
        previews: list[tuple[np.ndarray, str]] = []  # (H x W x 3 uint8 RGB thumbnail, caption) in selection order
        for name in list(dict.fromkeys(names or []))[:PREVIEW_MAX_COUNT]:
            if name not in captions:
                continue  # Gone, never an upload, or a tampered value: nothing to show.
            try:
                encoded = np.frombuffer(self.store.snapshot_path(name).read_bytes(), dtype=np.uint8)
            except (OSError, ValueError):
                continue  # File removed meanwhile, or an invalid name: skip this preview only.
            bgr = cv2.imdecode(encoded, cv2.IMREAD_COLOR) if encoded.size else None  # None for a broken file
            if bgr is None:
                continue
            previews.append((cv2.cvtColor(_fit_side(bgr, PREVIEW_MAX_SIDE), cv2.COLOR_BGR2RGB), captions[name]))
        return previews

    def delete_uploads(self, names: list[str] | None = None) -> int:
        """Delete the named manual captures, or every retained one when ``names`` is ``None``.

        Fixed-camera captures and unknown names are ignored by ``MemoryStore.delete``; deleted captures
        disappear from the recent table and from every lookup at once.

        Args:
            names: snapshot file names from ``uploaded_captures``; ``None`` deletes all uploads.

        Returns:
            Number of captures this call deleted from every lookup (a locked file is counted: it is hidden at
            once and its file and row are removed by the next prune).

        Raises:
            ValueError: a name that is not a plain snapshot file name.
        """
        self.prune_expired()
        if names is None:
            # "Delete all": every retained manual capture, read at the moment of the click.
            names = [upload.name for upload in self.store.uploads()]
        return self.store.delete(names)

    def known_demo_items(self) -> tuple[str, ...]:
        """Offer quick queries for all seven configured household targets."""
        return TARGET_ITEMS

    def parse_query(self, text: str) -> Query:
        """Translate a typed English or Traditional Chinese alias to a canonical label."""
        lowered = text.lower()
        for alias in _ALIASES:
            pattern = re.escape(alias)
            if alias.isascii():
                pattern = r"(?<![a-z])" + pattern + r"(?![a-z])"
            if re.search(pattern, lowered):
                return Query(ITEM_SYNONYMS[alias], text)
        return Query(None, text)

    def last_seen(self, item: str) -> tuple[Sighting, np.ndarray] | None:
        """Return a retained sighting with its original pixels for boxing and handoff."""
        self.prune_expired()
        sighting = self.store.last_seen(item)
        if sighting is None:
            return None
        try:
            return sighting, read_snapshot(sighting.snapshot)
        except FileNotFoundError:
            # Another process can finish pruning between the query and the JPEG read.
            return None

    def browse(self, current: Sighting, step: int) -> tuple[Sighting, np.ndarray, int, int]:
        """Move by one capture, anchoring navigation to the displayed snapshot, not a stale offset."""
        self.prune_expired()
        history = self.store.history(current.detection.label)
        names = [entry.snapshot.path for entry in history]
        if current.snapshot.path not in names:
            raise LookupError("The selected snapshot is no longer in recent history")
        index = names.index(current.snapshot.path) + step
        if not 0 <= index < len(history):
            raise IndexError("End of history")
        selected = history[index]
        return selected, read_snapshot(selected.snapshot), index + 1, len(history)

    def describe_location(self, sighting: Sighting) -> str:
        """Report the recorded capture time and room without inferring a current position."""
        snapshot = sighting.snapshot
        local_time = snapshot.taken_at.astimezone().strftime("%m/%d %H:%M")
        # Avoid presenting an uncertain prediction as a confirmed location.
        if sighting.detection.score < 0.5:
            # Plain zh-TW: "confidence" instead of "score", and point to the drawn box (Gemini zh-TW review 5.2).
            return (f"{local_time} \u5728\u300c{snapshot.location}\u300d\u53ef\u80fd\u6709\u300c{sighting.detection.label}\u300d"
                    f"\uff08\u628a\u63e1\u5ea6 {sighting.detection.score:.0%}\uff09\uff0c\u8acb\u78ba\u8a8d\u6846\u8d77\u4f86\u7684\u4f4d\u7f6e\u3002")
        if snapshot.camera_id == "web":
            # An uploaded photo may be older than its submission time.
            return (
                f"{local_time} \u4e0a\u50b3\u7684\u300c{snapshot.location}\u300d"
                f"\u7167\u7247\u4e2d\u6709\u300c{sighting.detection.label}\u300d\u3002"
            )
        return (
            f"{local_time} \u5728\u300c{snapshot.location}\u300d"
            f"\u770b\u5230\u300c{sighting.detection.label}\u300d\u3002"
        )

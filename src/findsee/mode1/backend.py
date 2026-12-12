"""Connect the local snapshot index to the Part D text-query and crop paths."""

from datetime import datetime, timedelta, timezone
import re
from threading import Lock

import numpy as np

from findsee.config import DEFAULT_RETENTION_HOURS, ITEM_SYNONYMS, TARGET_ITEMS
from findsee.mode1.capture import read_snapshot, save_web_frame, take_snapshot
from findsee.mode1.detect import Detector
from findsee.mode1.memory import MemoryStore
from findsee.types import Detection, Query, Sighting, Snapshot

# Prefer longer aliases and avoid matching short English names inside unrelated words.
_ALIASES = sorted(ITEM_SYNONYMS, key=len, reverse=True)


class LocalBackend:
    """Find items from recorded detections only, using local room and time metadata."""

    is_stub = False
    supports_audio = False  # Part B transcription is independent of the camera pipeline.

    def __init__(self, store: MemoryStore, *, detector: Detector | None = None) -> None:
        """Use a persistent index and clear expired captures on startup."""
        self.store = store
        # Browser submissions and timer captures share one model and its mutable predictor.
        self._detector = detector
        self._inference_lock = Lock()
        self.camera_status = ""  # Non-empty only for the opt-in fixed-camera timer.
        self.camera_revision = 0  # One writer, the CLI camera loop, advances this after each commit.
        self.prune_expired()

    def prune_expired(self) -> int:
        """Enforce the configured retention window at startup, capture, and lookup."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=DEFAULT_RETENTION_HOURS)
        return self.store.prune(cutoff)

    def capture_once(self, detector: Detector, camera_id: int, location: str) -> int:
        """Index one camera frame and return the number of qualifying detections."""
        self.prune_expired()
        snapshot = take_snapshot(camera_id, location)
        count = len(self._index(snapshot, detector))
        # A repeated count can still mean that a different item or location was seen.
        self.camera_revision += 1
        return count

    def index_photo(self, frame: np.ndarray, location: str) -> list[Detection]:
        """Index an explicitly submitted photo, leaving browsing independent of model loading."""
        self.prune_expired()
        return self._index(save_web_frame(frame, location))

    def _index(self, snapshot: Snapshot, detector: Detector | None = None) -> list[Detection]:
        """Use the saved pixels for inference and clean up failed captures before propagating errors."""
        try:
            frame = read_snapshot(snapshot)
            with self._inference_lock:
                if detector is None:
                    if self._detector is None:
                        self._detector = Detector()
                    detector = self._detector
                detections = detector.detect(frame)
            # Index empty frames as well so normal retention covers every capture.
            self.store.record(snapshot, detections)
        except Exception:
            # Discard this newly created JPEG if inference or persistence fails.
            snapshot.path.unlink(missing_ok=True)
            raise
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
                "\u7167\u7247\u767b\u9304" if snapshot.camera_id == "web" else "\u651d\u5f71\u6a5f",
                f"{sighting.detection.score:.0%}",
            ])
        return rows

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

    def describe_location(self, sighting: Sighting) -> str:
        """Report the recorded capture time and room without inferring a current position."""
        snapshot = sighting.snapshot
        local_time = snapshot.taken_at.astimezone().strftime("%m/%d %H:%M")
        if snapshot.camera_id == "web":
            # An uploaded photo may be older than its submission time.
            return (
                f"{local_time} \u767b\u9304\u7684\u300c{snapshot.location}\u300d"
                f"\u7167\u7247\u4e2d\u6709\u300c{sighting.detection.label}\u300d\u3002"
            )
        return (
            f"{local_time} \u6700\u5f8c\u5728\u300c{snapshot.location}\u300d"
            f"\u770b\u5230\u300c{sighting.detection.label}\u300d\u3002"
        )

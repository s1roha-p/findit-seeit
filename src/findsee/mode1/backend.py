"""Connect the local snapshot index to the Part D text-query and crop paths."""

from datetime import datetime, timedelta, timezone
import re

import numpy as np

from findsee.config import DEFAULT_RETENTION_HOURS, ITEM_SYNONYMS, TARGET_ITEMS
from findsee.mode1.capture import read_snapshot, take_snapshot
from findsee.mode1.detect import Detector
from findsee.mode1.memory import MemoryStore
from findsee.types import Query, Sighting

# Prefer longer aliases and avoid matching short English names inside unrelated words.
_ALIASES = sorted(ITEM_SYNONYMS, key=len, reverse=True)


class LocalBackend:
    """Find items from recorded detections only, using local room and time metadata."""

    is_stub = False
    supports_audio = False  # Part B transcription is independent of the camera pipeline.

    def __init__(self, store: MemoryStore) -> None:
        """Use a persistent index and clear expired captures on startup."""
        self.store = store
        self.prune_expired()

    def prune_expired(self) -> int:
        """Enforce the configured retention window at startup, capture, and lookup."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=DEFAULT_RETENTION_HOURS)
        return self.store.prune(cutoff)

    def capture_once(self, detector: Detector, camera_id: int, location: str) -> int:
        """Index one camera frame and return the number of qualifying detections."""
        self.prune_expired()
        snapshot = take_snapshot(camera_id, location)
        try:
            # Index empty frames as well so normal retention covers every capture.
            detections = detector.detect(read_snapshot(snapshot))
            self.store.record(snapshot, detections)
        except Exception:
            # Discard this newly created JPEG if inference or persistence fails.
            snapshot.path.unlink(missing_ok=True)
            raise
        return len(detections)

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
        return (
            f"{local_time} \u6700\u5f8c\u5728\u300c{snapshot.location}\u300d"
            f"\u770b\u5230\u300c{sighting.detection.label}\u300d\u3002"
        )

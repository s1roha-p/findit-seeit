"""SQLite last-seen index for local Mode 1 JPEG snapshots."""

from collections.abc import Iterable
from contextlib import closing
from datetime import datetime, timezone
import logging  # Warnings for snapshot files that could not be deleted yet.
from pathlib import Path
import re  # Match this store's own snapshot file names in the orphan sweep.
import sqlite3

from findsee.config import get_snapshots_dir
from findsee.types import Detection, Sighting, Snapshot

# Package code logs instead of printing (CLAUDE.md rule 9); used for deletions retried on the next prune.
_LOG = logging.getLogger(__name__)
# Snapshot file names written by capture._save_frame: UTC "%Y%m%dT%H%M%S%f" + "Z_" + camera index or "web".
# Group 1 is the 20-character timestamp (8 date digits, "T", 12 time digits including microseconds).
_SNAPSHOT_NAME = re.compile(r"([0-9]{8}T[0-9]{12})Z_(?:[0-9]+|web)\.jpg")


def _utc_key(value: datetime) -> str:
    """Use one sortable UTC representation even for mixed source time zones."""
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("expected a timezone-aware timestamp")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


class MemoryStore:
    """Persist one row per snapshot and one per detection, including empty captures."""

    def __init__(self) -> None:
        """Initialize a runtime-only database shared by camera and UI processes."""
        self.directory = get_snapshots_dir().resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.database = self.directory.parent / "mode1.sqlite3"
        with closing(self._connect()) as db:
            # WAL lets the UI query the previous capture while a new one is recorded.
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    name TEXT PRIMARY KEY, taken TEXT NOT NULL, location TEXT NOT NULL,
                    camera TEXT NOT NULL, pending_delete INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS detections (
                    name TEXT REFERENCES snapshots(name) ON DELETE CASCADE,
                    label TEXT NOT NULL, score REAL NOT NULL,
                    x1 INTEGER, y1 INTEGER, x2 INTEGER, y2 INTEGER
                );
                CREATE INDEX IF NOT EXISTS by_label ON detections(label, name);
                CREATE INDEX IF NOT EXISTS by_time ON snapshots(taken);
            """)

    def _connect(self) -> sqlite3.Connection:
        """Open a short-lived thread-local connection with cascade deletion enabled."""
        db = sqlite3.connect(self.database)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _path(self, name: str) -> Path:
        """Limit read and prune operations to plain JPEG files in this store."""
        path = self.directory / name
        if path.name != name or path.suffix.lower() != ".jpg" or path.is_symlink():
            raise ValueError("expected a local snapshot JPEG filename")
        return path

    def record(self, snapshot: Snapshot, detections: Iterable[Detection]) -> None:
        """Atomically replace detections on a retry for the same immutable capture."""
        self.record_many([(snapshot, detections)])

    def record_many(self, captures: Iterable[tuple[Snapshot, Iterable[Detection]]]) -> None:
        """Record several captures in one transaction: either every one becomes visible or none does.

        Used by ``LocalBackend.index_video``, whose winning frames belong to one upload: recording them
        one by one let a later failure leave the earlier frames searchable when their JPEG could not be
        removed (e.g. locked on Windows), so a failed upload could replace a valid older sighting (Codex
        advisor A-017). Each capture follows ``record``'s rules (file must exist, same identity on a
        retry, detections replaced).

        Args:
            captures: ``(snapshot, detections)`` pairs; snapshots must be files in this store's directory.

        Raises:
            ValueError: a snapshot outside the store directory, a naive timestamp, or a changed identity
                or pending deletion for an existing row. Nothing is written.
            FileNotFoundError: a snapshot file is missing at commit time. Nothing is written.
        """
        prepared = []  # (path, name, metadata, detection rows) per capture, validated before the lock.
        for snapshot, detections in captures:
            name = snapshot.path.name  # Primary key: the immutable snapshot file name.
            path = self._path(name)
            if snapshot.path.absolute() != path:
                raise ValueError("snapshot must belong to the runtime snapshot directory")
            # (UTC ISO time, room label, camera id) as stored in the snapshots table.
            metadata = (_utc_key(snapshot.taken_at), snapshot.location, snapshot.camera_id)
            # Materialize model output before taking the write lock.
            rows = [(name, item.label, item.score, *item.box) for item in detections]
            prepared.append((path, name, metadata, rows))
        # One BEGIN IMMEDIATE ... COMMIT; any exception inside rolls every capture back.
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for path, name, metadata, rows in prepared:
                if not path.is_file():
                    raise FileNotFoundError(path)
                prior = db.execute(
                    "SELECT taken, location, camera, pending_delete FROM snapshots WHERE name=?", (name,)
                ).fetchone()
                if prior is not None and prior != (*metadata, 0):
                    raise ValueError("snapshot identity changed or deletion is pending")
                db.execute(
                    "INSERT OR IGNORE INTO snapshots(name, taken, location, camera) VALUES (?, ?, ?, ?)",
                    (name, *metadata),
                )
                db.execute("DELETE FROM detections WHERE name=?", (name,))
                db.executemany("INSERT INTO detections VALUES (?, ?, ?, ?, ?, ?, ?)", rows)

    def last_seen(self, item: str) -> Sighting | None:
        """Return the newest available sighting, breaking same-frame ties by confidence."""
        return next(iter(self.history(item, limit=1)), None)

    def history(self, item: str, *, limit: int = 5) -> list[Sighting]:
        """Return up to five distinct recent frames by default, newest first.

        Apply the limit after checking files so stale rows and duplicate boxes
        cannot hide a usable older frame. No image pixels are loaded here.
        """
        if limit < 1:
            raise ValueError("history limit must be positive")
        sightings: list[Sighting] = []
        seen: set[str] = set()
        with closing(self._connect()) as db:
            results = db.execute("""
                SELECT name, taken, location, camera, score, x1, y1, x2, y2
                FROM snapshots JOIN detections USING(name)
                WHERE label=? AND pending_delete=0
                ORDER BY taken DESC, score DESC, name DESC, detections.rowid
            """, (item,))
            for name, taken, location, camera, score, x1, y1, x2, y2 in results:
                # The first box per snapshot is the highest-scoring box for this label.
                if name in seen:
                    continue
                seen.add(name)
                # A manually removed capture should not hide older available sightings.
                path = self._path(name)
                if path.is_file():
                    snapshot = Snapshot(path, datetime.fromisoformat(taken), location, camera)
                    sightings.append(Sighting(snapshot, Detection(item, score, (x1, y1, x2, y2))))
                    if len(sightings) == limit:
                        break
        return sightings

    def recent_frames(self, item: str, limit: int = 20) -> list[tuple[Snapshot, list[Detection]]]:
        """Return recent retained frames and every box for one label, including empty frames.

        Personal search can match distinctive reference details even in a scene the
        category detector missed. Keep JPEG decoding outside the database lock.
        """
        if limit < 1:
            raise ValueError("frame limit must be positive")
        frames = []
        with closing(self._connect()) as db:
            # Limit frames before fetching boxes so multiple objects share one slot.
            rows = db.execute("""
                SELECT name, taken, location, camera FROM snapshots
                WHERE pending_delete=0 ORDER BY taken DESC, name DESC LIMIT ?
            """, (limit,))
            for name, taken, location, camera in rows:
                path = self._path(name)
                if not path.is_file():
                    continue
                snapshot = Snapshot(path, datetime.fromisoformat(taken), location, camera)
                boxes = db.execute("""
                    SELECT score, x1, y1, x2, y2 FROM detections
                    WHERE name=? AND label=? ORDER BY score DESC
                """, (name, item))
                frames.append((snapshot, [Detection(item, score, (x1, y1, x2, y2))
                                          for score, x1, y1, x2, y2 in boxes]))
        return frames

    def prune(self, older_than: datetime) -> int:
        """Hide expired captures first, then remove JPEGs with retryable deletion markers.

        Also removes expired orphan JPEGs: a crash between ``capture._save_frame`` (file written) and
        ``record`` (row inserted) leaves a snapshot-named file without a row, which the row-driven pass
        would otherwise keep forever, past the retention window.

        Args:
            older_than: timezone-aware cutoff; captures taken strictly before it are removed.

        Returns:
            Number of rows deleted plus orphan files deleted. A file that cannot be deleted (e.g. locked on
            Windows) is logged, left for the next prune and not counted; it never makes lookups fail.
        """
        cutoff = _utc_key(older_than)
        with closing(self._connect()) as db:
            with db:
                db.execute("UPDATE snapshots SET pending_delete=1 WHERE taken < ?", (cutoff,))
            # A crash or a locked file leaves a durable marker for the next prune.
            removed = 0
            with db:
                db.execute("BEGIN IMMEDIATE")
                pending = db.execute("SELECT name FROM snapshots WHERE pending_delete=1").fetchall()
                for (name,) in pending:
                    try:
                        self._path(name).unlink(missing_ok=True)
                    except OSError:
                        # Keep the hidden row as the retry marker; lookups and other deletions continue.
                        _LOG.warning("Could not delete expired snapshot %s; retrying on next prune", name)
                        continue
                    removed += db.execute("DELETE FROM snapshots WHERE name=?", (name,)).rowcount
            # Names of every snapshot that still has a row; anything else snapshot-named is an orphan.
            known = {name for (name,) in db.execute("SELECT name FROM snapshots")}
        return removed + self._sweep_orphans(older_than, known)

    def _sweep_orphans(self, older_than: datetime, known: set[str]) -> int:
        """Delete expired snapshot-named JPEGs that have no database row; return how many were deleted."""
        removed = 0
        for path in self.directory.iterdir():
            match = _SNAPSHOT_NAME.fullmatch(path.name)
            # Only this store's own naming pattern is eligible; unknown files are never touched.
            if match is None or path.name in known or path.is_symlink() or not path.is_file():
                continue
            # The capture time is encoded in the name in UTC (see capture._save_frame).
            try:
                taken = datetime.strptime(match.group(1), "%Y%m%dT%H%M%S%f").replace(tzinfo=timezone.utc)
            except ValueError:
                continue  # Impossible date digits: not written by this store, so leave the file alone.
            if taken >= older_than:
                continue  # Still inside retention, or a capture whose row is being written right now.
            try:
                path.unlink(missing_ok=True)
            except OSError:
                _LOG.warning("Could not delete orphan snapshot %s; retrying on next prune", path.name)
                continue
            removed += 1
        return removed

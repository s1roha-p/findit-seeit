"""SQLite last-seen index for local Mode 1 JPEG snapshots."""

from collections.abc import Iterable
from contextlib import closing
from datetime import datetime, timezone
import logging  # Warnings for snapshot files that could not be deleted yet.
from pathlib import Path
import re  # Match this store's own snapshot file names in the orphan sweep.
import sqlite3
from typing import NamedTuple  # Immutable row type returned by MemoryStore.uploads.

from findsee.config import get_snapshots_dir
from findsee.types import Detection, Sighting, Snapshot

# Package code logs instead of printing (CLAUDE.md rule 9); used for deletions retried on the next prune.
_LOG = logging.getLogger(__name__)
# Snapshot file names written by capture._save_frame: UTC "%Y%m%dT%H%M%S%f" + "Z_" + camera index or "web".
# Group 1 is the 20-character timestamp (8 date digits, "T", 12 time digits including microseconds).
_SNAPSHOT_NAME = re.compile(r"([0-9]{8}T[0-9]{12})Z_(?:[0-9]+|web)\.jpg")


class Upload(NamedTuple):
    """One manually added capture (browser photo, webcam, video frame or demo scene), for the delete controls."""

    name: str  # Snapshot JPEG file name; the primary key accepted by ``MemoryStore.delete``.
    taken: datetime  # Timezone-aware capture time as stored (UTC).
    location: str  # Room label typed with the upload.
    labels: list[str]  # Distinct detected labels, highest-scoring first; empty for an empty capture.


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

    def snapshot_path(self, name: str) -> Path:
        """Public form of ``_path``: the JPEG path of a snapshot name in this store (used by upload previews).

        Raises:
            ValueError: ``name`` is not a plain JPEG file name in this store (for example a path).
        """
        return self._path(name)

    def _path(self, name: str) -> Path:
        """Limit read, prune and delete operations to plain JPEG files in this store."""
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
            # A crash or a locked file leaves a durable marker for the next prune; this pass also retries
            # rows hidden earlier by ``delete`` whose JPEG was locked at the time.
            removed = len(self._remove_pending(db))
            # Names of every snapshot that still has a row; anything else snapshot-named is an orphan.
            known = {name for (name,) in db.execute("SELECT name FROM snapshots")}
        return removed + self._sweep_orphans(older_than, known)

    def _remove_pending(self, db: sqlite3.Connection) -> set[str]:
        """Unlink the JPEG and delete the row of every snapshot marked ``pending_delete=1``.

        Shared by ``prune`` (expired captures) and ``delete`` (captures the user removed). The marker is
        committed before this runs, so the rows are already hidden from every lookup; a file that cannot be
        deleted (e.g. locked on Windows) keeps its hidden row as the retry marker for the next prune.

        Args:
            db: an open connection from ``_connect`` with no transaction in progress.

        Returns:
            Names of the snapshots whose file and row were both removed by this call.
        """
        removed: set[str] = set()  # Names whose JPEG was unlinked and whose row (with its detections) was deleted.
        with db:
            # Take the write lock up front so a concurrent record() cannot revive a row mid-loop.
            db.execute("BEGIN IMMEDIATE")
            pending = db.execute("SELECT name FROM snapshots WHERE pending_delete=1").fetchall()
            for (name,) in pending:
                try:
                    self._path(name).unlink(missing_ok=True)
                except OSError:
                    # Keep the hidden row as the retry marker; lookups and other deletions continue.
                    _LOG.warning("Could not delete snapshot %s; retrying on next prune", name)
                    continue
                # ON DELETE CASCADE removes the snapshot's detection rows with it.
                if db.execute("DELETE FROM snapshots WHERE name=?", (name,)).rowcount:
                    removed.add(name)
        return removed

    def uploads(self) -> list[Upload]:
        """List the retained, manually added captures (``camera == "web"``), newest first.

        Manual sources are browser photo and webcam submissions, the best frames of an uploaded video and
        the demo scene; fixed-camera captures (numeric camera ids) are never listed. Rows already hidden for
        deletion (``pending_delete=1``) are left out. No JPEG is opened, so a row whose file went missing is
        still listed and can still be deleted.

        Returns:
            One ``Upload`` per capture, ordered by capture time then name, both descending; ``labels`` holds
            each distinct detected label once, highest-scoring first, and is empty for an empty capture.
        """
        uploads: dict[str, Upload] = {}  # Snapshot name -> its entry; dicts keep the SQL order.
        with closing(self._connect()) as db:
            # LEFT JOIN keeps captures with no detections (label is NULL for them).
            rows = db.execute("""
                SELECT name, taken, location, label FROM snapshots LEFT JOIN detections USING(name)
                WHERE camera='web' AND pending_delete=0
                ORDER BY taken DESC, name DESC, score DESC, detections.rowid
            """)
            for name, taken, location, label in rows:
                entry = uploads.get(name)
                if entry is None:
                    # First row of this capture: its stored UTC time becomes an aware datetime again.
                    entry = uploads[name] = Upload(name, datetime.fromisoformat(taken), location, [])
                if label is not None and label not in entry.labels:
                    entry.labels.append(label)  # Several boxes of one label are listed once.
        return list(uploads.values())

    def delete(self, names: Iterable[str]) -> int:
        """Delete manually added captures on request, with the same retry rules as ``prune``.

        Only ``camera == "web"`` rows are affected: a fixed-camera capture or an unknown name is ignored.
        The rows are marked ``pending_delete=1`` in one committed transaction first, so they disappear from
        ``last_seen``, ``history``, ``recent_frames`` and ``uploads`` at once - even when a JPEG is locked
        (Windows) and its file and row are only removed by a later ``prune``.

        Args:
            names: snapshot file names as returned in ``Upload.name``; duplicates are allowed.

        Returns:
            How many of the named captures this call deleted, i.e. took out of every lookup. A capture whose
            JPEG is locked counts too: it is already invisible, and its file and row are removed by the next
            ``prune`` (a warning is logged). Unknown, fixed-camera and already-deleted names count 0.

        Raises:
            ValueError: a name that is not a plain JPEG file name in this store (for example a path). Nothing
                is changed in that case.
        """
        wanted = list(dict.fromkeys(names))  # De-duplicated names, in the caller's order.
        for name in wanted:
            self._path(name)  # Validate every name before any write, so a bad list changes nothing.
        with closing(self._connect()) as db:
            with db:
                # The camera filter keeps fixed-camera captures out of reach of the upload controls; the
                # pending filter keeps a capture already being deleted (by prune or another client) out of
                # this call's count.
                hidden = db.executemany(
                    "UPDATE snapshots SET pending_delete=1 WHERE name=? AND camera='web' AND pending_delete=0",
                    [(name,) for name in wanted],
                ).rowcount  # sqlite3 sums rowcount over all parameter sets of executemany.
            # Remove files and rows now; the loop may also finish older pending rows (expired or locked).
            self._remove_pending(db)
        return max(hidden, 0)  # rowcount is -1 only for an empty parameter list.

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

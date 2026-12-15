"""Blind tests for ``MemoryStore.prune`` recovery after interruption (BACKLOG B-03, LANES section 1R).

These tests were written from the frozen contract in
``work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md`` section 1R only, without reading the implementation.
They cover the three behaviours that round A2 adds to ``prune``:

1. A locked (``OSError``) unlink of an expired row's JPEG is logged at WARNING on ``findsee.mode1.memory``, does
   not propagate, is not counted, and leaves the row hidden and marked for the next prune.
2. Orphan JPEGs (capture-named files with no ``snapshots`` row) older than the cutoff are swept and counted.
3. Every other file in the snapshot directory (other names, files with a row, newer orphans, symlinks) is kept.

Nothing here asserts log text, deletion order, impossible dates or subdirectories (1R "Unspecified").
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone  # Timezone-aware capture times and prune cutoffs.
import logging  # WARNING level constant for caplog filtering.
import os  # os.symlink for the symlink-safety test.
from pathlib import Path  # Path.unlink is the patched seam for a "locked" file.
from typing import Callable  # Type of the original Path.unlink kept by the lock helper.

import pytest

from findsee.mode1.memory import MemoryStore
from findsee.types import Detection, Snapshot

# Logger the contract names for unlink failures (1R step 2 and 3).
MEMORY_LOGGER: str = "findsee.mode1.memory"

# Fixed camera-independent detection used for every recorded row; "cup" is a canonical-or-alias item that
# ``last_seen`` resolves (same item string as tests/mode1/test_local.py).
CUP: Detection = Detection("cup", 0.8, (0, 0, 10, 10))


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MemoryStore:
    """Build a store whose snapshot directory and SQLite file live under pytest scratch.

    ``FINDSEE_DATA_DIR`` points at ``tmp_path`` so ``MemoryStore()`` resolves its snapshot directory to
    ``tmp_path/runtime/snapshots`` and never touches the repository's ``data/`` tree.
    """
    # Redirect the data root for this test only; monkeypatch restores the environment afterwards.
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    return MemoryStore()


@pytest.fixture
def cutoff() -> datetime:
    """Return a timezone-aware UTC prune cutoff one hour in the past.

    Using a time relative to now (instead of a fixed date) keeps rows newer than the cutoff genuinely recent, so a
    lookup that might also apply its own retention window still sees them.
    """
    # Microsecond kept at zero only for readability of the derived file names; any value would do.
    return (datetime.now(timezone.utc) - timedelta(hours=1)).replace(microsecond=0)


def capture_name(taken_at: datetime, camera: str) -> str:
    """Return the file name ``capture._save_frame`` would give a snapshot taken at ``taken_at``.

    Args:
        taken_at: timezone-aware capture time; converted to UTC because names carry UTC digits.
        camera: decimal camera index as a string, or ``"web"``.

    Returns:
        ``<YYYYmmddTHHMMSSffffff>Z_<camera>.jpg`` (8 date digits, ``T``, 12 time digits incl. microseconds).
    """
    # Same format string as capture._save_frame, applied to the UTC instant.
    return f"{taken_at.astimezone(timezone.utc):%Y%m%dT%H%M%S%fZ}_{camera}.jpg"


def make_file(store: MemoryStore, name: str) -> Path:
    """Create a small placeholder file directly inside ``store.directory`` and return its path.

    The content is not a real JPEG: prune decides by name and row, never by decoding.
    """
    # Snapshot directory may not exist until the first capture, so create it defensively.
    store.directory.mkdir(parents=True, exist_ok=True)
    path = store.directory / name
    path.write_bytes(b"placeholder")
    return path


def record_row(store: MemoryStore, taken_at: datetime, camera: str = "0", name: str | None = None) -> Snapshot:
    """Write a capture-named JPEG for ``taken_at`` and insert its ``snapshots`` row with one cup detection.

    Args:
        store: the store under test.
        taken_at: timezone-aware capture time stored in the row.
        camera: camera id stored in the row and used in the default file name.
        name: optional explicit file name (lets a test give a row a name whose timestamp differs from the row).

    Returns:
        The recorded ``Snapshot``.
    """
    # Default to the exact capture naming so rows look like real captures to any orphan sweep.
    path = make_file(store, name if name is not None else capture_name(taken_at, camera))
    snapshot = Snapshot(path, taken_at, "desk", camera)
    store.record(snapshot, [CUP])
    return snapshot


def lock_file(monkeypatch: pytest.MonkeyPatch, locked_name: str) -> None:
    """Make ``Path.unlink`` raise ``PermissionError`` for one file name and behave normally otherwise.

    This simulates a JPEG held open by another process on Windows. The patch is undone by ``monkeypatch``
    (or by the ``monkeypatch.context()`` the caller opened).
    """
    # Capture the real method once, before patching, so other files are still really unlinked.
    original: Callable[..., None] = Path.unlink

    def fake_unlink(self: Path, *args: object, **kwargs: object) -> None:
        """Raise for the locked name only; delegate every other unlink to the real ``Path.unlink``."""
        if self.name == locked_name:
            raise PermissionError(13, "simulated lock", str(self))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fake_unlink)


def memory_warnings(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    """Return the captured WARNING records emitted on the ``findsee.mode1.memory`` logger."""
    # Level and logger name only; the message text is unspecified by the contract.
    return [r for r in caplog.records if r.name == MEMORY_LOGGER and r.levelno == logging.WARNING]


def test_expired_orphan_deleted_and_counted(store: MemoryStore, cutoff: datetime) -> None:
    """An orphan named for a time before the cutoff, with no row, is removed and counted once."""
    # One microsecond before the cutoff is the tightest "earlier than older_than" case.
    orphan = make_file(store, capture_name(cutoff - timedelta(microseconds=1), "0"))
    assert store.prune(cutoff) == 1
    assert not orphan.exists()
    # A second prune finds nothing left to remove.
    assert store.prune(cutoff) == 0


def test_orphan_at_or_after_cutoff_kept(store: MemoryStore, cutoff: datetime) -> None:
    """Orphans whose name timestamp equals or follows the cutoff are never touched (strict ``<``)."""
    # Exactly at the cutoff, one microsecond later, and one day later.
    kept = [
        make_file(store, capture_name(cutoff, "0")),
        make_file(store, capture_name(cutoff + timedelta(microseconds=1), "1")),
        make_file(store, capture_name(cutoff + timedelta(days=1), "web")),
    ]
    assert store.prune(cutoff) == 0
    assert all(path.exists() for path in kept)


def test_orphan_web_and_numeric_camera(store: MemoryStore, cutoff: datetime) -> None:
    """Both camera forms of the name pattern (``web`` and multi-digit decimal indexes) are swept."""
    old = cutoff - timedelta(days=3)
    # "web" browser uploads, a single-digit camera, and a multi-digit camera index.
    orphans = [
        make_file(store, capture_name(old, "web")),
        make_file(store, capture_name(old + timedelta(seconds=1), "0")),
        make_file(store, capture_name(old + timedelta(seconds=2), "12")),
    ]
    assert store.prune(cutoff) == 3
    assert not any(path.exists() for path in orphans)


def test_non_matching_names_kept(store: MemoryStore, cutoff: datetime) -> None:
    """Files whose names do not fully match the capture pattern are kept, however old they look.

    Every timestamp-like name below uses a valid, expired date so only the pattern decides.
    """
    # A valid expired stamp in capture format: 8 date digits, T, 12 time digits.
    stamp = f"{(cutoff - timedelta(days=5)):%Y%m%dT%H%M%S%f}"
    names = [
        "notes.jpg",  # No timestamp at all.
        f"{stamp}Z_cam.jpg",  # Camera is neither decimal nor "web".
        f"{stamp}Z_.jpg",  # Empty camera id.
        f"{stamp}Z_WEB.jpg",  # Upper-case "web" is not the pattern.
        f"{stamp}Z_-1.jpg",  # Sign is not a decimal digit.
        f"{stamp[1:]}Z_0.jpg",  # Seven date digits.
        f"{stamp[:8]}T{stamp[9:-1]}Z_0.jpg",  # Eleven time digits.
        f"{stamp}0Z_0.jpg",  # Thirteen time digits.
        f"{stamp}_0.jpg",  # Missing "Z".
        f"{stamp}Z_0.jpeg",  # Different extension.
        f"{stamp}Z_1.JPG",  # Upper-case extension (distinct name; regex is case-sensitive).
        f"{stamp}Z_0.jpg.bak",  # Suffix after the extension (full match required).
        f"x{stamp}Z_0.jpg",  # Prefix before the timestamp (full match required).
    ]
    paths = [make_file(store, name) for name in names]
    assert store.prune(cutoff) == 0
    # Compare the directory listing so a case-insensitive filesystem cannot hide a deletion.
    assert sorted(p.name for p in store.directory.iterdir()) == sorted(p.name for p in paths)


def test_matching_name_with_row_not_orphan(store: MemoryStore, cutoff: datetime) -> None:
    """A capture-named file that has a row is governed by the row's time, not its name.

    The file name says "expired" but the row was taken after the cutoff, so neither pass may delete it.
    """
    # Name timestamp well before the cutoff; row timestamp after it.
    old_name = capture_name(cutoff - timedelta(days=2), "0")
    snapshot = record_row(store, cutoff + timedelta(minutes=5), name=old_name)
    assert store.prune(cutoff) == 0
    assert snapshot.path.exists()
    # The row is untouched and still answers lookups.
    assert store.last_seen("cup").snapshot == snapshot


def test_symlink_never_deleted(store: MemoryStore, cutoff: datetime, tmp_path: Path) -> None:
    """A symlink with an expired capture name is not swept, and its target survives.

    Skipped when this platform or account cannot create symlinks (common on Windows without developer mode).
    """
    # Target lives outside the snapshot directory so deleting through the link would be visible.
    target = tmp_path / "target.jpg"
    target.write_bytes(b"target")
    store.directory.mkdir(parents=True, exist_ok=True)
    link = store.directory / capture_name(cutoff - timedelta(days=2), "0")
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError) as error:
        pytest.skip(f"symlinks unavailable here: {error}")
    assert store.prune(cutoff) == 0
    # is_symlink checks the link itself (exists() would follow it).
    assert link.is_symlink()
    assert target.exists()


def test_expired_row_with_missing_file_deleted(store: MemoryStore, cutoff: datetime) -> None:
    """An expired row whose JPEG is already gone is deleted and counted (``missing_ok``)."""
    snapshot = record_row(store, cutoff - timedelta(days=1))
    # Remove the file behind the store's back, as a manual cleanup would.
    snapshot.path.unlink()
    assert store.prune(cutoff) == 1
    assert store.last_seen("cup") is None
    assert store.prune(cutoff) == 0


def test_locked_row_file_logged_and_retried(
    store: MemoryStore, cutoff: datetime, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """One locked expired JPEG: no exception, a WARNING, not counted, row hidden; others still deleted.

    After the lock is released the next prune deletes the remaining row's file and counts exactly 1.
    """
    caplog.set_level(logging.WARNING, logger=MEMORY_LOGGER)
    # Two expired rows (one will be locked) and one recent row that must stay visible.
    locked = record_row(store, cutoff - timedelta(days=2), camera="0")
    freed = record_row(store, cutoff - timedelta(days=1), camera="1")
    recent = record_row(store, cutoff + timedelta(minutes=30), camera="2")
    with monkeypatch.context() as patch:
        lock_file(patch, locked.path.name)
        # Only the unlocked expired row counts; the PermissionError must not escape.
        assert store.prune(cutoff) == 1
    assert memory_warnings(caplog), "expected a WARNING on findsee.mode1.memory for the locked unlink"
    assert locked.path.exists()
    assert not freed.path.exists()
    assert recent.path.exists()
    # The locked row stays marked and hidden: the newest visible cup is the recent row, not the locked one.
    assert store.last_seen("cup").snapshot == recent
    # Lock released: the retained row is processed now and counted once.
    assert store.prune(cutoff) == 1
    assert not locked.path.exists()
    assert store.prune(cutoff) == 0
    assert recent.path.exists()


def test_locked_row_only_row_hidden(
    store: MemoryStore, cutoff: datetime, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """When the locked row is the only cup sighting, ``last_seen`` returns None after the failed prune."""
    caplog.set_level(logging.WARNING, logger=MEMORY_LOGGER)
    locked = record_row(store, cutoff - timedelta(days=2))
    with monkeypatch.context() as patch:
        lock_file(patch, locked.path.name)
        assert store.prune(cutoff) == 0
    assert memory_warnings(caplog)
    assert locked.path.exists()
    # Marked pending_delete in step 1, so hidden even though the row survives.
    assert store.last_seen("cup") is None


def test_locked_orphan_logged_and_kept(
    store: MemoryStore, cutoff: datetime, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A locked expired orphan: WARNING, not counted, kept; other orphans in the same call are still swept."""
    caplog.set_level(logging.WARNING, logger=MEMORY_LOGGER)
    old = cutoff - timedelta(days=1)
    locked = make_file(store, capture_name(old, "0"))
    other = make_file(store, capture_name(old + timedelta(seconds=1), "web"))
    with monkeypatch.context() as patch:
        lock_file(patch, locked.name)
        assert store.prune(cutoff) == 1
    assert memory_warnings(caplog)
    assert locked.exists()
    assert not other.exists()
    # Unlocked, the orphan is still expired and unrowed, so the next sweep removes it.
    assert store.prune(cutoff) == 1
    assert not locked.exists()


def test_mixed_return_counts_rows_and_orphans(store: MemoryStore, cutoff: datetime) -> None:
    """The return value is expired rows deleted plus expired orphans deleted, in one call."""
    # Two expired rows (step 2), three expired orphans (step 3), and things that must survive.
    rows = [record_row(store, cutoff - timedelta(days=d), camera=str(d)) for d in (1, 2)]
    orphans = [
        make_file(store, capture_name(cutoff - timedelta(hours=h), "web" if h == 2 else "7")) for h in (2, 3, 4)
    ]
    recent_row = record_row(store, cutoff + timedelta(minutes=1), camera="9")
    recent_orphan = make_file(store, capture_name(cutoff + timedelta(minutes=2), "8"))
    stranger = make_file(store, "notes.jpg")
    assert store.prune(cutoff) == len(rows) + len(orphans)
    assert not any(s.path.exists() for s in rows)
    assert not any(p.exists() for p in orphans)
    assert recent_row.path.exists() and recent_orphan.exists() and stranger.exists()
    assert store.last_seen("cup").snapshot == recent_row


def test_naive_cutoff_rejected(store: MemoryStore, cutoff: datetime) -> None:
    """A naive ``older_than`` raises ValueError and deletes nothing."""
    orphan = make_file(store, capture_name(cutoff - timedelta(days=1), "0"))
    with pytest.raises(ValueError):
        store.prune(cutoff.replace(tzinfo=None))
    assert orphan.exists()


def test_record_many_is_all_or_nothing(store: MemoryStore) -> None:
    """``record_many`` commits several captures together, and none of them when one fails (advisor A-017).

    The second capture's file is missing at commit time, so the transaction must roll back the first
    capture too; once both files exist, both become visible in one call.
    """
    now = datetime.now(timezone.utc)  # Recent capture times, inside any retention window.
    first = Snapshot(make_file(store, capture_name(now, "web")), now, "Den", "web")
    second_time = now + timedelta(seconds=1)  # Distinct, later capture of the same upload.
    second_name = capture_name(second_time, "web")
    second = Snapshot(store.directory / second_name, second_time, "Den", "web")  # File not written yet.
    with pytest.raises(FileNotFoundError):
        store.record_many([(first, [CUP]), (second, [CUP])])
    assert store.last_seen("cup") is None  # First capture rolled back with the failing second one.
    make_file(store, second_name)
    store.record_many([(first, [CUP]), (second, [CUP])])
    sighting = store.last_seen("cup")
    assert sighting is not None and sighting.snapshot.path.name == second_name  # Newest of the two.

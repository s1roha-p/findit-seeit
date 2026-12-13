"""Blind tests for ``LocalBackend.index_video`` (LANES.md section 3.4, Part A short video upload).

Written by stage worker W7 of session A-20261212T1526Z-claude-08d5 without reading the implementation. Every
assertion follows the frozen contract in section 3.4; items on its "Unspecified" list (status wording, exact
sample frames under timestamp jitter, JPEG quality, log messages, order of saved frames on disk) are not asserted.

Test design:
- Synthetic videos are written with ``cv2.VideoWriter`` (MJPG in ``.avi``) under ``tmp_path``. Every frame is one
  uniform colour whose blue and green channels encode the frame index, so the fake detector (and a reader of a
  saved JPEG) can recover which frame it was given despite MJPG/JPEG compression.
- The fake detector maps a frame's index to the whole second it belongs to and returns scripted ``Detection``
  objects per second, so the tests do not depend on which exact frame inside a second was sampled.
- The memory store lives under ``tmp_path`` through ``FINDSEE_DATA_DIR`` (same pattern as ``test_local.py``).
"""

from collections.abc import Sequence
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3

import cv2
import numpy as np
import pytest

from findsee.config import DEFAULT_RETENTION_HOURS, TARGET_ITEMS
from findsee.mode1 import backend as backend_module
from findsee.mode1.backend import LocalBackend
from findsee.mode1.capture import read_snapshot, save_web_frame
from findsee.mode1.memory import MemoryStore
from findsee.types import Detection, Snapshot

# Canonical target labels taken from config by index, so this source file stays ASCII-only.
# TARGET_ITEMS[5] is the phone, [2] the remote control and [6] the cup (see findsee/config.py).
PHONE: str = TARGET_ITEMS[5]
REMOTE: str = TARGET_ITEMS[2]
CUP: str = TARGET_ITEMS[6]

# Colour code of a frame index: blue = BASE + STEP * (index % RADIX), green = BASE + STEP * (index // RADIX).
# BASE keeps values away from 0 (MJPG clamps), STEP = 4 tolerates +/-1 compression error per channel,
# RADIX = 50 gives up to 50 * 50 = 2500 distinct indices while every channel stays <= 10 + 4 * 49 = 206.
_CODE_BASE: int = 10
_CODE_STEP: int = 4
_CODE_RADIX: int = 50
# Fixed red channel (uint8) so every frame is a valid, non-grey BGR colour; not used for decoding.
_CODE_RED: int = 128


def _encode_colour(index: int) -> tuple[int, int, int]:
    """Return the BGR colour (three ints in 0..255) that encodes frame ``index`` (0 <= index < 2500)."""
    # Low digit in blue, high digit in green, constant red.
    blue = _CODE_BASE + _CODE_STEP * (index % _CODE_RADIX)
    green = _CODE_BASE + _CODE_STEP * (index // _CODE_RADIX)
    return blue, green, _CODE_RED


def _decode_index(image: np.ndarray) -> int:
    """Recover the frame index from a uniform colour-coded BGR image of any size (uint8, HxWx3).

    The channel means are used rather than one pixel so block artefacts of MJPG/JPEG average out; each digit is
    rounded to the nearest code step.
    """
    # Mean over all pixels per channel, float64 values in 0..255.
    blue_mean, green_mean = float(image[..., 0].mean()), float(image[..., 1].mean())
    # Invert the affine code of _encode_colour, rounding to the nearest integer digit.
    low = int(round((blue_mean - _CODE_BASE) / _CODE_STEP))
    high = int(round((green_mean - _CODE_BASE) / _CODE_STEP))
    return high * _CODE_RADIX + low


def _write_video(path: Path, *, fps: float, frames: int, width: int, height: int) -> Path:
    """Write a colour-coded MJPG ``.avi`` with ``frames`` frames of ``width`` x ``height`` pixels at ``fps``.

    Skips the calling test (``pytest.skip``) only when OpenCV cannot open an MJPG writer on this machine, which
    is a missing capability, not a failure of ``index_video``.
    """
    # MJPG in AVI is built into OpenCV's own writer on every platform, so no external codec is needed.
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (width, height))
    if not writer.isOpened():
        writer.release()
        pytest.skip("cv2.VideoWriter cannot open an MJPG .avi writer on this machine")
    try:
        for index in range(frames):
            # One uniform frame (uint8, height x width x 3) whose colour encodes its index.
            frame = np.empty((height, width, 3), dtype=np.uint8)
            frame[...] = _encode_colour(index)
            writer.write(frame)
    finally:
        # Release flushes the AVI index; the file is unreadable without it.
        writer.release()
    return path


class FakeDetector:
    """Stand-in for ``findsee.mode1.detect.Detector`` that scripts detections per whole second of video.

    Attributes:
        fps: frame rate the test video was written with; converts a decoded frame index to seconds.
        script: maps a whole second (``index // fps``) to a list of ``(label, score)`` pairs to return.
        fail_at_second: when not None, ``detect`` raises ``RuntimeError`` for a frame in that second.
        calls: one ``(frame_index, shape)`` tuple per ``detect`` call, in call order.
    """

    def __init__(
        self,
        fps: float,
        script: dict[int, Sequence[tuple[str, float]]] | None = None,
        fail_at_second: int | None = None,
    ) -> None:
        """Store the frame rate, the per-second script and the optional failure second."""
        self.fps = fps  # Frames per second of the synthetic video (float > 0).
        self.script = script or {}  # Whole second -> scripted (label, score) pairs; missing -> no detections.
        self.fail_at_second = fail_at_second  # Second whose frame triggers a simulated inference error.
        self.calls: list[tuple[int, tuple[int, ...]]] = []  # (decoded frame index, image shape) per call.

    def second_of(self, index: int) -> int:
        """Return the whole second (int >= 0) that frame ``index`` belongs to."""
        return int(index // self.fps)

    def detect(self, image: np.ndarray) -> list[Detection]:
        """Return the scripted detections for the second encoded in ``image``; boxes encode that second too.

        The box ``(5s + 1, 1, 5s + 10, 20)`` lets a test check that the stored box came from the winning frame's
        second ``s``; it fits inside the smallest test frame (64 x 48) for s <= 9.
        """
        index = _decode_index(image)  # Frame index recovered from the pixel colour.
        self.calls.append((index, tuple(image.shape)))
        second = self.second_of(index)
        if self.fail_at_second is not None and second == self.fail_at_second:
            raise RuntimeError("simulated detector failure")
        box = (5 * second + 1, 1, 5 * second + 10, 20)  # Pixel box (x1, y1, x2, y2) encoding the second.
        return [Detection(label, score, box) for label, score in self.script.get(second, ())]


# Shared script for a 5 s video: phone and remote peak together in second 1, the cup peaks in second 3.
# Second 0 shows phone then remote first (first-seen order phone, remote, cup); the cup first appears in second 2.
_SCRIPT: dict[int, list[tuple[str, float]]] = {
    0: [(PHONE, 0.30), (REMOTE, 0.20)],
    1: [(PHONE, 0.90), (REMOTE, 0.70)],
    2: [(PHONE, 0.50), (CUP, 0.40)],
    3: [(PHONE, 0.40), (REMOTE, 0.10), (CUP, 0.80)],
    4: [(PHONE, 0.20), (CUP, 0.60)],
}


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MemoryStore:
    """Keep the snapshot JPEGs and SQLite files under ``tmp_path / "data"``, apart from the uploaded videos."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    return MemoryStore()


@pytest.fixture
def video_dir(tmp_path: Path) -> Path:
    """Return a folder for synthetic uploads that is outside the store's data directory."""
    folder = tmp_path / "uploads"
    folder.mkdir()
    return folder


@pytest.fixture
def five_second_video(video_dir: Path) -> Path:
    """Write the standard 10 fps x 5 s (50 frames) 64 x 48 test video and return its path."""
    return _write_video(video_dir / "clip.avi", fps=10.0, frames=50, width=64, height=48)


def _jpegs(store: MemoryStore) -> list[Path]:
    """List the snapshot JPEGs currently in the store directory (any order)."""
    return sorted(store.directory.glob("*.jpg"))


def _detection_rows(store: MemoryStore) -> list[tuple[str, str, float]]:
    """Return every stored ``(snapshot name, label, score)`` row straight from the SQLite index."""
    with closing(sqlite3.connect(store.database)) as db:
        return list(db.execute("SELECT name, label, score FROM detections"))


def test_constants_and_result_type() -> None:
    """The module exposes the three frozen limits and ``VideoIndexResult`` with its four named fields."""
    # Sampling period, maximum duration (seconds) and maximum longer side (pixels) from section 3.4.
    assert backend_module.VIDEO_SAMPLE_SECONDS == 1.0
    assert backend_module.VIDEO_MAX_SECONDS == 60.0
    assert backend_module.VIDEO_MAX_SIDE == 1280
    # NamedTuple field order is part of the contract (positional unpacking by the UI).
    assert backend_module.VideoIndexResult._fields == (
        "detections", "frames_sampled", "frames_saved", "truncated",
    )


def test_samples_about_once_per_second(store: MemoryStore, five_second_video: Path) -> None:
    """A 10 fps x 5 s video is sampled 5 or 6 times, about 1 s apart, without upscaling a small frame."""
    fake = FakeDetector(10.0, _SCRIPT)
    result = LocalBackend(store, detector=fake).index_video(five_second_video, "Living room")

    # 0, 1, 2, 3, 4 s (+ possibly a sample at the very end, 5 s, depending on the timestamp source).
    assert 5 <= result.frames_sampled <= 6
    # Every sampled frame goes through the detector exactly once.
    assert len(fake.calls) == result.frames_sampled
    indices = [index for index, _ in fake.calls]
    # Frames are read in order, so sampled indices strictly increase.
    assert indices == sorted(indices) and len(set(indices)) == len(indices)
    # The first sample is at 0 s; allow one frame of timestamp offset (POS_MSEC after the read).
    assert indices[0] <= 1
    # Consecutive samples are about one second (10 frames) apart; one frame of jitter allowed each way.
    assert all(9 <= later - earlier <= 11 for earlier, later in zip(indices, indices[1:]))
    # A 64 x 48 frame is never upscaled (longer side already below VIDEO_MAX_SIDE).
    assert all(shape == (48, 64, 3) for _, shape in fake.calls)
    assert result.truncated is False


def test_best_frame_per_label_is_saved_and_found(store: MemoryStore, five_second_video: Path) -> None:
    """Each label's highest-score frame is the one stored; ``last_seen`` returns it with the winning box."""
    fake = FakeDetector(10.0, _SCRIPT)
    backend = LocalBackend(store, detector=fake)
    result = backend.index_video(five_second_video, "Living room")

    # Best per label, in first-seen order: phone and remote from second 0, cup from second 2.
    assert [d.label for d in result.detections] == [PHONE, REMOTE, CUP]
    best = {d.label: d for d in result.detections}
    assert best[PHONE].score == pytest.approx(0.90) and best[PHONE].box == (6, 1, 15, 20)  # Second 1.
    assert best[REMOTE].score == pytest.approx(0.70) and best[REMOTE].box == (6, 1, 15, 20)  # Second 1.
    assert best[CUP].score == pytest.approx(0.80) and best[CUP].box == (16, 1, 25, 20)  # Second 3.

    # Two winner frames (seconds 1 and 3), each saved once; no other frame is stored.
    assert result.frames_saved == 2
    assert len(_jpegs(store)) == 2

    for label, second in ((PHONE, 1), (REMOTE, 1), (CUP, 3)):
        found = backend.last_seen(label)
        assert found is not None, label
        sighting, pixels = found
        # The stored detection is the winner, not a weaker sighting from another sampled frame.
        assert sighting.detection == best[label]
        # The video path uses the browser-upload camera id and the given room label.
        assert sighting.snapshot.camera_id == "web"
        assert sighting.snapshot.location == "Living room"
        # The saved pixels are the winning frame itself (its colour decodes to an index in that second).
        assert fake.second_of(_decode_index(pixels)) == second


def test_shared_winner_frame_saved_once_and_labels_map_to_one_snapshot(
    store: MemoryStore, five_second_video: Path
) -> None:
    """Phone and remote win in the same frame, which is saved once; every label has exactly one stored row."""
    result = LocalBackend(store, detector=FakeDetector(10.0, _SCRIPT)).index_video(five_second_video, "Den")
    rows = _detection_rows(store)

    # Only winning detections are recorded: one row per label, with the winning score.
    labels = [label for _, label, _ in rows]
    assert sorted(labels) == sorted([PHONE, REMOTE, CUP])
    scores = {label: score for _, label, score in rows}
    assert scores == pytest.approx({PHONE: 0.90, REMOTE: 0.70, CUP: 0.80})
    # Phone and remote share one snapshot; the cup has another; frames_saved equals the distinct snapshots.
    snapshot_of = {label: name for name, label, _ in rows}
    assert snapshot_of[PHONE] == snapshot_of[REMOTE] != snapshot_of[CUP]
    assert result.frames_saved == len(set(snapshot_of.values())) == 2
    # Each recorded snapshot name is an existing JPEG in the store directory.
    assert {path.name for path in _jpegs(store)} == set(snapshot_of.values())


def test_tie_keeps_the_earlier_frame(store: MemoryStore, five_second_video: Path) -> None:
    """When two sampled frames give a label the same top score, the earlier frame wins and only it is saved."""
    # Phone scores 0.6 in seconds 1 and 3 (a tie) and less elsewhere; the earlier frame (second 1) must win.
    script = {0: [(PHONE, 0.1)], 1: [(PHONE, 0.6)], 2: [(PHONE, 0.2)], 3: [(PHONE, 0.6)], 4: [(PHONE, 0.3)]}
    backend = LocalBackend(store, detector=FakeDetector(10.0, script))
    result = backend.index_video(five_second_video, "Den")

    assert [(d.label, d.box) for d in result.detections] == [(PHONE, (6, 1, 15, 20))]  # Box of second 1.
    assert result.frames_saved == 1 and len(_jpegs(store)) == 1
    found = backend.last_seen(PHONE)
    assert found is not None and found[0].detection.box == (6, 1, 15, 20)


def test_no_detections_stores_nothing(store: MemoryStore, five_second_video: Path) -> None:
    """A video in which nothing is detected samples frames but stores no JPEG and no row, and returns empty."""
    fake = FakeDetector(10.0, {})  # Empty script: every detect call returns [].
    backend = LocalBackend(store, detector=fake)
    result = backend.index_video(five_second_video, "Den")

    assert result.detections == []
    assert result.frames_saved == 0
    assert 5 <= result.frames_sampled <= 6
    assert result.truncated is False
    assert _jpegs(store) == []
    assert _detection_rows(store) == []
    assert backend.last_seen(PHONE) is None


def test_downscales_large_frames_keeping_aspect(store: MemoryStore, video_dir: Path) -> None:
    """A 2000 x 1000 video reaches the detector with its longer side <= 1280 and its 2:1 aspect ratio kept."""
    # Two frames at 1 fps: samples at 0 s and 1 s; large frames keep the file and the run small this way.
    video = _write_video(video_dir / "large.avi", fps=1.0, frames=2, width=2000, height=1000)
    fake = FakeDetector(1.0, {0: [(CUP, 0.5)]})
    result = LocalBackend(store, detector=fake).index_video(video, "Kitchen")

    assert fake.calls, "the detector was never called"
    for _, (height, width, channels) in fake.calls:
        assert channels == 3
        # Longer side capped at VIDEO_MAX_SIDE.
        assert max(height, width) <= 1280
        # Aspect ratio 2:1 kept within one pixel of rounding.
        assert abs(width - 2 * height) <= 2
    assert [d.label for d in result.detections] == [CUP]
    assert result.frames_saved == 1


def test_truncates_after_sixty_seconds(store: MemoryStore, video_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A 65 s video stops at 60 s: ``truncated`` is True and no frame later than 60 s is sampled."""
    # At 2 fps consecutive samples differ by only 8 code levels, which the unchanged-frame reuse would skip;
    # a negative limit turns reuse off so every sample reaches the detector, as this test counts calls.
    monkeypatch.setattr(backend_module, "VIDEO_REUSE_MAX_DIFF", -1)
    fps = 2.0  # Low frame rate keeps the 65 s clip at 130 tiny frames.
    video = _write_video(video_dir / "long.avi", fps=fps, frames=130, width=32, height=24)
    fake = FakeDetector(fps, {0: [(PHONE, 0.5)], 62: [(CUP, 0.9)]})  # The cup appears only after the limit.
    result = LocalBackend(store, detector=fake).index_video(video, "Hall")

    assert result.truncated is True
    # Samples at 0..60 s inclusive at most (61), allowing one fewer for a timestamp offset of one frame.
    assert 59 <= result.frames_sampled <= 61
    assert len(fake.calls) == result.frames_sampled
    # No sampled frame lies past 60 s (one frame, 0.5 s, of timestamp offset allowed).
    assert max(index for index, _ in fake.calls) / fps <= 60.0 + 1.0 / fps
    # The cup, only present at 62 s, is therefore never found.
    assert [d.label for d in result.detections] == [PHONE]


def test_short_video_is_not_truncated(store: MemoryStore, video_dir: Path) -> None:
    """A 10 s video is read to its end: ``truncated`` is False and about ten samples are taken."""
    video = _write_video(video_dir / "ten.avi", fps=2.0, frames=20, width=32, height=24)
    result = LocalBackend(store, detector=FakeDetector(2.0, {})).index_video(video, "Hall")
    assert result.truncated is False
    assert 10 <= result.frames_sampled <= 11  # 0..9 s, plus possibly the end at 10 s.


@pytest.mark.parametrize("location", ["", "   "])
def test_blank_location_rejected(store: MemoryStore, five_second_video: Path, location: str) -> None:
    """An empty or whitespace-only room label raises ``ValueError`` and stores nothing."""
    with pytest.raises(ValueError):
        LocalBackend(store, detector=FakeDetector(10.0, _SCRIPT)).index_video(five_second_video, location)
    assert _jpegs(store) == []


def test_unreadable_file_rejected_and_released(store: MemoryStore, video_dir: Path) -> None:
    """Random bytes with an ``.avi`` name raise ``ValueError``; the file handle is released afterwards."""
    bogus = video_dir / "bogus.avi"
    bogus.write_bytes(np.random.default_rng(7).integers(0, 256, 4096, dtype=np.uint8).tobytes())
    fake = FakeDetector(10.0, _SCRIPT)
    with pytest.raises(ValueError):
        LocalBackend(store, detector=fake).index_video(bogus, "Den")
    assert fake.calls == [] and _jpegs(store) == []
    # On Windows an unreleased cv2.VideoCapture keeps the file open and this unlink fails.
    bogus.unlink()


@pytest.mark.parametrize("name", ["missing.avi", "empty.avi"])
def test_missing_or_empty_file_rejected(store: MemoryStore, video_dir: Path, name: str) -> None:
    """A path that does not exist, or a zero-byte file, cannot be opened or decoded and raises ``ValueError``."""
    path = video_dir / name
    if name == "empty.avi":
        path.write_bytes(b"")  # Zero-byte upload.
    with pytest.raises(ValueError):
        LocalBackend(store, detector=FakeDetector(10.0, _SCRIPT)).index_video(path, "Den")
    assert _jpegs(store) == []


def test_detector_error_propagates_and_leaves_no_jpeg(store: MemoryStore, five_second_video: Path) -> None:
    """An inference error in the last second propagates unchanged and no JPEG or row of this call remains."""
    # Seconds 0..3 produce winners first, so any eager saving would already have written JPEGs.
    fake = FakeDetector(10.0, _SCRIPT, fail_at_second=4)
    backend = LocalBackend(store, detector=fake)
    with pytest.raises(RuntimeError, match="simulated detector failure"):
        backend.index_video(five_second_video, "Den")
    assert _jpegs(store) == []
    assert backend.last_seen(PHONE) is None and backend.last_seen(CUP) is None


def test_storage_error_deletes_jpegs_of_this_call(
    store: MemoryStore, five_second_video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the second ``save_web_frame`` fails, the first JPEG this call wrote is deleted before the error."""
    calls: list[int] = []  # One entry per save_web_frame call made by index_video.

    def failing_save(frame: np.ndarray, location: str) -> Snapshot:
        """Save the first winner frame for real, then simulate a disk failure on the second."""
        calls.append(1)
        if len(calls) >= 2:
            raise OSError("simulated disk full")
        return save_web_frame(frame, location)

    # The contract names capture.save_web_frame; backend imports it by name, so patch the backend's reference.
    monkeypatch.setattr(backend_module, "save_web_frame", failing_save)
    backend = LocalBackend(store, detector=FakeDetector(10.0, _SCRIPT))
    with pytest.raises(OSError, match="simulated disk full"):
        backend.index_video(five_second_video, "Den")
    assert len(calls) == 2  # The script has two winner frames, so the failure hit after one real save.
    assert _jpegs(store) == []


def test_failed_upload_with_locked_jpeg_keeps_older_sighting(
    store: MemoryStore, five_second_video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed upload whose first JPEG cannot be removed never replaces a valid older sighting (A-017).

    Earlier sightings of the three scripted items are recorded in "Kitchen". The upload ("Den") has two
    winner frames: the first is saved for real, the second save fails, and removing the first file
    fails as a locked file would on Windows. Before the fix the first frame's row was already committed,
    so last_seen answered "Den" from a failed upload; now nothing of the upload may be visible.
    """
    older = save_web_frame(np.zeros((48, 64, 3), np.uint8), "Kitchen")  # Valid earlier capture.
    store.record(older, [Detection(PHONE, 0.9, (1, 1, 9, 9)), Detection(REMOTE, 0.9, (10, 1, 19, 9)),
                         Detection(CUP, 0.9, (20, 1, 29, 9))])
    saved_names: list[str] = []  # File names written by the upload's real saves.

    def failing_save(frame: np.ndarray, location: str) -> Snapshot:
        """Save the first winner frame for real, then simulate a disk failure on the second."""
        if saved_names:
            raise OSError("simulated disk full")
        snapshot = save_web_frame(frame, location)
        saved_names.append(snapshot.path.name)
        return snapshot

    real_unlink = Path.unlink

    def locked_unlink(self: Path, missing_ok: bool = False) -> None:
        """Refuse to delete the upload's first JPEG (locked); delete anything else normally."""
        if self.name in saved_names:
            raise PermissionError("simulated locked file")
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(backend_module, "save_web_frame", failing_save)
    monkeypatch.setattr(Path, "unlink", locked_unlink)
    backend = LocalBackend(store, detector=FakeDetector(10.0, _SCRIPT))
    with pytest.raises(OSError, match="simulated disk full"):
        backend.index_video(five_second_video, "Den")
    monkeypatch.setattr(Path, "unlink", real_unlink)  # Restore before the fresh reader below.
    assert len(saved_names) == 1 and (store.directory / saved_names[0]).is_file()  # Still locked/left.
    fresh = MemoryStore()  # A new reader over the same database (as another process would be).
    for item in (PHONE, REMOTE, CUP):
        sighting = fresh.last_seen(item)
        assert sighting is not None and sighting.snapshot.location == "Kitchen", item
    with closing(sqlite3.connect(store.database)) as db:
        # Only the Kitchen capture has a row; the leftover JPEG is an orphan for the expiry sweep.
        assert db.execute("SELECT name FROM snapshots").fetchall() == [(older.path.name,)]


def test_previous_snapshots_survive_and_expired_ones_are_pruned(
    store: MemoryStore, five_second_video: Path
) -> None:
    """``index_video`` prunes expired captures first but keeps recent ones from earlier uploads."""
    # Constructing LocalBackend prunes too, so both captures are recorded only after construction.
    backend = LocalBackend(store, detector=FakeDetector(10.0, {}))
    frame = np.full((48, 64, 3), 200, dtype=np.uint8)  # Plain grey BGR image, uint8, 48 x 64.
    # One recent photo capture that must survive.
    recent = save_web_frame(frame, "Bedroom")
    store.record(recent, [Detection(PHONE, 0.5, (1, 1, 10, 10))])
    # One capture whose recorded time (one hour past the retention window) makes it expired.
    stale_file = save_web_frame(frame, "Bedroom")
    expired_at = datetime.now(timezone.utc) - timedelta(hours=DEFAULT_RETENTION_HOURS + 1)
    stale = Snapshot(stale_file.path, expired_at, "Bedroom", "web")
    store.record(stale, [Detection(CUP, 0.5, (1, 1, 10, 10))])

    backend.index_video(five_second_video, "Den")
    assert recent.path.is_file()  # Recent capture kept.
    assert not stale.path.exists()  # Expired capture pruned by index_video.


def test_video_file_is_not_copied_into_the_store(store: MemoryStore, five_second_video: Path) -> None:
    """After indexing, the data directory holds no copy of the video; the upload itself is not locked."""
    video_bytes = five_second_video.read_bytes()  # Exact upload content to search for.
    LocalBackend(store, detector=FakeDetector(10.0, _SCRIPT)).index_video(five_second_video, "Den")

    data_root = store.directory.parent.parent  # FINDSEE_DATA_DIR (tmp_path / "data").
    for path in data_root.rglob("*"):
        if path.is_file():
            # No video container, and no file with the upload's exact bytes, anywhere under the data root.
            assert path.suffix.lower() not in {".avi", ".mp4", ".mov", ".webm", ".mkv"}, path
            assert path.read_bytes() != video_bytes, path
    # The capture was released: on Windows an open handle would make this unlink fail.
    five_second_video.unlink()


def test_saved_snapshot_is_decodable_jpeg(store: MemoryStore, five_second_video: Path) -> None:
    """Every saved winner frame is a readable BGR JPEG in the store (same layout as photo uploads)."""
    backend = LocalBackend(store, detector=FakeDetector(10.0, _SCRIPT))
    backend.index_video(five_second_video, "Den")
    found = backend.last_seen(CUP)
    assert found is not None
    sighting, pixels = found
    # read_snapshot decodes the stored file again; it must be a 3-channel uint8 image.
    again = read_snapshot(sighting.snapshot)
    assert again.dtype == np.uint8 and again.ndim == 3 and again.shape[2] == 3
    assert pixels.shape == again.shape
    assert sighting.snapshot.path.parent == store.directory


def _write_frames(path: Path, frames: Sequence[np.ndarray], fps: float) -> Path:
    """Write the given BGR frames (all the same size) to an MJPG ``.avi``; skip when no MJPG writer exists."""
    height, width = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (width, height))
    if not writer.isOpened():
        writer.release()
        pytest.skip("cv2.VideoWriter cannot open an MJPG .avi writer on this machine")
    try:
        for frame in frames:
            writer.write(frame)
    finally:
        writer.release()  # Flushes the AVI index.
    return path


class CountingDetector:
    """Detector stand-in that returns one fixed cup detection and counts its calls."""

    def __init__(self) -> None:
        """Start with no calls."""
        self.calls = 0  # Number of detect() calls (int >= 0).

    def detect(self, image: np.ndarray) -> list[Detection]:
        """Return a cup box whose score encodes the call number, so reuse is visible in the result."""
        self.calls += 1
        return [Detection(CUP, 0.5 + 0.01 * self.calls, (1, 1, 20, 20))]


def _textured(seed: int, height: int = 96, width: int = 128) -> np.ndarray:
    """Return a smooth random BGR scene (uint8, height x width x 3) that survives MJPG compression."""
    rng = np.random.default_rng(seed)
    small = rng.integers(40, 216, size=(height // 8, width // 8, 3), dtype=np.uint8)  # Coarse colour blocks.
    return cv2.resize(small, (width, height), interpolation=cv2.INTER_CUBIC)


def test_static_video_runs_the_detector_once(store: MemoryStore, video_dir: Path) -> None:
    """Every sample of a still scene reuses the first frame's detections; only that frame is saved."""
    scene = _textured(1)
    video = _write_frames(video_dir / "still.avi", [scene] * 50, fps=10.0)  # 5 s, 5-6 samples.
    counting = CountingDetector()
    result = LocalBackend(store, detector=counting).index_video(video, "Den")

    assert 5 <= result.frames_sampled <= 6
    assert counting.calls == 1  # The codec noise of a still scene stays under VIDEO_REUSE_MAX_DIFF.
    assert result.frames_saved == 1
    assert [round(d.score, 2) for d in result.detections] == [0.51]


def test_changed_frame_runs_the_detector_again(store: MemoryStore, video_dir: Path) -> None:
    """A small object entering a still scene breaks reuse: the detector sees that frame and its successors."""
    scene = _textured(2)
    changed = scene.copy()
    changed[40:52, 60:72] = (20, 20, 230)  # A 12 x 12 px red patch, about 1.2 % of the frame.
    frames = [scene] * 20 + [changed] * 30  # Still for 2 s, then the patch stays for 3 s (10 fps).
    video = _write_frames(video_dir / "patch.avi", frames, fps=10.0)
    counting = CountingDetector()
    result = LocalBackend(store, detector=counting).index_video(video, "Den")

    assert 5 <= result.frames_sampled <= 6
    assert counting.calls == 2  # First frame, then the first frame with the patch; the rest reuse it.
    # The later (higher-scoring) detection wins, so its frame is the one saved.
    assert [round(d.score, 2) for d in result.detections] == [0.52]
    assert result.frames_saved == 1


def test_thumbnail_difference_limit() -> None:
    """The unchanged test is a per-channel max-difference limit on equally sized thumbnails."""
    base = np.full((8, 8, 3), 100, dtype=np.uint8)
    near = base.copy()
    near[0, 0, 0] += backend_module.VIDEO_REUSE_MAX_DIFF  # Exactly at the limit: unchanged.
    far = base.copy()
    far[0, 0, 2] += backend_module.VIDEO_REUSE_MAX_DIFF + 1  # One level over in one channel: changed.
    assert backend_module._unchanged(base, near)
    assert not backend_module._unchanged(base, far)
    assert not backend_module._unchanged(base, base[:4])  # Different sizes never count as unchanged.

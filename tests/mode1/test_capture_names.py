"""Snapshot names stay unique when the clock repeats (Windows CI failure on PR #3).

Windows clocks can return the same microsecond for frames saved back to back; ``_save_frame`` must then move
the later capture by one microsecond instead of raising ``FileExistsError``, and must never overwrite.
"""

from datetime import datetime, timedelta, timezone

import numpy as np

from findsee.mode1 import capture


class _FrozenClock(datetime):
    """``datetime`` whose ``now`` always returns the same instant, like a coarse clock tick."""

    @classmethod
    def now(cls, tz=None):
        """Return one fixed UTC instant regardless of how often it is called."""
        return datetime(2026, 12, 15, 4, 32, 8, 677196, tzinfo=timezone.utc)


def test_same_clock_tick_gives_distinct_snapshots(monkeypatch, tmp_path):
    """Two web frames saved in one clock tick get distinct files 1 us apart; the first file is untouched."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(capture, "datetime", _FrozenClock)
    black = np.zeros((16, 16, 3), dtype=np.uint8)  # BGR uint8 frame, 16x16 px.
    white = np.full((16, 16, 3), 255, dtype=np.uint8)

    first = capture.save_web_frame(black, "desk")
    first_bytes = first.path.read_bytes()
    second = capture.save_web_frame(white, "desk")

    assert first.path != second.path
    assert second.taken_at - first.taken_at == timedelta(microseconds=1)
    # The stored time and the time encoded in the file name agree.
    assert second.path.name == f"{second.taken_at:%Y%m%dT%H%M%S%fZ}_web.jpg"
    assert first.path.read_bytes() == first_bytes  # Never overwritten.

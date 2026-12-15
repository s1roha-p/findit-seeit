"""Startup validation of the optional vision model tag (PR #3 review, finding 4).

A cloud, namespace or ``@`` tag must fail before storage, camera or any request is touched, and a failing
local service must still leave the metadata-only answer.
"""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import findsee.mode1.__main__ as mode1_cli
from findsee.types import Detection, Sighting, Snapshot
from findsee.voice import describe
from findsee.voice.backend import VoiceBackend


@pytest.mark.parametrize("tag", ["qwen3-vl:235b-cloud", "library/llava", "llava@sha256", "  "])
def test_cli_rejects_bad_tag_before_storage_or_camera(monkeypatch, tag):
    """python -m findsee.mode1 --voice --vision-model <bad> is a usage error with no store or detector built."""
    # Either constructor running would mean the check came too late.
    monkeypatch.setattr(mode1_cli, "MemoryStore", lambda *a, **k: pytest.fail("store opened"))
    monkeypatch.setattr(mode1_cli, "Detector", lambda *a, **k: pytest.fail("detector built"))
    with pytest.raises(SystemExit) as stop:
        mode1_cli.main(["--voice", "--vision-model", tag])
    assert stop.value.code == 2


def test_backend_rejects_bad_tag_before_pruning():
    """VoiceBackend validates the tag before LocalBackend prunes the operator's store."""
    store = MagicMock()  # Any prune call would be recorded here.
    with pytest.raises(ValueError):
        VoiceBackend(store, vision_model="model:cloud")
    store.prune.assert_not_called()


def test_backend_strips_a_valid_local_tag(tmp_path, monkeypatch):
    """A plain local tag is accepted and stored without surrounding whitespace."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))
    from findsee.mode1.memory import MemoryStore

    assert VoiceBackend(MemoryStore(), vision_model=" qwen2.5vl:3b ").vision_model == "qwen2.5vl:3b"


def test_answer_time_does_not_depend_on_the_c_locale():
    """The answer time is built from numeric fields, never strftime with Chinese text.

    Windows CI failed with UnicodeEncodeError because strftime encodes its format with the C locale, which cannot
    hold the Chinese month/day/hour/minute words on a non-Chinese machine.
    """
    import inspect

    taken = datetime(2026, 12, 12, 8, 30, tzinfo=timezone.utc)
    local = taken.astimezone()  # Expected fields in the test machine's local time zone.
    sighting = Sighting(Snapshot(Path("x.jpg"), taken, "\u5ba2\u5ef3", "0"), Detection("\u624b\u6a5f", 0.9, (1, 1, 5, 5)))
    # "MM month DD day HH hour MM minute", zero-padded like the former %m/%d/%H/%M fields.
    expected = f"{local.month:02d}\u6708{local.day:02d}\u65e5 {local.hour:02d}\u9ede{local.minute:02d}\u5206"
    assert expected in describe.describe_location(sighting)
    # The locale-dependent call must not come back.
    assert ".strftime(" not in inspect.getsource(describe.describe_location)


def test_service_failure_keeps_metadata_answer(monkeypatch, caplog):
    """A local service error returns the recorded-metadata sentence plus a short notice, logging no details."""
    sighting = Sighting(
        Snapshot(Path("private-room.jpg"), datetime(2026, 12, 12, tzinfo=timezone.utc), "\u5ba2\u5ef3", "web"),
        Detection("\u624b\u6a5f", 0.9, (1, 1, 30, 30)),
    )

    def offline(*args):
        """Simulate the loopback server refusing the connection."""
        raise ConnectionRefusedError("127.0.0.1:11434 private-room.jpg")

    monkeypatch.setattr(describe, "_relative_location", offline)
    with caplog.at_level("WARNING", logger="findsee.voice.describe"):
        answer = describe.describe_location(sighting, model="llava:7b")
    # Metadata sentence kept, then "cannot describe the relative position right now".
    assert answer.startswith(describe.describe_location(sighting))
    assert answer.endswith("\u66ab\u6642\u7121\u6cd5\u63cf\u8ff0\u7167\u7247\u88e1\u7684\u76f8\u5c0d\u4f4d\u7f6e\u3002")
    # The log names the exception class only: no path, room or address.
    assert "ConnectionRefusedError" in caplog.text
    assert "private-room" not in caplog.text and "\u5ba2\u5ef3" not in caplog.text


def test_truncated_service_reply_keeps_metadata_answer(monkeypatch, caplog):
    """An IncompleteRead from the local server falls back like any other failure (Codex re-review finding 3)."""
    from http.client import IncompleteRead

    sighting = Sighting(
        Snapshot(Path("x.jpg"), datetime(2026, 12, 12, tzinfo=timezone.utc), "\u5ba2\u5ef3", "web"),
        Detection("\u624b\u6a5f", 0.9, (1, 1, 30, 30)),
    )

    def truncated(*args):
        """Simulate the server closing the connection in the middle of its JSON reply."""
        raise IncompleteRead(b'{"message": {"con')

    monkeypatch.setattr(describe, "_relative_location", truncated)
    with caplog.at_level("WARNING", logger="findsee.voice.describe"):
        answer = describe.describe_location(sighting, model="llava:7b")
    assert answer.startswith(describe.describe_location(sighting))
    assert "IncompleteRead" in caplog.text

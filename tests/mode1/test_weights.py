"""Tests for the automatic, verified Mode 1 weight download (``findsee.mode1.weights``, ``detect._load_world``).

No network: ``urllib.request.urlopen`` is replaced by a fake. Covers the verified download of missing files
only, a wrong digest never kept, the opt-in rule of ``_load_world`` (no request without ``download=True``)
and an offline failure turning into the app's usual ``FileNotFoundError``.
"""

from __future__ import annotations  # Forward references in annotations.

import hashlib  # Digest of the fake payload.
import io  # In-memory fake HTTP response body.
from pathlib import Path  # tmp_path handling.
import urllib.error  # URLError for the offline case.

import pytest  # tmp_path, monkeypatch.

from findsee.mode1 import detect, weights  # Modules under test.

PAYLOAD = b"fake weights"  # Body every fake download returns.
GOOD = hashlib.sha256(PAYLOAD).hexdigest()  # Digest matching PAYLOAD.


class _FakeResponse(io.BytesIO):
    """Readable fake HTTP response with a Content-Length header, usable as a context manager."""

    def __init__(self, body: bytes) -> None:
        """Serve ``body``."""
        super().__init__(body)
        self.headers = {"Content-Length": str(len(body))}


@pytest.fixture()
def urlopen(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace urlopen with a fake returning PAYLOAD; return the list of requested URLs."""
    calls: list[str] = []  # URLs requested, in order.

    def fake(request, timeout: float = 0):  # noqa: ANN001  # urllib signature.
        """Record the URL and serve PAYLOAD."""
        calls.append(request.full_url)
        return _FakeResponse(PAYLOAD)

    monkeypatch.setattr(weights.urllib.request, "urlopen", fake)
    return calls


def _two(sha: str = GOOD) -> tuple[weights.WeightFile, ...]:
    """Two weight descriptors in a nested layout like the real ones, all with digest ``sha``."""
    return (
        weights.WeightFile("w.pt", "https://example.invalid/w.pt", sha, len(PAYLOAD)),
        weights.WeightFile("clip/c.pt", "https://example.invalid/c.pt", sha, len(PAYLOAD)),
    )


def test_download_missing_only(tmp_path: Path, urlopen: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Only absent files are fetched; each lands verified at its nested path with no .part leftover."""
    monkeypatch.setattr(weights, "WEIGHT_FILES", _two())
    (tmp_path / "w.pt").write_bytes(b"already here")  # Existing file: never touched.
    written = weights.download_missing(tmp_path, report=lambda _line: None)
    assert written == [tmp_path / "clip" / "c.pt"]
    assert urlopen == ["https://example.invalid/c.pt"]
    assert (tmp_path / "clip" / "c.pt").read_bytes() == PAYLOAD
    assert (tmp_path / "w.pt").read_bytes() == b"already here"
    assert sorted(p.name for p in (tmp_path / "clip").iterdir()) == ["c.pt"]


def test_mismatch_keeps_nothing(tmp_path: Path, urlopen: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """A download with another digest raises and leaves neither the model file nor a partial file."""
    monkeypatch.setattr(weights, "WEIGHT_FILES", _two("0" * 64)[:1])
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        weights.download_missing(tmp_path, report=lambda _line: None)
    assert list(tmp_path.iterdir()) == []


def test_load_world_never_downloads_unless_asked(
    tmp_path: Path, urlopen: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without download=True a missing file is the old offline error and no request is made."""
    monkeypatch.setattr(detect, "MODELS_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="yolov8s-worldv2"):
        detect._load_world()
    assert urlopen == []


def test_load_world_offline_download_is_file_not_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With download=True but no network, the caller still gets FileNotFoundError naming the file."""

    def offline(request, timeout: float = 0):  # noqa: ANN001  # urllib signature.
        """Fail like a machine without internet access."""
        raise urllib.error.URLError("no network")

    monkeypatch.setattr(detect, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(weights.urllib.request, "urlopen", offline)
    with pytest.raises(FileNotFoundError, match="automatic download failed") as error:
        detect._load_world(download=True)
    assert "yolov8s-worldv2.pt" in str(error.value)
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []  # No partial files.

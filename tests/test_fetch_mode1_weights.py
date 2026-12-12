"""Tests for ``scripts/fetch_mode1_weights.py`` without network access (urlopen is replaced by a fake).

Covers: a verified download lands in place and is reused; a wrong digest never becomes a model file;
``--check`` never downloads and reports failure; an existing wrong file is reported and never overwritten;
missing packages fail the check.
"""

from __future__ import annotations  # Forward references in annotations.

import hashlib  # Expected digests of the fake payloads.
import io  # In-memory fake HTTP response body.
from pathlib import Path  # tmp_path handling.
import sys  # sys.path bootstrap for `scripts.*`.

import pytest  # tmp_path, monkeypatch, capsys.

_ROOT = Path(__file__).resolve().parents[1]  # Repository root.
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import scripts.fetch_mode1_weights as fw  # noqa: E402  # Module under test.
from findsee.mode1.weights import WeightFile  # noqa: E402  # Descriptor type for patched weight lists.

PAYLOAD = b"fake weights"  # Body every fake download returns.
GOOD = hashlib.sha256(PAYLOAD).hexdigest()  # Digest that matches PAYLOAD.
ONE = (WeightFile("a.pt", "https://example.invalid/a.pt", GOOD, len(PAYLOAD)),)  # One matching weight.


class _FakeResponse(io.BytesIO):
    """Minimal stand-in for urlopen's response: readable bytes, headers and a context manager."""

    def __init__(self, body: bytes) -> None:
        """Serve ``body`` with a matching Content-Length header."""
        super().__init__(body)
        self.headers = {"Content-Length": str(len(body))}


@pytest.fixture()
def fake_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """Point the script at ``tmp_path``, mark all packages present and count urlopen calls."""
    calls: list[str] = []  # URLs requested.

    def fake_urlopen(request, timeout: float = 0):  # noqa: ANN001  # urllib signature.
        """Return PAYLOAD for any URL and record the call."""
        calls.append(request.full_url)
        return _FakeResponse(PAYLOAD)

    monkeypatch.setattr(fw, "ROOT", tmp_path)
    monkeypatch.setattr(fw.weights.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(fw, "PACKAGES", (("sys", "builtin"),))  # Always importable.
    return {"models": tmp_path / "models", "calls": calls}


def test_download_verified_into_place(fake_env: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """A payload with the expected digest is written to the weight path; a rerun downloads nothing."""
    monkeypatch.setattr(fw.weights, "WEIGHT_FILES", ONE)
    assert fw.main([]) == 0
    assert (fake_env["models"] / "a.pt").read_bytes() == PAYLOAD
    assert fw.main([]) == 0 and len(fake_env["calls"]) == 1  # Existing verified file is reused.
    assert [p.name for p in fake_env["models"].iterdir()] == ["a.pt"]  # No .part leftovers.


def test_wrong_digest_never_becomes_a_model(fake_env: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    """A download whose SHA-256 differs is discarded and the run fails."""
    monkeypatch.setattr(fw.weights, "WEIGHT_FILES", (ONE[0]._replace(sha256="0" * 64),))
    assert fw.main([]) == 1
    assert list(fake_env["models"].iterdir()) == []


def test_check_only_never_downloads(fake_env: dict, monkeypatch: pytest.MonkeyPatch,
                                    capsys: pytest.CaptureFixture[str]) -> None:
    """--check reports a missing file and exits 1 without any request."""
    monkeypatch.setattr(fw.weights, "WEIGHT_FILES", ONE)
    assert fw.main(["--check"]) == 1
    assert fake_env["calls"] == [] and "MISSING models/a.pt" in capsys.readouterr().out


def test_existing_wrong_file_is_kept(fake_env: dict, monkeypatch: pytest.MonkeyPatch,
                                     capsys: pytest.CaptureFixture[str]) -> None:
    """A member's file with another digest is reported, never overwritten or deleted."""
    target = fake_env["models"] / "a.pt"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"other")
    monkeypatch.setattr(fw.weights, "WEIGHT_FILES", ONE)
    assert fw.main([]) == 1
    assert target.read_bytes() == b"other" and fake_env["calls"] == []
    assert "WRONG" in capsys.readouterr().out


def test_missing_package_fails(fake_env: dict, monkeypatch: pytest.MonkeyPatch,
                               capsys: pytest.CaptureFixture[str]) -> None:
    """An absent detector package makes the check fail with its install hint."""
    monkeypatch.setattr(fw.weights, "WEIGHT_FILES", ())
    monkeypatch.setattr(fw, "PACKAGES", (("findsee_no_such_module_xyz", "pip install it"),))
    assert fw.main(["--check"]) == 1
    assert "MISSING package findsee_no_such_module_xyz" in capsys.readouterr().out

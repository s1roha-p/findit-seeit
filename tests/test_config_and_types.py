"""Check the frozen Round 8 configuration and value-type interfaces."""

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone, tzinfo
from pathlib import Path
import subprocess
from types import MappingProxyType

import pytest

from findsee import config
from findsee import types as shared_types
from findsee.mode2.presets import PRESETS
from findsee.types import Detection, Preset, Query, Sighting, Snapshot, Transcript

# Canonical labels are in work-split order. Escapes retain ASCII source.
READING_GLASSES = "\u8001\u82b1\u773c\u93e1"
MEDICINE_BAG = "\u85e5\u888b"
REMOTE = "\u9059\u63a7\u5668"
KEYS = "\u9470\u5319"
WALLET = "\u9322\u5305"
PHONE = "\u624b\u6a5f"
CUP = "\u676f\u5b50"
TARGETS = (READING_GLASSES, MEDICINE_BAG, REMOTE, KEYS, WALLET, PHONE, CUP)

# The synthetic snapshot has a fixed UTC timestamp and needs no image on disk.
TAKEN_AT = datetime(2026, 12, 1, 9, 51, tzinfo=timezone.utc)


class _OffsetlessTimezone(tzinfo):
    """Represent a tzinfo object that supplies no UTC offset."""

    def utcoffset(self, value: datetime | None) -> None:
        """Leave the datetime naive even when it carries this tzinfo."""
        return None


@pytest.fixture
def snapshot() -> Snapshot:
    """Use a relative path for a synthetic snapshot with no file I/O."""
    return Snapshot(Path("demo.jpg"), TAKEN_AT, "desk", "demo-camera")


@pytest.fixture
def detection() -> Detection:
    """Use a unit-confidence box extending past the left edge of a frame."""
    return Detection(MEDICINE_BAG, 1.0, (-3, 2, 10, 12))


def test_type_exports() -> None:
    """Match the public shared types and retained preset exports."""
    assert shared_types.__all__ == [
        "DENOISE_METHODS", "DISPLAY_MODES", "Detection", "Preset",
        "Query", "Sighting", "Snapshot", "Transcript",
    ]


def test_existing_preset_defaults_and_validation() -> None:
    """Keep registered presets compatible with validated, frozen Preset values."""
    assert set(PRESETS) == {"cataract", "amd"}
    # Capture one reference setting from both existing presets.
    assert PRESETS["cataract"].zoom == 2.0
    assert PRESETS["amd"].denoise == "median"
    # The named AMD preset still exposes the shared class and validates replacements.
    amd = PRESETS["amd"]
    assert isinstance(amd, Preset)
    assert replace(amd, zoom=2.0).zoom == 2.0
    assert amd.zoom == 3.0
    with pytest.raises(ValueError):
        replace(amd, zoom=0.5)
    with pytest.raises(FrozenInstanceError):
        amd.zoom = 2.0


def test_snapshot_fields(snapshot: Snapshot) -> None:
    """Keep the provided path, capture timestamp and camera metadata."""
    assert (snapshot.path, snapshot.taken_at) == (Path("demo.jpg"), TAKEN_AT)
    assert (snapshot.location, snapshot.camera_id) == ("desk", "demo-camera")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("path", "demo.jpg"),  # A path-like string does not satisfy the Path contract.
        ("path", None),
        ("taken_at", "2026-12-01"),
        ("taken_at", TAKEN_AT.replace(tzinfo=None)),
        ("taken_at", TAKEN_AT.replace(tzinfo=_OffsetlessTimezone())),
        ("location", " \t"),
        ("location", None),
        ("camera_id", ""),
        ("camera_id", 1),
    ],
)
def test_snapshot_rejects_invalid_field(snapshot: Snapshot, field: str, value: object) -> None:
    """Exercise each invalid field with the other fields valid."""
    with pytest.raises(ValueError):
        replace(snapshot, **{field: value})


@pytest.mark.parametrize("score", [0.0, 1.0])
def test_detection_accepts_score_boundaries(detection: Detection, score: float) -> None:
    """Both endpoints are valid and signed source coordinates are preserved."""
    boundary = replace(detection, score=score)
    assert (boundary.label, boundary.score, boundary.box) == (MEDICINE_BAG, score, (-3, 2, 10, 12))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("label", " "),
        ("label", 7),
        ("score", -0.01),
        ("score", 1.01),
        ("score", float("nan")),
        ("score", float("inf")),
        ("score", True),
        ("score", "0.5"),
        ("box", [1, 1, 8, 8]),  # A four-element sequence must still be a tuple.
        ("box", (1, 1, 8)),
        ("box", (False, 1, 8, 8)),
        ("box", (1.0, 1, 8, 8)),
        ("box", (1, 1, 1, 8)),  # Width must be strictly positive.
        ("box", (8, 1, 1, 8)),
        ("box", (1, 8, 8, 8)),  # Height must also be strictly positive.
        ("box", (1, 8, 8, 1)),
    ],
)
def test_detection_rejects_invalid_field(detection: Detection, field: str, value: object) -> None:
    """Reject malformed boxes and invalid scores at construction."""
    with pytest.raises(ValueError):
        replace(detection, **{field: value})


def test_sighting_requires_typed_snapshot_and_detection(snapshot: Snapshot, detection: Detection) -> None:
    """Hold the two typed constituents and reject substitutions of the wrong type."""
    sighting = Sighting(snapshot, detection)
    assert sighting.snapshot == snapshot
    assert sighting.detection == detection
    with pytest.raises(ValueError):
        Sighting(detection, detection)
    with pytest.raises(ValueError):
        Sighting(snapshot, snapshot)


def test_transcript_accepts_silence_and_duration_seconds() -> None:
    """Keep silence and the exact language and timing defaults."""
    assert Transcript("") == Transcript("", language="zh", audio_seconds=0.0, asr_seconds=0.0)
    # A non-default language and distinct durations catch swapped values.
    spoken = Transcript("demo", "en", 1.25, 0.5)
    assert (spoken.text, spoken.language) == ("demo", "en")
    assert (spoken.audio_seconds, spoken.asr_seconds) == (1.25, 0.5)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("text", None),
        ("language", " \t"),
        ("language", None),
        ("audio_seconds", -0.1),
        ("audio_seconds", False),
        ("audio_seconds", float("inf")),
        ("asr_seconds", -0.1),
        ("asr_seconds", float("nan")),
        ("asr_seconds", "-0.1"),
    ],
)
def test_transcript_rejects_invalid_field(field: str, value: object) -> None:
    """Require strings and finite, nonnegative timing values in seconds."""
    with pytest.raises(ValueError):
        replace(Transcript("demo"), **{field: value})


def test_query_allows_unmatched_and_preserves_text() -> None:
    """Represent no canonical item while preserving the original request."""
    raw_text = "  show my glasses  "
    unmatched = Query(None, "")
    matched = Query(READING_GLASSES, raw_text)
    assert (unmatched.item, unmatched.raw_text) == (None, "")
    assert (matched.item, matched.raw_text) == (READING_GLASSES, raw_text)


@pytest.mark.parametrize(("item", "text"), [("", "a"), (" \t", "a"), (1, "a"), (None, None)])
def test_query_rejects_invalid_field(item: object, text: object) -> None:
    """Reject blank or wrong-type item values and non-string raw text."""
    with pytest.raises(ValueError):
        Query(item, text)


def test_shared_records_are_frozen(snapshot: Snapshot, detection: Detection) -> None:
    """Verify an actual field assignment fails on each of the five records."""
    # Assign an existing field to its current value to isolate the frozen check.
    record_fields = (
        (snapshot, "location"),
        (detection, "score"),
        (Sighting(snapshot, detection), "snapshot"),
        (Transcript(""), "text"),
        (Query(None, ""), "item"),
    )
    for record, field in record_fields:
        with pytest.raises(FrozenInstanceError):
            setattr(record, field, getattr(record, field))


def test_config_exports_and_defaults() -> None:
    """Pin the public configuration surface and baseline numeric settings."""
    assert config.__all__ == [
        "CACHE_DIR", "DATA_DIR", "DEFAULT_DETECTION_SCORE_THRESHOLD", "DEFAULT_RETENTION_HOURS",
        "DEFAULT_SNAPSHOT_CADENCE_SECONDS", "ENV_VAR_NAMES", "ITEM_SYNONYMS", "MANIFESTS_DIR",
        "MODELS_DIR", "PRESETS_FILE", "PRIVATE_DATA_DIR", "RAW_DATA_DIR", "REPO_ROOT",
        "RUNTIME_DATA_DIR", "SNAPSHOTS_DIR", "TARGET_ITEMS", "ensure_safe_derived_output",
        "get_data_dir", "get_manifests_dir", "get_presets_file", "get_private_data_dir",
        "get_raw_data_dir", "get_runtime_data_dir", "get_snapshots_dir",
    ]
    assert config.DEFAULT_DETECTION_SCORE_THRESHOLD == 0.30
    assert config.DEFAULT_RETENTION_HOURS == 24  # Hours.
    assert config.DEFAULT_SNAPSHOT_CADENCE_SECONDS == 300  # Seconds.
    # Compare names only. The test never looks up credential values.
    assert config.ENV_VAR_NAMES == (
        "FINDSEE_VLM_PROVIDER", "FINDSEE_VLM_MODEL", "GEMINI_API_KEY", "OPENAI_API_KEY",
        "FINDSEE_DATA_DIR", "HF_HOME", "TORCH_HOME", "PADDLE_PDX_CACHE_HOME",
    )


def test_config_paths() -> None:
    """Anchor default paths to the checkout independently of the data override."""
    root = Path(__file__).resolve().parents[1]
    data = root / "data"
    assert config.REPO_ROOT == root
    assert config.DATA_DIR == data
    assert config.RAW_DATA_DIR == data / "raw"
    assert config.RUNTIME_DATA_DIR == data / "runtime"
    assert config.SNAPSHOTS_DIR == data / "runtime" / "snapshots"
    assert config.MANIFESTS_DIR == data / "manifests"
    assert config.PRIVATE_DATA_DIR == data / "private"
    assert config.PRESETS_FILE == data / "presets.json"
    assert config.MODELS_DIR == root / "models"
    assert config.CACHE_DIR == root / ".cache"


def test_config_canonical_items_and_synonyms() -> None:
    """Require the frozen item order, aliases and a read-only map."""
    assert config.TARGET_ITEMS == TARGETS
    aliases = config.ITEM_SYNONYMS
    assert isinstance(aliases, MappingProxyType)
    assert all(aliases[label] == label for label in TARGETS)
    assert set(aliases.values()) <= set(TARGETS)
    # Cover every frozen local synonym and English alias by its canonical label.
    expected = {
        "\u773c\u93e1": READING_GLASSES,
        "\u85e5": MEDICINE_BAG,
        "\u85e5\u5305": MEDICINE_BAG,
        "\u85e5\u55ae": MEDICINE_BAG,
        "\u9059\u63a7": REMOTE,
        "\u76ae\u593e": WALLET,
        "\u6c34\u676f": CUP,
        "glasses": READING_GLASSES,
        "reading glasses": READING_GLASSES,
        "medicine": MEDICINE_BAG,
        "drug bag": MEDICINE_BAG,
        "remote": REMOTE,
        "keys": KEYS,
        "key": KEYS,
        "wallet": WALLET,
        "phone": PHONE,
        "cup": CUP,
    }
    assert all(aliases[alias] == label for alias, label in expected.items())
    with pytest.raises(TypeError):
        aliases["demo-only"] = CUP


def test_get_data_dir_uses_only_trimmed_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve the one supported override at call time without creating a path."""
    monkeypatch.delenv("FINDSEE_DATA_DIR", raising=False)
    assert config.get_data_dir() == config.DATA_DIR
    monkeypatch.setenv("FINDSEE_DATA_DIR", " \t ")
    assert config.get_data_dir() == config.DATA_DIR
    # Relative paths stay relative after trimming whitespace.
    monkeypatch.setenv("FINDSEE_DATA_DIR", "  demo_data/subdir  ")
    assert config.get_data_dir() == Path("demo_data") / "subdir"
    assert config.DATA_DIR == config.REPO_ROOT / "data"


def test_config_derived_path_helpers_follow_findsee_data_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Derive every data subpath dynamically from FINDSEE_DATA_DIR while keeping constants fixed."""
    # Unset override resolves each helper to the default DATA_DIR subpath.
    monkeypatch.delenv("FINDSEE_DATA_DIR", raising=False)
    assert config.get_raw_data_dir() == config.DATA_DIR / "raw"
    assert config.get_runtime_data_dir() == config.DATA_DIR / "runtime"
    assert config.get_snapshots_dir() == config.DATA_DIR / "runtime" / "snapshots"
    assert config.get_manifests_dir() == config.DATA_DIR / "manifests"
    assert config.get_private_data_dir() == config.DATA_DIR / "private"
    assert config.get_presets_file() == config.DATA_DIR / "presets.json"

    # Overridden data dir redirects every runtime helper uniformly (A-015).
    custom_root = tmp_path / "custom_data"
    monkeypatch.setenv("FINDSEE_DATA_DIR", f"  {custom_root}  ")
    assert config.get_raw_data_dir() == custom_root / "raw"
    assert config.get_runtime_data_dir() == custom_root / "runtime"
    assert config.get_snapshots_dir() == custom_root / "runtime" / "snapshots"
    assert config.get_manifests_dir() == custom_root / "manifests"
    assert config.get_private_data_dir() == custom_root / "private"
    assert config.get_presets_file() == custom_root / "presets.json"
    # Module-level constants remain anchored at the repository root.
    assert config.DATA_DIR == config.REPO_ROOT / "data"


def test_ensure_safe_derived_output_blocks_tracked_paths_and_allows_private(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Refuse tracked or non-private repo outputs for data/raw/ inputs while allowing data/private/."""
    # Initialize an isolated temporary git repository with .gitignore matching project data rules.
    repo = tmp_path / "repo"
    (repo / "data" / "raw" / "s01").mkdir(parents=True)
    (repo / "data" / "private").mkdir(parents=True)
    (repo / "work" / "evidence").mkdir(parents=True)
    (repo / ".gitignore").write_text("data/raw/\ndata/runtime/\ndata/private/\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)

    raw_photo = repo / "data" / "raw" / "s01" / "bag.png"
    raw_photo.write_bytes(b"png")

    monkeypatch.setenv("FINDSEE_DATA_DIR", str(repo / "data"))
    # Tracked evidence path inside repo must be refused for raw inputs (A-007).
    with pytest.raises(ValueError, match="data/private"):
        config.ensure_safe_derived_output(
            raw_photo, repo / "work" / "evidence" / "grid.png", repo_root=repo
        )
    # Non-private data/ manifests path must also be refused.
    with pytest.raises(ValueError, match="data/private"):
        config.ensure_safe_derived_output(
            raw_photo, repo / "data" / "manifests" / "leak.png", repo_root=repo
        )
    # Git-ignored data/private/ destination is explicitly allowed.
    config.ensure_safe_derived_output(
        raw_photo, repo / "data" / "private" / "grid.png", repo_root=repo
    )
    # Non-raw input may write into tracked repo folders normally.
    fixture_img = repo / "work" / "evidence" / "synth.png"
    config.ensure_safe_derived_output(
        fixture_img, repo / "work" / "evidence" / "grid.png", repo_root=repo
    )

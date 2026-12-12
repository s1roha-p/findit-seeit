"""Blind contract tests for immutable evaluation result records."""

# The test clock uses explicit UTC offsets and the wall clock for default IDs.
from datetime import datetime, timedelta, timezone
# The path type identifies the default location without touching its contents.
from pathlib import Path
# The standard decoder verifies the on-disk JSON independently of load_record.
import json
import subprocess  # Create isolated temporary git checkouts for A-003 provenance tests.

# Pytest supplies parametrization, exception checks, and isolated directories.
import pytest

# Import only public result-record APIs.
from eval.records import (
    DEFAULT_RESULTS_DIR,
    REQUIRED_RECORD_FIELDS,
    VALID_PARTS,
    VALID_TIERS,
    file_sha256,
    get_git_blob_sha,
    get_git_revision,
    load_record,
    make_record_id,
    validate_record,
    write_record,
)

# Freeze the required schema independently so an omitted field cannot hide itself.
REQUIRED_FIELDS = (
    "id", "part", "tier", "git_commit", "machine", "environment",
    "dataset", "config", "metrics", "runs", "limitations", "command",
)


# Each test receives an independent, fully valid synthetic record.
@pytest.fixture
def record():
    """Provide a serializable Part C record with nested data and a null metric."""
    # Use fixture identifiers, Traditional Chinese text, and no real measurements.
    return {
        "id": "20261205T101500Z_C_mode2-ocr",
        "part": "C",
        "tier": "E1",
        "git_commit": "0123456",
        "machine": "synthetic-machine",
        "environment": "synthetic-environment",
        "dataset": {"split": "dev", "size": 1},
        "config": {"label": "\u6e2c\u8a66"},
        "metrics": {"cer": None},
        "runs": 1,
        "limitations": "Synthetic record fixture",
        "command": "fixture-command",
    }


def test_record_schema_constants():
    """Expose the schema, accepted values, and default directory as values."""
    # Derive the repository root from this file's known location.
    root = Path(__file__).resolve().parents[2]
    # Inspect only the path value; all writes explicitly use tmp_path.
    assert isinstance(DEFAULT_RESULTS_DIR, Path)
    assert DEFAULT_RESULTS_DIR == root / "work" / "results"
    # Check the documented tuples directly.
    assert REQUIRED_RECORD_FIELDS == REQUIRED_FIELDS
    assert VALID_PARTS == ("A", "B", "C", "D")
    assert VALID_TIERS == ("E0", "E1", "E2")


# Exercise both supported representations of a path to the same byte fixture.
@pytest.mark.parametrize("path_type", [Path, str], ids=["path", "string"])
def test_file_sha256(tmp_path, path_type):
    """Hash exact file bytes and raise FileNotFoundError for a missing path."""
    # The SHA-256 of the three ASCII bytes abc is a published test vector.
    fixture_path = tmp_path / "bytes.bin"
    fixture_path.write_bytes(b"abc")
    assert file_sha256(path_type(fixture_path)) == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )
    # The sibling path is absent because only the fixture above was created.
    with pytest.raises(FileNotFoundError):
        file_sha256(path_type(tmp_path / "missing.bin"))


def test_make_record_id_converts_aware_time_to_utc():
    """Convert a positive timezone offset across a UTC date boundary."""
    # UTC+08 local wall time corresponds to the prior date at UTC.
    local_zone = timezone(timedelta(hours=8))
    # Include fractional seconds to exercise the identifier's second precision.
    local_time = datetime(2026, 12, 6, 1, 2, 3, 456789, tzinfo=local_zone)
    # Check UTC date, second precision, part, and accepted punctuation in the slug.
    assert make_record_id("C", "mode2-ocr_v1", utc_now=local_time) == (
        "20261205T170203Z_C_mode2-ocr_v1"
    )


def test_make_record_id_uses_current_utc_when_omitted():
    """Check the generated UTC timestamp within a whole-second clock interval."""
    # Bracket ID generation with UTC readings at the identifier's precision.
    earliest = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    record_id = make_record_id("A", "0")
    latest = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    # The timestamp and suffix have fixed widths at second precision.
    timestamp, part, slug = record_id.split("_")
    assert part == "A" and slug == "0"
    # Parse the timestamp and enforce canonical zero padding and UTC notation.
    parsed = datetime.strptime(timestamp, "%Y%m%dT%H%M%SZ")
    assert timestamp == parsed.strftime("%Y%m%dT%H%M%SZ")
    assert earliest <= timestamp <= latest


# Each row changes only part or slug while supplying an aware UTC time.
@pytest.mark.parametrize(
    "part,slug",
    [("X", "valid"), ("C", ""), ("C", "-start"), ("C", "_start"),
     ("C", "Upper"), ("C", "two words"), ("C", "slash/name"), ("C", 7)],
)
def test_make_record_id_rejects_invalid_part_or_slug(part, slug):
    """Reject unsupported parts and slugs outside the filename grammar."""
    # A valid aware time isolates invalid identifier arguments.
    with pytest.raises(ValueError):
        make_record_id(part, slug, utc_now=datetime(2026, 12, 5, tzinfo=timezone.utc))


def test_make_record_id_rejects_naive_datetime():
    """Require an explicit timezone on a caller-supplied clock value."""
    # Valid part and slug isolate the missing timezone.
    with pytest.raises(ValueError):
        make_record_id("C", "valid", utc_now=datetime(2026, 12, 5))


# Remove one independently specified required field from a valid fixture.
@pytest.mark.parametrize("field", REQUIRED_FIELDS)
def test_validate_record_rejects_each_missing_field(record, field):
    """Require every field from the frozen schema."""
    # All remaining fields retain their valid values.
    del record[field]
    # The missing field itself is sufficient to invalidate the record.
    with pytest.raises(ValueError):
        validate_record(record)


# Cover all three valid tiers while exercising the accepted null metric.
@pytest.mark.parametrize("tier", ["E0", "E1", "E2"])
def test_validate_record_accepts_valid_tiers_and_null(record, tier):
    """Accept a complete record with a null metric and a valid tier."""
    # Preserve a valid ID and the one-run boundary.
    record["tier"] = tier
    assert validate_record(record) is None


# Each row substitutes one invalid value in the valid record fixture.
@pytest.mark.parametrize(
    "field,value",
    [
        pytest.param("part", "X", id="part"),
        pytest.param("tier", "E3", id="tier"),
        pytest.param("id", 123, id="id-type"),
        pytest.param("id", "20261205T101500_C_mode2-ocr", id="id-format"),
        pytest.param("id", "20261205T101500Z_D_mode2-ocr", id="id-part-mismatch"),
        pytest.param("runs", False, id="runs-false"),
        pytest.param("runs", True, id="runs-true"),
        pytest.param("runs", 0, id="runs-zero"),
        pytest.param("runs", 1.0, id="runs-float"),
        pytest.param("dataset", [], id="dataset-type"),
        pytest.param("config", [], id="config-type"),
        pytest.param("metrics", [], id="metrics-type"),
        pytest.param("git_commit", "", id="commit-empty"),
        pytest.param("git_commit", 1, id="commit-type"),
        pytest.param("machine", " \t", id="machine-blank"),
        pytest.param("machine", 1, id="machine-type"),
        pytest.param("environment", " \t", id="environment-blank"),
        pytest.param("environment", 1, id="environment-type"),
        pytest.param("limitations", " \t", id="limitations-blank"),
        pytest.param("limitations", 1, id="limitations-type"),
        pytest.param("command", " \t", id="command-blank"),
        pytest.param("command", 1, id="command-type"),
    ],
)
def test_validate_record_rejects_invalid_field(record, field, value):
    """Reject values that violate the selected field's contract."""
    # Exactly one field replacement avoids depending on validation ordering.
    record[field] = value
    with pytest.raises(ValueError):
        validate_record(record)


# Test each non-finite value inside a nested but otherwise JSON-shaped object.
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_validate_record_rejects_nested_nonfinite_values(record, value):
    """Reject NaN and both signs of infinity anywhere in the record."""
    # Nest beneath a mapping and list to catch shallow checks.
    record["metrics"] = {"samples": [{"cer": value}]}
    with pytest.raises(ValueError):
        validate_record(record)


def test_write_record_validates_before_creating_file(record, tmp_path):
    """Fail validation before any result file is created."""
    # Retain a valid ID so a premature write would have a usable target.
    record["runs"] = 0
    with pytest.raises(ValueError):
        write_record(record, results_dir=tmp_path)
    # A validation failure leaves the initially empty fixture directory empty.
    assert not list(tmp_path.iterdir())


# Exercise each path representation for both writing and reading.
@pytest.mark.parametrize("path_type", [Path, str], ids=["path", "string"])
def test_write_and_load_record_roundtrip(record, tmp_path, path_type):
    """Create the directory and round-trip ASCII-escaped UTF-8 JSON."""
    # The destination starts absent and stays under the isolated pytest path.
    results_dir = tmp_path / "new-results"
    path = write_record(record, results_dir=path_type(results_dir))
    # Verify public return type, record-derived filename, and exact destination.
    assert isinstance(path, Path)
    assert path == results_dir / f"{record['id']}.json"
    # Check bytes for ASCII escaping and a final newline, then decode as UTF-8.
    raw = path.read_bytes()
    assert raw.isascii()
    assert raw.endswith(b"\n")
    assert json.loads(raw.decode("utf-8")) == record
    # Public load must return a parsed dictionary with the original content.
    loaded = load_record(path_type(path))
    assert isinstance(loaded, dict)
    assert loaded == record


def test_load_record_accepts_unescaped_utf8(tmp_path):
    """Read directly authored UTF-8 JSON with a non-ASCII string."""
    # The unescaped fixture distinguishes UTF-8 decoding from ASCII decoding.
    expected = {"label": "\u6e2c\u8a66"}
    path = tmp_path / "utf8.json"
    path.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8")
    # Loading returns the parsed object even without calling the writer.
    assert load_record(path) == expected


def test_write_record_refuses_to_replace_existing_bytes(record, tmp_path):
    """Reject a second valid write to the same ID and preserve original bytes."""
    # Save the original file and byte sequence as immutability evidence.
    path = write_record(record, results_dir=tmp_path)
    original = path.read_bytes()
    # Change a valid field without changing the target filename.
    record["command"] = "different-fixture-command"
    with pytest.raises(FileExistsError):
        write_record(record, results_dir=tmp_path)
    # Compare raw bytes so a rewritten file cannot pass a value-only check.
    assert path.read_bytes() == original


def test_git_provenance_helpers_detect_dirty_and_uncommitted_files(tmp_path):
    """Return clean SHA on committed trees and '+dirty' / None on modified or untracked files (A-003)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)

    # Commit one tracked manifest file so HEAD exists and the tree is initially clean.
    tracked = repo / "manifest.csv"
    tracked.write_text("file\n", encoding="utf-8")
    subprocess.run(["git", "add", "manifest.csv"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=repo, check=True)

    clean_rev = get_git_revision(repo)
    assert len(clean_rev) == 40 and not clean_rev.endswith("+dirty")
    blob_sha = get_git_blob_sha(tracked, repo_root=repo)
    assert blob_sha is not None and len(blob_sha) == 40

    # Untracked file inside repo returns None blob SHA and marks the tree '+dirty'.
    untracked = repo / "untracked.csv"
    untracked.write_text("file\n", encoding="utf-8")
    assert get_git_revision(repo) == f"{clean_rev}+dirty"
    assert get_git_blob_sha(untracked, repo_root=repo) is None
    untracked.unlink()

    # Modifying the tracked file marks the working tree '+dirty' and invalidates its HEAD blob match.
    tracked.write_text("file\nrow\n", encoding="utf-8")
    assert get_git_revision(repo) == f"{clean_rev}+dirty"
    assert get_git_blob_sha(tracked, repo_root=repo) is None

    # Non-repo directories degrade cleanly to "unknown" and None.
    non_repo = tmp_path / "plain"
    non_repo.mkdir()
    assert get_git_revision(non_repo) == "unknown"
    assert get_git_blob_sha(non_repo / "x.csv", repo_root=non_repo) is None


@pytest.mark.parametrize("bad_commit", ["unknown", "0123456+dirty"])
def test_validate_record_rejects_dirty_or_unknown_commit_at_e2_only(record, bad_commit):
    """Confirmatory E2 records reject '+dirty' and 'unknown' commits while E0/E1 permit them."""
    record["git_commit"] = bad_commit
    record["tier"] = "E1"
    validate_record(record)
    record["tier"] = "E0"
    validate_record(record)
    record["tier"] = "E2"
    with pytest.raises(ValueError, match="clean committed"):
        validate_record(record)

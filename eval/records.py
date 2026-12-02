"""Immutable evaluation result record helpers for ``work/results/`` (Part D harness).

Interface (frozen): ``work/gemini-main/C-20261129T1535Z-gemini-5c9e/LANES.md`` section 1.
Protocol reference: ``docs/project/EVALUATION_PROTOCOL.md`` section 4.

Every evaluation run writes one JSON record named ``<UTC stamp>_<part>_<slug>.json`` under ``work/results/``.
Records are validated before any filesystem touch and written with exclusive creation (``"x"``) so existing
records can never be overwritten.
"""

from __future__ import annotations

from collections.abc import Mapping  # abstract mapping check for record and nested dict fields
from datetime import datetime, timezone  # UTC timestamp generation and timezone-awareness checks
import hashlib  # streaming SHA-256 digest computation
import json  # strict JSON serialization (allow_nan=False, ensure_ascii=True)
import pathlib  # cross-platform filesystem paths
import re  # strict slug and record ID validation patterns
import subprocess  # read-only git HEAD, cleanliness, and blob SHA queries

# Public API exported by ``from eval.records import *``.
__all__ = [
    "DEFAULT_RESULTS_DIR",
    "REQUIRED_RECORD_FIELDS",
    "VALID_PARTS",
    "VALID_TIERS",
    "file_sha256",
    "get_git_blob_sha",
    "get_git_revision",
    "load_record",
    "make_record_id",
    "validate_record",
    "write_record",
]

# Repository root inferred from this file's location (``<repo_root>/eval/records.py``).
_REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parent.parent

# Default directory where immutable JSON evaluation records are stored.
DEFAULT_RESULTS_DIR: pathlib.Path = _REPO_ROOT / "work" / "results"

# Required top-level keys for every evaluation record (``docs/project/EVALUATION_PROTOCOL.md`` section 4).
REQUIRED_RECORD_FIELDS: tuple[str, ...] = (
    "id",
    "part",
    "tier",
    "git_commit",
    "machine",
    "environment",
    "dataset",
    "config",
    "metrics",
    "runs",
    "limitations",
    "command",
)

# Valid project part identifiers (Parts A, B, C, D).
VALID_PARTS: tuple[str, ...] = ("A", "B", "C", "D")

# Valid evaluation evidence tiers (E0 = runs, E1 = dev set, E2 = frozen test set).
VALID_TIERS: tuple[str, ...] = ("E0", "E1", "E2")

# Top-level fields that must be Mapping instances (JSON objects).
_MAPPING_FIELDS: tuple[str, ...] = ("dataset", "config", "metrics")

# Top-level fields that must be non-empty, non-whitespace-only strings.
_NON_EMPTY_STR_FIELDS: tuple[str, ...] = (
    "git_commit",
    "machine",
    "environment",
    "limitations",
    "command",
)

# Streaming read chunk size in bytes (64 KiB) for file_sha256.
_HASH_CHUNK_BYTES: int = 65536

# Slug pattern: lowercase ASCII alphanumeric start followed by lowercase alphanumeric, underscore, or hyphen.
_SLUG_RE: re.Pattern[str] = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

# Full record ID pattern: UTC stamp + single part letter (captured in group 1) + slug.
_ID_RE: re.Pattern[str] = re.compile(
    r"^[0-9]{8}T[0-9]{6}Z_([ABCD])_[a-z0-9][a-z0-9_-]*$"
)


def file_sha256(path: pathlib.Path | str) -> str:
    """Compute the lowercase 64-character hexadecimal SHA-256 digest of a file's bytes.

    Args:
        path: path to an existing file on disk.

    Returns:
        64-character lowercase hex SHA-256 digest string.

    Raises:
        FileNotFoundError: ``path`` does not exist.
        OSError: the file cannot be opened or read.
    """
    # Normalize str or Path to a pathlib.Path object.
    file_path = pathlib.Path(path)
    # Streaming SHA-256 hasher avoids loading large manifests or media files into memory at once.
    digest = hashlib.sha256()
    # Read raw bytes in fixed-size chunks until EOF.
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(_HASH_CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
    # Return lowercase 64-character hexadecimal representation.
    return digest.hexdigest()


def get_git_revision(repo_root: pathlib.Path | str | None = None) -> str:
    """Return ``<sha>`` on a clean git tree, ``<sha>+dirty`` when uncommitted changes exist, or ``"unknown"``.

    Args:
        repo_root: repository directory to inspect (defaults to ``_REPO_ROOT``).

    Returns:
        Full HEAD commit SHA (appended with ``"+dirty"`` if ``git status --porcelain`` is non-empty
        or fails), or ``"unknown"`` when ``git rev-parse HEAD`` cannot resolve a commit.
    """
    # Resolve target git checkout directory once for both read-only git queries.
    root: pathlib.Path = _REPO_ROOT if repo_root is None else pathlib.Path(repo_root)
    try:
        head_proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"

    sha: str = head_proc.stdout.strip()
    if not sha:
        return "unknown"

    # Check working tree cleanliness (modified, staged, or untracked non-ignored files).
    try:
        status_proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return f"{sha}+dirty"

    if status_proc.returncode != 0 or status_proc.stdout.strip():
        return f"{sha}+dirty"
    return sha


def get_git_blob_sha(
    path: pathlib.Path | str,
    repo_root: pathlib.Path | str | None = None,
) -> str | None:
    """Return the committed git blob SHA at ``HEAD`` for ``path``, or ``None`` if uncommitted/dirty.

    Args:
        path: file path to verify against ``HEAD`` in ``repo_root``.
        repo_root: repository directory to inspect (defaults to ``_REPO_ROOT``).

    Returns:
        Lowercase hex git blob SHA if ``path`` is tracked and byte-identical to ``HEAD``, else ``None``.
    """
    # Normalize repository root and candidate file path cleanly.
    root: pathlib.Path = (_REPO_ROOT if repo_root is None else pathlib.Path(repo_root)).resolve()
    target: pathlib.Path = pathlib.Path(path).resolve()
    if not target.is_relative_to(root):
        return None
    rel_posix: str = target.relative_to(root).as_posix()

    try:
        # Step 1: confirm the file is tracked in the git index.
        ls_proc = subprocess.run(
            ["git", "ls-files", "--error-unmatch", "--", rel_posix],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if ls_proc.returncode != 0:
            return None

        # Step 2: confirm the working-tree file has zero uncommitted diffs relative to HEAD.
        diff_proc = subprocess.run(
            ["git", "diff", "--quiet", "HEAD", "--", rel_posix],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if diff_proc.returncode != 0:
            return None

        # Step 3: read the committed object hash at HEAD:<rel_posix>.
        blob_proc = subprocess.run(
            ["git", "rev-parse", f"HEAD:{rel_posix}"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if blob_proc.returncode != 0:
            return None
        blob_sha: str = blob_proc.stdout.strip()
        return blob_sha or None
    except OSError:
        return None


def make_record_id(
    part: str,
    slug: str,
    *,
    utc_now: datetime | None = None,
) -> str:
    """Construct a filesystem-safe UTC evaluation record ID: ``<YYYYMMDDTHHMMSSZ>_<part>_<slug>``.

    Args:
        part: project part identifier; must be one of ``VALID_PARTS``.
        slug: short lowercase descriptor matching ``^[a-z0-9][a-z0-9_-]*$``.
        utc_now: optional timezone-aware ``datetime`` (converted to UTC). Defaults to current UTC time.

    Returns:
        Formatted record ID string (e.g. ``"20261205T101500Z_C_mode2-ocr-cataract"``).

    Raises:
        ValueError: ``part`` is not in ``VALID_PARTS``, ``slug`` does not match the slug regex, or
            ``utc_now`` is timezone-naive.
        TypeError: ``utc_now`` is provided and is not a ``datetime`` instance.
    """
    # Validate part against the allowed tuple of part letters.
    if not isinstance(part, str) or part not in VALID_PARTS:
        raise ValueError(f"part must be one of {VALID_PARTS}; got {part!r}")
    # Validate slug with fullmatch so trailing newlines are rejected.
    if not isinstance(slug, str) or _SLUG_RE.fullmatch(slug) is None:
        raise ValueError(
            f"slug must be a non-empty string matching ^[a-z0-9][a-z0-9_-]*$; got {slug!r}"
        )

    # Resolve timestamp in UTC; reject naive datetimes to prevent local-timezone ambiguity.
    if utc_now is None:
        dt = datetime.now(timezone.utc)
    else:
        if not isinstance(utc_now, datetime):
            raise TypeError(
                f"utc_now must be a datetime or None; got {type(utc_now).__name__}"
            )
        if utc_now.tzinfo is None or utc_now.utcoffset() is None:
            raise ValueError("utc_now must be timezone-aware")
        dt = utc_now.astimezone(timezone.utc)

    # Format as compact ISO-8601 basic UTC stamp + part + slug.
    stamp = dt.strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}_{part}_{slug}"


def _normalize_for_json(value: object) -> object:
    """Recursively convert ``Mapping`` instances into plain ``dict``s for ``json.dumps``.

    Args:
        value: arbitrary Python value nested inside an evaluation record.

    Returns:
        Structure with all ``Mapping`` instances converted to ``dict`` and lists/tuples traversed so
        ``json.dumps(..., allow_nan=False)`` can serialize custom read-only mappings cleanly.
    """
    # Convert any Mapping (such as MappingProxyType) into a plain dict while recursively normalizing values.
    if isinstance(value, Mapping):
        return {key: _normalize_for_json(val) for key, val in value.items()}
    # Traverse lists and tuples recursively so mappings nested inside sequences are also normalized.
    if isinstance(value, list):
        return [_normalize_for_json(item) for item in value]
    if isinstance(value, tuple):
        return [_normalize_for_json(item) for item in value]
    # Leave primitives (str, int, float, bool, None) and unknown objects for json.dumps to validate.
    return value


def validate_record(record: Mapping[str, object]) -> None:
    """Validate an evaluation result record against ``EVALUATION_PROTOCOL.md`` section 4.

    Args:
        record: mapping representing one evaluation run's metadata and metrics.

    Raises:
        TypeError: ``record`` is not a ``Mapping``.
        ValueError: any required field is missing, has an invalid type/format/range, or cannot be
            serialized to strict JSON without ``NaN``/``Infinity``.
    """
    # Top-level container must be a Mapping.
    if not isinstance(record, Mapping):
        raise TypeError(f"record must be a Mapping; got {type(record).__name__}")

    # 1. Presence check for all required protocol fields.
    missing = [field for field in REQUIRED_RECORD_FIELDS if field not in record]
    if missing:
        raise ValueError(f"record is missing required fields: {missing}")

    # 2. Part and tier enumeration checks.
    part = record["part"]
    if not isinstance(part, str) or part not in VALID_PARTS:
        raise ValueError(f"record['part'] must be one of {VALID_PARTS}; got {part!r}")

    tier = record["tier"]
    if not isinstance(tier, str) or tier not in VALID_TIERS:
        raise ValueError(f"record['tier'] must be one of {VALID_TIERS}; got {tier!r}")

    # 3. Record ID syntax and embedded part consistency check.
    record_id = record["id"]
    if not isinstance(record_id, str):
        raise ValueError(f"record['id'] must be a str; got {type(record_id).__name__}")
    id_match = _ID_RE.fullmatch(record_id)
    if id_match is None:
        raise ValueError(
            f"record['id'] must match YYYYMMDDTHHMMSSZ_<part>_<slug>; got {record_id!r}"
        )
    # Group 1 holds the part letter embedded inside the record ID; it must match record["part"].
    if id_match.group(1) != part:
        raise ValueError(
            f"record['id'] part {id_match.group(1)!r} does not match record['part'] {part!r}"
        )

    # 4. Run count must be a positive int (explicitly excluding bool, which is an int subclass in Python).
    runs = record["runs"]
    if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1:
        raise ValueError(f"record['runs'] must be an int >= 1 (not bool); got {runs!r}")

    # 5. Structured object sections must be Mapping instances.
    for field in _MAPPING_FIELDS:
        if not isinstance(record[field], Mapping):
            raise ValueError(
                f"record[{field!r}] must be a Mapping; got {type(record[field]).__name__}"
            )

    # 6. Mandatory descriptive strings must be non-empty after stripping whitespace.
    for field in _NON_EMPTY_STR_FIELDS:
        val = record[field]
        if not isinstance(val, str) or val.strip() == "":
            raise ValueError(
                f"record[{field!r}] must be a non-empty string; got {val!r}"
            )

    # 6b. Confirmatory E2 records require a clean, known git commit (A-003).
    if tier == "E2":
        commit_val = str(record["git_commit"]).strip()
        if commit_val == "unknown" or commit_val.endswith("+dirty"):
            raise ValueError(
                f"E2 record requires a clean committed git_commit (neither 'unknown' nor '+dirty'); "
                f"got {commit_val!r}"
            )

    # 7. Strict JSON serializability check (forbids NaN, Infinity, -Infinity, and non-JSON types; allows None).
    normalized = _normalize_for_json(record)
    try:
        json.dumps(normalized, ensure_ascii=True, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"record is not strictly JSON-serializable (no NaN/Infinity): {exc}"
        ) from exc


def write_record(
    record: Mapping[str, object],
    *,
    results_dir: pathlib.Path | str | None = None,
) -> pathlib.Path:
    """Validate and exclusive-create an immutable JSON evaluation record.

    Args:
        record: evaluation record mapping satisfying ``validate_record``.
        results_dir: destination directory (defaults to ``DEFAULT_RESULTS_DIR``). Created if missing.

    Returns:
        ``pathlib.Path`` pointing to the newly created ``<results_dir>/<record["id"]>.json`` file.

    Raises:
        TypeError: ``record`` is not a ``Mapping``.
        ValueError: ``record`` fails validation; no directory or file is created on failure.
        FileExistsError: a record with the same ID already exists (existing file is never modified).
    """
    # Validate completely before creating directories or opening any file.
    validate_record(record)
    # Normalize nested mappings and serialize to deterministic ASCII JSON with trailing newline.
    normalized = _normalize_for_json(record)
    payload = json.dumps(normalized, indent=2, ensure_ascii=True, allow_nan=False) + "\n"

    # Resolve target directory and ensure it exists.
    target_dir = DEFAULT_RESULTS_DIR if results_dir is None else pathlib.Path(results_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    # Build immutable output path named after the validated record ID.
    out_path = target_dir / f"{record['id']}.json"
    # Exclusive creation mode ("x") atomically refuses to overwrite an existing record file.
    with out_path.open("x", encoding="utf-8") as fh:
        fh.write(payload)
    return out_path


def load_record(path: pathlib.Path | str) -> dict[str, object]:
    """Read a UTF-8 JSON evaluation record from disk and return it as a ``dict``.

    Args:
        path: path to a JSON record file.

    Returns:
        Parsed top-level ``dict[str, object]``.

    Raises:
        FileNotFoundError: ``path`` does not exist.
        ValueError: the file does not contain valid JSON or its top-level value is not a JSON object.
    """
    # Normalize str or Path to pathlib.Path.
    file_path = pathlib.Path(path)
    # Read and parse UTF-8 JSON content.
    with file_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Enforce that the top-level JSON value is an object (dict).
    if not isinstance(data, dict):
        raise ValueError(
            f"evaluation record at {file_path} must be a JSON object; got {type(data).__name__}"
        )
    return data

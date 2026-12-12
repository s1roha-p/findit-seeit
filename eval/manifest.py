"""Manifest validation, creation, and session-level split utilities (Part D harness, Backlog B-12).

Interface (frozen): ``work/gemini-main/C-20261129T1720Z-gemini-9a4e/LANES.md`` section 1.3.
Protocol references: ``docs/project/EVALUATION_PROTOCOL.md`` section 2 and ``docs/project/DATA_POLICY.md``.

Provides deterministic session-level dev/test splitting, strict CSV manifest validation (preventing
cross-split session leakage, duplicate entries, missing consent, and SHA-256 mismatches), and safe
manifest writing that validates all rows before touching the filesystem.

This module never writes under ``data/`` automatically; callers explicitly provide any output path.
"""

from __future__ import annotations

import argparse  # CLI argument parsing for validate and split-sessions subcommands
from collections.abc import Mapping, Sequence  # abstract container checks for rows and session lists
import csv  # cross-platform UTF-8 CSV reader/writer with explicit newline=""
import json  # compact pure-ASCII JSON CLI output
import pathlib  # cross-platform filesystem path handling
import random  # deterministic local PRNG (random.Random(seed)) for session shuffling
import re  # strict 64-character lowercase hexadecimal SHA-256 pattern
import sys  # allow standalone execution via `python eval/manifest.py` without editable install

# Repository root inferred from this file's location (<repo_root>/eval/manifest.py).
_REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parent.parent
# Register src/ and repo root ahead of third-party site-packages when invoked as a script.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

from eval.records import file_sha256  # shared streaming SHA-256 helper
from findsee.types import _is_real_number  # shared finite real-number check (excludes bool/NaN/inf)

# Public API exported by ``from eval.manifest import *``.
__all__ = [
    "REQUIRED_MANIFEST_COLUMNS",
    "VALID_SIZE_BANDS",
    "VALID_SPLITS",
    "assign_session_splits",
    "main",
    "validate_manifest",
    "write_manifest",
]

# Required CSV column names in canonical order (DATA_POLICY.md & EVALUATION_PROTOCOL.md).
REQUIRED_MANIFEST_COLUMNS: tuple[str, ...] = (
    "file",
    "session",
    "split",
    "sha256",
    "consent",
    "size_band",
    "ground_truth",
)

# Allowed dataset split names (tuning uses dev only; frozen evaluation uses test).
VALID_SPLITS: tuple[str, ...] = ("dev", "test")

# Allowed font-size band labels for Mode 2 text evaluation photos.
VALID_SIZE_BANDS: tuple[str, ...] = ("small", "medium", "large")

# Strict regex for lowercase 64-character hexadecimal SHA-256 digests (no trailing newline).
_SHA256_RE: re.Pattern[str] = re.compile(r"^[0-9a-f]{64}$")


def assign_session_splits(
    sessions: Sequence[str],
    *,
    dev_ratio: float = 0.6,
    seed: int = 0,
) -> dict[str, str]:
    """Deterministically assign unique session IDs to ``"dev"`` or ``"test"`` splits.

    Splitting by session (rather than by individual file) ensures near-duplicate photos from the
    same room/day/person never leak across dev and test splits (``EVALUATION_PROTOCOL.md`` section 2).

    Args:
        sessions: non-empty sequence of non-blank session ID strings (duplicates are deduplicated).
        dev_ratio: target fraction of sessions assigned to ``"dev"``, strictly inside ``(0.0, 1.0)``.
        seed: integer seed for the local ``random.Random`` instance (``bool`` rejected).

    Returns:
        Dictionary mapping each unique session ID to ``"dev"`` or ``"test"``. When only one unique
        session is provided, it is assigned to ``"dev"``. With two or more unique sessions, both
        ``"dev"`` and ``"test"`` receive at least one session.

    Raises:
        ValueError: ``sessions`` is a bare string/bytes, empty, or contains a non-str or blank
            session ID; ``dev_ratio`` is not a finite real number in ``(0.0, 1.0)``; or ``seed``
            is not an ``int`` (or is a ``bool``).
    """
    # Reject bare string/bytes/bytearray and non-Sequence inputs so characters are never split as sessions.
    if isinstance(sessions, (str, bytes, bytearray)) or not isinstance(sessions, Sequence):
        raise ValueError(
            f"sessions must be a non-empty Sequence of strings; got {type(sessions).__name__}"
        )
    # Require at least one session entry.
    if len(sessions) == 0:
        raise ValueError("sessions must not be empty")

    # Validate every session entry before deduplicating.
    for index, session_id in enumerate(sessions):
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError(
                f"sessions[{index}] must be a non-empty string; got {session_id!r}"
            )

    # Validate dev_ratio is a finite real number strictly between 0.0 and 1.0 (bool excluded).
    if not _is_real_number(dev_ratio) or not (0.0 < float(dev_ratio) < 1.0):
        raise ValueError(
            f"dev_ratio must be a finite real number in (0.0, 1.0); got {dev_ratio!r}"
        )

    # Validate seed is a Python int (explicitly excluding bool, which subclasses int).
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"seed must be an int (not bool); got {seed!r}")

    # Deduplicate and sort unique session IDs so shuffling depends only on the set and seed.
    unique_sessions = sorted(set(sessions))
    # Use a local PRNG so module-global random state is never mutated or read.
    rng = random.Random(seed)
    rng.shuffle(unique_sessions)

    # Single-session edge case: assign the sole session to "dev".
    if len(unique_sessions) == 1:
        return {unique_sessions[0]: "dev"}

    # With >= 2 sessions, guarantee at least 1 dev session and at least 1 test session.
    total_sessions = len(unique_sessions)
    dev_count = max(1, min(total_sessions - 1, int(round(total_sessions * float(dev_ratio)))))

    # Assign the first dev_count shuffled sessions to "dev" and the remainder to "test".
    assignments: dict[str, str] = {}
    for idx, session_id in enumerate(unique_sessions):
        assignments[session_id] = "dev" if idx < dev_count else "test"
    return assignments


def _resolve_manifest_file(
    file_entry: str,
    manifest_path: pathlib.Path,
    base_dir: pathlib.Path | None,
) -> pathlib.Path:
    """Resolve a manifest row's ``file`` path against ``base_dir``, ``manifest_path.parent``, or ``_REPO_ROOT``.

    Args:
        file_entry: non-empty path string from a manifest row's ``"file"`` column.
        manifest_path: path to the manifest CSV file itself.
        base_dir: optional explicit root directory for resolving relative paths.

    Returns:
        Resolved ``pathlib.Path`` candidate (caller checks whether it exists on disk).
    """
    # Convert the CSV string to a pathlib.Path (handles absolute and relative paths cleanly).
    file_path = pathlib.Path(file_entry)
    # Primary candidate: join under explicit base_dir when given, otherwise under the manifest's directory.
    if base_dir is not None:
        candidate = base_dir / file_path
    else:
        candidate = manifest_path.parent / file_path

    # Fallback: when base_dir is omitted and a relative path is not beside the manifest, check repo root.
    if base_dir is None and not file_path.is_absolute() and not candidate.is_file():
        repo_candidate = _REPO_ROOT / file_path
        if repo_candidate.is_file():
            return repo_candidate
    return candidate


def _validate_row_fields(
    row: Mapping[str, object],
    row_label: str,
    *,
    require_consent: bool,
    seen_files: set[str],
    dev_sessions: set[str],
    test_sessions: set[str],
    split_counts: dict[str, int],
    size_band_counts: dict[str, int],
) -> tuple[str, str]:
    """Validate one manifest row's required fields and update tracking accumulators.

    Args:
        row: mapping representing one manifest row (from ``csv.DictReader`` or ``write_manifest``).
        row_label: human-readable row identifier for error messages (e.g. ``"row 2"``).
        require_consent: when True, ``row["consent"].strip()`` must be non-empty.
        seen_files: mutable set of ``file`` entries already encountered (detects duplicates).
        dev_sessions: mutable set of session IDs seen in the ``"dev"`` split.
        test_sessions: mutable set of session IDs seen in the ``"test"`` split.
        split_counts: mutable counter dict keyed by ``VALID_SPLITS``.
        size_band_counts: mutable counter dict keyed by ``VALID_SIZE_BANDS``.

    Returns:
        Tuple ``(file_value, sha256_value)`` for optional downstream disk/hash verification.

    Raises:
        ValueError: any required field is missing, ``None``, non-str, blank where disallowed,
            out of allowed enums, malformed SHA-256, or duplicates a previous ``file``.
    """
    # Check every required column is present and holds a string (None catches truncated CSV rows).
    for col in REQUIRED_MANIFEST_COLUMNS:
        if col not in row:
            raise ValueError(f"{row_label}: missing required column {col!r}")
        val = row[col]
        if not isinstance(val, str):
            raise ValueError(
                f"{row_label}: column {col!r} must be a str; got {type(val).__name__}"
            )

    # Extract validated string values for each required column.
    file_val = str(row["file"])
    session_val = str(row["session"])
    split_val = str(row["split"])
    sha256_val = str(row["sha256"])
    consent_val = str(row["consent"])
    size_band_val = str(row["size_band"])

    # Require non-empty stripped file path and session identifier.
    if not file_val.strip():
        raise ValueError(f"{row_label}: 'file' must be a non-empty string")
    if not session_val.strip():
        raise ValueError(f"{row_label}: 'session' must be a non-empty string")

    # Enforce allowed split and font-size band vocabularies.
    if split_val not in VALID_SPLITS:
        raise ValueError(
            f"{row_label}: 'split' must be one of {VALID_SPLITS}; got {split_val!r}"
        )
    if size_band_val not in VALID_SIZE_BANDS:
        raise ValueError(
            f"{row_label}: 'size_band' must be one of {VALID_SIZE_BANDS}; got {size_band_val!r}"
        )

    # Enforce lowercase 64-character hexadecimal SHA-256 digest format.
    if _SHA256_RE.fullmatch(sha256_val) is None:
        raise ValueError(
            f"{row_label}: 'sha256' must match ^[0-9a-f]{{64}}$; got {sha256_val!r}"
        )

    # Enforce non-empty consent note when required by policy.
    if require_consent and not consent_val.strip():
        raise ValueError(f"{row_label}: 'consent' must be non-empty when require_consent=True")

    # Reject duplicate file entries within the same manifest.
    if file_val in seen_files:
        raise ValueError(f"{row_label}: duplicate 'file' entry {file_val!r}")
    seen_files.add(file_val)

    # Update split, size-band, and per-split session trackers.
    split_counts[split_val] += 1
    size_band_counts[size_band_val] += 1
    if split_val == "dev":
        dev_sessions.add(session_val)
    else:
        test_sessions.add(session_val)

    return file_val, sha256_val


def validate_manifest(
    manifest_path: pathlib.Path | str,
    *,
    base_dir: pathlib.Path | str | None = None,
    verify_hashes: bool = True,
    require_consent: bool = True,
) -> dict[str, object]:
    """Validate a UTF-8 CSV dataset manifest against schema, leakage, consent, and hash rules.

    Args:
        manifest_path: path to the manifest CSV file.
        base_dir: optional base directory for resolving relative ``file`` paths. When ``None``,
            paths are resolved relative to ``manifest_path.parent`` with fallback to ``_REPO_ROOT``.
        verify_hashes: when True, recompute each referenced file's SHA-256 via ``eval.records.file_sha256``
            and verify it equals the row's ``sha256`` column.
        require_consent: when True, require every row's ``consent`` column to be non-empty.

    Returns:
        Summary dictionary with keys ``manifest``, ``total_rows``, ``splits``, ``sessions``,
        ``by_size_band``, and ``verified_hashes``.

    Raises:
        FileNotFoundError: ``manifest_path`` or any referenced image file does not exist.
        ValueError: missing required columns, truncated row, invalid field value, duplicate file,
            cross-split session leakage (error names leaking session IDs), or SHA-256 mismatch.
    """
    # Normalize manifest path and verify it exists on disk.
    manifest = pathlib.Path(manifest_path)
    if not manifest.is_file():
        raise FileNotFoundError(f"manifest file not found: {manifest}")

    # Normalize optional base directory once.
    resolved_base_dir = pathlib.Path(base_dir) if base_dir is not None else None

    # Accumulators for manifest summary statistics and integrity checks.
    total_rows = 0
    seen_files: set[str] = set()
    dev_sessions: set[str] = set()
    test_sessions: set[str] = set()
    split_counts: dict[str, int] = {"dev": 0, "test": 0}
    size_band_counts: dict[str, int] = {"small": 0, "medium": 0, "large": 0}
    # Deferred disk/hash checks: list of (row_label, file_val, expected_sha256).
    file_checks: list[tuple[str, str, str]] = []

    # Pass 1: read UTF-8 CSV and validate schema, values, duplicates, and session leakage.
    with manifest.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        # Reject empty files with no header row.
        if reader.fieldnames is None:
            raise ValueError(f"manifest CSV has no header row: {manifest}")
        # Require all protocol columns to exist in the CSV header.
        missing_columns = [
            col for col in REQUIRED_MANIFEST_COLUMNS if col not in reader.fieldnames
        ]
        if missing_columns:
            raise ValueError(
                f"manifest {manifest} is missing required columns: {missing_columns}"
            )

        # Validate each data row (CSV line numbers start at 2 after the header row).
        for row_num, row in enumerate(reader, start=2):
            total_rows += 1
            row_label = f"row {row_num}"
            file_val, sha256_val = _validate_row_fields(
                row,
                row_label,
                require_consent=require_consent,
                seen_files=seen_files,
                dev_sessions=dev_sessions,
                test_sessions=test_sessions,
                split_counts=split_counts,
                size_band_counts=size_band_counts,
            )
            file_checks.append((row_label, file_val, sha256_val))

    # Reject any session that appears in both dev and test splits (report sorted leaking IDs).
    leaking_sessions = sorted(dev_sessions & test_sessions)
    if leaking_sessions:
        raise ValueError(
            f"cross-split session leakage detected for sessions: {leaking_sessions}"
        )

    # Pass 2: verify every referenced image file exists on disk and (optionally) matches its SHA-256.
    for row_label, file_val, expected_sha256 in file_checks:
        candidate = _resolve_manifest_file(file_val, manifest, resolved_base_dir)
        if not candidate.is_file():
            raise FileNotFoundError(
                f"{row_label}: referenced file not found: {candidate}"
            )
        if verify_hashes:
            actual_sha256 = file_sha256(candidate)
            if actual_sha256 != expected_sha256:
                raise ValueError(
                    f"{row_label}: sha256 mismatch for {candidate}: "
                    f"expected {expected_sha256}, got {actual_sha256}"
                )

    # Build deterministic summary dictionary matching the frozen contract.
    return {
        "manifest": str(manifest),
        "total_rows": total_rows,
        "splits": {
            "dev": split_counts["dev"],
            "test": split_counts["test"],
        },
        "sessions": {
            "dev": sorted(dev_sessions),
            "test": sorted(test_sessions),
        },
        "by_size_band": {
            "small": size_band_counts["small"],
            "medium": size_band_counts["medium"],
            "large": size_band_counts["large"],
        },
        "verified_hashes": bool(verify_hashes),
    }


def write_manifest(
    rows: Sequence[Mapping[str, str]],
    output_path: pathlib.Path | str,
    *,
    overwrite: bool = False,
) -> pathlib.Path:
    """Validate manifest rows and write them as a UTF-8 CSV file.

    All rows are validated completely before any directory is created or any byte is written.
    Referenced image files do not need to exist on disk when calling ``write_manifest``.

    Args:
        rows: sequence of row mappings containing at least ``REQUIRED_MANIFEST_COLUMNS``.
        output_path: destination CSV path.
        overwrite: when False (default), refuse to overwrite an existing file with ``FileExistsError``.

    Returns:
        ``pathlib.Path`` pointing to the written manifest file.

    Raises:
        FileExistsError: ``output_path`` already exists and ``overwrite`` is False.
        ValueError: ``rows`` is not a sequence of mappings, or any row fails schema, value,
            consent, duplicate-file, or cross-split session-leakage checks.
    """
    # Normalize target path and enforce overwrite guard before doing any filesystem work.
    out_path = pathlib.Path(output_path)
    if out_path.exists() and not overwrite:
        raise FileExistsError(
            f"manifest output already exists (pass overwrite=True to replace): {out_path}"
        )

    # Reject bare string/bytes/bytearray and non-Sequence containers.
    if isinstance(rows, (str, bytes, bytearray)) or not isinstance(rows, Sequence):
        raise ValueError(f"rows must be a Sequence of mappings; got {type(rows).__name__}")

    # Accumulators for pre-write validation across all rows.
    seen_files: set[str] = set()
    dev_sessions: set[str] = set()
    test_sessions: set[str] = set()
    split_counts: dict[str, int] = {"dev": 0, "test": 0}
    size_band_counts: dict[str, int] = {"small": 0, "medium": 0, "large": 0}
    extra_columns_set: set[str] = set()

    # Validate every row and every cell value before touching the filesystem.
    for index, row in enumerate(rows):
        row_label = f"row {index}"
        if not isinstance(row, Mapping):
            raise ValueError(f"{row_label}: must be a Mapping; got {type(row).__name__}")
        # Validate every key and value in the row (including extra columns) is a str.
        for key, val in row.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError(f"{row_label}: column name must be a non-empty str; got {key!r}")
            if not isinstance(val, str):
                raise ValueError(
                    f"{row_label}: value for column {key!r} must be a str; got {type(val).__name__}"
                )
            if key not in REQUIRED_MANIFEST_COLUMNS:
                extra_columns_set.add(key)

        # Enforce all required column rules (consent is always required when writing a manifest).
        _validate_row_fields(
            row,
            row_label,
            require_consent=True,
            seen_files=seen_files,
            dev_sessions=dev_sessions,
            test_sessions=test_sessions,
            split_counts=split_counts,
            size_band_counts=size_band_counts,
        )

    # Reject cross-split session leakage before creating directories or writing bytes.
    leaking_sessions = sorted(dev_sessions & test_sessions)
    if leaking_sessions:
        raise ValueError(
            f"cross-split session leakage detected for sessions: {leaking_sessions}"
        )

    # Order required columns first, followed by any extra columns sorted alphabetically.
    fieldnames = list(REQUIRED_MANIFEST_COLUMNS) + sorted(extra_columns_set)

    # Validation succeeded; now create parent directories and write the UTF-8 CSV file.
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, restval="")
        writer.writeheader()
        for row in rows:
            # Write a normalized dict containing only the declared fieldnames.
            writer.writerow({col: row.get(col, "") for col in fieldnames})

    return out_path


def _build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser for ``eval/manifest.py``."""
    parser = argparse.ArgumentParser(
        prog="eval.manifest",
        description="Validate dataset manifests and generate deterministic session-level splits.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcommand: validate
    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate a CSV manifest against schema, leakage, consent, and SHA-256 rules.",
    )
    validate_parser.add_argument(
        "--manifest",
        required=True,
        help="Path to the manifest CSV file to validate.",
    )
    validate_parser.add_argument(
        "--base-dir",
        default=None,
        help="Optional base directory for resolving relative 'file' paths.",
    )
    validate_parser.add_argument(
        "--no-verify-hashes",
        action="store_true",
        default=False,
        help="Skip recomputing file SHA-256 digests on disk.",
    )
    validate_parser.add_argument(
        "--allow-missing-consent",
        action="store_true",
        default=False,
        help="Allow blank 'consent' values during validation.",
    )

    # Subcommand: split-sessions
    split_parser = subparsers.add_parser(
        "split-sessions",
        help="Deterministically assign comma-separated session IDs to dev/test splits.",
    )
    split_parser.add_argument(
        "--sessions",
        required=True,
        help="Comma-separated list of session IDs (e.g. s1,s2,s3,s4,s5).",
    )
    split_parser.add_argument(
        "--dev-ratio",
        type=float,
        default=0.6,
        help="Target fraction of sessions assigned to dev, in (0.0, 1.0) (default: 0.6).",
    )
    split_parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="Integer random seed for deterministic shuffling (default: 0).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for manifest validation and session-level split generation.

    Args:
        argv: optional argument vector (defaults to ``sys.argv[1:]`` when ``None``).

    Returns:
        Exit code ``0`` on success; invalid arguments or validation errors exit via
        ``parser.error`` (non-zero ``SystemExit``).
    """
    # Parse CLI arguments using the subcommand parser.
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        # Run manifest validation and report missing files or schema violations via parser.error.
        try:
            summary = validate_manifest(
                args.manifest,
                base_dir=args.base_dir,
                verify_hashes=not args.no_verify_hashes,
                require_consent=not args.allow_missing_consent,
            )
        except (FileNotFoundError, ValueError) as exc:
            parser.error(str(exc))
        # Print compact pure-ASCII JSON summary to stdout.
        print(json.dumps(summary, ensure_ascii=True))
        return 0

    if args.command == "split-sessions":
        # Split comma-separated session tokens (whitespace stripped; empty tokens trigger ValueError).
        session_list = [token.strip() for token in args.sessions.split(",")]
        try:
            splits = assign_session_splits(
                session_list,
                dev_ratio=args.dev_ratio,
                seed=args.seed,
            )
        except ValueError as exc:
            parser.error(str(exc))
        # Print compact pure-ASCII JSON mapping to stdout.
        print(json.dumps({"splits": splits}, ensure_ascii=True))
        return 0

    # Defensive guard: argparse required=True prevents reaching an unknown command.
    parser.error(f"unknown command: {args.command!r}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

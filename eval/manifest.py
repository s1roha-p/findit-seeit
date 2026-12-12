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
import io  # in-memory byte buffer for metadata-stripped image re-encoding
import json  # compact pure-ASCII JSON CLI output
import pathlib  # cross-platform filesystem path handling
import random  # deterministic local PRNG (random.Random(seed)) for session shuffling
import re  # strict hex digest, session ID, filename, and sidecar patterns
import shlex  # record replay command when writing pinned split metadata files
import sys  # allow standalone execution via `python eval/manifest.py` without editable install

from PIL import Image, ImageOps  # EXIF inspection, orientation baking, and clean re-encoding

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
    "NEUTRAL_FILE_SEGMENT_RE",
    "NEUTRAL_SESSION_RE",
    "REQUIRED_MANIFEST_COLUMNS",
    "SIDECAR_GROUND_TRUTH_RE",
    "VALID_CONSENT_CODES",
    "VALID_SIZE_BANDS",
    "VALID_SPLITS",
    "assign_session_splits",
    "has_image_exif",
    "main",
    "read_manifest_rows",
    "sanitize_image_strip_metadata",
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

# Allowed coded consent provenance values tracked in CSV manifests (A-004).
VALID_CONSENT_CODES: tuple[str, ...] = ("self", "resident-spoken", "mockup")

# Strict regex for neutral ASCII session identifiers (no spaces, uppercase, or personal names, A-004).
NEUTRAL_SESSION_RE: re.Pattern[str] = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

# Strict regex for each relative path segment inside manifest 'file' entries (no whitespace or PII, A-004).
NEUTRAL_FILE_SEGMENT_RE: re.Pattern[str] = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

# Strict regex for sidecar-referenced real medication ground-truth digests (A-004).
SIDECAR_GROUND_TRUTH_RE: re.Pattern[str] = re.compile(r"^sha256:[0-9a-f]{64}$")

# Strict regex for lowercase 64-character hexadecimal SHA-256 digests (no trailing newline).
_SHA256_RE: re.Pattern[str] = re.compile(r"^[0-9a-f]{64}$")


def read_manifest_rows(
    manifest_path: pathlib.Path | str,
) -> tuple[list[str], list[dict[str, str]]]:
    """Read a UTF-8 (optional BOM) CSV manifest with strict column-count and header validation.

    Args:
        manifest_path: path to the manifest CSV file.

    Returns:
        Tuple ``(fieldnames, rows)`` where every row has keys matching ``fieldnames`` and zero
        surplus (``None`` key) or missing (``None`` value) cells.

    Raises:
        FileNotFoundError: ``manifest_path`` does not exist.
        ValueError: CSV has no header, blank/duplicate column names, or a row column-count mismatch.
    """
    manifest = pathlib.Path(manifest_path)
    if not manifest.is_file():
        raise FileNotFoundError(f"manifest file not found: {manifest}")

    # Open with utf-8-sig so Excel-exported UTF-8 CSVs with BOM parse cleanly and identically (A-001).
    rows: list[dict[str, str]] = []
    with manifest.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"manifest CSV has no header row: {manifest}")
        fieldnames = list(reader.fieldnames)
        if any(not isinstance(col, str) or not col.strip() for col in fieldnames):
            raise ValueError(f"manifest CSV contains blank column name: {manifest}")
        if len(set(fieldnames)) != len(fieldnames):
            raise ValueError(f"manifest CSV contains duplicate column names: {manifest}")

        # Reject surplus unquoted-comma cells (None key) or truncated rows (None value) immediately.
        for row_num, row in enumerate(reader, start=2):
            if None in row or any(val is None for val in row.values()):
                raise ValueError(
                    f"row {row_num}: malformed CSV row (column count mismatch) in {manifest}"
                )
            rows.append({str(key): str(val) for key, val in row.items()})
    return fieldnames, rows


def has_image_exif(path: pathlib.Path | str) -> bool:
    """Return True if ``path`` carries EXIF or XMP metadata segments (A-005).

    Args:
        path: image file path on disk.

    Returns:
        ``True`` when an EXIF/XMP segment or non-empty Pillow EXIF tag dictionary is detected.
    """
    file_path = pathlib.Path(path)
    raw = file_path.read_bytes()

    # Fast structural JPEG APP1 scan detects Exif/XMP segments reliably at the marker boundary.
    if raw.startswith(b"\xff\xd8"):
        pos = 2
        length = len(raw)
        while pos < length:
            while pos < length and raw[pos] == 0xFF:
                pos += 1
            if pos >= length:
                break
            marker = raw[pos]
            pos += 1
            # Stop at End-of-Image (0xD9) or Start-of-Scan (0xDA, image entropy begins).
            if marker in (0xD9, 0xDA):
                break
            # Markers without length payloads (stuffed 0x00, RST0-7, TEM).
            if marker == 0x00 or marker == 0x01 or (0xD0 <= marker <= 0xD7):
                continue
            if pos + 2 > length:
                break
            seg_len = int.from_bytes(raw[pos : pos + 2], "big")
            if seg_len < 2 or pos + seg_len > length:
                break
            payload = raw[pos + 2 : pos + seg_len]
            if marker == 0xE1 and (
                payload.startswith(b"Exif\x00\x00")
                or payload.startswith(b"http://ns.adobe.com/xap/1.0/\x00")
            ):
                return True
            pos += seg_len

    # Fallback Pillow inspection handles PNG eXIf / WebP EXIF chunks cleanly without crashing on PPM.
    try:
        with Image.open(file_path) as img:
            exif = img.getexif()
            if exif and len(exif) > 0:
                return True
            if img.info.get("exif"):
                return True
    except Exception:
        return False
    return False


def sanitize_image_strip_metadata(
    src_path: pathlib.Path | str,
    dst_path: pathlib.Path | str,
    *,
    quality: int = 95,
) -> str:
    """Re-encode ``src_path`` with EXIF orientation baked in and all metadata stripped (A-005).

    Args:
        src_path: input photo path on disk.
        dst_path: non-existent destination path (written with exclusive creation ``"xb"``).
        quality: JPEG quality in ``1..100`` when ``dst_path`` ends in ``.jpg``/``.jpeg``.

    Returns:
        Lowercase 64-char hex SHA-256 digest of the clean re-encoded destination file.

    Raises:
        FileNotFoundError: ``src_path`` does not exist.
        FileExistsError: ``dst_path`` already exists.
        ValueError: ``src_path`` resolves to ``dst_path``, ``quality`` is invalid, or EXIF remains.
    """
    src = pathlib.Path(src_path)
    dst = pathlib.Path(dst_path)
    if not src.is_file():
        raise FileNotFoundError(f"source image not found: {src}")
    if src.resolve() == dst.resolve():
        raise ValueError(f"destination path must differ from source path: {dst}")
    if dst.exists():
        raise FileExistsError(f"sanitized destination already exists: {dst}")
    if isinstance(quality, bool) or not isinstance(quality, int) or not (1 <= quality <= 100):
        raise ValueError(f"quality must be an int in 1..100 (not bool); got {quality!r}")

    # Bake EXIF Orientation into raw pixel orientation, then copy pixels into a clean canvas.
    with Image.open(src) as img:
        transposed = ImageOps.exif_transpose(img)
        if transposed.mode not in ("RGB", "RGBA", "L"):
            transposed = transposed.convert("RGB")
        clean = Image.new(transposed.mode, transposed.size)
        clean.paste(transposed)

    # Encode cleanly in memory before touching the filesystem, omitting all EXIF/info chunks.
    suffix = dst.suffix.lower()
    format_map = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP", ".bmp": "BMP"}
    out_format = format_map.get(suffix, "PNG")
    if out_format == "JPEG" and clean.mode != "RGB":
        clean = clean.convert("RGB")

    buf = io.BytesIO()
    if out_format == "JPEG":
        clean.save(buf, format="JPEG", quality=quality)
    else:
        clean.save(buf, format=out_format)

    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("xb") as fh:
        fh.write(buf.getvalue())

    # Post-write assertion guarantees the sanitized artifact carries zero EXIF metadata.
    if has_image_exif(dst):
        raise ValueError(f"EXIF metadata persisted after sanitize re-encode: {dst}")
    return file_sha256(dst)


def assign_session_splits(
    sessions: Sequence[str],
    *,
    dev_ratio: float = 0.6,
    seed: int = 0,
    pinned_dev: Sequence[str] | None = None,
) -> dict[str, str]:
    """Deterministically assign unique neutral session IDs to ``"dev"`` or ``"test"`` splits.

    Splitting by session ensures near-duplicate photos from the same room/day/person never leak
    across dev and test splits (``EVALUATION_PROTOCOL.md`` section 2). Optional ``pinned_dev`` keeps
    already-tuned pilot sessions pinned in ``"dev"`` while allocating remaining sessions (A-008).

    Args:
        sessions: non-empty sequence of neutral session ID strings matching ``NEUTRAL_SESSION_RE``.
        dev_ratio: target fraction of sessions assigned to ``"dev"``, strictly inside ``(0.0, 1.0)``.
        seed: integer seed for the local ``random.Random`` instance (``bool`` rejected).
        pinned_dev: optional sequence of session IDs from ``sessions`` forced into ``"dev"``.

    Returns:
        Dictionary mapping each unique session ID to ``"dev"`` or ``"test"``.
    """
    # Reject bare string/bytes/bytearray and non-Sequence inputs so characters are never split as sessions.
    if isinstance(sessions, (str, bytes, bytearray)) or not isinstance(sessions, Sequence):
        raise ValueError(
            f"sessions must be a non-empty Sequence of strings; got {type(sessions).__name__}"
        )
    # Require at least one session entry.
    if len(sessions) == 0:
        raise ValueError("sessions must not be empty")

    # Validate every session entry matches neutral ASCII identifier syntax before deduplicating.
    for index, session_id in enumerate(sessions):
        if not isinstance(session_id, str) or NEUTRAL_SESSION_RE.fullmatch(session_id) is None:
            raise ValueError(
                f"sessions[{index}] must match {NEUTRAL_SESSION_RE.pattern}; got {session_id!r}"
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
    unique_set = set(unique_sessions)

    # Validate optional pinned_dev sequence cleanly.
    pinned_set: set[str] = set()
    if pinned_dev is not None:
        if isinstance(pinned_dev, (str, bytes, bytearray)) or not isinstance(pinned_dev, Sequence):
            raise ValueError(
                f"pinned_dev must be a Sequence of strings when provided; got {type(pinned_dev).__name__}"
            )
        for index, pin_id in enumerate(pinned_dev):
            if not isinstance(pin_id, str) or NEUTRAL_SESSION_RE.fullmatch(pin_id) is None:
                raise ValueError(
                    f"pinned_dev[{index}] must match {NEUTRAL_SESSION_RE.pattern}; got {pin_id!r}"
                )
            if pin_id not in unique_set:
                raise ValueError(
                    f"pinned_dev[{index}] {pin_id!r} is not present in sessions"
                )
            pinned_set.add(pin_id)

    # Single-session edge case: assign the sole session to "dev".
    if len(unique_sessions) == 1:
        return {unique_sessions[0]: "dev"}

    # Assign all pinned pilot sessions to "dev" unconditionally, then shuffle remaining sessions.
    assignments: dict[str, str] = {sid: "dev" for sid in sorted(pinned_set)}
    remaining = [sid for sid in unique_sessions if sid not in pinned_set]
    rng = random.Random(seed)
    rng.shuffle(remaining)

    if not remaining:
        return assignments

    total_sessions = len(unique_sessions)
    target_dev_total = max(1, min(total_sessions - 1, int(round(total_sessions * float(dev_ratio)))))
    if len(remaining) == 1:
        # Leave the sole unpinned session in "test" when dev already holds pinned sessions.
        extra_dev = 0
    else:
        # Keep >= 1 unpinned test session when >= 2 unpinned sessions exist.
        extra_dev = max(0, min(len(remaining) - 1, target_dev_total - len(pinned_set)))

    for idx, session_id in enumerate(remaining):
        assignments[session_id] = "dev" if idx < extra_dev else "test"
    return assignments


def _resolve_manifest_file(
    file_entry: str,
    manifest_path: pathlib.Path,
    base_dir: pathlib.Path | None,
    *,
    repo_root: pathlib.Path | None = None,
) -> pathlib.Path:
    """Resolve a manifest row's ``file`` path against ``base_dir``, ``manifest_path.parent``, or ``repo_root``.

    Args:
        file_entry: non-empty path string from a manifest row's ``"file"`` column.
        manifest_path: path to the manifest CSV file itself.
        base_dir: optional explicit root directory for resolving relative paths.
        repo_root: optional repository root fallback when ``base_dir`` is omitted.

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
    fallback_root = _REPO_ROOT if repo_root is None else pathlib.Path(repo_root)
    if base_dir is None and not file_path.is_absolute() and not candidate.is_file():
        repo_candidate = fallback_root / file_path
        if repo_candidate.is_file():
            return repo_candidate
    return candidate


def _is_neutral_relative_file_path(file_entry: str) -> bool:
    """Return True if ``file_entry`` is a clean relative POSIX path with neutral ASCII segments."""
    if not file_entry or file_entry != file_entry.strip():
        return False
    if "\\" in file_entry or file_entry.startswith("/"):
        return False
    if pathlib.Path(file_entry).is_absolute() or pathlib.PureWindowsPath(file_entry).is_absolute():
        return False
    segments = file_entry.split("/")
    for seg in segments:
        if not seg or seg in (".", "..") or NEUTRAL_FILE_SEGMENT_RE.fullmatch(seg) is None:
            return False
    return True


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
    # Reject surplus CSV cells (None key) that csv.DictReader collects past the header width.
    if None in row:
        raise ValueError(f"{row_label}: malformed CSV row contains surplus columns")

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

    # Enforce neutral relative POSIX path segments and neutral session identifiers (no PII, A-004).
    if not _is_neutral_relative_file_path(file_val):
        raise ValueError(
            f"{row_label}: 'file' must be a neutral relative POSIX path matching "
            f"{NEUTRAL_FILE_SEGMENT_RE.pattern}; got {file_val!r}"
        )
    if NEUTRAL_SESSION_RE.fullmatch(session_val) is None:
        raise ValueError(
            f"{row_label}: 'session' must match {NEUTRAL_SESSION_RE.pattern}; got {session_val!r}"
        )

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

    # Enforce coded consent taxonomy when required by policy (A-004).
    if require_consent and consent_val not in VALID_CONSENT_CODES:
        raise ValueError(
            f"{row_label}: 'consent' must be one of {VALID_CONSENT_CODES} when require_consent=True; "
            f"got {consent_val!r}"
        )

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
    reject_exif: bool = True,
    repo_root: pathlib.Path | str | None = None,
) -> dict[str, object]:
    """Validate a UTF-8 CSV dataset manifest against schema, leakage, consent, EXIF, and hash rules.

    Args:
        manifest_path: path to the manifest CSV file.
        base_dir: optional base directory for resolving relative ``file`` paths. When ``None``,
            paths are resolved relative to ``manifest_path.parent`` with fallback to ``repo_root``.
        verify_hashes: when True, recompute each referenced file's SHA-256 via ``eval.records.file_sha256``
            and verify it equals the row's ``sha256`` column.
        require_consent: when True, require every row's ``consent`` column to be in ``VALID_CONSENT_CODES``.
        reject_exif: when True, refuse image files that still contain EXIF or XMP metadata (A-005).
        repo_root: optional repository root fallback override (defaults to module ``_REPO_ROOT``).

    Returns:
        Summary dictionary with keys ``manifest``, ``total_rows``, ``splits``, ``sessions``,
        ``by_size_band``, and ``verified_hashes``.
    """
    # Normalize manifest path and optional directories once.
    manifest = pathlib.Path(manifest_path)
    resolved_base_dir = pathlib.Path(base_dir) if base_dir is not None else None
    resolved_repo_root = pathlib.Path(repo_root) if repo_root is not None else None

    # Accumulators for manifest summary statistics and integrity checks.
    total_rows = 0
    seen_files: set[str] = set()
    dev_sessions: set[str] = set()
    test_sessions: set[str] = set()
    split_counts: dict[str, int] = {"dev": 0, "test": 0}
    size_band_counts: dict[str, int] = {"small": 0, "medium": 0, "large": 0}
    # Deferred disk/hash checks: list of (row_label, file_val, expected_sha256).
    file_checks: list[tuple[str, str, str]] = []

    # Pass 1: read UTF-8-SIG CSV via shared reader and validate schema, values, duplicates, and leakage.
    fieldnames, rows = read_manifest_rows(manifest)
    missing_columns = [col for col in REQUIRED_MANIFEST_COLUMNS if col not in fieldnames]
    if missing_columns:
        raise ValueError(
            f"manifest {manifest} is missing required columns: {missing_columns}"
        )

    for row_num, row in enumerate(rows, start=2):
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

    # Pass 2: verify every referenced image file exists, carries no EXIF (if checked), and matches SHA-256.
    for row_label, file_val, expected_sha256 in file_checks:
        candidate = _resolve_manifest_file(
            file_val,
            manifest,
            resolved_base_dir,
            repo_root=resolved_repo_root,
        )
        if not candidate.is_file():
            raise FileNotFoundError(
                f"{row_label}: referenced file not found: {candidate}"
            )
        if reject_exif and has_image_exif(candidate):
            raise ValueError(
                f"{row_label}: EXIF metadata detected in {candidate}; strip metadata before hashing"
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
) -> pathlib.Path:
    """Validate manifest rows and write them once as a UTF-8 CSV file using exclusive creation.

    All rows are validated completely before any directory is created or any byte is written.
    Manifests are strictly write-once (``EVALUATION_PROTOCOL.md`` section 2; create ``split_v2.csv``
    for any revised split, A-016).

    Args:
        rows: sequence of row mappings containing at least ``REQUIRED_MANIFEST_COLUMNS``.
        output_path: destination CSV path (must not already exist).

    Returns:
        ``pathlib.Path`` pointing to the newly created manifest file.

    Raises:
        FileExistsError: ``output_path`` already exists.
        ValueError: ``rows`` is not a sequence of mappings, or any row fails schema, value,
            consent, duplicate-file, or cross-split session-leakage checks.
    """
    # Normalize target path and enforce write-once guard before doing any filesystem work (A-016).
    out_path = pathlib.Path(output_path)
    if out_path.exists():
        raise FileExistsError(
            f"manifest output already exists and is write-once (use split_v2.csv instead): {out_path}"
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

    # Validation succeeded; create parent directories and exclusive-create the UTF-8 CSV file (A-016).
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("x", encoding="utf-8", newline="") as fh:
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
    split_parser.add_argument(
        "--pinned-dev",
        default=None,
        help="Optional comma-separated session IDs kept pinned in 'dev' (A-008).",
    )
    split_parser.add_argument(
        "--out",
        default=None,
        help="Optional exclusive-create JSON path recording seed, pinned_dev, and split mapping.",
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
        pinned_list: list[str] | None = (
            [token.strip() for token in args.pinned_dev.split(",") if token.strip()]
            if args.pinned_dev is not None
            else None
        )
        try:
            splits = assign_session_splits(
                session_list,
                dev_ratio=args.dev_ratio,
                seed=args.seed,
                pinned_dev=pinned_list,
            )
            payload: dict[str, object] = {"splits": splits}
            if args.out is not None:
                out_file = pathlib.Path(args.out)
                if out_file.exists():
                    raise FileExistsError(f"split output already exists: {out_file}")
                record_meta = {
                    "seed": args.seed,
                    "dev_ratio": args.dev_ratio,
                    "sessions": sorted(set(session_list)),
                    "pinned_dev": sorted(set(pinned_list or ())),
                    "splits": splits,
                    "command": shlex.join(["python", "eval/manifest.py", *(argv if argv is not None else sys.argv[1:])]),
                }
                out_file.parent.mkdir(parents=True, exist_ok=True)
                with out_file.open("x", encoding="utf-8") as fh:
                    fh.write(json.dumps(record_meta, indent=2, ensure_ascii=True) + "\n")
                payload["out"] = str(out_file)
        except (FileExistsError, OSError, ValueError) as exc:
            parser.error(str(exc))
        # Print compact pure-ASCII JSON mapping to stdout.
        print(json.dumps(payload, ensure_ascii=True))
        return 0

    # Defensive guard: argparse required=True prevents reaching an unknown command.
    parser.error(f"unknown command: {args.command!r}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

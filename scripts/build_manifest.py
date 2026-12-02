"""B-12 raw-photo discovery, consent/redaction-gated manifest builder, and pilot readiness auditor.

Interface (frozen): ``work/gemini-main/D-20261201T1815Z-gemini-b12a/LANES.md`` section 1.
Protocol references: ``docs/project/DATA_POLICY.md``, ``docs/project/EVALUATION_PROTOCOL.md``,
and ``docs/project/MODE2_EVAL_BRIEF.md``.

Provides:
- ``discover_raw_images``: deterministic scan of raw photo directories with Pillow decode verification
  and streaming SHA-256 hashing.
- ``init_label_template``: generates a UTF-8 CSV labelling worksheet pre-populated with file paths,
  session IDs, and SHA-256 digests.
- ``build_manifest_from_labels``: validates filled labels (strict relative paths, physical redaction
  attestation, consent, font-size bands, Pillow decode, SHA-256 integrity, and cross-split duplicate
  blocking) and writes a write-once split manifest CSV.
- ``audit_pilot_readiness``: audits a validated manifest against the B-12 dev pilot balance criteria
  and held-out confirmatory test session requirements without exposing PII.
- ``main``: CLI entry point with ``init-labels``, ``build``, and ``check-readiness`` subcommands.

This module never writes under ``data/`` automatically; callers always pass explicit output paths.
PII fields (``ground_truth`` and ``consent``) are never printed to stdout or returned in summaries.
"""

from __future__ import annotations

import argparse  # CLI argument parsing for sanitize, init-labels, build, and check-readiness
from collections.abc import Mapping, Sequence  # abstract mapping/sequence checks for splits
import csv  # UTF-8 CSV template writing
import hashlib  # SHA-256 digests for sidecar-backed real medication ground truth pointers
import json  # compact pure-ASCII JSON CLI output
import logging  # structured module logging without printing PII to stdout
import os  # deterministic directory tree traversal skipping dot-entries
import pathlib  # cross-platform filesystem paths and containment checks
import sys  # standalone sys.path bootstrap when run directly as a script

# Repository root inferred from this file's location (<repo_root>/scripts/build_manifest.py).
_REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parent.parent
# Register src/ and repo root ahead of third-party site-packages when invoked as a script.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

from PIL import Image  # Pillow image decoder for corrupt-file verification

from eval.manifest import (  # shared manifest schema, EXIF/split/reader/writer helpers
    NEUTRAL_FILE_SEGMENT_RE,
    NEUTRAL_SESSION_RE,
    SIDECAR_GROUND_TRUTH_RE,
    VALID_CONSENT_CODES,
    VALID_SIZE_BANDS,
    VALID_SPLITS,
    assign_session_splits,
    has_image_exif,
    read_manifest_rows,
    sanitize_image_strip_metadata,
    validate_manifest,
    write_manifest,
)
from eval.records import file_sha256  # shared streaming SHA-256 helper
from findsee.config import ensure_safe_derived_output, get_raw_data_dir  # sidecar containment guard

# Module logger; callers/CLI may configure handlers as needed.
logger = logging.getLogger(__name__)

# Public API exported by ``from scripts.build_manifest import *``.
__all__ = [
    "IMAGE_EXTENSIONS",
    "LABEL_TEMPLATE_COLUMNS",
    "VALID_DOC_TYPES",
    "audit_pilot_readiness",
    "build_manifest_from_labels",
    "discover_raw_images",
    "init_label_template",
    "main",
    "sanitize_raw_directory",
]

# Supported raw image filename extensions (matched case-insensitively on suffix.lower()).
IMAGE_EXTENSIONS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp", ".bmp")

# Allowed Mode 2 target document categories recorded in the optional doc_type column.
VALID_DOC_TYPES: tuple[str, ...] = (
    "drug_bag",
    "appointment_slip",
    "menu",
    "price_tag",
    "other",
)

# Canonical column order for the B-12 human labelling worksheet CSV.
LABEL_TEMPLATE_COLUMNS: tuple[str, ...] = (
    "file",
    "session",
    "sha256",
    "consent",
    "size_band",
    "ground_truth",
    "doc_type",
    "redacted_checked",
    "target_in_crop",
    "notes",
)

# Minimum required columns that must be present in a filled labels CSV.
_REQUIRED_LABEL_COLUMNS: tuple[str, ...] = (
    "file",
    "session",
    "consent",
    "size_band",
    "ground_truth",
    "redacted_checked",
)

# Optional metadata columns preserved from the labels CSV into the output manifest when present.
_OPTIONAL_METADATA_COLUMNS: tuple[str, ...] = (
    "doc_type",
    "redacted_checked",
    "target_in_crop",
    "target_box",
    "notes",
)

# Allowed lowercase values for the optional target_in_crop column (when non-empty).
_VALID_TARGET_IN_CROP: frozenset[str] = frozenset({"true", "false", "unknown"})


def _verify_image_file(image_path: pathlib.Path) -> None:
    """Verify that ``image_path`` decodes cleanly via Pillow without holding open file handles.

    Args:
        image_path: path to an existing image file on disk.

    Raises:
        ValueError: the file cannot be opened or fails Pillow ``verify()`` integrity checks.
    """
    try:
        # Open in a fresh context manager and run Pillow's structural integrity check.
        with Image.open(image_path) as img:
            img.verify()
    except Exception as exc:
        raise ValueError(
            f"corrupt or unreadable image file {image_path}: {exc}"
        ) from exc


def _validate_positive_int(name: str, value: object) -> int:
    """Validate that ``value`` is a Python ``int`` >= 1 (explicitly excluding ``bool``).

    Args:
        name: parameter name used in error messages.
        value: candidate integer value.

    Returns:
        Validated integer value.

    Raises:
        ValueError: ``value`` is a ``bool``, not an ``int``, or less than ``1``.
    """
    # In Python bool subclasses int, so exclude bool explicitly before checking int range.
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be an int >= 1 (not bool); got {value!r}")
    return value


def _group_duplicate_hashes(file_hash_pairs: list[tuple[str, str]]) -> list[list[str]]:
    """Group file paths that share an identical SHA-256 digest (count >= 2).

    Args:
        file_hash_pairs: list of ``(file_path_str, sha256_hex)`` pairs.

    Returns:
        Deterministically sorted list of sorted file-path lists for every hash appearing >= 2 times.
    """
    # Map each SHA-256 digest to all file paths carrying that exact content hash.
    by_hash: dict[str, list[str]] = {}
    for file_str, digest in file_hash_pairs:
        by_hash.setdefault(digest, []).append(file_str)
    # Keep only duplicate groups (2+ files) and sort both inner and outer lists deterministically.
    return sorted(sorted(files) for files in by_hash.values() if len(files) >= 2)


def discover_raw_images(
    raw_dir: pathlib.Path | str,
    *,
    default_session: str | None = None,
) -> list[dict[str, str]]:
    """Discover, verify, and hash raw image files under ``raw_dir``.

    Images stored inside depth-1 subdirectories ``<raw_dir>/<session>/...`` inherit
    ``session = subdir.name`` (recursively within each session directory, skipping hidden
    dot-files and dot-directories). Direct child image files of ``raw_dir`` require a non-empty
    ``default_session``.

    Args:
        raw_dir: root directory containing raw session subdirectories or image files.
        default_session: optional fallback session ID for image files placed directly in ``raw_dir``.

    Returns:
        List of ``{"file", "session", "sha256"}`` dictionaries with POSIX relative ``file`` paths,
        sorted deterministically by ``(session, file)``.

    Raises:
        FileNotFoundError: ``raw_dir`` does not exist.
        ValueError: ``raw_dir`` is not a directory, ``default_session`` is invalid, a direct child
            image exists without ``default_session``, zero supported images are found, or any image
            fails Pillow decode verification.
    """
    # Normalize raw_dir and verify it exists as a directory.
    raw_path = pathlib.Path(raw_dir)
    if not raw_path.exists():
        raise FileNotFoundError(f"raw image directory not found: {raw_path}")
    if not raw_path.is_dir():
        raise ValueError(f"raw_dir must be a directory: {raw_path}")

    # Validate optional default_session before scanning the filesystem.
    normalized_default_session: str | None = None
    if default_session is not None:
        if not isinstance(default_session, str) or not default_session.strip():
            raise ValueError(
                f"default_session must be a non-empty string when provided; got {default_session!r}"
            )
        normalized_default_session = default_session.strip()

    # Resolve raw_dir once so all relative POSIX paths are computed from a canonical root.
    raw_dir_resolved = raw_path.resolve()
    # Collect (session, relative_posix_path, absolute_path) tuples prior to verification.
    discovered: list[tuple[str, str, pathlib.Path]] = []

    # Inspect direct children of raw_dir in deterministic name order.
    for entry in sorted(raw_dir_resolved.iterdir(), key=lambda p: p.name):
        # Skip hidden dotfiles and dot-directories (e.g. .git, .DS_Store, .ipynb_checkpoints).
        if entry.name.startswith("."):
            continue

        if entry.is_dir():
            # Depth-1 subdirectory name defines the session identifier.
            if not entry.name.strip():
                raise ValueError(
                    f"session subdirectory name must not be blank: {entry}"
                )
            session_id = entry.name

            # Walk recursively inside the session directory, pruning hidden dot-directories.
            for dirpath, dirnames, filenames in os.walk(entry):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                for filename in sorted(filenames):
                    # Skip hidden dotfiles inside session subdirectories.
                    if filename.startswith("."):
                        continue
                    file_path = pathlib.Path(dirpath) / filename
                    # Ignore non-image files (e.g. .csv, .txt, .md).
                    if file_path.suffix.lower() not in IMAGE_EXTENSIONS:
                        continue
                    rel_posix = file_path.relative_to(raw_dir_resolved).as_posix()
                    discovered.append((session_id, rel_posix, file_path))

        elif entry.is_file():
            # Ignore non-image files placed directly under raw_dir.
            if entry.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            # Direct child images require an explicit default_session to prevent silent misgrouping.
            if normalized_default_session is None:
                raise ValueError(
                    f"direct image file {entry.name!r} found in {raw_path}; place photos inside "
                    "<raw_dir>/<session>/ subdirectories or pass default_session"
                )
            rel_posix = entry.relative_to(raw_dir_resolved).as_posix()
            discovered.append((normalized_default_session, rel_posix, entry))

    # Reject empty directories or directories containing only non-image files.
    if not discovered:
        raise ValueError(
            f"no supported image files ({', '.join(IMAGE_EXTENSIONS)}) found under {raw_path}"
        )

    # Validate every session entry matches neutral ASCII identifier rules (A-004).
    results: list[dict[str, str]] = []
    for session_id, rel_posix, file_path in discovered:
        if NEUTRAL_SESSION_RE.fullmatch(session_id) is None:
            raise ValueError(
                f"session ID {session_id!r} must match {NEUTRAL_SESSION_RE.pattern}"
            )
        _verify_image_file(file_path)
        digest = file_sha256(file_path)
        results.append(
            {
                "file": rel_posix,
                "session": session_id,
                "sha256": digest,
            }
        )

    # Sort deterministically by (session, file) per the frozen contract.
    results.sort(key=lambda item: (item["session"], item["file"]))
    logger.debug("Discovered %d verified raw images under %s", len(results), raw_path)
    return results


def sanitize_raw_directory(
    input_dir: pathlib.Path | str,
    output_dir: pathlib.Path | str,
    *,
    default_session: str | None = None,
    quality: int = 95,
) -> dict[str, object]:
    """Re-encode raw photos into ``output_dir`` with EXIF baked/stripped before hashing (A-005).

    Args:
        input_dir: source raw photo root organised by neutral session folders.
        output_dir: destination directory mirroring relative ``<session>/...`` layout.
        default_session: optional fallback neutral session ID for top-level photos in ``input_dir``.
        quality: JPEG encoding quality (``1..100``).

    Returns:
        Zero-PII summary dictionary with ``input_dir``, ``output_dir``, ``image_count``,
        and ``files`` (list of ``{"file", "session", "sha256"}``).
    """
    in_root = pathlib.Path(input_dir).resolve()
    out_root = pathlib.Path(output_dir).resolve()
    if in_root == out_root:
        raise ValueError(f"output_dir must differ from input_dir: {out_root}")

    discovered = discover_raw_images(in_root, default_session=default_session)
    # Fail fast before writing anything if any destination file already exists.
    for item in discovered:
        dst_file = out_root / item["file"]
        if dst_file.exists():
            raise FileExistsError(f"sanitized output file already exists: {dst_file}")

    sanitized_entries: list[dict[str, str]] = []
    for item in discovered:
        src_file = in_root / item["file"]
        dst_file = out_root / item["file"]
        clean_sha = sanitize_image_strip_metadata(src_file, dst_file, quality=quality)
        sanitized_entries.append(
            {
                "file": item["file"],
                "session": item["session"],
                "sha256": clean_sha,
            }
        )
    return {
        "input_dir": str(pathlib.Path(input_dir)),
        "output_dir": str(pathlib.Path(output_dir)),
        "image_count": len(sanitized_entries),
        "files": sanitized_entries,
    }


def init_label_template(
    raw_dir: pathlib.Path | str,
    output_csv: pathlib.Path | str,
    *,
    default_session: str | None = None,
    overwrite: bool = False,
) -> dict[str, object]:
    """Scan ``raw_dir`` and write a pre-filled UTF-8 CSV labelling template to ``output_csv``.

    Args:
        raw_dir: directory containing raw B-12 photos (in ``<session>/`` subdirectories or with
            ``default_session``).
        output_csv: explicit destination path for the labelling template CSV.
        default_session: optional fallback session ID for direct child images of ``raw_dir``.
        overwrite: when False (default), refuse to overwrite an existing ``output_csv``.

    Returns:
        Zero-PII summary dictionary with keys ``output_csv``, ``image_count``, ``session_count``,
        ``sessions``, and ``duplicate_sha256_groups``.

    Raises:
        FileExistsError: ``output_csv`` already exists and ``overwrite`` is False.
        FileNotFoundError: ``raw_dir`` does not exist.
        ValueError: ``raw_dir`` discovery or Pillow verification fails.
    """
    # Enforce overwrite guard before scanning or creating directories.
    out_path = pathlib.Path(output_csv)
    if out_path.exists() and not overwrite:
        raise FileExistsError(
            f"label template already exists (pass overwrite=True to replace): {out_path}"
        )

    # Discover, verify, and hash all supported raw images.
    items = discover_raw_images(raw_dir, default_session=default_session)

    # Identify exact duplicate content groups (>= 2 files sharing the same SHA-256).
    duplicate_sha256_groups = _group_duplicate_hashes(
        [(item["file"], item["sha256"]) for item in items]
    )
    sorted_sessions = sorted({item["session"] for item in items})

    # Ensure destination parent directory exists and write UTF-8 CSV (no BOM).
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(LABEL_TEMPLATE_COLUMNS))
        writer.writeheader()
        for item in items:
            # Pre-populate file, session, and sha256; leave human-labelled fields blank.
            writer.writerow(
                {
                    "file": item["file"],
                    "session": item["session"],
                    "sha256": item["sha256"],
                    "consent": "",
                    "size_band": "",
                    "ground_truth": "",
                    "doc_type": "",
                    "redacted_checked": "",
                    "target_in_crop": "",
                    "notes": "",
                }
            )

    logger.info(
        "Wrote label template %s (%d images, %d sessions)",
        out_path,
        len(items),
        len(sorted_sessions),
    )
    return {
        "output_csv": str(out_path),
        "image_count": len(items),
        "session_count": len(sorted_sessions),
        "sessions": sorted_sessions,
        "duplicate_sha256_groups": duplicate_sha256_groups,
    }


def _resolve_session_splits(
    parsed_rows: list[dict[str, object]],
    *,
    has_split_col: bool,
    dev_ratio: float,
    seed: int,
    session_splits: Mapping[str, str] | None,
    pinned_dev: Sequence[str] | None = None,
) -> dict[str, str]:
    """Determine the ``"dev"`` / ``"test"`` split assignment for every unique session.

    Precedence:
    1. Explicit ``session_splits`` mapping argument when provided.
    2. Pre-filled ``split`` column in the labels CSV when present and populated on any row.
    3. Deterministic ``assign_session_splits`` using ``dev_ratio``, ``seed``, and optional ``pinned_dev``.
    """
    unique_sessions = sorted({str(row["session"]) for row in parsed_rows})
    pinned_set = set(pinned_dev) if pinned_dev is not None else set()

    # Precedence 1: caller-supplied session_splits mapping.
    if session_splits is not None:
        if not isinstance(session_splits, Mapping):
            raise ValueError(
                f"session_splits must be a Mapping; got {type(session_splits).__name__}"
            )
        # Validate every key and value in the supplied mapping.
        for key, val in session_splits.items():
            if not isinstance(key, str) or NEUTRAL_SESSION_RE.fullmatch(key) is None:
                raise ValueError(
                    f"session_splits keys must match {NEUTRAL_SESSION_RE.pattern}; got {key!r}"
                )
            if not isinstance(val, str) or val not in VALID_SPLITS:
                raise ValueError(
                    f"session_splits[{key!r}] must be one of {VALID_SPLITS}; got {val!r}"
                )
        # Ensure every session discovered in the labels CSV is covered.
        missing_sessions = [s for s in unique_sessions if s not in session_splits]
        if missing_sessions:
            raise ValueError(
                f"session_splits is missing sessions present in labels CSV: {missing_sessions}"
            )
        for pin_id in sorted(pinned_set):
            if session_splits.get(pin_id) != "dev":
                raise ValueError(
                    f"pinned_dev session {pin_id!r} conflicts with session_splits assignment"
                )
        return {s: session_splits[s] for s in unique_sessions}

    # Precedence 2: CSV "split" column when present and any row provides a non-blank split.
    if has_split_col and any(str(row["csv_split"]) != "" for row in parsed_rows):
        session_to_split: dict[str, str] = {}
        leaking_sessions: set[str] = set()
        for row in parsed_rows:
            row_label = str(row["row_label"])
            session_id = str(row["session"])
            split_val = str(row["csv_split"])
            # When CSV split mode is active, every row must specify a valid split.
            if split_val not in VALID_SPLITS:
                raise ValueError(
                    f"{row_label}: 'split' must be one of {VALID_SPLITS} when any row sets 'split'; "
                    f"got {split_val!r}"
                )
            existing = session_to_split.get(session_id)
            if existing is not None and existing != split_val:
                leaking_sessions.add(session_id)
            session_to_split[session_id] = split_val
        if leaking_sessions:
            raise ValueError(
                f"cross-split session leakage in labels CSV for sessions: {sorted(leaking_sessions)}"
            )
        for pin_id in sorted(pinned_set):
            if session_to_split.get(pin_id) != "dev":
                raise ValueError(
                    f"pinned_dev session {pin_id!r} conflicts with CSV split column"
                )
        return session_to_split

    # Precedence 3: deterministic session-level split assignment (preserving pinned_dev).
    return assign_session_splits(
        unique_sessions,
        dev_ratio=dev_ratio,
        seed=seed,
        pinned_dev=pinned_dev,
    )


def build_manifest_from_labels(
    labels_csv: pathlib.Path | str,
    raw_dir: pathlib.Path | str,
    output_csv: pathlib.Path | str,
    *,
    dev_ratio: float = 0.6,
    seed: int = 0,
    session_splits: Mapping[str, str] | None = None,
    pinned_dev: Sequence[str] | None = None,
    path_base: pathlib.Path | str | None = None,
    allow_duplicate_hashes: bool = False,
    ground_truth_sidecar: pathlib.Path | str | None = None,
) -> dict[str, object]:
    """Validate a human-filled labels CSV and write a write-once split manifest CSV.

    Enforces physical redaction confirmation (``redacted_checked == "yes"``), coded consent
    (``VALID_CONSENT_CODES``), neutral session/file identifiers, EXIF metadata rejection,
    relative path containment, Pillow image verification, SHA-256 verification, optional sidecar
    isolation for real drug-bag ground truth, write-once immutability on ``output_csv``, and
    unconditional cross-split duplicate blocking.
    """
    # 1. Write-once immutability guard (EVALUATION_PROTOCOL.md section 2).
    out_path = pathlib.Path(output_csv)
    if out_path.exists():
        raise FileExistsError(
            f"manifest output already exists and is write-once (create a new file such as "
            f"split_v2.csv instead): {out_path}"
        )

    # Validate optional ground-truth sidecar path early (write-once & ignored-path check).
    sidecar_path: pathlib.Path | None = (
        pathlib.Path(ground_truth_sidecar) if ground_truth_sidecar is not None else None
    )
    if sidecar_path is not None:
        if sidecar_path.exists():
            raise FileExistsError(
                f"ground_truth_sidecar already exists and is write-once: {sidecar_path}"
            )
        ensure_safe_derived_output(get_raw_data_dir() / "sidecar_guard", sidecar_path)

    # 2. Verify labels_csv and raw_dir exist and have the expected filesystem types.
    labels_path = pathlib.Path(labels_csv)
    if not labels_path.is_file():
        raise FileNotFoundError(f"labels CSV not found: {labels_path}")

    raw_path = pathlib.Path(raw_dir)
    if not raw_path.exists():
        raise FileNotFoundError(f"raw image directory not found: {raw_path}")
    if not raw_path.is_dir():
        raise ValueError(f"raw_dir must be a directory: {raw_path}")
    resolved_raw = raw_path.resolve()

    # Validate explicit path_base early before scanning or writing anything.
    explicit_base: pathlib.Path | None = None
    if path_base is not None:
        base_candidate = pathlib.Path(path_base)
        if not base_candidate.is_dir():
            raise ValueError(f"path_base must be an existing directory: {base_candidate}")
        explicit_base = base_candidate.resolve()

    # 3. Read labels_csv via shared utf-8-sig reader (surplus/missing cell rejection, A-001).
    parsed_rows: list[dict[str, object]] = []
    seen_norm_files: set[str] = set()
    fieldnames, raw_rows = read_manifest_rows(labels_path)
    missing_required = [
        col for col in _REQUIRED_LABEL_COLUMNS if col not in fieldnames
    ]
    if missing_required:
        raise ValueError(
            f"labels CSV {labels_path} is missing required columns: {missing_required}"
        )

    has_sha256_col = "sha256" in fieldnames
    has_split_col = "split" in fieldnames
    present_optional_cols = [
        col for col in _OPTIONAL_METADATA_COLUMNS if col in fieldnames
    ]

    # Validate every data row (CSV line numbers start at 2 after the header row).
    for row_num, raw_row in enumerate(raw_rows, start=2):
        row_label = f"row {row_num}"

        # Validate file path: non-blank, strictly relative, contained within raw_dir, existing.
        file_str = raw_row["file"].strip()
        if not file_str:
            raise ValueError(f"{row_label}: 'file' must be a non-empty string")
        rel_path = pathlib.Path(file_str)
        if rel_path.is_absolute() or rel_path.anchor != "":
            raise ValueError(
                f"{row_label}: 'file' must be a relative path inside raw_dir; got {file_str!r}"
            )
        candidate = (resolved_raw / rel_path).resolve()
        if not candidate.is_relative_to(resolved_raw):
            raise ValueError(
                f"{row_label}: 'file' escapes raw_dir (path traversal rejected): {file_str!r}"
            )
        if not candidate.is_file():
            raise FileNotFoundError(
                f"{row_label}: referenced image file not found under raw_dir: {candidate}"
            )

        # Normalize relative POSIX path and reject duplicate file rows or non-neutral path segments.
        norm_rel = candidate.relative_to(resolved_raw).as_posix()
        if any(NEUTRAL_FILE_SEGMENT_RE.fullmatch(seg) is None for seg in norm_rel.split("/")):
            raise ValueError(
                f"{row_label}: relative 'file' segments must match {NEUTRAL_FILE_SEGMENT_RE.pattern}; "
                f"got {norm_rel!r}"
            )
        if norm_rel in seen_norm_files:
            raise ValueError(f"{row_label}: duplicate 'file' entry {norm_rel!r}")
        seen_norm_files.add(norm_rel)

        # Validate neutral session ID and coded consent taxonomy (A-004).
        session_val = raw_row["session"].strip()
        if NEUTRAL_SESSION_RE.fullmatch(session_val) is None:
            raise ValueError(
                f"{row_label}: 'session' must match {NEUTRAL_SESSION_RE.pattern}; got {session_val!r}"
            )

        consent_val = raw_row["consent"].strip()
        if consent_val not in VALID_CONSENT_CODES:
            raise ValueError(
                f"{row_label}: 'consent' must be one of {VALID_CONSENT_CODES}; got {consent_val!r}"
            )

        size_band_val = raw_row["size_band"].strip()
        if size_band_val not in VALID_SIZE_BANDS:
            raise ValueError(
                f"{row_label}: 'size_band' must be one of {VALID_SIZE_BANDS}; got {size_band_val!r}"
            )

        ground_truth_val = raw_row["ground_truth"].strip()
        if not ground_truth_val:
            raise ValueError(f"{row_label}: 'ground_truth' must be non-empty")

        # Enforce physical redaction confirmation gate before any photo enters a manifest.
        redacted_val = raw_row["redacted_checked"].strip().lower()
        if redacted_val != "yes":
            raise ValueError(
                f"{row_label}: 'redacted_checked' must be 'yes' to confirm physical PII redaction; "
                f"got {raw_row['redacted_checked'].strip()!r}"
            )

        # Validate optional metadata columns when present in the labels CSV.
        optional_values: dict[str, str] = {}
        if "redacted_checked" in present_optional_cols:
            optional_values["redacted_checked"] = redacted_val

        doc_type_val = ""
        if "doc_type" in present_optional_cols:
            doc_type_val = raw_row["doc_type"].strip()
            if doc_type_val and doc_type_val not in VALID_DOC_TYPES:
                raise ValueError(
                    f"{row_label}: 'doc_type' must be one of {VALID_DOC_TYPES}; got {doc_type_val!r}"
                )
            optional_values["doc_type"] = doc_type_val

        # Real drug-bag ground truth must never enter tracked manifests in plaintext (A-004).
        if (
            doc_type_val == "drug_bag"
            and consent_val != "mockup"
            and SIDECAR_GROUND_TRUTH_RE.fullmatch(ground_truth_val) is None
            and sidecar_path is None
        ):
            raise ValueError(
                f"{row_label}: real 'drug_bag' photos (consent={consent_val!r}) require "
                "--ground-truth-sidecar (under data/private/) or consent='mockup'"
            )

        if "target_in_crop" in present_optional_cols:
            tic_val = raw_row["target_in_crop"].strip().lower()
            if tic_val and tic_val not in _VALID_TARGET_IN_CROP:
                raise ValueError(
                    f"{row_label}: 'target_in_crop' must be one of "
                    f"{sorted(_VALID_TARGET_IN_CROP)}; got {raw_row['target_in_crop'].strip()!r}"
                )
            optional_values["target_in_crop"] = tic_val

        if "target_box" in present_optional_cols:
            optional_values["target_box"] = raw_row["target_box"].strip()

        if "notes" in present_optional_cols:
            optional_values["notes"] = raw_row["notes"].strip()

        # Verify clean Pillow decoding, absence of EXIF metadata (A-005), and exact SHA-256.
        _verify_image_file(candidate)
        if has_image_exif(candidate):
            raise ValueError(
                f"{row_label}: EXIF metadata detected in {norm_rel!r}; run 'sanitize' first"
            )
        actual_sha256 = file_sha256(candidate)

        if has_sha256_col:
            csv_sha256 = raw_row["sha256"].strip()
            if csv_sha256 and csv_sha256 != actual_sha256:
                raise ValueError(
                    f"{row_label}: 'sha256' mismatch for {norm_rel!r}: "
                    f"expected {csv_sha256!r}, computed {actual_sha256!r}"
                )

        parsed_rows.append(
            {
                "row_label": row_label,
                "candidate": candidate,
                "norm_rel": norm_rel,
                "session": session_val,
                "consent": consent_val,
                "size_band": size_band_val,
                "ground_truth": ground_truth_val,
                "sha256": actual_sha256,
                "csv_split": raw_row["split"].strip() if has_split_col else "",
                "optional_values": optional_values,
            }
        )

    # Reject labels CSV files that have a valid header but zero data rows.
    if not parsed_rows:
        raise ValueError(f"labels CSV contains zero data rows: {labels_path}")

    # 4. Resolve dev/test split assignment per session (respecting pinned_dev when set).
    resolved_splits = _resolve_session_splits(
        parsed_rows,
        has_split_col=has_split_col,
        dev_ratio=dev_ratio,
        seed=seed,
        session_splits=session_splits,
        pinned_dev=pinned_dev,
    )

    # 5. Enforce content-hash duplicate guards across and within splits.
    files_by_hash: dict[str, list[str]] = {}
    splits_by_hash: dict[str, set[str]] = {}
    for row in parsed_rows:
        digest = str(row["sha256"])
        norm_rel = str(row["norm_rel"])
        split_val = resolved_splits[str(row["session"])]
        files_by_hash.setdefault(digest, []).append(norm_rel)
        splits_by_hash.setdefault(digest, set()).add(split_val)

    cross_split_dups = sorted(
        sorted(files_by_hash[digest])
        for digest, split_set in splits_by_hash.items()
        if "dev" in split_set and "test" in split_set
    )
    if cross_split_dups:
        raise ValueError(
            f"cross-split duplicate image SHA-256 detected (forbidden across dev/test): "
            f"{cross_split_dups}"
        )

    within_split_dups = sorted(
        sorted(files) for files in files_by_hash.values() if len(files) >= 2
    )
    if within_split_dups and not allow_duplicate_hashes:
        raise ValueError(
            f"duplicate image SHA-256 detected within split (pass allow_duplicate_hashes=True "
            f"only if intentional): {within_split_dups}"
        )

    # 6. Resolve output base directory for storing relative POSIX 'file' paths (neutral segments only).
    candidates = [pathlib.Path(row["candidate"]) for row in parsed_rows]
    if explicit_base is not None:
        for candidate in candidates:
            if not candidate.is_relative_to(explicit_base):
                raise ValueError(
                    f"image path {candidate} is outside specified path_base {explicit_base}"
                )
        resolved_base = explicit_base
    else:
        candidate_bases = (
            out_path.resolve().parent,
            _REPO_ROOT.resolve(),
            resolved_raw,
        )
        resolved_base = resolved_raw
        for base_option in candidate_bases:
            if all(candidate.is_relative_to(base_option) for candidate in candidates):
                rel_ok = all(
                    all(
                        NEUTRAL_FILE_SEGMENT_RE.fullmatch(seg) is not None
                        for seg in candidate.relative_to(base_option).as_posix().split("/")
                    )
                    for candidate in candidates
                )
                if rel_ok:
                    resolved_base = base_option
                    break

    # 7. Construct normalized manifest rows (optionally offloading ground truth to sidecar).
    out_rows: list[dict[str, str]] = []
    sidecar_entries: dict[str, str] = {}
    for row in parsed_rows:
        candidate = pathlib.Path(row["candidate"])
        session_val = str(row["session"])
        gt_raw = str(row["ground_truth"])
        img_sha = str(row["sha256"])
        if sidecar_path is not None and SIDECAR_GROUND_TRUTH_RE.fullmatch(gt_raw) is None:
            gt_digest = hashlib.sha256(gt_raw.encode("utf-8")).hexdigest()
            sidecar_entries[img_sha] = gt_raw
            gt_manifest_val = f"sha256:{gt_digest}"
        else:
            gt_manifest_val = gt_raw

        out_row: dict[str, str] = {
            "file": candidate.relative_to(resolved_base).as_posix(),
            "session": session_val,
            "split": resolved_splits[session_val],
            "sha256": img_sha,
            "consent": str(row["consent"]),
            "size_band": str(row["size_band"]),
            "ground_truth": gt_manifest_val,
        }
        optional_values = row["optional_values"]
        if isinstance(optional_values, dict):
            for col in present_optional_cols:
                out_row[col] = str(optional_values.get(col, ""))
        out_rows.append(out_row)

    # Write sidecar exclusively before write-once manifest creation when sidecar mode is enabled.
    if sidecar_path is not None:
        sidecar_path.parent.mkdir(parents=True, exist_ok=True)
        with sidecar_path.open("x", encoding="utf-8") as sfh:
            sfh.write(json.dumps(sidecar_entries, indent=2, ensure_ascii=True) + "\n")

    # Write the validated manifest CSV exclusively (write-once policy, A-016).
    write_manifest(out_rows, out_path)

    # 8. Run immediate readiness audit against the newly written manifest with hash verification.
    readiness = audit_pilot_readiness(
        out_path,
        base_dir=resolved_base,
        verify_hashes=True,
    )

    logger.info(
        "Built manifest %s (%s rows, pilot_ready=%s, confirmatory_test_ready=%s)",
        out_path,
        readiness["total_rows"],
        readiness["pilot_ready"],
        readiness["confirmatory_test_ready"],
    )
    summary_out: dict[str, object] = {
        "output_csv": str(out_path),
        "base_dir": str(resolved_base),
        "total_rows": readiness["total_rows"],
        "splits": readiness["splits"],
        "sessions": readiness["sessions"],
        "by_size_band": readiness["by_size_band"],
        "readiness": readiness,
    }
    if sidecar_path is not None:
        summary_out["ground_truth_sidecar"] = str(sidecar_path)
    return summary_out


def audit_pilot_readiness(
    manifest_path: pathlib.Path | str,
    *,
    base_dir: pathlib.Path | str | None = None,
    verify_hashes: bool = True,
    min_dev_sessions: int = 2,
    min_photos_per_dev_cell: int = 2,
    min_test_sessions: int = 6,
) -> dict[str, object]:
    """Audit a validated manifest for B-12 dev-pilot balance and confirmatory test readiness.

    Validates the manifest via ``eval.manifest.validate_manifest`` (requiring consent), then
    inspects session-by-size-band coverage, duplicate SHA-256 content hashes, and optional
    ``target_in_crop`` completeness without returning any PII strings.

    Args:
        manifest_path: path to the split manifest CSV file.
        base_dir: optional base directory for resolving relative ``file`` paths.
        verify_hashes: when True (default), verify every referenced file's SHA-256 on disk.
        min_dev_sessions: minimum balanced dev sessions required for ``pilot_ready`` (default 2).
        min_photos_per_dev_cell: minimum photos per ``(dev_session, size_band)`` cell (default 2).
        min_test_sessions: minimum complete test sessions required for ``confirmatory_test_ready``
            (default 6).

    Returns:
        Zero-PII readiness report dictionary with keys ``manifest``, ``total_rows``, ``splits``,
        ``sessions``, ``by_size_band``, ``session_band_counts``, ``complete_dev_sessions``,
        ``balanced_dev_sessions``, ``complete_test_sessions``, ``deficient_dev_cells``,
        ``duplicate_sha256_groups``, ``cross_split_duplicate_sha256``, ``pilot_ready``,
        ``confirmatory_test_ready``, and ``warnings``.

    Raises:
        FileNotFoundError: ``manifest_path`` or a referenced image file does not exist.
        ValueError: threshold parameters are invalid (non-int, bool, or < 1) or manifest
            validation fails.
    """
    # Validate integer threshold arguments strictly (rejecting bool and values < 1).
    min_dev = _validate_positive_int("min_dev_sessions", min_dev_sessions)
    min_cell = _validate_positive_int("min_photos_per_dev_cell", min_photos_per_dev_cell)
    min_test = _validate_positive_int("min_test_sessions", min_test_sessions)

    # Run canonical manifest schema, session-leakage, consent, file, and hash validation.
    summary = validate_manifest(
        manifest_path,
        base_dir=base_dir,
        verify_hashes=verify_hashes,
        require_consent=True,
    )

    # Extract sorted dev and test session lists from the validated summary.
    sessions_summary = summary["sessions"]
    dev_sessions: list[str] = list(sessions_summary["dev"])  # type: ignore[index]
    test_sessions: list[str] = list(sessions_summary["test"])  # type: ignore[index]

    # Initialize deterministic session -> {small, medium, large} count table.
    session_band_counts: dict[str, dict[str, int]] = {
        session_id: {band: 0 for band in VALID_SIZE_BANDS}
        for session_id in sorted(dev_sessions + test_sessions)
    }

    # Track file lists and split membership per SHA-256 digest, plus target_in_crop completeness.
    file_hash_pairs: list[tuple[str, str]] = []
    files_by_hash: dict[str, list[str]] = {}
    splits_by_hash: dict[str, set[str]] = {}
    has_target_in_crop_col = False
    unknown_target_in_crop_count = 0

    # Re-read the validated manifest CSV via shared utf-8-sig reader to compute cell counts.
    fieldnames, validated_rows = read_manifest_rows(manifest_path)
    has_target_in_crop_col = "target_in_crop" in fieldnames

    for row in validated_rows:
        session_id = row["session"]
        split_val = row["split"]
        band = row["size_band"]
        file_val = row["file"]
        digest = row["sha256"]

        session_band_counts[session_id][band] += 1
        file_hash_pairs.append((file_val, digest))
        files_by_hash.setdefault(digest, []).append(file_val)
        splits_by_hash.setdefault(digest, set()).add(split_val)

        if has_target_in_crop_col:
            tic_val = row.get("target_in_crop", "").strip().lower()
            if tic_val not in ("true", "false"):
                unknown_target_in_crop_count += 1

    # Classify sessions by completeness (>= 1 per band) and dev pilot balance (>= min_cell per band).
    complete_dev_sessions = [
        s for s in dev_sessions
        if all(session_band_counts[s][b] >= 1 for b in VALID_SIZE_BANDS)
    ]
    balanced_dev_sessions = [
        s for s in dev_sessions
        if all(session_band_counts[s][b] >= min_cell for b in VALID_SIZE_BANDS)
    ]
    complete_test_sessions = [
        s for s in test_sessions
        if all(session_band_counts[s][b] >= 1 for b in VALID_SIZE_BANDS)
    ]

    # Collect every deficient (dev_session, size_band) cell sorted deterministically.
    deficient_dev_cells: list[dict[str, object]] = []
    for session_id in dev_sessions:
        for band in sorted(VALID_SIZE_BANDS):
            count = session_band_counts[session_id][band]
            if count < min_cell:
                deficient_dev_cells.append(
                    {
                        "session": session_id,
                        "size_band": band,
                        "count": count,
                        "needed": min_cell,
                    }
                )

    # Compute overall and cross-split duplicate SHA-256 groups.
    duplicate_sha256_groups = _group_duplicate_hashes(file_hash_pairs)
    cross_split_duplicate_sha256 = sorted(
        sorted(files_by_hash[digest])
        for digest, split_set in splits_by_hash.items()
        if "dev" in split_set and "test" in split_set
    )

    # Determine pilot and confirmatory readiness booleans.
    pilot_ready = (
        len(balanced_dev_sessions) >= min_dev
        and len(cross_split_duplicate_sha256) == 0
    )
    confirmatory_test_ready = (
        len(complete_test_sessions) >= min_test
        and len(cross_split_duplicate_sha256) == 0
    )

    # Build human-readable non-fatal readiness warnings.
    warnings: list[str] = []
    if len(balanced_dev_sessions) < min_dev:
        warnings.append(
            f"dev pilot requires >= {min_dev} balanced dev sessions (>= {min_cell} photos/band); "
            f"found {len(balanced_dev_sessions)}"
        )
    if len(complete_test_sessions) < min_test:
        warnings.append(
            f"confirmatory test requires >= {min_test} complete test sessions (>= 1 photo/band); "
            f"found {len(complete_test_sessions)}"
        )
    if cross_split_duplicate_sha256:
        warnings.append(
            f"cross-split duplicate SHA-256 images detected ({len(cross_split_duplicate_sha256)} group(s))"
        )
    elif duplicate_sha256_groups:
        warnings.append(
            f"within-split duplicate SHA-256 images detected ({len(duplicate_sha256_groups)} group(s))"
        )
    if not has_target_in_crop_col:
        warnings.append(
            "optional column 'target_in_crop' is absent; populate it before running eval/dev_pilot.py"
        )
    elif unknown_target_in_crop_count > 0:
        warnings.append(
            f"{unknown_target_in_crop_count} row(s) have blank or 'unknown' target_in_crop values"
        )

    return {
        "manifest": summary["manifest"],
        "total_rows": summary["total_rows"],
        "splits": summary["splits"],
        "sessions": summary["sessions"],
        "by_size_band": summary["by_size_band"],
        "session_band_counts": session_band_counts,
        "complete_dev_sessions": complete_dev_sessions,
        "balanced_dev_sessions": balanced_dev_sessions,
        "complete_test_sessions": complete_test_sessions,
        "deficient_dev_cells": deficient_dev_cells,
        "duplicate_sha256_groups": duplicate_sha256_groups,
        "cross_split_duplicate_sha256": cross_split_duplicate_sha256,
        "pilot_ready": pilot_ready,
        "confirmatory_test_ready": confirmatory_test_ready,
        "warnings": warnings,
    }


def _build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser for ``scripts/build_manifest.py``."""
    parser = argparse.ArgumentParser(
        prog="build_manifest",
        description=(
            "B-12 raw-photo discovery, consent/redaction-gated manifest builder, "
            "and pilot readiness auditor."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcommand 0: sanitize
    san_parser = subparsers.add_parser(
        "sanitize",
        help="Re-encode raw photos with orientation baked in and EXIF/GPS metadata stripped.",
    )
    san_parser.add_argument(
        "--input-dir",
        required=True,
        help="Source directory containing raw session subdirectories or photo files.",
    )
    san_parser.add_argument(
        "--output-dir",
        required=True,
        help="Destination directory for metadata-stripped photo copies.",
    )
    san_parser.add_argument(
        "--default-session",
        default=None,
        help="Optional neutral session ID for top-level photos directly inside --input-dir.",
    )
    san_parser.add_argument(
        "--quality",
        type=int,
        default=95,
        help="JPEG encoding quality 1..100 when saving JPEG outputs (default: 95).",
    )

    # Subcommand 1: init-labels
    init_parser = subparsers.add_parser(
        "init-labels",
        help="Scan a raw photo directory and generate a pre-filled UTF-8 labels CSV template.",
    )
    init_parser.add_argument(
        "--raw-dir",
        required=True,
        help="Root directory containing raw session subdirectories or photo files.",
    )
    init_parser.add_argument(
        "--output",
        required=True,
        help="Destination path for the generated labels template CSV.",
    )
    init_parser.add_argument(
        "--default-session",
        default=None,
        help="Optional session ID assigned to direct child image files inside --raw-dir.",
    )
    init_parser.add_argument(
        "--overwrite",
        action="store_true",
        default=False,
        help="Allow overwriting an existing labels template CSV at --output.",
    )

    # Subcommand 2: build
    build_parser = subparsers.add_parser(
        "build",
        help="Validate a filled labels CSV and write a write-once split manifest CSV.",
    )
    build_parser.add_argument(
        "--labels",
        required=True,
        help="Path to the human-filled labels CSV file.",
    )
    build_parser.add_argument(
        "--raw-dir",
        required=True,
        help="Root directory containing the referenced raw photo files.",
    )
    build_parser.add_argument(
        "--output",
        required=True,
        help="Destination path for the write-once split manifest CSV (e.g. split.csv).",
    )
    build_parser.add_argument(
        "--dev-ratio",
        type=float,
        default=0.6,
        help="Target fraction of sessions assigned to dev, in (0.0, 1.0) (default: 0.6).",
    )
    build_parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="Integer random seed for deterministic session-level splitting (default: 0).",
    )
    build_parser.add_argument(
        "--path-base",
        default=None,
        help="Optional existing base directory for relative 'file' paths stored in the manifest.",
    )
    build_parser.add_argument(
        "--allow-duplicate-hashes",
        action="store_true",
        default=False,
        help="Allow identical image SHA-256 digests within the same split (cross-split still blocked).",
    )
    build_parser.add_argument(
        "--pinned-dev",
        default=None,
        help="Optional comma-separated neutral session IDs kept pinned in 'dev' (A-008).",
    )
    build_parser.add_argument(
        "--ground-truth-sidecar",
        default=None,
        help="Optional write-once git-ignored JSON path storing real drug-bag ground truth outside CSV.",
    )

    # Subcommand 3: check-readiness
    check_parser = subparsers.add_parser(
        "check-readiness",
        help="Audit a validated split manifest for B-12 dev-pilot and confirmatory test readiness.",
    )
    check_parser.add_argument(
        "--manifest",
        required=True,
        help="Path to the split manifest CSV file to audit.",
    )
    check_parser.add_argument(
        "--base-dir",
        default=None,
        help="Optional base directory for resolving relative 'file' paths.",
    )
    check_parser.add_argument(
        "--no-verify-hashes",
        action="store_true",
        default=False,
        help="Skip recomputing file SHA-256 digests on disk.",
    )
    check_parser.add_argument(
        "--min-dev-sessions",
        type=int,
        default=2,
        help="Minimum balanced dev sessions required for pilot_ready (default: 2).",
    )
    check_parser.add_argument(
        "--min-photos-per-dev-cell",
        type=int,
        default=2,
        help="Minimum photos per (dev_session, size_band) cell (default: 2).",
    )
    check_parser.add_argument(
        "--min-test-sessions",
        type=int,
        default=6,
        help="Minimum complete test sessions required for confirmatory_test_ready (default: 6).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for ``init-labels``, ``build``, and ``check-readiness``.

    Args:
        argv: optional argument list (defaults to ``sys.argv[1:]`` when ``None``).

    Returns:
        Exit code ``0`` on success; validation or file errors exit non-zero via ``parser.error``.
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "sanitize":
            result = sanitize_raw_directory(
                args.input_dir,
                args.output_dir,
                default_session=args.default_session,
                quality=args.quality,
            )
        elif args.command == "init-labels":
            result = init_label_template(
                args.raw_dir,
                args.output,
                default_session=args.default_session,
                overwrite=args.overwrite,
            )
        elif args.command == "build":
            pinned_list = (
                [token.strip() for token in args.pinned_dev.split(",") if token.strip()]
                if args.pinned_dev is not None
                else None
            )
            result = build_manifest_from_labels(
                args.labels,
                args.raw_dir,
                args.output,
                dev_ratio=args.dev_ratio,
                seed=args.seed,
                pinned_dev=pinned_list,
                path_base=args.path_base,
                allow_duplicate_hashes=args.allow_duplicate_hashes,
                ground_truth_sidecar=args.ground_truth_sidecar,
            )
        elif args.command == "check-readiness":
            result = audit_pilot_readiness(
                args.manifest,
                base_dir=args.base_dir,
                verify_hashes=not args.no_verify_hashes,
                min_dev_sessions=args.min_dev_sessions,
                min_photos_per_dev_cell=args.min_photos_per_dev_cell,
                min_test_sessions=args.min_test_sessions,
            )
        else:
            parser.error(f"unknown command: {args.command!r}")
            return 2
    except (FileExistsError, FileNotFoundError, ValueError, OSError) as exc:
        parser.error(str(exc))

    # Print single-line pure-ASCII JSON summary (zero PII).
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

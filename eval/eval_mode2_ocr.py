"""Measure Mode 2 OCR error rates through three simulated-vision protocol arms."""

from __future__ import annotations  # Defer annotations until callers inspect them.

import argparse  # Parse and validate CLI options.
import json  # Serialize the result summary to stdout and load optional sidecars.
import math  # Validate finite numeric paired differences during session aggregation.
import platform  # Record platform, CPU architecture and Python version.
import shlex  # Quote the invocation as a single readable command string.
import sys  # Set script import paths and capture the CLI arguments.
import time  # Monotonic clock for zero-PII evaluation stage telemetry (A-004).
from collections.abc import Callable, Mapping, Sequence  # Describe backend and ordered row inputs.
from dataclasses import asdict, replace  # Serialize and copy frozen preset settings.
import hashlib  # Verify SHA-256 digests of sidecar-resolved ground-truth text.
from pathlib import Path  # Resolve manifest paths without assuming platform separators.
from statistics import median  # Aggregate available CERs for each arm.

import cv2  # Decode encoded images as BGR, resize working frames, and identify OpenCV version.
import numpy as np  # Read encoded byte buffers from Unicode paths.

# Anchor standalone imports and repository path formatting at the repository root.
REPO_ROOT = Path(__file__).resolve().parents[1]
# Add the source package and local eval package without duplicating search entries.
for search_path in (str(REPO_ROOT / "src"), str(REPO_ROOT)):
    # The test runner may already have registered either directory.
    if search_path not in sys.path:
        sys.path.insert(0, search_path)  # Put the local directory before installed packages.

from eval.manifest import (  # Canonical manifest schema, reader, validator, and sidecar regex.
    REQUIRED_MANIFEST_COLUMNS,  # Shared 7-column schema including coded consent.
    SIDECAR_GROUND_TRUTH_RE,  # Regex detecting ``sha256:<64hex>`` sidecar pointers.
    read_manifest_rows,  # UTF-8-SIG CSV reader rejecting malformed/surplus columns.
    validate_manifest,  # Full-file schema, split-leakage, consent, EXIF, and hash validator.
)
from eval.mode2_diagnostics import compute_crop_box  # Exact Mode 2 center-crop bounding box geometry.
from eval.ocr import (  # Public OCR adapter, including fixed engine and language defaults.
    DEFAULT_CER_NORMALIZATION,  # Default whitespace-stripped NFKC CER normalization (A-009).
    DEFAULT_OCR_LANG,  # Default language for the selected OCR engine.
    OCR_ENGINE_NAME,  # Distribution name for optional engine version metadata.
    VALID_CER_NORMALIZATIONS,  # Supported CER normalization modes for sensitivity audits.
    compute_cer,  # Preserve re-export compatibility for callers referencing compute_cer.
    compute_cer_details,  # Compute CER plus zero-PII character-count audit fields.
    get_ocr_engine_spec,  # Identify the engine and its language setting.
    read_text,  # Run real OCR or route an image to the injected backend.
)
from eval.records import (  # Public record, provenance, and immutable storage helpers.
    DEFAULT_RESULTS_DIR,  # Default ``work/results/`` directory for duplicate E2 checks.
    file_sha256,  # Streaming SHA-256 file digest helper.
    get_git_blob_sha,  # Track committed manifest blob SHA at HEAD for E2 runs.
    get_git_revision,  # Shared git commit + '+dirty' provenance helper (A-003).
    load_record,  # Read existing records for duplicate E2 / --supersedes verification.
    make_record_id,  # Timestamped immutable record ID constructor.
    write_record,  # Write-once record serializer.
)
from eval.simulate import DEFAULT_PARAMS_VERSION, SUPPORTED_CONDITIONS, simulate  # Versioned simulation API.
from findsee.config import get_manifests_dir  # Dynamic manifest root respecting FINDSEE_DATA_DIR.
from findsee.mode2.cli import build_preset_from_args  # Share slider settings and validation with the demo.
from findsee.mode2.pipeline import MIN_SIDE, enhance  # Minimum side invariant and Mode 2 transform.
from findsee.mode2.presets import PRESETS, get_preset  # Resolve CLI choices and named presets.
from findsee.types import Preset  # Type for a frozen, validated custom preset.

# Default working long-side resolution cap matching the Wearable 720p pipeline (A-010).
DEFAULT_WORKING_MAX_LONG_SIDE = 1280
# The protocol's split file is also the default OCR manifest when it has the OCR columns.
DEFAULT_MANIFEST = REPO_ROOT / "data" / "manifests" / "split.csv"
# Session splits supported by the manifest and CLI.
SPLITS = ("dev", "test")
# Validation choices and summary order for the three labeled text-size groups.
SIZE_BANDS = ("small", "medium", "large")
# Require the canonical 7-column protocol fields (including consent); allow extra labels.
MANIFEST_FIELDS = REQUIRED_MANIFEST_COLUMNS
# These metric keys identify the three arms in protocol order.
CER_FIELDS = ("cer_original", "cer_original_sim", "cer_enhanced_sim")
# The default comparison holds all other preset parameters fixed.
DEFAULT_DENOISERS = ("median", "bilateral", "nlm")

# Public API exported by ``from eval.eval_mode2_ocr import *``.
__all__ = [
    "CER_FIELDS",
    "DEFAULT_DENOISERS",
    "DEFAULT_MANIFEST",
    "DEFAULT_WORKING_MAX_LONG_SIDE",
    "MANIFEST_FIELDS",
    "SIZE_BANDS",
    "SPLITS",
    "compare_denoisers",
    "evaluate_preset",
    "evaluate_sweep",
    "is_target_box_in_crop",
    "load_manifest",
    "load_sweep_specs",
    "main",
    "summarize_by_session",
]

# Accepted case-insensitive string tokens for optional target_in_crop boolean flags.
_TRUE_TOKENS = frozenset({"true", "1", "yes"})
_FALSE_TOKENS = frozenset({"false", "0", "no"})


def _parse_target_in_crop(value: object, *, label: str = "") -> bool | None:
    """Parse an optional ``target_in_crop`` manifest/row value into ``bool | None``.

    Args:
        value: raw value from a CSV cell (``str`` or ``None``) or a direct row dict
            (``bool``, ``str``, or ``None``).
        label: optional file or row identifier used in ``ValueError`` diagnostics.

    Returns:
        ``True`` for ``bool True`` or case-insensitive ``"true"``/``"1"``/``"yes"``;
        ``False`` for ``bool False`` or case-insensitive ``"false"``/``"0"``/``"no"``;
        ``None`` for ``None`` or blank/whitespace-only strings.

    Raises:
        ValueError: ``value`` is any other string token or unsupported type (including non-bool ``int``).
    """
    # Missing or explicitly null values stay None (unannotated crop status).
    if value is None:
        return None
    # Direct boolean values from in-memory row dicts pass through unchanged.
    if isinstance(value, bool):
        return value
    # CSV strings are trimmed and matched case-insensitively against the frozen token set.
    if isinstance(value, str):
        normalized = value.strip().lower()
        if not normalized:
            return None
        if normalized in _TRUE_TOKENS:
            return True
        if normalized in _FALSE_TOKENS:
            return False
    # Reject malformed strings and non-bool types (such as bare ints) rather than coercing silently.
    context = f" for {label!r}" if label else ""
    raise ValueError(
        f"Invalid target_in_crop value {value!r}{context}; expected blank/None, bool, "
        "or one of true/1/yes/false/0/no"
    )


def _validate_session(value: object, *, label: str = "") -> str:
    """Validate that a row or item carries a non-empty stripped ``str`` session identifier.

    Args:
        value: candidate ``session`` field value.
        label: optional file or item index label for error reporting.

    Returns:
        The validated ``str`` session identifier.

    Raises:
        ValueError: ``value`` is missing, not a ``str``, or empty / whitespace-only.
    """
    # Session grouping requires a non-empty string identifier on every evaluated item.
    if not isinstance(value, str) or not value.strip():
        context = f" for {label!r}" if label else ""
        raise ValueError(f"session must be a non-empty string{context}; got {value!r}")
    return value


def _parse_target_box(value: object, *, label: str = "") -> tuple[int, int, int, int] | None:
    """Parse an optional ``target_box`` annotation into ``(x1, y1, x2, y2)`` pixel bounds.

    Args:
        value: ``None``, blank string, ``"x1,y1,x2,y2"`` CSV string, JSON array string,
            or 4-element integer sequence ``(x1, y1, x2, y2)``.
        label: optional row/file identifier used in ``ValueError`` diagnostics.

    Returns:
        Sorted positive-area box ``(x1, y1, x2, y2)`` with ``0 <= x1 < x2`` and
        ``0 <= y1 < y2``, or ``None`` when unannotated.

    Raises:
        ValueError: malformed syntax, wrong coordinate count, booleans/floats,
            negative coordinates, or degenerate box geometry.
    """
    context = f" for {label!r}" if label else ""
    if value is None:
        return None
    raw_items: Sequence[object]
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        # Support comma-separated pixel bounds or JSON array strings in CSV cells.
        if stripped.startswith("["):
            try:
                loaded = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid target_box JSON {value!r}{context}") from exc
            if not isinstance(loaded, list):
                raise ValueError(f"Invalid target_box {value!r}{context}; expected 4 integers")
            raw_items = loaded
        else:
            raw_items = [part.strip() for part in stripped.split(",")]
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        raw_items = value
    else:
        raise ValueError(f"Invalid target_box {value!r}{context}; expected str or 4-int sequence")

    if len(raw_items) != 4:
        raise ValueError(f"target_box must contain 4 integers (x1,y1,x2,y2){context}; got {value!r}")

    coords: list[int] = []
    for item in raw_items:
        if isinstance(item, bool):
            raise ValueError(f"target_box coordinates must be integers, not bool{context}")
        if isinstance(item, int):
            coords.append(item)
        elif isinstance(item, str):
            try:
                coords.append(int(item, 10))
            except ValueError as exc:
                raise ValueError(f"Non-integer coordinate {item!r} in target_box{context}") from exc
        else:
            raise ValueError(f"Invalid coordinate type in target_box{context}: {type(item).__name__}")

    x1, y1, x2, y2 = coords
    if x1 < 0 or y1 < 0 or x2 <= x1 or y2 <= y1:
        raise ValueError(
            f"target_box must satisfy 0 <= x1 < x2 and 0 <= y1 < y2{context}; got {(x1, y1, x2, y2)!r}"
        )
    return (x1, y1, x2, y2)


def is_target_box_in_crop(
    image_height: int,
    image_width: int,
    target_box: tuple[int, int, int, int] | Sequence[int] | str,
    zoom: float,
) -> bool:
    """Return True iff the entire ``target_box`` lies inside the Mode 2 center-crop region (A-011).

    Args:
        image_height: source image height in pixels (``>= 8``).
        image_width: source image width in pixels (``>= 8``).
        target_box: ``(x1, y1, x2, y2)`` pixel bounds relative to the source image.
        zoom: Mode 2 magnification factor (``>= 1.0``).

    Returns:
        ``True`` if ``left <= x1``, ``top <= y1``, ``x2 <= right``, and ``y2 <= bottom``.

    Raises:
        ValueError: ``target_box`` is missing/malformed or extends outside image dimensions.
    """
    parsed = _parse_target_box(target_box)
    if parsed is None:
        raise ValueError("target_box must not be None or blank when checking crop containment")
    # compute_crop_box validates image dimensions (>= MIN_SIDE) and zoom (>= 1.0).
    crop = compute_crop_box(image_height, image_width, zoom)
    x1, y1, x2, y2 = parsed
    if x2 > image_width or y2 > image_height:
        raise ValueError(
            f"target_box {parsed!r} exceeds image bounds ({image_width}x{image_height})"
        )
    return (
        x1 >= int(crop["left"])
        and y1 >= int(crop["top"])
        and x2 <= int(crop["right"])
        and y2 <= int(crop["bottom"])
    )


def _validate_working_max_side(max_long_side: int | None) -> int | None:
    """Validate optional working-resolution cap (``None`` disables downscaling; else int >= ``MIN_SIDE``)."""
    if max_long_side is None:
        return None
    if isinstance(max_long_side, bool) or not isinstance(max_long_side, int) or max_long_side < MIN_SIDE:
        raise ValueError(
            f"working_max_side must be None or an integer >= {MIN_SIDE}; got {max_long_side!r}"
        )
    return max_long_side


def _resize_to_working_size(image: np.ndarray, max_long_side: int | None) -> np.ndarray:
    """Downscale frames whose longer side exceeds ``max_long_side`` using ``INTER_AREA`` (A-010)."""
    limit = _validate_working_max_side(max_long_side)
    if limit is None:
        return image
    height, width = image.shape[:2]
    long_side = max(height, width)
    if long_side <= limit:
        return image
    # Preserve aspect ratio while clamping the longer dimension cleanly to the working cap.
    if width >= height:
        new_w = limit
        new_h = max(MIN_SIDE, int(round(height * (limit / float(width)))))
    else:
        new_h = limit
        new_w = max(MIN_SIDE, int(round(width * (limit / float(height)))))
    return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)


def _load_sidecar_map(sidecar_path: Path | str | None) -> dict[str, str] | None:
    """Load an optional private ground-truth sidecar JSON mapping into memory (A-004)."""
    if sidecar_path is None:
        return None
    path = Path(sidecar_path)
    if not path.is_file():
        raise FileNotFoundError(f"Ground-truth sidecar file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if not isinstance(payload, Mapping) or any(
        not isinstance(k, str) or not isinstance(v, str) for k, v in payload.items()
    ):
        raise ValueError(f"Ground-truth sidecar must be a JSON string-to-string mapping: {path}")
    return dict(payload)


def _resolve_ground_truth_value(
    raw_gt: str,
    *,
    image_sha256: str,
    sidecar_map: Mapping[str, str] | None,
    label: str,
) -> str:
    """Resolve direct text or ``sha256:<64hex>`` sidecar-backed ground truth cleanly (A-004)."""
    if SIDECAR_GROUND_TRUTH_RE.fullmatch(raw_gt) is None:
        return raw_gt
    if sidecar_map is None:
        raise ValueError(
            f"Manifest row {label!r} stores a sidecar ground-truth digest; pass ground_truth_sidecar"
        )
    expected_digest = raw_gt.split(":", 1)[1]
    resolved_text: str | None = None
    # Match image SHA-256 key written by build_manifest.py or direct pointer/digest keys.
    for key in (image_sha256, raw_gt, expected_digest):
        if key in sidecar_map:
            resolved_text = sidecar_map[key]
            break
    if resolved_text is None:
        raise ValueError(
            f"Ground-truth sidecar entry missing for manifest row {label!r} ({image_sha256})"
        )
    actual_digest = hashlib.sha256(resolved_text.encode("utf-8")).hexdigest()
    if actual_digest != expected_digest:
        raise ValueError(
            f"Ground-truth sidecar SHA-256 mismatch for manifest row {label!r}"
        )
    return resolved_text


def load_manifest(
    manifest_path: Path | str,  # UTF-8 CSV path.
    *,
    split: str,  # Development or held-out test subset.
    base_dir: Path | str | None = None,  # Explicit image root for relative entries.
    verify_hashes: bool = True,  # Compare all manifest file bytes to their SHA-256 digests.
    require_consent: bool = True,  # Require valid coded consent provenance on every row.
    reject_exif: bool = True,  # Refuse raw images still carrying EXIF/XMP metadata.
    ground_truth_sidecar: Path | str | None = None,  # Optional private JSON sidecar map.
) -> list[dict[str, str]]:
    """Validate the full manifest file first, then return the requested split with resolved paths."""
    # Reject invalid split selectors even before reading any manifest files.
    if split not in SPLITS:
        raise ValueError(f"Unknown split {split!r}; expected one of {SPLITS}")
    manifest = Path(manifest_path)
    # Enforce whole-file schema, split-leakage, neutral naming, consent, EXIF, and SHA-256 rules (A-001).
    validate_manifest(
        manifest,
        base_dir=base_dir,
        verify_hashes=verify_hashes,
        require_consent=require_consent,
        reject_exif=reject_exif,
        repo_root=REPO_ROOT,
    )
    _, all_rows = read_manifest_rows(manifest)
    sidecar_map = _load_sidecar_map(ground_truth_sidecar)
    image_base = Path(base_dir) if base_dir is not None else manifest.parent
    rows: list[dict[str, str]] = []
    # Validate optional crop annotations across ALL splits so malformed rows never hide unselected.
    for row in all_rows:
        file_label = row["file"]
        if "target_in_crop" in row:
            _parse_target_in_crop(row["target_in_crop"], label=file_label)
        if "target_box" in row:
            _parse_target_box(row["target_box"], label=file_label)
        if row["split"] != split:
            continue
        file_path = Path(file_label)
        image_path = image_base / file_path
        if base_dir is None and not file_path.is_absolute() and not image_path.is_file():
            image_path = REPO_ROOT / file_path
        selected = dict(row)
        selected["ground_truth"] = _resolve_ground_truth_value(
            selected["ground_truth"],
            image_sha256=selected["sha256"],
            sidecar_map=sidecar_map,
            label=file_label,
        )
        selected["resolved_path"] = str(image_path.resolve())
        rows.append(selected)
    return rows


def _decode_image(path: str) -> np.ndarray:
    """Decode an image at a Unicode path as an OpenCV BGR uint8 frame."""
    # Open the path through NumPy so OpenCV receives encoded bytes, regardless of filename.
    try:
        encoded = np.fromfile(path, dtype=np.uint8)  # Flat buffer of compressed bytes.
        # OpenCV requires a non-empty input buffer.
        if encoded.size == 0:
            raise ValueError(f"Empty image file: {path}")
        image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)  # H x W x 3, BGR.
    except (OSError, cv2.error) as error:
        # Normalize missing/unreadable files and decoder errors for API callers.
        raise ValueError(f"Could not read or decode image: {path}") from error
    # Unsupported formats can return None without raising an exception.
    if image is None or image.size == 0:
        raise ValueError(f"Could not decode image: {path}")
    return image  # Preserve the original frame for the three arms.


def _summarize(items: Sequence[dict[str, object]]) -> dict[str, object]:
    """Summarize per-arm CERs and the share of strict gains over defined pairs."""
    summary: dict[str, object] = {"n": len(items)}  # Count all items, including undefined CERs.
    # Each arm gets its own median over its available observations.
    for field in CER_FIELDS:
        values = [item[field] for item in items if item[field] is not None]  # Defined CERs only.
        summary[field] = median(values) if values else None
    # Both True and False are valid paired outcomes; None is an undefined pair.
    paired = [item["improved"] for item in items if item["improved"] is not None]
    summary["improved_share"] = paired.count(True) / len(paired) if paired else None
    return summary  # Overall and per-band summaries share the same fields.


def summarize_by_session(items: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Aggregate paired OCR differences by capture session with equal-band weighting.

    Each item must be a mapping containing a non-empty stripped ``str`` ``"session"`` and a valid
    ``"size_band"`` in ``SIZE_BANDS``. Optional ``"paired_diff"`` (``cer_original_sim - cer_enhanced_sim``)
    must be ``None`` or a finite real number (non-``bool``).

    Args:
        items: sequence of per-item audit mappings (typically ``per_item`` from ``evaluate_preset``).

    Returns:
        Zero-PII session summary dictionary containing overall session/pair counts and a sorted
        ``"sessions"`` mapping keyed by session ID.

    Raises:
        ValueError: ``items`` is not a sequence (or is a bare ``str``/``bytes``/``bytearray``), or any
            element fails mapping, ``session``, ``size_band``, or ``paired_diff`` validation.
    """
    # Reject bare strings/bytes and non-sequence containers so malformed inputs fail loudly.
    if isinstance(items, (str, bytes, bytearray)) or not isinstance(items, Sequence):
        raise ValueError(f"items must be a sequence of mappings; got {type(items).__name__}")

    # Per-session accumulators keyed by session ID: total item count and finite paired diffs per band.
    band_counts_by_session: dict[str, dict[str, int]] = {}
    band_diffs_by_session: dict[str, dict[str, list[float]]] = {}
    # Global item-level paired outcome tallies across all sessions.
    wins = 0  # Count of items with strictly positive paired_diff (enhanced improved over sim baseline).
    ties = 0  # Count of items with paired_diff == 0.0 (identical CER across degraded arms).
    losses = 0  # Count of items with strictly negative paired_diff (enhanced worsened CER).
    undefined_pairs = 0  # Count of items with paired_diff is None (e.g., empty normalized reference).

    # Validate each item and partition counts and numeric differences by session and size band.
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise ValueError(f"item at index {index} must be a mapping; got {type(item).__name__}")
        session = _validate_session(item.get("session"), label=f"item[{index}]")
        size_band = item.get("size_band")
        if not isinstance(size_band, str) or size_band not in SIZE_BANDS:
            raise ValueError(
                f"Invalid size_band {size_band!r} at item[{index}]; expected one of {SIZE_BANDS}"
            )

        # Initialize fixed size-band buckets the first time a session ID is encountered.
        if session not in band_counts_by_session:
            band_counts_by_session[session] = {band: 0 for band in SIZE_BANDS}
            band_diffs_by_session[session] = {band: [] for band in SIZE_BANDS}

        # Count every item in its session band, even when paired_diff is undefined.
        band_counts_by_session[session][size_band] += 1

        # Validate optional paired_diff: None -> undefined pair; finite float/int -> numeric diff.
        raw_diff = item.get("paired_diff")
        if raw_diff is None:
            undefined_pairs += 1
        elif isinstance(raw_diff, bool) or not isinstance(raw_diff, (int, float)) or not math.isfinite(raw_diff):
            raise ValueError(
                f"Invalid paired_diff {raw_diff!r} at item[{index}]; expected finite number or None"
            )
        else:
            diff = float(raw_diff)
            band_diffs_by_session[session][size_band].append(diff)
            if diff > 0.0:
                wins += 1
            elif diff < 0.0:
                losses += 1
            else:
                ties += 1

    # Assemble per-session summaries in deterministic sorted session-ID order.
    sessions: dict[str, dict[str, object]] = {}
    n_complete_sessions = 0  # Sessions with at least one numeric paired_diff in every size band.
    session_wins = 0  # Complete sessions with equal_band_mean_diff > 0.0.
    session_ties_or_losses = 0  # Complete sessions with equal_band_mean_diff <= 0.0.

    for sid in sorted(band_counts_by_session):
        band_counts = band_counts_by_session[sid]
        band_diffs = band_diffs_by_session[sid]
        # Compute each size band's mean paired difference (or None when no numeric diffs exist).
        band_mean_diff: dict[str, float | None] = {
            band: (float(sum(band_diffs[band]) / len(band_diffs[band])) if band_diffs[band] else None)
            for band in SIZE_BANDS
        }
        # Collect defined band means to test session completeness without losing type narrowing.
        defined_band_means = [
            mean_val for mean_val in (band_mean_diff[band] for band in SIZE_BANDS) if mean_val is not None
        ]
        has_all_bands = len(defined_band_means) == len(SIZE_BANDS)
        # Equal-band average weights small, medium, and large bands equally for complete sessions.
        equal_band_mean_diff: float | None = (
            float(sum(defined_band_means) / len(SIZE_BANDS)) if has_all_bands else None
        )
        # Session-level win indicator is strictly positive equal_band_mean_diff (None if incomplete).
        session_win: bool | None = (
            (equal_band_mean_diff > 0.0) if equal_band_mean_diff is not None else None
        )
        if has_all_bands:
            n_complete_sessions += 1
        if session_win is True:
            session_wins += 1
        elif session_win is False:
            session_ties_or_losses += 1

        sessions[sid] = {
            "band_counts": band_counts,  # Total item counts per size band (including undefined pairs).
            "band_mean_diff": band_mean_diff,  # Per-band mean paired_diff or None.
            "has_all_bands": has_all_bands,  # True iff all SIZE_BANDS have numeric paired diffs.
            "equal_band_mean_diff": equal_band_mean_diff,  # Equal-weight mean across SIZE_BANDS or None.
            "session_win": session_win,  # True if equal_band_mean_diff > 0, False if <= 0, else None.
        }

    # Return the complete zero-PII session aggregation schema.
    return {
        "n_sessions": len(sessions),  # Total distinct sessions present in items.
        "n_complete_sessions": n_complete_sessions,  # Sessions with numeric paired diffs in all bands.
        "session_wins": session_wins,  # Complete sessions where equal_band_mean_diff > 0.0.
        "session_ties_or_losses": session_ties_or_losses,  # Complete sessions where equal_band_mean_diff <= 0.0.
        "wins": wins,  # Item-level count where paired_diff > 0.0.
        "ties": ties,  # Item-level count where paired_diff == 0.0.
        "losses": losses,  # Item-level count where paired_diff < 0.0.
        "undefined_pairs": undefined_pairs,  # Item-level count where paired_diff is None.
        "sessions": sessions,  # Sorted per-session breakdown keyed by session ID.
    }


def _pixel_cache_key(image_bgr: np.ndarray, engine_spec: str) -> str:
    """Build a collision-resistant SHA-256 key over shape, dtype, OCR spec, and pixel bytes.

    Used strictly inside an in-memory per-photo memo dict during ``dev`` sweeps so identical
    ``original``, ``original_sim``, or identical-output preset frames invoke OCR only once
    without touching disk or retaining any transcript after the photo finishes (A-004).
    """
    contig = np.ascontiguousarray(image_bgr)
    hasher = hashlib.sha256()
    hasher.update(b"v1\0")
    hasher.update(engine_spec.encode("utf-8"))
    hasher.update(f"\0{contig.shape!r}\0{contig.dtype.str}\0".encode("ascii"))
    hasher.update(memoryview(contig))
    return hasher.hexdigest()


def _effective_target_in_crop(
    orig_h: int,
    orig_w: int,
    parsed_box: tuple[int, int, int, int] | None,
    manual_target_in_crop: bool | None,
    zoom: float,
) -> bool | None:
    """Combine manual crop annotation with geometry-derived crop inclusion for ``zoom``."""
    if parsed_box is not None:
        geom_in_crop = is_target_box_in_crop(orig_h, orig_w, parsed_box, zoom)
        if manual_target_in_crop is None:
            return geom_in_crop
        return manual_target_in_crop and geom_in_crop
    return manual_target_in_crop


def _build_per_item_record(
    *,
    file_label: str,
    session: str,
    size_band: object,
    original_details: Mapping[str, object],
    original_sim_details: Mapping[str, object],
    enhanced_sim_details: Mapping[str, object],
    effective_target_in_crop: bool | None,
) -> dict[str, object]:
    """Assemble one zero-PII per-photo metric entry from the three arm CER summaries."""
    original_cer = original_details["cer"]
    original_sim_cer = original_sim_details["cer"]
    enhanced_sim_cer = enhanced_sim_details["cer"]
    improved: bool | None = None
    paired_diff: float | None = None
    if isinstance(original_sim_cer, float) and isinstance(enhanced_sim_cer, float):
        improved = enhanced_sim_cer < original_sim_cer
        paired_diff = float(original_sim_cer - enhanced_sim_cer)
    return {
        "file": file_label,
        "session": session,
        "size_band": size_band,
        "cer_original": original_cer,
        "cer_original_sim": original_sim_cer,
        "cer_enhanced_sim": enhanced_sim_cer,
        "improved": improved,
        "ref_len": original_details["ref_len"],
        "edit_distance_original": original_details["edit_distance"],
        "edit_distance_original_sim": original_sim_details["edit_distance"],
        "edit_distance_enhanced_sim": enhanced_sim_details["edit_distance"],
        "null_reason": original_details["null_reason"],
        "target_in_crop": effective_target_in_crop,
        "paired_diff": paired_diff,
    }


def _evaluate_presets(
    rows: Sequence[Mapping[str, object]],  # Selected manifest rows with resolved image paths.
    variants: dict[str, Preset],  # Ordered result keys and their effective settings.
    *,
    condition: str,  # Vision condition to simulate for both degraded arms.
    simulate_version: str,  # Version held fixed across arms and variants.
    ocr_lang: str,  # Language held fixed across arms and variants.
    ocr_backend: Callable[[np.ndarray], str] | None,  # Optional fake OCR for tests.
    working_max_side: int | None = DEFAULT_WORKING_MAX_LONG_SIDE,  # Optional working long-side cap.
    cer_normalization: str = DEFAULT_CER_NORMALIZATION,  # CER normalization mode (A-009).
) -> dict[str, dict[str, object]]:
    """Share two baseline CERs per row and score one enhanced arm per variant."""
    # Validate normalization and working-size bounds upfront, even on empty selections.
    validated_working_side = _validate_working_max_side(working_max_side)
    if cer_normalization not in VALID_CER_NORMALIZATIONS:
        raise ValueError(
            f"Unsupported cer_normalization {cer_normalization!r}; expected one of {VALID_CER_NORMALIZATIONS}"
        )
    # Report the OCR engine and language even for an empty selection.
    engine = get_ocr_engine_spec(ocr_lang)
    # Keep metric lists in variant order without retaining decoded images between rows.
    items_by_variant: dict[str, list[dict[str, object]]] = {method: [] for method in variants}
    # Decode and score both shared baseline arms before trying each variant on this row.
    for row in rows:
        file_label = str(row["file"])  # Original manifest file label used in outputs and diagnostics.
        session = _validate_session(row.get("session"), label=file_label)  # Validated session ID.
        manual_target_in_crop = _parse_target_in_crop(row.get("target_in_crop"), label=file_label)  # bool | None.
        parsed_box = _parse_target_box(row.get("target_box"), label=file_label)  # (x1, y1, x2, y2) | None.
        raw_original = _decode_image(str(row["resolved_path"]))  # Decoded full-size BGR uint8 frame.
        orig_h, orig_w = raw_original.shape[:2]  # Original pixel dimensions matching manifest target_box.
        if parsed_box is not None and (parsed_box[2] > orig_w or parsed_box[3] > orig_h):
            raise ValueError(
                f"target_box {parsed_box!r} for {file_label!r} exceeds image bounds ({orig_w}x{orig_h})"
            )
        # Downscale oversized camera inputs once to the shared working resolution before all 3 arms (A-010).
        original = _resize_to_working_size(raw_original, validated_working_side)
        reference = row["ground_truth"]  # Kept strictly local for CER calculation (never persisted).
        if not isinstance(reference, str):
            raise TypeError(f"ground_truth must be a str; got {type(reference).__name__}")
        # Measure unmodified image legibility as the first arm; discard OCR text immediately.
        original_details = compute_cer_details(
            reference,
            read_text(original, lang=ocr_lang, backend=ocr_backend),
            normalization=cer_normalization,
        )
        original_cer = original_details["cer"]  # float | None for the unmodified frame.
        ref_len = original_details["ref_len"]  # int normalized reference length (shared by all 3 arms).
        null_reason = original_details["null_reason"]  # str | None ("empty_normalized_reference" or None).
        # Simulate the original as the degraded baseline.
        original_sim = simulate(original, condition, simulate_version)
        # Score that baseline with the same OCR settings as the original; discard OCR text immediately.
        original_sim_details = compute_cer_details(
            reference,
            read_text(original_sim, lang=ocr_lang, backend=ocr_backend),
            normalization=cer_normalization,
        )
        original_sim_cer = original_sim_details["cer"]  # float | None for the degraded baseline.
        # Only the enhanced arm varies with the preset. Append in manifest order for each variant.
        for method, chosen in variants.items():
            # Compute geometry-derived target_in_crop per variant zoom when target_box is annotated (A-011).
            effective_target_in_crop = _effective_target_in_crop(
                orig_h, orig_w, parsed_box, manual_target_in_crop, chosen.zoom
            )
            # Enhance the original before simulating the vision condition.
            enhanced_sim = simulate(enhance(original, chosen), condition, simulate_version)
            # Score the degraded enhancement under the paired condition and version; discard OCR text.
            enhanced_sim_details = compute_cer_details(
                reference,
                read_text(enhanced_sim, lang=ocr_lang, backend=ocr_backend),
                normalization=cer_normalization,
            )
            # Record only zero-PII labels and numeric audit metrics; never store reference or OCR text.
            items_by_variant[method].append(_build_per_item_record(
                file_label=file_label,
                session=session,
                size_band=row["size_band"],
                original_details=original_details,
                original_sim_details=original_sim_details,
                enhanced_sim_details=enhanced_sim_details,
                effective_target_in_crop=effective_target_in_crop,
            ))
    # Preserve variant keys and the standalone result layout, including empty selections.
    return {
        method: _preset_result(
            items,
            variants[method].name,
            condition,
            simulate_version,
            engine,
            working_max_side=validated_working_side,
            cer_normalization=cer_normalization,
        )
        for method, items in items_by_variant.items()
    }


def _preset_result(
    items: list[dict[str, object]],  # Per-row CERs and labels for one variant.
    preset_name: str,  # Standard name or the custom preset's own label.
    condition: str,  # Simulated vision condition.
    simulate_version: str,  # Frozen simulation parameter version.
    engine: str,  # OCR engine and language identifier.
    *,
    working_max_side: int | None = DEFAULT_WORKING_MAX_LONG_SIDE,  # Effective working cap or None.
    cer_normalization: str = DEFAULT_CER_NORMALIZATION,  # CER normalization applied.
) -> dict[str, object]:
    """Package the overall, per-band, and per-session CER summaries in the public result schema."""
    # Allocate one summary slot per labeled text-size group (preserving the 5-key per-band schema).
    by_size_band = {}
    for band in SIZE_BANDS:
        # Select all matching items, even when a CER was undefined.
        group = [item for item in items if item["size_band"] == band]
        # A group without input rows is null. Populated groups retain n.
        by_size_band[band] = _summarize(group) if group else None
    # Return the run identity alongside the aggregate, session-level, and per-photo outcomes.
    return {
        "preset": preset_name,  # Standard name or the custom preset's own label.
        "condition": condition,  # Simulated vision condition.
        "simulate_version": simulate_version,  # Frozen simulation parameter version.
        "ocr_engine": engine,  # Engine and language identifier.
        "cer_normalization": cer_normalization,  # CER text normalization rule (A-009).
        "working_max_side": working_max_side,  # Working resolution long-side limit or None (A-010).
        **_summarize(items),  # Overall sample size, medians and paired share.
        "by_size_band": by_size_band,  # Fixed set of font-size groups (5-key schema unchanged).
        "session_summary": summarize_by_session(items),  # Equal-band session aggregation.
        "per_item": items,  # Per-photo zero-PII metrics, in manifest order.
    }


def evaluate_preset(
    rows: Sequence[Mapping[str, object]],  # Selected manifest rows with resolved image paths.
    *,
    condition: str,  # Vision condition to simulate for both degraded arms.
    preset: Preset | str,  # Frozen settings or a registered preset name.
    simulate_version: str = DEFAULT_PARAMS_VERSION,  # Version held fixed across arms.
    ocr_lang: str = DEFAULT_OCR_LANG,  # Language held fixed across arms.
    ocr_backend: Callable[[np.ndarray], str] | None = None,  # Optional fake OCR for tests.
    working_max_side: int | None = DEFAULT_WORKING_MAX_LONG_SIDE,  # Working-size cap (A-010).
    cer_normalization: str = DEFAULT_CER_NORMALIZATION,  # CER normalization mode (A-009).
) -> dict[str, object]:
    """Evaluate the three OCR arms in order and return per-item and grouped CERs."""
    # Resolve the frozen preset once before processing the image rows.
    chosen = get_preset(preset) if isinstance(preset, str) else preset
    # A single variant preserves the original, simulated, enhanced-simulated call order.
    return _evaluate_presets(
        rows,  # Keep manifest ordering.
        {"standalone": chosen},  # Private result key avoids depending on the preset label.
        condition=condition,  # Simulate the same condition in both degraded arms.
        simulate_version=simulate_version,  # Apply the same parameters to both simulations.
        ocr_lang=ocr_lang,  # Use one language setting for all three arms.
        ocr_backend=ocr_backend,  # Pass through the optional injected backend.
        working_max_side=working_max_side,
        cer_normalization=cer_normalization,
    )["standalone"]


def compare_denoisers(
    rows: Sequence[Mapping[str, object]],  # Shared manifest split for all variants.
    *,
    condition: str,  # Shared simulated condition.
    base_preset: Preset | str,  # Settings to keep fixed apart from denoising.
    denoisers: Sequence[str] = DEFAULT_DENOISERS,  # Ordered variant names.
    simulate_version: str = DEFAULT_PARAMS_VERSION,  # Shared simulation version.
    ocr_lang: str = DEFAULT_OCR_LANG,  # Shared recognition language.
    ocr_backend: Callable[[np.ndarray], str] | None = None,  # Shared optional OCR backend.
    working_max_side: int | None = DEFAULT_WORKING_MAX_LONG_SIDE,  # Working-size cap (A-010).
    cer_normalization: str = DEFAULT_CER_NORMALIZATION,  # CER normalization mode (A-009).
) -> dict[str, dict[str, object]]:
    """Compare denoisers with shared baseline OCR scores for each manifest row."""
    # A comparison must specify at least one candidate.
    if not denoisers:
        raise ValueError("Specify at least one denoiser")
    # Resolve the shared preset once from a name or frozen custom settings.
    base = get_preset(base_preset) if isinstance(base_preset, str) else base_preset
    # Validate every replacement before starting any OCR calls.
    variants = {method: replace(base, denoise=method) for method in denoisers}
    # Reuse the baseline scores within each row, independent of the denoiser.
    return _evaluate_presets(
        rows,  # Common photo rows and labels.
        variants,  # Frozen preset copies keyed by denoiser.
        condition=condition,  # Common vision condition.
        simulate_version=simulate_version,  # Common version.
        ocr_lang=ocr_lang,  # Common language.
        ocr_backend=ocr_backend,  # Common optional OCR backend.
        working_max_side=working_max_side,
        cer_normalization=cer_normalization,
    )


def evaluate_sweep(
    rows: Sequence[Mapping[str, object]],  # Selected dev manifest rows with resolved image paths.
    *,
    variants: Mapping[str, tuple[str, Preset]],  # Map of unique variant label -> (condition, Preset).
    simulate_version: str = DEFAULT_PARAMS_VERSION,  # Fixed simulation parameter version.
    ocr_lang: str = DEFAULT_OCR_LANG,  # Fixed OCR language.
    ocr_backend: Callable[[np.ndarray], str] | None = None,  # Optional injected OCR backend.
    working_max_side: int | None = DEFAULT_WORKING_MAX_LONG_SIDE,  # Working resolution cap (A-010).
    cer_normalization: str = DEFAULT_CER_NORMALIZATION,  # CER normalization mode (A-009).
    timing_out: dict[str, int] | None = None,  # Optional dict receiving ocr_calls and ocr_cache_hits.
) -> dict[str, dict[str, object]]:
    """Evaluate multiple dev ``(condition, Preset)`` variants in one pass with per-photo pixel dedup (A-004).

    Produces metrics identical to running :func:`evaluate_preset` independently for each variant while
    reusing OCR responses inside a per-photo in-memory dict keyed by content-addressed pixel SHA-256
    (cleared after each photo so zero transcripts ever persist or cross photo boundaries).
    """
    if not isinstance(variants, Mapping) or not variants:
        raise ValueError("variants must be a non-empty mapping of label -> (condition, Preset)")
    validated_working_side = _validate_working_max_side(working_max_side)
    if cer_normalization not in VALID_CER_NORMALIZATIONS:
        raise ValueError(
            f"Unsupported cer_normalization {cer_normalization!r}; expected one of {VALID_CER_NORMALIZATIONS}"
        )
    normalized_variants: dict[str, tuple[str, Preset]] = {}
    for raw_label, pair in variants.items():
        if not isinstance(raw_label, str) or not raw_label.strip():
            raise ValueError(f"Sweep variant label must be a nonblank str; got {raw_label!r}")
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise ValueError(f"Sweep variant {raw_label!r} must be a (condition, Preset) tuple")
        cond, chosen = pair
        if cond not in SUPPORTED_CONDITIONS:
            raise ValueError(f"Unsupported sweep condition {cond!r}; expected one of {SUPPORTED_CONDITIONS}")
        if not isinstance(chosen, Preset):
            raise TypeError(f"Sweep variant {raw_label!r} must use a Preset instance")
        normalized_variants[raw_label] = (cond, chosen)

    engine = get_ocr_engine_spec(ocr_lang)
    items_by_variant: dict[str, list[dict[str, object]]] = {label: [] for label in normalized_variants}
    ocr_calls: int = 0
    ocr_cache_hits: int = 0

    for row in rows:
        file_label = str(row["file"])
        session = _validate_session(row.get("session"), label=file_label)
        manual_target_in_crop = _parse_target_in_crop(row.get("target_in_crop"), label=file_label)
        parsed_box = _parse_target_box(row.get("target_box"), label=file_label)
        raw_original = _decode_image(str(row["resolved_path"]))
        orig_h, orig_w = raw_original.shape[:2]
        if parsed_box is not None and (parsed_box[2] > orig_w or parsed_box[3] > orig_h):
            raise ValueError(
                f"target_box {parsed_box!r} for {file_label!r} exceeds image bounds ({orig_w}x{orig_h})"
            )
        original = _resize_to_working_size(raw_original, validated_working_side)
        reference = row["ground_truth"]
        if not isinstance(reference, str):
            raise TypeError(f"ground_truth must be a str; got {type(reference).__name__}")

        # Per-photo in-memory pixel-SHA256 memo; cleared automatically when the photo iteration ends.
        photo_ocr_memo: dict[str, str] = {}

        def _cached_read(img_bgr: np.ndarray) -> str:
            nonlocal ocr_calls, ocr_cache_hits
            key = _pixel_cache_key(img_bgr, engine)
            if key in photo_ocr_memo:
                ocr_cache_hits += 1
                return photo_ocr_memo[key]
            ocr_calls += 1
            text = read_text(img_bgr, lang=ocr_lang, backend=ocr_backend)
            photo_ocr_memo[key] = text
            return text

        original_details = compute_cer_details(
            reference,
            _cached_read(original),
            normalization=cer_normalization,
        )
        # original CER is shared across all len(normalized_variants) variants for this photo.
        ocr_cache_hits += len(normalized_variants) - 1
        # Compute each condition's simulated baseline at most once per photo.
        baseline_sim_by_cond: dict[str, dict[str, object]] = {}
        for cond, chosen in normalized_variants.values():
            if cond not in baseline_sim_by_cond:
                orig_sim = simulate(original, cond, simulate_version)
                baseline_sim_by_cond[cond] = compute_cer_details(
                    reference,
                    _cached_read(orig_sim),
                    normalization=cer_normalization,
                )
            else:
                # Avoided duplicate original_sim OCR call for repeated condition within the sweep.
                ocr_cache_hits += 1

        # Evaluate each variant arm reusing cached baselines and pixel-digest memo.
        for label, (cond, chosen) in normalized_variants.items():
            effective_target_in_crop = _effective_target_in_crop(
                orig_h, orig_w, parsed_box, manual_target_in_crop, chosen.zoom
            )
            enhanced_sim = simulate(enhance(original, chosen), cond, simulate_version)
            enhanced_sim_details = compute_cer_details(
                reference,
                _cached_read(enhanced_sim),
                normalization=cer_normalization,
            )
            items_by_variant[label].append(_build_per_item_record(
                file_label=file_label,
                session=session,
                size_band=row["size_band"],
                original_details=original_details,
                original_sim_details=baseline_sim_by_cond[cond],
                enhanced_sim_details=enhanced_sim_details,
                effective_target_in_crop=effective_target_in_crop,
            ))

    if timing_out is not None:
        timing_out["ocr_calls"] = ocr_calls
        timing_out["ocr_cache_hits"] = ocr_cache_hits

    return {
        label: _preset_result(
            items,
            chosen.name,
            cond,
            simulate_version,
            engine,
            working_max_side=validated_working_side,
            cer_normalization=cer_normalization,
        )
        for (label, (cond, chosen)), items in zip(normalized_variants.items(), items_by_variant.values())
    }


_ALLOWED_SWEEP_KEYS = frozenset({
    "label",
    "condition",
    "preset",
    "zoom",
    "clahe_clip",
    "sharpen_amount",
    "display",
    "denoise",
    "blue_gain",
})


def load_sweep_specs(
    sweep_path: Path,
    *,
    default_condition: str | None = None,
    default_preset: str | None = None,
) -> dict[str, tuple[str, Preset]]:
    """Parse and validate a UTF-8 JSON list of dev preset-sweep variants (A-004)."""
    if not sweep_path.is_file():
        raise ValueError(f"Sweep spec JSON file not found: {sweep_path}")
    try:
        payload = json.loads(sweep_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not parse sweep spec JSON {sweep_path}: {exc}") from exc
    if not isinstance(payload, list) or not payload:
        raise ValueError("Sweep spec JSON must contain a non-empty list of variant objects")

    variants: dict[str, tuple[str, Preset]] = {}
    for idx, entry in enumerate(payload):
        if not isinstance(entry, Mapping):
            raise ValueError(f"Sweep entry {idx} must be a JSON object")
        unknown_keys = sorted(set(entry) - _ALLOWED_SWEEP_KEYS)
        if unknown_keys:
            raise ValueError(f"Sweep entry {idx} contains unsupported keys: {unknown_keys}")
        raw_label = entry.get("label")
        if not isinstance(raw_label, str) or not raw_label.strip():
            raise ValueError(f"Sweep entry {idx} requires a nonblank string 'label'")
        label = raw_label.strip()
        if label in variants:
            raise ValueError(f"Duplicate sweep variant label {label!r}")

        cond = entry.get("condition", default_condition)
        if cond not in SUPPORTED_CONDITIONS:
            raise ValueError(
                f"Sweep entry {label!r} condition {cond!r} must be one of {SUPPORTED_CONDITIONS}"
            )
        base_name = entry.get("preset")
        if base_name is None:
            base_name = default_preset if default_preset is not None else cond
        if not isinstance(base_name, str):
            raise ValueError(f"Sweep entry {label!r} 'preset' must be a string")

        preset_obj = build_preset_from_args(
            base_name,
            zoom=entry.get("zoom"),
            clahe_clip=entry.get("clahe_clip"),
            sharpen_amount=entry.get("sharpen_amount"),
            display=entry.get("display"),
            denoise=entry.get("denoise"),
            blue_gain=entry.get("blue_gain"),
        )
        variants[label] = (str(cond), preset_obj)
    return variants


def _git_revision() -> str:
    """Read the checked-out commit SHA with '+dirty' suffix when uncommitted edits exist (A-003)."""
    return get_git_revision(REPO_ROOT)


def _manifest_git_blob(manifest_path: Path) -> str | None:
    """Return committed git blob SHA at HEAD for ``manifest_path``, or ``None`` if untracked/dirty."""
    return get_git_blob_sha(manifest_path, repo_root=REPO_ROOT)


def _check_e2_duplicates_and_supersedes(
    results_dir: Path | str | None,
    *,
    manifest_hash: str,
    split: str,
    condition: str,
    supersedes: str | None,
) -> None:
    """Block repeated E2 test evaluations unless ``--supersedes`` cites an existing record (A-002)."""
    target_dir = DEFAULT_RESULTS_DIR if results_dir is None else Path(results_dir)
    existing_ids: set[str] = set()
    matching_e2_ids: list[str] = []
    if target_dir.is_dir():
        for json_path in sorted(target_dir.glob("*.json")):
            try:
                rec = load_record(json_path)
            except (OSError, ValueError):
                continue
            rec_id = rec.get("id")
            if isinstance(rec_id, str):
                existing_ids.add(rec_id)
            if rec.get("tier") != "E2" or rec.get("part") != "C":
                continue
            dataset_block = rec.get("dataset")
            config_block = rec.get("config")
            if not isinstance(dataset_block, Mapping) or not isinstance(config_block, Mapping):
                continue
            if (
                dataset_block.get("manifest_sha256") == manifest_hash
                and dataset_block.get("split") == split
                and config_block.get("condition") == condition
            ):
                matching_e2_ids.append(str(rec_id or json_path.name))

    if supersedes is not None:
        if supersedes not in existing_ids:
            raise FileNotFoundError(
                f"--supersedes record ID {supersedes!r} was not found in {target_dir}"
            )
        return

    if matching_e2_ids:
        raise FileExistsError(
            f"Confirmatory E2 record(s) already exist for manifest/condition {matching_e2_ids}; "
            "pass --supersedes <prior_record_id> to explicitly supersede"
        )


def _format_manifest_dataset_path(manifest_path: Path) -> str:
    """Format manifest path relative to ``REPO_ROOT`` when inside the repo so records leak no local paths."""
    resolved_root = REPO_ROOT.resolve()
    resolved_manifest = manifest_path.resolve()
    if resolved_manifest.is_relative_to(resolved_root):
        return resolved_manifest.relative_to(resolved_root).as_posix()
    return str(manifest_path)


def main(
    argv: list[str] | None = None,  # Script arguments, excluding the script name.
    *,
    ocr_backend: Callable[[np.ndarray], str] | None = None,  # Inject recognition for tests.
    results_dir: Path | str | None = None,  # Optional directory for an opted-in record.
) -> int:
    """Evaluate a manifest split with optional overrides, print ASCII JSON, and optionally save one record."""
    # Define the protocol's CLI interface without reading data.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=None)  # Split CSV (resolved dynamically below).
    parser.add_argument("--split", required=True, choices=SPLITS)  # Dataset subset.
    parser.add_argument("--condition", default=None, choices=SUPPORTED_CONDITIONS)  # Required unless --sweep-json.
    parser.add_argument("--preset", choices=tuple(PRESETS))  # Defaults to the condition after parsing.
    parser.add_argument("--zoom", type=float, help="Magnification override (>= 1.0).")
    parser.add_argument("--clahe-clip", type=float, help="CLAHE clip limit override (> 0).")
    parser.add_argument("--sharpen", type=float, help="Unsharp-mask amount override (>= 0).")
    parser.add_argument("--display", type=str, help="Display mode override.")
    parser.add_argument("--blue-gain", type=float, help="Blue-channel gain override (>= 1.0).")
    # Choose a fixed denoiser, a denoiser list, or a dev-only multi-variant sweep JSON (A-004).
    denoise_options = parser.add_mutually_exclusive_group()
    denoise_options.add_argument("--denoise", type=str, help="Denoise method override.")
    denoise_options.add_argument("--denoisers", help="Comma-delimited denoiser comparison variants.")
    parser.add_argument(
        "--sweep-json",
        type=Path,
        default=None,
        help="Dev-only JSON list of preset sweep variants using per-photo pixel-SHA256 OCR deduplication.",
    )
    parser.add_argument("--simulate-version", default=DEFAULT_PARAMS_VERSION)  # Simulation parameters.
    parser.add_argument("--ocr-lang", default=DEFAULT_OCR_LANG)  # Recognition language.
    parser.add_argument(
        "--working-max-side",
        type=int,
        default=DEFAULT_WORKING_MAX_LONG_SIDE,
        help="Downscale long side to this working pixel cap before all arms (0 disables; default 1280).",
    )
    parser.add_argument(
        "--cer-normalization",
        default=DEFAULT_CER_NORMALIZATION,
        choices=VALID_CER_NORMALIZATIONS,
        help="Text normalization mode before CER computation (default: nfkc_no_whitespace).",
    )
    parser.add_argument(
        "--ground-truth-sidecar",
        type=Path,
        default=None,
        help="Private JSON mapping resolving 'sha256:...' ground-truth references.",
    )
    parser.add_argument("--tier", choices=("E0", "E1", "E2"), default="E1")  # Evidence tier.
    parser.add_argument("--write-record", action="store_true")  # Explicitly permit a record write.
    parser.add_argument(
        "--supersedes",
        type=str,
        default=None,
        help="Existing E2 record ID that this confirmatory run explicitly supersedes.",
    )
    parser.add_argument("--no-verify-hashes", action="store_true")  # Omit image digest checks.
    arguments = sys.argv[1:] if argv is None else argv  # Capture the invocation for record metadata.
    args = parser.parse_args(arguments)  # Parse before reading the manifest or contacting OCR.

    # Resolve effective working-size cap before manifest/image work (0 disables resizing).
    working_max_side: int | None
    if args.working_max_side == 0:
        working_max_side = None
    else:
        try:
            working_max_side = _validate_working_max_side(args.working_max_side)
        except ValueError as exc:
            parser.error(str(exc))

    # Require --condition unless a multi-variant --sweep-json supplies conditions per entry.
    if args.sweep_json is None and args.condition is None:
        parser.error("--condition is required unless --sweep-json is specified")

    # Gate sealed test split strictly to locked, verified, persisted E2 confirmatory runs (A-002).
    if args.split == "test" and (args.tier != "E2" or not args.write_record):
        parser.error("--split test is sealed and requires --tier E2 --write-record")
    if args.tier == "E2" and (args.split != "test" or args.no_verify_hashes or not args.write_record):
        parser.error("E2 requires --split test, image hash verification, and --write-record")
    if args.sweep_json is not None and (args.split != "dev" or args.tier == "E2"):
        parser.error("--sweep-json is restricted to dev exploration (--split dev and E0/E1 only)")
    scalar_or_denoiser_overrides = (
        args.zoom,
        args.clahe_clip,
        args.sharpen,
        args.display,
        args.denoise,
        args.blue_gain,
        args.denoisers,
    )
    if args.sweep_json is not None and any(val is not None for val in scalar_or_denoiser_overrides):
        parser.error("--sweep-json cannot be combined with --denoisers or scalar preset override flags")
    if args.tier == "E2" and any(val is not None for val in scalar_or_denoiser_overrides):
        parser.error("E2 requires a registered preset without parameter overrides or --denoisers sweeps")

    supersedes_id: str | None = None
    if args.supersedes is not None:
        if args.tier != "E2" or not args.write_record:
            parser.error("--supersedes requires --tier E2 and --write-record")
        stripped_sup = args.supersedes.strip()
        if not stripped_sup:
            parser.error("--supersedes must be a non-empty record ID")
        supersedes_id = stripped_sup

    # Resolve either the --sweep-json variants or the single/denoiser preset BEFORE any manifest I/O.
    sweep_variants: dict[str, tuple[str, Preset]] | None = None
    preset: Preset | None = None
    if args.sweep_json is not None:
        try:
            sweep_variants = load_sweep_specs(
                args.sweep_json,
                default_condition=args.condition,
                default_preset=args.preset,
            )
        except (ValueError, TypeError, KeyError) as exc:
            parser.error(str(exc))
    else:
        try:
            preset = build_preset_from_args(
                args.preset or args.condition,  # Select the named base independently of the simulation.
                zoom=args.zoom,  # Magnification factor.
                clahe_clip=args.clahe_clip,  # Local contrast clip limit.
                sharpen_amount=args.sharpen,  # Unsharp-mask strength.
                display=args.display,  # Output display transform.
                denoise=args.denoise,  # Denoiser for a single-preset run.
                blue_gain=args.blue_gain,  # Blue multiplier used by color pre-compensation.
            )
        except (ValueError, KeyError) as exc:
            parser.error(str(exc))  # Report invalid preset settings as a nonzero CLI usage error.

    manifest_path = args.manifest if args.manifest is not None else (get_manifests_dir() / "split.csv")

    # Enforce clean git working tree and committed manifest blob provenance for E2 runs (A-003).
    git_commit: str | None = None
    manifest_blob: str | None = None
    if args.tier == "E2":
        git_commit = _git_revision()
        if git_commit == "unknown" or git_commit.endswith("+dirty"):
            parser.error(f"E2 --write-record requires a clean committed git tree; got {git_commit!r}")
        manifest_blob = _manifest_git_blob(manifest_path)
        if manifest_blob is None:
            parser.error(
                f"E2 --write-record requires manifest to be tracked and clean at git HEAD: {manifest_path}"
            )

    # Capture manifest digest and verify no un-superseded duplicate E2 record exists before running OCR.
    manifest_hash = file_sha256(manifest_path) if args.write_record else None
    if args.tier == "E2" and args.write_record:
        assert manifest_hash is not None
        _check_e2_duplicates_and_supersedes(
            results_dir,
            manifest_hash=manifest_hash,
            split=args.split,
            condition=args.condition,
            supersedes=supersedes_id,
        )

    # Reuse identical simulation, working-size, normalization, and OCR settings across routes.
    common_options: dict[str, object] = {
        "simulate_version": args.simulate_version,  # Version used in both simulated arms.
        "ocr_lang": args.ocr_lang,  # Recognition language.
        "ocr_backend": ocr_backend,  # Optional recognition override.
        "working_max_side": working_max_side,  # Working resolution cap or None.
        "cer_normalization": args.cer_normalization,  # CER normalization rule.
    }
    total_t0: float = time.perf_counter()
    # Load and verify the entire manifest before decoding any images or resolving sidecar pointers.
    load_t0: float = time.perf_counter()
    rows = load_manifest(
        manifest_path,
        split=args.split,
        verify_hashes=not args.no_verify_hashes,
        ground_truth_sidecar=args.ground_truth_sidecar,
    )
    manifest_load_ms: float = (time.perf_counter() - load_t0) * 1000.0
    # Evaluate dev sweep, denoiser comparison, or standalone fixed preset, tracking zero-PII timing (A-004).
    denoisers = None
    eval_t0: float = time.perf_counter()
    sweep_timing: dict[str, int] = {}
    if sweep_variants is not None:
        metrics = evaluate_sweep(rows, variants=sweep_variants, timing_out=sweep_timing, **common_options)
        ocr_calls = int(sweep_timing.get("ocr_calls", 0))
        ocr_cache_hits = int(sweep_timing.get("ocr_cache_hits", 0))
    elif args.denoisers is None:
        assert preset is not None and args.condition is not None
        metrics = evaluate_preset(rows, condition=args.condition, preset=preset, **common_options)
        ocr_calls = 3 * len(rows)
        ocr_cache_hits = 0
    else:
        assert preset is not None and args.condition is not None
        denoisers = [method.strip() for method in args.denoisers.split(",")]  # Trim CLI separators.
        metrics = compare_denoisers(
            rows, condition=args.condition, base_preset=preset, denoisers=denoisers, **common_options
        )
        ocr_calls = (2 + len(denoisers)) * len(rows)
        ocr_cache_hits = 0
    eval_ms: float = (time.perf_counter() - eval_t0) * 1000.0
    total_ms: float = (time.perf_counter() - total_t0) * 1000.0
    timing_summary: dict[str, object] = {
        "manifest_load_ms": float(manifest_load_ms),
        "eval_ms": float(eval_ms),
        "total_ms": float(total_ms),
        "ocr_calls": ocr_calls,
        "ocr_cache_hits": ocr_cache_hits,
    }
    # Stdout contains metrics and zero-PII timing in all modes and starts with no record ID.
    output = {"metrics": metrics, "timing": timing_summary, "record_id": None}
    if args.write_record:
        # Record optional OCR package metadata only if the real adapter was selected.
        from importlib.metadata import PackageNotFoundError, version

        backend_description = "injected OCR backend"  # Explicitly identify test or custom backends.
        if ocr_backend is None:
            try:
                backend_description = f"{OCR_ENGINE_NAME} {version(OCR_ENGINE_NAME)}"
            except PackageNotFoundError:
                backend_description = f"{OCR_ENGINE_NAME} (distribution version unavailable)"
        # Distinguish sweep, denoiser comparison, and single-preset records in filenames.
        if sweep_variants is not None:
            slug = "mode2-ocr-sweep"
        else:
            slug = f"mode2-ocr-{args.condition}"  # Condition is constrained to safe ID characters.
            if denoisers is not None:
                slug += "-denoisers"
        record_id = make_record_id("C", slug)  # Public helper supplies the UTC run stamp.
        # Count distinct capture sessions for record["dataset"] and the limitations note.
        session_count = len({row["session"] for row in rows})
        resolved_git_commit = git_commit if git_commit is not None else _git_revision()
        resolved_manifest_blob = manifest_blob if manifest_blob is not None else _manifest_git_blob(manifest_path)
        if sweep_variants is not None:
            record_config: dict[str, object] = {
                "condition": sorted({cond for cond, _ in sweep_variants.values()}),
                "sweep_variants": {
                    label: {"condition": cond, **asdict(var_preset)}
                    for label, (cond, var_preset) in sweep_variants.items()
                },
                "simulate_version": args.simulate_version,
                "ocr_engine": get_ocr_engine_spec(args.ocr_lang),
                "cer_normalization": args.cer_normalization,
                "working_max_side": working_max_side,
                "verify_hashes": not args.no_verify_hashes,
                "timing": timing_summary,
            }
        else:
            assert preset is not None and args.condition is not None
            record_config = {
                "condition": args.condition,  # Simulated vision condition.
                "preset": preset.name,  # Base preset shared by all arms and variants.
                "preset_settings": asdict(preset),  # Frozen values used for reproducibility.
                "denoisers": denoisers,  # Requested replacements, if comparing.
                "simulate_version": args.simulate_version,  # Parameter table version.
                "ocr_engine": get_ocr_engine_spec(args.ocr_lang),  # Engine and language.
                "cer_normalization": args.cer_normalization,  # Text normalization rule (A-009).
                "working_max_side": working_max_side,  # Working resolution long-side limit (A-010).
                "verify_hashes": not args.no_verify_hashes,  # Image integrity check status.
            }
        record: dict[str, object] = {
            "id": record_id,  # Timestamped identifier for the immutable record.
            "part": "C",  # Mode 2 project ownership.
            "tier": args.tier,  # Requested evidence tier after CLI validation.
            "git_commit": resolved_git_commit,  # Checked-out commit SHA (with '+dirty' when dirty).
            "machine": f"{platform.system()} {platform.machine()}, GPU not probed",  # OS and CPU architecture.
            "environment": (  # Active prefix label and versions of key runtime packages.
                f"{Path(sys.prefix).name}, Python {platform.python_version()}, "
                f"NumPy {np.__version__}, OpenCV {cv2.__version__}, {backend_description}"
            ),
            "dataset": {
                "manifest": _format_manifest_dataset_path(manifest_path),  # Repo-relative when inside repo.
                "manifest_sha256": manifest_hash,  # Digest of the input manifest.
                "manifest_git_blob": resolved_manifest_blob,  # HEAD blob SHA or None if untracked/dirty.
                "split": args.split,  # Selected CSV subset.
                "n": len(rows),  # Number of photos in that subset.
                "session_count": session_count,  # Distinct capture sessions represented in split.
            },
            "config": record_config,
            "metrics": metrics,  # Numeric aggregates and per-photo metrics without transcripts.
            "runs": 1,  # One invocation of the comparison or single-preset evaluation.
            "limitations": (  # Context for interpreting the measurements and undefined CERs.
                f"OCR is a proxy for legibility under simulated vision; {len(rows)} photos "
                f"from {session_count} sessions. CER is undefined for empty normalized references."
            ),
            "command": shlex.join(["python", "eval/eval_mode2_ocr.py", *arguments]),  # Invocation.
        }
        if supersedes_id is not None:
            record["supersedes"] = supersedes_id
        # Emit computed metrics to stderr if record creation fails so runs are never silently lost (A-002).
        try:
            record_path = write_record(record, results_dir=results_dir)
        except Exception as exc:
            sys.stderr.write(
                json.dumps(
                    {"metrics": metrics, "record_id": None, "record_error": str(exc)},
                    ensure_ascii=True,
                    allow_nan=False,
                )
                + "\n"
            )
            raise
        # Publish the ID and path only after the writer has succeeded.
        output.update(record_id=record_id, record_path=str(record_path))
    # ASCII escaping keeps filenames safe for consoles with legacy encodings.
    print(json.dumps(output, ensure_ascii=True, allow_nan=False))
    return 0  # A completed evaluation exits successfully.


# The CLI guard leaves module imports available for callers and tests.
if __name__ == "__main__":
    raise SystemExit(main())  # Forward main's status to the shell.

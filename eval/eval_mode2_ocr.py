"""Measure Mode 2 OCR error rates through three simulated-vision protocol arms."""

from __future__ import annotations  # Defer annotations until callers inspect them.

import argparse  # Parse and validate CLI options.
import csv  # Read UTF-8 manifest rows by column name.
import json  # Serialize the result summary to stdout.
import math  # Validate finite numeric paired differences during session aggregation.
import platform  # Record platform, CPU architecture and Python version.
import shlex  # Quote the invocation as a single readable command string.
import subprocess  # Read the revision for explicitly requested records.
import sys  # Set script import paths and capture the CLI arguments.
from collections.abc import Callable, Mapping, Sequence  # Describe backend and ordered row inputs.
from dataclasses import asdict, replace  # Serialize and copy frozen preset settings.
from pathlib import Path  # Resolve manifest paths without assuming platform separators.
from statistics import median  # Aggregate available CERs for each arm.

import cv2  # Decode encoded images as BGR and identify the OpenCV version.
import numpy as np  # Read encoded byte buffers from Unicode paths.

# Anchor standalone imports and the default manifest at the repository root.
REPO_ROOT = Path(__file__).resolve().parents[1]
# Add the source package and local eval package without duplicating search entries.
for search_path in (str(REPO_ROOT / "src"), str(REPO_ROOT)):
    # The test runner may already have registered either directory.
    if search_path not in sys.path:
        sys.path.insert(0, search_path)  # Put the local directory before installed packages.

from eval.ocr import (  # Public OCR adapter, including fixed engine and language defaults.
    DEFAULT_OCR_LANG,  # Default language for the selected OCR engine.
    OCR_ENGINE_NAME,  # Distribution name for optional engine version metadata.
    compute_cer,  # Preserve re-export compatibility for callers referencing compute_cer.
    compute_cer_details,  # Compute CER plus zero-PII character-count audit fields.
    get_ocr_engine_spec,  # Identify the engine and its language setting.
    read_text,  # Run real OCR or route an image to the injected backend.
)
from eval.records import file_sha256, make_record_id, write_record  # Public record helpers.
from eval.simulate import DEFAULT_PARAMS_VERSION, SUPPORTED_CONDITIONS, simulate  # Versioned simulation API.
from findsee.mode2.cli import build_preset_from_args  # Share slider settings and validation with the demo.
from findsee.mode2.pipeline import enhance  # Apply the chosen Mode 2 settings to the original.
from findsee.mode2.presets import PRESETS, get_preset  # Resolve CLI choices and named presets.
from findsee.types import Preset  # Type for a frozen, validated custom preset.

# The protocol's split file is also the default OCR manifest when it has the OCR columns.
DEFAULT_MANIFEST = REPO_ROOT / "data" / "manifests" / "split.csv"
# Session splits supported by the manifest and CLI.
SPLITS = ("dev", "test")
# Validation choices and summary order for the three labeled text-size groups.
SIZE_BANDS = ("small", "medium", "large")
# Require the protocol fields that the evaluator uses; allow extra labels.
MANIFEST_FIELDS = ("file", "session", "split", "sha256", "size_band", "ground_truth")
# These metric keys identify the three arms in protocol order.
CER_FIELDS = ("cer_original", "cer_original_sim", "cer_enhanced_sim")
# The default comparison holds all other preset parameters fixed.
DEFAULT_DENOISERS = ("median", "bilateral", "nlm")

# Public API exported by ``from eval.eval_mode2_ocr import *``.
__all__ = [
    "CER_FIELDS",
    "DEFAULT_DENOISERS",
    "DEFAULT_MANIFEST",
    "MANIFEST_FIELDS",
    "SIZE_BANDS",
    "SPLITS",
    "compare_denoisers",
    "evaluate_preset",
    "load_manifest",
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


def load_manifest(
    manifest_path: Path | str,  # UTF-8 CSV path.
    *,
    split: str,  # Development or held-out test subset.
    base_dir: Path | str | None = None,  # Explicit image root for relative entries.
    verify_hashes: bool = True,  # Compare selected file bytes to the manifest digests.
) -> list[dict[str, str]]:
    """Read and validate the requested split and attach absolute image paths."""
    # Reject invalid split selectors even when the CSV contains no rows.
    if split not in SPLITS:
        raise ValueError(f"Unknown split {split!r}; expected one of {SPLITS}")
    # Normalize either accepted path type before opening the UTF-8 manifest.
    manifest = Path(manifest_path)
    # An explicit base controls relative paths. The default starts beside the CSV.
    image_base = Path(base_dir) if base_dir is not None else manifest.parent
    # Keep only selected, validated rows in their original order.
    rows = []
    # Preserve quoted multiline text and portable CSV newline handling.
    with manifest.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)  # Map each CSV row by header.
        missing = set(MANIFEST_FIELDS).difference(reader.fieldnames or ())  # Required headers absent.
        if missing:
            raise ValueError(f"Manifest {manifest} is missing columns: {', '.join(sorted(missing))}")
        # Other splits need no image reads or validation for this evaluation.
        for row in reader:
            if row["split"] != split:
                continue
            # Reject truncated selected rows, while allowing empty ground truth.
            if any(row[field] is None for field in MANIFEST_FIELDS):
                raise ValueError(f"Incomplete manifest row at line {reader.line_num} in {manifest}")
            # Only labeled font-size bands participate in the protocol summaries.
            if row["size_band"] not in SIZE_BANDS:
                raise ValueError(f"Invalid size band {row['size_band']!r} for {row['file']!r}")
            # Validate optional target_in_crop format when present while keeping CSV string values.
            if "target_in_crop" in row and row["target_in_crop"] is not None:
                _parse_target_in_crop(row["target_in_crop"], label=row["file"])
            # Interpret the file label using the host's path syntax.
            file_path = Path(row["file"])
            # Path joining keeps absolute file entries and anchors relative ones.
            image_path = image_base / file_path
            # The default lookup also supports repo-relative paths used in split.csv.
            if base_dir is None and not file_path.is_absolute() and not image_path.is_file():
                image_path = REPO_ROOT / file_path
            # Validate existence even when hash checks are explicitly disabled.
            if not image_path.is_file():
                raise FileNotFoundError(f"Manifest image not found: {row['file']!r} (from {manifest})")
            # Digests are checked only for selected rows and only on request.
            if verify_hashes and file_sha256(image_path) != row["sha256"]:
                raise ValueError(f"SHA-256 mismatch for manifest image {row['file']!r}")
            # Retain named CSV values, including optional labels supplied by the caller.
            selected = {field: value for field, value in row.items() if field is not None and value is not None}
            # Attach the absolute location used by the evaluator for decoding.
            selected["resolved_path"] = str(image_path.resolve())
            rows.append(selected)
    # Return one row per selected photo.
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


def _evaluate_presets(
    rows: Sequence[Mapping[str, object]],  # Selected manifest rows with resolved image paths.
    variants: dict[str, Preset],  # Ordered result keys and their effective settings.
    *,
    condition: str,  # Vision condition to simulate for both degraded arms.
    simulate_version: str,  # Version held fixed across arms and variants.
    ocr_lang: str,  # Language held fixed across arms and variants.
    ocr_backend: Callable[[np.ndarray], str] | None,  # Optional fake OCR for tests.
) -> dict[str, dict[str, object]]:
    """Share two baseline CERs per row and score one enhanced arm per variant."""
    # Report the OCR engine and language even for an empty selection.
    engine = get_ocr_engine_spec(ocr_lang)
    # Keep metric lists in variant order without retaining decoded images between rows.
    items_by_variant: dict[str, list[dict[str, object]]] = {method: [] for method in variants}
    # Decode and score both shared baseline arms before trying each variant on this row.
    for row in rows:
        file_label = str(row["file"])  # Original manifest file label used in outputs and diagnostics.
        session = _validate_session(row.get("session"), label=file_label)  # Validated session ID.
        target_in_crop = _parse_target_in_crop(row.get("target_in_crop"), label=file_label)  # bool | None.
        original = _decode_image(str(row["resolved_path"]))  # Shared input, BGR uint8.
        reference = row["ground_truth"]  # Kept strictly local for CER calculation (never persisted).
        if not isinstance(reference, str):
            raise TypeError(f"ground_truth must be a str; got {type(reference).__name__}")
        # Measure unmodified image legibility as the first arm; discard OCR text immediately.
        original_details = compute_cer_details(
            reference,
            read_text(original, lang=ocr_lang, backend=ocr_backend),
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
        )
        original_sim_cer = original_sim_details["cer"]  # float | None for the degraded baseline.
        # Only the enhanced arm varies with the preset. Append in manifest order for each variant.
        for method, chosen in variants.items():
            # Enhance the original before simulating the vision condition.
            enhanced_sim = simulate(enhance(original, chosen), condition, simulate_version)
            # Score the degraded enhancement under the paired condition and version; discard OCR text.
            enhanced_sim_details = compute_cer_details(
                reference,
                read_text(enhanced_sim, lang=ocr_lang, backend=ocr_backend),
            )
            enhanced_sim_cer = enhanced_sim_details["cer"]  # float | None for this enhanced variant.
            # Compute paired gain indicator and signed difference (positive = enhancement reduced CER).
            improved: bool | None = None
            paired_diff: float | None = None
            if isinstance(original_sim_cer, float) and isinstance(enhanced_sim_cer, float):
                improved = enhanced_sim_cer < original_sim_cer
                paired_diff = float(original_sim_cer - enhanced_sim_cer)
            # Record only zero-PII labels and numeric audit metrics; never store reference or OCR text.
            items_by_variant[method].append({
                "file": file_label,  # Original manifest file label.
                "session": session,  # Capture session ID for session-level aggregation.
                "size_band": row["size_band"],  # Labeled font-size group.
                "cer_original": original_cer,  # Cached CER for the original frame.
                "cer_original_sim": original_sim_cer,  # Cached CER for the degraded original.
                "cer_enhanced_sim": enhanced_sim_cer,  # CER specific to this variant.
                "improved": improved,  # Strict gain (cer_enhanced_sim < cer_original_sim) or None.
                "ref_len": ref_len,  # Normalized reference character count (>= 0).
                "edit_distance_original": original_details["edit_distance"],  # Original arm edit distance.
                "edit_distance_original_sim": original_sim_details["edit_distance"],  # Sim baseline edits.
                "edit_distance_enhanced_sim": enhanced_sim_details["edit_distance"],  # Enhanced arm edits.
                "null_reason": null_reason,  # Machine-readable reason when CER is None, else None.
                "target_in_crop": target_in_crop,  # Optional crop-framing audit flag (bool | None).
                "paired_diff": paired_diff,  # cer_original_sim - cer_enhanced_sim (positive = better).
            })
    # Preserve variant keys and the standalone result layout, including empty selections.
    return {
        method: _preset_result(items, variants[method].name, condition, simulate_version, engine)
        for method, items in items_by_variant.items()
    }


def _preset_result(
    items: list[dict[str, object]],  # Per-row CERs and labels for one variant.
    preset_name: str,  # Standard name or the custom preset's own label.
    condition: str,  # Simulated vision condition.
    simulate_version: str,  # Frozen simulation parameter version.
    engine: str,  # OCR engine and language identifier.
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
    )


def _git_revision() -> str:
    """Read the current code revision for an opted-in result record."""
    # A source archive or machine without Git still gets a nonempty revision field.
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"],  # Read only the current commit identifier.
            cwd=REPO_ROOT,  # Query this checkout regardless of launch directory.
            capture_output=True,  # Keep stdout reserved for the final JSON object.
            text=True,  # Decode the commit ID as text.
            check=True,  # Detect a failed repository query.
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"  # Revision unavailable.
    return revision or "unknown"  # Also handle an empty successful response.


def main(
    argv: list[str] | None = None,  # Script arguments, excluding the script name.
    *,
    ocr_backend: Callable[[np.ndarray], str] | None = None,  # Inject recognition for tests.
    results_dir: Path | str | None = None,  # Optional directory for an opted-in record.
) -> int:
    """Evaluate a manifest split with optional overrides, print ASCII JSON, and optionally save one record."""
    # Define the protocol's CLI interface without reading data.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)  # Split CSV.
    parser.add_argument("--split", required=True, choices=SPLITS)  # Dataset subset.
    parser.add_argument("--condition", required=True, choices=SUPPORTED_CONDITIONS)  # Simulated vision.
    parser.add_argument("--preset", choices=tuple(PRESETS))  # Defaults to the condition after parsing.
    parser.add_argument("--zoom", type=float, help="Magnification override (>= 1.0).")
    parser.add_argument("--clahe-clip", type=float, help="CLAHE clip limit override (> 0).")
    parser.add_argument("--sharpen", type=float, help="Unsharp-mask amount override (>= 0).")
    parser.add_argument("--display", type=str, help="Display mode override.")
    parser.add_argument("--blue-gain", type=float, help="Blue-channel gain override (>= 1.0).")
    # Choose a fixed denoiser or a comparison so the effective denoiser is unambiguous.
    denoise_options = parser.add_mutually_exclusive_group()
    denoise_options.add_argument("--denoise", type=str, help="Denoise method override.")
    denoise_options.add_argument("--denoisers", help="Comma-delimited denoiser comparison variants.")
    parser.add_argument("--simulate-version", default=DEFAULT_PARAMS_VERSION)  # Simulation parameters.
    parser.add_argument("--ocr-lang", default=DEFAULT_OCR_LANG)  # Recognition language.
    parser.add_argument("--tier", choices=("E0", "E1", "E2"), default="E1")  # Evidence tier.
    parser.add_argument("--write-record", action="store_true")  # Explicitly permit a record write.
    parser.add_argument("--no-verify-hashes", action="store_true")  # Omit image digest checks.
    arguments = sys.argv[1:] if argv is None else argv  # Capture the invocation for record metadata.
    args = parser.parse_args(arguments)  # Parse before reading the manifest or contacting OCR.
    # E2 requires a verified held-out split regardless of whether a record will be written.
    if args.tier == "E2" and (args.split != "test" or args.no_verify_hashes):
        parser.error("E2 requires --split test and image hash verification")
    # Resolve and validate the effective settings before any manifest I/O. None preserves each base field.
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
    # Reuse identical simulation and OCR settings in either route.
    options = {
        "condition": args.condition,  # Simulated vision condition.
        "simulate_version": args.simulate_version,  # Version used in both simulated arms.
        "ocr_lang": args.ocr_lang,  # Recognition language.
        "ocr_backend": ocr_backend,  # Optional recognition override.
    }
    # Capture the manifest hash before evaluation when record metadata will need it.
    manifest_hash = file_sha256(args.manifest) if args.write_record else None
    # Load and verify this split before decoding any images.
    rows = load_manifest(args.manifest, split=args.split, verify_hashes=not args.no_verify_hashes)
    # Evaluate one fixed preset by default or compare the requested denoisers.
    denoisers = None
    if args.denoisers is None:
        metrics = evaluate_preset(rows, preset=preset, **options)
    else:
        denoisers = [method.strip() for method in args.denoisers.split(",")]  # Trim CLI separators.
        metrics = compare_denoisers(rows, base_preset=preset, denoisers=denoisers, **options)
    # Stdout contains metrics in either mode and starts with no record ID.
    output = {"metrics": metrics, "record_id": None}
    if args.write_record:
        # Record optional OCR package metadata only if the real adapter was selected.
        from importlib.metadata import PackageNotFoundError, version

        backend_description = "injected OCR backend"  # Explicitly identify test or custom backends.
        if ocr_backend is None:
            try:
                backend_description = f"{OCR_ENGINE_NAME} {version(OCR_ENGINE_NAME)}"
            except PackageNotFoundError:
                backend_description = f"{OCR_ENGINE_NAME} (distribution version unavailable)"
        # Distinguish comparison records from single-preset runs in filenames.
        slug = f"mode2-ocr-{args.condition}"  # Condition is constrained to safe ID characters.
        if denoisers is not None:
            slug += "-denoisers"
        record_id = make_record_id("C", slug)  # Public helper supplies the UTC run stamp.
        # Count distinct capture sessions for record["dataset"] and the limitations note.
        session_count = len({row["session"] for row in rows})
        record = {
            "id": record_id,  # Timestamped identifier for the immutable record.
            "part": "C",  # Mode 2 project ownership.
            "tier": args.tier,  # Requested evidence tier after CLI validation.
            "git_commit": _git_revision(),  # Current checked-out revision or fallback.
            "machine": f"{platform.system()} {platform.machine()}, GPU not probed",  # OS and CPU architecture.
            "environment": (  # Active prefix label and versions of key runtime packages.
                f"{Path(sys.prefix).name}, Python {platform.python_version()}, "
                f"NumPy {np.__version__}, OpenCV {cv2.__version__}, {backend_description}"
            ),
            "dataset": {
                "manifest": str(args.manifest),  # Manifest used for this run.
                "manifest_sha256": manifest_hash,  # Digest of the input manifest.
                "split": args.split,  # Selected CSV subset.
                "n": len(rows),  # Number of photos in that subset.
                "session_count": session_count,  # Distinct capture sessions represented in split.
            },
            "config": {
                "condition": args.condition,  # Simulated vision condition.
                "preset": preset.name,  # Base preset shared by all arms and variants.
                "preset_settings": asdict(preset),  # Frozen values used for reproducibility.
                "denoisers": denoisers,  # Requested replacements, if comparing.
                "simulate_version": args.simulate_version,  # Parameter table version.
                "ocr_engine": get_ocr_engine_spec(args.ocr_lang),  # Engine and language.
                "verify_hashes": not args.no_verify_hashes,  # Image integrity check status.
            },
            "metrics": metrics,  # Numeric aggregates and per-photo metrics without transcripts.
            "runs": 1,  # One invocation of the comparison or single-preset evaluation.
            "limitations": (  # Context for interpreting the measurements and undefined CERs.
                f"OCR is a proxy for legibility under simulated vision; {len(rows)} photos "
                f"from {session_count} sessions. CER is undefined for empty normalized references."
            ),
            "command": shlex.join(["python", "eval/eval_mode2_ocr.py", *arguments]),  # Invocation.
        }
        # The immutable writer owns record creation and collision handling.
        record_path = write_record(record, results_dir=results_dir)
        # Publish the ID and path only after the writer has succeeded.
        output.update(record_id=record_id, record_path=str(record_path))
    # ASCII escaping keeps filenames safe for consoles with legacy encodings.
    print(json.dumps(output, ensure_ascii=True, allow_nan=False))
    return 0  # A completed evaluation exits successfully.


# The CLI guard leaves module imports available for callers and tests.
if __name__ == "__main__":
    raise SystemExit(main())  # Forward main's status to the shell.

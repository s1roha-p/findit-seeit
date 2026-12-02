"""Audit Mode 2 development pilot coverage, floors, variance, and stop/go decisions.

Implements the T-7 (A-009) development pilot stop/go auditor using only the
Python standard library plus helpers from ``eval.eval_mode2_ocr``. This module
produces zero-PII numeric summaries and performs zero file writes.
"""

from __future__ import annotations  # Defer type annotation evaluation until runtime inspection.

import argparse  # Parse and validate CLI flags for standalone pilot audits.
import csv  # Read optional UTF-8 planned roster CSV files by column name.
import json  # Load input JSON artifacts and emit strict ASCII JSON to stdout.
import math  # Validate finite numeric inputs and compute square roots.
import sys  # Bootstrap repository import paths and read CLI arguments.
from collections.abc import Mapping, Sequence  # Validate container shapes for items and rosters.
from pathlib import Path  # Resolve repository root and filesystem paths portably.

# Anchor standalone imports at the repository root without relying on PYTHONPATH.
_REPO_ROOT = Path(__file__).resolve().parent.parent
# Prepend src/ and repo root once so local packages shadow any installed copies.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    # Avoid inserting duplicate path entries when invoked under pytest or another runner.
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

from eval.eval_mode2_ocr import (  # Reuse canonical size bands, crop flag parser, and session summary.
    SIZE_BANDS,  # Ordered tuple of valid text-size bands: ("small", "medium", "large").
    _parse_target_in_crop,  # Strict parser for optional target_in_crop boolean flags.
    summarize_by_session,  # Equal-band session-level paired difference aggregator.
)

# Public API exported by ``from eval.dev_pilot import *``.
__all__ = [
    "audit_pilot_coverage_and_floors",
    "compute_variance_components",
    "evaluate_dev_pilot",
    "main",
]

# Allowed residual variance pooling models for variance-component estimation.
_VARIANCE_MODELS = ("heterogeneous", "common")
# Required column headers when loading an optional planned roster CSV via CLI.
_ROSTER_REQUIRED_FIELDS = ("file", "session", "size_band")
# Supported dataset split names for optional CLI --split filtering of a roster CSV.
_SPLITS = ("dev", "test")
# Decision-table threshold for between-session share B (Row 5 vs Row 6).
_B_THRESHOLD = 0.50
# Decision-table threshold for small-band share of within-photo variance (Row 6).
_V_SMALL_SHARE_THRESHOLD = 0.60


def _validate_non_empty_str(value: object, *, field: str, label: str) -> str:
    """Validate that a required string field is a non-empty stripped ``str``.

    Args:
        value: candidate field value to inspect.
        field: field name included in ``ValueError`` diagnostics.
        label: item or row location label included in ``ValueError`` diagnostics.

    Returns:
        The validated ``str`` value unchanged.

    Raises:
        ValueError: ``value`` is not a ``str`` or contains only whitespace.
    """
    # Reject non-strings and empty/whitespace-only strings loudly.
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string at {label}; got {value!r}")
    return value


def _validate_size_band(value: object, *, label: str) -> str:
    """Validate that a size-band label is a ``str`` in ``SIZE_BANDS``.

    Args:
        value: candidate ``size_band`` field value.
        label: item or row location label for error reporting.

    Returns:
        The validated ``size_band`` string.

    Raises:
        ValueError: ``value`` is not a ``str`` or is not in ``SIZE_BANDS``.
    """
    # Require an exact match against the frozen protocol size bands.
    if not isinstance(value, str) or value not in SIZE_BANDS:
        raise ValueError(
            f"Invalid size_band {value!r} at {label}; expected one of {SIZE_BANDS}"
        )
    return value


def _parse_optional_finite_float(value: object, *, field: str, label: str) -> float | None:
    """Validate an optional numeric field as ``None`` or a finite non-``bool`` float.

    Args:
        value: candidate numeric field value.
        field: field name included in ``ValueError`` diagnostics.
        label: item location label included in ``ValueError`` diagnostics.

    Returns:
        ``None`` when ``value is None``, otherwise ``float(value)``.

    Raises:
        ValueError: ``value`` is a ``bool``, non-numeric, NaN, or infinite.
    """
    # Explicit None indicates an undefined measurement (e.g. empty reference).
    if value is None:
        return None
    # Reject booleans (subclass of int in Python), non-reals, NaN, and +/-inf.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(
            f"Invalid {field} {value!r} at {label}; expected finite real number or None"
        )
    return float(value)


def _normalize_items(
    items: Sequence[Mapping[str, object]],  # Raw caller-supplied per-item mappings.
    *,
    require_file: bool = False,  # Enforce non-empty file IDs when joining against a roster.
) -> list[dict[str, object]]:
    """Validate and normalize per-item evaluation mappings without mutating inputs.

    Args:
        items: sequence of per-item audit mappings.
        require_file: when ``True``, every item must carry a non-empty ``"file"`` string.

    Returns:
        A fresh list of validated, normalized dictionaries with canonical keys
        (``file``, ``session``, ``size_band``, ``cer_original_sim``,
        ``cer_enhanced_sim``, ``paired_diff``, ``target_in_crop``, ``null_reason``).

    Raises:
        ValueError: ``items`` is not a valid sequence of mappings, any field fails
            type/domain validation, or duplicate ``"file"`` values are encountered.
    """
    # Reject bare strings/bytes and non-sequence objects so bad calls fail immediately.
    if isinstance(items, (str, bytes, bytearray)) or not isinstance(items, Sequence):
        raise ValueError(f"items must be a sequence of mappings; got {type(items).__name__}")

    normalized: list[dict[str, object]] = []  # Validated shallow copies in input order.
    seen_files: set[str] = set()  # Track non-None file identifiers to prevent duplicates.

    # Inspect and normalize each item one by one.
    for index, raw_item in enumerate(items):
        label = f"items[{index}]"  # Human-readable position label for diagnostics.
        if not isinstance(raw_item, Mapping):
            raise ValueError(f"item at {label} must be a mapping; got {type(raw_item).__name__}")

        # Validate required session ID and text-size band.
        session = _validate_non_empty_str(raw_item.get("session"), field="session", label=label)
        size_band = _validate_size_band(raw_item.get("size_band"), label=label)

        # Validate optional file identifier and enforce uniqueness across items.
        raw_file = raw_item.get("file")
        file_label: str | None = None
        if raw_file is None:
            if require_file:
                raise ValueError(f"file is required when roster is provided at {label}")
        else:
            file_label = _validate_non_empty_str(raw_file, field="file", label=label)
            if file_label in seen_files:
                raise ValueError(f"Duplicate file {file_label!r} in items at {label}")
            seen_files.add(file_label)

        # Validate optional degraded-arm CER fields as None or finite floats.
        cer_orig = _parse_optional_finite_float(
            raw_item.get("cer_original_sim"),
            field="cer_original_sim",
            label=label,
        )
        cer_enh = _parse_optional_finite_float(
            raw_item.get("cer_enhanced_sim"),
            field="cer_enhanced_sim",
            label=label,
        )

        # Respect an explicit paired_diff key (including None); otherwise derive from CERs.
        if "paired_diff" in raw_item:
            paired_diff = _parse_optional_finite_float(
                raw_item["paired_diff"],
                field="paired_diff",
                label=label,
            )
        elif cer_orig is not None and cer_enh is not None:
            paired_diff = float(cer_orig - cer_enh)
        else:
            paired_diff = None

        # Validate optional crop-framing indicator using the canonical parser.
        target_in_crop = _parse_target_in_crop(
            raw_item.get("target_in_crop"),
            label=file_label or label,
        )

        # Validate optional machine-readable null_reason string.
        raw_reason = raw_item.get("null_reason")
        if raw_reason is not None and not isinstance(raw_reason, str):
            raise ValueError(
                f"Invalid null_reason {raw_reason!r} at {label}; expected str or None"
            )

        # Append the clean normalized dict without retaining any extra/PII fields.
        normalized.append(
            {
                "file": file_label,  # File identifier or None when roster is absent.
                "session": session,  # Validated capture session ID.
                "size_band": size_band,  # Validated text-size band.
                "cer_original_sim": cer_orig,  # Finite baseline simulated CER or None.
                "cer_enhanced_sim": cer_enh,  # Finite enhanced simulated CER or None.
                "paired_diff": paired_diff,  # Finite paired CER gain or None.
                "target_in_crop": target_in_crop,  # Parsed bool or None crop flag.
                "null_reason": raw_reason,  # Optional string reason or None.
            }
        )

    return normalized


def _normalize_roster(
    roster: Sequence[Mapping[str, object]],  # Caller-supplied planned roster mappings.
) -> list[dict[str, str]]:
    """Validate and normalize a planned pilot roster sequence.

    Args:
        roster: sequence of roster row mappings containing ``file``, ``session``,
            and ``size_band``.

    Returns:
        A fresh list of validated roster dicts with ``file``, ``session``, and ``size_band``.

    Raises:
        ValueError: ``roster`` is not a sequence of mappings, any required field is
            invalid, or duplicate ``"file"`` values appear.
    """
    # Reject bare strings/bytes and non-sequence containers.
    if isinstance(roster, (str, bytes, bytearray)) or not isinstance(roster, Sequence):
        raise ValueError(f"roster must be a sequence of mappings; got {type(roster).__name__}")

    normalized: list[dict[str, str]] = []  # Validated roster entries in input order.
    seen_files: set[str] = set()  # Guard against duplicate planned file entries.

    for index, raw_row in enumerate(roster):
        label = f"roster[{index}]"  # Location label for diagnostic messages.
        if not isinstance(raw_row, Mapping):
            raise ValueError(f"roster entry at {label} must be a mapping; got {type(raw_row).__name__}")

        # Validate required file, session, and size_band fields.
        file_label = _validate_non_empty_str(raw_row.get("file"), field="file", label=label)
        if file_label in seen_files:
            raise ValueError(f"Duplicate file {file_label!r} in roster at {label}")
        seen_files.add(file_label)

        session = _validate_non_empty_str(raw_row.get("session"), field="session", label=label)
        size_band = _validate_size_band(raw_row.get("size_band"), label=label)

        normalized.append(
            {
                "file": file_label,  # Unique planned file identifier.
                "session": session,  # Planned capture session ID.
                "size_band": size_band,  # Planned text-size band.
            }
        )

    return normalized


def _build_coverage_block(
    true_count: int,  # Count of planned photos with target_in_crop is True.
    false_count: int,  # Count of planned photos with target_in_crop is False.
    unknown_count: int,  # Count of planned photos with unknown coverage (None or absent).
    *,
    sessions_with_known_flags: int | None = None,  # Included on overall and by_band blocks.
) -> dict[str, object]:
    """Build a coverage summary dictionary with known loss rate and missingness bounds.

    Args:
        true_count: number of items confirmed in-crop (T).
        false_count: number of items confirmed clipped/lost (L).
        unknown_count: number of items with unknown crop status (U), including absent rows.
        sessions_with_known_flags: optional count of distinct sessions with ``T + L > 0``.

    Returns:
        Dictionary with planned counts, known loss rate, and ``[L/N, (L+U)/N]`` bounds.
    """
    n_planned = true_count + false_count + unknown_count  # Total planned denominator N.
    known_count = true_count + false_count  # Denominator T + L for known crop flags.
    # Compute loss rate among known flags, guarding against zero denominator.
    known_loss_rate: float | None = (
        float(false_count / known_count) if known_count > 0 else None
    )
    # Compute conservative lower and upper bounds on lost fraction over all planned photos.
    loss_bound_low: float | None = (
        float(false_count / n_planned) if n_planned > 0 else None
    )
    loss_bound_high: float | None = (
        float((false_count + unknown_count) / n_planned) if n_planned > 0 else None
    )
    block: dict[str, object] = {
        "n_planned": n_planned,  # Total planned items in this slice (T + L + U).
        "true_count": true_count,  # Confirmed in-crop count (T).
        "false_count": false_count,  # Confirmed crop-loss count (L).
        "unknown_count": unknown_count,  # Unknown or absent coverage count (U).
        "known_loss_rate": known_loss_rate,  # L / (T + L), or None when T + L == 0.
        "loss_bound_low": loss_bound_low,  # L / N, or None when N == 0.
        "loss_bound_high": loss_bound_high,  # (L + U) / N, or None when N == 0.
    }
    # Attach session-level known-flag coverage count on overall and per-band summaries.
    if sessions_with_known_flags is not None:
        block["sessions_with_known_flags"] = sessions_with_known_flags
    return block


def _build_floor_block(cell_items: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Compute baseline and enhanced zero-CER floor statistics for a slice of items.

    Args:
        cell_items: normalized per-item dictionaries belonging to one band or session-band cell.

    Returns:
        Dictionary of baseline floor counts/rates, max improvable share, enhanced zero
        counts/rates, and floor-to-worse counts.
    """
    defined_baseline_count = 0  # Count of items with finite cer_original_sim.
    baseline_zero_count = 0  # Count of items with cer_original_sim == 0.0.
    defined_enhanced_count = 0  # Count of items with finite cer_enhanced_sim.
    enhanced_zero_count = 0  # Count of items with cer_enhanced_sim == 0.0.
    floor_to_worse_count = 0  # Count of items with cer_original_sim == 0.0 and cer_enhanced_sim > 0.0.

    # Tally baseline floor, enhanced zero, and floor-to-worse counts in a single pass.
    for item in cell_items:
        cer_orig = item["cer_original_sim"]
        cer_enh = item["cer_enhanced_sim"]
        if isinstance(cer_orig, float):
            defined_baseline_count += 1
            if cer_orig == 0.0:
                baseline_zero_count += 1
                if isinstance(cer_enh, float) and cer_enh > 0.0:
                    floor_to_worse_count += 1
        if isinstance(cer_enh, float):
            defined_enhanced_count += 1
            if cer_enh == 0.0:
                enhanced_zero_count += 1

    # Compute rates safely, returning None when the corresponding denominator is zero.
    baseline_floor_rate: float | None = (
        float(baseline_zero_count / defined_baseline_count)
        if defined_baseline_count > 0
        else None
    )
    max_improvable_share: float | None = (
        float(1.0 - baseline_floor_rate) if baseline_floor_rate is not None else None
    )
    enhanced_zero_rate: float | None = (
        float(enhanced_zero_count / defined_enhanced_count)
        if defined_enhanced_count > 0
        else None
    )

    return {
        "defined_baseline_count": defined_baseline_count,  # Items with finite cer_original_sim.
        "baseline_zero_count": baseline_zero_count,  # Items at the baseline 0.0 CER floor.
        "baseline_floor_rate": baseline_floor_rate,  # Baseline floor share, or None.
        "max_improvable_share": max_improvable_share,  # Upper bound 1 - F_b on strict gains, or None.
        "defined_enhanced_count": defined_enhanced_count,  # Items with finite cer_enhanced_sim.
        "enhanced_zero_count": enhanced_zero_count,  # Items with cer_enhanced_sim == 0.0.
        "enhanced_zero_rate": enhanced_zero_rate,  # Enhanced zero-CER share, or None.
        "floor_to_worse_count": floor_to_worse_count,  # Baseline-zero items degraded by enhancement.
    }


def _coverage_bucket_key(flag: object) -> str:
    """Map a parsed ``target_in_crop`` value (``bool | None``) to its tally key."""
    # Map True -> "true", False -> "false", and None -> "unknown".
    if flag is True:
        return "true"
    if flag is False:
        return "false"
    return "unknown"


def audit_pilot_coverage_and_floors(
    items: Sequence[Mapping[str, object]],  # Observed per-item evaluation mappings.
    *,
    roster: Sequence[Mapping[str, object]] | None = None,  # Optional planned roster mappings.
) -> dict[str, object]:
    """Audit roster reconciliation, crop coverage bounds, missingness, and baseline floors.

    Args:
        items: sequence of per-item evaluation mappings.
        roster: optional sequence of planned roster mappings with ``file``, ``session``,
            and ``size_band``. When supplied, every item in ``items`` must carry a
            non-empty unique ``file`` identifier for joining.

    Returns:
        Zero-PII audit dictionary with keys ``n_planned``, ``n_observed``,
        ``absent_files``, ``unexpected_files``, ``mismatched_metadata_files``,
        ``coverage``, ``missingness``, and ``floors``.

    Raises:
        ValueError: ``items`` or ``roster`` fails schema or uniqueness validation.
    """
    # Validate observed items and optional planned roster before any aggregation.
    norm_items = _normalize_items(items, require_file=(roster is not None))
    norm_roster = _normalize_roster(roster) if roster is not None else []

    # Reconcile observed items against the planned roster when a roster is provided.
    absent_files: list[str] = []  # Planned roster files absent from observed items.
    unexpected_files: list[str] = []  # Observed item files missing from the planned roster.
    mismatched_metadata_files: list[str] = []  # Files whose session or size_band disagree.
    absent_rows: list[dict[str, str]] = []  # Full roster rows for absent files.

    if roster is not None:
        roster_by_file = {row["file"]: row for row in norm_roster}
        items_by_file = {str(item["file"]): item for item in norm_items}
        # Identify absent planned files and keep their roster rows for coverage tallies.
        absent_files = sorted(f for f in roster_by_file if f not in items_by_file)
        absent_rows = [roster_by_file[f] for f in absent_files]
        # Identify unexpected observed files not present in the planned roster.
        unexpected_files = sorted(f for f in items_by_file if f not in roster_by_file)
        # Identify files present in both tables whose session or size_band metadata differ.
        mismatched_metadata_files = sorted(
            f
            for f in roster_by_file
            if f in items_by_file
            and (
                roster_by_file[f]["session"] != items_by_file[f]["session"]
                or roster_by_file[f]["size_band"] != items_by_file[f]["size_band"]
            )
        )

    # Collect every session ID appearing across observed items and the planned roster.
    all_sessions = sorted(
        {str(item["session"]) for item in norm_items}
        | {row["session"] for row in norm_roster}
    )

    # Initialize per-(session, band) coverage counters: [true_count, false_count, unknown_count].
    cov_counts: dict[str, dict[str, list[int]]] = {
        sid: {band: [0, 0, 0] for band in SIZE_BANDS} for sid in all_sessions
    }
    # Tally observed items into their (session, size_band) coverage buckets.
    for item in norm_items:
        sid = str(item["session"])
        band = str(item["size_band"])
        flag = item["target_in_crop"]
        if flag is True:
            cov_counts[sid][band][0] += 1
        elif flag is False:
            cov_counts[sid][band][1] += 1
        else:
            cov_counts[sid][band][2] += 1

    # Absent planned roster rows count toward n_planned and unknown_count (U) in their cell.
    for absent_row in absent_rows:
        cov_counts[absent_row["session"]][absent_row["size_band"]][2] += 1

    # Build per-session, per-band, and overall coverage summaries.
    cov_by_session: dict[str, dict[str, dict[str, object]]] = {}
    for sid in all_sessions:
        cov_by_session[sid] = {
            band: _build_coverage_block(
                cov_counts[sid][band][0],
                cov_counts[sid][band][1],
                cov_counts[sid][band][2],
            )
            for band in SIZE_BANDS
        }

    cov_by_band: dict[str, dict[str, object]] = {}
    for band in SIZE_BANDS:
        band_t = sum(cov_counts[sid][band][0] for sid in all_sessions)
        band_f = sum(cov_counts[sid][band][1] for sid in all_sessions)
        band_u = sum(cov_counts[sid][band][2] for sid in all_sessions)
        band_known_sessions = sum(
            1
            for sid in all_sessions
            if (cov_counts[sid][band][0] + cov_counts[sid][band][1]) > 0
        )
        cov_by_band[band] = _build_coverage_block(
            band_t,
            band_f,
            band_u,
            sessions_with_known_flags=band_known_sessions,
        )

    overall_t = sum(cov_counts[sid][b][0] for sid in all_sessions for b in SIZE_BANDS)
    overall_f = sum(cov_counts[sid][b][1] for sid in all_sessions for b in SIZE_BANDS)
    overall_u = sum(cov_counts[sid][b][2] for sid in all_sessions for b in SIZE_BANDS)
    overall_known_sessions = sum(
        1
        for sid in all_sessions
        if sum(cov_counts[sid][b][0] + cov_counts[sid][b][1] for b in SIZE_BANDS) > 0
    )
    cov_overall = _build_coverage_block(
        overall_t,
        overall_f,
        overall_u,
        sessions_with_known_flags=overall_known_sessions,
    )

    n_observed = len(norm_items)  # Count of observed items passed to the auditor.
    n_planned = n_observed + len(absent_files)  # Total planned items (observed + absent).

    # Compute missingness tables, win-fraction bounds, and T-only sensitivity summary.
    absent_count = len(absent_files)  # Count of planned roster files missing from items.
    undefined_pair_count = 0  # Count of observed items with paired_diff is None.
    undefined_reason_counts: dict[str, int] = {}  # Unsorted tally of null_reason values.
    valid_by_coverage: dict[str, int] = {"true": 0, "false": 0, "unknown": 0}
    undefined_by_coverage: dict[str, int] = {"true": 0, "false": 0, "unknown": 0}
    win_count = 0  # Count of observed items with strictly positive finite paired_diff.
    t_only_items: list[dict[str, object]] = []  # Subset of items confirmed in-crop (T).

    for item in norm_items:
        cov_key = _coverage_bucket_key(item["target_in_crop"])
        if item["target_in_crop"] is True:
            t_only_items.append(item)
        paired_diff = item["paired_diff"]
        if paired_diff is None:
            undefined_pair_count += 1
            undefined_by_coverage[cov_key] += 1
            raw_reason = item["null_reason"]
            # Normalize missing or whitespace-only reasons to "unspecified".
            reason_key = (
                raw_reason.strip() if isinstance(raw_reason, str) and raw_reason.strip() else "unspecified"
            )
            undefined_reason_counts[reason_key] = undefined_reason_counts.get(reason_key, 0) + 1
        else:
            valid_by_coverage[cov_key] += 1
            if isinstance(paired_diff, float) and paired_diff > 0.0:
                win_count += 1

    # Sort undefined_by_reason keys deterministically for stable JSON output.
    undefined_by_reason = {
        key: undefined_reason_counts[key] for key in sorted(undefined_reason_counts)
    }
    # Compute all-planned win-fraction bounds [k/N, (k + absent + undefined)/N].
    win_bound_low: float | None = float(win_count / n_planned) if n_planned > 0 else None
    win_bound_high: float | None = (
        float((win_count + absent_count + undefined_pair_count) / n_planned)
        if n_planned > 0
        else None
    )
    # Run the canonical session summary restricted to confirmed in-crop (T) items.
    t_only_session_summary = summarize_by_session(t_only_items)

    missingness: dict[str, object] = {
        "absent_count": absent_count,  # Count of absent planned roster rows.
        "undefined_pair_count": undefined_pair_count,  # Observed items with paired_diff is None.
        "undefined_by_reason": undefined_by_reason,  # Sorted counts by null_reason.
        "valid_by_coverage": valid_by_coverage,  # Finite paired_diff items split by T/L/U.
        "undefined_by_coverage": undefined_by_coverage,  # Undefined paired_diff items split by T/L/U.
        "win_bound_low": win_bound_low,  # Lower bound k / n_planned, or None.
        "win_bound_high": win_bound_high,  # Upper bound (k + absent + undefined) / n_planned, or None.
        "t_only_session_summary": t_only_session_summary,  # Sensitivity summary over T-only items.
    }

    # Build baseline and enhanced zero-CER floor tables by band and by session x band.
    floors_by_band: dict[str, dict[str, object]] = {
        band: _build_floor_block([item for item in norm_items if item["size_band"] == band])
        for band in SIZE_BANDS
    }
    floors_by_session: dict[str, dict[str, dict[str, object]]] = {
        sid: {
            band: _build_floor_block(
                [
                    item
                    for item in norm_items
                    if item["session"] == sid and item["size_band"] == band
                ]
            )
            for band in SIZE_BANDS
        }
        for sid in all_sessions
    }

    return {
        "n_planned": n_planned,  # Total planned items (observed + absent roster rows).
        "n_observed": n_observed,  # Total observed items passed to the auditor.
        "absent_files": absent_files,  # Sorted planned roster files absent from items.
        "unexpected_files": unexpected_files,  # Sorted observed files absent from roster.
        "mismatched_metadata_files": mismatched_metadata_files,  # Sorted metadata mismatches.
        "coverage": {
            "overall": cov_overall,  # Overall coverage counts, loss rate, bounds, known sessions.
            "by_band": cov_by_band,  # Per-band coverage blocks in SIZE_BANDS order.
            "by_session": cov_by_session,  # Sorted per-session x per-band coverage blocks.
        },
        "missingness": missingness,  # Missingness breakdown, win bounds, and T-only sensitivity.
        "floors": {
            "by_band": floors_by_band,  # Pooled per-band baseline/enhanced floor metrics.
            "by_session": floors_by_session,  # Sorted per-session x per-band floor metrics.
        },
    }


def _compute_variance_core(
    norm_items: Sequence[Mapping[str, object]],  # Already-validated normalized item dicts.
    variance_model: str,  # Validated variance model ("heterogeneous" or "common").
) -> dict[str, object]:
    """Compute within-cell and between-session variance components without recursion.

    Args:
        norm_items: sequence of normalized item dictionaries.
        variance_model: either ``"heterogeneous"`` or ``"common"``.

    Returns:
        Dictionary of cell counts, cell means, session scores, residual variances,
        between-session variance ``tau2``, ``icc``, ``B``, and ``v_small_share``.
    """
    # Collect all sessions present in norm_items in deterministic sorted order.
    all_sessions = sorted({str(item["session"]) for item in norm_items})

    # Partition finite paired_diff observations into (session, size_band) cells.
    cell_diffs: dict[str, dict[str, list[float]]] = {
        sid: {band: [] for band in SIZE_BANDS} for sid in all_sessions
    }
    for item in norm_items:
        paired_diff = item["paired_diff"]
        if isinstance(paired_diff, float):
            cell_diffs[str(item["session"])][str(item["size_band"])].append(paired_diff)

    # Record per-cell finite pair counts and sample means (None when n_sb == 0).
    cell_counts: dict[str, dict[str, int]] = {
        sid: {band: len(cell_diffs[sid][band]) for band in SIZE_BANDS}
        for sid in all_sessions
    }
    cell_means: dict[str, dict[str, float | None]] = {
        sid: {
            band: (
                float(sum(cell_diffs[sid][band]) / len(cell_diffs[sid][band]))
                if cell_diffs[sid][band]
                else None
            )
            for band in SIZE_BANDS
        }
        for sid in all_sessions
    }

    # Pool within-cell squared deviations and residual degrees of freedom per band.
    sse_by_band: dict[str, float] = {}
    df_by_band: dict[str, int] = {}
    sigma2_by_band: dict[str, float | None] = {}
    for band in SIZE_BANDS:
        sse = 0.0  # Sum of squared within-cell deviations for this band.
        df = 0  # Residual degrees of freedom sum_s (n_sb - 1) across nonempty cells.
        for sid in all_sessions:
            diffs = cell_diffs[sid][band]
            n_sb = len(diffs)
            if n_sb >= 1:
                mean_sb = cell_means[sid][band]
                assert mean_sb is not None  # Guaranteed because n_sb >= 1.
                sse += sum((val - mean_sb) ** 2 for val in diffs)
                df += n_sb - 1
        sse_by_band[band] = float(sse)
        df_by_band[band] = int(df)
        # Guard against division by zero when df == 0 (no cell has >= 2 valid pairs).
        sigma2_by_band[band] = float(sse / df) if df > 0 else None

    # Compute pooled common residual variance and equal-band average residual variance.
    total_df = sum(df_by_band.values())
    total_sse = sum(sse_by_band.values())
    sigma2_common: float | None = float(total_sse / total_df) if total_df > 0 else None
    sigma2_equal_band_avg: float | None = (
        float(sum(float(sigma2_by_band[band]) for band in SIZE_BANDS) / 3.0)
        if all(sigma2_by_band[band] is not None for band in SIZE_BANDS)
        else None
    )

    # Select effective per-band and overall residual variances for the requested model.
    if variance_model == "common":
        sigma2_effective: float | None = sigma2_common
        sigma2_b_eff: dict[str, float | None] = {band: sigma2_common for band in SIZE_BANDS}
    else:
        sigma2_effective = sigma2_equal_band_avg
        sigma2_b_eff = {band: sigma2_by_band[band] for band in SIZE_BANDS}

    # Identify complete sessions (>= 1 finite paired_diff in all three size bands).
    complete_sessions = [
        sid
        for sid in all_sessions
        if all(cell_counts[sid][band] >= 1 for band in SIZE_BANDS)
    ]
    n_complete_sessions = len(complete_sessions)

    # Compute equal-band session score X_s for complete sessions, None for incomplete ones.
    session_scores: dict[str, float | None] = {}
    x_values: list[float] = []
    for sid in all_sessions:
        if sid in complete_sessions:
            band_sum = sum(float(cell_means[sid][band]) for band in SIZE_BANDS)
            score = float(band_sum / 3.0)
            session_scores[sid] = score
            x_values.append(score)
        else:
            session_scores[sid] = None

    # Compute between-session sample variance s2_X, SD, and range over complete sessions.
    s2_x: float | None = None
    sd_x: float | None = None
    if n_complete_sessions >= 2:
        mean_x = sum(x_values) / n_complete_sessions
        s2_x = float(sum((val - mean_x) ** 2 for val in x_values) / (n_complete_sessions - 1))
        sd_x = float(math.sqrt(s2_x))
    x_range: list[float] | None = (
        [float(min(x_values)), float(max(x_values))] if n_complete_sessions >= 1 else None
    )

    # Compute within-photo variance contributions v_by_band, mean_v, and v_small_share.
    v_by_band: dict[str, float | None] = {band: None for band in SIZE_BANDS}
    mean_v: float | None = None
    v_small_share: float | None = None
    if n_complete_sessions >= 1 and all(sigma2_b_eff[band] is not None for band in SIZE_BANDS):
        # Compute per-session within-photo contribution v_s = (1/9) * sum_b sigma2_b / n_sb.
        v_sessions = [
            (1.0 / 9.0)
            * sum(float(sigma2_b_eff[band]) / cell_counts[sid][band] for band in SIZE_BANDS)
            for sid in complete_sessions
        ]
        mean_v = float(sum(v_sessions) / n_complete_sessions)
        # Compute per-band average V_b = mean_s(sigma2_b / n_sb) across complete sessions.
        v_by_band_vals: dict[str, float] = {
            band: float(
                sum(float(sigma2_b_eff[band]) / cell_counts[sid][band] for sid in complete_sessions)
                / n_complete_sessions
            )
            for band in SIZE_BANDS
        }
        v_by_band = {band: v_by_band_vals[band] for band in SIZE_BANDS}
        sum_v_band = sum(v_by_band_vals.values())
        # Guard against division by zero when all within-cell residuals are zero.
        v_small_share = (
            float(v_by_band_vals["small"] / sum_v_band) if sum_v_band > 0.0 else None
        )

    # Compute method-of-moments between-session variance tau2, share B, and ICCs.
    tau2_raw: float | None = None
    tau2: float | None = None
    b_share: float | None = None
    icc: float | None = None
    icc_by_band: dict[str, float | None] = {band: None for band in SIZE_BANDS}

    if s2_x is not None and mean_v is not None:
        tau2_raw = float(s2_x - mean_v)
        tau2 = float(max(0.0, tau2_raw))
        # Guard against 0/0 when both tau2 and mean_v are zero.
        b_denom = tau2 + mean_v
        b_share = float(tau2 / b_denom) if b_denom > 0.0 else None
        # Guard against 0/0 when both tau2 and sigma2_effective are zero.
        if sigma2_effective is not None and (tau2 + sigma2_effective) > 0.0:
            icc = float(tau2 / (tau2 + sigma2_effective))
        # Compute band-specific residual ICC rho_b = tau2 / (tau2 + sigma2_b_eff).
        for band in SIZE_BANDS:
            s2_b = sigma2_b_eff[band]
            if s2_b is not None and (tau2 + s2_b) > 0.0:
                icc_by_band[band] = float(tau2 / (tau2 + s2_b))

    return {
        "variance_model": variance_model,  # Active pooling model ("heterogeneous" or "common").
        "n_complete_sessions": n_complete_sessions,  # Count S of complete sessions.
        "complete_sessions": complete_sessions,  # Internal sorted list of complete session IDs.
        "cell_counts": cell_counts,  # Sorted session -> band -> finite pair count n_sb.
        "cell_means": cell_means,  # Sorted session -> band -> mean paired_diff or None.
        "session_scores": session_scores,  # Sorted session -> equal-band X_s or None.
        "s2_X": s2_x,  # Sample variance of X_s across complete sessions, or None.
        "sd_X": sd_x,  # Sample SD of X_s across complete sessions, or None.
        "x_range": x_range,  # [min(X_s), max(X_s)] across complete sessions, or None.
        "sse_by_band": sse_by_band,  # Pooled within-cell SSE per band.
        "df_by_band": df_by_band,  # Pooled within-cell residual df per band.
        "sigma2_by_band": sigma2_by_band,  # Within-cell residual variance per band, or None.
        "sigma2_common": sigma2_common,  # Pooled common residual variance, or None.
        "sigma2_equal_band_avg": sigma2_equal_band_avg,  # Mean of the 3 band variances, or None.
        "sigma2_effective": sigma2_effective,  # Active residual variance for overall ICC.
        "v_by_band": v_by_band,  # Per-band mean_s(sigma2_b / n_sb), or None.
        "mean_v": mean_v,  # Mean within-photo contribution to X_s variance, or None.
        "v_small_share": v_small_share,  # V_small / sum_b(V_b), or None.
        "tau2_raw": tau2_raw,  # Untruncated s2_X - mean_v, or None.
        "tau2": tau2,  # Truncated max(0.0, tau2_raw), or None.
        "icc": icc,  # Overall residual ICC tau2 / (tau2 + sigma2_effective), or None.
        "icc_by_band": icc_by_band,  # Per-band residual ICCs, or None.
        "B": b_share,  # Between-session share tau2 / (tau2 + mean_v), or None.
    }


def compute_variance_components(
    items: Sequence[Mapping[str, object]],  # Observed per-item evaluation mappings.
    *,
    variance_model: str = "heterogeneous",  # Residual variance model ("heterogeneous" or "common").
) -> dict[str, object]:
    """Estimate within-cell and between-session variance components and LOO stability.

    Implements the balanced and uneven-cell method-of-moments estimator from T-7
    section 2, including leave-one-complete-session-out sensitivity checks at
    ``S >= 3``.

    Args:
        items: sequence of per-item evaluation mappings.
        variance_model: ``"heterogeneous"`` (default) for per-band residual variances
            or ``"common"`` for a single pooled residual variance across bands.

    Returns:
        Zero-PII variance-component summary dictionary with all T-7 quantities and
        a ``leave_one_out`` stability sub-dictionary.

    Raises:
        ValueError: ``variance_model`` is invalid or ``items`` fails validation.
    """
    # Reject unknown variance-model names before processing items.
    if variance_model not in _VARIANCE_MODELS:
        raise ValueError(
            f"Invalid variance_model {variance_model!r}; expected one of {_VARIANCE_MODELS}"
        )

    # Validate items once and run the non-recursive core estimator on the full set.
    norm_items = _normalize_items(items, require_file=False)
    full = _compute_variance_core(norm_items, variance_model)
    complete_sessions = list(full.pop("complete_sessions"))  # Internal helper key not in output.
    n_complete = int(full["n_complete_sessions"])
    full_b = full["B"]
    full_v_small_share = full["v_small_share"]

    # Compute leave-one-complete-session-out sensitivity only when S >= 3.
    if n_complete < 3:
        leave_one_out: dict[str, object] = {
            "defined": False,  # Deletion leaves < 2 complete sessions, so s2_X is undefined.
            "by_dropped_session": {},  # Empty map when S < 3.
            "B_min": None,  # Undefined lower extremum of B.
            "B_max": None,  # Undefined upper extremum of B.
            "icc_min": None,  # Undefined lower extremum of ICC.
            "icc_max": None,  # Undefined upper extremum of ICC.
            "v_small_share_min": None,  # Undefined lower extremum of V_small share.
            "v_small_share_max": None,  # Undefined upper extremum of V_small share.
            "any_B_undefined": True,  # Treat undefined LOO as not estimable for stability gates.
            "any_v_small_share_undefined": True,  # Same conservative default for V_small share.
            "B_ge_050_stable": False,  # Row 5 requires S >= 3 and stable LOO.
            "B_lt_050_stable": False,  # Row 6 requires S >= 3 and stable LOO.
            "v_small_share_ge_060_stable": False,  # Row 6 requires S >= 3 and stable LOO.
        }
    else:
        by_dropped_session: dict[str, dict[str, float | None]] = {}
        # Delete each complete session one at a time and recompute non-recursively.
        for dropped_sid in complete_sessions:
            subset_items = [item for item in norm_items if item["session"] != dropped_sid]
            sub = _compute_variance_core(subset_items, variance_model)
            by_dropped_session[dropped_sid] = {
                "s2_X": sub["s2_X"],  # Deleted-session between-session variance.
                "mean_v": sub["mean_v"],  # Deleted-session mean within-photo variance.
                "tau2_raw": sub["tau2_raw"],  # Deleted-session raw tau2.
                "tau2": sub["tau2"],  # Deleted-session truncated tau2.
                "icc": sub["icc"],  # Deleted-session overall residual ICC.
                "B": sub["B"],  # Deleted-session between-session share B.
                "v_small_share": sub["v_small_share"],  # Deleted-session V_small share.
            }

        # Collect finite deletion values for extrema summaries.
        b_vals = [
            float(entry["B"])
            for entry in by_dropped_session.values()
            if isinstance(entry["B"], float)
        ]
        icc_vals = [
            float(entry["icc"])
            for entry in by_dropped_session.values()
            if isinstance(entry["icc"], float)
        ]
        v_vals = [
            float(entry["v_small_share"])
            for entry in by_dropped_session.values()
            if isinstance(entry["v_small_share"], float)
        ]

        # Check whether any deletion produced an undefined B or v_small_share.
        any_b_undefined = any(entry["B"] is None for entry in by_dropped_session.values())
        any_v_undefined = any(
            entry["v_small_share"] is None for entry in by_dropped_session.values()
        )

        # Evaluate strict T-7 stability flags: full estimate and EVERY deletion on same side.
        b_ge_050_stable = bool(
            isinstance(full_b, float)
            and full_b >= _B_THRESHOLD
            and not any_b_undefined
            and all(
                isinstance(entry["B"], float) and entry["B"] >= _B_THRESHOLD
                for entry in by_dropped_session.values()
            )
        )
        b_lt_050_stable = bool(
            isinstance(full_b, float)
            and full_b < _B_THRESHOLD
            and not any_b_undefined
            and all(
                isinstance(entry["B"], float) and entry["B"] < _B_THRESHOLD
                for entry in by_dropped_session.values()
            )
        )
        v_small_share_ge_060_stable = bool(
            isinstance(full_v_small_share, float)
            and full_v_small_share >= _V_SMALL_SHARE_THRESHOLD
            and not any_v_undefined
            and all(
                isinstance(entry["v_small_share"], float)
                and entry["v_small_share"] >= _V_SMALL_SHARE_THRESHOLD
                for entry in by_dropped_session.values()
            )
        )

        leave_one_out = {
            "defined": True,  # S >= 3 so every leave-one-out subset has >= 2 sessions.
            "by_dropped_session": by_dropped_session,  # Per-dropped-session estimates.
            "B_min": min(b_vals) if b_vals else None,  # Minimum defined B across deletions.
            "B_max": max(b_vals) if b_vals else None,  # Maximum defined B across deletions.
            "icc_min": min(icc_vals) if icc_vals else None,  # Minimum defined ICC across deletions.
            "icc_max": max(icc_vals) if icc_vals else None,  # Maximum defined ICC across deletions.
            "v_small_share_min": min(v_vals) if v_vals else None,  # Minimum defined V_small share.
            "v_small_share_max": max(v_vals) if v_vals else None,  # Maximum defined V_small share.
            "any_B_undefined": any_b_undefined,  # True if any deletion left B undefined.
            "any_v_small_share_undefined": any_v_undefined,  # True if any deletion left share None.
            "B_ge_050_stable": b_ge_050_stable,  # Stable B >= 0.50 across full and all deletions.
            "B_lt_050_stable": b_lt_050_stable,  # Stable B < 0.50 across full and all deletions.
            "v_small_share_ge_060_stable": v_small_share_ge_060_stable,  # Stable V_small >= 0.60.
        }

    full["leave_one_out"] = leave_one_out
    return full


def evaluate_dev_pilot(
    items: Sequence[Mapping[str, object]],  # Observed per-item evaluation mappings.
    *,
    roster: Sequence[Mapping[str, object]] | None = None,  # Optional planned roster mappings.
    variance_model: str = "heterogeneous",  # Residual variance model ("heterogeneous" or "common").
) -> dict[str, object]:
    """Run the complete T-7 development pilot audit and 7-row ordered stop/go table.

    Args:
        items: sequence of per-item evaluation mappings.
        roster: optional sequence of planned roster mappings for reconciliation.
        variance_model: ``"heterogeneous"`` (default) or ``"common"``.

    Returns:
        Zero-PII decision dictionary containing ``decision_row``, ``action``,
        ``sub_action``, ``reasons``, ``variance_model``, ``session_summary``,
        ``audit``, and ``variance``.

    Raises:
        ValueError: ``items``, ``roster``, or ``variance_model`` fails validation.
    """
    # Validate inputs once so paired_diff derivations stay consistent across all summaries.
    if variance_model not in _VARIANCE_MODELS:
        raise ValueError(
            f"Invalid variance_model {variance_model!r}; expected one of {_VARIANCE_MODELS}"
        )
    norm_items = _normalize_items(items, require_file=(roster is not None))

    # Compute the three audit components from the same validated item sequence.
    audit = audit_pilot_coverage_and_floors(norm_items, roster=roster)
    session_summary = summarize_by_session(norm_items)
    variance = compute_variance_components(norm_items, variance_model=variance_model)

    # Row 1: Reconcile roster mismatches, missing pairs, unknown flags, or incomplete sessions.
    row1_reasons: list[str] = []
    if audit["absent_files"]:
        row1_reasons.append(f"absent planned roster files: {len(audit['absent_files'])}")
    if audit["unexpected_files"]:
        row1_reasons.append(f"unexpected observed files not in roster: {len(audit['unexpected_files'])}")
    if audit["mismatched_metadata_files"]:
        row1_reasons.append(
            f"roster-item metadata mismatches: {len(audit['mismatched_metadata_files'])}"
        )
    if int(audit["missingness"]["undefined_pair_count"]) > 0:
        row1_reasons.append(
            f"undefined paired_diff items: {audit['missingness']['undefined_pair_count']}"
        )
    if int(audit["coverage"]["overall"]["unknown_count"]) > 0:
        row1_reasons.append(
            f"unknown target_in_crop flags: {audit['coverage']['overall']['unknown_count']}"
        )
    n_complete_summary = int(session_summary["n_complete_sessions"])
    n_total_sessions = int(session_summary["n_sessions"])
    if n_complete_summary < n_total_sessions:
        row1_reasons.append(
            f"incomplete sessions with zero valid pairs in >=1 band: "
            f"{n_total_sessions - n_complete_summary} of {n_total_sessions}"
        )

    if row1_reasons:
        return {
            "decision_row": 1,
            "action": "reconcile_first",
            "sub_action": None,
            "reasons": row1_reasons,
            "variance_model": variance_model,
            "session_summary": session_summary,
            "audit": audit,
            "variance": variance,
        }

    # Row 2: Prioritize framing if >=2 confirmed crop losses or >=20% loss in a qualifying band.
    row2_reasons: list[str] = []
    overall_false = int(audit["coverage"]["overall"]["false_count"])
    if overall_false >= 2:
        row2_reasons.append(f"confirmed crop loss in {overall_false} photos (>= 2)")
    for band in SIZE_BANDS:
        band_cov = audit["coverage"]["by_band"][band]
        band_t = int(band_cov["true_count"])
        band_l = int(band_cov["false_count"])
        band_known = band_t + band_l
        band_known_sessions = int(band_cov["sessions_with_known_flags"])
        # Use exact integer check 5 * L >= known for >= 20% to avoid float boundary drift.
        if band_known >= 4 and band_known_sessions >= 2 and 5 * band_l >= band_known:
            row2_reasons.append(
                f"band {band!r} confirmed crop loss {band_l}/{band_known} "
                f"(>= 20%) across {band_known_sessions} sessions"
            )

    if row2_reasons:
        return {
            "decision_row": 2,
            "action": "prioritize_framing",
            "sub_action": None,
            "reasons": row2_reasons,
            "variance_model": variance_model,
            "session_summary": session_summary,
            "audit": audit,
            "variance": variance,
        }

    # Row 3: Complete balanced layout if <2 complete sessions or any complete cell has <2 pairs.
    row3_reasons: list[str] = []
    n_complete_var = int(variance["n_complete_sessions"])
    if n_complete_var < 2:
        row3_reasons.append(f"fewer than 2 complete dev sessions: {n_complete_var}")
    deficient_cells: list[str] = []
    for sid, band_counts in variance["cell_counts"].items():
        if variance["session_scores"][sid] is not None:
            for band in SIZE_BANDS:
                count_sb = int(band_counts[band])
                if count_sb < 2:
                    deficient_cells.append(f"{sid}:{band} ({count_sb})")
    if deficient_cells:
        row3_reasons.append(
            f"complete session x band cells with <2 valid photos: {', '.join(deficient_cells)}"
        )

    if row3_reasons:
        return {
            "decision_row": 3,
            "action": "complete_balanced_layout",
            "sub_action": None,
            "reasons": row3_reasons,
            "variance_model": variance_model,
            "session_summary": session_summary,
            "audit": audit,
            "variance": variance,
        }

    # Row 4: Audit small-band baseline floor if >=2 sessions and pooled small band are >=75% zero.
    floor_sessions: list[str] = []
    for sid, bands_map in audit["floors"]["by_session"].items():
        small_fl = bands_map["small"]
        def_base = int(small_fl["defined_baseline_count"])
        zero_base = int(small_fl["baseline_zero_count"])
        # Exact integer check 4 * zero >= 3 * defined for >= 75%.
        if def_base > 0 and 4 * zero_base >= 3 * def_base:
            floor_sessions.append(sid)
    pooled_small = audit["floors"]["by_band"]["small"]
    pooled_def = int(pooled_small["defined_baseline_count"])
    pooled_zero = int(pooled_small["baseline_zero_count"])
    if len(floor_sessions) >= 2 and pooled_def > 0 and 4 * pooled_zero >= 3 * pooled_def:
        return {
            "decision_row": 4,
            "action": "audit_small_band_floor",
            "sub_action": None,
            "reasons": [
                f"small-band baseline floor >= 75% in {len(floor_sessions)} sessions "
                f"({', '.join(floor_sessions)}) and pooled ({pooled_zero}/{pooled_def})"
            ],
            "variance_model": variance_model,
            "session_summary": session_summary,
            "audit": audit,
            "variance": variance,
        }

    loo = variance["leave_one_out"]

    # Row 5: Prioritize a new independent session if B >= 0.50 stably across full and LOO tables.
    if loo["B_ge_050_stable"] is True:
        return {
            "decision_row": 5,
            "action": "prioritize_new_session",
            "sub_action": None,
            "reasons": [
                f"between-session share B={variance['B']:.4f} >= 0.50 stably across "
                f"all leave-one-session-out tables "
                f"(range [{loo['B_min']:.4f}, {loo['B_max']:.4f}])"
            ],
            "variance_model": variance_model,
            "session_summary": session_summary,
            "audit": audit,
            "variance": variance,
        }

    # Row 6: Add one small-band photo per session if B < 0.50 and V_small share >= 0.60 stably.
    if loo["B_lt_050_stable"] is True and loo["v_small_share_ge_060_stable"] is True:
        return {
            "decision_row": 6,
            "action": "add_small_band_photo_per_session",
            "sub_action": None,
            "reasons": [
                f"between-session share B={variance['B']:.4f} < 0.50 stably "
                f"(range [{loo['B_min']:.4f}, {loo['B_max']:.4f}]) and small-band "
                f"within-photo share={variance['v_small_share']:.4f} >= 0.60 stably "
                f"(range [{loo['v_small_share_min']:.4f}, {loo['v_small_share_max']:.4f}])"
            ],
            "variance_model": variance_model,
            "session_summary": session_summary,
            "audit": audit,
            "variance": variance,
        }

    # Row 7: Fallback for S == 2, undefined/unstable precision metrics, or non-triggering mix.
    row7_reasons: list[str] = []
    if n_complete_var < 3:
        row7_reasons.append(
            f"leave-one-session-out sensitivity is undefined at S={n_complete_var} (< 3)"
        )
    elif variance["B"] is None or loo["any_B_undefined"]:
        row7_reasons.append("between-session share B is undefined in full or leave-one-out tables")
    elif loo["B_lt_050_stable"] is True:
        if variance["v_small_share"] is None or loo["any_v_small_share_undefined"]:
            row7_reasons.append(
                "B < 0.50 stably, but small-band within-photo share is undefined in full or LOO tables"
            )
        else:
            row7_reasons.append(
                "B < 0.50 stably, but small-band within-photo share does not stably reach >= 0.60"
            )
    else:
        row7_reasons.append(
            "between-session share B classification is unstable across leave-one-session-out tables"
        )

    sub_action = (
        "continue_next_planned_session"
        if n_complete_var < 4
        else "stop_pilot_retain_representative_mix"
    )
    row7_reasons.append(
        f"S={n_complete_var} complete sessions -> {sub_action}"
    )

    return {
        "decision_row": 7,
        "action": "continue_planned_or_stop_pilot",
        "sub_action": sub_action,
        "reasons": row7_reasons,
        "variance_model": variance_model,
        "session_summary": session_summary,
        "audit": audit,
        "variance": variance,
    }


def _select_variant_entry(
    variants_map: Mapping[str, object],  # Mapping of variant names to metric/run payloads.
    *,
    variant: str | None,  # Optional user-requested variant key.
) -> object:
    """Select one variant payload from a multi-variant JSON mapping.

    Args:
        variants_map: mapping of variant names to per-variant dictionaries.
        variant: optional explicit variant key.

    Returns:
        The selected variant payload object.

    Raises:
        ValueError: ``variants_map`` is empty, ``variant`` is unknown, or multiple
            variants exist without ``variant`` specified.
    """
    available = sorted(str(key) for key in variants_map)
    if not available:
        raise ValueError("Input contains an empty variant mapping")
    if variant is not None:
        if variant not in variants_map:
            raise ValueError(
                f"Unknown --variant {variant!r}; available variants: {', '.join(available)}"
            )
        return variants_map[variant]
    # Auto-select when exactly one variant exists; otherwise require --variant.
    if len(available) == 1:
        return variants_map[available[0]]
    raise ValueError(
        f"Multiple variants present ({', '.join(available)}); specify --variant"
    )


def _extract_per_item_list(
    payload: object,  # Parsed JSON object from --input.
    *,
    variant: str | None = None,  # Optional variant selector for multi-variant inputs.
) -> list[Mapping[str, object]]:
    """Extract the ``per_item`` list from supported Mode 2 JSON input layouts.

    Supports five layouts:
    1. Raw JSON list ``[...]``
    2. Direct metrics object ``{"per_item": [...]}``
    3. Single-preset stdout/record ``{"metrics": {"per_item": [...]}}``
    4. Multi-variant stdout/record ``{"metrics": {<variant>: {"per_item": [...]}}}``
    5. Multi-run sidecar ``{"runs": {<variant>: {"metrics": {"per_item": [...]}}}}``

    Args:
        payload: parsed JSON value loaded from ``--input``.
        variant: optional variant key when ``payload`` contains multiple variants.

    Returns:
        Extracted list of per-item mappings.

    Raises:
        ValueError: ``payload`` does not match any supported layout or ``variant`` is
            invalid/ambiguous.
    """
    # Layout 1: raw JSON list of per-item dicts.
    if isinstance(payload, list):
        if variant is not None:
            raise ValueError("--variant cannot be used with a raw list input")
        return payload

    if not isinstance(payload, Mapping):
        raise ValueError(
            f"Unsupported JSON root type {type(payload).__name__}; expected list or object"
        )

    # Layout 2: direct metrics object containing "per_item".
    if "per_item" in payload:
        if variant is not None:
            raise ValueError("--variant cannot be used with a single-run per_item object")
        per_item = payload["per_item"]
        if not isinstance(per_item, list):
            raise ValueError("Field 'per_item' must be a JSON list")
        return per_item

    # Layouts 3 & 4: stdout JSON or immutable record with a mapping under "metrics".
    if isinstance(payload.get("metrics"), Mapping):
        metrics_obj = payload["metrics"]
        if "per_item" in metrics_obj:
            if variant is not None:
                raise ValueError("--variant cannot be used with a single-variant metrics record")
            per_item = metrics_obj["per_item"]
            if not isinstance(per_item, list):
                raise ValueError("Field 'metrics.per_item' must be a JSON list")
            return per_item
        selected = _select_variant_entry(metrics_obj, variant=variant)
        if not isinstance(selected, Mapping) or not isinstance(selected.get("per_item"), list):
            raise ValueError("Selected variant under 'metrics' must contain a 'per_item' list")
        return selected["per_item"]

    # Layout 5: multi-run sidecar with a mapping under "runs".
    if isinstance(payload.get("runs"), Mapping):
        selected_run = _select_variant_entry(payload["runs"], variant=variant)
        if not isinstance(selected_run, Mapping):
            raise ValueError("Selected entry under 'runs' must be a JSON object")
        if isinstance(selected_run.get("metrics"), Mapping) and isinstance(
            selected_run["metrics"].get("per_item"), list
        ):
            return selected_run["metrics"]["per_item"]
        if isinstance(selected_run.get("per_item"), list):
            return selected_run["per_item"]
        raise ValueError(
            "Selected entry under 'runs' must contain 'metrics.per_item' or 'per_item' list"
        )

    raise ValueError(
        "Unrecognized input JSON layout; expected raw list, {'per_item': ...}, "
        "{'metrics': ...}, or {'runs': ...}"
    )


def _load_roster_csv(
    roster_path: Path,  # Path to the UTF-8 (with optional BOM) planned roster CSV.
    *,
    split: str | None = None,  # Optional split filter ("dev" or "test").
) -> list[dict[str, str]]:
    """Load and optionally split-filter a planned pilot roster CSV file.

    Args:
        roster_path: filesystem path to the UTF-8 CSV roster.
        split: optional split value to filter rows by the ``split`` column.

    Returns:
        List of roster row dictionaries containing ``file``, ``session``, and ``size_band``.

    Raises:
        ValueError: required columns are missing, ``split`` filtering is requested
            without a ``split`` column, or a row is truncated.
        OSError: the CSV file cannot be opened or read.
    """
    rows: list[dict[str, str]] = []
    # Use utf-8-sig so Excel-exported UTF-8 CSVs with BOM parse cleanly.
    with roster_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fieldnames = reader.fieldnames or []
        missing = sorted(set(_ROSTER_REQUIRED_FIELDS).difference(fieldnames))
        if missing:
            raise ValueError(
                f"Roster CSV {roster_path} is missing required columns: {', '.join(missing)}"
            )
        if split is not None and "split" not in fieldnames:
            raise ValueError(
                f"Roster CSV {roster_path} has no 'split' column for --split {split!r}"
            )
        for row in reader:
            if None in row or any(val is None for val in row.values()):
                raise ValueError(
                    f"Malformed roster row (column count mismatch) at line {reader.line_num} in {roster_path}"
                )
            if split is not None:
                raw_split = row.get("split")
                if raw_split is None or raw_split.strip() != split:
                    continue
            if any(row.get(field) is None for field in _ROSTER_REQUIRED_FIELDS):
                raise ValueError(
                    f"Incomplete roster row at line {reader.line_num} in {roster_path}"
                )
            rows.append(
                {
                    "file": str(row["file"]).strip(),  # Stripped file identifier.
                    "session": str(row["session"]).strip(),  # Stripped session ID.
                    "size_band": str(row["size_band"]).strip(),  # Stripped text-size band.
                }
            )
    return rows


def main(argv: list[str] | None = None) -> int:
    """Run the dev-pilot stop/go auditor CLI and print strict ASCII JSON to stdout.

    Args:
        argv: optional argument list (excluding the script name). Uses ``sys.argv[1:]``
            when ``None``.

    Returns:
        Process exit status ``0`` on success. Calls ``parser.error(...)`` (raising
        ``SystemExit(2)``) on invalid flags, unreadable files, or malformed data.
    """
    parser = argparse.ArgumentParser(
        description="Audit Mode 2 dev pilot coverage, floors, variance components, and stop/go action."
    )
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Path to JSON input (stdout JSON, immutable record, multi-run sidecar, per_item object, or list).",
    )
    parser.add_argument(
        "--variant",
        type=str,
        default=None,
        help="Variant key to select when --input holds multiple variants under metrics or runs.",
    )
    parser.add_argument(
        "--roster",
        type=Path,
        default=None,
        help="Optional UTF-8 CSV planned roster with file, session, size_band (and optional split).",
    )
    parser.add_argument(
        "--split",
        choices=_SPLITS,
        default=None,
        help="Optional split filter applied to --roster rows (requires --roster and a split column).",
    )
    parser.add_argument(
        "--variance-model",
        choices=_VARIANCE_MODELS,
        default="heterogeneous",
        help="Residual variance pooling model (default: heterogeneous).",
    )

    arguments = sys.argv[1:] if argv is None else argv  # Capture CLI args explicitly.
    args = parser.parse_args(arguments)

    # Reject --split without --roster and forbid test split before doing any file I/O (A-002).
    if args.split == "test":
        parser.error("--split test is forbidden in dev_pilot.py (dev split only)")
    if args.split is not None and args.roster is None:
        parser.error("--split requires --roster")

    # Load and parse the input JSON file.
    try:
        raw_text = args.input.read_text(encoding="utf-8")
        payload = json.loads(raw_text)
        if isinstance(payload, Mapping) and isinstance(payload.get("dataset"), Mapping):
            ds_split = payload["dataset"].get("split")
            if ds_split is not None and ds_split != "dev":
                raise ValueError(
                    f"dev_pilot.py accepts dev-split records only; got dataset.split={ds_split!r}"
                )
        per_item = _extract_per_item_list(payload, variant=args.variant)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        parser.error(f"Failed to load --input {args.input}: {exc}")

    # Load and optionally filter the planned roster CSV when provided.
    roster_rows: list[dict[str, str]] | None = None
    if args.roster is not None:
        try:
            roster_rows = _load_roster_csv(args.roster, split=args.split)
        except (OSError, UnicodeDecodeError, csv.Error, ValueError) as exc:
            parser.error(f"Failed to load --roster {args.roster}: {exc}")

    # Evaluate the pilot dataset and surface validation errors cleanly via parser.error.
    try:
        result = evaluate_dev_pilot(
            per_item,
            roster=roster_rows,
            variance_model=args.variance_model,
        )
    except (ValueError, TypeError) as exc:
        parser.error(str(exc))

    # Print strict ASCII JSON with NaN/Inf forbidden and write zero files.
    print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
    return 0


# Standard CLI entrypoint guard so importing the module executes nothing.
if __name__ == "__main__":
    raise SystemExit(main())

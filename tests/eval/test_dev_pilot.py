"""Check the Round 7 dev pilot against the frozen public evaluation contract."""

from copy import deepcopy  # Keep independent copies for input-mutation checks.
import json  # Write fixture payloads and decode the CLI's stdout.

import pytest  # Parametrize contract cases and compare floating-point results.

from eval import dev_pilot  # Exercise the four frozen public exports.
from eval.eval_mode2_ocr import summarize_by_session  # Reference for retained-only aggregation.

# Keep the three equal-weight bands explicit in every synthetic study layout.
_BANDS = ("small", "medium", "large")
# These two signed differences give each balanced cell nonzero residual variance.
_DEFAULT_OFFSETS = (-0.0625, 0.0625)


def _rows(centers, *, offsets_by_band=None):
    """Build deidentified session-band cells from CER difference centers and offsets."""
    # Each synthetic filename identifies a distinct capture within its cell.
    return [
        {
            "file": f"s{session_index:02d}_{band}_{index}.png",
            "session": f"s{session_index:02d}",
            "size_band": band,
            "paired_diff": center + offset,
            "target_in_crop": True,
        }
        for session_index, center in enumerate(centers, start=1)
        for band in _BANDS
        for index, offset in enumerate(
            _DEFAULT_OFFSETS if offsets_by_band is None else offsets_by_band[band]
        )
    ]


def _assert_decision(result, row, action, sub_action=None):
    """Check first-match selection and the required human-readable rationale."""
    assert result["decision_row"] == row
    assert result["action"] == action
    assert result["sub_action"] == sub_action
    # Rationale wording is open, while its presence and ASCII encoding are contractual.
    reasons = result["reasons"]
    assert isinstance(reasons, list) and reasons
    assert all(isinstance(reason, str) and reason.strip() and reason.isascii() for reason in reasons)


def _reject_nonfinite(token):
    """Reject NaN and infinities that Python's JSON decoder accepts by default."""
    pytest.fail(f"Non-JSON numeric token in stdout: {token}")


def test_public_exports():
    """Expose exactly the three public pilot operations and the CLI entry point."""
    assert list(dev_pilot.__all__) == [
        "audit_pilot_coverage_and_floors",
        "compute_variance_components",
        "evaluate_dev_pilot",
        "main",
    ]


def test_t7_balanced_example_and_deletion_bounds():
    """Reproduce the T-7 three-session example and its unstable allocation."""
    # With two observations per cell, offsets of +/-0.1 give sample variance 0.02.
    items = _rows(
        (-0.1, 0.0, 0.1),
        offsets_by_band=dict.fromkeys(_BANDS, (-0.1, 0.1)),
    )
    before = deepcopy(items)  # All three pilot operations leave caller rows intact.
    result = dev_pilot.evaluate_dev_pilot(items)
    variance = result["variance"]
    assert variance["n_complete_sessions"] == 3
    assert variance["session_scores"] == pytest.approx({"s01": -0.1, "s02": 0.0, "s03": 0.1})
    assert variance["s2_X"] == pytest.approx(0.01)
    assert variance["sd_X"] == pytest.approx(0.1)
    assert variance["x_range"] == pytest.approx([-0.1, 0.1])
    assert variance["sigma2_by_band"] == pytest.approx(dict.fromkeys(_BANDS, 0.02))
    assert variance["mean_v"] == pytest.approx(0.02 / 6)
    assert variance["tau2_raw"] == pytest.approx(1 / 150)
    assert variance["tau2"] == pytest.approx(1 / 150)
    assert variance["icc"] == pytest.approx(1 / 4)
    assert variance["B"] == pytest.approx(2 / 3)

    # Dropping the center leaves a wider gap than dropping either endpoint.
    loo = variance["leave_one_out"]
    assert loo["defined"] is True
    assert loo["any_B_undefined"] is False
    assert set(loo["by_dropped_session"]) == {"s01", "s02", "s03"}
    assert loo["by_dropped_session"]["s02"]["s2_X"] == pytest.approx(0.02)
    assert loo["by_dropped_session"]["s01"]["s2_X"] == pytest.approx(0.005)
    assert loo["by_dropped_session"]["s03"]["s2_X"] == pytest.approx(0.005)
    assert loo["icc_min"] == pytest.approx(1 / 13)
    assert loo["icc_max"] == pytest.approx(5 / 11)
    assert loo["B_min"] == pytest.approx(1 / 3)
    assert loo["B_max"] == pytest.approx(5 / 6)
    assert loo["B_ge_050_stable"] is False
    assert loo["B_lt_050_stable"] is False
    _assert_decision(result, 7, "continue_planned_or_stop_pilot", "continue_next_planned_session")
    assert items == before


@pytest.mark.parametrize("model", ["heterogeneous", "common"])
def test_uneven_band_variance_and_degrees_of_freedom(model):
    """Distinguish pooled residual variance from an equal-band mean of variances."""
    # Give small print three observations per cell and larger residuals than the other bands.
    items = _rows(
        (0.25, 0.75),
        offsets_by_band={
            "small": (-0.25, 0.0, 0.25),
            "medium": (-0.125, 0.125),
            "large": (-0.0625, 0.0625),
        },
    )
    # Reverse input order to test sorted session presentation as well as the numeric estimates.
    variance = dev_pilot.compute_variance_components(items[::-1], variance_model=model)
    assert variance["variance_model"] == model
    assert list(variance["cell_counts"]) == ["s01", "s02"]
    counts = dict(zip(_BANDS, (3, 2, 2)))
    assert variance["cell_counts"] == dict.fromkeys(("s01", "s02"), counts)
    assert variance["cell_means"]["s01"] == pytest.approx(dict.fromkeys(_BANDS, 0.25))
    assert variance["df_by_band"] == dict(zip(_BANDS, (4, 2, 2)))
    assert variance["sse_by_band"] == pytest.approx(dict(zip(_BANDS, (1 / 4, 1 / 16, 1 / 64))))
    band_variances = dict(zip(_BANDS, (1 / 16, 1 / 32, 1 / 128)))
    assert variance["sigma2_by_band"] == pytest.approx(band_variances)
    assert variance["sigma2_common"] == pytest.approx(21 / 512)
    assert variance["sigma2_equal_band_avg"] == pytest.approx(13 / 384)

    # Both models use each band's actual cell count in the session noise term.
    effective_variance = 21 / 512 if model == "common" else 13 / 384
    effective_by_band = dict.fromkeys(_BANDS, 21 / 512) if model == "common" else band_variances
    band_terms = {band: effective_by_band[band] / counts[band] for band in _BANDS}
    expected_mean_v = sum(band_terms.values()) / 9
    expected_tau2 = 1 / 8 - expected_mean_v  # Two session scores separated by 0.5.
    assert variance["sigma2_effective"] == pytest.approx(effective_variance)
    assert variance["v_by_band"] == pytest.approx(band_terms)
    assert variance["mean_v"] == pytest.approx(expected_mean_v)
    assert variance["v_small_share"] == pytest.approx(band_terms["small"] / sum(band_terms.values()))
    assert variance["icc"] == pytest.approx(expected_tau2 / (expected_tau2 + effective_variance))
    assert variance["icc_by_band"] == pytest.approx(
        {band: expected_tau2 / (expected_tau2 + effective_by_band[band]) for band in _BANDS}
    )


def test_variance_clamps_negative_between_session_estimate():
    """Keep the signed estimate but truncate the usable variance at zero."""
    # Equal cell centers yield s2_X = 0 despite nonzero within-cell noise.
    variance = dev_pilot.compute_variance_components(_rows((0.25, 0.25)))
    assert variance["s2_X"] == 0.0
    assert variance["mean_v"] == pytest.approx(1 / 768)
    assert variance["tau2_raw"] == pytest.approx(-1 / 768)
    assert variance["tau2"] == variance["B"] == variance["icc"] == 0.0


def test_single_complete_session_keeps_incomplete_cells_and_undefined_ratios():
    """Keep the incomplete session visible without using it as a session score."""
    # One session has replication in all bands. The other contains only an undefined small row.
    items = _rows((0.25,)) + [{"session": "incomplete", "size_band": "small", "paired_diff": None}]
    variance = dev_pilot.compute_variance_components(items)
    assert variance["n_complete_sessions"] == 1
    assert variance["cell_counts"]["incomplete"] == dict.fromkeys(_BANDS, 0)
    assert variance["cell_means"]["incomplete"] == dict.fromkeys(_BANDS)
    assert variance["session_scores"] == {"incomplete": None, "s01": 0.25}
    assert variance["x_range"] == [0.25, 0.25]
    assert variance["mean_v"] == pytest.approx(1 / 768)
    # One score identifies its range and noise but leaves the between-session sample variance undefined.
    for field in ("s2_X", "sd_X", "tau2_raw", "tau2", "B", "icc"):
        assert variance[field] is None, field
    loo = variance["leave_one_out"]
    assert loo["defined"] is False and loo["by_dropped_session"] == {}
    assert loo["any_B_undefined"] is True and loo["any_v_small_share_undefined"] is True


@pytest.mark.parametrize("model", ["heterogeneous", "common"])
def test_zero_residual_dof_keeps_variance_undefined(model):
    """Keep the distinct session scores even when every cell has just one observation."""
    items = _rows((0.25, 0.75), offsets_by_band=dict.fromkeys(_BANDS, (0.0,)))
    variance = dev_pilot.compute_variance_components(items, variance_model=model)
    assert variance["n_complete_sessions"] == 2
    assert variance["s2_X"] == pytest.approx(1 / 8)
    assert variance["df_by_band"] == variance["sse_by_band"] == dict.fromkeys(_BANDS, 0)
    assert variance["sigma2_by_band"] == variance["v_by_band"] == dict.fromkeys(_BANDS)
    for field in ("sigma2_common", "sigma2_effective", "mean_v", "tau2_raw", "B", "icc"):
        assert variance[field] is None, field


def test_defined_zero_variances_leave_zero_over_zero_undefined():
    """Retain estimated zeros without assigning a ratio to zero denominators."""
    items = _rows((0.25, 0.25, 0.25), offsets_by_band=dict.fromkeys(_BANDS, (0.0, 0.0)))
    variance = dev_pilot.compute_variance_components(items)
    assert variance["s2_X"] == variance["mean_v"] == variance["tau2_raw"] == variance["tau2"] == 0.0
    assert variance["sigma2_by_band"] == dict.fromkeys(_BANDS, 0.0)
    assert variance["icc_by_band"] == dict.fromkeys(_BANDS)
    assert variance["v_small_share"] is variance["B"] is variance["icc"] is None
    # Deletions run for three sessions, even when all their ratios are undefined.
    loo = variance["leave_one_out"]
    assert loo["defined"] is True
    assert len(loo["by_dropped_session"]) == 3
    assert loo["any_B_undefined"] is True and loo["any_v_small_share_undefined"] is True
    assert loo["B_min"] is loo["B_max"] is loo["icc_min"] is loo["icc_max"] is None
    assert loo["B_ge_050_stable"] is loo["B_lt_050_stable"] is loo["v_small_share_ge_060_stable"] is False


def test_roster_coverage_missingness_floors_and_retained_sessions():
    """Count an absent plan row in bounds and keep observed-only missingness separate."""
    # These observed rows contain one win, one loss, two undefined pairs, and one tie.
    items = [
        {
            "file": file,
            "session": session,
            "size_band": band,
            "cer_original_sim": baseline,
            "cer_enhanced_sim": enhanced,
            "target_in_crop": retained,
            "null_reason": reason,
        }
        for file, session, band, baseline, enhanced, retained, reason in (
            ("a.png", "s01", "small", 0.5, 0.0, " YeS ", None),
            ("b.png", "s01", "small", 0.0, 0.25, "0", None),
            ("c.png", "s02", "small", 0.0, None, True, "empty_normalized_reference"),
            ("d.png", "s02", "medium", None, None, "", None),
            ("e.png", "s02", "small", 0.0, 0.0, True, None),
        )
    ]
    # Plan one more capture in a session absent from the observed metrics entirely.
    roster = [{key: item[key] for key in ("file", "session", "size_band")} for item in items]
    roster.append({"file": "f.png", "session": "s03", "size_band": "small"})
    before_items, before_roster = deepcopy(items), deepcopy(roster)
    result = dev_pilot.audit_pilot_coverage_and_floors(items, roster=roster)
    assert result["n_planned"] == 6 and result["n_observed"] == 5
    assert result["absent_files"] == ["f.png"]
    assert result["unexpected_files"] == result["mismatched_metadata_files"] == []

    # Covered, lost and unknown counts include the absent photo only in the unknown bucket.
    coverage = result["coverage"]
    overall = coverage["overall"]
    assert (overall["n_planned"], overall["true_count"], overall["false_count"], overall["unknown_count"]) == (
        6, 3, 1, 2,
    )
    assert overall["sessions_with_known_flags"] == 2
    assert overall["known_loss_rate"] == pytest.approx(1 / 4)
    assert overall["loss_bound_low"] == pytest.approx(1 / 6)
    assert overall["loss_bound_high"] == pytest.approx(3 / 6)
    assert coverage["by_band"]["small"]["n_planned"] == 5
    assert coverage["by_band"]["small"]["sessions_with_known_flags"] == 2
    absent = coverage["by_session"]["s03"]["small"]
    assert absent["n_planned"] == absent["unknown_count"] == 1
    assert absent["known_loss_rate"] is None
    assert absent["loss_bound_low"] == 0.0 and absent["loss_bound_high"] == 1.0

    # Only observed null pairs enter the reason and flag breakdowns.
    missing = result["missingness"]
    assert missing["absent_count"] == 1 and missing["undefined_pair_count"] == 2
    assert missing["undefined_by_reason"] == {"empty_normalized_reference": 1, "unspecified": 1}
    assert missing["valid_by_coverage"] == {"true": 2, "false": 1, "unknown": 0}
    assert missing["undefined_by_coverage"] == {"true": 1, "false": 0, "unknown": 1}
    assert missing["win_bound_low"] == pytest.approx(1 / 6)
    assert missing["win_bound_high"] == pytest.approx(4 / 6)
    retained_items = [dict(items[index], paired_diff=diff) for index, diff in ((0, 0.5), (2, None), (4, 0.0))]
    assert missing["t_only_session_summary"] == summarize_by_session(retained_items)

    # Each arm uses its own defined-CER denominator when estimating the floor.
    floors = result["floors"]
    small = floors["by_band"]["small"]
    assert small["defined_baseline_count"] == 4 and small["baseline_zero_count"] == 3
    assert small["baseline_floor_rate"] == pytest.approx(3 / 4)
    assert small["max_improvable_share"] == pytest.approx(1 / 4)
    assert small["defined_enhanced_count"] == 3 and small["enhanced_zero_count"] == 2
    assert small["enhanced_zero_rate"] == pytest.approx(2 / 3)
    assert small["floor_to_worse_count"] == 1
    empty = floors["by_session"]["s03"]["small"]
    assert empty["defined_baseline_count"] == empty["defined_enhanced_count"] == 0
    assert empty["baseline_floor_rate"] is empty["max_improvable_share"] is empty["enhanced_zero_rate"] is None
    assert items == before_items and roster == before_roster


def test_roster_mismatch_categories_are_sorted_and_trigger_row_one():
    """Separate missing files, extra files, and matches with inconsistent metadata."""
    items = [
        {"file": file, "session": "s01", "size_band": "small", "target_in_crop": False, "paired_diff": 0.0}
        for file in ("z_extra", "y_match", "b_match", "a_extra")
    ]
    roster = [
        {"file": "z_absent", "session": "s01", "size_band": "large"},
        {"file": "y_match", "session": "s02", "size_band": "small"},
        {"file": "b_match", "session": "s01", "size_band": "medium"},
        {"file": "a_absent", "session": "s01", "size_band": "large"},
    ]
    result = dev_pilot.evaluate_dev_pilot(items, roster=roster)
    assert result["audit"]["absent_files"] == ["a_absent", "z_absent"]
    assert result["audit"]["unexpected_files"] == ["a_extra", "z_extra"]
    assert result["audit"]["mismatched_metadata_files"] == ["b_match", "y_match"]
    _assert_decision(result, 1, "reconcile_first")


def test_explicit_pair_overrides_arm_difference():
    """Respect explicit numeric and null differences when both CERs are available."""
    # All identical arm values would yield a positive 0.5 without an explicit override.
    base = {"session": "s01", "size_band": "small", "cer_original_sim": 0.75, "cer_enhanced_sim": 0.25}
    items = [base, dict(base, paired_diff=None), dict(base, paired_diff=-0.25)]
    variance = dev_pilot.compute_variance_components(items)
    assert variance["cell_counts"]["s01"]["small"] == 2
    assert variance["cell_means"]["s01"]["small"] == pytest.approx(0.125)
    assert dev_pilot.audit_pilot_coverage_and_floors(items)["missingness"]["undefined_pair_count"] == 1


@pytest.mark.parametrize("items", [None, "row", b"row", bytearray(b"row"), {}, [None]], ids=[
    "none", "str", "bytes", "bytearray", "mapping", "invalid-element",
])
def test_items_must_be_a_sequence_of_mappings(items):
    """Validate outer and inner containers on both public analysis paths."""
    for operation in (dev_pilot.audit_pilot_coverage_and_floors, dev_pilot.compute_variance_components):
        with pytest.raises(ValueError):
            operation(items)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("session", " "), ("session", 1), ("size_band", "tiny"), ("file", " "), ("file", 7),
        ("cer_original_sim", True), ("cer_enhanced_sim", float("inf")), ("paired_diff", float("nan")),
        ("paired_diff", "0.25"), ("target_in_crop", 1), ("target_in_crop", "maybe"), ("null_reason", 0),
    ],
)
def test_invalid_item_fields_raise_value_error(field, value):
    """Reject malformed identifiers, coverage flags, reasons, and numeric fields."""
    row = dict(_rows((0.25,))[0], **{field: value})
    for operation in (dev_pilot.audit_pilot_coverage_and_floors, dev_pilot.compute_variance_components):
        with pytest.raises(ValueError):
            operation([row])


def test_duplicate_item_files_and_missing_roster_join_keys_are_invalid():
    """Require unique observed files and a usable join key when a roster is present."""
    row = _rows((0.25,))[0]
    with pytest.raises(ValueError):
        dev_pilot.compute_variance_components([row, row])
    with pytest.raises(ValueError):
        dev_pilot.audit_pilot_coverage_and_floors([row, row])
    with pytest.raises(ValueError):
        dev_pilot.audit_pilot_coverage_and_floors([dict(row, file=None)], roster=[row])


@pytest.mark.parametrize(
    "roster",
    [
        "invalid", [{}], [{"file": "ok", "session": " ", "size_band": "small"}],
        [{"file": "ok", "session": "s01", "size_band": "tiny"}],
        [dict.fromkeys(("file", "session", "size_band"), "")],
        [{"file": "duplicate", "session": "s01", "size_band": "small"}] * 2,
    ],
)
def test_invalid_rosters_are_rejected(roster):
    """Validate roster shape, keys, metadata, and uniqueness."""
    with pytest.raises(ValueError):
        dev_pilot.audit_pilot_coverage_and_floors([], roster=roster)


def test_unknown_variance_model_is_invalid():
    """Reject variance model names outside the two declared options."""
    with pytest.raises(ValueError):
        dev_pilot.compute_variance_components([], variance_model="pooled")


@pytest.mark.parametrize("defect", ["unknown", "undefined", "empty-band"])
def test_decision_row_one_precedes_framing_for_unreconciled_items(defect):
    """Require reconciliation before acting on two known framing failures."""
    items = _rows((0.25, 0.5))
    items[0]["target_in_crop"] = items[1]["target_in_crop"] = False
    if defect == "unknown":
        items[2]["target_in_crop"] = None
    elif defect == "undefined":
        items[2]["paired_diff"] = None
    else:
        # Remove both valid large-band rows from the first session.
        del items[4:6]
    _assert_decision(dev_pilot.evaluate_dev_pilot(items), 1, "reconcile_first")


def test_decision_row_two_detects_two_losses_before_replication():
    """Apply the overall loss-count rule even when replication is still deficient."""
    items = _rows((0.25,), offsets_by_band=dict.fromkeys(_BANDS, (0.0,)))
    items[0]["target_in_crop"] = items[1]["target_in_crop"] = False
    _assert_decision(dev_pilot.evaluate_dev_pilot(items), 2, "prioritize_framing")


@pytest.mark.parametrize(
    ("small_per_session", "expected_row"),
    [((2, 2), 2), ((2, 3), 2), ((3, 3), 7), ((2, 1), 3), ((4,), 3)],
    ids=["above-20-percent", "exactly-20-percent", "below-20-percent", "fewer-than-four", "one-session"],
)
def test_decision_row_two_requires_band_rate_and_sample_support(small_per_session, expected_row):
    """Isolate the band trigger with exactly one known loss in the entire pilot."""
    # Start with two complete cells per band and adjust only small-band replication.
    items = _rows((0.25,) * len(small_per_session))
    for index, desired_count in enumerate(small_per_session, start=1):
        session = f"s{index:02d}"
        small = [item for item in items if item["size_band"] == "small" and item["session"] == session]
        if desired_count < len(small):
            items.remove(small[-1])
        for extra in range(len(small), desired_count):
            items.append(dict(small[0], file=f"{session}_small_{extra}.png"))
    items[0]["target_in_crop"] = False  # The first small cell supplies the only loss.
    result = dev_pilot.evaluate_dev_pilot(items)
    coverage = result["audit"]["coverage"]["by_band"]["small"]
    assert coverage["known_loss_rate"] == pytest.approx(1 / sum(small_per_session))
    assert coverage["sessions_with_known_flags"] == len(small_per_session)
    actions = {
        2: ("prioritize_framing", None),
        3: ("complete_balanced_layout", None),
        7: ("continue_planned_or_stop_pilot", "continue_next_planned_session"),
    }
    _assert_decision(result, expected_row, *actions[expected_row])


def test_decision_row_three_single_observation_is_a_complete_cell():
    """Send inadequate replication to row 3 even with two complete sessions."""
    items = _rows((0.25, 0.5))
    del items[1]  # Leave one defined small-band item in the first session.
    result = dev_pilot.evaluate_dev_pilot(items)
    assert result["variance"]["n_complete_sessions"] == 2
    assert result["variance"]["cell_counts"]["s01"]["small"] == 1
    _assert_decision(result, 3, "complete_balanced_layout")


@pytest.mark.parametrize(
    ("zero_counts", "expected_row"),
    [((3, 3, 3), 4), ((4, 4, 0), 5), ((8, 2, 2), 5)],
    ids=["exact-floor-cutoff", "pooled-floor-fails", "only-one-session-meets-cutoff"],
)
def test_decision_row_four_requires_session_and_pooled_floors(zero_counts, expected_row):
    """Detect a replicated 75% small-print floor before applying row 5."""
    # Strongly separated scores and small residuals make the row-5 trigger stable.
    items = _rows(
        (-0.75, -0.5, -0.25),
        offsets_by_band={
            "small": (-0.03125, -0.03125, 0.03125, 0.03125),
            "medium": _DEFAULT_OFFSETS,
            "large": _DEFAULT_OFFSETS,
        },
    )
    for index, zero_count in enumerate(zero_counts, start=1):
        small = [item for item in items if item["session"] == f"s{index:02d}" and item["size_band"] == "small"]
        # Extra photos in the first session can meet the pooled floor with only one session above threshold.
        if zero_count == 8:
            extra = [dict(item, file=f"extra_{item['file']}") for item in small]
            items.extend(extra)
            small.extend(extra)
        for position, item in enumerate(small):
            baseline = 0.0 if position < zero_count else 0.25
            item["cer_original_sim"] = baseline
            item["cer_enhanced_sim"] = baseline - item["paired_diff"]
    result = dev_pilot.evaluate_dev_pilot(items)
    assert result["variance"]["leave_one_out"]["B_ge_050_stable"] is True
    action = "audit_small_band_floor" if expected_row == 4 else "prioritize_new_session"
    _assert_decision(result, expected_row, action)


def test_decision_row_five_requires_stable_between_session_variation():
    """Favor a new session when the full pilot and every deletion have B >= 0.50."""
    result = dev_pilot.evaluate_dev_pilot(_rows((0.125, 0.375, 0.625)))
    variance = result["variance"]
    assert variance["B"] >= 0.50
    assert variance["leave_one_out"]["B_min"] >= 0.50
    assert variance["leave_one_out"]["B_ge_050_stable"] is True
    _assert_decision(result, 5, "prioritize_new_session")


def test_decision_row_six_requires_stable_small_band_noise_share():
    """Favor one more small-print photo per session only when both conditions hold."""
    items = _rows(
        (0.375, 0.375, 0.375),
        offsets_by_band={
            "small": (-0.125, 0.125),
            "medium": (-0.03125, 0.03125),
            "large": (-0.03125, 0.03125),
        },
    )
    unequal = dev_pilot.evaluate_dev_pilot(items)
    variance = unequal["variance"]
    assert variance["B"] == 0.0
    assert variance["v_small_share"] == pytest.approx(8 / 9)
    assert variance["leave_one_out"]["B_lt_050_stable"] is True
    assert variance["leave_one_out"]["v_small_share_min"] == pytest.approx(8 / 9)
    assert variance["leave_one_out"]["v_small_share_ge_060_stable"] is True
    _assert_decision(unequal, 6, "add_small_band_photo_per_session")

    # Pooling residuals under the common model assigns equal noise shares in this balanced layout.
    pooled = dev_pilot.evaluate_dev_pilot(items, variance_model="common")
    assert pooled["variance"]["v_small_share"] == pytest.approx(1 / 3)
    assert pooled["variance"]["leave_one_out"]["B_lt_050_stable"] is True
    _assert_decision(pooled, 7, "continue_planned_or_stop_pilot", "continue_next_planned_session")


@pytest.mark.parametrize(
    ("centers", "sub_action"),
    [
        ((0.125, 0.625), "continue_next_planned_session"),
        ((0.125, 0.125, 0.125, 0.625), "stop_pilot_retain_representative_mix"),
    ],
    ids=["two-sessions-without-deletions", "four-sessions-with-unstable-B"],
)
def test_decision_row_seven_uses_next_session_only_before_four(centers, sub_action):
    """Cap the pilot at four sessions even when B does not support reallocation."""
    result = dev_pilot.evaluate_dev_pilot(_rows(centers))
    variance = result["variance"]
    # The full estimate is high in both fixtures. Deletion support is missing or mixed.
    assert variance["B"] >= 0.50
    assert variance["leave_one_out"]["defined"] is (len(centers) == 4)
    assert variance["leave_one_out"]["B_ge_050_stable"] is False
    _assert_decision(result, 7, "continue_planned_or_stop_pilot", sub_action)


@pytest.mark.parametrize("layout", ["metrics", "metrics-variant", "runs-variant", "per-item", "list"])
def test_cli_reads_all_supported_input_layouts(tmp_path, monkeypatch, capsys, layout):
    """Accept the five public JSON envelopes and print only strict ASCII JSON."""
    items = _rows((0.25,))
    # Include a non-ASCII session label so JSON must escape it on stdout.
    items[0]["session"] = "s\u53f0"
    per_item = {"per_item": items}
    payloads = {
        "metrics": {"metrics": per_item},
        "metrics-variant": {"metrics": {"amd": per_item}},
        "runs-variant": {"runs": {"amd": {"metrics": per_item}}},
        "per-item": per_item,
        "list": items,
    }
    source = tmp_path / "ocr.json"
    before = json.dumps(payloads[layout], ensure_ascii=False).encode("utf-8")
    source.write_bytes(before)
    monkeypatch.chdir(tmp_path)
    assert dev_pilot.main(["--input", str(source)]) == 0
    printed = capsys.readouterr()
    assert printed.err == "" and printed.out.isascii()
    assert json.loads(printed.out, parse_constant=_reject_nonfinite) == dev_pilot.evaluate_dev_pilot(items)
    assert list(tmp_path.iterdir()) == [source] and source.read_bytes() == before


@pytest.mark.parametrize("layout", ["metrics", "runs"])
def test_cli_variant_selection_and_roster_split(tmp_path, monkeypatch, capsys, layout):
    """Choose a labeled variant, use a requested split, and preserve all inputs."""
    rows = _rows((0.25,))
    # The other variant supplies no metrics, so choosing it changes the observed count.
    variants = {"other": {"per_item": []}, "amd": {"per_item": rows}}
    payload = {"metrics": variants} if layout == "metrics" else {
        "runs": {name: {"metrics": metrics} for name, metrics in variants.items()}
    }
    source = tmp_path / "ocr.json"
    source.write_text(json.dumps(payload), encoding="utf-8")
    roster = tmp_path / "roster.csv"
    lines = [f"{row['file']},{row['session']},{row['size_band']},dev" for row in rows]
    roster.write_text(
        "\n".join(["file,session,size_band,split", *lines, "held.png,s99,small,test", ""]),
        encoding="utf-8",
    )
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    monkeypatch.chdir(tmp_path)
    assert dev_pilot.main([
        "--input", str(source), "--variant", "amd",
        "--roster", str(roster), "--split", "dev", "--variance-model", "common",
    ]) == 0
    printed = capsys.readouterr()
    assert printed.err == "" and printed.out.isascii()
    result = json.loads(printed.out, parse_constant=_reject_nonfinite)
    assert result["variance_model"] == result["variance"]["variance_model"] == "common"
    assert result["audit"]["n_planned"] == result["audit"]["n_observed"] == len(rows)
    assert result["audit"]["absent_files"] == result["audit"]["unexpected_files"] == []
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


@pytest.mark.parametrize(
    ("source_text", "roster_text", "flags"),
    [
        (None, None, ()),
        ("{", None, ()),
        ('{"per_item": 3}', None, ()),
        ("[{}]", None, ()),
        ("[]", None, ("--variance-model", "pooled")),
        ("[]", None, ("--split", "dev")),
        ("[]", None, ("--split", "train")),
        ("[]", None, ("--unknown",)),
        ("[]", None, ("--roster", "missing.csv")),
        ("[]", "file,session,size_band\n", ("--split", "dev")),
        ("[]", "file,session\n", ()),
        ("[]", "file,session,size_band\nbad.png,s01,tiny\n", ()),
        ('{"metrics":{"a":{"per_item":[]},"b":{"per_item":[]}}}', None, ()),
        ('{"runs":{"a":{"metrics":{"per_item":[]}},"b":{"metrics":{"per_item":[]}}}}', None, ()),
        ('{"metrics":{"a":{"per_item":[]}}}', None, ("--variant", "missing")),
    ],
)
def test_cli_reports_nonzero_status_for_bad_inputs(tmp_path, monkeypatch, capsys, source_text, roster_text, flags):
    """Reject invalid flags, unreadable inputs, and unresolved variant selections."""
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "ocr.json"
    if source_text is not None:
        source.write_text(source_text, encoding="utf-8")
    args = ["--input", str(source), *flags]
    if roster_text is not None:
        roster = tmp_path / "roster.csv"
        roster.write_text(roster_text, encoding="utf-8")
        args.extend(("--roster", str(roster)))
    with pytest.raises(SystemExit) as error:
        dev_pilot.main(args)
    assert error.value.code != 0
    assert capsys.readouterr().out == ""


def test_cli_refuses_test_split_record_and_surplus_roster_cells(tmp_path, capsys):
    """Refuse test-split OCR records, --split test, and surplus-column CSV rosters (A-001/A-002)."""
    items = _rows((0.25,))
    test_record = tmp_path / "test_record.json"
    test_record.write_text(
        json.dumps({"dataset": {"split": "test"}, "metrics": {"per_item": items}}),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as err_rec:
        dev_pilot.main(["--input", str(test_record)])
    assert err_rec.value.code != 0
    assert capsys.readouterr().out == ""

    dev_record = tmp_path / "dev_record.json"
    dev_record.write_text(
        json.dumps({"dataset": {"split": "dev"}, "metrics": {"per_item": items}}),
        encoding="utf-8",
    )
    surplus_roster = tmp_path / "surplus_roster.csv"
    surplus_roster.write_text(
        "file,session,size_band,split\na.png,s01,small,dev,extra_cell\n",
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as err_csv:
        dev_pilot.main(["--input", str(dev_record), "--roster", str(surplus_roster)])
    assert err_csv.value.code != 0

    with pytest.raises(SystemExit) as err_split:
        dev_pilot.main(["--input", str(dev_record), "--roster", str(surplus_roster), "--split", "test"])
    assert err_split.value.code != 0

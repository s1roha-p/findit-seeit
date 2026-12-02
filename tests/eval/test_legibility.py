"""Check the frozen legibility chart, counterbalancing, and score contracts."""

import hashlib  # Independently hash the exact PNG bytes written by generate.
import json  # Create synthetic reader-score inputs and parse CLI output.
from pathlib import Path  # Compare the CLI's reported path to the written record.

import cv2  # Check that CLI artifacts decode as images.
import numpy as np  # Check the render array contract and reproducibility.
import pytest  # Isolate generated files and exercise boundary values.

from eval import legibility, records  # Public legibility and immutable record APIs.

# Synthetic ASCII lines keep direct render tests independent of installed CJK fonts.
LINES = ("Sample line A", "Sample line B")
FONT_SIZES = (24, 16)  # Non-increasing point sizes with one size per line.


def _entry(sim, enhanced, *, reader="R01", condition="cataract", order="sim_first"):
    """Build one pseudonymous, synthetic score row with point values or None."""
    return {
        "reader_id": reader,  # Coded ID unconnected to any person (A-006).
        "condition": condition,  # Simulated vision condition for the paired charts.
        "order": order,  # Reader's assigned presentation order.
        "smallest_sim_pt": sim,  # Smallest readable point size on the simulated chart.
        "smallest_enhanced_pt": enhanced,  # Smallest readable point size after enhancement.
    }


def test_default_forms_are_distinct_and_have_one_line_per_font_size():
    """Both forms have six unique lines, with no line shared across forms."""
    # Check the frozen export contract including privacy constants (A-006).
    assert set(legibility.__all__) == {
        "ALLOWED_DISPLAY_SETUP_KEYS", "DEFAULT_FONT_SIZES", "DEFAULT_FORM_A_LINES", "DEFAULT_FORM_B_LINES",
        "READER_ID_PATTERN", "VALID_MISSING_REASONS", "make_reader_schedule", "main",
        "render_legibility_chart", "summarize_legibility_scores", "audit_legibility_scores",
    }
    assert legibility.DEFAULT_FONT_SIZES == (28, 24, 20, 16, 13, 10)
    form_a = legibility.DEFAULT_FORM_A_LINES  # Raw simulation chart source lines.
    form_b = legibility.DEFAULT_FORM_B_LINES  # Enhanced simulation chart source lines.
    for form in (form_a, form_b):
        assert isinstance(form, tuple)
        assert len(form) == len(set(form)) == len(legibility.DEFAULT_FONT_SIZES)
        # Check that each phrase includes Han text without requiring specific chart wording.
        assert all(isinstance(line, str) and any("\u4e00" <= glyph <= "\u9fff" for glyph in line) for line in form)
    assert set(form_a).isdisjoint(form_b)


def test_schedule_alternates_by_reader_across_both_conditions():
    """A reader keeps the same order and forms for both conditions, alternating on input order."""
    readers = ("R03", "R01", "R02")  # Deliberately unsorted coded IDs distinguish positional parity.
    schedule = legibility.make_reader_schedule(readers)
    assert len(schedule) == len(readers) * 2
    orders = (("sim_first", "A", "B"), ("enhanced_first", "B", "A"))  # Order, sim form, enhanced form.
    expected = {
        (reader, cond): orders[index % 2]  # The same reader keeps their parity in each condition.
        for index, reader in enumerate(readers)
        for cond in ("cataract", "amd")
    }
    observed = {
        (row["reader_id"], row["condition"]): (row["order"], row["sim_form"], row["enhanced_form"])
        for row in schedule
    }  # Compare assignments independent of any extra fields on schedule entries.
    assert observed == expected
    amd_only = legibility.make_reader_schedule(readers[:1], conditions=("amd",))
    assert [(row["reader_id"], row["condition"]) for row in amd_only] == [(readers[0], "amd")]


# Each invalid argument is paired with otherwise valid reader or condition input.
@pytest.mark.parametrize(
    "readers,conditions",
    [
        ("R01", ("amd",)), (b"R01", ("amd",)), (bytearray(b"R01"), ("amd",)),
        ((), ("amd",)), (("   ",), ("amd",)), ((1,), ("amd",)),
        (("reader-01",), ("amd",)), (("Wang Mei-ling",), ("amd",)), (("R1",), ("amd",)),
        (("R01", "R01"), ("amd",)), (("R01",), "amd"),
        (("R01",), ()), (("R01",), ("unknown",)),
    ],
)
def test_schedule_rejects_invalid_reader_or_condition_inputs(readers, conditions):
    """Schedules require coded reader IDs matching ^R[0-9]{2}$ and valid conditions."""
    with pytest.raises(ValueError):
        legibility.make_reader_schedule(readers, conditions=conditions)


def test_chart_render_is_deterministic_and_contiguous():
    """Identical chart inputs and seed produce equal contiguous BGR uint8 arrays."""
    options = {"font_sizes": FONT_SIZES, "width": 240, "height": 128, "noise_sigma": 4.0, "seed": 19}
    first = legibility.render_legibility_chart(LINES, **options)  # Copy before rendering a second chart.
    expected = first.copy()
    second = legibility.render_legibility_chart(LINES, **options)
    for chart in (first, second):
        assert chart.shape == (128, 240, 3)  # Height, width, and three BGR channels.
        assert chart.dtype == np.uint8 and chart.flags.c_contiguous
        np.testing.assert_array_equal(chart, expected)  # Assert reproducibility without a platform font snapshot.


# For every invalid option, all unmentioned inputs stay valid and font selection stays at its default.
@pytest.mark.parametrize(
    "overrides",
    [
        {"lines": "bare string"}, {"lines": b"bytes"}, {"lines": ()}, {"lines": ("one",)},
        {"lines": ("ok", "  ")}, {"font_sizes": "24"}, {"font_sizes": (24, True)},
        {"font_sizes": (24, 7)}, {"font_sizes": (16, 24)},
        {"width": 63}, {"height": 63}, {"width": True}, {"height": 64.5},
        {"noise_sigma": -1.0}, {"noise_sigma": float("inf")}, {"noise_sigma": True},
        {"seed": 1.5}, {"seed": False}, {"margin_ratio": -0.01}, {"margin_ratio": 0.45},
        {"margin_ratio": float("nan")}, {"margin_ratio": False},
    ],
)
def test_chart_render_rejects_invalid_options(overrides):
    """Invalid text, point sizes, dimensions, noise, seed, and margins raise ValueError."""
    options = {"lines": LINES, "font_sizes": FONT_SIZES, "width": 240, "height": 128, **overrides}
    with pytest.raises(ValueError):
        legibility.render_legibility_chart(**options)


def test_explicit_missing_font_fails(tmp_path):
    """An explicit font path must load successfully rather than fall back to a system font."""
    missing = tmp_path / "nonexistent-font.ttf"  # Absolute missing path independent of system font names.
    with pytest.raises((OSError, ValueError)):
        legibility.render_legibility_chart(LINES, font_sizes=FONT_SIZES, font_name=str(missing))


def test_scores_use_only_complete_pairs_for_gain_and_improvement():
    """Keep single-arm reads in arm medians and count only numeric pairs for gain and share."""
    entries = [
        _entry(28, 20),  # Eight-point gain.
        _entry(16, 16, reader="R02", order="enhanced_first"),  # Tie is a pair without a gain.
        _entry(13, 16, reader="R03"),  # Three-point loss.
        _entry(24, 20, reader="R04", order="enhanced_first"),  # Four-point gain.
        _entry(None, 10, reader="R05"),  # Enhanced result only.
        _entry(24, None, condition="amd"),  # Simulated result only (distinct condition for R01).
    ]
    summary = legibility.summarize_legibility_scores(entries)
    assert summary["overall"] == {
        "n": 6, "n_paired": 4, "median_sim_pt": 24, "median_enhanced_pt": 16,
        "median_gain_pt": 2, "improved_share": 0.5,
        "unreadable_sim": 1, "unreadable_enhanced": 1,
    }  # Paired gains [-3, 0, 4, 8] have median 2, independent of arm medians.
    assert summary["by_condition"]["cataract"] == {
        "n": 5, "n_paired": 4, "median_sim_pt": 20, "median_enhanced_pt": 16,
        "median_gain_pt": 2, "improved_share": 0.5,
        "unreadable_sim": 1, "unreadable_enhanced": 0,
    }
    assert summary["by_condition"]["amd"] == {
        "n": 1, "n_paired": 0, "median_sim_pt": 24, "median_enhanced_pt": None,
        "median_gain_pt": None, "improved_share": None, "unreadable_sim": 0, "unreadable_enhanced": 1,
    }


def test_scores_preserve_missing_observations_and_empty_conditions():
    """An unreadable pair leaves all numeric summaries missing and an absent condition is None."""
    summary = legibility.summarize_legibility_scores([_entry(None, None)])
    block = {
        "n": 1, "n_paired": 0, "median_sim_pt": None, "median_enhanced_pt": None,
        "median_gain_pt": None, "improved_share": None, "unreadable_sim": 1, "unreadable_enhanced": 1,
    }  # Counts remain countable even though both point measurements are missing.
    assert summary == {"overall": block, "by_condition": {"cataract": block, "amd": None}}


# Change one field in a valid row to exercise each public validation rule.
@pytest.mark.parametrize(
    "change",
    [
        {"reader_id": "  "}, {"reader_id": "Wang Mei-ling"}, {"reader_id": "R1"}, {"reader_id": "R001"},
        {"condition": "unknown"}, {"order": "unknown"},
        {"smallest_sim_pt": 0}, {"smallest_sim_pt": True}, {"smallest_sim_pt": float("inf")},
        {"smallest_enhanced_pt": -1}, {"smallest_enhanced_pt": "16"}, {"smallest_enhanced_pt": float("nan")},
    ],
)
def test_scores_reject_invalid_fields(change):
    """Malformed labels and invalid point observations fail instead of entering summaries."""
    with pytest.raises(ValueError):
        legibility.summarize_legibility_scores([{**_entry(24, 16), **change}])
    # The audit must reject the same invalid base fields as the legacy summary.
    with pytest.raises(ValueError):
        legibility.audit_legibility_scores([{**_entry(24, 16), **change}])


@pytest.mark.parametrize("entries", ["[]", b"[]", bytearray(b"[]"), {}, [False]])
def test_scores_reject_invalid_entry_collections(entries):
    """Score input must be a sequence of mappings."""
    with pytest.raises(ValueError):
        legibility.summarize_legibility_scores(entries)
    # Apply the same base collection checks before auditing any entries.
    with pytest.raises(ValueError):
        legibility.audit_legibility_scores(entries)


def test_audit_scores_reconstruct_paired_outcomes_and_slices():
    """Record threshold outcomes, missingness, and provenance across both slices."""
    # Two placeholder digests and a numeric viewing setup identify the administered sheets (A-006).
    digests = {"sim": "a" * 64, "enhanced": "b" * 64}
    display = {"viewing_distance_cm": 60, "zoom_percent": 100.0}
    entries = [
        {
            **_entry(24, 16),
            "sim_form": "A", "enhanced_form": "B",  # Present different forms under each arm.
            "condition_order": "cataract_then_amd",  # Record this reader's condition sequence.
            "target_in_crop": False,  # A false coverage flag is meaningful provenance.
            "chart_sha256": digests, "display_setup": display,
        },
        {
            **_entry(None, 13, reader="R02", condition="amd", order="enhanced_first"),
            "sim_status": None, "enhanced_status": "read",  # Treat null status as an inference request.
            "sim_form": "B", "enhanced_form": "A",  # The reverse pairing uses the opposite forms.
            "chart_sha256": "c" * 64, "target_in_crop": True,  # Accept single and per-arm digests.
        },
        {
            **_entry(None, None, reader="R03", order="enhanced_first"),
            "sim_status": "unreadable", "enhanced_status": "unreadable",  # Two administered failures tie.
        },
        _entry(24, None, reader="R04", condition="amd"),  # Loss with enhanced unreadable.
        _entry(16, 16, reader="R05"),  # Numeric tie.
        _entry(13, 16, reader="R06", order="enhanced_first"),  # Numeric loss.
        {
            **_entry(None, None, reader="R07", condition="amd", order="enhanced_first"),
            "sim_status": "missing", "missing_reason": "protocol_error",  # Coded reason only (A-006).
        },
        {
            **_entry(24, None, reader="R08"),
            "enhanced_status": "missing", "missing_reason": "fatigue",  # Coded reason only (A-006).
        },
    ]
    audit = legibility.audit_legibility_scores(entries)
    assert set(audit) == {"overall", "by_condition", "by_order", "records"}
    assert audit["overall"] == {
        "n": 8, "completed_pairs": 6, "wins": 2, "ties": 2, "losses": 2, "missing_pairs": 2,
        "unreadable_sim": 2, "unreadable_enhanced": 3, "missing_sim": 1, "missing_enhanced": 1,
        "win_share_completed": pytest.approx(2 / 6),
    }
    assert audit["by_condition"] == {
        "cataract": {
            "n": 5, "completed_pairs": 4, "wins": 1, "ties": 2, "losses": 1, "missing_pairs": 1,
            "unreadable_sim": 1, "unreadable_enhanced": 1, "missing_sim": 0, "missing_enhanced": 1,
            "win_share_completed": 0.25,
        },
        "amd": {
            "n": 3, "completed_pairs": 2, "wins": 1, "ties": 0, "losses": 1, "missing_pairs": 1,
            "unreadable_sim": 1, "unreadable_enhanced": 2, "missing_sim": 1, "missing_enhanced": 0,
            "win_share_completed": 0.5,
        },
    }
    assert audit["by_order"] == {
        "sim_first": {
            "n": 4, "completed_pairs": 3, "wins": 1, "ties": 1, "losses": 1, "missing_pairs": 1,
            "unreadable_sim": 0, "unreadable_enhanced": 1, "missing_sim": 0, "missing_enhanced": 1,
            "win_share_completed": pytest.approx(1 / 3),
        },
        "enhanced_first": {
            "n": 4, "completed_pairs": 3, "wins": 1, "ties": 1, "losses": 1, "missing_pairs": 1,
            "unreadable_sim": 2, "unreadable_enhanced": 2, "missing_sim": 1, "missing_enhanced": 0,
            "win_share_completed": pytest.approx(1 / 3),
        },
    }
    by_reader = {row["reader_id"]: row for row in audit["records"]}  # Match normalized records by ID.
    assert len(audit["records"]) == len(by_reader) == len(entries)
    assert by_reader["R01"] == {
        **entries[0], "sim_status": "read", "enhanced_status": "read", "missing_reason": None, "outcome": "win",
    }
    assert by_reader["R02"] == {
        **entries[1], "sim_status": "unreadable", "missing_reason": None,
        "outcome": "win", "condition_order": None, "display_setup": None,
    }
    assert by_reader["R07"] == {
        **entries[6], "enhanced_status": "unreadable", "outcome": "missing",
        "sim_form": None, "enhanced_form": None, "condition_order": None, "target_in_crop": None,
        "chart_sha256": None, "display_setup": None,
    }
    # Check the remaining outcome branches without imposing record order.
    assert {reader: row["outcome"] for reader, row in by_reader.items()} == {
        "R01": "win", "R02": "win", "R03": "tie", "R04": "loss",
        "R05": "tie", "R06": "loss", "R07": "missing", "R08": "missing",
    }
    assert by_reader["R08"]["missing_reason"] == "fatigue"


def test_audit_scores_reports_empty_slices_and_missing_only_denominator():
    """Preserve a missing pair while leaving its completed win share undefined."""
    entry = {
        **_entry(None, None),
        "sim_status": "missing", "enhanced_status": "missing",  # Both arms were unadministered.
        "missing_reason": "not_administered",
    }
    audit = legibility.audit_legibility_scores([entry])
    block = {
        "n": 1, "completed_pairs": 0, "wins": 0, "ties": 0, "losses": 0, "missing_pairs": 1,
        "unreadable_sim": 0, "unreadable_enhanced": 0, "missing_sim": 1, "missing_enhanced": 1,
        "win_share_completed": None,
    }  # A missing pair still contributes to n and to both arm-specific missing counts.
    assert audit["overall"] == block
    assert audit["by_condition"] == {"cataract": block, "amd": None}
    assert audit["by_order"] == {"sim_first": block, "enhanced_first": None}


# Start from valid base rows and vary only the optional audit fields under test.
@pytest.mark.parametrize(
    "sim,enhanced,override",
    [
        pytest.param(24, 16, {"sim_status": "skipped"}, id="unknown-status"),
        pytest.param(24, None, {"enhanced_status": "read"}, id="read-without-score"),
        pytest.param(24, 16, {"sim_status": "unreadable"}, id="unreadable-with-score"),
        pytest.param(24, 16, {"enhanced_status": "missing", "missing_reason": "skipped"}, id="missing-with-score"),
        pytest.param(None, 16, {"sim_status": "missing"}, id="missing-without-reason"),
        pytest.param(None, 16, {"sim_status": "missing", "missing_reason": None}, id="null-missing-reason"),
        pytest.param(None, 16, {"sim_status": "missing", "missing_reason": " \t"}, id="blank-missing-reason"),
        pytest.param(None, 16, {"sim_status": "missing", "missing_reason": 7}, id="numeric-missing-reason"),
        pytest.param(None, 16, {"missing_reason": "skipped"}, id="reason-on-completed-pair"),
        pytest.param(24, 16, {"missing_reason": ""}, id="empty-reason-on-completed-pair"),
        pytest.param(24, 16, {"sim_form": "C"}, id="unknown-form"),
        pytest.param(24, 16, {"sim_form": "A", "enhanced_form": "A"}, id="same-form-in-both-arms"),
        pytest.param(24, 16, {"condition_order": " \t"}, id="blank-condition-order"),
        pytest.param(24, 16, {"target_in_crop": 1}, id="integer-crop-flag"),
        pytest.param(24, 16, {"target_in_crop": "true"}, id="string-crop-flag"),
        pytest.param(24, 16, {"chart_sha256": " "}, id="blank-digest"),
        pytest.param(24, 16, {"chart_sha256": {" ": "digest"}}, id="blank-digest-key"),
        pytest.param(24, 16, {"chart_sha256": {"sim": " "}}, id="blank-digest-value"),
        pytest.param(24, 16, {"chart_sha256": {"sim": 1}}, id="non-string-digest-value"),
        pytest.param(None, 16, {"sim_status": "missing", "missing_reason": "skipped"}, id="free-text-missing-reason"),
        pytest.param(24, 16, {"display_setup": ["60 cm"]}, id="non-mapping-display-setup"),
        pytest.param(24, 16, {"display_setup": {"device": 1}}, id="disallowed-display-setup-key"),
        pytest.param(24, 16, {"display_setup": {"viewing_distance_cm": "60 cm"}}, id="non-numeric-display-setup-val"),
        pytest.param(24, 16, {"display_setup": {"viewing_distance_cm": 0}}, id="non-positive-display-setup-val"),
        pytest.param(24, 16, {"display_setup": {"viewing_distance_cm": True}}, id="bool-display-setup-val"),
    ],
)
def test_audit_scores_rejects_invalid_optional_fields(sim, enhanced, override):
    """Reject audit labels that make the recorded pairing or privacy fields inconsistent."""
    with pytest.raises(ValueError):
        legibility.audit_legibility_scores([{**_entry(sim, enhanced), **override}])


def test_scores_reject_duplicate_reader_and_condition():
    """Reject duplicate (reader_id, condition) rows so one person cannot count twice (A-006)."""
    dup_entries = [_entry(20, 10, reader="R01", condition="amd"), _entry(16, 10, reader="R01", condition="amd", order="enhanced_first")]
    with pytest.raises(ValueError, match="duplicate observation"):
        legibility.summarize_legibility_scores(dup_entries)
    with pytest.raises(ValueError, match="duplicate observation"):
        legibility.audit_legibility_scores(dup_entries)


def test_generate_cli_writes_all_charts_and_the_answer_key(tmp_path, capsys):
    """Generate and hash the four form/arm pairings and publish both schedules."""
    destination = tmp_path / "\u5716\u8868"  # Non-ASCII output path for the CLI's ASCII JSON boundary.
    args = ["generate", "--condition", "cataract", "--preset", "cataract", "--out-dir", str(destination),
            "--simulate-version", "v1", "--seed", "0"]
    assert legibility.main(args) == 0
    stdout = capsys.readouterr().out  # Paths contain escaped Unicode in the ASCII JSON report.
    assert stdout.isascii()
    report = json.loads(stdout)
    sheets = {
        "form_a_sim": ("A", "simulated_only", legibility.DEFAULT_FORM_A_LINES),
        "form_b_enhanced_sim": ("B", "enhanced_then_simulated", legibility.DEFAULT_FORM_B_LINES),
        "form_b_sim": ("B", "simulated_only", legibility.DEFAULT_FORM_B_LINES),
        "form_a_enhanced_sim": ("A", "enhanced_then_simulated", legibility.DEFAULT_FORM_A_LINES),
    }  # Reuse the documented source lines and independently label each sheet's arm.
    assert {"condition", "preset", "simulate_version", "seed", "out_dir", "answer_key", *sheets} <= set(report)
    key = json.loads((destination / "answer_key.json").read_text(encoding="utf-8"))
    assert {"condition", "preset", "simulate_version", "seed", "margin_ratio", "font_sizes", "form_a", "form_b"} <= set(key)
    assert key["condition"] == key["preset"] == "cataract"
    assert key["simulate_version"] == "v1" and key["seed"] == 0 and key["margin_ratio"] == 0.34
    assert set(key["sheets"]) == set(sheets)  # The key describes every file it names.
    for sheet, (form, arm, lines) in sheets.items():
        name = f"{sheet}.png"  # Bind both the digest and decode check to this sheet's filename.
        encoded = (destination / name).read_bytes()  # Decode buffer bytes for Unicode path support.
        assert encoded.startswith(b"\x89PNG\r\n\x1a\n")
        image = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image is not None and image.size > 0
        assert key["sheets"][sheet] == {
            "file": name, "sha256": hashlib.sha256(encoded).hexdigest(), "form": form, "arm": arm,
            "lines": list(lines),
        }
    # Read the displayed presentation order as well as the form assigned to each condition arm.
    assert key["schedules"] == {
        "sim_first": {
            "order": "sim_first", "first_sheet": "form_a_sim.png", "second_sheet": "form_b_enhanced_sim.png",
            "sim_form": "A", "sim_sheet": "form_a_sim.png", "enhanced_form": "B",
            "enhanced_sheet": "form_b_enhanced_sim.png",
        },
        "enhanced_first": {
            "order": "enhanced_first", "first_sheet": "form_a_enhanced_sim.png", "second_sheet": "form_b_sim.png",
            "sim_form": "B", "sim_sheet": "form_b_sim.png", "enhanced_form": "A",
            "enhanced_sheet": "form_a_enhanced_sim.png",
        },
    }
    # Second generate invocation into an occupied directory must fail write-once (A-016).
    with pytest.raises(FileExistsError):
        legibility.main(args)


@pytest.mark.parametrize("write_record", [False, True], ids=["stdout-only", "opt-in-record"])
def test_score_cli_summarizes_and_writes_a_record_on_opt_in(tmp_path, capsys, monkeypatch, write_record):
    """Score UTF-8 JSON and persist one immutable Part D record only when requested."""
    entries = [
        _entry(24, 16),  # One completed win belongs in both summaries.
        _entry(None, 13, reader="R02", order="enhanced_first"),  # Unreadable simulated arm.
        {
            **_entry(24, None, reader="R03"),  # Missing observation is separate in the audit.
            "enhanced_status": "missing", "missing_reason": "protocol_error",
        },
    ]
    source = tmp_path / "scores.json"  # Readers and scores are synthetic, independent of generated charts.
    source.write_text(json.dumps(entries), encoding="utf-8")
    results = tmp_path / "records"  # Use an isolated record destination.
    fallback = tmp_path / "default-records"  # Isolate accidental use of the default destination too.
    monkeypatch.setattr(records, "DEFAULT_RESULTS_DIR", fallback)
    args = ["score", "--input", str(source), "--tier", "E0"]
    if write_record:
        args.append("--write-record")  # The flag is the only difference between the two paths.
    assert legibility.main(args, results_dir=results) == 0
    stdout = capsys.readouterr().out
    assert stdout.isascii()
    report = json.loads(stdout)  # Compare the CLI result to its documented public summarizer.
    assert report["summary"] == legibility.summarize_legibility_scores(entries)
    assert report["audit"] == legibility.audit_legibility_scores(entries)  # Same provenance as the public audit.
    assert report["audit"]["overall"]["missing_pairs"] == 1
    assert not fallback.exists()
    record_id = report["record_id"]
    if write_record:
        assert record_id.endswith("_D_mode2-legibility")
        record_path = results / f"{record_id}.json"  # Shared record naming uses the reported id.
        assert Path(report["record_path"]) == record_path  # The persisted audit is discoverable from stdout.
        assert list(results.iterdir()) == [record_path]
        record = records.load_record(record_path)
        assert (record["id"], record["part"], record["tier"]) == (record_id, "D", "E0")
        assert record["metrics"] == {**report["summary"], "audit": report["audit"]}
    else:
        assert record_id is None
        assert not results.exists()


def test_score_cli_verifies_answer_key_and_gates_dirty_e2(tmp_path, capsys, monkeypatch):
    """Score --answer-key catches tampered hashes and E2 refuses dirty trees (A-003, A-006)."""
    chart_dir = tmp_path / "charts"
    assert legibility.main(
        ["generate", "--condition", "amd", "--preset", "amd", "--out-dir", str(chart_dir)]
    ) == 0
    capsys.readouterr()
    key_path = chart_dir / "answer_key.json"
    key = json.loads(key_path.read_text(encoding="utf-8"))
    digests = {s["file"]: s["sha256"] for s in key["sheets"].values()}
    good_entries = [{
        **_entry(20, 10, reader="R01", condition="amd", order="sim_first"),
        "sim_form": "A",
        "enhanced_form": "B",
        "chart_sha256": {
            "sim": digests[key["schedules"]["sim_first"]["sim_sheet"]],
            "enhanced": digests[key["schedules"]["sim_first"]["enhanced_sheet"]],
        },
    }]
    scores_path = tmp_path / "scores.json"
    scores_path.write_text(json.dumps(good_entries), encoding="utf-8")

    # Dirty tree must reject E2 --write-record before reading or writing.
    monkeypatch.setattr(legibility, "_git_revision", lambda: ("f" * 40) + "+dirty")
    with pytest.raises(SystemExit) as dirty_err:
        legibility.main(["score", "--input", str(scores_path), "--tier", "E2", "--write-record"], results_dir=tmp_path / "res")
    assert dirty_err.value.code != 0

    # Clean tree passes with matching --answer-key.
    monkeypatch.setattr(legibility, "_git_revision", lambda: "f" * 40)
    assert legibility.main(
        ["score", "--input", str(scores_path), "--answer-key", str(key_path), "--tier", "E2", "--write-record"],
        results_dir=tmp_path / "res",
    ) == 0
    capsys.readouterr()

    # Tampered form/hash fails against --answer-key.
    bad_forms = [{**good_entries[0], "sim_form": "B", "enhanced_form": "A"}]
    scores_path.write_text(json.dumps(bad_forms), encoding="utf-8")
    with pytest.raises(ValueError, match="answer_key"):
        legibility.main(["score", "--input", str(scores_path), "--answer-key", str(key_path)])

    bad_hash = [{**good_entries[0], "chart_sha256": {"sim": "0" * 64, "enhanced": good_entries[0]["chart_sha256"]["enhanced"]}}]
    scores_path.write_text(json.dumps(bad_hash), encoding="utf-8")
    with pytest.raises(ValueError, match="answer_key"):
        legibility.main(["score", "--input", str(scores_path), "--answer-key", str(key_path)])

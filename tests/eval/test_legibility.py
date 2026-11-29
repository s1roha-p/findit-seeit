"""Check the frozen legibility chart, counterbalancing, and score contracts."""

import json  # Create synthetic reader-score inputs and parse CLI output.

import cv2  # Check that CLI artifacts decode as images.
import numpy as np  # Check the render array contract and reproducibility.
import pytest  # Isolate generated files and exercise boundary values.

from eval import legibility, records  # Public legibility and immutable record APIs.

# Synthetic ASCII lines keep direct render tests independent of installed CJK fonts.
LINES = ("Sample line A", "Sample line B")
FONT_SIZES = (24, 16)  # Non-increasing point sizes with one size per line.


def _entry(sim, enhanced, *, reader="reader-01", condition="cataract", order="sim_first"):
    """Build one pseudonymous, synthetic score row with point values or None."""
    return {
        "reader_id": reader,  # Synthetic ID unconnected to a person.
        "condition": condition,  # Simulated vision condition for the paired charts.
        "order": order,  # Reader's assigned presentation order.
        "smallest_sim_pt": sim,  # Smallest readable point size on the simulated chart.
        "smallest_enhanced_pt": enhanced,  # Smallest readable point size after enhancement.
    }


def test_default_forms_are_distinct_and_have_one_line_per_font_size():
    """Both forms have six unique lines, with no line shared across forms."""
    assert set(legibility.__all__) == {
        "DEFAULT_FONT_SIZES", "DEFAULT_FORM_A_LINES", "DEFAULT_FORM_B_LINES", "make_reader_schedule", "main",
        "render_legibility_chart", "summarize_legibility_scores",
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
    readers = ("reader-03", "reader-01", "reader-02")  # Deliberately unsorted IDs distinguish positional parity.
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
        ("reader-01", ("amd",)), (b"reader-01", ("amd",)), (bytearray(b"reader-01"), ("amd",)),
        ((), ("amd",)), (("   ",), ("amd",)), ((1,), ("amd",)),
        (("reader-01", "reader-01"), ("amd",)), (("reader-01",), "amd"),
        (("reader-01",), ()), (("reader-01",), ("unknown",)),
    ],
)
def test_schedule_rejects_invalid_reader_or_condition_inputs(readers, conditions):
    """Schedules require valid reader IDs and a nonempty sequence of supported conditions."""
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
        _entry(16, 16, reader="reader-02", order="enhanced_first"),  # Tie is a pair without a gain.
        _entry(13, 16, reader="reader-03"),  # Three-point loss.
        _entry(24, 20, reader="reader-04", order="enhanced_first"),  # Four-point gain.
        _entry(None, 10, reader="reader-05"),  # Enhanced result only.
        _entry(24, None, condition="amd"),  # Simulated result only.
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
        {"reader_id": "  "}, {"condition": "unknown"}, {"order": "unknown"},
        {"smallest_sim_pt": 0}, {"smallest_sim_pt": True}, {"smallest_sim_pt": float("inf")},
        {"smallest_enhanced_pt": -1}, {"smallest_enhanced_pt": "16"}, {"smallest_enhanced_pt": float("nan")},
    ],
)
def test_scores_reject_invalid_fields(change):
    """Malformed labels and invalid point observations fail instead of entering summaries."""
    with pytest.raises(ValueError):
        legibility.summarize_legibility_scores([{**_entry(24, 16), **change}])


@pytest.mark.parametrize("entries", ["[]", b"[]", bytearray(b"[]"), {}, [False]])
def test_scores_reject_invalid_entry_collections(entries):
    """Score input must be a sequence of mappings."""
    with pytest.raises(ValueError):
        legibility.summarize_legibility_scores(entries)


def test_generate_cli_writes_both_charts_and_the_answer_key(tmp_path, capsys):
    """Generate the named PNG and JSON artifacts in the requested directory."""
    destination = tmp_path / "\u5716\u8868"  # Non-ASCII output path for the CLI's ASCII JSON boundary.
    args = ["generate", "--condition", "cataract", "--preset", "cataract", "--out-dir", str(destination),
            "--simulate-version", "v1", "--seed", "0"]
    assert legibility.main(args) == 0
    stdout = capsys.readouterr().out  # Only the documented ASCII JSON encoding is checked here.
    assert stdout.isascii()
    json.loads(stdout)
    for name in ("form_a_sim.png", "form_b_enhanced_sim.png"):
        encoded = (destination / name).read_bytes()  # Decode buffer bytes for Unicode path support.
        assert encoded.startswith(b"\x89PNG\r\n\x1a\n")
        image = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image is not None and image.size > 0
    json.loads((destination / "answer_key.json").read_text(encoding="utf-8"))  # Key schema is unspecified.


@pytest.mark.parametrize("write_record", [False, True], ids=["stdout-only", "opt-in-record"])
def test_score_cli_summarizes_and_writes_a_record_on_opt_in(tmp_path, capsys, monkeypatch, write_record):
    """Score UTF-8 JSON and persist one immutable Part D record only when requested."""
    entries = [_entry(24, 16), _entry(None, 13, reader="reader-02", order="enhanced_first")]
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
    assert not fallback.exists()
    record_id = report["record_id"]
    if write_record:
        assert record_id.endswith("_D_mode2-legibility")
        record_path = results / f"{record_id}.json"  # Shared record naming uses the reported id.
        assert list(results.iterdir()) == [record_path]
        record = records.load_record(record_path)
        assert (record["id"], record["part"], record["tier"]) == (record_id, "D", "E0")
    else:
        assert record_id is None
        assert not results.exists()

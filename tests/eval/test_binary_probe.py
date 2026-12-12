"""Check the Round 7 binary probe against its frozen API and OpenCV's threshold."""

from dataclasses import replace  # Change one preset field while preserving the other settings.
import json  # Decode the CLI's strict JSON output.

import cv2  # Provide the independent adaptive-threshold and PNG encoding references.
import numpy as np  # Build deterministic grayscale and BGR fixtures.
import pytest  # Parametrize boundary cases and compare floating-point shares.

from eval import binary_probe  # Exercise only the frozen probe entry points.
from findsee.mode2.pipeline import enhance  # Independently reconstruct the real plain image.
from findsee.mode2.presets import get_preset  # Use the production AMD settings in invariance checks.

# C thresholds are signed gray-level differences from the local mean.
_THRESHOLDS = (6, 10, 14)
# The half-open boxes cover one row each, with a shared segment within each group.
_PAPER_BOXES = [(4, 4, 15, 5), (12, 4, 21, 5)]
_STROKE_BOXES = [(4, 12, 15, 13), (12, 12, 21, 13)]
# Small disjoint boxes work for the real image and the synthetic-card CLI source.
_BOX_FLAGS = ("--paper-box", "0,0,2,2", "--stroke-box", "3,0,5,2")


def _opencv_foreground(gray, block, threshold):
    """Return OpenCV's inverted Gaussian foreground mask for a uint8 gray plane."""
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, block, threshold,
    ) == 255


def _patch_card():
    """Return a 20 x 26 uint8 gray card with isolated known local deficits."""
    # A 3 x 3 Gaussian gives the center weight 1/4. Lowering a single pixel by d
    # gives deficit round(200 - d/4) - (200 - d). The four-pixel spacing keeps the dots independent.
    gray = np.full((20, 26), 200, dtype=np.uint8)
    columns = [4, 8, 12, 16, 20]
    gray[4, columns] = [193, 192, 188, 187, 183]   # Paper deficits: 5, 6, 9, 10, 13.
    gray[12, columns] = [187, 183, 181, 176, 173]  # Stroke deficits: 10, 13, 14, 18, 20.
    return gray


@pytest.fixture
def patch_frame(monkeypatch):
    """Supply the known gray card as the plain output of the enhancement collaborator."""
    # Convert once to BGR so the fixture and the public function both use the real channel layout.
    frame = cv2.cvtColor(_patch_card(), cv2.COLOR_GRAY2BGR)

    def plain_identity(image, preset):
        """Pass the fixture through only when the probe requests plain enhancement."""
        assert preset.display == "plain"
        return image.copy()

    # Keep region arithmetic independent of CLAHE. A separate test uses the actual pipeline.
    monkeypatch.setattr(binary_probe, "enhance", plain_identity)
    return frame


def _reject_nonfinite(token):
    """Reject NaN and infinities that Python's JSON decoder accepts by default."""
    pytest.fail(f"Non-JSON numeric token in stdout: {token}")


def test_public_exports_and_default_blocks():
    """Expose exactly the four frozen symbols and the prescribed block sweep."""
    assert list(binary_probe.__all__) == [
        "DEFAULT_BLOCK_SIZES",
        "compute_adaptive_deficits",
        "probe_paper_and_strokes",
        "main",
    ]
    assert binary_probe.DEFAULT_BLOCK_SIZES == (21, 31, 45)


@pytest.mark.parametrize("block", [3, 21, 31, 45])
@pytest.mark.parametrize("threshold", _THRESHOLDS)
def test_deficits_match_opencv_on_textured_noise(block, threshold):
    """Match the reference threshold at every pixel, including replicated borders."""
    # A deterministic non-square image combines a low-frequency gradient with fine noise.
    rng = np.random.default_rng(7)
    noise = rng.integers(-45, 46, size=(57, 67), dtype=np.int16)
    gray = (140 + noise + np.arange(67, dtype=np.int16) // 3).astype(np.uint8)
    before = gray.copy()  # API inputs must survive every block/threshold combination.
    deficits, effective = binary_probe.compute_adaptive_deficits(gray, block_size=block)
    assert effective == block
    assert deficits.shape == gray.shape and deficits.dtype == np.int16
    np.testing.assert_array_equal(deficits >= threshold, _opencv_foreground(gray, block, threshold))
    np.testing.assert_array_equal(gray, before)


@pytest.mark.parametrize("threshold", _THRESHOLDS)
@pytest.mark.parametrize("center", [100, 101], ids=["half-up-to-even", "half-down-to-even"])
def test_halfway_rounding_at_foreground_boundary(threshold, center):
    """Exercise exact half ties that round in opposite directions at each cutoff."""
    # The axial neighbor's 1/8 weight makes the center mean exactly center + C - 0.5.
    gray = np.full((9, 9), center, dtype=np.uint8)
    gray[4, 5] = center + 8 * threshold - 4
    deficits, effective = binary_probe.compute_adaptive_deficits(gray, block_size=3)
    # C is even. A gray value of 100 rounds up to an even mean, while 101 rounds down.
    expected = threshold if center == 100 else threshold - 1
    assert deficits[4, 4] == expected
    np.testing.assert_array_equal(deficits >= threshold, _opencv_foreground(gray, effective, threshold))


@pytest.mark.parametrize(("shape", "requested", "expected"), [((12, 12), 31, 11), ((8, 8), 45, 7), ((13, 16), 21, 13)])
def test_effective_block_clamps_to_shorter_side(shape, requested, expected):
    """Use the largest fitting odd block and preserve exact masks on small images."""
    # A two-direction ramp reaches the borders without depending on a random draw.
    gray = np.arange(np.prod(shape), dtype=np.uint8).reshape(shape)
    deficits, effective = binary_probe.compute_adaptive_deficits(gray, block_size=requested)
    assert effective == expected
    for threshold in _THRESHOLDS:
        np.testing.assert_array_equal(deficits >= threshold, _opencv_foreground(gray, expected, threshold))


@pytest.mark.parametrize(
    "gray",
    [None, np.zeros((8, 8), dtype=np.float32), np.zeros((8, 8, 1), dtype=np.uint8), np.zeros((7, 8), dtype=np.uint8)],
    ids=["not-array", "wrong-dtype", "wrong-rank", "too-small"],
)
def test_deficits_reject_invalid_gray(gray):
    """Require a two-dimensional uint8 image with both sides at least eight pixels."""
    with pytest.raises(ValueError):
        binary_probe.compute_adaptive_deficits(gray)


@pytest.mark.parametrize("block", [True, 1, 4, 3.0])
def test_deficits_reject_invalid_block_lengths(block):
    """Require a non-boolean odd integer block of at least three pixels."""
    with pytest.raises(ValueError):
        binary_probe.compute_adaptive_deficits(_patch_card(), block_size=block)


def test_probe_counts_half_open_intervals_and_unions_boxes(patch_frame):
    """Count removed/recovered pixels and avoid double-counting within either group."""
    before = patch_frame.copy()  # Record caller-owned pixels before requesting the probe.
    result = binary_probe.probe_paper_and_strokes(
        patch_frame, "amd", paper_boxes=_PAPER_BOXES, stroke_boxes=_STROKE_BOXES, block_size=3,
    )
    assert result["input_shape"] == [20, 26, 3]
    assert result["preset"] == "amd" and result["preset_config"]["display"] == "binary_dark"
    assert result["requested_block_size"] == result["effective_block_size"] == 3
    assert result["thresholds"] == dict(zip(("c_low", "c_base", "c_high"), _THRESHOLDS))
    assert result["paper_boxes"] == [list(box) for box in _PAPER_BOXES]
    assert result["stroke_boxes"] == [list(box) for box in _STROKE_BOXES]

    # Each union spans x = 4 through 20 inclusive. Off-center pixels contribute no positive deficit.
    for key, cumulative, intervals in (
        ("paper", (4, 2, 0), (2, 2)),
        ("strokes", (5, 5, 3), (2, 0)),
    ):
        region = result[key]
        assert region["pixel_count"] == 17
        for suffix, count in zip(("c_low", "c_base", "c_high"), cumulative):
            assert region[f"count_ge_{suffix}"] == count
            assert region[f"share_ge_{suffix}"] == pytest.approx(count / 17)
        # These are [10, 14) and [6, 10), with 6 and 10 included and 14 excluded.
        for suffix, count in zip(("base_to_high", "low_to_base"), intervals):
            assert region[f"count_in_{suffix}"] == count
            assert region[f"share_in_{suffix}"] == pytest.approx(count / 17)
    assert result["full_frame_foreground_pixels_at_base"] == 7
    assert result["full_frame_foreground_share_at_base"] == pytest.approx(7 / (20 * 26))
    np.testing.assert_array_equal(patch_frame, before)


@pytest.mark.parametrize(
    ("paper_box", "stroke_box", "paper_max", "stroke_min", "separating_range"),
    [
        ((20, 4, 21, 5), (12, 12, 13, 13), 13, 14, [14, 14]),
        ((16, 4, 17, 5), (12, 12, 13, 13), 10, 14, [11, 14]),
        ((20, 12, 21, 13), (12, 12, 13, 13), 20, 14, None),
        ((16, 4, 17, 5), (4, 12, 5, 13), 10, 10, None),
    ],
    ids=["only-one-cutoff", "several-cutoffs", "crossed-extrema", "equal-extrema"],
)
def test_separability_requires_strict_gap(patch_frame, paper_box, stroke_box, paper_max, stroke_min, separating_range):
    """Find all integer cutoffs between the paper maximum and stroke minimum."""
    # Each box covers just one dot, so its known deficit is also its extremum.
    result = binary_probe.probe_paper_and_strokes(
        patch_frame, "amd", paper_boxes=[paper_box], stroke_boxes=[stroke_box], block_size=3,
    )
    assert result["paper"]["max_deficit"] == paper_max
    assert result["strokes"]["min_deficit"] == stroke_min
    assert result["separability"] == {
        "max_paper_deficit": paper_max,
        "min_stroke_deficit": stroke_min,
        "is_linearly_separable": separating_range is not None,
        "separating_c_range": separating_range,
    }


@pytest.mark.parametrize(
    "overrides",
    [
        {"paper_boxes": []}, {"stroke_boxes": "0,0,2,2"},
        {"paper_boxes": [(0, 0, 1)]}, {"paper_boxes": [(0, 0, 0, 1)]},
        {"paper_boxes": [(-1, 0, 1, 1)]}, {"paper_boxes": [(0, 0, 27, 1)]},
        {"stroke_boxes": [(0, 0, 1, 21)]}, {"paper_boxes": [(False, 0, 1, 1)]},
        {"paper_boxes": [(0.0, 0, 1, 1)]}, {"paper_boxes": [(12, 12, 13, 13)]},
        {"block_size": 20}, {"c_low": 10}, {"c_high": 6}, {"c_base": 10.0}, {"c_low": True},
    ],
    ids=[
        "empty-group", "string-group", "three-coordinates", "zero-width", "negative-coordinate",
        "past-right-edge", "past-bottom-edge", "bool-coordinate", "float-coordinate", "cross-group-overlap",
        "even-block", "equal-thresholds", "reversed-thresholds", "float-threshold", "bool-threshold",
    ],
)
def test_probe_rejects_invalid_regions_and_settings(patch_frame, overrides):
    """Reject malformed coordinates, cross-group overlap, and invalid threshold settings."""
    options = {"paper_boxes": _PAPER_BOXES, "stroke_boxes": _STROKE_BOXES, "block_size": 3}
    with pytest.raises(ValueError):
        binary_probe.probe_paper_and_strokes(patch_frame, "amd", **(options | overrides))


def test_probe_is_display_invariant_and_matches_real_pipeline():
    """Recover the same plain-stage mask for an AMD name and a plain preset copy."""
    # Use the real pipeline on a gray BGR frame with deterministic paper and ink contrasts.
    image = cv2.cvtColor(_patch_card(), cv2.COLOR_GRAY2BGR)
    plain = replace(get_preset("amd"), display="plain")
    options = {"paper_boxes": _PAPER_BOXES, "stroke_boxes": _STROKE_BOXES, "block_size": 31}
    amd_result = binary_probe.probe_paper_and_strokes(image, "amd", **options)
    plain_result = binary_probe.probe_paper_and_strokes(image, plain, **options)
    for field in (
        "paper", "strokes", "separability",
        "full_frame_foreground_pixels_at_base", "full_frame_foreground_share_at_base",
    ):
        assert amd_result[field] == plain_result[field], field

    # The shorter side is 20, so OpenCV must receive block size 19 and the pre-display gray plane.
    gray = cv2.cvtColor(enhance(image, plain), cv2.COLOR_BGR2GRAY)
    assert amd_result["requested_block_size"] == 31 and amd_result["effective_block_size"] == 19
    expected = int(np.count_nonzero(_opencv_foreground(gray, 19, 10)))
    assert amd_result["full_frame_foreground_pixels_at_base"] == expected
    assert amd_result["full_frame_foreground_share_at_base"] == pytest.approx(expected / gray.size)


def test_synthetic_cli_preserves_cartesian_order_and_leaves_no_outputs(tmp_path, monkeypatch, capsys):
    """Run the actual renderer with multiple boxes and a deliberately unsorted sweep."""
    monkeypatch.chdir(tmp_path)
    assert binary_probe.main([
        "--synthetic-card", "--seed", "11", "--font-size", "24",
        *_BOX_FLAGS, "--paper-box", "1,0,3,2", "--stroke-box", "4,0,6,2",
        "--denoisers", "bilateral,none", "--sharpens", "0.75,0", "--blocks", "45,3",
    ]) == 0
    printed = capsys.readouterr()
    assert printed.err == "" and printed.out.isascii()
    result = json.loads(printed.out, parse_constant=_reject_nonfinite)
    assert set(result) == {"source", "n_probes", "probes"}
    assert result["n_probes"] == len(result["probes"]) == 8
    assert [
        (probe["preset_config"]["denoise"], probe["preset_config"]["sharpen_amount"], probe["requested_block_size"])
        for probe in result["probes"]
    ] == [
        (denoise, sharpen, block)
        for denoise in ("bilateral", "none")
        for sharpen in (0.75, 0.0)
        for block in (45, 3)
    ]
    # Each pair overlaps by a two-pixel column, leaving six pixels in each group.
    for probe in result["probes"]:
        assert probe["paper"]["pixel_count"] == probe["strokes"]["pixel_count"] == 6
        assert len(probe["paper_boxes"]) == len(probe["stroke_boxes"]) == 2
    assert list(tmp_path.iterdir()) == []


def test_image_cli_reads_unicode_filename_and_preserves_input(tmp_path, monkeypatch, capsys):
    """Decode an image from a Unicode path and run one probe with fixed overrides."""
    image = cv2.cvtColor(_patch_card(), cv2.COLOR_GRAY2BGR)
    encoded_ok, encoded = cv2.imencode(".png", image)
    assert encoded_ok
    source = tmp_path / "\u7d19\u5f35.png"
    before = encoded.tobytes()  # Store bytes through pathlib so the fixture itself is Windows-safe.
    source.write_bytes(before)
    monkeypatch.chdir(tmp_path)
    assert binary_probe.main([
        "--image", str(source), *_BOX_FLAGS, "--denoise", "none", "--sharpen", "0",
        "--zoom", "1", "--clahe-clip", "2", "--blue-gain", "1.25",
        "--c-low", "5", "--c-base", "9", "--c-high", "15",
    ]) == 0
    printed = capsys.readouterr()
    assert printed.err == "" and printed.out.isascii()
    result = json.loads(printed.out, parse_constant=_reject_nonfinite)
    assert result["n_probes"] == len(result["probes"]) == 1
    probe = result["probes"][0]
    assert probe["input_shape"] == list(image.shape)
    assert probe["requested_block_size"] == 31 and probe["effective_block_size"] == 19
    assert probe["thresholds"] == {"c_low": 5, "c_base": 9, "c_high": 15}
    expected_overrides = {"denoise": "none", "sharpen_amount": 0.0, "zoom": 1.0, "clahe_clip": 2.0, "blue_gain": 1.25}
    assert {field: probe["preset_config"][field] for field in expected_overrides} == expected_overrides
    assert list(tmp_path.iterdir()) == [source] and source.read_bytes() == before


@pytest.mark.parametrize(
    "flags",
    [
        ("--denoise", "median", "--denoisers", "median,none"),
        ("--sharpen", "0.75", "--sharpens", "0.75,0"),
        ("--denoisers", "none,none"), ("--denoisers", "unknown"),
        ("--sharpens", "0,0"), ("--sharpens", "nan"), ("--sharpens", "-0.5"),
        ("--blocks", "31,31"), ("--blocks", "2,31"),
        ("--paper-box", "bad"), ("--stroke-box", "0,0,1,1"), ("--stroke-box", "0,0,99999,2"),
        ("--c-high", "6"),
    ],
)
def test_synthetic_cli_rejects_bad_sweeps_boxes_and_thresholds(tmp_path, monkeypatch, capsys, flags):
    """Convert malformed sweeps, conflicting options, and invalid geometry into usage errors."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        binary_probe.main(["--synthetic-card", *_BOX_FLAGS, *flags])
    assert error.value.code != 0
    assert capsys.readouterr().out == ""
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("content", [None, b"not a PNG"], ids=["missing-image", "unreadable-image"])
def test_image_cli_rejects_unreadable_input(tmp_path, capsys, content):
    """Convert both missing and corrupt files into nonzero usage errors."""
    source = tmp_path / "unreadable.png"
    if content is not None:
        source.write_bytes(content)
    with pytest.raises(SystemExit) as error:
        binary_probe.main(["--image", str(source), *_BOX_FLAGS])
    assert error.value.code != 0
    assert capsys.readouterr().out == ""

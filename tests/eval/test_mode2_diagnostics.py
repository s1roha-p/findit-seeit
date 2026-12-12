"""Check zero-write Mode 2 diagnostics with synthetic images and the frozen API."""

import json  # Decode stdout JSON and reject extensions for non-finite values.
from dataclasses import asdict, replace  # Compare diagnostics to the effective Preset.

import cv2  # Compute reference luma and encode a lossless synthetic CLI fixture.
import numpy as np  # Build BGR patches and count pixels by hand.
import pytest  # Parameterize validation and isolate temporary input fixtures.

from eval import mode2_diagnostics as diagnostics  # Frozen public diagnostics module.
from findsee.mode2.pipeline import BINARY_BACKGROUND_BGR, BINARY_FOREGROUND_BGR, enhance  # Reference API.
from findsee.mode2.presets import get_preset  # Obtain the current named preset settings.


@pytest.fixture
def card():
    """Return a 16-by-24 BGR card with a contrasting center and different channels."""
    image = np.full((16, 24, 3), (130, 90, 20), dtype=np.uint8)  # Saturation-prone blue plane.
    image[4:12, 7:17] = (30, 15, 5)  # Dark central patch survives a zoom crop.
    return image


def test_diagnostics_exports():
    """Expose only the frozen public diagnostic entry points."""
    assert diagnostics.__all__ == [
        "compute_crop_box", "measure_blue_clipping", "measure_binary_speckle", "diagnose_preset", "main",
    ]


# Non-square dimensions expose swapped axes. The largest zoom still selects a single pixel.
@pytest.mark.parametrize(
    "zoom,expected",
    [
        (1, (0, 0, 14, 22, 14, 22)),
        (2, (3, 5, 10, 16, 7, 11)),
        (3, (4, 7, 9, 14, 5, 7)),
        (100, (6, 10, 7, 11, 1, 1)),
    ],
)
def test_compute_crop_box_reports_centered_bounds_and_area(zoom, expected):
    """Return source bounds, crop dimensions, and the retained fraction of the input."""
    top, left, bottom, right, height, width = expected  # Coordinates are half-open.
    assert diagnostics.compute_crop_box(14, 22, zoom) == {
        "top": top, "left": left, "bottom": bottom, "right": right,
        "crop_height": height, "crop_width": width, "area_fraction": pytest.approx(height * width / 308),
    }


@pytest.mark.parametrize(
    "height,width,zoom",
    [(7, 22, 1), (14, 7, 1), (True, 22, 1), (14, 22.0, 1), (14, 22, True),
     (14, 22, 0.9), (14, 22, "2"), (14, 22, float("nan")), (14, 22, float("inf"))],
)
def test_compute_crop_box_rejects_invalid_dimensions_and_zoom(height, width, zoom):
    """Reject invalid sizes and non-finite or sub-unit zoom."""
    with pytest.raises(ValueError):
        diagnostics.compute_crop_box(height, width, zoom)


# Each blue value occupies two columns, so its share is exactly one quarter.
@pytest.mark.parametrize(
    "gain,threshold_share,saturation_share,output_values",
    [(1, 0.25, 0.25, [0, 127, 128, 255]), (2, 0.5, 0.5, [0, 254, 255, 255]),
     (1e100, 0.75, 0.75, [0, 255, 255, 255])],
)
def test_measure_blue_clipping_reports_threshold_and_saturation(gain, threshold_share, saturation_share, output_values):
    """Measure the input threshold separately from rounded and clipped output pixels."""
    image = np.full((8, 8, 3), 255, dtype=np.uint8)  # Other saturated channels must be ignored.
    image[..., 0] = np.repeat([0, 127, 128, 255], 2)  # Zero blue stays zero even at huge gain.
    assert diagnostics.measure_blue_clipping(image, gain) == {
        "blue_gain": float(gain), "clip_threshold_input": pytest.approx(255.0 / gain),
        "input_at_or_above_threshold_share": threshold_share,
        "output_saturated_255_share": saturation_share,
        "mean_blue_before": 127.5, "mean_blue_after": sum(output_values) / 4,
    }


def test_measure_blue_clipping_counts_rounding_to_255_below_threshold():
    """Count a blue sample that rounds to 255 even though its input falls below threshold."""
    image = np.full((8, 8, 3), (127, 0, 0), dtype=np.uint8)  # 127 * 2.005 = 254.635.
    report = diagnostics.measure_blue_clipping(image, 2.005)
    assert report["clip_threshold_input"] > 127
    assert report["input_at_or_above_threshold_share"] == 0.0
    assert report["output_saturated_255_share"] == 1.0
    assert report["mean_blue_after"] == 255.0


@pytest.mark.parametrize("strict", [True, False])
def test_measure_binary_speckle_uses_palette_connectivity_and_inclusive_threshold(strict):
    """Count diagonal pixels as one component and include areas at the threshold."""
    image = np.full((8, 8, 3), BINARY_BACKGROUND_BGR, dtype=np.uint8)  # 64 background pixels.
    image[[0, 1, 2], [0, 1, 2]] = BINARY_FOREGROUND_BGR  # One 8-connected component of area 3.
    image[0, 7] = BINARY_FOREGROUND_BGR  # Disconnected one-pixel speckle.
    image[5:7, 4:6] = BINARY_FOREGROUND_BGR  # Area 4 exceeds the threshold.
    if not strict:
        image[7, 0] = (1, 255, 255)  # Off-palette near-yellow pixel is excluded from foreground.
    assert diagnostics.measure_binary_speckle(image, max_speckle_area_px=3) == {
        "is_strict_binary_dark": strict, "foreground_share": 8 / 64, "foreground_pixels": 8,
        "total_components": 3, "speckle_components": 2, "speckle_pixels": 4,
        "speckle_pixel_share_of_fg": 0.5, "max_speckle_area_px": 3,
    }


def test_measure_binary_speckle_leaves_empty_foreground_share_undefined():
    """Report zero counts and a null foreground-relative share for an all-background image."""
    image = np.full((8, 8, 3), BINARY_BACKGROUND_BGR, dtype=np.uint8)  # Empty foreground mask.
    assert diagnostics.measure_binary_speckle(image) == {
        "is_strict_binary_dark": True, "foreground_share": 0.0, "foreground_pixels": 0,
        "total_components": 0, "speckle_components": 0, "speckle_pixels": 0,
        "speckle_pixel_share_of_fg": None, "max_speckle_area_px": 16,
    }


@pytest.mark.parametrize("display", ["plain", "color_precomp", "binary_dark"])
def test_diagnose_preset_reports_luma_and_display_specific_metrics(card, display):
    """Measure luma after enhancement and use the correct input for each display metric."""
    preset = replace(get_preset("cataract"), display=display)  # Same settings across displays.
    expected_output = enhance(card, preset)  # Generate the reference through the public pipeline.
    luma_in = cv2.cvtColor(card, cv2.COLOR_BGR2GRAY)  # OpenCV grayscale, not mean RGB intensity.
    luma_out = cv2.cvtColor(expected_output, cv2.COLOR_BGR2GRAY)
    blue = speckle = None  # Inapplicable diagnostics have explicit null values.
    if display == "color_precomp":
        plain = enhance(card, replace(preset, display="plain"))  # Input to color pre-compensation.
        blue = diagnostics.measure_blue_clipping(plain, preset.blue_gain)
    if display == "binary_dark":
        speckle = diagnostics.measure_binary_speckle(expected_output, max_speckle_area_px=2)
    assert diagnostics.diagnose_preset(card, preset, max_speckle_area_px=2) == {
        "preset": preset.name, "preset_config": asdict(preset), "input_shape": [16, 24, 3],
        "crop_box": diagnostics.compute_crop_box(16, 24, preset.zoom),
        "luma_mean_in": pytest.approx(luma_in.mean()), "luma_std_in": pytest.approx(luma_in.std()),
        "luma_mean_out": pytest.approx(luma_out.mean()), "luma_std_out": pytest.approx(luma_out.std()),
        "blue_clipping": blue, "binary_speckle": speckle,
    }


@pytest.mark.parametrize("bad_image", [None, np.zeros((8, 8, 3), dtype=np.float32), np.zeros((7, 8, 3), dtype=np.uint8)])
def test_image_diagnostics_reject_unsupported_inputs(bad_image):
    """Apply the shared BGR uint8 minimum-size contract to all image diagnostics."""
    with pytest.raises(ValueError):
        diagnostics.measure_blue_clipping(bad_image, 1)
    with pytest.raises(ValueError):
        diagnostics.measure_binary_speckle(bad_image)
    with pytest.raises(ValueError):
        diagnostics.diagnose_preset(bad_image, "amd")


@pytest.mark.parametrize("gain", [True, "2", 0.5, float("nan"), float("inf")])
def test_measure_blue_clipping_rejects_invalid_gain(card, gain):
    """Require a real finite blue gain at or above one."""
    with pytest.raises(ValueError):
        diagnostics.measure_blue_clipping(card, gain)


@pytest.mark.parametrize("area", [False, 0, -1, 1.0, "1"])
def test_speckle_area_validation_applies_to_all_presets(card, area):
    """Validate the area even when the selected display produces no speckle metric."""
    with pytest.raises(ValueError):
        diagnostics.measure_binary_speckle(card, max_speckle_area_px=area)
    with pytest.raises(ValueError):
        diagnostics.diagnose_preset(card, "cataract", max_speckle_area_px=area)


@pytest.mark.parametrize("preset,error", [("unknown", KeyError), ([], TypeError)])
def test_diagnose_preset_rejects_unknown_name_or_wrong_type(card, preset, error):
    """Use the same preset resolution errors as the shared enhancement pipeline."""
    with pytest.raises(error):
        diagnostics.diagnose_preset(card, preset)


def _reject_json_constant(value):
    """Reject the NaN and Infinity extensions accepted by json.loads by default."""
    pytest.fail(f"non-finite JSON constant: {value}")


def test_image_cli_prints_strict_ascii_json_and_leaves_input_untouched(tmp_path, monkeypatch, capsys, card):
    """Decode a Unicode path, report numeric diagnostics, and leave the directory untouched."""
    monkeypatch.chdir(tmp_path)  # Observe any output placed in the CLI's working directory.
    path = tmp_path / "card_\u6e2c\u8a66.png"  # Exercises Windows paths and ASCII escaping.
    ok, buffer = cv2.imencode(".png", card)  # Encode the synthetic input without using a camera.
    assert ok
    content = buffer.tobytes()  # Take a reference snapshot before running the CLI.
    path.write_bytes(content)
    assert diagnostics.main(["--image", str(path)]) == 0
    stdout = capsys.readouterr().out  # Validate the entire stdout as one JSON document.
    assert stdout.isascii()
    report = json.loads(stdout, parse_constant=_reject_json_constant)
    assert set(report) == {"source", "diagnostics"}
    assert report["diagnostics"] == diagnostics.diagnose_preset(card, "amd")
    assert list(tmp_path.iterdir()) == [path] and path.read_bytes() == content


def test_synthetic_cli_sweeps_requested_denoisers_with_shared_overrides(tmp_path, monkeypatch, capsys):
    """Build one report per denoiser while applying identical non-denoiser options."""
    monkeypatch.chdir(tmp_path)  # No input or output file is needed for a synthetic card.
    args = [
        "--synthetic-card", "--seed", "17", "--font-size", "18", "--preset", "cataract",
        "--zoom", "1.5", "--clahe-clip", "2.25", "--sharpen", "0", "--display", "binary_dark",
        "--blue-gain", "1.5", "--max-speckle-area", "5", "--denoisers", "none,median",
    ]
    assert diagnostics.main(args) == 0
    stdout = capsys.readouterr().out  # Diagnostics output must contain ASCII JSON only.
    assert stdout.isascii()
    report = json.loads(stdout, parse_constant=_reject_json_constant)
    assert set(report) == {"source", "denoisers", "diagnostics"}
    assert report["denoisers"] == ["none", "median"]
    variants = report["diagnostics"]  # No extra diagnostic variants beyond the requested methods.
    assert set(variants) == {"none", "median"}
    base = get_preset("cataract")  # Keep the base CLAHE tile grid and use all requested settings.
    for method in report["denoisers"]:
        expected = replace(
            base, denoise=method, zoom=1.5, clahe_clip=2.25,
            sharpen_amount=0.0, display="binary_dark", blue_gain=1.5,
        )
        settings = variants[method]["preset_config"]  # The diagnostics report names its effective preset.
        assert settings["name"] == variants[method]["preset"]
        assert settings == {**asdict(expected), "name": settings["name"]}
        assert variants[method]["binary_speckle"]["max_speckle_area_px"] == 5
        assert variants[method]["blue_clipping"] is None
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "args",
    [
        (), ("--image", "card.png", "--synthetic-card"),
        ("--synthetic-card", "--denoisers", ""), ("--synthetic-card", "--denoisers", "median,median"),
        ("--synthetic-card", "--denoisers", "median,unknown"), ("--synthetic-card", "--denoise", "unknown"),
        ("--synthetic-card", "--denoise", "none", "--denoisers", "median"),
        ("--synthetic-card", "--zoom", "nan"), ("--synthetic-card", "--max-speckle-area", "0"),
        ("--synthetic-card", "--preset", "unknown"),
    ],
)
def test_diagnostics_cli_rejects_invalid_options(tmp_path, monkeypatch, args):
    """Reject missing or conflicting inputs and invalid preset or sweep settings."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        diagnostics.main(list(args))
    assert error.value.code != 0  # Error text is outside the contract.
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("content", [None, b"invalid encoded image"])
def test_diagnostics_cli_rejects_missing_or_undecodable_file(tmp_path, capsys, content):
    """Report a clean failure for an unreadable path or payload."""
    path = tmp_path / "card.png"  # May be missing or contain bytes rejected by imdecode.
    if content is not None:
        path.write_bytes(content)
    # The image-error contract allows either a nonzero return or a parser exit.
    try:
        status = diagnostics.main(["--image", str(path)])
    except SystemExit as error:
        status = error.code
    assert status not in (None, 0)  # SystemExit may supply a diagnostic string instead of a status number.
    assert "Traceback" not in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == ([] if content is None else [path])
    if content is not None:
        assert path.read_bytes() == content

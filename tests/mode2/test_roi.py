"""Check the frozen Mode 1 to Mode 2 region-of-interest handoff."""

from dataclasses import replace  # Select an explicit zoom for the reference enhancement.

import cv2  # Build a reference for the specified output-size interpolation.
import numpy as np  # Construct BGR frames and check output shape and ownership.
import pytest  # Parameterize the valid and invalid ROI boundary cases.

from findsee import mode2  # Verify the package-level handoff exports.
from findsee.mode2 import roi  # Exercise the ROI module's public API.
from findsee.mode2.pipeline import BINARY_BACKGROUND_BGR, BINARY_FOREGROUND_BGR, enhance  # Reference API.
from findsee.mode2.presets import get_preset  # Resolve named presets through the public lookup.


@pytest.fixture
def frame():
    """Return a strided 24-by-32 BGR uint8 image with distinct pixel neighborhoods."""
    # Take every other column of a wider backing array to expose accidental ROI views.
    backing = np.arange(24 * 64 * 3, dtype=np.uint8).reshape(24, 64, 3)
    return backing[:, ::2, :]


def test_roi_exports():
    """Expose the handoff functions without removing the existing package API."""
    assert roi.__all__ == ["crop_box", "enhance_roi"]
    assert set(mode2.__all__) == {
        "MEDICATION_DISCLAIMER", "MEDICATION_DISCLAIMER_ASCII", "PRESETS", "enhance",
        "format_ocr_output", "get_preset", "make_custom", "crop_box", "enhance_roi",
    }
    assert mode2.crop_box is roi.crop_box and mode2.enhance_roi is roi.enhance_roi


# Coordinates use exclusive right and bottom bounds. Padding avoids rounding ties.
@pytest.mark.parametrize(
    "box,options,expected",
    [
        ([8, 6, 20, 14], {}, (6, 5, 22, 15)),
        ((-7, 2, 9, 13), {"pad_ratio": 0.25}, (0, 0, 11, 16)),
        ((-5, -3, 1, 1), {"pad_ratio": 0}, (0, 0, 8, 8)),
        ((31, 23, 36, 28), {"pad_ratio": 0}, (24, 16, 32, 24)),
        ((10, 9, 13, 12), {"pad_ratio": 0}, (8, 7, 16, 15)),
        ((10, 9, 13, 12), {"pad_ratio": 0, "min_side": 12}, (6, 5, 18, 17)),
    ],
    ids=["default-padding", "clamp-before-padding", "top-left", "bottom-right", "center", "custom-minimum"],
)
def test_crop_box_padding_and_minimum_copy(frame, box, options, expected):
    """Pad from the clipped rectangle, enforce both minimum sides, and copy its pixels."""
    before = frame.copy()  # Preserve the original pixels to detect in-place modification.
    crop, bounds = roi.crop_box(frame, box, **options)
    assert bounds == expected and all(type(coordinate) is int for coordinate in bounds)
    left, top, right, bottom = expected  # Compare the raw crop to the source rectangle.
    assert crop.shape == (bottom - top, right - left, 3)
    assert crop.dtype == np.uint8 and crop.flags.c_contiguous
    np.testing.assert_array_equal(crop, before[top:bottom, left:right])
    assert not np.shares_memory(crop, frame)  # A caller can edit the crop independently.
    crop[:] = 0
    np.testing.assert_array_equal(frame, before)


# Match the shared pipeline's minimum size, three channels, and uint8 type.
@pytest.mark.parametrize(
    "bad_image",
    [
        [[0]], np.zeros((8, 8), dtype=np.uint8), np.zeros((8, 8, 4), dtype=np.uint8),
        np.zeros((8, 8, 3), dtype=np.float32), np.zeros((8, 7, 3), dtype=np.uint8),
    ],
)
def test_roi_rejects_invalid_images(bad_image):
    """Reject input images outside the shared pipeline image contract."""
    box = (0, 0, 8, 8)  # Valid bounds for a minimum-size frame.
    with pytest.raises(ValueError):
        roi.crop_box(bad_image, box)
    with pytest.raises(ValueError):
        roi.enhance_roi(bad_image, box, "amd")


# Include boxes touching the frame from outside and boxes with no positive area.
@pytest.mark.parametrize(
    "box",
    [
        "1234", b"1234", bytearray(b"1234"), {1, 2, 3, 4}, (1, 2, 3),
        (False, 1, 10, 10), (1, 1, 10.0, 10), (4, 1, 4, 8), (1, 9, 8, 2),
        (-5, 0, 0, 8), (32, 0, 40, 8), (0, -5, 8, 0), (0, 24, 8, 30),
    ],
)
def test_crop_box_rejects_invalid_boxes(frame, box):
    """Require four ordered integer coordinates with positive intersection."""
    with pytest.raises(ValueError):
        roi.crop_box(frame, box)


# The frame's shorter side is 24 pixels, setting the upper limit on min_side.
@pytest.mark.parametrize(
    "options",
    [
        {"pad_ratio": True}, {"pad_ratio": -0.1}, {"pad_ratio": "0.1"},
        {"pad_ratio": float("nan")}, {"pad_ratio": float("inf")},
        {"min_side": True}, {"min_side": 7}, {"min_side": 8.0}, {"min_side": 25},
    ],
)
def test_crop_box_rejects_invalid_padding_and_minimum(frame, options):
    """Reject non-finite padding and minima that cannot fit the source frame."""
    with pytest.raises(ValueError):
        roi.crop_box(frame, (0, 0, 10, 10), **options)


def test_enhance_roi_resolves_named_preset_and_uses_cropped_pixels(frame):
    """Run binary-dark enhancement on the cropped region and report source bounds."""
    before = frame.copy()  # Track the source pixels through crop and enhancement.
    output, bounds = roi.enhance_roi(frame, (8, 6, 20, 14), "amd")
    assert bounds == (6, 5, 22, 15)  # Default padding keeps 16 x 10 source pixels.
    assert output.shape == (10, 16, 3) and output.dtype == np.uint8
    colors = {tuple(pixel) for pixel in output.reshape(-1, 3)}  # Binary output palette.
    assert colors <= {BINARY_FOREGROUND_BGR, BINARY_BACKGROUND_BGR}
    np.testing.assert_array_equal(frame, before)


def test_enhance_roi_zoom_override_changes_enhancement(frame):
    """Match the public enhancer's mean intensity when overriding zoom on a Preset object."""
    base = get_preset("cataract")  # Frozen base with 2x zoom.
    box = (0, 0, 32, 24)  # The entire frame is the ROI, so the crop adds no content.
    original, _ = roi.enhance_roi(frame, box, base)
    output, bounds = roi.enhance_roi(frame, box, base, zoom_override=1.0)
    expected = enhance(frame.copy(), replace(base, zoom=1.0))  # Reference pipeline route at 1x.
    assert bounds == box and output.shape == expected.shape and output.dtype == np.uint8
    assert output.mean() == pytest.approx(expected.mean())  # Compare an aggregate, independent of encoding.
    assert not np.array_equal(output, original)  # The zoom setting takes effect on a non-uniform source.


# Cover mixed-axis resizing, shrinking both axes, and keeping the enhanced dimensions.
@pytest.mark.parametrize(
    "size,interpolation",
    [((21, 9), cv2.INTER_CUBIC), ((9, 8), cv2.INTER_AREA), ([16, 10], None)],
    ids=["up-in-width", "down-both", "already-size"],
)
def test_enhance_roi_output_size_is_width_then_height(frame, size, interpolation):
    """Choose interpolation from the requested dimensions and retain source bounds."""
    box = (8, 6, 20, 14)  # Its padded source rectangle is 16 pixels wide and 10 high.
    original, _ = roi.enhance_roi(frame, box, "cataract")
    output, bounds = roi.enhance_roi(frame, box, "cataract", output_size=size)
    width, height = size  # Convert ordered CLI-style dimensions to NumPy shape.
    assert bounds == (6, 5, 22, 15)
    assert output.shape == (height, width, 3)
    assert output.dtype == np.uint8 and output.flags.c_contiguous
    # Compare channel means against the documented OpenCV interpolation on the enhanced crop.
    expected = original if interpolation is None else cv2.resize(original, (width, height), interpolation=interpolation)
    assert output.mean(axis=(0, 1)) == pytest.approx(expected.mean(axis=(0, 1)))


@pytest.mark.parametrize("preset,error", [("unknown", KeyError), (False, TypeError)])
def test_enhance_roi_rejects_invalid_preset(frame, preset, error):
    """Preserve the exception distinction between unknown names and wrong preset types."""
    with pytest.raises(error):
        roi.enhance_roi(frame, (0, 0, 8, 8), preset)


@pytest.mark.parametrize(
    "options",
    [
        {"zoom_override": 0.5}, {"zoom_override": True},
        {"zoom_override": float("nan")}, {"zoom_override": float("inf")},
        {"output_size": "88"}, {"output_size": b"88"}, {"output_size": bytearray(b"88")},
        {"output_size": (8,)}, {"output_size": (8, 8, 8)}, {"output_size": (8, 7)},
        {"output_size": (8.0, 8)}, {"output_size": (8, True)},
    ],
)
def test_enhance_roi_rejects_invalid_zoom_and_size(frame, options):
    """Reject invalid zoom overrides and output dimensions before enhancement."""
    with pytest.raises(ValueError):
        roi.enhance_roi(frame, (0, 0, 8, 8), "amd", **options)


def test_crop_box_strided_rgb_view_is_contiguous_non_aliasing_and_byte_identical(frame):
    """crop_box on negative-stride views yields C-contiguous independent copy equal to contiguous."""
    before = frame.copy()
    strided = frame[:, :, ::-1]
    contig = np.ascontiguousarray(strided)

    crop_s, box_s = roi.crop_box(strided, (8, 6, 20, 14), pad_ratio=0.15)
    crop_c, box_c = roi.crop_box(contig, (8, 6, 20, 14), pad_ratio=0.15)

    assert box_s == box_c
    assert crop_s.flags.c_contiguous
    assert not np.shares_memory(crop_s, frame)
    np.testing.assert_array_equal(crop_s, crop_c)
    np.testing.assert_array_equal(frame, before)

"""Blind contract tests for versioned low-vision simulation."""

# Capture Python log levels when checking simulation side effects.
import logging

# OpenCV converts the BGR cards to grayscale for the contrast comparison.
import cv2
# NumPy creates BGR fixtures and checks array ownership and values.
import numpy as np
# Pytest parametrizes the filters, sizes, and invalid inputs.
import pytest

# Exercise the public simulation API from the frozen interface.
from eval.simulate import (
    DEFAULT_PARAMS_VERSION,
    SIMULATION_PARAMS,
    SUPPORTED_CONDITIONS,
    get_simulation_params,
    simulate,
)


def test_versioned_registry():
    """Expose the default version and both registered conditions."""
    # Keep the default and public condition enumeration stable for callers.
    assert DEFAULT_PARAMS_VERSION == "v1"
    assert SUPPORTED_CONDITIONS == ("cataract", "amd")
    # The outer registry itself is public.
    assert isinstance(SIMULATION_PARAMS, dict)
    # Both condition dictionaries are registered under v1.
    assert isinstance(SIMULATION_PARAMS["v1"], dict)
    assert {"cataract", "amd"} <= SIMULATION_PARAMS["v1"].keys()


# condition selects one of the two public v1 dictionaries.
@pytest.mark.parametrize("condition", ["cataract", "amd"])
def test_params_are_flat_and_copied(condition):
    """Return independent copies of the flat numeric v1 parameters."""
    # Snapshot the registry entry without depending on specific parameter keys.
    registered = SIMULATION_PARAMS["v1"][condition]
    assert isinstance(registered, dict)
    # Save the current contents to detect mutation through a returned copy.
    expected = registered.copy()
    # Check finite numeric scalars without imposing parameter-specific bounds.
    assert all(
        isinstance(key, str) and isinstance(value, (float, int))
        and (isinstance(value, int) or np.isfinite(value))
        for key, value in expected.items()
    )
    # Retrieve using both the default and explicit version.
    default = get_simulation_params(condition)
    explicit = get_simulation_params(condition, params_version="v1")
    # Both results have equivalent values and independent dictionary identity.
    assert isinstance(default, dict)
    assert isinstance(explicit, dict)
    assert default == explicit == expected
    assert default is not registered and explicit is not registered
    assert default is not explicit
    # A synthetic key absent from the current schema makes mutation observable.
    extra_key = "contract_test"
    while extra_key in expected:
        # Extend the candidate until it cannot collide with a registry key.
        extra_key += "_"
    # Only the caller-owned dictionary should gain the new key.
    default[extra_key] = 1
    assert explicit == expected
    assert SIMULATION_PARAMS["v1"][condition] == expected


# Only one identifier is invalid per case. Both remain strings.
@pytest.mark.parametrize("condition,version", [("unknown", "v1"), ("amd", "unknown")])
def test_unknown_identifiers_raise_key_error(condition, version):
    """Report an unknown condition or version through either public entry point."""
    # Keep image validation irrelevant to the identifier check.
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    # Parameter lookup and filtering expose the same exception class.
    with pytest.raises(KeyError):
        get_simulation_params(condition, params_version=version)
    with pytest.raises(KeyError):
        simulate(image, condition, params_version=version)


# image violates one observable image requirement at a time where applicable.
@pytest.mark.parametrize(
    "image",
    [
        pytest.param(None, id="not-array"),
        pytest.param(np.zeros((8, 8, 3), dtype=np.float32), id="dtype"),
        pytest.param(np.zeros((8, 8), dtype=np.uint8), id="rank"),
        pytest.param(np.zeros((8, 8, 4), dtype=np.uint8), id="channels"),
        pytest.param(np.zeros((7, 8, 3), dtype=np.uint8), id="height"),
        pytest.param(np.zeros((8, 7, 3), dtype=np.uint8), id="width"),
    ],
)
def test_invalid_image_raises_value_error(image):
    """Reject image inputs outside the BGR uint8 frame contract."""
    # Keep condition and version valid while testing the image alone.
    with pytest.raises(ValueError):
        simulate(image, "cataract")


# Cross both filters with contiguous minimum-size and strided rectangular frames.
@pytest.mark.parametrize("condition", ["cataract", "amd"])
@pytest.mark.parametrize("strided", [False, True], ids=["minimum", "strided"])
def test_simulate_output_contract(condition, strided, caplog, tmp_path, monkeypatch):
    """Keep input pixels intact and produce independent, deterministic output."""
    # Choose the backing shape so the strided view still exceeds 8x8 pixels.
    shape = (11, 26, 3) if strided else (8, 8, 3)
    # A uint8 gradient makes accidental writes easy to detect.
    backing = (np.arange(np.prod(shape)) % 256).astype(np.uint8).reshape(shape)
    # A column-step view has size 11x13 with gaps in its underlying buffer.
    image = backing[:, ::2, :] if strided else backing
    # Save all backing pixels, including any not visible through the view.
    before = backing.copy()
    # Capture log output and observe any persistent writes in an isolated cwd.
    monkeypatch.chdir(tmp_path)
    with caplog.at_level(logging.DEBUG):
        # Capture the first result before another call can affect its bytes.
        first = simulate(image, condition)
        first_bytes = first.tobytes()
        # Compare repeat calls using default and explicit version selection.
        second = simulate(image, condition)
        explicit = simulate(image, condition, params_version="v1")
    # Every return is an independent contiguous BGR uint8 array of equal shape.
    for output in (first, second, explicit):
        assert isinstance(output, np.ndarray)
        assert output.shape == image.shape
        assert output.dtype == np.uint8
        assert output.flags.c_contiguous
        assert not np.shares_memory(output, backing)
    # Repeated calls return a new array with the same exact pixel bytes.
    assert first is not second
    assert first_bytes == second.tobytes() == explicit.tobytes()
    # Input, cwd, and log records expose no observable side effects above DEBUG.
    np.testing.assert_array_equal(backing, before)
    assert not list(tmp_path.iterdir())
    assert all(record.levelno <= logging.DEBUG for record in caplog.records)


# Include the minimum size and an odd rectangular size for all invariants.
@pytest.mark.parametrize("height,width", [(8, 8), (33, 51)])
def test_cataract_yellows_bright_neutral_gray(height, width):
    """Reduce the mean blue channel relative to red on bright neutral gray."""
    # Uniform neutral BGR frame with the contract's bright intensity.
    image = np.full((height, width, 3), 220, dtype=np.uint8)
    # Compare BGR channel means in intensity units.
    output = simulate(image, "cataract")
    assert output[:, :, 0].mean() < output[:, :, 2].mean()


# The same step-edge card geometry is valid at both frame sizes.
@pytest.mark.parametrize("height,width", [(8, 8), (33, 51)])
def test_cataract_reduces_grayscale_contrast(height, width):
    """Reduce contrast measured by the grayscale standard deviation."""
    # Start with a black BGR card and paint its right half white.
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[:, width // 2 :, :] = 255
    # Convert the source before filtering and then compare grayscale spreads.
    original_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    output_gray = cv2.cvtColor(simulate(image, "cataract"), cv2.COLOR_BGR2GRAY)
    assert output_gray.std() < original_gray.std()


# Center coordinates are evaluated with integer division for odd and even frames.
@pytest.mark.parametrize("height,width", [(8, 8), (33, 51)])
def test_amd_alters_center_more_than_corner(height, width):
    """Change a bright neutral pixel more at the center than at the corner."""
    # Use a uniform bright BGR frame to isolate the spatial effect.
    image = np.full((height, width, 3), 235, dtype=np.uint8)
    # Apply AMD to measure the change at the specified center and corner.
    output = simulate(image, "amd")
    # Signed subtraction avoids wraparound for negative intensity changes.
    change = np.abs(output.astype(np.int16) - image.astype(np.int16))
    # Compare the largest per-channel change at each specified pixel.
    assert change[height // 2, width // 2].max() > change[0, 0].max()

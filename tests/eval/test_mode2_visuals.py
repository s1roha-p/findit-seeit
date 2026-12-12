"""Check synthetic cards, Mode 2 comparison layouts, and PNG CLI output."""

import json  # Read the public CLI response without relying on text layout.

import cv2  # Encode and decode fixture PNGs in memory.
import numpy as np  # Build synthetic images and inspect grid dimensions.
import pytest  # Supply parametrized invalid-input and CLI cases.

from eval import mode2_visuals as visuals  # Frozen visual evaluation interface.
from findsee.mode2 import get_preset  # Resolve a Preset object for the public grid API.


@pytest.fixture
def image():
    """Return an asymmetric BGR uint8 card for non-square layout checks."""
    card = np.full((80, 112, 3), (230, 225, 235), dtype=np.uint8)
    # Contrasting bands and a short word provide structure for simulation and enhancement.
    card[25:48:3, 16:85] = (25, 45, 75)
    cv2.putText(card, "TEST", (27, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (15, 30, 40), 1)
    return card


def _write_png(path, image):
    """Write the encoded synthetic fixture, including to a Unicode path."""
    encoded, buffer = cv2.imencode(".png", image)
    assert encoded  # A failed fixture encode would invalidate the CLI check.
    path.write_bytes(buffer.tobytes())


def test_synthetic_card_is_contiguous_and_repeatable():
    """Use the same synthetic lines and seed to reproduce the same BGR card."""
    # Use short ASCII text so this test can run with the built-in fallback font.
    lines = ["CARD", "TEST"]
    options = {"width": 192, "height": 128, "font_size": 16, "seed": 7}
    noisy = visuals.render_synthetic_card(lines, **options)
    before = noisy.copy()  # Preserve first-call bytes in case the renderer reuses a buffer.
    repeated = visuals.render_synthetic_card(lines, **options)
    assert noisy.shape == (128, 192, 3)
    assert noisy.dtype == np.uint8 and noisy.flags.c_contiguous
    np.testing.assert_array_equal(repeated, before)
    # With noise disabled, the default central box contains dark ink on light paper.
    clean = visuals.render_synthetic_card(lines, **options, noise_sigma=0)
    center = clean[32:96, 48:144]  # Central half of each axis with the default margin.
    assert center.min() < 128 < center.max()


# Cover the renderer's required lines, dimension boundaries, and numeric type/range checks.
@pytest.mark.parametrize(
    "lines,options",
    [
        ("CARD", {}), (b"CARD", {}), ([], {}), ([" ", " \n"], {}), ([42], {}),
        (["CARD"], {"width": 63}), (["CARD"], {"height": True}), (["CARD"], {"height": 64.0}),
        (["CARD"], {"font_size": 7}), (["CARD"], {"noise_sigma": -1}),
        (["CARD"], {"noise_sigma": float("inf")}), (["CARD"], {"noise_sigma": False}),
        (["CARD"], {"seed": True}), (["CARD"], {"margin_ratio": 0.45}),
        (["CARD"], {"margin_ratio": float("nan")}), (["CARD"], {"margin_ratio": -0.1}),
    ],
)
def test_synthetic_card_rejects_invalid_parameters(lines, options):
    """Reject invalid card inputs before producing an image."""
    with pytest.raises(ValueError):
        visuals.render_synthetic_card(lines, **options)


def test_synthetic_card_rejects_unavailable_explicit_font(tmp_path):
    """An explicitly requested unavailable font raises instead of falling back."""
    missing_font = str(tmp_path / "not-a-font.ttf")
    with pytest.raises((OSError, ValueError)):
        visuals.render_synthetic_card(["CARD"], font_name=missing_font)


def test_comparison_grid_has_four_panels_and_preserves_input(image):
    """Tile a two-by-two grid with distinct original, simulated, and enhanced panels."""
    before = image.copy()  # Save input bytes before creating either grid.
    height, width = image.shape[:2]
    grid = visuals.make_comparison_grid(image, condition="cataract", preset="cataract")
    assert grid.shape == (2 * height, 2 * width, 3)
    assert grid.dtype == np.uint8 and grid.flags.c_contiguous
    original = grid[:height, :width]
    simulated = grid[:height, width:]
    enhanced = grid[height:, :width]
    # Do not lock orientation-specific text pixels or font metrics beyond the panel layout.
    assert not np.array_equal(original, simulated)
    assert not np.array_equal(original, enhanced)
    np.testing.assert_array_equal(image, before)


@pytest.mark.parametrize("denoisers,count", [(None, 4), (("median", "none"), 2)])
def test_denoiser_grid_has_one_panel_per_choice_and_preserves_input(image, denoisers, count):
    """Tile one row using the default set or the requested denoiser sequence."""
    before = image.copy()
    height, width = image.shape[:2]
    # Use a frozen Preset object, exercising the alternate form of the public preset input.
    options = {"condition": "amd", "base_preset": get_preset("amd")}
    if denoisers is not None:
        options["denoisers"] = denoisers
    grid = visuals.make_denoiser_grid(image, **options)
    assert grid.shape == (height, count * width, 3)
    assert grid.dtype == np.uint8 and grid.flags.c_contiguous
    np.testing.assert_array_equal(image, before)


# The two grid builders share image and simulation validation.
@pytest.mark.parametrize(
    "builder,preset_key", [(visuals.make_comparison_grid, "preset"), (visuals.make_denoiser_grid, "base_preset")],
)
def test_grids_reject_bad_image_and_simulation_inputs(image, builder, preset_key):
    """Reject invalid images, preset names, conditions, and simulation versions."""
    preset_option = {preset_key: "cataract"}
    with pytest.raises(ValueError):
        builder(image.astype(np.float32), condition="cataract", **preset_option)
    with pytest.raises(KeyError):
        builder(image, condition="cataract", **{preset_key: "invalid-preset"})
    with pytest.raises((KeyError, ValueError)):
        builder(image, condition="invalid-condition", **preset_option)
    with pytest.raises((KeyError, ValueError)):
        builder(image, condition="cataract", simulate_version="invalid-version", **preset_option)


@pytest.mark.parametrize("denoisers", ["none", b"none", (), ("none", "invalid-denoiser")])
def test_denoiser_grid_rejects_invalid_choices(image, denoisers):
    """Reject a scalar, empty collection, or unknown denoiser name."""
    with pytest.raises(ValueError):
        visuals.make_denoiser_grid(image, condition="amd", base_preset="amd", denoisers=denoisers)


@pytest.mark.parametrize("synthetic", [True, False], ids=["synthetic-grid", "image-denoisers"])
def test_cli_writes_decodable_png(tmp_path, capsys, image, synthetic):
    """Write valid PNG bytes and report matching dimensions for both input routes."""
    output = tmp_path / "\u6e2c\u8a66-grid.png"  # Ensure the path is escaped in stdout JSON.
    arguments = ["--condition", "cataract", "--preset", "cataract", "--output", str(output)]
    if synthetic:
        # The default comparison mode doubles both requested card dimensions.
        arguments.extend(["--synthetic", "--text", "CARD|TEST", "--width", "112", "--height", "80"])
        expected = (160, 224, 3)
    else:
        # Write the generated input to a Unicode path using encoded PNG bytes.
        source = tmp_path / "\u6e2c\u8a66-card.png"
        _write_png(source, image)
        arguments.extend(["--image", str(source), "--mode", "denoisers", "--denoisers", "none,median"])
        expected = (80, 224, 3)
    assert visuals.main(arguments) == 0
    stdout = capsys.readouterr().out
    assert stdout.isascii()
    assert json.loads(stdout) == {"output": str(output), "shape": list(expected)}
    # Independently verify the file format and decoded array dimensions.
    payload = output.read_bytes()
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")
    decoded = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert decoded is not None and decoded.shape == expected and decoded.dtype == np.uint8


@pytest.mark.parametrize("selection", ["both", "neither", "missing-output"])
def test_cli_rejects_missing_or_conflicting_arguments(tmp_path, image, selection):
    """Require an output and exactly one image source before writing a file."""
    output = tmp_path / "grid.png"
    arguments = ["--condition", "cataract", "--preset", "cataract"]
    if selection != "missing-output":
        arguments.extend(["--output", str(output)])
    if selection == "both":
        # Both sources are viable so rejection cannot be due to an unreadable input.
        source = tmp_path / "available.png"
        _write_png(source, image)
        arguments.extend(["--image", str(source), "--synthetic"])
    elif selection == "missing-output":
        arguments.append("--synthetic")
    # A parser may raise or return a failure status. The error wording is unspecified.
    try:
        status = visuals.main(arguments)
    except SystemExit as error:
        assert error.code != 0
    except ValueError:
        pass
    else:
        assert status != 0
    assert not output.exists()


def test_cli_refuses_in_place_overwrite_existing_file_and_unignored_raw_derived_output(
    tmp_path, image, monkeypatch
):
    """Visuals CLI is write-once and blocks non-ignored outputs derived from data/raw/ (A-007, A-016)."""
    import findsee.config as cfg

    source = tmp_path / "card.png"
    _write_png(source, image)

    with pytest.raises(ValueError, match="differ from input path"):
        visuals.main(["--image", str(source), "--condition", "amd", "--preset", "amd", "--output", str(source)])

    occupied = tmp_path / "existing.png"
    occupied.write_bytes(b"preserve-existing")
    with pytest.raises(FileExistsError):
        visuals.main(["--synthetic", "--condition", "amd", "--preset", "amd", "--output", str(occupied)])
    assert occupied.read_bytes() == b"preserve-existing"

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("data/raw/\ndata/private/\n", encoding="utf-8")
    raw_in = repo / "data" / "raw" / "s01" / "card.png"
    raw_in.parent.mkdir(parents=True)
    _write_png(raw_in, image)
    monkeypatch.setattr(cfg, "REPO_ROOT", repo)
    monkeypatch.setattr(cfg, "RAW_DATA_DIR", repo / "data" / "raw")

    unsafe_out = repo / "work" / "grid.png"
    with pytest.raises(ValueError, match="ignored"):
        visuals.main(["--image", str(raw_in), "--condition", "amd", "--preset", "amd", "--output", str(unsafe_out)])
    assert not unsafe_out.exists()

    safe_out = repo / "data" / "private" / "grid.png"
    assert visuals.main(["--image", str(raw_in), "--condition", "amd", "--preset", "amd", "--output", str(safe_out)]) == 0
    assert safe_out.is_file()

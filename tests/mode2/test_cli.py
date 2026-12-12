"""Exercise the frozen Mode 2 photo and live CLI contracts without hardware."""

import json  # Decode the ASCII CLI report.
from dataclasses import replace  # Build independent expected frozen presets.
from pathlib import Path  # Anchor imports for the isolated module invocation.
import subprocess  # Exercise the package entry point in a fresh interpreter.
import sys  # Reuse pytest's project interpreter.
from unittest.mock import Mock  # Observe OCR and live dispatch with no external dependencies.

import cv2  # Encode and decode synthetic images without Unicode path assumptions.
import numpy as np  # Compare decoded and enhanced BGR pixels.
import pytest  # Supply isolated directories and error cases.

from eval import ocr  # Public OCR adapter to replace for CLI-only tests.
from findsee.mode2 import cli, live  # Public CLI and camera dispatch target.
from findsee.mode2.pipeline import enhance  # Reference transform for photo results.
from findsee.mode2.presets import get_preset  # Resolve expected named presets.
from findsee.mode2.safety import MEDICATION_DISCLAIMER  # Required OCR label from the data policy.


def _write_png(path, image):
    """Write an encoded synthetic BGR image without passing its Unicode path to OpenCV."""
    ok, encoded = cv2.imencode(".png", image)  # Lossless encoded bytes including the PNG signature.
    assert ok  # A fixture encoding error should fail at setup.
    path.write_bytes(encoded.tobytes())


def test_cli_exports():
    """Expose the frozen preset, photo, and dispatch entry points."""
    assert set(cli.__all__) == {"build_preset_from_args", "enhance_image_file", "main"}


def test_no_overrides_preserve_the_resolved_preset():
    """The name argument alone does not turn either accepted base type into a custom preset."""
    registered = get_preset("cataract")  # Named base is a stable frozen instance.
    supplied = replace(registered, name="provided", zoom=1.5)  # Caller-owned settings.
    assert cli.build_preset_from_args("cataract", name="unused") is registered
    assert cli.build_preset_from_args(supplied, name="unused") is supplied


def test_preset_overrides_cover_slider_and_additional_settings():
    """Apply the six overrides and keep all other fields from the supplied base."""
    base = get_preset("amd")  # Existing settings supply the unaffected field values.
    overrides = {
        "zoom": 1.75, "clahe_clip": 2.5, "sharpen_amount": 0.0,
        "display": "plain", "denoise": "nlm", "blue_gain": 1.25, "name": "demo",
    }
    assert cli.build_preset_from_args(base, **overrides) == replace(base, **overrides)
    assert cli.build_preset_from_args("amd", denoise="bilateral") == replace(
        base, denoise="bilateral", name="custom",
    )  # A non-slider override is enough to create the custom preset.


# One invalid value from each override family plus both invalid base types.
@pytest.mark.parametrize(
    "base,overrides,error",
    [
        ("missing", {}, KeyError), (None, {}, TypeError),
        ("amd", {"zoom": 0.5}, ValueError), ("amd", {"clahe_clip": 0.0}, ValueError),
        ("amd", {"sharpen_amount": -1.0}, ValueError), ("amd", {"display": "unknown"}, ValueError),
        ("amd", {"denoise": "unknown"}, ValueError), ("amd", {"blue_gain": 0.5}, ValueError),
    ],
)
def test_preset_rejects_invalid_inputs(base, overrides, error):
    """Preset construction preserves the documented error classes."""
    with pytest.raises(error):
        cli.build_preset_from_args(base, **overrides)


@pytest.mark.parametrize("suffix,signature", [(".png", b"\x89PNG\r\n\x1a\n"), (".bmp", b"BM"),
                                             ("", b"\x89PNG\r\n\x1a\n")])
def test_enhance_image_file_round_trips_unicode_paths(tmp_path, clean_card_bgr, suffix, signature):
    """Paths accept Unicode and encoding follows the output suffix, defaulting to PNG."""
    source = tmp_path / "\u6e2c\u8a66.png"  # Synthetic Unicode input name.
    target = tmp_path / "\u8f38\u51fa" / ("\u653e\u5927" + suffix)  # Parent is created on success.
    _write_png(source, clean_card_bgr)
    preset = get_preset("cataract")  # Exercise an already resolved preset with a mix of path types.
    metadata = cli.enhance_image_file(str(source), target, preset)
    expected = enhance(clean_card_bgr, preset)  # BGR uint8 reference for lossless output.
    encoded = target.read_bytes()
    assert encoded.startswith(signature)
    decoded = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
    np.testing.assert_array_equal(decoded, expected)
    assert metadata == {
        "input": str(source), "output": str(target), "preset": preset.name,
        "shape": list(expected.shape), "ocr_text": None, "disclaimer_included": False,
    }  # The default photo call returns no OCR metadata or disclaimer text.


@pytest.mark.parametrize("contents,error", [(None, FileNotFoundError), (b"", ValueError), (b"bad", ValueError)])
def test_photo_reports_missing_empty_and_undecodable_inputs(tmp_path, contents, error):
    """The Python API distinguishes a missing path from invalid image bytes."""
    source = tmp_path / "source.png"  # May remain absent for this case.
    if contents is not None:
        source.write_bytes(contents)  # Supply an empty or unrecognized encoded buffer.
    target = tmp_path / "new-parent" / "result.png"
    with pytest.raises(error):
        cli.enhance_image_file(source, target, "cataract")
    assert not target.exists()


@pytest.mark.parametrize("preset,flags,error", [("missing", {}, KeyError), (17, {}, TypeError),
                                                ("cataract", {"include_disclaimer": 1}, TypeError)])
def test_photo_rejects_invalid_presets_and_disclaimer_flags(tmp_path, clean_card_bgr, preset, flags, error):
    """Invalid Python arguments fail against an otherwise valid image and output format."""
    source = tmp_path / "source.png"  # Keep decoding valid to isolate argument validation.
    _write_png(source, clean_card_bgr)
    target = tmp_path / "target.png"
    with pytest.raises(error):
        cli.enhance_image_file(source, target, preset, **flags)
    assert not target.exists()


def test_unsupported_output_format_does_not_create_the_parent(tmp_path, clean_card_bgr):
    """An unsupported encoder reports ValueError before creating any output directory."""
    source = tmp_path / "source.png"  # Valid BGR card, so only the output encoding can fail.
    _write_png(source, clean_card_bgr)
    target = tmp_path / "new-parent" / "result.unsupported"
    with pytest.raises(ValueError):
        cli.enhance_image_file(source, target, "cataract")
    assert not target.parent.exists()


@pytest.mark.parametrize("include_disclaimer", [True, False])
def test_injected_ocr_formats_enhanced_text(tmp_path, clean_card_bgr, include_disclaimer):
    """A backend alone enables OCR on enhanced pixels and honors the disclaimer switch."""
    source = tmp_path / "source.png"  # Synthetic input independent of the backend's transcript.
    _write_png(source, clean_card_bgr)
    target = tmp_path / "target.png"
    text = "\u6e2c\u8a66"  # Escaped Chinese text keeps the Python source ASCII.
    backend = Mock(return_value=f"  {text}\t")  # Formatter trims surrounding whitespace.
    result = cli.enhance_image_file(source, target, "cataract", ocr_backend=backend,
                                   include_disclaimer=include_disclaimer)
    assert backend.call_count == 1
    (recognized_image,) = backend.call_args.args  # The adapter supplies a BGR array to the backend.
    np.testing.assert_array_equal(recognized_image, enhance(clean_card_bgr, "cataract"))
    assert result["ocr_text"] == (f"{text}\n{MEDICATION_DISCLAIMER}" if include_disclaimer else text)
    assert result["disclaimer_included"] is include_disclaimer


@pytest.mark.parametrize(
    "ocr_flags,lang,include_disclaimer",
    [(["--ocr"], "chinese_cht", True), (["--ocr-lang", "en", "--no-disclaimer"], "en", False)],
)
def test_photo_subcommand_prints_ascii_json(tmp_path, clean_card_bgr, capsys, monkeypatch,
                                           ocr_flags, lang, include_disclaimer):
    """Photo dispatch enables OCR via either flag and forwards all preset overrides."""
    source = tmp_path / "\u6e2c\u8a66.png"  # Non-ASCII filename must be escaped in printed JSON.
    _write_png(source, clean_card_bgr)
    target = tmp_path / "target.png"
    text = "\u6e2c\u8a66"  # Also require ASCII escaping in the OCR text field.
    read_text = Mock(return_value=f" {text} ")  # Intercept the public lazy import target.
    monkeypatch.setattr(ocr, "read_text", read_text)
    args = [
        "photo", "--input", str(source), "--output", str(target), "--preset", "amd",
        "--zoom", "1.5", "--clahe-clip", "2.5", "--sharpen", "0", "--display", "plain",
        "--denoise", "bilateral", "--blue-gain", "1.25", *ocr_flags,
    ]
    assert cli.main(args) == 0
    stdout = capsys.readouterr().out  # One JSON report containing paths and formatted OCR.
    assert stdout.isascii()
    report = json.loads(stdout)
    assert report["input"] == str(source) and report["output"] == str(target)
    assert report["preset"] == "custom"
    assert report["ocr_text"] == (f"{text}\n{MEDICATION_DISCLAIMER}" if include_disclaimer else text)
    assert report["disclaimer_included"] is include_disclaimer
    chosen = replace(get_preset("amd"), name="custom", zoom=1.5, clahe_clip=2.5, sharpen_amount=0.0,
                     display="plain", denoise="bilateral", blue_gain=1.25)
    read_text.assert_called_once()
    assert read_text.call_args.kwargs == {"lang": lang, "backend": None}
    np.testing.assert_array_equal(read_text.call_args.args[0], enhance(clean_card_bgr, chosen))


def test_live_subcommand_dispatches_without_opening_a_camera(monkeypatch):
    """Live dispatch supplies the selected preset, requested size, camera index and cap flag."""
    run_live = Mock(spec=live.run_live)  # Match the dispatch arguments independent of spelling as keywords.
    monkeypatch.setattr(live, "run_live", run_live)
    monkeypatch.setattr(cli, "run_live", run_live, raising=False)
    args = ["live", "--camera-index", "2", "--preset", "amd", "--width", "640", "--height", "480",
            "--denoise", "bilateral", "--no-cap"]
    assert cli.main(args) == 0
    expected = replace(get_preset("amd"), name="custom", denoise="bilateral")
    run_live.assert_called_once_with(camera_index=2, preset=expected, width=640, height=480, cap_to_requested=False)


def test_package_entry_point_leaves_ocr_unimported_without_a_request(tmp_path, clean_card_bgr):
    """Run the package as __main__ with the OCR module unavailable and check its exit and report."""
    source = tmp_path / "source.png"  # Run a real photo command with synthetic inputs only.
    _write_png(source, clean_card_bgr)
    target = tmp_path / "target.png"
    root = Path(__file__).resolve().parents[2]  # Standalone process needs both source and eval import roots.
    script = (
        "import runpy, sys\n"
        "sys.path[:0] = sys.argv[1:3]\n"
        "sys.argv = ['findsee.mode2', *sys.argv[3:]]\n"
        "sys.modules['eval.ocr'] = None\n"
        "runpy.run_module('findsee.mode2', run_name='__main__', alter_sys=True)\n"
        "raise AssertionError('Mode 2 entry point returned without SystemExit')\n"
    )  # Intercept OCR imports before the package loads and require the wrapper to exit through SystemExit.
    completed = subprocess.run(
        [sys.executable, "-B", "-c", script, str(root / "src"), str(root),
         "photo", "--input", str(source), "--output", str(target), "--preset", "cataract"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    report = json.loads(completed.stdout.decode("ascii"))
    assert report["ocr_text"] is None and report["disclaimer_included"] is False
    assert target.is_file()


def test_photo_refuses_in_place_overwrite_existing_file_and_unignored_raw_derived_output(
    tmp_path, clean_card_bgr, monkeypatch
):
    """Photo writer refuses same-path overwrite, existing output, and tracked derived raw outputs (A-007, A-016)."""
    import findsee.config as cfg

    source = tmp_path / "source.png"
    _write_png(source, clean_card_bgr)
    orig_bytes = source.read_bytes()

    with pytest.raises(ValueError, match="differ from input_path"):
        cli.enhance_image_file(source, source, "cataract")
    assert source.read_bytes() == orig_bytes

    occupied = tmp_path / "occupied.png"
    occupied.write_bytes(b"keep-me")
    with pytest.raises(FileExistsError):
        cli.enhance_image_file(source, occupied, "cataract")
    assert occupied.read_bytes() == b"keep-me"

    # Non-ignored outputs derived from data/raw/ must be blocked; data/private/ is allowed.
    repo = tmp_path / "repo"
    (repo / ".gitignore").parent.mkdir(parents=True)
    (repo / ".gitignore").write_text("data/raw/\ndata/private/\n", encoding="utf-8")
    raw_in = repo / "data" / "raw" / "s01" / "card.png"
    raw_in.parent.mkdir(parents=True)
    _write_png(raw_in, clean_card_bgr)
    monkeypatch.setattr(cfg, "REPO_ROOT", repo)
    monkeypatch.setattr(cfg, "RAW_DATA_DIR", repo / "data" / "raw")

    unsafe_out = repo / "work" / "evidence" / "card.png"
    with pytest.raises(ValueError, match="ignored"):
        cli.enhance_image_file(raw_in, unsafe_out, "cataract")
    assert not unsafe_out.exists()

    safe_out = repo / "data" / "private" / "card.png"
    cli.enhance_image_file(raw_in, safe_out, "cataract")
    assert safe_out.is_file()

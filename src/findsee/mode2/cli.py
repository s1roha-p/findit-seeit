"""Mode 2 command-line interface (Part C): photo enhancement and live magnifier launcher.

Contract: ``work/gemini-main/C-20261129T1830Z-gemini-4c2a/LANES.md`` section 1.2.

Public API:
- ``build_preset_from_args(preset, *, zoom, clahe_clip, sharpen_amount, display, denoise, blue_gain, name)``
- ``enhance_image_file(input_path, output_path, preset, *, ocr_lang, ocr_backend, include_disclaimer)``
- ``main(argv=None) -> int``: subcommands ``photo`` and ``live`` (also runnable via ``python -m findsee.mode2``).

Medication safety (``docs/project/DATA_POLICY.md``): when OCR is requested, recognized text is formatted
through ``findsee.mode2.safety.format_ocr_output`` with the medication disclaimer enabled by default.
OCR (``eval.ocr.read_text``) is imported lazily only when ``ocr_lang`` or ``ocr_backend`` is provided.
"""

from __future__ import annotations

import argparse  # CLI subcommand and option parsing.
from collections.abc import Callable  # Type annotation for optional injected OCR backend.
import dataclasses  # dataclasses.replace for validated denoise/blue_gain overrides.
import json  # Strict ASCII JSON stdout serialization for the photo subcommand.
from pathlib import Path  # Cross-platform path handling and UTF-8 / binary I/O.

import cv2  # Image decode/encode (cv2.imdecode, cv2.imencode).
import numpy as np  # Byte buffer reads (np.fromfile) and BGR uint8 image arrays.

from findsee.config import ensure_safe_derived_output  # Block non-ignored outputs derived from raw data.
from findsee.mode2.live import run_live  # Interactive live camera magnifier entry point.
from findsee.mode2.pipeline import enhance  # Mode 2 image enhancement pipeline.
from findsee.mode2.presets import get_preset, make_custom  # Named preset lookup and slider builder.
from findsee.mode2.safety import format_ocr_output  # Medication safety disclaimer formatter.
from findsee.types import Preset  # Frozen validated preset dataclass.

# Public API exported by ``from findsee.mode2.cli import *``.
__all__ = ["build_preset_from_args", "enhance_image_file", "main"]

# Default PP-OCR language code when --ocr is requested without an explicit --ocr-lang.
_DEFAULT_OCR_LANG: str = "chinese_cht"


def _resolve_preset(preset: Preset | str) -> Preset:
    """Resolve a ``Preset`` instance or named preset key into a validated ``Preset``.

    Args:
        preset: ``Preset`` instance (returned as-is) or registered preset name ``str``.

    Returns:
        The resolved ``Preset``.

    Raises:
        KeyError: ``preset`` is an unknown preset name string.
        TypeError: ``preset`` is neither a ``Preset`` nor a ``str``.
    """
    # Look up named presets via get_preset (unknown names raise KeyError listing known keys).
    if isinstance(preset, str):
        return get_preset(preset)
    # Keep already-validated Preset instances untouched.
    if isinstance(preset, Preset):
        return preset
    # Reject invalid types cleanly as TypeError.
    raise TypeError(f"preset must be a Preset or a preset name (str); got {type(preset).__name__}")


def build_preset_from_args(
    preset: Preset | str,
    *,
    zoom: float | None = None,
    clahe_clip: float | None = None,
    sharpen_amount: float | None = None,
    display: str | None = None,
    denoise: str | None = None,
    blue_gain: float | None = None,
    name: str = "custom",
) -> Preset:
    """Build a ``Preset`` from a base preset and optional CLI override arguments.

    When all six override parameters are ``None``, returns the resolved base ``Preset`` unchanged
    (preserving its original ``name``). Otherwise builds a new unregistered ``Preset`` via
    ``make_custom`` and applies any non-``None`` ``denoise`` or ``blue_gain`` via ``dataclasses.replace``.

    Args:
        preset: base ``Preset`` or registered preset name (e.g. ``"cataract"``, ``"amd"``).
        zoom: optional magnification override (``float >= 1.0``).
        clahe_clip: optional CLAHE clip limit override (``float > 0``).
        sharpen_amount: optional unsharp-mask amount override (``float >= 0``).
        display: optional display mode override (``"plain"``, ``"binary_dark"``, ``"color_precomp"``).
        denoise: optional denoiser override (``"none"``, ``"median"``, ``"bilateral"``, ``"nlm"``).
        blue_gain: optional blue-channel gain override (``float >= 1.0``).
        name: name assigned to the customized preset when at least one override is set (default ``"custom"``).

    Returns:
        Resolved base ``Preset`` (when no overrides are given) or a new validated ``Preset``.

    Raises:
        KeyError: ``preset`` is an unknown preset name.
        TypeError: ``preset`` is neither a ``Preset`` nor a ``str``.
        ValueError: any override or ``name`` violates ``Preset`` validation rules.
    """
    # Resolve base preset first so invalid names/types fail immediately.
    base = _resolve_preset(preset)
    # No overrides provided: return the resolved preset unchanged, preserving its original name.
    if (
        zoom is None
        and clahe_clip is None
        and sharpen_amount is None
        and display is None
        and denoise is None
        and blue_gain is None
    ):
        return base

    # Build the customized preset with the four standard slider overrides and custom name.
    custom = make_custom(
        base,
        zoom=zoom,
        clahe_clip=clahe_clip,
        sharpen_amount=sharpen_amount,
        display=display,
        name=name,
    )
    # Apply optional denoise / blue_gain overrides via dataclasses.replace (re-runs Preset.__post_init__).
    extra_changes: dict[str, object] = {}
    if denoise is not None:
        extra_changes["denoise"] = denoise
    if blue_gain is not None:
        extra_changes["blue_gain"] = blue_gain
    if extra_changes:
        custom = dataclasses.replace(custom, **extra_changes)
    return custom


def enhance_image_file(
    input_path: Path | str,
    output_path: Path | str,
    preset: Preset | str,
    *,
    ocr_lang: str | None = None,
    ocr_backend: Callable[[np.ndarray], str] | None = None,
    include_disclaimer: bool = True,
) -> dict[str, object]:
    """Enhance an image file on disk with Mode 2, save the result, and optionally run OCR.

    Decodes Unicode-safe file paths via ``np.fromfile`` + ``cv2.imdecode``, applies ``enhance()``,
    verifies output encoding via ``cv2.imencode`` before creating output parent directories, and writes
    the encoded bytes to ``output_path``. Lazily imports ``eval.ocr.read_text`` only when ``ocr_lang``
    or ``ocr_backend`` is provided.

    Args:
        input_path: path to an existing input image file.
        output_path: destination path for the enhanced image file (extension selects format; defaults to ``.png``).
        preset: ``Preset`` instance or registered preset name.
        ocr_lang: optional PP-OCR language code; passing any non-``None`` string enables OCR.
        ocr_backend: optional callable ``(image: np.ndarray) -> str``; passing a backend enables OCR.
        include_disclaimer: whether to attach the medication safety disclaimer to OCR text (``bool``, default ``True``).

    Returns:
        Dictionary with keys ``"input"``, ``"output"``, ``"preset"``, ``"shape"`` (``[H, W, 3]``),
        ``"ocr_text"`` (formatted string or ``None``), and ``"disclaimer_included"`` (``bool``).

    Raises:
        TypeError: ``include_disclaimer`` is not a ``bool``, or ``preset`` is neither ``Preset`` nor ``str``.
        KeyError: ``preset`` is an unknown preset name.
        FileNotFoundError: ``input_path`` does not exist as a file.
        ValueError: ``input_path`` is empty/undecodable, image fails ``enhance()`` validation, or
            ``output_path`` extension cannot be encoded by OpenCV.
    """
    # Validate include_disclaimer strictly as bool (reject ints like 0/1 or None).
    if not isinstance(include_disclaimer, bool):
        raise TypeError(
            f"include_disclaimer must be a bool; got {type(include_disclaimer).__name__}"
        )
    # Resolve preset before any filesystem reads so typos fail fast.
    resolved = _resolve_preset(preset)

    # Normalize input and output paths via pathlib for cross-platform safety.
    in_path = Path(input_path)
    out_path = Path(output_path)

    # Fail fast with FileNotFoundError when the input file does not exist.
    if not in_path.is_file():
        raise FileNotFoundError(f"input image file not found: {in_path}")

    # Refuse in-place replacement, non-ignored derived raw outputs, and silent overwrites (A-007, A-016).
    if in_path.resolve() == out_path.resolve():
        raise ValueError(f"output_path must differ from input_path: {out_path}")
    ensure_safe_derived_output(in_path, out_path)
    if out_path.exists() or out_path.is_symlink():
        raise FileExistsError(f"output image already exists: {out_path}")

    # Read raw bytes via np.fromfile (handles Unicode paths on Windows) and decode as BGR uint8.
    try:
        encoded_in = np.fromfile(str(in_path), dtype=np.uint8)
        if encoded_in.size == 0:
            raise ValueError(f"input image file is empty: {in_path}")
        image = cv2.imdecode(encoded_in, cv2.IMREAD_COLOR)
    except (OSError, cv2.error) as exc:
        raise ValueError(f"could not read or decode input image {in_path}: {exc}") from exc
    if image is None or image.size == 0:
        raise ValueError(f"could not decode input image: {in_path}")

    # Run deterministic Mode 2 enhancement pipeline (returns new BGR uint8 array of shape (H, W, 3)).
    enhanced = enhance(image, resolved)

    # Verify output extension encodes cleanly BEFORE creating parent directories or writing any file.
    ext = out_path.suffix or ".png"
    try:
        ok_enc, encoded_out = cv2.imencode(ext, enhanced)
    except cv2.error as exc:
        raise ValueError(f"OpenCV cannot encode output extension {ext!r}: {exc}") from exc
    if not ok_enc or encoded_out is None or encoded_out.size == 0:
        raise ValueError(f"OpenCV failed to encode output image with extension {ext!r}")

    # Create parent directories only after encoding succeeds, then write exclusively (A-016).
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("xb") as out_fh:
        out_fh.write(encoded_out.tobytes())

    # Run optional OCR lazily only when caller explicitly requested a language or injected a backend.
    run_ocr = (ocr_lang is not None) or (ocr_backend is not None)
    if run_ocr:
        # Lazy import keeps CLI startup and non-OCR paths free of OCR dependencies.
        from eval.ocr import read_text

        # Execute OCR on the enhanced BGR uint8 image (defaulting language to Traditional Chinese).
        raw_text = read_text(
            enhanced,
            lang=ocr_lang or _DEFAULT_OCR_LANG,
            backend=ocr_backend,
        )
        # Format OCR output through the Mode 2 medication safety disclaimer helper.
        formatted_text: str | None = format_ocr_output(
            raw_text,
            include_disclaimer=include_disclaimer,
        )
    else:
        formatted_text = None

    # Return JSON-serializable summary dict matching LANES.md section 1.2.
    return {
        "input": str(in_path),
        "output": str(out_path),
        "preset": resolved.name,
        "shape": list(enhanced.shape),
        "ocr_text": formatted_text,
        "disclaimer_included": bool(run_ocr and include_disclaimer),
    }


def _add_preset_override_arguments(subparser: argparse.ArgumentParser) -> None:
    """Register shared preset selection and override CLI arguments on ``subparser``.

    Args:
        subparser: target subcommand parser (``photo`` or ``live``).
    """
    # Base preset selection (defaults to "cataract").
    subparser.add_argument(
        "--preset",
        type=str,
        default="cataract",
        help="Base preset name (default: cataract).",
    )
    # Optional magnification override (float >= 1.0).
    subparser.add_argument("--zoom", type=float, default=None, help="Magnification override (>= 1.0).")
    # Optional CLAHE clip limit override (float > 0).
    subparser.add_argument("--clahe-clip", type=float, default=None, help="CLAHE clip limit override (> 0).")
    # Optional unsharp-mask amount override (float >= 0).
    subparser.add_argument("--sharpen", type=float, default=None, help="Unsharp-mask amount override (>= 0).")
    # Optional display mode override ("plain", "binary_dark", "color_precomp").
    subparser.add_argument("--display", type=str, default=None, help="Display mode override.")
    # Optional denoiser override ("none", "median", "bilateral", "nlm").
    subparser.add_argument("--denoise", type=str, default=None, help="Denoise method override.")
    # Optional blue-channel gain override (float >= 1.0).
    subparser.add_argument("--blue-gain", type=float, default=None, help="Blue-channel gain override (>= 1.0).")


def _build_parser() -> argparse.ArgumentParser:
    """Create the top-level Mode 2 CLI argument parser with ``photo`` and ``live`` subcommands.

    Returns:
        Configured ``argparse.ArgumentParser`` instance.
    """
    parser = argparse.ArgumentParser(
        prog="findsee.mode2",
        description="FindSee Mode 2 (smart magnifier) photo enhancement and live camera CLI.",
    )
    # Require explicit selection of either "photo" or "live".
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcommand 1: enhance a still photo file on disk (with optional OCR).
    photo_parser = subparsers.add_parser("photo", help="Enhance a still image file and optionally run OCR.")
    photo_parser.add_argument("--input", type=Path, required=True, help="Path to input image file.")
    photo_parser.add_argument("--output", type=Path, required=True, help="Path to output enhanced image file.")
    _add_preset_override_arguments(photo_parser)
    photo_parser.add_argument(
        "--ocr",
        action="store_true",
        help="Run OCR on the enhanced image using --ocr-lang (default: chinese_cht).",
    )
    photo_parser.add_argument(
        "--ocr-lang",
        type=str,
        default=None,
        help="PP-OCR language code (implies --ocr when specified).",
    )
    photo_parser.add_argument(
        "--no-disclaimer",
        action="store_true",
        help="Omit the medication safety disclaimer from OCR text output.",
    )

    # Subcommand 2: launch the interactive live camera magnifier window.
    live_parser = subparsers.add_parser("live", help="Run the interactive live camera magnifier.")
    live_parser.add_argument("--camera-index", type=int, default=0, help="OpenCV camera index (default: 0).")
    live_parser.add_argument("--width", type=int, default=1280, help="Requested frame width in pixels (default: 1280).")
    live_parser.add_argument("--height", type=int, default=720, help="Requested frame height in pixels (default: 720).")
    _add_preset_override_arguments(live_parser)
    live_parser.add_argument(
        "--no-cap",
        action="store_true",
        help="Disable resolution capping to --width x --height in the live loop.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """Execute the Mode 2 CLI (``photo`` or ``live`` subcommand).

    Args:
        argv: optional argument list (excluding program name); defaults to ``sys.argv[1:]``.

    Returns:
        Exit code ``0`` on success.
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    # Build the effective Preset from base name and any provided CLI overrides.
    built = build_preset_from_args(
        args.preset,
        zoom=args.zoom,
        clahe_clip=args.clahe_clip,
        sharpen_amount=args.sharpen,
        display=args.display,
        denoise=args.denoise,
        blue_gain=args.blue_gain,
    )

    if args.command == "photo":
        # Enable OCR when --ocr or --ocr-lang is specified; default language is chinese_cht.
        effective_ocr_lang: str | None = (
            (args.ocr_lang or _DEFAULT_OCR_LANG) if (args.ocr or args.ocr_lang is not None) else None
        )
        # Enhance the photo file and optionally run OCR with disclaimer control.
        result = enhance_image_file(
            args.input,
            args.output,
            built,
            ocr_lang=effective_ocr_lang,
            include_disclaimer=not args.no_disclaimer,
        )
        # Print ASCII-safe JSON summary to stdout (safe on legacy console encodings).
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        return 0

    if args.command == "live":
        # Launch the interactive live camera loop with the resolved preset and cap setting.
        run_live(
            camera_index=args.camera_index,
            preset=built,
            width=args.width,
            height=args.height,
            cap_to_requested=not args.no_cap,
        )
        return 0

    # Defensive guard for unexpected subcommand values.
    parser.error(f"unknown command: {args.command!r}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

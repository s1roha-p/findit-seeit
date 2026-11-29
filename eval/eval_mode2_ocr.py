"""Measure Mode 2 OCR error rates through three simulated-vision protocol arms."""

from __future__ import annotations  # Defer annotations until callers inspect them.

import argparse  # Parse and validate CLI options.
import csv  # Read UTF-8 manifest rows by column name.
import json  # Serialize the result summary to stdout.
import platform  # Record platform, CPU architecture and Python version.
import shlex  # Quote the invocation as a single readable command string.
import subprocess  # Read the revision for explicitly requested records.
import sys  # Set script import paths and capture the CLI arguments.
from collections.abc import Callable, Sequence  # Describe backend and ordered row inputs.
from dataclasses import asdict, replace  # Serialize and copy frozen preset settings.
from pathlib import Path  # Resolve manifest paths without assuming platform separators.
from statistics import median  # Aggregate available CERs for each arm.

import cv2  # Decode encoded images as BGR and identify the OpenCV version.
import numpy as np  # Read encoded byte buffers from Unicode paths.

# Anchor standalone imports and the default manifest at the repository root.
REPO_ROOT = Path(__file__).resolve().parents[1]
# Add the source package and local eval package without duplicating search entries.
for search_path in (str(REPO_ROOT / "src"), str(REPO_ROOT)):
    # The test runner may already have registered either directory.
    if search_path not in sys.path:
        sys.path.insert(0, search_path)  # Put the local directory before installed packages.

from eval.ocr import (  # Public OCR adapter, including fixed engine and language defaults.
    DEFAULT_OCR_LANG,  # Default language for the selected OCR engine.
    OCR_ENGINE_NAME,  # Distribution name for optional engine version metadata.
    compute_cer,  # Compute whitespace-normalized character error rate.
    get_ocr_engine_spec,  # Identify the engine and its language setting.
    read_text,  # Run real OCR or route an image to the injected backend.
)
from eval.records import file_sha256, make_record_id, write_record  # Public record helpers.
from eval.simulate import DEFAULT_PARAMS_VERSION, SUPPORTED_CONDITIONS, simulate  # Versioned simulation API.
from findsee.mode2.pipeline import enhance  # Apply the chosen Mode 2 settings to the original.
from findsee.mode2.presets import PRESETS, get_preset  # Resolve CLI choices and named presets.
from findsee.types import Preset  # Type for a frozen, validated custom preset.

# The protocol's split file is also the default OCR manifest when it has the OCR columns.
DEFAULT_MANIFEST = REPO_ROOT / "data" / "manifests" / "split.csv"
# Session splits supported by the manifest and CLI.
SPLITS = ("dev", "test")
# Validation choices and summary order for the three labeled text-size groups.
SIZE_BANDS = ("small", "medium", "large")
# Require the protocol fields that the evaluator uses; allow extra labels.
MANIFEST_FIELDS = ("file", "session", "split", "sha256", "size_band", "ground_truth")
# These metric keys identify the three arms in protocol order.
CER_FIELDS = ("cer_original", "cer_original_sim", "cer_enhanced_sim")
# The default comparison holds all other preset parameters fixed.
DEFAULT_DENOISERS = ("median", "bilateral", "nlm")


def load_manifest(
    manifest_path: Path | str,  # UTF-8 CSV path.
    *,
    split: str,  # Development or held-out test subset.
    base_dir: Path | str | None = None,  # Explicit image root for relative entries.
    verify_hashes: bool = True,  # Compare selected file bytes to the manifest digests.
) -> list[dict[str, str]]:
    """Read and validate the requested split and attach absolute image paths."""
    # Reject invalid split selectors even when the CSV contains no rows.
    if split not in SPLITS:
        raise ValueError(f"Unknown split {split!r}; expected one of {SPLITS}")
    # Normalize either accepted path type before opening the UTF-8 manifest.
    manifest = Path(manifest_path)
    # An explicit base controls relative paths. The default starts beside the CSV.
    image_base = Path(base_dir) if base_dir is not None else manifest.parent
    # Keep only selected, validated rows in their original order.
    rows = []
    # Preserve quoted multiline text and portable CSV newline handling.
    with manifest.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)  # Map each CSV row by header.
        missing = set(MANIFEST_FIELDS).difference(reader.fieldnames or ())  # Required headers absent.
        if missing:
            raise ValueError(f"Manifest {manifest} is missing columns: {', '.join(sorted(missing))}")
        # Other splits need no image reads or validation for this evaluation.
        for row in reader:
            if row["split"] != split:
                continue
            # Reject truncated selected rows, while allowing empty ground truth.
            if any(row[field] is None for field in MANIFEST_FIELDS):
                raise ValueError(f"Incomplete manifest row at line {reader.line_num} in {manifest}")
            # Only labeled font-size bands participate in the protocol summaries.
            if row["size_band"] not in SIZE_BANDS:
                raise ValueError(f"Invalid size band {row['size_band']!r} for {row['file']!r}")
            # Interpret the file label using the host's path syntax.
            file_path = Path(row["file"])
            # Path joining keeps absolute file entries and anchors relative ones.
            image_path = image_base / file_path
            # The default lookup also supports repo-relative paths used in split.csv.
            if base_dir is None and not file_path.is_absolute() and not image_path.is_file():
                image_path = REPO_ROOT / file_path
            # Validate existence even when hash checks are explicitly disabled.
            if not image_path.is_file():
                raise FileNotFoundError(f"Manifest image not found: {row['file']!r} (from {manifest})")
            # Digests are checked only for selected rows and only on request.
            if verify_hashes and file_sha256(image_path) != row["sha256"]:
                raise ValueError(f"SHA-256 mismatch for manifest image {row['file']!r}")
            # Retain named CSV values, including optional labels supplied by the caller.
            selected = {field: value for field, value in row.items() if field is not None and value is not None}
            # Attach the absolute location used by the evaluator for decoding.
            selected["resolved_path"] = str(image_path.resolve())
            rows.append(selected)
    # Return one row per selected photo.
    return rows


def _decode_image(path: str) -> np.ndarray:
    """Decode an image at a Unicode path as an OpenCV BGR uint8 frame."""
    # Open the path through NumPy so OpenCV receives encoded bytes, regardless of filename.
    try:
        encoded = np.fromfile(path, dtype=np.uint8)  # Flat buffer of compressed bytes.
        # OpenCV requires a non-empty input buffer.
        if encoded.size == 0:
            raise ValueError(f"Empty image file: {path}")
        image = cv2.imdecode(encoded, cv2.IMREAD_COLOR)  # H x W x 3, BGR.
    except (OSError, cv2.error) as error:
        # Normalize missing/unreadable files and decoder errors for API callers.
        raise ValueError(f"Could not read or decode image: {path}") from error
    # Unsupported formats can return None without raising an exception.
    if image is None or image.size == 0:
        raise ValueError(f"Could not decode image: {path}")
    return image  # Preserve the original frame for the three arms.


def _summarize(items: Sequence[dict[str, object]]) -> dict[str, object]:
    """Summarize per-arm CERs and the share of strict gains over defined pairs."""
    summary: dict[str, object] = {"n": len(items)}  # Count all items, including undefined CERs.
    # Each arm gets its own median over its available observations.
    for field in CER_FIELDS:
        values = [item[field] for item in items if item[field] is not None]  # Defined CERs only.
        summary[field] = median(values) if values else None
    # Both True and False are valid paired outcomes; None is an undefined pair.
    paired = [item["improved"] for item in items if item["improved"] is not None]
    summary["improved_share"] = paired.count(True) / len(paired) if paired else None
    return summary  # Overall and per-band summaries share the same fields.


def _evaluate_presets(
    rows: Sequence[dict[str, str]],  # Selected manifest rows with resolved image paths.
    variants: dict[str, Preset],  # Ordered result keys and their effective settings.
    *,
    condition: str,  # Vision condition to simulate for both degraded arms.
    simulate_version: str,  # Version held fixed across arms and variants.
    ocr_lang: str,  # Language held fixed across arms and variants.
    ocr_backend: Callable[[np.ndarray], str] | None,  # Optional fake OCR for tests.
) -> dict[str, dict[str, object]]:
    """Share two baseline CERs per row and score one enhanced arm per variant."""
    # Report the OCR engine and language even for an empty selection.
    engine = get_ocr_engine_spec(ocr_lang)
    # Keep metric lists in variant order without retaining decoded images between rows.
    items_by_variant: dict[str, list[dict[str, object]]] = {method: [] for method in variants}
    # Decode and score both shared baseline arms before trying each variant on this row.
    for row in rows:
        original = _decode_image(row["resolved_path"])  # Shared input, BGR uint8.
        reference = row["ground_truth"]  # Used locally for CER calculation.
        # Measure unmodified image legibility as the first arm.
        original_cer = compute_cer(reference, read_text(original, lang=ocr_lang, backend=ocr_backend))
        # Simulate the original as the degraded baseline.
        original_sim = simulate(original, condition, simulate_version)
        # Score that baseline with the same OCR settings as the original.
        original_sim_cer = compute_cer(reference, read_text(original_sim, lang=ocr_lang, backend=ocr_backend))
        # Only the enhanced arm varies with the preset. Append in manifest order for each variant.
        for method, chosen in variants.items():
            # Enhance the original before simulating the vision condition.
            enhanced_sim = simulate(enhance(original, chosen), condition, simulate_version)
            # Score the degraded enhancement under the paired condition and version.
            enhanced_sim_cer = compute_cer(reference, read_text(enhanced_sim, lang=ocr_lang, backend=ocr_backend))
            # A tie counts as a paired result without an improvement.
            improved = None
            if enhanced_sim_cer is not None and original_sim_cer is not None:
                improved = enhanced_sim_cer < original_sim_cer
            # Use the manifest label in output and keep ground truth and OCR text local.
            items_by_variant[method].append({
                "file": row["file"],  # Original manifest file label.
                "size_band": row["size_band"],  # Labeled font-size group.
                "cer_original": original_cer,  # Cached CER for the original frame.
                "cer_original_sim": original_sim_cer,  # Cached CER for the degraded original.
                "cer_enhanced_sim": enhanced_sim_cer,  # CER specific to this variant.
                "improved": improved,  # Strict gain or undefined pair.
            })
    # Preserve variant keys and the standalone result layout, including empty selections.
    return {
        method: _preset_result(items, variants[method].name, condition, simulate_version, engine)
        for method, items in items_by_variant.items()
    }


def _preset_result(
    items: list[dict[str, object]],  # Per-row CERs and labels for one variant.
    preset_name: str,  # Standard name or the custom preset's own label.
    condition: str,  # Simulated vision condition.
    simulate_version: str,  # Frozen simulation parameter version.
    engine: str,  # OCR engine and language identifier.
) -> dict[str, object]:
    """Package the overall and per-band CERs in the public result schema."""
    # Allocate one summary slot per labeled text-size group.
    by_size_band = {}
    for band in SIZE_BANDS:
        # Select all matching items, even when a CER was undefined.
        group = [item for item in items if item["size_band"] == band]
        # A group without input rows is null. Populated groups retain n.
        by_size_band[band] = _summarize(group) if group else None
    # Return the run identity alongside the aggregate and per-photo outcomes.
    return {
        "preset": preset_name,  # Standard name or the custom preset's own label.
        "condition": condition,  # Simulated vision condition.
        "simulate_version": simulate_version,  # Frozen simulation parameter version.
        "ocr_engine": engine,  # Engine and language identifier.
        **_summarize(items),  # Overall sample size, medians and paired share.
        "by_size_band": by_size_band,  # Fixed set of font-size groups.
        "per_item": items,  # Per-photo metrics, in manifest order.
    }


def evaluate_preset(
    rows: Sequence[dict[str, str]],  # Selected manifest rows with resolved image paths.
    *,
    condition: str,  # Vision condition to simulate for both degraded arms.
    preset: Preset | str,  # Frozen settings or a registered preset name.
    simulate_version: str = DEFAULT_PARAMS_VERSION,  # Version held fixed across arms.
    ocr_lang: str = DEFAULT_OCR_LANG,  # Language held fixed across arms.
    ocr_backend: Callable[[np.ndarray], str] | None = None,  # Optional fake OCR for tests.
) -> dict[str, object]:
    """Evaluate the three OCR arms in order and return per-item and grouped CERs."""
    # Resolve the frozen preset once before processing the image rows.
    chosen = get_preset(preset) if isinstance(preset, str) else preset
    # A single variant preserves the original, simulated, enhanced-simulated call order.
    return _evaluate_presets(
        rows,  # Keep manifest ordering.
        {"standalone": chosen},  # Private result key avoids depending on the preset label.
        condition=condition,  # Simulate the same condition in both degraded arms.
        simulate_version=simulate_version,  # Apply the same parameters to both simulations.
        ocr_lang=ocr_lang,  # Use one language setting for all three arms.
        ocr_backend=ocr_backend,  # Pass through the optional injected backend.
    )["standalone"]


def compare_denoisers(
    rows: Sequence[dict[str, str]],  # Shared manifest split for all variants.
    *,
    condition: str,  # Shared simulated condition.
    base_preset: Preset | str,  # Settings to keep fixed apart from denoising.
    denoisers: Sequence[str] = DEFAULT_DENOISERS,  # Ordered variant names.
    simulate_version: str = DEFAULT_PARAMS_VERSION,  # Shared simulation version.
    ocr_lang: str = DEFAULT_OCR_LANG,  # Shared recognition language.
    ocr_backend: Callable[[np.ndarray], str] | None = None,  # Shared optional OCR backend.
) -> dict[str, dict[str, object]]:
    """Compare denoisers with shared baseline OCR scores for each manifest row."""
    # A comparison must specify at least one candidate.
    if not denoisers:
        raise ValueError("Specify at least one denoiser")
    # Resolve the shared preset once from a name or frozen custom settings.
    base = get_preset(base_preset) if isinstance(base_preset, str) else base_preset
    # Validate every replacement before starting any OCR calls.
    variants = {method: replace(base, denoise=method) for method in denoisers}
    # Reuse the baseline scores within each row, independent of the denoiser.
    return _evaluate_presets(
        rows,  # Common photo rows and labels.
        variants,  # Frozen preset copies keyed by denoiser.
        condition=condition,  # Common vision condition.
        simulate_version=simulate_version,  # Common version.
        ocr_lang=ocr_lang,  # Common language.
        ocr_backend=ocr_backend,  # Common optional OCR backend.
    )


def _git_revision() -> str:
    """Read the current code revision for an opted-in result record."""
    # A source archive or machine without Git still gets a nonempty revision field.
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"],  # Read only the current commit identifier.
            cwd=REPO_ROOT,  # Query this checkout regardless of launch directory.
            capture_output=True,  # Keep stdout reserved for the final JSON object.
            text=True,  # Decode the commit ID as text.
            check=True,  # Detect a failed repository query.
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"  # Revision unavailable.
    return revision or "unknown"  # Also handle an empty successful response.


def main(
    argv: list[str] | None = None,  # Script arguments, excluding the script name.
    *,
    ocr_backend: Callable[[np.ndarray], str] | None = None,  # Inject recognition for tests.
    results_dir: Path | str | None = None,  # Optional directory for an opted-in record.
) -> int:
    """Evaluate a manifest split, print ASCII JSON, and optionally save one record."""
    # Define the protocol's CLI interface without reading data.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)  # Split CSV.
    parser.add_argument("--split", required=True, choices=SPLITS)  # Dataset subset.
    parser.add_argument("--condition", required=True, choices=SUPPORTED_CONDITIONS)  # Simulated vision.
    parser.add_argument("--preset", choices=tuple(PRESETS))  # Defaults to the condition after parsing.
    parser.add_argument("--denoisers")  # Optional comma-delimited comparison variants.
    parser.add_argument("--simulate-version", default=DEFAULT_PARAMS_VERSION)  # Simulation parameters.
    parser.add_argument("--ocr-lang", default=DEFAULT_OCR_LANG)  # Recognition language.
    parser.add_argument("--tier", choices=("E0", "E1", "E2"), default="E1")  # Evidence tier.
    parser.add_argument("--write-record", action="store_true")  # Explicitly permit a record write.
    parser.add_argument("--no-verify-hashes", action="store_true")  # Omit image digest checks.
    arguments = sys.argv[1:] if argv is None else argv  # Capture the invocation for record metadata.
    args = parser.parse_args(arguments)  # Parse before reading the manifest or contacting OCR.
    # E2 requires a verified held-out split regardless of whether a record will be written.
    if args.tier == "E2" and (args.split != "test" or args.no_verify_hashes):
        parser.error("E2 requires --split test and image hash verification")
    # The selected condition sets the default preset.
    preset = get_preset(args.preset or args.condition)
    # Reuse identical simulation and OCR settings in either route.
    options = {
        "condition": args.condition,  # Simulated vision condition.
        "simulate_version": args.simulate_version,  # Version used in both simulated arms.
        "ocr_lang": args.ocr_lang,  # Recognition language.
        "ocr_backend": ocr_backend,  # Optional recognition override.
    }
    # Capture the manifest hash before evaluation when record metadata will need it.
    manifest_hash = file_sha256(args.manifest) if args.write_record else None
    # Load and verify this split before decoding any images.
    rows = load_manifest(args.manifest, split=args.split, verify_hashes=not args.no_verify_hashes)
    # Evaluate one fixed preset by default or compare the requested denoisers.
    denoisers = None
    if args.denoisers is None:
        metrics = evaluate_preset(rows, preset=preset, **options)
    else:
        denoisers = [method.strip() for method in args.denoisers.split(",")]  # Trim CLI separators.
        metrics = compare_denoisers(rows, base_preset=preset, denoisers=denoisers, **options)
    # Stdout contains metrics in either mode and starts with no record ID.
    output = {"metrics": metrics, "record_id": None}
    if args.write_record:
        # Record optional OCR package metadata only if the real adapter was selected.
        from importlib.metadata import PackageNotFoundError, version

        backend_description = "injected OCR backend"  # Explicitly identify test or custom backends.
        if ocr_backend is None:
            try:
                backend_description = f"{OCR_ENGINE_NAME} {version(OCR_ENGINE_NAME)}"
            except PackageNotFoundError:
                backend_description = f"{OCR_ENGINE_NAME} (distribution version unavailable)"
        # Distinguish comparison records from single-preset runs in filenames.
        slug = f"mode2-ocr-{args.condition}"  # Condition is constrained to safe ID characters.
        if denoisers is not None:
            slug += "-denoisers"
        record_id = make_record_id("C", slug)  # Public helper supplies the UTC run stamp.
        # Count sessions for the evidence limitation without persisting session labels.
        session_count = len({row["session"] for row in rows})
        record = {
            "id": record_id,  # Timestamped identifier for the immutable record.
            "part": "C",  # Mode 2 project ownership.
            "tier": args.tier,  # Requested evidence tier after CLI validation.
            "git_commit": _git_revision(),  # Current checked-out revision or fallback.
            "machine": f"{platform.system()} {platform.machine()}, GPU not probed",  # OS and CPU architecture.
            "environment": (  # Active prefix label and versions of key runtime packages.
                f"{Path(sys.prefix).name}, Python {platform.python_version()}, "
                f"NumPy {np.__version__}, OpenCV {cv2.__version__}, {backend_description}"
            ),
            "dataset": {
                "manifest": str(args.manifest),  # Manifest used for this run.
                "manifest_sha256": manifest_hash,  # Digest of the input manifest.
                "split": args.split,  # Selected CSV subset.
                "n": len(rows),  # Number of photos in that subset.
            },
            "config": {
                "condition": args.condition,  # Simulated vision condition.
                "preset": preset.name,  # Base preset shared by all arms and variants.
                "preset_settings": asdict(preset),  # Frozen values used for reproducibility.
                "denoisers": denoisers,  # Requested replacements, if comparing.
                "simulate_version": args.simulate_version,  # Parameter table version.
                "ocr_engine": get_ocr_engine_spec(args.ocr_lang),  # Engine and language.
                "verify_hashes": not args.no_verify_hashes,  # Image integrity check status.
            },
            "metrics": metrics,  # Numeric aggregates and per-photo metrics without transcripts.
            "runs": 1,  # One invocation of the comparison or single-preset evaluation.
            "limitations": (  # Context for interpreting the measurements and undefined CERs.
                f"OCR is a proxy for legibility under simulated vision; {len(rows)} photos "
                f"from {session_count} sessions. CER is undefined for empty normalized references."
            ),
            "command": shlex.join(["python", "eval/eval_mode2_ocr.py", *arguments]),  # Invocation.
        }
        # The immutable writer owns record creation and collision handling.
        record_path = write_record(record, results_dir=results_dir)
        # Publish the ID and path only after the writer has succeeded.
        output.update(record_id=record_id, record_path=str(record_path))
    # ASCII escaping keeps filenames safe for consoles with legacy encodings.
    print(json.dumps(output, ensure_ascii=True, allow_nan=False))
    return 0  # A completed evaluation exits successfully.


# The CLI guard leaves module imports available for callers and tests.
if __name__ == "__main__":
    raise SystemExit(main())  # Forward main's status to the shell.

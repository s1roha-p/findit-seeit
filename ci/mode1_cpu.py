"""Measure offline Part A CPU inference on one checked-in E0 panel with Python 3.11+."""

import argparse
import hashlib
import json
import os
import platform
import sys
from contextlib import redirect_stdout
from importlib.metadata import version
from pathlib import Path
from time import perf_counter


def verify(folder: Path, weights: tuple) -> None:
    """Check every selected checkpoint before either framework can deserialize one."""
    for weight in weights:
        # Resolve the same manifest-relative name that the detector loads.
        path = folder / weight.relative
        if not path.is_file():
            raise FileNotFoundError(f"Missing local weight: {weight.relative}")
        # Stream even the large CLIP file so verification does not inflate peak RSS.
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != weight.sha256:
            raise ValueError(f"Weight hash mismatch: {weight.relative}")


def peak_rss() -> tuple[int | None, str | None]:
    """Return process lifetime high-water mark in bytes, including imports and setup."""
    try:
        if sys.platform == "win32":
            # Use the Windows peak working set only when psutil is already installed.
            import psutil

            return psutil.Process().memory_info().peak_wset, None
        # Darwin reports bytes directly, Linux reports KiB.
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak * (1 if sys.platform == "darwin" else 1024), None
    except (ImportError, AttributeError, OSError) as exc:
        # Never substitute an instantaneous sample for a missing peak.
        return None, f"Peak RSS unavailable: {exc}"


def measure(root: Path, args: argparse.Namespace) -> dict:
    """Measure loaded BGR frames at the app threshold, separate from the AP sweep."""
    # Disable package bootstrapping, online checks and CUDA before framework imports.
    os.environ.update(YOLO_AUTOINSTALL="False", YOLO_OFFLINE="True", CUDA_VISIBLE_DEVICES="")
    sys.path[:0] = [str(root / "src"), str(root)]  # Prefer the selected source and eval package.
    from findsee.config import DEFAULT_DETECTION_SCORE_THRESHOLD, MODELS_DIR
    from findsee.mode1.weights import MEDIUM_WORLD, WEIGHT_FILES

    # Reject accidental imports from an installed copy or another checkout.
    if MODELS_DIR != root / "models":
        raise ValueError("Model directory does not match --source")
    medium = args.model == "medium"  # Both sizes share the same local CLIP encoder.
    weights = (MEDIUM_WORLD if medium else WEIGHT_FILES[0], WEIGHT_FILES[1])
    verify(MODELS_DIR, weights)

    import numpy as np
    import torch
    from eval.eval_mode1_detect import _read_image, load_annotations
    from findsee.mode1.detect import Detector

    # Restrict evaluation to one public fixture manifest and verify each decoded frame.
    base = root / "tests/fixtures/mode1"
    manifest = (base / "web" if args.split == "web" else base) / "annotations.json"
    rows = load_annotations(manifest, image_root=root)
    if not rows or any(row["split"] != args.split for row in rows):
        raise ValueError("Fixture split mismatch")
    images = [_read_image(row) for row in rows]  # Decode once outside all timers.

    # Constructor time includes prompt setup but excludes imports and file validation.
    start = perf_counter()
    detector = Detector(medium=medium, rescue=True, fused=True, synonyms=True, download_weights=False)
    init_ms = (perf_counter() - start) * 1000
    # Warm every shape once before sampling the same ordered panel on each cycle.
    for image in images:
        detector.detect(image, detailed=args.detailed)
    samples = []  # Milliseconds per image, cycle-major order, no image I/O or persistence.
    for _ in range(args.cycles):
        for image in images:
            start = perf_counter()
            detector.detect(image, detailed=args.detailed)
            samples.append((perf_counter() - start) * 1000)

    # Capture process memory and active thread count after the last inference.
    rss, reason = peak_rss()
    return {
        # Record the effective app configuration and panel size separately from repeats.
        "tier": "E0", "device": "cpu", "model": args.model, "detailed": args.detailed,
        "ranking": "fused", "prompts": "synonyms", "threshold": DEFAULT_DETECTION_SCORE_THRESHOLD,
        "split": args.split, "images": len(images), "warmup": len(images),
        "cycles": args.cycles, "count": len(samples),
        # Hash the exact annotation manifest and identify both verified model files.
        "fixtures_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "weights_sha256": [weight.sha256 for weight in weights],
        "revision": os.environ.get("FINDSEE_REVISION", "unrecorded"),
        # Preserve the software and hardware context for comparisons within a host.
        "machine": platform.machine(), "os": platform.system(), "python": platform.python_version(),
        "torch": str(torch.__version__), "threads": torch.get_num_threads(),
        "torchvision": version("torchvision"), "ultralytics": version("ultralytics"),
        "numpy": np.__version__, "peak_rss_bytes": rss, "peak_rss_reason": reason,
        # Retain raw timings so percentiles can be independently recomputed.
        "init_ms": init_ms, "p50_ms": float(np.percentile(samples, 50)),
        "p90_ms": float(np.percentile(samples, 90)), "samples_ms": samples,
    }


def main() -> int:
    """Reserve exit 3 for absent Part A and stdout for one successful JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    # Default to this checkout, independent of the caller's current directory.
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1], metavar="DIR")
    parser.add_argument("--output", type=Path, metavar="FILE")  # Optional artifact copy.
    parser.add_argument("--model", choices=("small", "medium"), default="small")
    parser.add_argument("--detailed", action="store_true", help="Use the multi-scale scan")
    parser.add_argument("--split", choices=("synthetic", "web"), default="synthetic")
    parser.add_argument("--cycles", type=int, default=3, choices=range(1, 21))
    args = parser.parse_args()
    root = args.source.resolve()  # One absolute root for source, models and fixtures.
    if not (root / "src/findsee/mode1/detect.py").is_file():
        print("Part A detector absent; nothing measured", file=sys.stderr)
        return 3

    # Framework setup messages must never prefix the machine-readable stdout stream.
    with redirect_stdout(sys.stderr):
        report = measure(root, args)
    payload = json.dumps(report, ensure_ascii=True, allow_nan=False)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8", newline="")
    print(payload)
    return 0


if __name__ == "__main__":
    # Propagate the distinct skip status to callers.
    sys.exit(main())

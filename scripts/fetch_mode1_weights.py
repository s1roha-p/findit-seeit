"""Check what Mode 1 photo/video detection needs on a member's machine, and fetch missing weights.

``python -m findsee.app`` downloads missing Mode 1 weights itself on its first start
(``findsee.mode1.weights``). This script is the diagnostic: it checks the detector packages, verifies the
SHA-256 of weight files that already exist (the app only checks that they exist), and fetches missing ones
through the same verified download. ``--mode1 demo`` answers from built-in examples and has no upload
panel, so nothing uploaded can be detected there.

Usage (repository root, project environment active or ``conda run -n findsee --no-capture-output``)::

    python scripts/fetch_mode1_weights.py           # check packages and weights, download missing weights
    python scripts/fetch_mode1_weights.py --check   # check only, never download

Exit code 0 when everything Mode 1 needs is present and verified; 1 otherwise (each problem printed).
Packages are never installed here: the missing ones are printed with the install commands from
``docs/project/ENVIRONMENT.md``. Output is ASCII only.
"""

from __future__ import annotations  # Forward references in annotations.

import argparse  # --check flag.
import hashlib  # SHA-256 of existing weight files.
import importlib.util  # Package presence checks without importing heavy modules.
from pathlib import Path  # Portable paths.
import sys  # sys.path bootstrap and exit code.

# Repository root (``<root>/scripts/fetch_mode1_weights.py``); src/ first so the local package is used.
ROOT: Path = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from findsee.mode1 import weights  # noqa: E402  # Weight list and the verified download (no heavy imports).

# Import name -> what to install (docs/project/ENVIRONMENT.md "Mode 1 CPU detector").
PACKAGES: tuple[tuple[str, str], ...] = (
    ("torch", "torch==2.15.0 (CPU index, see ENVIRONMENT.md)"),
    ("torchvision", "torchvision==0.29.2 (CPU index)"),
    ("ultralytics", "ultralytics==8.4.235 (--no-deps)"),
    ("clip", "git+https://github.com/ultralytics/CLIP.git"),
)

CHUNK: int = 1 << 20  # Hash block size in bytes (1 MiB).


def models_dir() -> Path:
    """Weight root: ``<ROOT>/models`` (``config.MODELS_DIR``); a function so tests can move ``ROOT``."""
    return ROOT / "models"


def sha256_of(path: Path) -> str:
    """Return the hex SHA-256 of a file, read in 1 MiB blocks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _ascii(text: str) -> str:
    """Console-safe text (non-ASCII escaped)."""
    return text.encode("ascii", "backslashreplace").decode("ascii")


def main(argv: list[str] | None = None) -> int:
    """Check packages and weights; download missing weights unless ``--check``. Return 0 if all is ready."""
    parser = argparse.ArgumentParser(description="Check/fetch what Mode 1 detection needs.")
    parser.add_argument("--check", action="store_true", help="only check; never download")
    args = parser.parse_args(argv)
    problems = 0  # Count of missing or wrong items.
    root = models_dir()  # Where the app loads weights from.

    print(f"python: {_ascii(sys.executable)}")
    for module, hint in PACKAGES:
        if importlib.util.find_spec(module) is None:
            problems += 1
            print(f"MISSING package {module}: install {hint}")
        else:
            print(f"ok      package {module}")

    for weight in weights.WEIGHT_FILES:
        path = root / weight.relative  # Absolute location the app loads.
        rel = f"models/{weight.relative}"  # Display name.
        if path.is_file():
            actual = sha256_of(path)
            if actual == weight.sha256:
                print(f"ok      {rel} (sha256 verified)")
            else:
                # Never overwrite or delete a member's file; they decide what to do with it.
                problems += 1
                print(f"WRONG   {rel}: sha256 {actual} != expected {weight.sha256}; move it away and rerun")
            continue
        if args.check:
            problems += 1
            print(f"MISSING {rel} (rerun without --check to download {weight.url})")
            continue
        print(f"get     {rel} from {weight.url} ({weight.size / 1e6:.0f} MB)")
        try:
            weights.download(weight, root, report=print)
        except (OSError, ValueError) as exc:  # URLError and FileExistsError are OSErrors.
            problems += 1
            print(f"FAILED  {rel}: {_ascii(str(exc))}")
            continue
        print(f"ok      {rel} (downloaded, sha256 verified)")

    if problems:
        print(f"{problems} problem(s). Until fixed, `python -m findsee.app` cannot detect objects in Mode 1.")
        return 1
    print("Mode 1 is ready: run `python -m findsee.app` (no --mode1 demo) and upload a photo or video.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

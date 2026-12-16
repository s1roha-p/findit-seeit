"""Find the optional project-local CUDA wheels without importing torch or modifying the installation."""

import sys  # Direct module launches can select wheels in their own process before the first torch import.
from pathlib import Path  # Only consider the fixed, ignored folder in this source checkout.


def local_cuda_pair(root: Path) -> Path | None:
    """Return the isolated torch/torchvision directory only when both packages are present in place."""
    folder = root / ".cache" / "findsee-cu130"  # Existing opt-in installation, never populated by startup.
    for package in ("torch", "torchvision"):
        entry = folder / package / "__init__.py"  # A partial install must not shadow the working CPU pair.
        if entry.resolve() != entry or not entry.is_file():  # Reject redirected parents and package files.
            return None
    return folder


def enable_local_cuda(device: str) -> None:
    """Give direct source-checkout CLIs the same wheels as start.py without touching global packages."""
    # Installed/frozen builds use their own dependencies. An explicit CPU run skips all discovery.
    if device == "cpu" or getattr(sys, "frozen", False):
        return
    root = Path(__file__).resolve().parents[2]  # src/findsee/accelerator.py -> checkout root.
    if not (root / "start.py").is_file():
        return
    folder = local_cuda_pair(root)
    if folder is not None and str(folder) not in sys.path:
        # Keep the entry script first. The launcher already adds this path for its child and workers.
        sys.path.insert(1, str(folder))

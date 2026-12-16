"""Find local CUDA wheels and coordinate optional runtimes without modifying the installation."""

import sys  # Direct module launches can select wheels in their own process before the first torch import.
from importlib import import_module  # Initialize the optional Windows native library only at first use.
from importlib.util import find_spec  # OCR-only installations need no torch dependency.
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


def prepare_ocr_runtime() -> None:
    """Use the detector's Windows DLL load order even when OCR is the first local model requested."""
    # On Windows, Paddle first can leave torch's shm.dll unable to resolve a dependency (WinError 127)
    # when PaddleX later imports torch via ModelScope. Importing the runtime loads no detector weights.
    if sys.platform == "win32" and "torch" not in sys.modules and find_spec("torch") is not None:
        import_module("torch")

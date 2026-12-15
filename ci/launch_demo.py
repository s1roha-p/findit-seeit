"""Run the offline FindSee web demo in CI, in a container, or from a frozen (PyInstaller) package.

This wrapper never changes the application's own defaults: the normal local deployment is still
``python -m findsee.app.main`` (see DEVELOPMENT.md). It only pins the options an unattended run needs:

* loopback binding by default (``--container`` binds 0.0.0.0 *inside* the container's namespace);
* ``--mode1 demo`` whenever the app offers that switch (Part A branches), so CI never loads or
  downloads the YOLO-World/CLIP weights - the real detector is measured by ci/mode1_cpu.py instead;
* a writable data folder outside a frozen bundle.

Exit status is the app's own ``main()`` status (0 on success).
"""

import argparse
import os
import sys
from pathlib import Path


def _parse() -> argparse.Namespace:
    """Parse this wrapper's own options (the app's options are chosen below, not passed through)."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # --container: listen on all interfaces of the container's private network namespace.
    parser.add_argument("--container", action="store_true", help="bind 0.0.0.0 inside a container")
    # --no-launch: build the Gradio Blocks and exit; proves UI construction without a server.
    parser.add_argument("--no-launch", action="store_true", help="construct the UI and exit")
    # --port: TCP port (1-65535); a non-default port lets CI probe without clashing with a demo on 7860.
    parser.add_argument("--port", type=int, default=7860, help="TCP port to listen on (default 7860)")
    options = parser.parse_args()
    if not 1 <= options.port <= 65535:
        parser.error(f"--port must be in 1..65535, got {options.port}")
    return options


def run() -> int:
    """Prepare paths and environment, then call ``findsee.app.main.main`` with pinned arguments."""
    options = _parse()
    # Gradio telemetry off: CI and containers run with no or restricted network access.
    os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"

    if getattr(sys, "frozen", False):
        # PyInstaller bundle: code and resources are read-only; personal or temporary data must
        # never be written into the bundle, so point the app's runtime data root at the user's home.
        os.environ.setdefault("FINDSEE_DATA_DIR", str(Path.home() / "FindSee" / "data"))
    else:
        # Source checkout: put src/ (the findsee package) and the repository root (eval/) first on
        # sys.path, matching pyproject.toml's pytest pythonpath, without installing anything.
        root = Path(__file__).resolve().parents[1]  # Repository root (this file is ci/launch_demo.py).
        sys.path[:0] = [str(root / "src"), str(root)]

    # Imported late so the sys.path change above takes effect. An ImportError here is a real failure.
    from findsee.app.main import _build_parser, main

    # Option strings the app's parser actually defines (exact match, not a substring of --help text).
    known = {flag for action in _build_parser()._actions for flag in action.option_strings}
    # Arguments for the app: bind address and port first.
    args = ["--host", "0.0.0.0" if options.container else "127.0.0.1", "--port", str(options.port)]
    if "--mode1" in known:
        # Part A app: the offline Mode 1 stub. The default ("local") would load or download weights.
        args.extend(["--mode1", "demo"])
    if options.no_launch:
        args.append("--no-launch")
    return main(args)


if __name__ == "__main__":
    raise SystemExit(run())

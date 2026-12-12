"""Start the local last-seen UI, optionally indexing one camera frame first."""

import argparse

from findsee.app.controller import AppController
from findsee.app.main import main as launch_app
from findsee.mode1.backend import LocalBackend
from findsee.mode1.detect import Detector
from findsee.mode1.memory import MemoryStore


def main(argv: list[str] | None = None) -> int:
    """Open a loopback-only viewer or explicitly capture one frame with a room label."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, help="Capture once from this local device index")
    parser.add_argument("--location", help="Room name required for a new capture")
    parser.add_argument("--port", type=int, default=7860, help="Loopback web UI port")
    args = parser.parse_args(argv)
    # Validate options before accessing the camera, loading models or opening the database.
    if not 1 <= args.port <= 65535:
        parser.error("--port must be in 1..65535")
    if args.camera is None and args.location is not None:
        parser.error("--location requires --camera")
    if args.camera is not None and (args.camera < 0 or not (args.location or "").strip()):
        parser.error("capture requires a non-negative --camera and a non-empty --location")

    backend = LocalBackend(MemoryStore())
    if args.camera is not None:
        count = backend.capture_once(Detector(), args.camera, args.location)
        print(f"Indexed one snapshot with {count} detections.")
    return launch_app(["--port", str(args.port)], controller=AppController(backend=backend))


if __name__ == "__main__":
    raise SystemExit(main())

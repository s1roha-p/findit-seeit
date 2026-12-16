"""Start the local last-seen UI, optionally indexing one camera frame first."""

import argparse
import logging
import sqlite3
from pathlib import Path  # Interpret an optional local Whisper model path.
from threading import Event, Thread  # Interruptible camera waits end with the local server.

import cv2

from findsee.accelerator import enable_local_cuda  # Use the same isolated wheels as the main launcher.
from findsee.app.controller import AppController
from findsee.app.main import main as launch_app
from findsee.mode1.backend import LocalBackend
from findsee.mode1.detect import CudaUnavailableError, DEVICE_CHOICES, Detector
from findsee.mode1.memory import MemoryStore


def _capture_loop(backend: LocalBackend, detector: Detector, camera: int, location: str,
                  interval: int, stop: Event) -> None:
    """Wait after each capture so slow inference never queues overlapping camera reads."""
    previous_failure = None  # Suppress repeated, identical diagnostics until the camera recovers.
    while not stop.wait(interval):
        try:
            count = backend.capture_once(detector, camera, location)
        except (OSError, RuntimeError, ValueError, cv2.error, sqlite3.Error) as exc:
            # A disconnected camera can fail on every tick. Report each distinct failure once.
            if previous_failure != type(exc):
                logging.getLogger(__name__).warning("Scheduled camera capture failed (%s)", type(exc).__name__)
            previous_failure = type(exc)
            backend.camera_status = f"\u62cd\u651d\u5931\u6557\uff0c{interval} \u79d2\u5f8c\u91cd\u8a66\u3002"
        else:
            previous_failure = None  # A subsequent disconnect deserves a fresh diagnostic.
            backend.camera_status = _camera_status(camera, interval, count)


def _camera_status(camera: int, interval: int, count: int) -> str:
    """Give the operator an explicit indication while the timer is running."""
    return (
        f"\u651d\u5f71\u6a5f {camera} \u6bcf {interval} \u79d2\u62cd\u651d\u4e00\u6b21"
        f"\uff0c\u4e0a\u6b21\u5075\u6e2c\u5230 {count} \u500b\u7269\u54c1\u3002"
    )


def main(argv: list[str] | None = None) -> int:
    """Open a loopback-only viewer or explicitly capture one frame with a room label."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, help="Capture once from this local device index")
    parser.add_argument("--location", help="Room name required for a new capture")
    parser.add_argument("--interval-seconds", type=int, help="Repeat camera capture while the UI runs")
    parser.add_argument("--port", type=int, default=7860, help="Loopback web UI port")
    # All local launch commands prefer CUDA when supported and retain the CPU override.
    parser.add_argument("--device", choices=DEVICE_CHOICES, default="auto",
                        help="Detector: auto (default, prefer CUDA), cpu (force CPU), or cuda (require GPU)")
    parser.add_argument("--voice", action="store_true", help="Enable local Mandarin ASR and spoken answers")
    parser.add_argument("--whisper-model", type=Path, help="Local converted faster-whisper model directory")
    parser.add_argument("--vision-model", help="Local Ollama vision tag on a server with cloud disabled")
    args = parser.parse_args(argv)
    # Validate options before accessing the camera, loading models or opening the database.
    if not 1 <= args.port <= 65535:
        parser.error("--port must be in 1..65535")
    if args.camera is None and args.location is not None:
        parser.error("--location requires --camera")
    if args.camera is not None and (args.camera < 0 or not (args.location or "").strip()):
        parser.error("capture requires a non-negative --camera and a non-empty --location")
    interval = args.interval_seconds
    if interval is not None and (interval < 1 or args.camera is None):
        parser.error("--interval-seconds requires --camera and a positive number of seconds")
    if not args.voice and (args.whisper_model is not None or args.vision_model is not None):
        parser.error("--whisper-model and --vision-model require --voice")
    if args.vision_model is not None:
        # Reject cloud, namespace or @ tags before opening storage or the camera (PR #3 review, finding 4).
        # The import is local so the text-only path never loads the optional voice package.
        from findsee.voice.describe import check_vision_model

        try:
            args.vision_model = check_vision_model(args.vision_model)  # Stripped tag used for every request.
        except ValueError as exc:
            parser.error(f"--vision-model: {exc}")

    if argv is None:  # Leave the importing process alone when called as a library.
        enable_local_cuda(args.device)
    # A camera or a strict CUDA request needs an immediate check. Browser-only mode can wait for a photo.
    try:
        preflight = args.camera is not None or args.device == "cuda"
        detector = Detector(device=args.device) if preflight else None
    except CudaUnavailableError as exc:
        parser.error(str(exc))
    # GPU support in torch, Whisper and Paddle is independent on a mixed installation.
    auxiliary_device = "cpu" if args.device == "cpu" else "auto"
    if args.voice:
        # Keep optional voice dependencies out of the original text-only launch path.
        from findsee.voice.asr import DEFAULT_MODEL
        from findsee.voice.backend import VoiceBackend

        backend = VoiceBackend(MemoryStore(), detector=detector, detector_device=args.device, device=auxiliary_device,
                               model_dir=args.whisper_model or DEFAULT_MODEL, vision_model=args.vision_model)
    else:
        backend = LocalBackend(MemoryStore(), detector=detector, detector_device=args.device)
    controller = AppController(backend=backend, ocr_device=auxiliary_device)
    # Constructing a detector for a browser preview must never authorize a hardware read.
    if args.camera is not None:
        count = backend.capture_once(detector, args.camera, args.location)
        print(f"Indexed one snapshot with {count} detections.")
    if interval is None:
        return launch_app(["--port", str(args.port)], controller=controller)

    # Only the explicit timed mode owns a worker. Stop it on launch failure and normal exit.
    backend.camera_status = _camera_status(args.camera, interval, count)
    stop = Event()
    worker = Thread(
        target=_capture_loop, args=(backend, detector, args.camera, args.location, interval, stop),
        name="findsee-camera", daemon=True,
    )
    worker.start()
    try:
        return launch_app(["--port", str(args.port)], controller=controller)
    finally:
        stop.set()
        worker.join()


if __name__ == "__main__":
    raise SystemExit(main())

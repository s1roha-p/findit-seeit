"""Start a FindSee web server, prove it answers over real HTTP, then stop it (all platforms).

Usage::

    python ci/serve_check.py [--port N|0] [--timeout SECONDS] [--output FILE] [-- CMD ...]

CMD defaults to this interpreter running ``ci/launch_demo.py --port N`` (the offline demo). A frozen
desktop build is checked with ``-- path/to/FindSeeDemo[.exe] --port N``. The check passes when
``GET /`` returns HTTP 200 with HTML and ``GET /config`` returns Gradio's JSON configuration with a
non-empty ``components`` list. One JSON line is printed (and optionally written to FILE); exit 0 on
success, 1 on failure (the reason and the last server output lines are printed). Only loopback
(127.0.0.1) is contacted; nothing is downloaded.
"""

import argparse
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # Repository root (this file is ci/serve_check.py).


def _get(url: str) -> tuple[int, bytes]:
    """Return (HTTP status, body bytes) of one GET with a 5 s timeout; raise OSError if unreachable."""
    with urllib.request.urlopen(url, timeout=5) as response:  # Loopback only; no proxies involved.
        return response.status, response.read()


def free_port() -> int:
    """Return a TCP port the OS reports free on 127.0.0.1 (ports reserved by Windows are never handed out)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))  # Port 0: the OS picks an unused, non-excluded ephemeral port.
        return int(probe.getsockname()[1])


def _stop(process: subprocess.Popen) -> None:
    """Terminate the server (then kill it after 15 s) so CI never leaves a listening process behind."""
    if process.poll() is None:
        process.terminate()  # SIGTERM on POSIX, TerminateProcess on Windows.
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=15)


def check(command: list[str], port: int, timeout_s: float, cwd: Path | None = None) -> dict:
    """Run ``command`` and poll ``/`` then ``/config`` on ``port`` until both pass or ``timeout_s`` ends.

    Returns a result dict: ``ok`` (bool), ``startup_s`` (float seconds until both routes passed, or
    None), ``components`` (int count from /config, or None), ``reason`` (str, empty on success) and
    ``log_tail`` (last server output lines, only on failure). ``cwd`` is the server's working directory;
    None inherits the caller's, so a frozen build started from an empty probe folder really runs there.
    """
    base = f"http://127.0.0.1:{port}"  # Server root URL on loopback.
    started = time.perf_counter()  # Monotonic start time for the startup measurement (seconds).
    # Server output goes to an anonymous temporary file (never a pipe, which could fill up and block a
    # chatty server); merged stderr keeps the order readable. The file is deleted when closed.
    log = tempfile.TemporaryFile()
    process = subprocess.Popen(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
    result = {"ok": False, "command": command[1:] if command[0] == sys.executable else command,
              "port": port, "startup_s": None, "components": None, "reason": ""}
    try:
        while time.perf_counter() - started < timeout_s:
            if process.poll() is not None:
                result["reason"] = f"server exited early with status {process.returncode}"
                break
            try:
                status, body = _get(base + "/")
                if status == 200 and b"<html" in body[:4096].lower():
                    status, body = _get(base + "/config")
                    components = json.loads(body.decode("utf-8")).get("components") or []
                    if status == 200 and components:
                        result.update(ok=True, components=len(components),
                                      startup_s=round(time.perf_counter() - started, 2))
                        break
                    result["reason"] = "/config answered without components"
            except (OSError, ValueError):
                pass  # Not listening yet (connection refused/reset) or partial startup: retry.
            time.sleep(1.0)  # Poll once per second.
        else:
            result["reason"] = result["reason"] or f"no healthy answer within {timeout_s:.0f} s"
    finally:
        _stop(process)
    log.seek(0)  # Rewind to read everything the server printed.
    output = log.read().decode("utf-8", "replace")
    log.close()
    if not result["ok"]:
        result["log_tail"] = output.splitlines()[-25:]  # Enough context to diagnose a start failure.
    return result


def main() -> int:
    """Parse arguments, run the check, print one JSON line, return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    # --port 0 (default) picks a free port: fixed ports can be taken or, on Windows, reserved by Hyper-V/WSL.
    parser.add_argument("--port", type=int, default=0, help="loopback port to probe (0 = pick a free one)")
    parser.add_argument("--timeout", type=float, default=180.0, help="seconds to wait (default 180)")
    parser.add_argument("--output", type=Path, help="also write the JSON result to this file")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- CMD ... (default: offline demo)")
    args = parser.parse_args()
    if args.port == 0:
        args.port = free_port()  # Resolved once; a custom CMD must use the same port (see usage above).
    custom = [part for part in args.command if part != "--"]  # Caller-supplied server command, if any.
    # The default source-tree demo runs from the repository root; a custom command (e.g. a frozen build)
    # inherits the caller's working directory so relative-path assumptions are exposed, not hidden.
    command = custom or [
        sys.executable, str(ROOT / "ci" / "launch_demo.py"), "--port", str(args.port)]
    result = check(command, args.port, args.timeout, cwd=None if custom else ROOT)
    text = json.dumps(result, ensure_ascii=True)  # ASCII-safe for every console code page.
    print(text)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8", newline="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

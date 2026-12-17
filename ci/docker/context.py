"""Stage a minimal Docker build context from TRACKED files before anything reaches the Docker daemon.

Usage: ``python3 ci/docker/context.py DEST`` (DEST: an empty temporary folder). Copies the Dockerfile, its
allow-list, the dependency lists, the two CI entry scripts, and every git-tracked ``.py``/``.js`` file under
``src/`` and ``eval/``, plus direct app HTML, CSS and the named font bundle (no hidden paths).
Untracked files, data/, models/, work/, tests/ and anything secret
therefore never enter the image, even if present in the checkout. Symlinks and missing files are refused.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # Repository root (this file is ci/docker/context.py).
# Explicit non-source inputs the Dockerfile COPYs or uses (POSIX relative paths).
FIXED = ["requirements.txt", "ci/runtime.txt", "ci/launch_demo.py", "ci/cpu.py",
         "ci/docker/Dockerfile", "ci/docker/Dockerfile.dockerignore"]


def stage(destination: Path) -> list[str]:
    """Copy the allowed files into ``destination`` (same relative layout) and return their names."""
    names = list(FIXED)
    # NUL-separated output survives any file name; only files git tracks are listed.
    listed = subprocess.check_output(["git", "ls-files", "-z", "--", "src", "eval"], cwd=ROOT).decode("utf-8")
    for name in listed.split("\0"):
        path = Path(name)
        # Limit the additional binary and text files to the two packaged faces
        # and their license. Do not broaden this to unrelated fonts or reports.
        ui_file = path.parent.as_posix() == "src/findsee/app/assets" and (
            path.suffix in {".html", ".css"} or
            path.name in {"TaipeiSansTCBeta-Regular.woff2", "TaipeiSansTCBeta-Bold.woff2", "TaipeiSansTC-OFL.txt"}
        )
        # Existing source rules include viewer.js and header.js. Reject hidden paths for both groups.
        if (ui_file or path.suffix in {".py", ".js"}) and not any(p.startswith(".") for p in path.parts):
            names.append(name)
    for name in names:
        source = ROOT / name
        # resolve() != the literal path means a symlink somewhere on the way: refuse it.
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"Untrusted or missing build input: {name}")
        target = destination / name
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, target)  # Contents only; no permissions or timestamps from the host.
    return names


if __name__ == "__main__":
    staged = stage(Path(sys.argv[1]))
    print(f"staged {len(staged)} files")  # Count only; the list is reproducible from git.

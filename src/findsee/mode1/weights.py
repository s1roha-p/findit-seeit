"""Mode 1 weight files: where they live, where they come from, and a verified download of missing ones.

The detector needs two git-ignored files under ``config.MODELS_DIR``. A fresh clone has neither, so the web app
(``python -m findsee.app``, local Mode 1) downloads the missing ones on its first start (user decision
2026-12-12: "let the weights be downloaded automatically when start"). Each download goes to a same-folder
``.part`` file and becomes the model file only if its SHA-256 equals the digest the project was tested with
(``change_log/2026-12-12_14-47_part-a-mode1.md``), so a broken or substituted download is never loaded.

Existing files are never overwritten or deleted here. ``scripts/fetch_mode1_weights.py`` additionally verifies
existing files and checks the detector packages.
"""

from __future__ import annotations  # Forward references in annotations.

from collections.abc import Callable  # Progress/report callback type.
import hashlib  # SHA-256 of downloaded bytes.
import logging  # Package code logs (CLAUDE.md rule 9).
import os  # os.fdopen for the mkstemp descriptor, os.replace for the verified move.
from pathlib import Path  # Portable paths.
import tempfile  # Same-folder temporary download file.
from typing import NamedTuple  # Immutable weight descriptors.
import urllib.request  # Standard-library HTTPS download (no extra dependency).

_LOG = logging.getLogger(__name__)

# Read/hash/write block size in bytes (1 MiB).
_CHUNK: int = 1 << 20


class WeightFile(NamedTuple):
    """One required weight file.

    Attributes:
        relative: path below ``MODELS_DIR`` (POSIX string), e.g. ``"clip/ViT-B-32.pt"``.
        url: official HTTPS source.
        sha256: lowercase hex digest the downloaded bytes must have.
        size: expected size in bytes (shown to the user before the download; not trusted for checks).
    """

    relative: str
    url: str
    sha256: str
    size: int


# The detector (Ultralytics v8.4.0 release) and the CLIP ViT-B/32 text encoder YOLO-World uses for its prompts
# (CLIP registry; the URL embeds the same SHA-256). Sizes checked against the verified local files.
WEIGHT_FILES: tuple[WeightFile, ...] = (
    WeightFile(
        "yolov8s-worldv2.pt",
        "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8s-worldv2.pt",
        "9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792",
        25_923_032,
    ),
    WeightFile(
        "clip/ViT-B-32.pt",
        "https://openaipublic.azureedge.net/clip/models/"
        "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af/ViT-B-32.pt",
        "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af",
        353_976_522,
    ),
)


# Optional larger detector. Keep it out of the default startup and setup downloads.
MEDIUM_WORLD = WeightFile(
    "yolov8m-worldv2.pt",
    "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8m-worldv2.pt",
    "b614d33aa35b8e61d988041ff6939dfb3ed627af88ccaf643e4cdb822eb41d71",
    57_233_192,
)


def missing(models_dir: Path) -> list[WeightFile]:
    """Return the weight files that do not exist under ``models_dir`` (existence only, no hashing)."""
    return [weight for weight in WEIGHT_FILES if not (models_dir / weight.relative).is_file()]


def download(weight: WeightFile, models_dir: Path, *, report: Callable[[str], None] | None = None) -> Path:
    """Download one weight file into ``models_dir`` and return its path, only if its SHA-256 matches.

    Args:
        weight: the file to fetch.
        models_dir: destination root (``config.MODELS_DIR`` in the app).
        report: receives short ASCII progress lines (about every 10 %); default logs at WARNING so the
            notice is visible without logging configuration.

    Raises:
        FileExistsError: the target appeared meanwhile (never overwritten).
        ValueError: the downloaded bytes have another SHA-256 (nothing is kept).
        OSError: network (``urllib.error.URLError`` is an ``OSError``) or disk errors (nothing is kept).
    """
    say = report or _LOG.warning  # Visible by default: logging's last-resort handler prints WARNING.
    target = models_dir / weight.relative  # Final location the detector loads.
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".part", dir=target.parent)
    tmp = Path(tmp_name)  # Partial file; its name never matches what the detector loads.
    digest = hashlib.sha256()  # Hashed while writing so the bytes are read once.
    try:
        # Generic client name: no personal or project details are sent (CLAUDE.md privacy rule).
        request = urllib.request.Request(weight.url, headers={"User-Agent": "python-urllib"})
        # Wrap the descriptor before connecting: if urlopen fails, the with-block still closes it, so the
        # partial file can be removed below (an open descriptor blocks deletion on Windows).
        with os.fdopen(fd, "wb") as out, urllib.request.urlopen(request, timeout=60) as response:
            total = int(response.headers.get("Content-Length") or 0) or weight.size  # Bytes expected.
            done = 0  # Bytes written so far.
            next_report = 0.1  # Next progress fraction to report.
            for block in iter(lambda: response.read(_CHUNK), b""):
                out.write(block)
                digest.update(block)
                done += len(block)
                if done / total >= next_report:
                    say(f"  {weight.relative}: {min(done / total, 1.0):.0%}")
                    next_report += 0.1
        if digest.hexdigest() != weight.sha256:
            raise ValueError(f"SHA-256 mismatch for {weight.url}: got {digest.hexdigest()}")
        # Move only a verified file, and never over a file that appeared meanwhile (another process).
        try:
            os.link(tmp, target)  # Atomic create-if-absent where hard links are supported.
            tmp.unlink()
        except FileExistsError:
            raise FileExistsError(f"{target} appeared during the download; kept the existing file") from None
        except OSError:
            # No hard links (e.g. some network or FAT drives): fall back to a checked replace.
            if target.exists():
                raise FileExistsError(f"{target} appeared during the download; kept the existing file") from None
            os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return target


def download_missing(models_dir: Path, *, report: Callable[[str], None] | None = None) -> list[Path]:
    """Download every missing weight file (verified); return the paths written, in ``WEIGHT_FILES`` order.

    Raises the first error of ``download``; files already completed stay (they are verified).
    """
    say = report or _LOG.warning  # Same default channel as download().
    todo = missing(models_dir)  # Files to fetch, in order.
    if todo:
        megabytes = sum(weight.size for weight in todo) / 1e6  # Total download size for the notice.
        say(f"Mode 1 weights missing; downloading {len(todo)} file(s), about {megabytes:.0f} MB, "
            f"once into {models_dir} (SHA-256 verified)")
    written = []  # Paths created by this call.
    for weight in todo:
        say(f"get {weight.relative} from {weight.url}")
        written.append(download(weight, models_dir, report=report))
        say(f"ok  {weight.relative} (SHA-256 verified)")
    return written

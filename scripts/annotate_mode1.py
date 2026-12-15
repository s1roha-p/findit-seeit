"""Box Mode 1 photos into the LANES 1.2 annotation format (Part A, round A3).

Frozen interface: ``work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md`` section 3.2. The annotation
format and its validation rules are those of ``eval.eval_mode1_detect.load_annotations`` (LANES 1.2).

Subcommands (``main(argv=None) -> int``; 0 ok, 2 error with the message on stderr):

- ``init``    : list every JPEG/PNG directly inside a folder into a new annotation file (no objects yet),
                refusing photos that still carry EXIF/XMP metadata (DATA_POLICY.md: sanitize first).
- ``add``     : append one typed box to one image.
- ``remove``  : delete one object (0-based index) from one image.
- ``draw``    : draw boxes with the mouse in an OpenCV ``selectROIs`` window and append them.
- ``preview`` : write one PNG per image with its boxes and ASCII item keys (derived-image policy enforced).
- ``status``  : print ASCII counts per item key and the files that have no objects yet.
- ``merge``   : combine several per-session annotation files into one new file (duplicate photos refused).

Every write re-validates the whole document with ``load_annotations`` from a temporary file in the same
folder and only then moves it over the target with ``os.replace``, so a failed edit never leaves a broken
or half-written annotation file. JSON is written ASCII-only (``ensure_ascii=True``) with indent 2.

This script never writes under ``data/`` on its own; every output path is given by the caller.
"""

from __future__ import annotations  # Defer annotation evaluation (PEP 563) for forward references.

import argparse  # Subcommand CLI parsing.
from fractions import Fraction  # Exact display-to-image scale factors for outward rounding in draw.
import hashlib  # SHA-256 of image bytes (init writes it, add/draw/preview verify it).
import json  # Annotation document read/write and ASCII stdout summaries.
import math  # floor/ceil for outward rounding of drawn boxes.
import os  # os.replace (atomic same-folder move), os.fdopen for the mkstemp descriptor.
from pathlib import Path, PurePosixPath  # Portable path handling; POSIX stems of annotation files.
import re  # Box text syntax and preview file-name sanitising.
import sys  # sys.path bootstrap and stderr messages.
import tempfile  # Same-folder temporary file for the validate-then-replace write.

# Repository root inferred from this file's location (``<repo_root>/scripts/annotate_mode1.py``).
_REPO_ROOT: Path = Path(__file__).resolve().parent.parent
# Prepend src/ and the repository root once so local packages shadow installed copies (as in
# scripts/build_manifest.py); the membership test keeps sys.path free of duplicates under pytest.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

import cv2  # noqa: E402  # Image decode/encode, drawing, and the selectROIs mouse tool.
import numpy as np  # noqa: E402  # Raw byte buffers for imdecode (non-ASCII Windows paths).

from eval.eval_mode1_detect import (  # noqa: E402  # Frozen LANES 1.2 format and its validator.
    ITEM_KEYS,  # Canonical zh-TW item -> ASCII key (reading_glasses, drug_bag, ...).
    VALID_SPLITS,  # ("synthetic", "dev", "test", "web").
    load_annotations,  # Whole-document validator (never opens images).
)
from eval.manifest import has_image_exif  # noqa: E402  # EXIF/XMP detector shared with the manifest tools.
from findsee.config import (  # noqa: E402  # Shared vocabulary and data-policy guards.
    ITEM_SYNONYMS,  # Accepted labels (canonical items, zh-TW synonyms, lowercase English aliases).
    REPO_ROOT,  # Repository root as seen by the package (used for the repo-anchored data/ paths).
    TARGET_ITEMS,  # The seven canonical items, in project order (status prints them in this order).
    ensure_safe_derived_output,  # Refuses tracked outputs for images derived from data/raw/.
    get_private_data_dir,  # Active data/private/ (honours FINDSEE_DATA_DIR).
    get_raw_data_dir,  # Active data/raw/ (honours FINDSEE_DATA_DIR).
)

# Public API exported by ``from scripts.annotate_mode1 import *``.
__all__ = ["DISPLAY_MAX_SIDE", "IMAGE_SUFFIXES", "main"]

# Image file suffixes picked up by ``init`` (compared against ``suffix.lower()``, so case-insensitive).
IMAGE_SUFFIXES: tuple[str, ...] = (".jpg", ".jpeg", ".png")

# Longest displayed side in pixels for the ``draw`` window; larger photos are shrunk to fit it.
DISPLAY_MAX_SIDE: int = 1280

# Box text syntax for ``add --box``: four comma-separated ASCII decimal integers (spaces allowed).
_BOX_RE: re.Pattern[str] = re.compile(r"\s*([0-9]+)\s*,\s*([0-9]+)\s*,\s*([0-9]+)\s*,\s*([0-9]+)\s*", re.ASCII)

# Characters kept from an image stem in a preview file name; everything else becomes "_".
_UNSAFE_NAME_RE: re.Pattern[str] = re.compile(r"[^A-Za-z0-9_-]")

# One BGR uint8 colour per canonical item for preview boxes (distinct, readable on photos).
_ITEM_COLORS: dict[str, tuple[int, int, int]] = dict(
    zip(
        TARGET_ITEMS,
        (
            (0, 200, 255),  # reading_glasses: amber
            (255, 0, 255),  # drug_bag: magenta
            (0, 0, 255),  # remote: red
            (255, 255, 0),  # keys: cyan
            (0, 255, 0),  # wallet: green
            (255, 0, 0),  # phone: blue
            (0, 128, 255),  # cup: orange
        ),
        strict=True,  # Fails at import if TARGET_ITEMS changes length without this table.
    )
)

# Colour (BGR) of the boxes already in the file, drawn as context in the ``draw`` window.
_EXISTING_BOX_COLOR: tuple[int, int, int] = (160, 160, 160)


# ---------------------------------------------------------------------------------------------------------
# CLI plumbing
# ---------------------------------------------------------------------------------------------------------


class _UsageError(Exception):
    """Raised by ``_Parser.error`` so ``main`` returns 2 instead of argparse calling ``sys.exit``."""


class _Parser(argparse.ArgumentParser):
    """ArgumentParser that raises ``_UsageError`` on bad arguments (subparsers inherit this class)."""

    def error(self, message: str) -> None:  # type: ignore[override]
        """Convert an argparse usage error into ``_UsageError``.

        Args:
            message: argparse's description of the problem.

        Raises:
            _UsageError: always.
        """
        raise _UsageError(f"{self.prog}: error: {message}")


def _ascii(text: str) -> str:
    """Return ``text`` with every non-ASCII character escaped as ``\\uXXXX`` (console-safe output).

    Args:
        text: any string (file names may hold zh-TW characters).

    Returns:
        An ASCII-only string.
    """
    # backslashreplace turns e.g. U+624B into the 6 ASCII characters "\u624b".
    return text.encode("ascii", "backslashreplace").decode("ascii")


def _root(image_root: str | None) -> Path:
    """Resolve the image root (``--image-root``, default the repository root).

    Args:
        image_root: the CLI value or ``None``.

    Returns:
        The absolute, resolved root directory.

    Raises:
        ValueError: the root is not an existing directory.
    """
    # Default is the repository root, as for eval/eval_mode1_detect.py.
    root = (Path(image_root) if image_root is not None else _REPO_ROOT).resolve()
    if not root.is_dir():
        raise ValueError(f"image root is not a directory: {root}")
    return root


# ---------------------------------------------------------------------------------------------------------
# Document I/O
# ---------------------------------------------------------------------------------------------------------


def _load_document(path: Path, *, image_root: Path) -> tuple[dict, list[dict]]:
    """Validate an existing annotation file and return both its raw JSON and the validated view.

    Args:
        path: annotation file (UTF-8 JSON, LANES 1.2).
        image_root: directory the ``file`` entries are relative to.

    Returns:
        ``(document, images)``: ``document`` is the parsed JSON object (edited and written back, so
        labels keep the spelling they were given and extra keys survive); ``images`` is the
        ``load_annotations`` list (canonical labels, resolved ``path``).

    Raises:
        FileNotFoundError: ``path`` does not exist.
        ValueError: the file is not a valid LANES 1.2 document.
    """
    # Validate first so an edit never starts from a broken file.
    images = load_annotations(path, image_root=image_root)
    # Parse again for the raw document (load_annotations returns a derived view, not the JSON).
    with path.open("r", encoding="utf-8") as fh:
        document = json.load(fh)
    return document, images


def _write_document(document: dict, path: Path, *, image_root: Path, exclusive: bool) -> None:
    """Validate ``document`` from a same-folder temporary file, then move it over ``path``.

    Args:
        document: the full annotation JSON object to write.
        path: destination annotation file.
        image_root: root passed to ``load_annotations`` for the re-validation.
        exclusive: ``True`` for ``init`` (refuse if ``path`` appeared meanwhile).

    Raises:
        FileExistsError: ``exclusive`` and ``path`` already exists when this call tries to claim it
            (another ``init`` won the race, or the file was there all along); that file is left as is.
        ValueError: the new document fails ``load_annotations`` (the target is left untouched).

    Exclusive writes (``init``) claim the target name atomically with ``open(path, "x")``
    (``O_CREAT | O_EXCL``) before the temporary file is moved over it. A plain ``path.exists()``
    check followed by ``os.replace`` would leave a window in which two concurrent ``init`` runs
    both pass the check and the later replace silently overwrites the earlier file (Codex C-A3
    review finding #7). While claimed, the target is an empty placeholder for the few
    milliseconds until the replace; another command reading it then fails validation and
    changes nothing, which is safe.
    """
    # ASCII JSON (zh-TW labels become \uXXXX escapes), indent 2, trailing newline.
    text = json.dumps(document, ensure_ascii=True, indent=2) + "\n"
    # mkstemp in the destination folder keeps os.replace a same-volume atomic rename.
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)  # Temporary file holding the candidate document.
    claimed = False  # True once this call has created the empty placeholder at ``path`` (exclusive only).
    replaced = False  # True once ``os.replace`` has put the validated document at ``path``.
    try:
        # newline="\n" keeps byte-identical files across Windows, macOS and Linux.
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        # Whole-file validation of exactly the bytes that will become the annotation file.
        load_annotations(tmp_path, image_root=image_root)
        if exclusive:
            try:
                # Atomic create-if-absent: exactly one concurrent caller can succeed here.
                with path.open("x", encoding="utf-8"):
                    pass
            except FileExistsError:
                # Re-raise with the CLI's wording; the existing file was not created by us.
                raise FileExistsError(f"annotation file already exists: {path}") from None
            claimed = True
        os.replace(tmp_path, path)
        replaced = True
    except BaseException:
        # Any failure (including KeyboardInterrupt) removes the temporary file and keeps the target.
        tmp_path.unlink(missing_ok=True)
        if claimed and not replaced:
            # Our own empty placeholder would block a later init and fail validation; remove it.
            path.unlink(missing_ok=True)
        raise


def _find_entry(document: dict, file: str) -> dict:
    """Return the raw image entry whose ``file`` equals ``file`` exactly.

    Args:
        document: a validated annotation JSON object.
        file: the ``file`` string to look up (as written in the annotation file).

    Returns:
        The mutable entry dict inside ``document["images"]``.

    Raises:
        ValueError: no entry has that ``file``.
    """
    # load_annotations already guaranteed unique file strings, so the first match is the only one.
    for entry in document["images"]:
        if entry["file"] == file:
            return entry
    raise ValueError(f"file not in the annotation file: {_ascii(file)}")


def _read_image(path: Path, *, file: str, sha256: str | None) -> np.ndarray:
    """Read, verify and decode one annotated image.

    Args:
        path: location on this machine (``image_root / file``).
        file: annotation ``file`` string (for messages).
        sha256: expected 64-hex digest, or ``None`` to skip the check.

    Returns:
        BGR uint8 array of shape ``(H, W, 3)``.

    Raises:
        FileNotFoundError: the image does not exist.
        ValueError: SHA-256 mismatch or undecodable bytes.
    """
    if not path.is_file():
        raise FileNotFoundError(f"image not found: {_ascii(file)}")
    # np.fromfile + imdecode instead of cv2.imread so non-ASCII Windows paths work.
    raw = np.fromfile(path, dtype=np.uint8)  # 1-D uint8 array of the file bytes.
    # Boxes are only meaningful for the exact bytes that were listed; refuse a changed photo.
    if sha256 is not None and hashlib.sha256(raw.tobytes()).hexdigest() != sha256:
        raise ValueError(f"sha256 mismatch for {_ascii(file)}")
    # imdecode rejects an empty buffer; treat an empty file as undecodable.
    decoded = cv2.imdecode(raw, cv2.IMREAD_COLOR) if raw.size else None
    if decoded is None:
        raise ValueError(f"cannot decode image {_ascii(file)}")
    return decoded


def _validated_image(images: list[dict], file: str) -> dict:
    """Return the ``load_annotations`` view of ``file``.

    Args:
        images: ``load_annotations`` result.
        file: annotation ``file`` string.

    Returns:
        The matching per-image dict (``path``, ``sha256``, canonical ``objects`` ...).

    Raises:
        ValueError: ``file`` is not listed.
    """
    for image in images:
        if image["file"] == file:
            return image
    raise ValueError(f"file not in the annotation file: {_ascii(file)}")


def _check_label(label: str) -> str:
    """Check that ``label`` is an ``ITEM_SYNONYMS`` key and return it unchanged (stored as given).

    Args:
        label: the ``--label`` value.

    Returns:
        ``label``.

    Raises:
        ValueError: unknown label.
    """
    if label not in ITEM_SYNONYMS:
        raise ValueError(f"label is not a known item or synonym: {_ascii(label)}")
    return label


# ---------------------------------------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------------------------------------


def _cmd_init(args: argparse.Namespace) -> dict:
    """``init``: list the photos of one folder into a new annotation file with no objects.

    Args:
        args: parsed ``--images``, ``--split``, ``--session``, ``--out``, ``--image-root``.

    Returns:
        ASCII summary ``{"out", "images"}``.

    Raises:
        FileExistsError: ``--out`` exists.
        FileNotFoundError: ``--images`` does not exist.
        ValueError: not a folder, no photos, a photo outside the root, EXIF present, an undecodable
            photo, or a document that fails ``load_annotations`` (e.g. bad session or file name).
    """
    root = _root(args.image_root)  # Absolute image root the files are listed relative to.
    out = Path(args.out)  # Destination annotation file.
    # Refuse before scanning anything: init never overwrites an annotation file.
    if out.exists():
        raise FileExistsError(f"annotation file already exists: {out}")
    folder = Path(args.images)  # Folder whose direct children are listed.
    if not folder.exists():
        raise FileNotFoundError(f"image folder not found: {folder}")
    if not folder.is_dir():
        raise ValueError(f"--images is not a folder: {folder}")
    # Direct children only (no recursion), regular files with a JPEG/PNG suffix in any letter case,
    # sorted by file name so the listing is deterministic on every OS.
    photos = sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda p: p.name,
    )
    if not photos:
        raise ValueError(f"no .jpg/.jpeg/.png files directly in {folder}")

    entries: list[dict] = []  # New image entries in sorted order.
    for photo in photos:
        resolved = photo.resolve()  # Follows symlinks, so a link pointing out of the root is refused.
        if not resolved.is_relative_to(root):
            raise ValueError(f"image outside the image root {root}: {_ascii(str(photo))}")
        rel = resolved.relative_to(root).as_posix()  # Annotation `file`: POSIX path relative to the root.
        # DATA_POLICY.md: photos must be stripped of EXIF/GPS before they are hashed or indexed.
        if has_image_exif(resolved):
            raise ValueError(
                f"{_ascii(rel)} carries EXIF/XMP metadata; strip it first with "
                "'python scripts/build_manifest.py sanitize --input-dir IN --output-dir OUT' "
                "and annotate the sanitized copies"
            )
        data = resolved.read_bytes()  # Whole file once: hashed and decoded from the same bytes.
        # A photo that cannot be decoded would fail every later step; refuse it now. imdecode rejects
        # an empty buffer, so an empty file counts as undecodable without calling it.
        decoded = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR) if data else None
        if decoded is None:
            raise ValueError(f"cannot decode image {_ascii(rel)}")
        entries.append(
            {
                "file": rel,  # Relative POSIX path.
                "split": args.split,  # One split for the whole folder.
                "session": args.session,  # One capture session for the whole folder.
                "sha256": hashlib.sha256(data).hexdigest(),  # Digest of the exact bytes listed.
                "objects": [],  # Filled later with add/draw.
            }
        )

    document = {"version": 1, "images": entries}  # LANES 1.2 top level.
    # Create the destination folder if needed (the caller chose the path explicitly).
    out.parent.mkdir(parents=True, exist_ok=True)
    _write_document(document, out, image_root=root, exclusive=True)
    return {"out": str(out), "images": len(entries)}


def _parse_box(text: str) -> list[int]:
    """Parse ``"x1,y1,x2,y2"`` into four non-negative ints (ordering is checked later).

    Args:
        text: the ``--box`` value.

    Returns:
        ``[x1, y1, x2, y2]``.

    Raises:
        ValueError: not four comma-separated ASCII decimal integers.
    """
    match = _BOX_RE.fullmatch(text)
    if match is None:
        raise ValueError(f"--box must be four non-negative integers x1,y1,x2,y2; got {text!r}")
    return [int(group) for group in match.groups()]


def _check_box_inside(box: list[int], *, width: int, height: int, file: str) -> None:
    """Check a half-open box: ``0 <= x1 < x2 <= width`` and ``0 <= y1 < y2 <= height``.

    Args:
        box: ``[x1, y1, x2, y2]`` pixel coordinates.
        width: image width in pixels.
        height: image height in pixels.
        file: annotation ``file`` string (for messages).

    Raises:
        ValueError: empty, inverted or outside the image.
    """
    x1, y1, x2, y2 = box  # Left/top inclusive, right/bottom exclusive.
    if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
        raise ValueError(f"box {box} is empty or outside image {width}x{height} of {_ascii(file)}")


def _cmd_add(args: argparse.Namespace) -> dict:
    """``add``: append one typed box to one image.

    Args:
        args: parsed ``--annotations``, ``--file``, ``--label``, ``--box``, ``--image-root``.

    Returns:
        ASCII summary ``{"file", "added", "objects"}``.

    Raises:
        FileNotFoundError, ValueError: see the helpers.
    """
    root = _root(args.image_root)  # Image root of this annotation file.
    path = Path(args.annotations)  # Annotation file edited in place.
    label = _check_label(args.label)  # Stored exactly as given.
    box = _parse_box(args.box)  # [x1, y1, x2, y2].
    document, images = _load_document(path, image_root=root)
    entry = _find_entry(document, args.file)  # Raw entry to append to.
    image = _validated_image(images, args.file)  # Resolved path and digest.
    decoded = _read_image(image["path"], file=args.file, sha256=image["sha256"])
    height, width = decoded.shape[:2]  # Bounds for the half-open box.
    _check_box_inside(box, width=width, height=height, file=args.file)
    entry["objects"].append({"label": label, "box": box})
    _write_document(document, path, image_root=root, exclusive=False)
    return {"file": _ascii(args.file), "added": 1, "objects": len(entry["objects"])}


def _cmd_remove(args: argparse.Namespace) -> dict:
    """``remove``: delete object ``--index`` (0-based, file order) of one image.

    Args:
        args: parsed ``--annotations``, ``--file``, ``--index``.

    Returns:
        ASCII summary ``{"file", "removed", "objects"}`` (``removed`` is the removed object's
        ASCII item key and box).

    Raises:
        ValueError: unknown file or index out of range.
    """
    root = _REPO_ROOT.resolve()  # Validation never opens images, so the root only forms paths.
    path = Path(args.annotations)  # Annotation file edited in place.
    document, _images = _load_document(path, image_root=root)
    entry = _find_entry(document, args.file)  # Raw entry to edit.
    objects = entry["objects"]  # Mutable list of {"label", "box"}.
    index = args.index  # 0-based position as shown by preview ("#N") and status.
    if not 0 <= index < len(objects):
        raise ValueError(f"--index {index} out of range: {_ascii(args.file)} has {len(objects)} object(s)")
    removed = objects.pop(index)  # The deleted object.
    _write_document(document, path, image_root=root, exclusive=False)
    return {
        "file": _ascii(args.file),
        "removed": {"item": ITEM_KEYS[ITEM_SYNONYMS[removed["label"]]], "box": removed["box"]},
        "objects": len(objects),
    }


def _display_image(decoded: np.ndarray) -> tuple[np.ndarray, Fraction, Fraction]:
    """Shrink an image so its longer side is at most ``DISPLAY_MAX_SIDE`` pixels.

    Args:
        decoded: BGR uint8 image ``(H, W, 3)``.

    Returns:
        ``(display, sx, sy)``: the (possibly) shrunk copy and the exact factors that map display
        x/y coordinates back to image coordinates (``image = display * s``; 1 when not shrunk).
    """
    height, width = decoded.shape[:2]  # Original pixel size.
    longest = max(width, height)  # Side that must fit DISPLAY_MAX_SIDE.
    if longest <= DISPLAY_MAX_SIDE:
        return decoded.copy(), Fraction(1), Fraction(1)
    # Display size rounded to whole pixels, at least 1; the per-axis factors use the rounded sizes so
    # the window's right/bottom edge maps exactly onto the image's right/bottom edge.
    disp_w = max(1, round(width * DISPLAY_MAX_SIDE / longest))
    disp_h = max(1, round(height * DISPLAY_MAX_SIDE / longest))
    # INTER_AREA is the usual choice for shrinking (no aliasing).
    display = cv2.resize(decoded, (disp_w, disp_h), interpolation=cv2.INTER_AREA)
    return display, Fraction(width, disp_w), Fraction(height, disp_h)


def _rois_to_boxes(rois: object, *, sx: Fraction, sy: Fraction, width: int, height: int) -> list[list[int]]:
    """Turn ``cv2.selectROIs`` rectangles into image boxes (scaled back, rounded outward, clipped).

    Args:
        rois: ``selectROIs`` result: an ``(N, 4)`` array of display ``(x, y, w, h)`` or an empty
            tuple/array when nothing was selected.
        sx: display-to-image factor along x.
        sy: display-to-image factor along y.
        width: image width in pixels (clip bound).
        height: image height in pixels (clip bound).

    Returns:
        Non-empty half-open ``[x1, y1, x2, y2]`` boxes in selection order.
    """
    array = np.asarray(rois, dtype=np.int64)  # Empty tuple -> shape (0,); N boxes -> (N, 4).
    if array.size == 0:
        return []
    boxes: list[list[int]] = []  # Accepted image-space boxes.
    for x, y, w, h in array.reshape(-1, 4).tolist():
        if w <= 0 or h <= 0:
            continue  # selectROIs reports a zero-size rectangle for a click without a drag.
        # Outward rounding: floor the top-left, ceil the bottom-right, so the drawn area stays inside.
        x1 = math.floor(x * sx)
        y1 = math.floor(y * sy)
        x2 = math.ceil((x + w) * sx)
        y2 = math.ceil((y + h) * sy)
        # Clip to the image (a drag can end outside the window).
        x1, x2 = max(0, min(x1, width)), max(0, min(x2, width))
        y1, y2 = max(0, min(y1, height)), max(0, min(y2, height))
        if x1 < x2 and y1 < y2:
            boxes.append([x1, y1, x2, y2])
    return boxes


def _cmd_draw(args: argparse.Namespace) -> dict:
    """``draw``: select boxes for one label with the mouse and append every non-empty one.

    OpenCV ``selectROIs`` controls: drag a rectangle, Space or Enter accepts it, Esc finishes.
    Boxes already in the file are drawn in grey as context.

    Args:
        args: parsed ``--annotations``, ``--file``, ``--label``, ``--image-root``.

    Returns:
        ASCII summary ``{"file", "added", "objects"}``; ``added`` 0 leaves the file untouched.

    Raises:
        FileNotFoundError, ValueError: see the helpers; ``cv2.error`` when OpenCV has no GUI.
    """
    root = _root(args.image_root)  # Image root of this annotation file.
    path = Path(args.annotations)  # Annotation file edited in place.
    label = _check_label(args.label)  # Stored exactly as given.
    document, images = _load_document(path, image_root=root)
    entry = _find_entry(document, args.file)  # Raw entry to append to.
    image = _validated_image(images, args.file)  # Resolved path and digest.
    decoded = _read_image(image["path"], file=args.file, sha256=image["sha256"])
    height, width = decoded.shape[:2]  # Clip bounds.
    display, sx, sy = _display_image(decoded)  # Window image and display->image factors.
    # Existing boxes in grey, mapped into display coordinates (approximate; context only).
    for _label, (x1, y1, x2, y2) in image["objects"]:
        cv2.rectangle(
            display,
            (int(x1 / sx), int(y1 / sy)),
            (max(int(x1 / sx), int(x2 / sx) - 1), max(int(y1 / sy), int(y2 / sy) - 1)),
            _EXISTING_BOX_COLOR,
            1,
        )
    key = ITEM_KEYS[ITEM_SYNONYMS[label]]  # ASCII key for the window title.
    window = f"annotate_mode1 {key}: drag, Space/Enter accept, Esc finish"  # ASCII window name.
    try:
        cv2.namedWindow(window, cv2.WINDOW_AUTOSIZE)
        rois = cv2.selectROIs(window, display, showCrosshair=True, fromCenter=False)
    finally:
        # Always close the window, even when selection raised.
        cv2.destroyAllWindows()
    boxes = _rois_to_boxes(rois, sx=sx, sy=sy, width=width, height=height)
    if not boxes:
        # Esc with no box: nothing to write, the file stays byte-identical.
        return {"file": _ascii(args.file), "added": 0, "objects": len(entry["objects"])}
    for box in boxes:
        entry["objects"].append({"label": label, "box": box})
    _write_document(document, path, image_root=root, exclusive=False)
    return {"file": _ascii(args.file), "added": len(boxes), "objects": len(entry["objects"])}


def _require_private_for_raw(source: Path, output: Path) -> None:
    """Refuse a preview of a ``data/raw/`` photo anywhere but ``data/private/`` (LANES 3.2).

    ``ensure_safe_derived_output`` also accepts git-ignored paths; LANES 3.2 narrows previews of
    raw photos to ``data/private/`` only, so this check runs in addition to it.

    Args:
        source: the photo (resolved).
        output: the preview PNG path (resolved).

    Raises:
        ValueError: ``source`` is under data/raw/ (active or repo-anchored) and ``output`` is not under
            data/private/ (active or repo-anchored).
    """
    raw_dirs = (get_raw_data_dir().resolve(), (REPO_ROOT / "data" / "raw").resolve())  # Raw photo roots.
    private_dirs = (get_private_data_dir().resolve(), (REPO_ROOT / "data" / "private").resolve())  # Allowed.
    if any(source.is_relative_to(d) for d in raw_dirs) and not any(output.is_relative_to(d) for d in private_dirs):
        raise ValueError(f"previews of data/raw/ photos must be written under data/private/; refused {output}")


def _cmd_preview(args: argparse.Namespace) -> dict:
    """``preview``: write one PNG per image with its boxes and ASCII item keys.

    Output names are ``<NNN>_<stem>.png`` (``NNN`` the 0-based image index, ``stem`` the image stem
    with characters outside ``[A-Za-z0-9_-]`` replaced by ``_``). Every output is checked before any
    is written; existing outputs are refused (never overwritten).

    Args:
        args: parsed ``--annotations``, ``--out``, ``--image-root``.

    Returns:
        ASCII summary ``{"out", "written"}``.

    Raises:
        FileExistsError: an output PNG exists.
        FileNotFoundError, ValueError: see the helpers; a data-policy refusal; a box outside the image.
    """
    root = _root(args.image_root)  # Image root of this annotation file.
    images = load_annotations(Path(args.annotations), image_root=root)
    out_dir = Path(args.out)  # Destination folder.
    # Plan every output first: name, policy checks and no-overwrite, before writing anything.
    plan: list[tuple[dict, Path]] = []  # (validated image, output PNG path).
    for index, image in enumerate(images):
        stem = _UNSAFE_NAME_RE.sub("_", PurePosixPath(image["file"]).stem)[:60]  # ASCII-safe stem.
        target = out_dir / f"{index:03d}_{stem}.png"  # Unique thanks to the index prefix.
        source = Path(image["path"]).resolve()  # Photo the preview is derived from.
        # DATA_POLICY.md: images derived from data/raw/ never go to tracked paths.
        ensure_safe_derived_output(source, target.resolve())
        _require_private_for_raw(source, target.resolve())
        if target.exists():
            raise FileExistsError(f"preview already exists (choose an empty --out): {target}")
        plan.append((image, target))
    out_dir.mkdir(parents=True, exist_ok=True)
    for image, target in plan:
        canvas = _read_image(Path(image["path"]), file=image["file"], sha256=image["sha256"])
        height, width = canvas.shape[:2]  # Bounds for the box check.
        # Line width and font scale grow with the photo so labels stay readable on 4000 px images.
        thickness = max(1, round(max(width, height) / 400))
        font_scale = max(0.4, max(width, height) / 1600)
        for obj_index, (canonical, (x1, y1, x2, y2)) in enumerate(image["objects"]):
            _check_box_inside([x1, y1, x2, y2], width=width, height=height, file=image["file"])
            color = _ITEM_COLORS[canonical]  # BGR colour of this item.
            # Half-open box -> inclusive last pixel (x2 - 1, y2 - 1) for cv2.rectangle.
            cv2.rectangle(canvas, (x1, y1), (x2 - 1, y2 - 1), color, thickness)
            text = f"{ITEM_KEYS[canonical]} #{obj_index}"  # ASCII key and the index `remove` takes.
            # Text above the box when there is room, else just inside its top edge.
            baseline_y = y1 - 4 if y1 >= 20 else min(height - 1, y1 + 16)
            cv2.putText(canvas, text, (x1, baseline_y), cv2.FONT_HERSHEY_SIMPLEX, font_scale, color, thickness)
        ok, encoded = cv2.imencode(".png", canvas)  # In-memory PNG (imwrite fails on non-ASCII paths).
        if not ok:
            raise ValueError(f"cannot encode preview for {_ascii(image['file'])}")
        # "xb": exclusive creation, so a file that appeared after the plan is still never overwritten.
        with target.open("xb") as fh:
            fh.write(encoded.tobytes())
    return {"out": str(out_dir), "written": len(plan)}


def _cmd_status(args: argparse.Namespace) -> list[str]:
    """``status``: ASCII counts per item key and the files with no objects.

    Args:
        args: parsed ``--annotations``.

    Returns:
        Output lines: ``images N``, ``objects M``, one ``<item_key> <count>`` per item in
        ``TARGET_ITEMS`` order (zeros included), then ``no_objects <file>`` per empty image.
    """
    # Validation never opens images, so the repository root only forms paths.
    images = load_annotations(Path(args.annotations), image_root=_REPO_ROOT.resolve())
    counts = {item: 0 for item in TARGET_ITEMS}  # Objects per canonical item.
    for image in images:
        for canonical, _box in image["objects"]:
            counts[canonical] += 1
    lines = [f"images {len(images)}", f"objects {sum(counts.values())}"]  # Totals first.
    lines += [f"{ITEM_KEYS[item]} {counts[item]}" for item in TARGET_ITEMS]
    lines += [f"no_objects {_ascii(image['file'])}" for image in images if not image["objects"]]
    return lines


def _cmd_merge(args: argparse.Namespace) -> dict:
    """``merge``: combine several per-session annotation files into one new file.

    Members box one session per file (``docs/project/MODE1_PHOTO_GUIDE.md``); the evaluation reads one
    file and selects a split itself, so the merged file may hold dev and test sessions together. Each
    input is validated first; image entries keep their input order (inputs in the order given) and their
    raw JSON (labels as typed); the result is validated again and written like ``init`` (never over an
    existing file).

    Args:
        args: parsed ``--inputs`` (one or more files), ``--out``, ``--image-root``.

    Returns:
        ASCII summary ``{"out", "inputs", "images", "objects"}``.

    Raises:
        FileExistsError: ``--out`` exists.
        FileNotFoundError: an input does not exist.
        ValueError: an input is invalid, an image ``file`` appears more than once across the inputs,
            or ``--out`` is also one of the inputs.
    """
    root = _root(args.image_root)  # Root the inputs' ``file`` entries are relative to.
    out = Path(args.out)  # Destination merged annotation file.
    if out.exists():
        # Checked first so a merge never starts over an existing file (the final claim re-checks).
        raise FileExistsError(f"annotation file already exists: {out}")
    inputs = [Path(p) for p in args.inputs]  # Per-session annotation files, in the order given.
    if out.resolve() in {p.resolve() for p in inputs}:
        raise ValueError("--out must differ from every --inputs file")
    merged: list[dict] = []  # Raw image entries of all inputs, input order then entry order.
    origin: dict[str, Path] = {}  # Image ``file`` -> input it came from (duplicate detection).
    for path in inputs:
        document, _images = _load_document(path, image_root=root)  # Validates the input first.
        for entry in document["images"]:
            name = entry["file"]  # Relative POSIX path as written in the input.
            if name in origin:
                # The same photo boxed twice would be counted twice; the owner must pick one.
                raise ValueError(
                    f"{_ascii(name)} appears in both {_ascii(str(origin[name]))} and {_ascii(str(path))}"
                )
            origin[name] = path
            merged.append(entry)
    document = {"version": 1, "images": merged}  # LANES 1.2 top level.
    out.parent.mkdir(parents=True, exist_ok=True)  # The caller chose the path explicitly.
    _write_document(document, out, image_root=root, exclusive=True)
    return {
        "out": _ascii(str(out)),
        "inputs": len(inputs),
        "images": len(merged),
        "objects": sum(len(entry["objects"]) for entry in merged),
    }


# ---------------------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------------------


def _build_parser() -> _Parser:
    """Build the subcommand parser (LANES 3.2).

    Returns:
        Configured ``_Parser``.
    """
    parser = _Parser(prog="annotate_mode1.py", description="Box Mode 1 photos (LANES 1.2 annotation format).")
    sub = parser.add_subparsers(dest="command", required=True)  # Subparsers inherit _Parser.

    p_init = sub.add_parser("init", help="list a folder's photos into a new annotation file")
    p_init.add_argument("--images", required=True, help="folder whose .jpg/.jpeg/.png files are listed")
    p_init.add_argument("--split", required=True, choices=VALID_SPLITS, help="split of every listed photo")
    p_init.add_argument("--session", required=True, help="session tag [A-Za-z0-9][A-Za-z0-9_-]{0,63}")
    p_init.add_argument("--out", required=True, help="new annotation file (refused if it exists)")
    p_init.add_argument("--image-root", default=None, help="root the file paths are relative to (default: repo)")

    p_add = sub.add_parser("add", help="append one box to one image")
    p_add.add_argument("--annotations", required=True, help="annotation file")
    p_add.add_argument("--file", required=True, help="image `file` as written in the annotation file")
    p_add.add_argument("--label", required=True, help="item or synonym (config.ITEM_SYNONYMS key)")
    p_add.add_argument("--box", required=True, help="x1,y1,x2,y2 half-open pixel box")
    p_add.add_argument("--image-root", default=None, help="image root (default: repo)")

    p_remove = sub.add_parser("remove", help="remove one object (0-based index) from one image")
    p_remove.add_argument("--annotations", required=True, help="annotation file")
    p_remove.add_argument("--file", required=True, help="image `file` as written in the annotation file")
    p_remove.add_argument("--index", required=True, type=int, help="0-based object index (preview shows #N)")

    p_draw = sub.add_parser("draw", help="draw boxes for one label with the mouse")
    p_draw.add_argument("--annotations", required=True, help="annotation file")
    p_draw.add_argument("--file", required=True, help="image `file` as written in the annotation file")
    p_draw.add_argument("--label", required=True, help="item or synonym (config.ITEM_SYNONYMS key)")
    p_draw.add_argument("--image-root", default=None, help="image root (default: repo)")

    p_preview = sub.add_parser("preview", help="write one boxed PNG per image")
    p_preview.add_argument("--annotations", required=True, help="annotation file")
    p_preview.add_argument("--out", required=True, help="output folder (data/private/ for data/raw/ photos)")
    p_preview.add_argument("--image-root", default=None, help="image root (default: repo)")

    p_status = sub.add_parser("status", help="counts per item and images without objects")
    p_status.add_argument("--annotations", required=True, help="annotation file")

    # merge: one new file from several per-session files (MODE1_PHOTO_GUIDE.md step 6).
    p_merge = sub.add_parser("merge", help="combine per-session annotation files into one new file")
    p_merge.add_argument("--inputs", required=True, nargs="+", help="annotation files, in output order")
    p_merge.add_argument("--out", required=True, help="new merged annotation file (refused if it exists)")
    p_merge.add_argument("--image-root", default=None, help="image root (default: repo)")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one subcommand.

    Args:
        argv: argument list (``None`` = ``sys.argv[1:]``).

    Returns:
        0 on success; 2 on a usage, validation, file or OpenCV error (message on stderr, the annotation
        file unchanged).
    """
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
        # Dispatch table: subcommand name -> handler.
        handlers = {
            "init": _cmd_init,
            "add": _cmd_add,
            "remove": _cmd_remove,
            "draw": _cmd_draw,
            "preview": _cmd_preview,
            "status": _cmd_status,
            "merge": _cmd_merge,  # Per-session files -> one evaluation file.
        }
        result = handlers[args.command](args)
    except _UsageError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (FileExistsError, FileNotFoundError, ValueError, OSError, cv2.error) as exc:
        # OSError covers permission and disk errors; cv2.error covers a headless OpenCV in draw.
        print(f"annotate_mode1.py: error: {_ascii(str(exc))}", file=sys.stderr)
        return 2
    if isinstance(result, list):
        print("\n".join(result))  # status: plain ASCII lines.
    else:
        print(json.dumps(result, ensure_ascii=True))  # Other subcommands: one ASCII JSON summary.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

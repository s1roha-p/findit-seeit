"""Mode 1 last-seen accuracy: replay a scripted capture/ask sequence through the real app path.

Frozen interface: ``work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md`` section 3.1; protocol:
``docs/project/EVALUATION_PROTOCOL.md`` (Mode 1 "last-seen accuracy": the share of scripted queries whose
answered location matches the ground truth).

A script (UTF-8 JSON) lists ``capture`` steps (an annotated image, a room label and how many minutes ago it
was taken) and ``ask`` steps (a question with the expected canonical item and room, or ``null``). The run:

1. ``load_script`` validates the script and the annotation file it names (LANES 1.2 format, through
   ``eval.eval_mode1_detect.load_annotations``) without opening any image.
2. ``run_script`` builds a fresh ``MemoryStore`` under its own ``FINDSEE_DATA_DIR`` (restored afterwards), a
   ``LocalBackend`` and an ``AppController``. Each capture verifies the image digest, writes it as a JPEG with
   the same name layout as ``capture._save_frame`` (back-dated by ``minutes_ago``) and records either the
   annotation boxes (``oracle``) or the detector's output on the saved JPEG (``model``). Each ask goes through
   ``AppController.ask_mode1`` exactly as the app does and is scored on item and location.
3. ``main`` is the CLI: it prints one ASCII JSON object and optionally writes one immutable record.

The script doubles as the scripted Mode 1 demo. The real YOLO-World model is only built by the default
detector factory inside ``main`` and only for ``--detections model``.
"""

from __future__ import annotations  # Defer annotation evaluation (PEP 563) for forward references.

import argparse  # CLI parsing for the standalone script.
from collections.abc import Callable, Mapping, Sequence  # Abstract types for arguments and validation.
from datetime import datetime, timedelta, timezone  # The fixed UTC run start and back-dated captures.
import json  # Script parsing and ASCII JSON output.
import os  # FINDSEE_DATA_DIR set for the run and restored afterwards (the only variable touched).
from pathlib import Path  # Portable path handling.
import platform  # OS, CPU architecture and Python version strings for the record.
import shlex  # Reproducible command string for the record.
import shutil  # Removal of the run's own store folder after the run (never anything else).
import sys  # sys.path bootstrap, stdout/stderr, interpreter prefix.

# Repository root inferred from this file's location (``<repo_root>/eval/eval_mode1_lastseen.py``).
_REPO_ROOT: Path = Path(__file__).resolve().parent.parent
# Prepend src/ and the repository root once so local packages shadow any installed copies (as in
# eval/eval_mode1_detect.py); the loop keeps sys.path free of duplicates under pytest.
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

import cv2  # noqa: E402  # JPEG encoding of the verified image and decoding of the saved snapshot.
import numpy as np  # noqa: E402  # Byte buffers for cv2.imdecode and the record's NumPy version.

from eval import eval_mode1_detect as _detect_eval  # noqa: E402  # Annotation loader, ITEM_KEYS, helpers.
from eval.records import (  # noqa: E402  # Immutable record helpers shared by every part.
    file_sha256,  # Streaming SHA-256 of the script and annotation files.
    get_git_revision,  # "<sha>", "<sha>+dirty" or "unknown" for the record's git_commit.
    make_record_id,  # "<UTC stamp>_<part>_<slug>" record identifiers.
    write_record,  # Validate + exclusive-create the JSON record.
)
from findsee.app.controller import AppController  # noqa: E402  # The real app question path (Part D).
from findsee.config import (  # noqa: E402  # Shared Mode 1 vocabulary and operating values.
    DEFAULT_DETECTION_SCORE_THRESHOLD,  # Operating score threshold (0.30) used by Detector.detect(frame).
    DEFAULT_RETENTION_HOURS,  # 24-hour retention window that LocalBackend enforces on every lookup.
    ITEM_SYNONYMS,  # Read-only alias -> canonical item mapping (zh-TW and lowercase English keys).
    TARGET_ITEMS,  # The seven canonical zh-TW items, in project order.
)
from findsee.mode1.backend import LocalBackend  # noqa: E402  # Real local Mode 1 backend (store + parser).
from findsee.mode1.memory import MemoryStore  # noqa: E402  # SQLite last-seen index under FINDSEE_DATA_DIR.
from findsee.types import Detection, Snapshot  # noqa: E402  # Shared frozen dataclasses.

# Public API exported by ``from eval.eval_mode1_lastseen import *``.
__all__ = ["DETECTION_MODES", "load_script", "main", "run_script"]

# Where the recorded detections come from: annotation boxes ("oracle") or the detector on the saved JPEG.
DETECTION_MODES: tuple[str, ...] = ("oracle", "model")

# Captures must lie strictly inside the retention window (minutes); 24 h * 60 = 1440 (LANES 3.1).
_MAX_MINUTES_AGO: int = DEFAULT_RETENTION_HOURS * 60

# Camera identifier written into every scripted snapshot (decimal index, as a fixed camera would use).
_CAMERA_ID: str = "0"

# Exact key sets of a capture body and of an ask body (LANES 3.1).
_CAPTURE_KEYS: frozenset[str] = frozenset({"image", "location", "minutes_ago"})
_ASK_KEYS: frozenset[str] = frozenset({"question", "expect_item", "expect_location"})

# Variable that findsee.config.get_data_dir reads; set only for the duration of run_script.
_DATA_DIR_VAR: str = "FINDSEE_DATA_DIR"


# ---------------------------------------------------------------------------------------------------------
# Script loading
# ---------------------------------------------------------------------------------------------------------


def _is_int(value: object) -> bool:
    """Return True when ``value`` is an ``int`` but not a ``bool`` (bool is an int subclass).

    Args:
        value: any candidate value from parsed JSON.

    Returns:
        ``True`` only for genuine integers.
    """
    return isinstance(value, int) and not isinstance(value, bool)


def _non_blank(value: object) -> bool:
    """Return True when ``value`` is a str with at least one non-whitespace character.

    Args:
        value: candidate room label.

    Returns:
        ``True`` for a usable label.
    """
    return isinstance(value, str) and bool(value.strip())


def _parse_capture(body: object, *, where: str, images: Mapping[str, dict]) -> dict:
    """Validate one ``capture`` body and return its normalised form.

    Args:
        body: the value of the step's ``capture`` key.
        where: location label for error messages (e.g. ``"steps[2].capture"``).
        images: annotation dicts keyed by their ``file`` string.

    Returns:
        ``{"kind": "capture", "image": file, "location": stripped room, "minutes_ago": int}``.

    Raises:
        ValueError: wrong keys, a blank location, ``minutes_ago`` outside ``[0, 1440)`` or a bool, or an
            image that is not a ``file`` of the annotation file.
    """
    # Exactly the three documented keys; extras would be silently ignored otherwise.
    if not isinstance(body, dict) or set(body) != _CAPTURE_KEYS:
        raise ValueError(f"{where} must be an object with exactly the keys image, location, minutes_ago")
    image = body["image"]  # Annotation ``file`` string of the captured image.
    if not isinstance(image, str) or image not in images:
        raise ValueError(f"{where}.image is not a file listed in the annotation file; got {image!r}")
    location = body["location"]  # Room label as written in the script.
    if not _non_blank(location):
        raise ValueError(f"{where}.location must be a non-empty string; got {location!r}")
    minutes = body["minutes_ago"]  # Age of the capture in whole minutes before the run start.
    if not _is_int(minutes) or not 0 <= minutes < _MAX_MINUTES_AGO:
        raise ValueError(f"{where}.minutes_ago must be an int in [0, {_MAX_MINUTES_AGO}); got {minutes!r}")
    # The stored room is stripped, exactly as capture._save_frame stores it.
    return {"kind": "capture", "image": image, "location": location.strip(), "minutes_ago": minutes}


def _parse_ask(body: object, *, where: str) -> dict:
    """Validate one ``ask`` body and return its normalised form.

    Args:
        body: the value of the step's ``ask`` key.
        where: location label for error messages.

    Returns:
        ``{"kind": "ask", "question": str, "expect_item": canonical item or None,
        "expect_location": str or None}``.

    Raises:
        ValueError: wrong keys, a non-str question, an unknown item alias or a blank expected room.
    """
    # Exactly the three documented keys.
    if not isinstance(body, dict) or set(body) != _ASK_KEYS:
        raise ValueError(
            f"{where} must be an object with exactly the keys question, expect_item, expect_location"
        )
    question = body["question"]  # Text passed verbatim to AppController.ask_mode1 (may be empty).
    if not isinstance(question, str):
        raise ValueError(f"{where}.question must be a string; got {question!r}")
    raw_item = body["expect_item"]  # Expected alias (any ITEM_SYNONYMS key) or null.
    if raw_item is not None and (not isinstance(raw_item, str) or raw_item not in ITEM_SYNONYMS):
        raise ValueError(f"{where}.expect_item must be null or a known item alias; got {raw_item!r}")
    # Normalise to the canonical zh-TW item so it compares with Query.item.
    expect_item = None if raw_item is None else ITEM_SYNONYMS[raw_item]
    expect_location = body["expect_location"]  # Expected room, compared verbatim with the stored room.
    if expect_location is not None and not _non_blank(expect_location):
        # Whitespace-only is rejected too: stored rooms are stripped, so it could never match.
        raise ValueError(f"{where}.expect_location must be null or a non-empty string; got {expect_location!r}")
    return {"kind": "ask", "question": question, "expect_item": expect_item, "expect_location": expect_location}


def load_script(path: Path | str, *, image_root: Path | str) -> dict:
    """Read and validate a last-seen script and the annotation file it names, without opening images.

    Args:
        path: UTF-8 JSON script ``{"version": 1, "annotations": str, "steps": [...]}`` (LANES 3.1).
        image_root: directory that the script's ``annotations`` path and every annotation ``file`` are
            relative to (the repository root for the committed fixtures).

    Returns:
        ``{"path": Path, "annotations": str, "annotations_path": Path, "images": {file: annotation dict},
        "steps": [normalised step dicts], "split": str, "n_captures": int, "n_queries": int}`` where
        ``images`` holds only the captured images.

    Raises:
        FileNotFoundError: the script or the annotation file does not exist.
        ValueError: invalid JSON or any violation listed in LANES 3.1 (and at least one capture).
    """
    script_path = Path(path)  # Script location as given (relative paths resolve against the cwd).
    # Explicit UTF-8 so zh-TW rooms and questions parse identically on every OS; JSONDecodeError is a ValueError.
    with script_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    # Top level: an object with the int version 1 (bool True == 1 is rejected by _is_int).
    if not isinstance(data, dict):
        raise ValueError("script must contain a JSON object")
    if not _is_int(data.get("version")) or data["version"] != 1:
        raise ValueError(f"script version must be the int 1; got {data.get('version')!r}")
    # Annotation path: same rules as an annotation ``file`` (relative POSIX, no '..', '.' or empty segment).
    annotations = _detect_eval._validate_file_field(data.get("annotations"), where="script.annotations")
    raw_steps = data.get("steps")  # Raw list of step objects.
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("script 'steps' must be a non-empty list")

    root = Path(image_root)  # Base for the annotation file and its images.
    annotations_path = root / annotations  # Annotation file on this machine.
    # LANES 1.2 validation of the whole annotation file (raises FileNotFoundError / ValueError).
    by_file = {image["file"]: image for image in _detect_eval.load_annotations(annotations_path, image_root=root)}

    steps: list[dict] = []  # Normalised steps in script order.
    seen_minutes: set[int] = set()  # minutes_ago values already used (each capture needs its own time).
    for index, step in enumerate(raw_steps):
        where = f"steps[{index}]"  # Location label for error messages.
        # Each step is an object with exactly one key, "capture" or "ask".
        if not isinstance(step, dict) or len(step) != 1 or next(iter(step)) not in ("capture", "ask"):
            raise ValueError(f"{where} must be an object with exactly one key, 'capture' or 'ask'")
        if "capture" in step:
            parsed = _parse_capture(step["capture"], where=f"{where}.capture", images=by_file)
            # Two captures at the same minute would get the same file name and the same timestamp.
            if parsed["minutes_ago"] in seen_minutes:
                raise ValueError(f"{where}.capture.minutes_ago {parsed['minutes_ago']} is used twice")
            seen_minutes.add(parsed["minutes_ago"])
        else:
            parsed = _parse_ask(step["ask"], where=f"{where}.ask")
        steps.append(parsed)

    captures = [step for step in steps if step["kind"] == "capture"]  # Capture steps only.
    n_queries = sum(1 for step in steps if step["kind"] == "ask")  # Number of scored questions.
    if not n_queries:
        raise ValueError("script must contain at least one ask step")
    if not captures:
        # Choice beyond LANES 3.1: without a capture there is no split to report or record.
        raise ValueError("script must contain at least one capture step")
    # Only the images the script actually captures.
    images = {step["image"]: by_file[step["image"]] for step in captures}
    splits = sorted({image["split"] for image in images.values()})  # Distinct splits among captured images.
    if len(splits) != 1:
        raise ValueError(f"captured images must share one annotation split; got {splits}")
    unpinned = sorted(file for file, image in images.items() if image["sha256"] is None)  # Missing digests.
    if unpinned:
        raise ValueError(f"captured images need a sha256 in the annotation file; missing for {unpinned}")
    return {
        "path": script_path,  # Script file (for the record's digest).
        "annotations": annotations,  # Annotation path as written in the script.
        "annotations_path": annotations_path,  # Resolved annotation file.
        "images": images,  # file -> load_annotations dict, captured images only.
        "steps": steps,  # Normalised steps in script order.
        "split": splits[0],  # The single split of every captured image.
        "n_captures": len(captures),  # Capture steps.
        "n_queries": n_queries,  # Ask steps.
    }


# ---------------------------------------------------------------------------------------------------------
# Running a script
# ---------------------------------------------------------------------------------------------------------


def _ascii_text(text: str) -> str:
    """Escape every non-ASCII character of ``text`` as ``\\uXXXX`` (UTF-16 code units for astral ones).

    Args:
        text: question as written in the script.

    Returns:
        An ASCII-only string; ASCII characters are kept unchanged.
    """
    parts: list[str] = []  # Output fragments.
    for char in text:
        code = ord(char)  # Unicode code point.
        if code < 0x80:
            parts.append(char)
        elif code <= 0xFFFF:
            parts.append(f"\\u{code:04x}")
        else:
            # Astral characters become a surrogate pair so the form stays \uXXXX, as in JSON.
            offset = code - 0x10000  # 20-bit value split across the two surrogates.
            parts.append(f"\\u{0xD800 + (offset >> 10):04x}\\u{0xDC00 + (offset & 0x3FF):04x}")
    return "".join(parts)


def _item_key(item: str | None) -> str | None:
    """Map a canonical item to its ASCII report key (``None`` stays ``None``).

    Args:
        item: canonical zh-TW item, another label, or ``None``.

    Returns:
        The ``ITEM_KEYS`` entry, ``None``, or for an unexpected label its ASCII-escaped text.
    """
    if item is None:
        return None
    # Labels outside TARGET_ITEMS cannot come from parse_query, but keep the output ASCII if one ever does.
    return _detect_eval.ITEM_KEYS.get(item, _ascii_text(item))


def _write_snapshot(frame: np.ndarray, directory: Path, taken_at: datetime) -> Path:
    """Encode ``frame`` as JPEG into ``directory`` with the ``capture._save_frame`` name layout.

    Args:
        frame: BGR uint8 array of shape ``(H, W, 3)``.
        directory: the store's resolved snapshot directory.
        taken_at: UTC capture time encoded into the file name.

    Returns:
        Path of the new JPEG (``<UTC %Y%m%dT%H%M%S%f>Z_0.jpg``).

    Raises:
        RuntimeError: JPEG encoding failed.
        FileExistsError: a snapshot with the same name already exists (never overwritten).
    """
    # Default OpenCV JPEG quality (95), as capture._save_frame uses.
    ok, encoded = cv2.imencode(".jpg", frame)
    if not ok:
        raise RuntimeError("snapshot JPEG encoding failed")
    path = directory / f"{taken_at:%Y%m%dT%H%M%S%fZ}_{_CAMERA_ID}.jpg"  # Same layout as the app's captures.
    # Exclusive creation, as in the app: an existing snapshot is never replaced.
    with path.open("xb") as stream:
        stream.write(encoded.tobytes())
    return path


def run_script(
    script: Mapping,
    *,
    detections: str,
    detector: object | None = None,
    data_dir: Path | str,
) -> dict:
    """Replay a loaded script through ``AppController(backend=LocalBackend(store)).ask_mode1``.

    Args:
        script: a ``load_script`` result.
        detections: ``"oracle"`` (annotation boxes recorded with score 1.0) or ``"model"`` (the detector's
            output on the decoded saved JPEG at its default threshold).
        detector: object with ``detect(image)`` returning ``Detection``s; required for ``"model"``.
        data_dir: folder for this run's fresh store; it must not exist yet or be empty.
            ``FINDSEE_DATA_DIR`` points at it during the run and is restored afterwards.

    Returns:
        ``{"n_captures", "n_queries", "intent_accuracy", "location_accuracy", "lastseen_accuracy",
        "per_query": [...], "per_capture": [...]}`` (``per_capture`` is an addition to LANES 3.1).

    Raises:
        ValueError: unknown ``detections``, ``"model"`` without a detector, a non-empty ``data_dir``, a
            digest mismatch, an undecodable image or a box outside its image.
        FileNotFoundError: a captured image is missing.
    """
    if detections not in DETECTION_MODES:
        raise ValueError(f"detections must be one of {DETECTION_MODES}; got {detections!r}")
    if detections == "model" and detector is None:
        raise ValueError("detections='model' needs a detector")
    root = Path(data_dir).resolve()  # Absolute store root so the variable does not depend on the cwd.
    # A fresh store: refuse a folder that already holds anything (it could be another run's or real data).
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError(f"data_dir must be a new or empty folder: {root}")
    root.mkdir(parents=True, exist_ok=True)

    previous = os.environ.get(_DATA_DIR_VAR)  # Value to restore afterwards (None = unset).
    os.environ[_DATA_DIR_VAR] = str(root)
    try:
        store = MemoryStore()  # Fresh SQLite index and snapshot folder under root/runtime.
        # The detector is attached so the backend matches the app; asks never run inference.
        start = datetime.now(timezone.utc)  # One fixed reference time for every back-dated capture.
        # Codex review C-A3 #3: retention is judged against the same fixed time, so a slow CPU cannot
        # expire a 1439-minute capture mid-run and change the score.
        backend = LocalBackend(
            store, detector=detector if detections == "model" else None, clock=lambda: start,
        )
        controller = AppController(backend=backend)  # The real app question path.

        per_query: list[dict] = []  # One scored row per ask, in script order.
        per_capture: list[dict] = []  # One row per capture with what was recorded.
        for step in script["steps"]:
            if step["kind"] == "capture":
                image = script["images"][step["image"]]  # Annotation dict of the captured image.
                # Digest, decode and box-bound checks shared with the detection report.
                source = _detect_eval._read_image(image)
                taken_at = start - timedelta(minutes=step["minutes_ago"])  # Back-dated UTC capture time.
                path = _write_snapshot(source, store.directory, taken_at)
                if detections == "oracle":
                    # Ground truth as perfect detections: isolates memory, parsing and answering.
                    found = [Detection(label, 1.0, tuple(box)) for label, box in image["objects"]]
                else:
                    # The detector sees exactly the saved JPEG pixels, as LocalBackend._index does.
                    frame = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
                    if frame is None:
                        raise ValueError(f"saved snapshot {path.name} is not decodable")
                    # No score_threshold argument: the detector's default operating threshold (0.30).
                    found = list(detector.detect(frame))
                snapshot = Snapshot(path, taken_at, step["location"], _CAMERA_ID)
                store.record(snapshot, found)
                per_capture.append(
                    {
                        "index": len(per_capture),  # 0-based capture number.
                        "image": step["image"],  # Annotation file string (ASCII in practice).
                        "minutes_ago": step["minutes_ago"],
                        "n_detections": len(found),
                        "labels": sorted(_item_key(det.label) for det in found),  # ASCII keys, sorted.
                    }
                )
                continue
            answer = controller.ask_mode1(step["question"])  # Mode1Answer from the app path.
            got_item = answer.query.item  # Canonical item the parser understood, or None.
            # Room of the answered snapshot, or None when nothing was found or the item was not understood.
            got_location = None if answer.sighting is None else answer.sighting.snapshot.location
            intent_ok = got_item == step["expect_item"]
            location_ok = got_location == step["expect_location"]
            per_query.append(
                {
                    "index": len(per_query),  # 0-based query number.
                    "question_ascii": _ascii_text(step["question"]),
                    "expect_item": _item_key(step["expect_item"]),
                    "got_item": _item_key(got_item),
                    "expect_location": step["expect_location"],
                    "got_location": got_location,
                    "intent_ok": intent_ok,
                    "location_ok": location_ok,
                    "correct": intent_ok and location_ok,
                }
            )
    finally:
        # Restore the caller's environment exactly (unset stays unset).
        if previous is None:
            os.environ.pop(_DATA_DIR_VAR, None)
        else:
            os.environ[_DATA_DIR_VAR] = previous

    n_queries = len(per_query)  # >= 1, guaranteed by load_script.
    return {
        "n_captures": len(per_capture),
        "n_queries": n_queries,
        "intent_accuracy": sum(row["intent_ok"] for row in per_query) / n_queries,
        "location_accuracy": sum(row["location_ok"] for row in per_query) / n_queries,
        "lastseen_accuracy": sum(row["correct"] for row in per_query) / n_queries,
        "per_query": per_query,
        "per_capture": per_capture,
    }


# ---------------------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser (LANES 3.1); usage errors raise ``_detect_eval._UsageError``.

    Returns:
        Configured parser that never calls ``sys.exit`` on bad arguments.
    """
    # Reuse the detection report's parser class so main returns 2 instead of exiting.
    parser = _detect_eval._Parser(prog="eval_mode1_lastseen.py", description="Mode 1 last-seen accuracy.")
    parser.add_argument("--script", required=True, help="UTF-8 JSON last-seen script")
    parser.add_argument("--image-root", default=None, help="folder the script paths are relative to (default: repo)")
    parser.add_argument("--detections", required=True, choices=DETECTION_MODES, help="oracle boxes or the model")
    parser.add_argument("--tier", default=None, choices=("E0", "E1"), help="evidence tier")
    parser.add_argument("--write-record", action="store_true", help="also write one record to --results-dir")
    parser.add_argument("--results-dir", default=None, help="record directory (default: work/results/)")
    parser.add_argument("--data-dir", default=None, help="new or empty store folder (default: work/tmp/lastseen-*)")
    parser.add_argument("--keep-store", action="store_true", help="keep the store folder after the run")
    return parser


def _resolve_tier(requested: str | None, *, detections: str, split: str) -> str:
    """Apply the LANES 3.1 tier table.

    Args:
        requested: ``--tier`` value or ``None``.
        detections: ``"oracle"`` or ``"model"``.
        split: the captured images' split.

    Returns:
        The effective tier.

    Raises:
        _UsageError: the combination is not allowed (including any ``test`` split).
    """
    if split == "test":
        raise _detect_eval._UsageError("split test is not supported by the last-seen evaluation yet")
    # Oracle proves the memory/answer path only; model on synthetic or web photos is E0; dev may be E1.
    allowed = ("E0", "E1") if detections == "model" and split == "dev" else ("E0",)
    tier = requested or allowed[-1]  # Default: the highest allowed tier (E1 for model on dev, else E0).
    if tier not in allowed:
        raise _detect_eval._UsageError(f"--tier {tier} is not allowed for {detections} detections on {split}")
    return tier


def _cleanup(run_dir: Path, *, parent: Path | None) -> None:
    """Remove the run's own store folder, then its parent only if this run created it and it is now empty.

    Args:
        run_dir: the folder this run created exclusively (everything inside is the run's).
        parent: the ``--data-dir`` folder when this run created it, else ``None`` (never touched then).
    """
    try:
        if run_dir.exists():
            shutil.rmtree(run_dir)
        if parent is not None:
            parent.rmdir()  # Succeeds only when empty: files another process added there are kept.
    except OSError as exc:
        # Not fatal for the measurement, but never silent: name what is left behind.
        print(f"warning: could not remove the run's store {run_dir}: {exc}", file=sys.stderr)


def main(
    argv: Sequence[str] | None = None,
    *,
    detector_factory: Callable[[Sequence[str]], object] | None = None,
) -> int:
    """CLI entry point: replay one script, print one ASCII JSON object, optionally write a record.

    Args:
        argv: arguments without the program name (``None`` = ``sys.argv[1:]``).
        detector_factory: ``factory(items) -> detector`` for ``--detections model``; ``None`` builds the
            real local YOLO-World detector. Never called for ``oracle``.

    Returns:
        0 on success; 2 on usage or validation errors, missing files or a failed record write (message
        on stderr, nothing on stdout, no record).
    """
    arguments = list(sys.argv[1:] if argv is None else argv)  # Kept for the record's command string.
    try:
        args = _build_parser().parse_args(arguments)
    except _detect_eval._UsageError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except SystemExit as exc:  # --help prints and exits 0 via argparse; pass its code through.
        return int(exc.code or 0)

    try:
        image_root = _REPO_ROOT if args.image_root is None else Path(args.image_root)
        script_path = Path(args.script)  # Script file as given on the command line.
        script = load_script(script_path, image_root=image_root)
        tier = _resolve_tier(args.tier, detections=args.detections, split=script["split"])
        # Store folder: the given one (new or empty), or a new stamped folder under work/tmp/.
        if args.data_dir is None:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")  # Filesystem-safe UTC stamp.
            data_dir = _REPO_ROOT / "work" / "tmp" / f"lastseen-{stamp}"
        else:
            data_dir = Path(args.data_dir)
        data_dir = data_dir.resolve()  # Absolute, so cleanup and the variable agree.
        if data_dir.exists() and (not data_dir.is_dir() or any(data_dir.iterdir())):
            raise _detect_eval._UsageError(f"--data-dir must be a new or empty folder: {data_dir}")
        git_commit: str | None = get_git_revision() if args.write_record else None  # Only for a record.

        # Build the detector once, after every cheap check passed, and only when the model is used.
        detector: object | None = None  # Stays None for oracle runs.
        use_default = detector_factory is None  # True -> real YOLO-World from local weights.
        if args.detections == "model":
            factory = _detect_eval._default_detector_factory if use_default else detector_factory
            detector = factory(TARGET_ITEMS)
    except (_detect_eval._UsageError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    created = not data_dir.exists()  # Whether the run creates the parent folder (then removes it if empty).
    # Codex review C-A3 #1: other processes may write into data_dir while the detector loads, so the run
    # works only inside a subfolder it creates exclusively, and cleanup never touches anything else.
    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")  # Unique per run (microseconds).
    run_dir = data_dir / f"run-{run_stamp}-{os.getpid()}"  # Owned by this run only.
    try:
        run_dir.mkdir(parents=True, exist_ok=False)  # Fails rather than adopting someone else's folder.
    except OSError as exc:
        print(f"error: cannot create the run's store folder {run_dir}: {exc}", file=sys.stderr)
        return 2
    try:
        metrics = run_script(script, detections=args.detections, detector=detector, data_dir=run_dir)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        if not args.keep_store:
            _cleanup(run_dir, parent=data_dir if created else None)

    if args.keep_store:
        print(f"store kept: {run_dir}", file=sys.stderr)

    if args.write_record:
        assert git_commit is not None  # Set above whenever --write-record is given.
        split = script["split"]  # Shared split of every captured image.
        sessions = sorted({image["session"] for image in script["images"].values()})  # Distinct session tags.
        detections_is_model = args.detections == "model"  # Selects the detector fields and limitation text.
        if detections_is_model:
            # Real or injected detector: its name, model file and weight digest (None for injected fakes).
            detector_info = _detect_eval._detector_description(detector, default=use_default)
        else:
            # Oracle runs use no model at all.
            detector_info = {
                "detector": "oracle (annotation boxes, score 1.0)",
                "model_file": None,
                "model_sha256": None,
            }
        record = {
            "id": make_record_id("A", f"mode1-lastseen-{args.detections}-{split}"),
            "part": "A",  # Mode 1 is Part A.
            "tier": tier,
            "git_commit": git_commit,
            "machine": f"{platform.system()} {platform.machine()}, CPU",
            "environment": (
                f"{Path(sys.prefix).name}, Python {platform.python_version()}, NumPy {np.__version__}, "
                f"OpenCV {cv2.__version__}, ultralytics {_detect_eval._package_version('ultralytics')}"
            ),
            "dataset": {
                "annotations": _detect_eval._display_path(script["annotations_path"]),
                "annotations_sha256": file_sha256(script["annotations_path"]),
                "split": split,
                "n": script["n_captures"],  # Capture steps.
                "n_images": len(script["images"]),  # Distinct captured images.
                "n_queries": script["n_queries"],  # Scored questions.
                "sessions": len(sessions),
                "session_ids": sessions,
            },
            "config": {
                "detections": args.detections,
                **detector_info,
                # Model runs use the detector's default; oracle detections all carry score 1.0.
                "score_threshold": float(DEFAULT_DETECTION_SCORE_THRESHOLD),
                "script": _detect_eval._display_path(script_path),
                "script_sha256": file_sha256(script_path),
                "retention_hours": DEFAULT_RETENTION_HOURS,
                "backend": "findsee.mode1.backend.LocalBackend via findsee.app.controller.AppController.ask_mode1",
            },
            "metrics": metrics,
            "runs": 1,
            "limitations": (
                f"{metrics['n_queries']} scripted queries over {metrics['n_captures']} captures of {split} images "
                f"from {len(sessions)} sessions; one run; typed questions (no ASR); "
                + (
                    "detections from the model on the saved JPEG at the operating threshold."
                    if detections_is_model
                    else "oracle detections (annotation boxes) isolate memory, parsing and answering from detection."
                )
            ),
            "command": shlex.join(["python", "eval/eval_mode1_lastseen.py", *arguments]),
        }
        try:
            record_path = write_record(record, results_dir=args.results_dir)
        except (ValueError, OSError) as exc:
            # Keep the measured numbers on stderr so a failed write never loses a run.
            print(f"error: record not written: {exc}", file=sys.stderr)
            print(json.dumps({"metrics": metrics}, ensure_ascii=True, allow_nan=False), file=sys.stderr)
            return 2
        print(f"record: {record_path}", file=sys.stderr)

    print(json.dumps(metrics, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

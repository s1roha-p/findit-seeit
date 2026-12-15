"""Blind contract tests for ``eval/eval_mode1_detect.py`` (Part A, backlog B-01).

Written only against the frozen interface in
``work/claude-main/A-20261212T1526Z-claude-08d5/LANES.md`` sections 0, 1.2 and 1.3, without reading the
implementation. Nothing listed in section 1.3 (message text, JSON key order, free-text record strings, extra
dataset/config keys, float formatting beyond threshold keys, non-JSON console text, model weights) is asserted.

Every test is offline: images are synthetic solid-colour PNGs written into ``tmp_path`` with ``cv2.imencode``,
the detector is an in-memory fake whose ``detect(image, *, score_threshold)`` returns fixed ``Detection``s and
records its calls, and ``main`` always receives a fake ``detector_factory`` so no real model is ever built.
"""

from __future__ import annotations

import copy  # deep copies of the base annotation document before each mutation
import hashlib  # SHA-256 of the synthetic PNG bytes for the annotation "sha256" field
import json  # writing annotation files and decoding stdout / record files
import math  # float("nan") / inf inputs for threshold validation cases
import pathlib  # typing and path joins for tmp_path based fixtures
import re  # record id pattern check

import cv2  # PNG encoding of synthetic images (the module under test decodes them with cv2.imdecode)
import numpy as np  # synthetic image arrays (H, W, 3) uint8
import pytest  # fixtures, parametrization, approx and raises

from eval import eval_mode1_detect as m  # module under test (written in parallel by lane W2)
from eval import records  # record validation helpers the written record must satisfy
from findsee.config import TARGET_ITEMS  # canonical zh-TW item labels in WORK_SPLIT order
from findsee.types import Detection  # detector output type (label, score, box)

# Canonical labels used below, taken by index from TARGET_ITEMS so this source stays ASCII-only.
GLASSES = TARGET_ITEMS[0]  # reading glasses, ASCII key "reading_glasses"
DRUG_BAG = TARGET_ITEMS[1]  # drug bag, ASCII key "drug_bag"
REMOTE = TARGET_ITEMS[2]  # remote control, ASCII key "remote"
KEYS = TARGET_ITEMS[3]  # keys, ASCII key "keys"
WALLET = TARGET_ITEMS[4]  # wallet, ASCII key "wallet"
PHONE = TARGET_ITEMS[5]  # phone, ASCII key "phone"
CUP = TARGET_ITEMS[6]  # cup, ASCII key "cup"

# ASCII keys in TARGET_ITEMS order exactly as frozen in LANES.md section 1.2.
EXPECTED_ITEM_KEYS = ("reading_glasses", "drug_bag", "remote", "keys", "wallet", "phone", "cup")

# Fields every per-label summary must carry (summarize contract); extra keys are not forbidden here.
SUMMARY_FIELDS = {"gt", "tp", "fp", "fn", "recall", "precision"}

# Synthetic image size in pixels used by most tests: width 64, height 48 (boxes must fit inside).
IMG_W = 64  # image width in pixels (x range is [0, 64))
IMG_H = 48  # image height in pixels (y range is [0, 48))

# Sentinel meaning "leave the sha256 key out of the annotation entry entirely".
_ABSENT = object()

# A clean 40-hex fake commit used when a test must write an E2 record (E2 rejects "+dirty"/"unknown").
_FAKE_COMMIT = "a" * 40


# --------------------------------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------------------------------


def _png_bytes(value: int, width: int = IMG_W, height: int = IMG_H) -> bytes:
    """Encode a solid (height, width, 3) uint8 image filled with ``value`` as PNG bytes.

    The fill value doubles as an image identifier: PNG is lossless and IMREAD_COLOR keeps 3 channels, so the
    fake detector can read ``image[0, 0, 0]`` to know which file it was given.
    """
    # Solid colour array; every pixel and channel equals ``value`` (0..255).
    image = np.full((height, width, 3), value, dtype=np.uint8)
    # cv2.imencode returns (ok flag, 1-D uint8 buffer).
    ok, buffer = cv2.imencode(".png", image)
    assert ok, "cv2.imencode failed to build a synthetic PNG"
    return buffer.tobytes()


def _write_image(root: pathlib.Path, rel: str, value: int, width: int = IMG_W, height: int = IMG_H) -> bytes:
    """Write a synthetic PNG at ``root / rel`` (creating parent folders) and return its bytes."""
    # Destination path; ``rel`` uses forward slashes as the annotation contract requires.
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _png_bytes(value, width, height)
    path.write_bytes(data)
    return data


def _sha(data: bytes) -> str:
    """Return the lowercase 64-hex SHA-256 of ``data``."""
    return hashlib.sha256(data).hexdigest()


def _entry(file: str, *, split: str = "synthetic", session: str = "s01", objects=(), sha256=_ABSENT) -> dict:
    """Build one annotation image entry; ``objects`` is a sequence of (label, [x1, y1, x2, y2])."""
    # Objects are written as {"label", "box"} dicts with list boxes, the JSON form the contract defines.
    entry = {
        "file": file,
        "split": split,
        "session": session,
        "objects": [{"label": label, "box": list(box)} for label, box in objects],
    }
    # Only add sha256 when the caller supplied one (a value or None); _ABSENT leaves the key out.
    if sha256 is not _ABSENT:
        entry["sha256"] = sha256
    return entry


def _write_annotations(path: pathlib.Path, document) -> pathlib.Path:
    """Serialize ``document`` (any JSON value) as UTF-8 JSON at ``path`` and return the path."""
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _doc(*entries: dict) -> dict:
    """Wrap image entries in a version-1 annotation document."""
    return {"version": 1, "images": list(entries)}


class FakeDetector:
    """Offline stand-in for ``findsee.mode1.detect.Detector``.

    ``by_value`` maps an image fill value (``image[0, 0, 0]``) to the detections returned for that image.
    Every call is recorded with the image shape/dtype, the identifying value and the ``score_threshold``.
    Like the real detector (LANES 1.1) it only returns detections with ``score >= score_threshold``.
    """

    def __init__(self, by_value: dict | None = None) -> None:
        """Store the per-image detection table and start an empty call log."""
        # {fill value: [Detection, ...]}; images not in the table get no detections.
        self.by_value = dict(by_value or {})
        # One dict per detect() call, in call order.
        self.calls: list[dict] = []

    def detect(self, image, *, score_threshold):
        """Record the call and return this image's detections at or above ``score_threshold``."""
        # Identify the image by its top-left pixel (solid fill), then log what the evaluator passed.
        value = int(image[0, 0, 0])
        self.calls.append(
            {"shape": tuple(image.shape), "dtype": image.dtype, "value": value, "score_threshold": score_threshold}
        )
        return [d for d in self.by_value.get(value, []) if d.score >= score_threshold]


class FakeFactory:
    """Callable ``detector_factory(items)`` that returns a prepared FakeDetector and logs each call."""

    def __init__(self, detector: FakeDetector) -> None:
        """Keep the detector to hand out and an empty call log."""
        self.detector = detector  # the FakeDetector returned on every call
        self.calls: list = []  # the ``items`` argument of each call

    def __call__(self, items):
        """Log ``items`` and return the prepared detector."""
        self.calls.append(items)
        return self.detector


def _run_main(argv: list[str], factory, capsys) -> tuple[int, str, str]:
    """Call ``m.main`` and return (exit code, stdout, stderr).

    The contract says usage errors "return 2"; an argparse-based CLI could also raise ``SystemExit(2)``. This
    helper accepts either form so the test does not guess the mechanism (listed as an ambiguity in W3_record.md).
    """
    try:
        code = m.main(argv, detector_factory=factory)
    except SystemExit as exc:  # argparse-style usage failure
        code = exc.code
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _reject_constant(token):
    """Fail on NaN / Infinity tokens that Python's json decoder would otherwise accept."""
    pytest.fail(f"non-JSON numeric token in stdout: {token}")


def _parse_stdout(out: str) -> dict:
    """Assert stdout is exactly one ASCII JSON object and return it."""
    assert out.isascii(), "stdout must be ASCII (ensure_ascii=True)"
    # json.loads raises on trailing text, so this also proves stdout holds a single JSON value.
    value = json.loads(out, parse_constant=_reject_constant)
    assert isinstance(value, dict)
    return value


def _no_files(results_dir: pathlib.Path) -> bool:
    """True when ``results_dir`` is missing or holds no entries (nothing was written)."""
    return not results_dir.exists() or not any(results_dir.iterdir())


def _patch_git(monkeypatch) -> None:
    """Make get_git_revision return a clean fake commit wherever the module may look it up."""
    fake = lambda *args, **kwargs: _FAKE_COMMIT  # noqa: E731 - tiny stand-in for the read-only git query
    # Cover both `from eval.records import get_git_revision` and `records.get_git_revision()` styles.
    monkeypatch.setattr(m, "get_git_revision", fake, raising=False)
    monkeypatch.setattr(records, "get_git_revision", fake)


# --------------------------------------------------------------------------------------------------------------
# Group 1: module constants
# --------------------------------------------------------------------------------------------------------------


def test_constants():
    """IOU_THRESHOLD, DEFAULT_THRESHOLDS and VALID_SPLITS hold the frozen values."""
    assert m.IOU_THRESHOLD == 0.5
    assert tuple(m.DEFAULT_THRESHOLDS) == (0.05, 0.10, 0.20, 0.30)
    # LANES 1S (lead amendment after W3 finished) added "web" for public reference photos.
    assert tuple(m.VALID_SPLITS) == ("synthetic", "dev", "test", "web")


def test_item_keys_order_and_values():
    """ITEM_KEYS maps every canonical TARGET_ITEMS entry, in order, to its frozen ASCII key."""
    assert list(m.ITEM_KEYS.keys()) == list(TARGET_ITEMS)
    assert list(m.ITEM_KEYS.values()) == list(EXPECTED_ITEM_KEYS)


# --------------------------------------------------------------------------------------------------------------
# Group 2: load_annotations
# --------------------------------------------------------------------------------------------------------------


def _base_doc() -> dict:
    """A valid two-image document used as the starting point of every reject case."""
    return _doc(
        _entry("a.png", objects=[("phone", [1, 2, 10, 20])], sha256="0" * 64),
        _entry("sub/b.png", split="dev", session="s02", objects=[]),
    )


def test_load_annotations_valid_document(tmp_path):
    """A valid file yields one dict per image with file, path, split, session, sha256 and canonical objects."""
    # Third entry uses sha256 null, which the contract allows like an absent key.
    doc = _doc(
        _entry("a.png", objects=[("phone", [1, 2, 10, 20]), (CUP, [0, 0, 5, 5])], sha256="ab" * 32),
        _entry("sub/b.png", split="dev", session="S-2_x", objects=[]),
        _entry("c.png", split="test", session="s3", objects=[("reading glasses", [3, 4, 9, 8])], sha256=None),
    )
    path = _write_annotations(tmp_path / "ann.json", doc)
    images = m.load_annotations(path, image_root=tmp_path)
    assert isinstance(images, list) and len(images) == 3
    first, second, third = images
    # File string is kept as given; path is image_root / file.
    assert first["file"] == "a.png"
    assert first["path"] == tmp_path / "a.png"
    assert isinstance(first["path"], pathlib.Path)
    assert first["split"] == "synthetic" and first["session"] == "s01"
    assert first["sha256"] == "ab" * 32
    # English alias "phone" is canonicalised; an already canonical label stays canonical; boxes become tuples.
    assert first["objects"] == [(PHONE, (1, 2, 10, 20)), (CUP, (0, 0, 5, 5))]
    assert second["path"] == tmp_path / "sub/b.png"
    assert second["sha256"] is None  # absent key -> None
    assert second["objects"] == []  # an empty list is a valid negative image
    assert second["session"] == "S-2_x"
    assert third["sha256"] is None  # explicit null -> None
    assert third["objects"] == [(GLASSES, (3, 4, 9, 8))]


def test_load_annotations_does_not_open_images(tmp_path):
    """Loading succeeds when none of the listed image files exist (images are not opened)."""
    path = _write_annotations(tmp_path / "ann.json", _base_doc())
    images = m.load_annotations(path, image_root=tmp_path / "missing_root")
    assert [img["file"] for img in images] == ["a.png", "sub/b.png"]


def test_load_annotations_session_length_limit_ok(tmp_path):
    """A 64-character session (1 leading + 63 more) matches the frozen pattern."""
    doc = _doc(_entry("a.png", session="a" * 64))
    images = m.load_annotations(_write_annotations(tmp_path / "ann.json", doc), image_root=tmp_path)
    assert images[0]["session"] == "a" * 64


def _set(path_keys, value):
    """Return a mutation that sets doc[...path_keys] = value (path through dicts/lists)."""

    def mutate(doc):
        target = doc
        for key in path_keys[:-1]:
            target = target[key]
        target[path_keys[-1]] = value
        return doc

    return mutate


def _delete(path_keys):
    """Return a mutation that deletes doc[...path_keys]."""

    def mutate(doc):
        target = doc
        for key in path_keys[:-1]:
            target = target[key]
        del target[path_keys[-1]]
        return doc

    return mutate


def _replace(value):
    """Return a mutation that discards the base document and uses ``value`` instead."""
    return lambda doc: value


# Shorthand path to the first object of the first image.
_OBJ0 = ("images", 0, "objects", 0)

# (case id, mutation) pairs; each mutation turns the valid base document into one bullet of LANES 1.2.
_REJECT_CASES = [
    # Top level, version, images.
    ("top-level-list", _replace([])),
    ("top-level-string", _replace("x")),
    ("version-missing", _delete(("version",))),
    ("version-2", _set(("version",), 2)),
    ("version-str", _set(("version",), "1")),
    ("version-float", _set(("version",), 1.0)),
    ("images-missing", _delete(("images",))),
    ("images-empty", _set(("images",), [])),
    ("images-dict", _set(("images",), {})),
    # Image entry shape.
    ("entry-not-object", _set(("images", 0), "a.png")),
    ("entry-no-file", _delete(("images", 0, "file"))),
    ("entry-no-split", _delete(("images", 0, "split"))),
    ("entry-no-session", _delete(("images", 0, "session"))),
    ("entry-no-objects", _delete(("images", 0, "objects"))),
    # file rules.
    ("file-empty", _set(("images", 0, "file"), "")),
    ("file-int", _set(("images", 0, "file"), 5)),
    ("file-leading-slash", _set(("images", 0, "file"), "/a.png")),
    ("file-backslash", _set(("images", 0, "file"), "sub\\a.png")),
    ("file-dotdot", _set(("images", 0, "file"), "sub/" + ".." + "/a.png")),
    ("file-dotdot-leading", _set(("images", 0, "file"), ".." + "/a.png")),
    ("file-dot", _set(("images", 0, "file"), "./a.png")),
    ("file-dot-middle", _set(("images", 0, "file"), "sub/./a.png")),
    ("file-empty-segment", _set(("images", 0, "file"), "sub//a.png")),
    ("file-trailing-slash", _set(("images", 0, "file"), "sub/")),
    ("file-duplicate", _set(("images", 1, "file"), "a.png")),
    # split rules.
    ("split-unknown", _set(("images", 0, "split"), "train")),
    ("split-int", _set(("images", 0, "split"), 1)),
    # session rules.
    ("session-empty", _set(("images", 0, "session"), "")),
    ("session-space", _set(("images", 0, "session"), "s 01")),
    ("session-leading-underscore", _set(("images", 0, "session"), "_s01")),
    ("session-leading-hyphen", _set(("images", 0, "session"), "-s01")),
    ("session-too-long", _set(("images", 0, "session"), "a" * 65)),
    ("session-trailing-newline", _set(("images", 0, "session"), "s01\n")),
    ("session-int", _set(("images", 0, "session"), 1)),
    # sha256 rules.
    ("sha-uppercase", _set(("images", 0, "sha256"), "AB" * 32)),
    ("sha-short", _set(("images", 0, "sha256"), "0" * 63)),
    ("sha-long", _set(("images", 0, "sha256"), "0" * 65)),
    ("sha-nonhex", _set(("images", 0, "sha256"), "g" * 64)),
    ("sha-int", _set(("images", 0, "sha256"), 0)),
    # objects container and object shape.
    ("objects-str", _set(("images", 0, "objects"), "phone")),
    ("objects-dict", _set(("images", 0, "objects"), {})),
    ("objects-null", _set(("images", 0, "objects"), None)),
    ("object-not-object", _set(_OBJ0, ["phone", [1, 2, 10, 20]])),
    ("object-extra-key", _set(_OBJ0, {"label": "phone", "box": [1, 2, 10, 20], "score": 1})),
    ("object-no-box", _set(_OBJ0, {"label": "phone"})),
    ("object-no-label", _set(_OBJ0, {"box": [1, 2, 10, 20]})),
    # label rules.
    ("label-unknown", _set(_OBJ0 + ("label",), "banana")),
    ("label-wrong-case", _set(_OBJ0 + ("label",), "Phone")),
    ("label-int", _set(_OBJ0 + ("label",), 5)),
    # box rules.
    ("box-three", _set(_OBJ0 + ("box",), [1, 2, 10])),
    ("box-five", _set(_OBJ0 + ("box",), [1, 2, 10, 20, 30])),
    ("box-float", _set(_OBJ0 + ("box",), [1.0, 2, 10, 20])),
    ("box-bool", _set(_OBJ0 + ("box",), [True, 2, 10, 20])),
    ("box-str", _set(_OBJ0 + ("box",), ["1", 2, 10, 20])),
    ("box-dict", _set(_OBJ0 + ("box",), {"x1": 1})),
    ("box-negative", _set(_OBJ0 + ("box",), [-1, 2, 10, 20])),
    ("box-x-equal", _set(_OBJ0 + ("box",), [10, 2, 10, 20])),
    ("box-x-reversed", _set(_OBJ0 + ("box",), [11, 2, 10, 20])),
    ("box-y-equal", _set(_OBJ0 + ("box",), [1, 20, 10, 20])),
    ("box-y-reversed", _set(_OBJ0 + ("box",), [1, 21, 10, 20])),
]


@pytest.mark.parametrize("mutate", [case[1] for case in _REJECT_CASES], ids=[case[0] for case in _REJECT_CASES])
def test_load_annotations_rejects(tmp_path, mutate):
    """Each invalid document from LANES 1.2's reject list raises ValueError."""
    # Start from a deep copy so cases never share nested lists/dicts.
    doc = mutate(copy.deepcopy(_base_doc()))
    path = _write_annotations(tmp_path / "ann.json", doc)
    with pytest.raises(ValueError):
        m.load_annotations(path, image_root=tmp_path)


# --------------------------------------------------------------------------------------------------------------
# Group 3: box_iou
# --------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        # Partial overlap: intersection 5x10=50, union 100+100-50=150.
        ((0, 0, 10, 10), (5, 0, 15, 10), 50 / 150),
        # Containment: inner 4x4=16 inside 10x10=100 -> 16/100.
        ((0, 0, 10, 10), (2, 2, 6, 6), 16 / 100),
        # Identity -> 1.0.
        ((3, 4, 13, 9), (3, 4, 13, 9), 1.0),
        # Edge touch on x=10 (half-open boxes share no pixel) -> 0.0.
        ((0, 0, 10, 10), (10, 0, 20, 10), 0.0),
        # Edge touch on y=10 -> 0.0.
        ((0, 0, 10, 10), (0, 10, 10, 20), 0.0),
        # Corner touch -> 0.0.
        ((0, 0, 10, 10), (10, 10, 20, 20), 0.0),
        # Fully disjoint -> 0.0.
        ((0, 0, 10, 10), (30, 30, 40, 40), 0.0),
        # Exactly one half: 10x5 box inside 10x10 box -> 50/100.
        ((0, 0, 10, 10), (0, 0, 10, 5), 0.5),
    ],
    ids=["overlap", "containment", "identity", "touch-x", "touch-y", "touch-corner", "disjoint", "half"],
)
def test_box_iou_values_and_symmetry(a, b, expected):
    """box_iou gives intersection over union for half-open boxes, 0.0 on touch, and is symmetric."""
    assert m.box_iou(a, b) == pytest.approx(expected)
    assert m.box_iou(b, a) == pytest.approx(expected)
    # Result must be a float in [0, 1].
    value = m.box_iou(a, b)
    assert isinstance(value, float) and 0.0 <= value <= 1.0


# --------------------------------------------------------------------------------------------------------------
# Group 4: match_image
# --------------------------------------------------------------------------------------------------------------


def _det(label: str, score: float, box) -> Detection:
    """Shorthand for a Detection with an int-tuple box."""
    return Detection(label=label, score=score, box=tuple(box))


def test_match_image_empty():
    """No objects and no detections give empty counts and empty confusions."""
    result = m.match_image([], [])
    assert result == {"counts": {}, "confusions": {}}


def test_match_image_greedy_by_score_not_optimal():
    """Detections are matched in descending score order to the best-IoU free object, even if not optimal.

    GT1=(0,0,10,10), GT2=(4,0,14,10). High-score D1=(1,0,11,10): IoU GT1 = 90/110 = 0.818, GT2 = 70/130 = 0.538,
    so it takes GT1. Low-score D2 equals GT1 (IoU 1) but GT1 is taken and its IoU with GT2 is 60/140 = 0.43 < 0.5,
    so it is an FP and GT2 is an FN. D2 is listed first to prove the input order is not the match order.
    """
    objects = [(PHONE, (0, 0, 10, 10)), (PHONE, (4, 0, 14, 10))]
    detections = [_det(PHONE, 0.4, (0, 0, 10, 10)), _det(PHONE, 0.9, (1, 0, 11, 10))]
    result = m.match_image(objects, detections)
    assert result["counts"] == {PHONE: {"tp": 1, "fp": 1, "fn": 1}}
    assert result["confusions"] == {}


@pytest.mark.parametrize(
    ("order", "expected_counts", "expected_confusions"),
    [
        # A first: A (IoU 1) takes the phone; B is FP and overlaps the cup at 80/120 = 0.667 -> confusion.
        ("AB", {PHONE: {"tp": 1, "fp": 1, "fn": 0}, CUP: {"tp": 0, "fp": 0, "fn": 1}}, {(CUP, PHONE): 1}),
        # B first: B (IoU 80/120 = 0.667) takes the phone; A is FP and overlaps the cup at 60/140 = 0.43 -> none.
        ("BA", {PHONE: {"tp": 1, "fp": 1, "fn": 0}, CUP: {"tp": 0, "fp": 0, "fn": 1}}, {}),
    ],
)
def test_match_image_equal_scores_keep_input_order(order, expected_counts, expected_confusions):
    """With equal scores, the detection listed first is matched first (observable through the confusion)."""
    # Phone GT P=(0,0,10,10); cup GT C=(4,0,14,10).
    objects = [(PHONE, (0, 0, 10, 10)), (CUP, (4, 0, 14, 10))]
    # A is identical to P; B=(2,0,12,10) overlaps P at 0.667 and C at 0.667; both score 0.5.
    det_a = _det(PHONE, 0.5, (0, 0, 10, 10))
    det_b = _det(PHONE, 0.5, (2, 0, 12, 10))
    detections = [det_a, det_b] if order == "AB" else [det_b, det_a]
    result = m.match_image(objects, detections)
    assert result["counts"] == expected_counts
    assert result["confusions"] == expected_confusions


@pytest.mark.parametrize(
    ("objects_first", "expected"),
    [
        # GT1 earlier: D1 (equal IoU 80/120 with both) takes GT1, D2 (identical to GT2) takes GT2 -> 2 TP.
        ("GT1", {"tp": 2, "fp": 0, "fn": 0}),
        # GT2 earlier: D1 takes GT2; D2's IoU with GT1 is 60/140 = 0.43 -> FP, GT1 FN.
        ("GT2", {"tp": 1, "fp": 1, "fn": 1}),
    ],
)
def test_match_image_equal_iou_takes_earlier_object(objects_first, expected):
    """When a detection has equal IoU with two free same-label objects, the earlier object is matched."""
    gt1 = (PHONE, (0, 0, 10, 10))  # left object
    gt2 = (PHONE, (4, 0, 14, 10))  # right object
    objects = [gt1, gt2] if objects_first == "GT1" else [gt2, gt1]
    # D1 sits exactly between the two objects; D2 (lower score) is identical to GT2.
    detections = [_det(PHONE, 0.9, (2, 0, 12, 10)), _det(PHONE, 0.6, (4, 0, 14, 10))]
    result = m.match_image(objects, detections)
    assert result["counts"] == {PHONE: expected}


def test_match_image_duplicate_detection_is_fp():
    """A second detection on an already matched object counts as an FP, not a second TP."""
    objects = [(CUP, (0, 0, 10, 10))]
    detections = [_det(CUP, 0.9, (0, 0, 10, 10)), _det(CUP, 0.8, (0, 0, 10, 10))]
    result = m.match_image(objects, detections)
    assert result["counts"] == {CUP: {"tp": 1, "fp": 1, "fn": 0}}
    # Same-label overlap is never a confusion.
    assert result["confusions"] == {}


def test_match_image_wrong_label_is_confusion():
    """A detection with the wrong label on an object is an FP of its label, an FN of the object, a confusion."""
    objects = [(PHONE, (0, 0, 10, 10))]
    detections = [_det(CUP, 0.9, (0, 0, 10, 10))]
    result = m.match_image(objects, detections)
    # Both labels get a counts key because each is present in objects or detections.
    assert result["counts"] == {PHONE: {"tp": 0, "fp": 0, "fn": 1}, CUP: {"tp": 0, "fp": 1, "fn": 0}}
    assert result["confusions"] == {(PHONE, CUP): 1}


@pytest.mark.parametrize(("first", "expected_gt"), [("cup", CUP), ("wallet", WALLET)])
def test_match_image_confusion_equal_iou_takes_earlier_object(first, expected_gt):
    """An FP detection with equal IoU to two other-label objects is confused with the earlier one."""
    cup = (CUP, (0, 0, 10, 10))  # IoU with the detection 80/120
    wallet = (WALLET, (4, 0, 14, 10))  # IoU with the detection 80/120 as well
    objects = [cup, wallet] if first == "cup" else [wallet, cup]
    result = m.match_image(objects, [_det(PHONE, 0.7, (2, 0, 12, 10))])
    assert result["confusions"] == {(expected_gt, PHONE): 1}


def test_match_image_confusion_below_threshold_absent():
    """A wrong-label FP whose best other-label IoU is below the threshold adds no confusion entry."""
    # IoU (0,0,10,10) vs (6,0,16,10) = 40/160 = 0.25 < 0.5.
    result = m.match_image([(PHONE, (0, 0, 10, 10))], [_det(CUP, 0.9, (6, 0, 16, 10))])
    assert result["counts"] == {PHONE: {"tp": 0, "fp": 0, "fn": 1}, CUP: {"tp": 0, "fp": 1, "fn": 0}}
    assert result["confusions"] == {}


def test_match_image_iou_exactly_threshold_counts():
    """IoU equal to the threshold (0.5) is a match (>=), and a lower IoU is not."""
    objects = [(KEYS, (0, 0, 10, 10))]
    # (0,0,10,5) vs (0,0,10,10): 50/100 = 0.5 exactly.
    hit = m.match_image(objects, [_det(KEYS, 0.9, (0, 0, 10, 5))])
    assert hit["counts"] == {KEYS: {"tp": 1, "fp": 0, "fn": 0}}
    # (0,0,10,4): 40/100 = 0.4 < 0.5 -> FP + FN.
    miss = m.match_image(objects, [_det(KEYS, 0.9, (0, 0, 10, 4))])
    assert miss["counts"] == {KEYS: {"tp": 0, "fp": 1, "fn": 1}}


def test_match_image_custom_iou_threshold():
    """The iou_threshold keyword changes the match decision."""
    objects = [(REMOTE, (0, 0, 10, 10))]
    detections = [_det(REMOTE, 0.9, (0, 0, 10, 4))]  # IoU 0.4
    result = m.match_image(objects, detections, iou_threshold=0.3)
    assert result["counts"] == {REMOTE: {"tp": 1, "fp": 0, "fn": 0}}


def test_match_image_objects_only_are_fn():
    """Objects with no detections are FNs and still get a counts key."""
    result = m.match_image([(DRUG_BAG, (0, 0, 10, 10)), (DRUG_BAG, (20, 20, 30, 30))], [])
    assert result["counts"] == {DRUG_BAG: {"tp": 0, "fp": 0, "fn": 2}}
    assert result["confusions"] == {}


# --------------------------------------------------------------------------------------------------------------
# Group 5: summarize
# --------------------------------------------------------------------------------------------------------------


def test_summarize_ratios_and_all():
    """summarize adds gt, recall, precision per label and an "all" entry over the summed counts."""
    counts = {
        PHONE: {"tp": 2, "fp": 1, "fn": 2},  # gt 4, recall 0.5, precision 2/3
        CUP: {"tp": 0, "fp": 3, "fn": 0},  # gt 0 -> recall None; precision 0/3 = 0.0
        WALLET: {"tp": 0, "fp": 0, "fn": 1},  # gt 1, recall 0.0; tp+fp == 0 -> precision None
    }
    summary = m.summarize(counts)
    assert set(summary) == {PHONE, CUP, WALLET, "all"}
    phone = summary[PHONE]
    assert (phone["gt"], phone["tp"], phone["fp"], phone["fn"]) == (4, 2, 1, 2)
    assert phone["recall"] == pytest.approx(0.5)
    assert phone["precision"] == pytest.approx(2 / 3)
    assert summary[CUP]["recall"] is None
    assert summary[CUP]["precision"] == 0.0
    assert summary[WALLET]["recall"] == 0.0
    assert summary[WALLET]["precision"] is None
    # "all": tp 2, fp 4, fn 3 -> gt 5, recall 2/5, precision 2/6.
    total = summary["all"]
    assert (total["gt"], total["tp"], total["fp"], total["fn"]) == (5, 2, 4, 3)
    assert total["recall"] == pytest.approx(2 / 5)
    assert total["precision"] == pytest.approx(2 / 6)
    for entry in summary.values():
        assert SUMMARY_FIELDS <= set(entry)


def test_summarize_empty_counts_all_none():
    """With no labels, "all" exists with zero counts and None ratios (never zero for a missing ratio)."""
    summary = m.summarize({})
    total = summary["all"]
    assert (total["gt"], total["tp"], total["fp"], total["fn"]) == (0, 0, 0, 0)
    assert total["recall"] is None and total["precision"] is None


# --------------------------------------------------------------------------------------------------------------
# Group 6: evaluate
# --------------------------------------------------------------------------------------------------------------


def _load(tmp_path: pathlib.Path, *entries: dict) -> list[dict]:
    """Write the entries as an annotation file under tmp_path and load them through load_annotations."""
    path = _write_annotations(tmp_path / "ann.json", _doc(*entries))
    return m.load_annotations(path, image_root=tmp_path)


def test_evaluate_single_detect_call_per_image_with_min_threshold(tmp_path):
    """detect() is called exactly once per image, as a keyword, with the minimum of the threshold set."""
    _write_image(tmp_path, "a.png", 10)
    _write_image(tmp_path, "b.png", 20)
    images = _load(tmp_path, _entry("a.png"), _entry("b.png"))
    detector = FakeDetector()
    m.evaluate(images, detector, thresholds=(0.20, 0.10))
    # Two images -> two calls; each image seen once; min(0.10, 0.20, operating 0.30) = 0.10.
    assert len(detector.calls) == 2
    assert sorted(call["value"] for call in detector.calls) == [10, 20]
    for call in detector.calls:
        assert call["score_threshold"] == pytest.approx(0.10)
        # Decoded with IMREAD_COLOR: (H, W, 3) uint8.
        assert call["shape"] == (IMG_H, IMG_W, 3)
        assert call["dtype"] == np.uint8


def test_evaluate_operating_threshold_always_present(tmp_path):
    """The operating threshold 0.30 is added to the requested set; the min threshold is then 0.30."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(tmp_path, _entry("a.png"))
    detector = FakeDetector()
    result = m.evaluate(images, detector, thresholds=(0.5,))
    assert set(result["thresholds"]) == {"0.30", "0.50"}
    assert detector.calls[0]["score_threshold"] == pytest.approx(0.30)
    assert result["operating_threshold"] == pytest.approx(0.30)
    assert result["iou_threshold"] == pytest.approx(0.5)


def test_evaluate_default_and_deduplicated_thresholds(tmp_path):
    """Default thresholds give the four frozen keys; duplicates collapse to one key each."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(tmp_path, _entry("a.png"))
    default = m.evaluate(images, FakeDetector())
    assert set(default["thresholds"]) == {"0.05", "0.10", "0.20", "0.30"}
    dedup = m.evaluate(images, FakeDetector(), thresholds=(0.10, 0.10, 0.30))
    assert set(dedup["thresholds"]) == {"0.10", "0.30"}


def test_evaluate_per_threshold_filtering_and_all(tmp_path):
    """Each threshold keeps only detections with score >= t before matching."""
    _write_image(tmp_path, "a.png", 10)
    # Phone object on the left; nothing on the right.
    images = _load(tmp_path, _entry("a.png", objects=[("phone", [0, 0, 20, 20])]))
    detector = FakeDetector(
        {
            10: [
                _det(PHONE, 0.25, (0, 0, 20, 20)),  # TP at 0.20, filtered out at 0.30
                _det(CUP, 0.50, (40, 20, 60, 40)),  # FP at both thresholds, no overlap with the phone
            ]
        }
    )
    result = m.evaluate(images, detector, thresholds=(0.20,))
    low = result["thresholds"]["0.20"]
    high = result["thresholds"]["0.30"]
    assert (low["items"]["phone"]["tp"], low["items"]["phone"]["fn"]) == (1, 0)
    assert (high["items"]["phone"]["tp"], high["items"]["phone"]["fn"]) == (0, 1)
    assert low["items"]["cup"]["fp"] == 1 and high["items"]["cup"]["fp"] == 1
    # "all" sums: at 0.20 tp 1 fp 1 fn 0; at 0.30 tp 0 fp 1 fn 1.
    assert (low["all"]["tp"], low["all"]["fp"], low["all"]["fn"]) == (1, 1, 0)
    assert (high["all"]["tp"], high["all"]["fp"], high["all"]["fn"]) == (0, 1, 1)
    assert low["all"]["recall"] == pytest.approx(1.0) and low["all"]["precision"] == pytest.approx(0.5)
    assert high["all"]["recall"] == 0.0 and high["all"]["precision"] == 0.0
    # No overlap between the cup FP and the phone -> no confusion.
    assert low["confusions"] == [] and high["confusions"] == []


def test_evaluate_every_item_key_present(tmp_path):
    """Every target item appears under its ASCII key; absent items have zero counts and None ratios."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(tmp_path, _entry("a.png", objects=[("phone", [0, 0, 20, 20])]))
    result = m.evaluate(images, FakeDetector({10: [_det(PHONE, 0.9, (0, 0, 20, 20))]}), thresholds=(0.30,))
    items = result["thresholds"]["0.30"]["items"]
    assert set(items) == set(EXPECTED_ITEM_KEYS)
    for key in EXPECTED_ITEM_KEYS:
        assert SUMMARY_FIELDS <= set(items[key])
        if key == "phone":
            continue
        entry = items[key]
        assert (entry["gt"], entry["tp"], entry["fp"], entry["fn"]) == (0, 0, 0, 0)
        assert entry["recall"] is None and entry["precision"] is None
    assert items["phone"]["recall"] == pytest.approx(1.0)
    assert items["phone"]["precision"] == pytest.approx(1.0)


def test_evaluate_confusions_list_sorted(tmp_path):
    """Confusions are a list of {gt, predicted, count} with ASCII keys, sorted by (gt, predicted)."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(
        tmp_path,
        _entry("a.png", objects=[("phone", [0, 0, 10, 10]), ("cup", [30, 30, 40, 40])]),
    )
    detector = FakeDetector(
        {
            10: [
                _det(CUP, 0.9, (0, 0, 10, 10)),  # cup predicted on the phone -> (phone, cup)
                _det(WALLET, 0.8, (30, 30, 40, 40)),  # wallet predicted on the cup -> (cup, wallet)
            ]
        }
    )
    result = m.evaluate(images, detector, thresholds=(0.30,))
    assert result["thresholds"]["0.30"]["confusions"] == [
        {"gt": "cup", "predicted": "wallet", "count": 1},
        {"gt": "phone", "predicted": "cup", "count": 1},
    ]


def test_evaluate_counts_and_per_image(tmp_path):
    """n_images, n_sessions and per_image (operating threshold, input order) follow the contract."""
    _write_image(tmp_path, "b.png", 20)
    _write_image(tmp_path, "a.png", 10)
    _write_image(tmp_path, "c.png", 30)
    images = _load(
        tmp_path,
        # Input order b, a, c; sessions s1, s1, s2 -> 2 sessions.
        _entry("b.png", session="s1", objects=[("cup", [0, 0, 10, 10])]),
        _entry("a.png", session="s1", objects=[("phone", [0, 0, 20, 20]), ("keys", [30, 30, 40, 40])]),
        _entry("c.png", session="s2", objects=[]),
    )
    detector = FakeDetector(
        {
            10: [_det(PHONE, 0.9, (0, 0, 20, 20)), _det(PHONE, 0.20, (30, 0, 40, 10))],  # 0.20 dropped at 0.30
            30: [_det(WALLET, 0.6, (0, 0, 10, 10))],  # FP on a negative image
        }
    )
    result = m.evaluate(images, detector, thresholds=(0.10,))
    assert result["n_images"] == 3
    assert result["n_sessions"] == 2
    assert result["per_image"] == [
        {"file": "b.png", "gt": 1, "tp": 0, "fp": 0, "fn": 1},
        {"file": "a.png", "gt": 2, "tp": 1, "fp": 0, "fn": 1},
        {"file": "c.png", "gt": 0, "tp": 0, "fp": 1, "fn": 0},
    ]


def test_evaluate_sha256_match_and_mismatch(tmp_path):
    """A matching sha256 is accepted; a mismatching one raises ValueError."""
    data = _write_image(tmp_path, "a.png", 10)
    good = _load(tmp_path, _entry("a.png", sha256=_sha(data)))
    m.evaluate(good, FakeDetector(), thresholds=(0.30,))
    bad = _load(tmp_path, _entry("a.png", sha256="0" * 64))
    with pytest.raises(ValueError):
        m.evaluate(bad, FakeDetector(), thresholds=(0.30,))


def test_evaluate_box_bounds(tmp_path):
    """A box ending exactly at width/height fits (half-open); one pixel beyond raises ValueError."""
    _write_image(tmp_path, "a.png", 10)
    fits = _load(tmp_path, _entry("a.png", objects=[("phone", [0, 0, IMG_W, IMG_H])]))
    m.evaluate(fits, FakeDetector(), thresholds=(0.30,))
    too_wide = _load(tmp_path, _entry("a.png", objects=[("phone", [0, 0, IMG_W + 1, 10])]))
    with pytest.raises(ValueError):
        m.evaluate(too_wide, FakeDetector(), thresholds=(0.30,))
    too_tall = _load(tmp_path, _entry("a.png", objects=[("phone", [0, 0, 10, IMG_H + 1])]))
    with pytest.raises(ValueError):
        m.evaluate(too_tall, FakeDetector(), thresholds=(0.30,))


def test_evaluate_missing_file(tmp_path):
    """A listed image that does not exist raises FileNotFoundError."""
    images = _load(tmp_path, _entry("missing.png"))
    with pytest.raises(FileNotFoundError):
        m.evaluate(images, FakeDetector(), thresholds=(0.30,))


def test_evaluate_undecodable_file(tmp_path):
    """A file whose bytes are not an image raises ValueError."""
    (tmp_path / "a.png").write_bytes(b"not an image at all")
    images = _load(tmp_path, _entry("a.png"))
    with pytest.raises(ValueError):
        m.evaluate(images, FakeDetector(), thresholds=(0.30,))


def test_evaluate_non_ascii_path(tmp_path):
    """An image under a non-ASCII file name is read (np.fromfile + imdecode path)."""
    # File name "<phone>_desk.png": the canonical phone label (two CJK characters, U+624B U+6A5F) taken from
    # TARGET_ITEMS so this source file stays ASCII-only.
    name = PHONE + "_desk.png"
    _write_image(tmp_path, name, 10)
    images = _load(tmp_path, _entry(name, objects=[("phone", [0, 0, 20, 20])]))
    detector = FakeDetector({10: [_det(PHONE, 0.9, (0, 0, 20, 20))]})
    result = m.evaluate(images, detector, thresholds=(0.30,))
    assert len(detector.calls) == 1
    assert result["per_image"][0]["file"] == name
    assert result["per_image"][0]["tp"] == 1


def test_evaluate_unknown_detection_label(tmp_path):
    """A detection whose label is not in items raises ValueError."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(tmp_path, _entry("a.png"))
    with pytest.raises(ValueError):
        m.evaluate(images, FakeDetector({10: [_det("banana", 0.9, (0, 0, 10, 10))]}), thresholds=(0.30,))


def test_evaluate_detection_outside_item_subset(tmp_path):
    """With items restricted to the phone, a cup detection raises ValueError."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(tmp_path, _entry("a.png"))
    with pytest.raises(ValueError):
        m.evaluate(images, FakeDetector({10: [_det(CUP, 0.9, (0, 0, 10, 10))]}), thresholds=(0.30,), items=(PHONE,))


def test_evaluate_ignores_objects_outside_items(tmp_path):
    """Objects whose label is not in items do not count as ground truth."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(tmp_path, _entry("a.png", objects=[("phone", [0, 0, 20, 20]), ("cup", [30, 30, 40, 40])]))
    result = m.evaluate(images, FakeDetector(), thresholds=(0.30,), items=(PHONE,))
    # Only the phone counts: one ground-truth object, missed.
    assert result["thresholds"]["0.30"]["all"]["gt"] == 1
    assert result["thresholds"]["0.30"]["items"]["phone"]["fn"] == 1
    assert result["per_image"][0]["gt"] == 1


@pytest.mark.parametrize(
    "thresholds",
    [(), (0.0,), (-0.1,), (1.5,), (math.nan,), (math.inf,), (True,), ("0.1",), (None,), (0.2, 0.0)],
    ids=["empty", "zero", "negative", "above-one", "nan", "inf", "bool", "str", "none", "one-bad"],
)
def test_evaluate_rejects_bad_thresholds(tmp_path, thresholds):
    """Thresholds must be a non-empty sequence of finite floats in (0, 1], bool rejected."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(tmp_path, _entry("a.png"))
    with pytest.raises(ValueError):
        m.evaluate(images, FakeDetector(), thresholds=thresholds)


def test_evaluate_threshold_one_allowed(tmp_path):
    """The upper bound 1.0 is inside (0, 1] and is accepted."""
    _write_image(tmp_path, "a.png", 10)
    images = _load(tmp_path, _entry("a.png"))
    result = m.evaluate(images, FakeDetector(), thresholds=(1.0,))
    assert set(result["thresholds"]) == {"0.30", "1.00"}


# --------------------------------------------------------------------------------------------------------------
# Group 7: main (CLI)
# --------------------------------------------------------------------------------------------------------------


def _cli_setup(tmp_path: pathlib.Path, entries_spec) -> pathlib.Path:
    """Write images and an annotation file for CLI tests and return the annotation path.

    ``entries_spec`` is a list of (file, fill value, split, session, with_sha, objects) tuples.
    """
    entries = []
    for file, value, split, session, with_sha, objects in entries_spec:
        data = _write_image(tmp_path / "img", file, value)
        sha = _sha(data) if with_sha else _ABSENT
        entries.append(_entry(file, split=split, session=session, objects=objects, sha256=sha))
    return _write_annotations(tmp_path / "ann.json", _doc(*entries))


def _argv(ann: pathlib.Path, tmp_path: pathlib.Path, *extra: str) -> list[str]:
    """Base argv with --annotations and --image-root, followed by ``extra``."""
    return ["--annotations", str(ann), "--image-root", str(tmp_path / "img"), *extra]


# One synthetic phone image (value 10) and one dev image (value 20), both with sha256.
_MIXED = [
    ("syn.png", 10, "synthetic", "synth01", True, [("phone", [0, 0, 20, 20])]),
    ("dev.png", 20, "dev", "dev01", True, [("cup", [0, 0, 20, 20])]),
]


def test_main_synthetic_stdout_json_and_split_filter(tmp_path, capsys):
    """Synthetic run prints one ASCII JSON object of the evaluate result for the selected split only."""
    ann = _cli_setup(tmp_path, _MIXED)
    detector = FakeDetector({10: [_det(PHONE, 0.9, (0, 0, 20, 20))], 20: [_det(CUP, 0.9, (0, 0, 20, 20))]})
    factory = FakeFactory(detector)
    code, out, _err = _run_main(_argv(ann, tmp_path, "--split", "synthetic"), factory, capsys)
    assert code == 0
    result = _parse_stdout(out)
    # Only the synthetic image is evaluated and only it reaches the detector.
    assert result["n_images"] == 1
    assert [call["value"] for call in detector.calls] == [10]
    assert [row["file"] for row in result["per_image"]] == ["syn.png"]
    # Default thresholds without --thresholds.
    assert set(result["thresholds"]) == {"0.05", "0.10", "0.20", "0.30"}
    assert result["thresholds"]["0.30"]["items"]["phone"]["tp"] == 1
    # The factory is built exactly once.
    assert len(factory.calls) == 1


def test_main_thresholds_option(tmp_path, capsys):
    """--thresholds takes a comma list; the operating threshold is still added."""
    ann = _cli_setup(tmp_path, _MIXED)
    detector = FakeDetector()
    code, out, _err = _run_main(
        _argv(ann, tmp_path, "--split", "synthetic", "--thresholds", "0.10,0.20"), FakeFactory(detector), capsys
    )
    assert code == 0
    assert set(_parse_stdout(out)["thresholds"]) == {"0.10", "0.20", "0.30"}
    assert detector.calls[0]["score_threshold"] == pytest.approx(0.10)


def test_main_write_record_synthetic(tmp_path, capsys, monkeypatch):
    """--write-record writes one valid part-A E0 record whose metrics equal the printed JSON."""
    _patch_git(monkeypatch)
    ann = _cli_setup(tmp_path, _MIXED)
    results_dir = tmp_path / "results"
    code, out, _err = _run_main(
        _argv(ann, tmp_path, "--split", "synthetic", "--write-record", "--results-dir", str(results_dir)),
        FakeFactory(FakeDetector({10: [_det(PHONE, 0.9, (0, 0, 20, 20))]})),
        capsys,
    )
    assert code == 0
    printed = _parse_stdout(out)
    files = list(results_dir.iterdir())
    assert len(files) == 1
    record = json.loads(files[0].read_text(encoding="utf-8"))
    # The record passes the shared validator and is named after its id.
    records.validate_record(record)
    assert files[0].name == record["id"] + ".json"
    assert re.fullmatch(r"[0-9]{8}T[0-9]{6}Z_A_mode1-detect-synthetic", record["id"])
    assert record["part"] == "A"
    assert record["tier"] == "E0"
    assert record["runs"] == 1
    assert record["git_commit"] == _FAKE_COMMIT
    assert record["metrics"] == printed
    for field in ("machine", "environment", "limitations", "command"):
        assert isinstance(record[field], str) and record[field].strip()
    dataset = record["dataset"]
    assert {"annotations", "annotations_sha256", "split", "n", "sessions"} <= set(dataset)
    assert dataset["annotations_sha256"] == records.file_sha256(ann)
    assert dataset["split"] == "synthetic"
    assert dataset["n"] == 1
    config = record["config"]
    assert {"detector", "score_threshold", "thresholds", "iou_threshold", "agnostic_nms_iou"} <= set(config)
    assert config["iou_threshold"] == pytest.approx(0.5)
    assert config["agnostic_nms_iou"] == pytest.approx(0.8)


def test_main_dev_default_tier_e1_and_e0_allowed(tmp_path, capsys, monkeypatch):
    """dev defaults to tier E1 and also accepts --tier E0."""
    _patch_git(monkeypatch)
    ann = _cli_setup(tmp_path, _MIXED)
    for extra, expected_tier in (((), "E1"), (("--tier", "E0"), "E0")):
        results_dir = tmp_path / f"results_{expected_tier}"
        code, _out, _err = _run_main(
            _argv(ann, tmp_path, "--split", "dev", *extra, "--write-record", "--results-dir", str(results_dir)),
            FakeFactory(FakeDetector()),
            capsys,
        )
        assert code == 0
        (only,) = list(results_dir.iterdir())
        record = json.loads(only.read_text(encoding="utf-8"))
        assert record["tier"] == expected_tier
        assert re.fullmatch(r"[0-9]{8}T[0-9]{6}Z_A_mode1-detect-dev", record["id"])


def test_main_test_split_e2_operating_threshold_only(tmp_path, capsys, monkeypatch):
    """test split with --write-record and no --thresholds writes an E2 record at the operating threshold alone."""
    _patch_git(monkeypatch)
    ann = _cli_setup(tmp_path, [("t.png", 40, "test", "test01", True, [("wallet", [0, 0, 20, 20])])])
    detector = FakeDetector({40: [_det(WALLET, 0.9, (0, 0, 20, 20))]})
    results_dir = tmp_path / "results"
    code, out, _err = _run_main(
        _argv(ann, tmp_path, "--split", "test", "--write-record", "--results-dir", str(results_dir)),
        FakeFactory(detector),
        capsys,
    )
    assert code == 0
    result = _parse_stdout(out)
    assert set(result["thresholds"]) == {"0.30"}
    assert detector.calls[0]["score_threshold"] == pytest.approx(0.30)
    (only,) = list(results_dir.iterdir())
    record = json.loads(only.read_text(encoding="utf-8"))
    assert record["tier"] == "E2"
    assert re.fullmatch(r"[0-9]{8}T[0-9]{6}Z_A_mode1-detect-test", record["id"])


# Tier/split combinations the contract forbids, each with the extra arguments that produce it.
_BAD_TIER_CASES = [
    ("synthetic-E1", "synthetic", ("--tier", "E1", "--write-record")),
    ("synthetic-E2", "synthetic", ("--tier", "E2", "--write-record")),
    ("dev-E2", "dev", ("--tier", "E2", "--write-record")),
    ("test-E0", "test", ("--tier", "E0", "--write-record")),
    ("test-E1", "test", ("--tier", "E1", "--write-record")),
    ("test-no-record", "test", ()),
    ("test-with-thresholds", "test", ("--write-record", "--thresholds", "0.30")),
]


@pytest.mark.parametrize(
    ("split", "extra"), [(c[1], c[2]) for c in _BAD_TIER_CASES], ids=[c[0] for c in _BAD_TIER_CASES]
)
def test_main_bad_tier_split_combinations(tmp_path, capsys, monkeypatch, split, extra):
    """Forbidden tier/split combinations exit 2, build no detector and write nothing."""
    _patch_git(monkeypatch)
    ann = _cli_setup(
        tmp_path,
        [
            ("syn.png", 10, "synthetic", "synth01", True, []),
            ("dev.png", 20, "dev", "dev01", True, []),
            ("t.png", 40, "test", "test01", True, []),
        ],
    )
    results_dir = tmp_path / "results"
    factory = FakeFactory(FakeDetector())
    code, out, _err = _run_main(
        _argv(ann, tmp_path, "--split", split, *extra, "--results-dir", str(results_dir)), factory, capsys
    )
    assert code == 2
    assert factory.calls == []
    assert _no_files(results_dir)
    assert out.strip() == ""  # no JSON result on failure


@pytest.mark.parametrize("split", ["dev", "test"])
def test_main_selected_images_need_sha256(tmp_path, capsys, monkeypatch, split):
    """dev and test exit 2 when a selected image has no sha256, before the detector is built."""
    _patch_git(monkeypatch)
    ann = _cli_setup(tmp_path, [("x.png", 10, split, "s01", False, [])])
    results_dir = tmp_path / "results"
    factory = FakeFactory(FakeDetector())
    extra = ("--write-record", "--results-dir", str(results_dir))
    code, _out, _err = _run_main(_argv(ann, tmp_path, "--split", split, *extra), factory, capsys)
    assert code == 2
    assert factory.calls == []
    assert _no_files(results_dir)


def test_main_web_split_e0_only_and_pinned(tmp_path, capsys, monkeypatch):
    """LANES 1S: the "web" split defaults to E0, refuses E1/E2 and requires sha256 on every image."""
    _patch_git(monkeypatch)
    # One pinned web image (fill value 50) with a phone annotation.
    ann = _cli_setup(tmp_path, [("w.png", 50, "web", "commons01", True, [("phone", [0, 0, 20, 20])])])
    results_dir = tmp_path / "results"
    detector = FakeDetector({50: [_det(PHONE, 0.9, (0, 0, 20, 20))]})
    code, _out, _err = _run_main(
        _argv(ann, tmp_path, "--split", "web", "--write-record", "--results-dir", str(results_dir)),
        FakeFactory(detector),
        capsys,
    )
    assert code == 0
    (only,) = list(results_dir.iterdir())
    record = json.loads(only.read_text(encoding="utf-8"))
    # Default tier for web is E0 and the record id carries the split name.
    assert record["tier"] == "E0"
    assert re.fullmatch(r"[0-9]{8}T[0-9]{6}Z_A_mode1-detect-web", record["id"])
    # Higher tiers are refused before the detector is built.
    for tier in ("E1", "E2"):
        factory = FakeFactory(FakeDetector())
        code, _out, _err = _run_main(_argv(ann, tmp_path, "--split", "web", "--tier", tier), factory, capsys)
        assert code == 2 and factory.calls == []
    # An unpinned web image is refused like dev/test.
    unpinned = _cli_setup(tmp_path / "u", [("w.png", 50, "web", "commons01", False, [])])
    factory = FakeFactory(FakeDetector())
    code, _out, _err = _run_main(_argv(unpinned, tmp_path / "u", "--split", "web"), factory, capsys)
    assert code == 2 and factory.calls == []


def test_main_sha256_only_required_on_selected_images(tmp_path, capsys):
    """An unselected synthetic image without sha256 does not block a dev run."""
    ann = _cli_setup(
        tmp_path,
        [("syn.png", 10, "synthetic", "synth01", False, []), ("dev.png", 20, "dev", "dev01", True, [])],
    )
    code, out, _err = _run_main(_argv(ann, tmp_path, "--split", "dev"), FakeFactory(FakeDetector()), capsys)
    assert code == 0
    assert _parse_stdout(out)["n_images"] == 1


def test_main_synthetic_without_sha256_ok(tmp_path, capsys):
    """The synthetic split does not require sha256."""
    ann = _cli_setup(tmp_path, [("syn.png", 10, "synthetic", "synth01", False, [])])
    code, out, _err = _run_main(_argv(ann, tmp_path, "--split", "synthetic"), FakeFactory(FakeDetector()), capsys)
    assert code == 0
    assert _parse_stdout(out)["n_images"] == 1


def test_main_no_images_for_split(tmp_path, capsys):
    """A split with no images exits 2 without building the detector."""
    ann = _cli_setup(tmp_path, [("syn.png", 10, "synthetic", "synth01", True, [])])
    factory = FakeFactory(FakeDetector())
    code, out, _err = _run_main(_argv(ann, tmp_path, "--split", "dev"), factory, capsys)
    assert code == 2
    assert factory.calls == []
    assert out.strip() == ""


def test_main_invalid_annotations(tmp_path, capsys):
    """An annotation file failing validation exits 2, builds no detector and writes no record."""
    ann = _write_annotations(tmp_path / "ann.json", {"version": 2, "images": []})
    results_dir = tmp_path / "results"
    factory = FakeFactory(FakeDetector())
    code, out, _err = _run_main(
        ["--annotations", str(ann), "--image-root", str(tmp_path), "--split", "synthetic",
         "--write-record", "--results-dir", str(results_dir)],
        factory,
        capsys,
    )
    assert code == 2
    assert factory.calls == []
    assert _no_files(results_dir)
    assert out.strip() == ""


def test_main_missing_annotations_file(tmp_path, capsys):
    """A missing annotation file exits 2 and builds no detector."""
    factory = FakeFactory(FakeDetector())
    code, out, _err = _run_main(
        ["--annotations", str(tmp_path / "nope.json"), "--split", "synthetic"], factory, capsys
    )
    assert code == 2
    assert factory.calls == []
    assert out.strip() == ""


def test_main_missing_image_writes_nothing(tmp_path, capsys, monkeypatch):
    """A selected image file missing on disk exits 2 and writes no record."""
    _patch_git(monkeypatch)
    ann = _write_annotations(tmp_path / "ann.json", _doc(_entry("gone.png")))
    results_dir = tmp_path / "results"
    code, out, _err = _run_main(
        ["--annotations", str(ann), "--image-root", str(tmp_path), "--split", "synthetic",
         "--write-record", "--results-dir", str(results_dir)],
        FakeFactory(FakeDetector()),
        capsys,
    )
    assert code == 2
    assert _no_files(results_dir)
    assert out.strip() == ""


def test_main_unknown_detection_label_writes_nothing(tmp_path, capsys, monkeypatch):
    """A detector returning an unknown label makes evaluate raise ValueError -> exit 2, nothing written."""
    _patch_git(monkeypatch)
    ann = _cli_setup(tmp_path, [("syn.png", 10, "synthetic", "synth01", False, [])])
    results_dir = tmp_path / "results"
    code, out, _err = _run_main(
        _argv(ann, tmp_path, "--split", "synthetic", "--write-record", "--results-dir", str(results_dir)),
        FakeFactory(FakeDetector({10: [_det("banana", 0.9, (0, 0, 10, 10))]})),
        capsys,
    )
    assert code == 2
    assert _no_files(results_dir)
    assert out.strip() == ""


@pytest.mark.parametrize(
    "value", ["abc", "0", "1.5", "nan", "inf"], ids=["text", "zero", "above-one", "nan", "inf"]
)
def test_main_bad_thresholds_option(tmp_path, capsys, value):
    """An invalid --thresholds value exits 2 without building the detector.

    Each value is a single token whose rejection follows directly from the (0, 1] finite-float rule; how the
    parser treats empty tokens such as "0.1,,0.2" is not frozen and is deliberately not tested.
    """
    ann = _cli_setup(tmp_path, [("syn.png", 10, "synthetic", "synth01", False, [])])
    factory = FakeFactory(FakeDetector())
    code, out, _err = _run_main(
        _argv(ann, tmp_path, "--split", "synthetic", "--thresholds", value), factory, capsys
    )
    assert code == 2
    assert factory.calls == []
    assert out.strip() == ""


@pytest.mark.parametrize(
    "argv_tail",
    [("--split", "train"), ("--split", "synthetic", "--tier", "E3"), ()],
    ids=["unknown-split", "unknown-tier", "no-split"],
)
def test_main_usage_errors(tmp_path, capsys, argv_tail):
    """Unknown split/tier values or a missing --split exit 2 without building the detector."""
    ann = _cli_setup(tmp_path, [("syn.png", 10, "synthetic", "synth01", False, [])])
    factory = FakeFactory(FakeDetector())
    code, out, _err = _run_main(
        ["--annotations", str(ann), "--image-root", str(tmp_path / "img"), *argv_tail], factory, capsys
    )
    assert code == 2
    assert factory.calls == []
    assert out.strip() == ""


@pytest.mark.parametrize(
    "verify, has_verifier, has_rescue",
    [("none", False, False), ("clip", True, False), ("rescue", False, True), ("clip+rescue", True, True)],
)
def test_default_factory_builds_requested_clip_parts(monkeypatch, verify, has_verifier, has_rescue):
    """--verify maps to ClipVerifier and/or ClipRescue; both share one CLIP classifier (lead, round A4)."""
    from findsee.mode1 import detect  # Patched at the definition site the factory imports from.

    shared = object()  # Stand-in for the loaded CLIP classify function.

    class FakeVerifier:
        """Record construction; expose a classify attribute like ClipVerifier."""
        def __init__(self, items):
            self.classify = shared

    class FakeRescue:
        """Record the classifier it was given."""
        def __init__(self, items, classify=None):
            self.classify = classify

    class FakeDetector:
        """Keep the parts the factory attached."""
        def __init__(self, items, verifier=None, rescue=None):
            self.verifier, self.rescue = verifier, rescue

    monkeypatch.setattr(detect, "ClipVerifier", FakeVerifier)
    monkeypatch.setattr(detect, "ClipRescue", FakeRescue)
    monkeypatch.setattr(detect, "Detector", FakeDetector)
    built = m._default_detector_factory(TARGET_ITEMS, verify)
    assert (built.verifier is not None) is has_verifier
    assert (built.rescue is not None) is has_rescue
    if has_verifier and has_rescue:
        assert built.rescue.classify is shared  # CLIP loaded once for both parts.

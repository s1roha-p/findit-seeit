"""Tests for ``eval/eval_mode1_lastseen.py`` (Part A, LANES 3.1 last-seen accuracy).

Every test is offline and never builds the real detector: images are small synthetic solid-colour PNGs written
into ``tmp_path``, the detector is an in-memory fake, ``main`` always receives a fake ``detector_factory``, every
store lives under ``tmp_path`` and ``get_git_revision`` is replaced by a constant for record tests. The one
exception to "synthetic" is the lead's committed demo script on the committed web photos, which is replayed with
``oracle`` detections only (no model).
"""

from __future__ import annotations

import copy  # Deep copies of a base script before each invalid mutation.
import hashlib  # SHA-256 of synthetic PNG bytes for the annotation "sha256" field.
import json  # Writing scripts/annotations and decoding stdout and records.
import os  # Checking that FINDSEE_DATA_DIR is restored after a run.
import pathlib  # Path joins under tmp_path.

import cv2  # PNG encoding of synthetic images.
import numpy as np  # Synthetic (H, W, 3) uint8 image arrays.
import pytest  # Fixtures, parametrization and raises.

from eval import eval_mode1_lastseen as m  # Module under test.
from eval import records  # Record validation the written record must satisfy.
from findsee.config import REPO_ROOT, TARGET_ITEMS  # Repository root and canonical zh-TW items.
from findsee.types import Detection  # Detector output type (label, score, box).

# Canonical labels taken by index from TARGET_ITEMS so this source stays ASCII-only.
GLASSES = TARGET_ITEMS[0]  # reading glasses, ASCII key "reading_glasses"
REMOTE = TARGET_ITEMS[2]  # remote control, ASCII key "remote"
KEYS = TARGET_ITEMS[3]  # keys, ASCII key "keys"
PHONE = TARGET_ITEMS[5]  # phone, ASCII key "phone"
CUP = TARGET_ITEMS[6]  # cup, ASCII key "cup"

# Room labels as zh-TW strings built from code points so this source stays ASCII-only.
DESK = chr(0x66F8) + chr(0x684C)  # "desk" (shu-zhuo)
LIVING = chr(0x5BA2) + chr(0x5EF3)  # "living room" (ke-ting)
BEDROOM = chr(0x81E5) + chr(0x5BA4)  # "bedroom" (wo-shi)

# Synthetic image size in pixels (width 64, height 48); every box below fits inside.
IMG_W = 64  # Width in pixels.
IMG_H = 48  # Height in pixels.

# Fill values identifying the three synthetic images (far apart, so JPEG rounding cannot confuse them).
FILL_A = 40  # Image a.png.
FILL_B = 120  # Image b.png.
FILL_C = 200  # Image c.png.

# Committed demo script written by the lead (never edited here).
DEMO_SCRIPT = REPO_ROOT / "tests" / "fixtures" / "mode1" / "lastseen_demo.json"

# A clean 40-hex fake commit for record tests (no git subprocess in tests).
_FAKE_COMMIT = "b" * 40


# --------------------------------------------------------------------------------------------------------------
# Helpers and fixtures
# --------------------------------------------------------------------------------------------------------------


def _write_png(path: pathlib.Path, value: int) -> str:
    """Write a solid (IMG_H, IMG_W, 3) uint8 PNG filled with ``value`` and return its SHA-256 hex digest."""
    # Solid colour array; the fill value doubles as the image identifier for the fake detector.
    image = np.full((IMG_H, IMG_W, 3), value, dtype=np.uint8)
    ok, buffer = cv2.imencode(".png", image)  # (ok flag, 1-D uint8 buffer).
    assert ok, "cv2.imencode failed to build a synthetic PNG"
    data = buffer.tobytes()  # Raw PNG bytes written and hashed.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _write_json(path: pathlib.Path, document) -> pathlib.Path:
    """Serialize ``document`` as UTF-8 JSON at ``path`` (creating parents) and return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _capture(image: str, location: str, minutes_ago: int) -> dict:
    """Build one capture step."""
    return {"capture": {"image": image, "location": location, "minutes_ago": minutes_ago}}


def _ask(question: str, expect_item, expect_location) -> dict:
    """Build one ask step."""
    return {"ask": {"question": question, "expect_item": expect_item, "expect_location": expect_location}}


@pytest.fixture
def root(tmp_path: pathlib.Path) -> pathlib.Path:
    """Image root with three synthetic PNGs and an annotation file ``ann.json`` (split synthetic, pinned).

    Ground truth: a.png holds a phone; b.png a remote and a cup; c.png a phone.
    """
    base = tmp_path / "root"  # Image root (also the base of the script's annotation path).
    digests = {  # file -> SHA-256 of the written PNG bytes.
        "img/a.png": _write_png(base / "img" / "a.png", FILL_A),
        "img/b.png": _write_png(base / "img" / "b.png", FILL_B),
        "img/c.png": _write_png(base / "img" / "c.png", FILL_C),
    }
    objects = {  # file -> annotated objects (labels may be aliases; boxes half-open, inside 64x48).
        "img/a.png": [{"label": "phone", "box": [4, 4, 30, 40]}],
        "img/b.png": [{"label": "remote", "box": [2, 2, 20, 20]}, {"label": "cup", "box": [30, 10, 60, 44]}],
        "img/c.png": [{"label": PHONE, "box": [10, 10, 50, 40]}],
    }
    images = [  # Annotation image entries in a fixed order.
        {"file": file, "split": "synthetic", "session": "synth01", "sha256": digests[file], "objects": objects[file]}
        for file in ("img/a.png", "img/b.png", "img/c.png")
    ]
    _write_json(base / "ann.json", {"version": 1, "images": images})
    return base


def _base_script() -> dict:
    """A valid script over the ``root`` fixture: two phone captures, one remote/cup capture, five asks."""
    return {
        "version": 1,
        "annotations": "ann.json",
        "steps": [
            _capture("img/a.png", DESK, 120),  # Phone at the desk, two hours ago.
            _ask("phone?", "phone", DESK),  # Only one phone sighting so far.
            _capture("img/b.png", LIVING, 90),  # Remote and cup in the living room.
            _capture("img/c.png", BEDROOM, 30),  # Phone again, newer, in the bedroom.
            _ask("where is my phone", "phone", BEDROOM),  # Newest sighting wins.
            _ask("remote", "remote", LIVING),
            _ask("cup", "cup", LIVING),
            _ask("keys", "key", None),  # Understood item never seen (alias "key" normalised to keys).
        ],
    }


def _script_file(root: pathlib.Path, document: dict, name: str = "script.json") -> pathlib.Path:
    """Write a script next to the annotation file and return its path."""
    return _write_json(root / name, document)


class FakeDetector:
    """Offline stand-in for ``findsee.mode1.detect.Detector`` identifying images by their fill value.

    ``by_fill`` maps a fill value (FILL_A/B/C) to the detections returned for that image; the nearest fill
    value to ``image[0, 0, 0]`` is used because the evaluator re-encodes frames as JPEG.
    """

    def __init__(self, by_fill: dict) -> None:
        """Store the per-image table and start an empty call log."""
        self.by_fill = dict(by_fill)  # {fill value: [Detection, ...]}.
        self.calls: list[dict] = []  # One entry per detect() call: shape, dtype, fill, kwargs.

    def detect(self, image, **kwargs):
        """Log the call and return the detections of the nearest known fill value."""
        value = int(image[0, 0, 0])  # Decoded pixel value (JPEG may shift it by a few levels).
        fill = min((FILL_A, FILL_B, FILL_C), key=lambda f: abs(f - value))  # Identified image.
        self.calls.append({"shape": tuple(image.shape), "dtype": image.dtype, "fill": fill, "kwargs": kwargs})
        return list(self.by_fill.get(fill, []))


class FakeFactory:
    """Callable ``detector_factory(items)`` that hands out one FakeDetector and logs its calls."""

    def __init__(self, detector: FakeDetector) -> None:
        """Keep the detector and an empty call log."""
        self.detector = detector  # Returned on every call.
        self.calls: list = []  # ``items`` argument of each call.

    def __call__(self, items):
        """Log ``items`` and return the prepared detector."""
        self.calls.append(items)
        return self.detector


def _run_main(argv: list[str], factory, capsys) -> tuple[int, str, str]:
    """Call ``m.main`` and return (exit code, stdout, stderr)."""
    code = m.main(argv, detector_factory=factory)
    captured = capsys.readouterr()  # Text printed during the call.
    return code, captured.out, captured.err


# --------------------------------------------------------------------------------------------------------------
# Demo script (oracle)
# --------------------------------------------------------------------------------------------------------------


def test_demo_script_oracle_is_fully_correct(tmp_path: pathlib.Path) -> None:
    """The lead's demo script on the committed web photos scores 1.0 with oracle detections."""
    script = m.load_script(DEMO_SCRIPT, image_root=REPO_ROOT)
    assert script["split"] == "web"
    result = m.run_script(script, detections="oracle", data_dir=tmp_path / "store")
    # Name every failing query in the assertion message so a regression is diagnosable from the log.
    failures = [row for row in result["per_query"] if not row["correct"]]
    assert failures == [], failures
    assert result["lastseen_accuracy"] == 1.0
    assert result["intent_accuracy"] == 1.0
    assert result["location_accuracy"] == 1.0
    assert result["n_captures"] == 5
    assert result["n_queries"] == 8
    # Expected items per query in script order (ASCII keys; None = not understood).
    assert [row["got_item"] for row in result["per_query"]] == [
        "phone", "phone", "remote", "cup", "reading_glasses", "phone", "keys", None,
    ]


def test_demo_script_via_main_prints_ascii_json(tmp_path: pathlib.Path, capsys) -> None:
    """``main`` replays the demo with oracle detections, prints one ASCII JSON object and removes the store."""
    store = tmp_path / "store"  # Explicit, not yet existing store folder.
    factory = FakeFactory(FakeDetector({}))  # Must never be called for oracle runs.
    code, out, err = _run_main(
        ["--script", str(DEMO_SCRIPT), "--detections", "oracle", "--data-dir", str(store)], factory, capsys
    )
    assert code == 0, err
    assert out.isascii()
    result = json.loads(out)  # Single JSON object (json.loads rejects trailing text).
    assert result["lastseen_accuracy"] == 1.0
    assert factory.calls == []
    assert not store.exists()  # Created by the run, removed after it.


# --------------------------------------------------------------------------------------------------------------
# run_script on synthetic images
# --------------------------------------------------------------------------------------------------------------


def test_oracle_synthetic_all_correct_and_rows(root: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """Oracle detections answer every synthetic query; per-query rows carry the documented fields."""
    script = m.load_script(_script_file(root, _base_script()), image_root=root)
    result = m.run_script(script, detections="oracle", data_dir=tmp_path / "store")
    assert result["lastseen_accuracy"] == 1.0
    assert result["n_captures"] == 3 and result["n_queries"] == 5
    first = result["per_query"][0]  # "phone?" asked after one capture.
    assert first == {
        "index": 0,
        "question_ascii": "phone?",
        "expect_item": "phone",
        "got_item": "phone",
        "expect_location": DESK,
        "got_location": DESK,
        "intent_ok": True,
        "location_ok": True,
        "correct": True,
    }
    # Newest phone sighting is the bedroom one; the never-seen keys answer None.
    assert result["per_query"][1]["got_location"] == BEDROOM
    assert result["per_query"][4]["expect_item"] == "keys"
    assert result["per_query"][4]["got_location"] is None


def test_model_mode_uses_saved_jpeg_and_scores_mismatches(root: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """Model mode calls the detector once per capture on the decoded JPEG and scores wrong answers."""
    # The fake misses the newest phone (c.png) and calls the remote a phone: two queries go wrong.
    detector = FakeDetector({
        FILL_A: [Detection(PHONE, 0.9, (4, 4, 30, 40))],
        FILL_B: [Detection(PHONE, 0.5, (2, 2, 20, 20)), Detection(CUP, 0.8, (30, 10, 60, 44))],
        FILL_C: [],
    })
    script = m.load_script(_script_file(root, _base_script()), image_root=root)
    result = m.run_script(script, detections="model", detector=detector, data_dir=tmp_path / "store")
    # One call per capture, on a 3-channel uint8 frame of the image size, at the default threshold.
    assert [call["fill"] for call in detector.calls] == [FILL_A, FILL_B, FILL_C]
    assert all(call["shape"] == (IMG_H, IMG_W, 3) and call["dtype"] == np.uint8 for call in detector.calls)
    assert all(call["kwargs"] == {} for call in detector.calls)
    rows = result["per_query"]  # Scored rows in script order.
    assert [row["correct"] for row in rows] == [True, False, False, True, True]
    assert rows[1]["got_location"] == LIVING  # The mislabelled remote is the newest "phone".
    assert rows[2]["got_location"] is None and rows[2]["intent_ok"] is True
    assert result["lastseen_accuracy"] == pytest.approx(3 / 5)
    assert result["intent_accuracy"] == 1.0
    assert result["location_accuracy"] == pytest.approx(3 / 5)
    assert [row["n_detections"] for row in result["per_capture"]] == [1, 2, 0]


def test_unknown_question_and_ascii_escape(root: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """An unparsed question has got_item None; its non-ASCII text is escaped as \\uXXXX."""
    document = _base_script()
    weather = chr(0x5929) + chr(0x6C23)  # "weather" (tian-qi): no item alias inside.
    document["steps"].append(_ask(weather, None, None))
    script = m.load_script(_script_file(root, document), image_root=root)
    row = m.run_script(script, detections="oracle", data_dir=tmp_path / "store")["per_query"][-1]
    assert row["question_ascii"] == "\\u5929\\u6c23"
    # An astral character (U+1F600) becomes a UTF-16 surrogate pair, so the form stays \uXXXX as in JSON.
    assert m._ascii_text("a" + chr(0x1F600)) == "a\\ud83d\\ude00"
    assert row["got_item"] is None and row["correct"] is True


def test_snapshot_names_and_store_location(root: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """Captures are JPEGs named like capture._save_frame inside the run's store folder."""
    store = tmp_path / "store"  # Store folder for this run.
    script = m.load_script(_script_file(root, _base_script()), image_root=root)
    m.run_script(script, detections="oracle", data_dir=store)
    names = sorted(path.name for path in (store / "runtime" / "snapshots").iterdir())  # Saved snapshots.
    assert len(names) == 3
    # <8 digits>T<12 digits>Z_0.jpg, the same pattern the store's orphan sweep recognises.
    assert all(len(name) == len("20261213T000000000000Z_0.jpg") and name.endswith("Z_0.jpg") for name in names)
    assert all((store / "runtime" / "snapshots" / name).read_bytes()[:2] == b"\xff\xd8" for name in names)


@pytest.mark.parametrize("preset", [None, "previous-value"])
def test_data_dir_variable_restored(root, tmp_path, monkeypatch, preset) -> None:
    """FINDSEE_DATA_DIR is restored (or left unset) after a run, also when the run fails."""
    if preset is None:
        monkeypatch.delenv("FINDSEE_DATA_DIR", raising=False)
    else:
        monkeypatch.setenv("FINDSEE_DATA_DIR", preset)
    script = m.load_script(_script_file(root, _base_script()), image_root=root)
    m.run_script(script, detections="oracle", data_dir=tmp_path / "ok")
    assert os.environ.get("FINDSEE_DATA_DIR") == preset
    # A failing run (digest mismatch after loading) restores the variable too.
    (root / "img" / "a.png").write_bytes(b"not the pinned bytes")
    with pytest.raises(ValueError):
        m.run_script(script, detections="oracle", data_dir=tmp_path / "bad")
    assert os.environ.get("FINDSEE_DATA_DIR") == preset


def test_run_script_argument_errors(root: pathlib.Path, tmp_path: pathlib.Path) -> None:
    """Unknown detection mode, model without detector and a non-empty data_dir are rejected."""
    script = m.load_script(_script_file(root, _base_script()), image_root=root)
    with pytest.raises(ValueError):
        m.run_script(script, detections="truth", data_dir=tmp_path / "s1")
    with pytest.raises(ValueError):
        m.run_script(script, detections="model", detector=None, data_dir=tmp_path / "s2")
    busy = tmp_path / "busy"  # A folder that already holds a file.
    busy.mkdir()
    (busy / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        m.run_script(script, detections="oracle", data_dir=busy)
    assert (busy / "keep.txt").read_text(encoding="utf-8") == "x"  # Untouched.


# --------------------------------------------------------------------------------------------------------------
# load_script validation
# --------------------------------------------------------------------------------------------------------------


def test_load_script_normalises(root: pathlib.Path) -> None:
    """Aliases become canonical items, rooms are stripped and counts and split are reported."""
    document = _base_script()
    document["steps"][0]["capture"]["location"] = "  " + DESK + " "  # Padded room label.
    document["steps"].append(_ask("glasses", "reading glasses", DESK))
    script = m.load_script(_script_file(root, document), image_root=root)
    assert script["steps"][0]["location"] == DESK
    assert script["steps"][-1]["expect_item"] == GLASSES
    assert script["steps"][-2]["expect_item"] == KEYS  # "key" alias.
    assert (script["split"], script["n_captures"], script["n_queries"]) == ("synthetic", 3, 6)
    assert sorted(script["images"]) == ["img/a.png", "img/b.png", "img/c.png"]


def _mutations():
    """Yield (name, function mutating a deep-copied base script) pairs that must raise ValueError."""

    def set_key(key, value):
        """Return a mutation setting a top-level key."""
        return lambda d: d.__setitem__(key, value)

    def capture(field, value):
        """Return a mutation setting a field of the first capture."""
        return lambda d: d["steps"][0]["capture"].__setitem__(field, value)

    def ask(field, value):
        """Return a mutation setting a field of the first ask."""
        return lambda d: d["steps"][1]["ask"].__setitem__(field, value)

    yield "version_bool", set_key("version", True)
    yield "version_2", set_key("version", 2)
    yield "annotations_dotdot", set_key("annotations", "x/../ann.json")
    yield "annotations_absolute", set_key("annotations", "/ann.json")
    yield "annotations_backslash", set_key("annotations", "sub\\ann.json")
    yield "steps_empty", set_key("steps", [])
    yield "steps_not_list", set_key("steps", {"capture": {}})
    yield "step_two_keys", lambda d: d["steps"][0].__setitem__("ask", d["steps"][1]["ask"])
    yield "step_unknown_key", lambda d: d["steps"].append({"wait": 5})
    yield "capture_extra_key", capture("camera", "0")
    yield "capture_blank_location", capture("location", "   ")
    yield "capture_location_not_str", capture("location", 3)
    yield "minutes_bool", capture("minutes_ago", True)
    yield "minutes_negative", capture("minutes_ago", -1)
    yield "minutes_retention", capture("minutes_ago", 1440)
    yield "minutes_float", capture("minutes_ago", 10.0)
    yield "minutes_duplicate", capture("minutes_ago", 90)
    yield "image_not_annotated", capture("image", "img/zzz.png")
    yield "ask_missing_key", lambda d: d["steps"][1]["ask"].pop("expect_location")
    yield "question_not_str", ask("question", None)
    yield "expect_item_unknown", ask("expect_item", "umbrella")
    yield "expect_location_blank", ask("expect_location", " ")
    yield "expect_location_not_str", ask("expect_location", 1)
    yield "no_ask", lambda d: d.__setitem__("steps", [s for s in d["steps"] if "capture" in s])
    yield "no_capture", lambda d: d.__setitem__("steps", [s for s in d["steps"] if "ask" in s])


@pytest.mark.parametrize("name, mutate", list(_mutations()), ids=[name for name, _ in _mutations()])
def test_load_script_rejects(root: pathlib.Path, name: str, mutate) -> None:
    """Each documented violation raises ValueError."""
    document = copy.deepcopy(_base_script())  # Fresh valid script for this case.
    mutate(document)
    with pytest.raises(ValueError):
        m.load_script(_script_file(root, document), image_root=root)


def test_load_script_rejects_mixed_split_and_unpinned(root: pathlib.Path) -> None:
    """Captured images must share one split and all carry a sha256."""
    annotations = json.loads((root / "ann.json").read_text(encoding="utf-8"))  # Valid base annotations.
    mixed = copy.deepcopy(annotations)
    mixed["images"][1]["split"] = "dev"  # b.png now in another split.
    _write_json(root / "mixed.json", mixed)
    unpinned = copy.deepcopy(annotations)
    unpinned["images"][2]["sha256"] = None  # c.png without a digest.
    _write_json(root / "unpinned.json", unpinned)
    for name in ("mixed.json", "unpinned.json"):
        document = _base_script()
        document["annotations"] = name
        with pytest.raises(ValueError):
            m.load_script(_script_file(root, document), image_root=root)


def test_load_script_split_of_captured_images_only(root: pathlib.Path) -> None:
    """An uncaptured image of another split or without a digest does not matter."""
    annotations = json.loads((root / "ann.json").read_text(encoding="utf-8"))
    annotations["images"].append(
        {"file": "img/other.png", "split": "dev", "session": "s2", "objects": []}  # Never captured, unpinned.
    )
    _write_json(root / "ann.json", annotations)
    assert m.load_script(_script_file(root, _base_script()), image_root=root)["split"] == "synthetic"


def test_load_script_missing_files(root: pathlib.Path) -> None:
    """A missing script or annotation file raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        m.load_script(root / "nope.json", image_root=root)
    document = _base_script()
    document["annotations"] = "missing.json"
    with pytest.raises(FileNotFoundError):
        m.load_script(_script_file(root, document), image_root=root)


# --------------------------------------------------------------------------------------------------------------
# main: tiers, factory, store folder and records
# --------------------------------------------------------------------------------------------------------------


def _argv(root: pathlib.Path, script: pathlib.Path, *extra: str) -> list[str]:
    """Base CLI arguments for a script under ``root``."""
    return ["--script", str(script), "--image-root", str(root), *extra]


def test_main_model_calls_factory_once(root, tmp_path, capsys) -> None:
    """The factory is called once with TARGET_ITEMS for model runs."""
    detector = FakeDetector({FILL_A: [Detection(PHONE, 0.9, (4, 4, 30, 40))]})
    factory = FakeFactory(detector)
    script = _script_file(root, _base_script())
    code, out, err = _run_main(
        _argv(root, script, "--detections", "model", "--data-dir", str(tmp_path / "s")), factory, capsys
    )
    assert code == 0, err
    assert len(factory.calls) == 1 and tuple(factory.calls[0]) == TARGET_ITEMS
    assert len(detector.calls) == 3
    assert json.loads(out)["n_captures"] == 3


@pytest.mark.parametrize(
    "split, detections, tier, ok",
    [
        ("synthetic", "oracle", None, True),
        ("synthetic", "oracle", "E1", False),
        ("synthetic", "model", "E1", False),
        ("dev", "oracle", "E1", False),
        ("dev", "model", "E0", True),
        ("dev", "model", "E1", True),
        ("web", "model", None, True),
        ("web", "model", "E1", False),
        ("test", "oracle", None, False),
        ("test", "model", None, False),
    ],
)
def test_main_tier_table(root, tmp_path, capsys, split, detections, tier, ok) -> None:
    """LANES 3.1 tier rules: oracle E0 only; model E0 on synthetic/web, E0/E1 on dev; test refused."""
    annotations = json.loads((root / "ann.json").read_text(encoding="utf-8"))
    for image in annotations["images"]:
        image["split"] = split  # Every image in the tested split.
    _write_json(root / "ann.json", annotations)
    factory = FakeFactory(FakeDetector({}))
    extra = ["--detections", detections, "--data-dir", str(tmp_path / "s")] + (["--tier", tier] if tier else [])
    code, out, err = _run_main(_argv(root, _script_file(root, _base_script()), *extra), factory, capsys)
    if ok:
        assert code == 0, err
    else:
        assert code == 2 and out == ""
        assert factory.calls == []  # Validation happens before the factory.


def test_main_usage_and_validation_errors(root, tmp_path, capsys) -> None:
    """Bad arguments, an invalid script and a non-empty --data-dir exit 2 with nothing on stdout."""
    factory = FakeFactory(FakeDetector({}))
    script = _script_file(root, _base_script())
    assert _run_main(_argv(root, script), factory, capsys)[0] == 2  # --detections missing.
    assert _run_main(_argv(root, script, "--detections", "guess"), factory, capsys)[0] == 2
    bad = _script_file(root, {"version": 1, "annotations": "ann.json", "steps": []}, name="bad.json")
    code, out, _ = _run_main(_argv(root, bad, "--detections", "oracle"), factory, capsys)
    assert code == 2 and out == ""
    busy = tmp_path / "busy"  # Non-empty store folder.
    busy.mkdir()
    (busy / "x.txt").write_text("x", encoding="utf-8")
    code, out, _ = _run_main(_argv(root, script, "--detections", "oracle", "--data-dir", str(busy)), factory, capsys)
    assert code == 2 and out == ""
    assert (busy / "x.txt").exists()


def test_main_default_store_removed_or_kept(root, tmp_path, monkeypatch, capsys) -> None:
    """The default store goes under <repo>/work/tmp/lastseen-*; removed unless --keep-store."""
    fake_repo = tmp_path / "repo"  # Stand-in repository root so nothing is written into the real one.
    monkeypatch.setattr(m, "_REPO_ROOT", fake_repo)
    script = _script_file(root, _base_script())
    code, _, err = _run_main(_argv(root, script, "--detections", "oracle"), None, capsys)
    assert code == 0, err
    assert list((fake_repo / "work" / "tmp").iterdir()) == []  # Created, then removed.
    code, _, err = _run_main(_argv(root, script, "--detections", "oracle", "--keep-store"), None, capsys)
    assert code == 0, err
    kept = list((fake_repo / "work" / "tmp").iterdir())  # The kept store folder.
    assert len(kept) == 1 and kept[0].name.startswith("lastseen-")
    # Lead amendment (Codex review C-A3 #1): the run works inside its own exclusive run-* subfolder.
    (run_dir,) = list(kept[0].iterdir())
    assert run_dir.name.startswith("run-")
    assert len(list((run_dir / "runtime" / "snapshots").iterdir())) == 3


def test_main_cleanup_spares_files_added_by_others(root, tmp_path, monkeypatch, capsys) -> None:
    """Codex review C-A3 #1: a file another process puts into --data-dir during the run survives cleanup."""
    store = tmp_path / "shared"  # Empty when the run starts.
    store.mkdir()
    real_run = m.run_script  # Wrap the real replay and drop a foreign file in mid-run.

    def run_and_intrude(*args, **kwargs):
        """Simulate a concurrent writer while the run is in progress."""
        (store / "other.txt").write_text("not ours", encoding="utf-8")
        return real_run(*args, **kwargs)

    monkeypatch.setattr(m, "run_script", run_and_intrude)
    script = _script_file(root, _base_script())
    code, _, err = _run_main(_argv(root, script, "--detections", "oracle", "--data-dir", str(store)), None, capsys)
    assert code == 0, err
    # Only the run's own subfolder is removed; the foreign file and the shared folder remain.
    assert sorted(p.name for p in store.iterdir()) == ["other.txt"]


def test_main_existing_empty_data_dir_is_kept_but_emptied(root, tmp_path, capsys) -> None:
    """An existing empty --data-dir stays, emptied of the run's files, unless --keep-store."""
    store = tmp_path / "empty"  # Pre-existing empty folder.
    store.mkdir()
    script = _script_file(root, _base_script())
    code, _, err = _run_main(_argv(root, script, "--detections", "oracle", "--data-dir", str(store)), None, capsys)
    assert code == 0, err
    assert store.is_dir() and list(store.iterdir()) == []


@pytest.mark.parametrize("detections, split, tier", [("oracle", "synthetic", "E0"), ("model", "dev", "E1")])
def test_main_writes_valid_record(root, tmp_path, monkeypatch, capsys, detections, split, tier) -> None:
    """--write-record writes one valid part-A record with the documented id slug and config keys."""
    monkeypatch.setattr(m, "get_git_revision", lambda: _FAKE_COMMIT)  # No git subprocess in tests.
    annotations = json.loads((root / "ann.json").read_text(encoding="utf-8"))
    for image in annotations["images"]:
        image["split"] = split
    _write_json(root / "ann.json", annotations)
    results = tmp_path / "results"  # Record folder under tmp_path.
    script = _script_file(root, _base_script())
    factory = FakeFactory(FakeDetector({FILL_A: [Detection(PHONE, 0.9, (4, 4, 30, 40))]}))
    code, out, err = _run_main(
        _argv(root, script, "--detections", detections, "--write-record", "--results-dir", str(results),
              "--data-dir", str(tmp_path / "s")),
        factory,
        capsys,
    )
    assert code == 0, err
    files = list(results.iterdir())  # Exactly one record.
    assert len(files) == 1
    record = records.load_record(files[0])
    records.validate_record(record)
    assert record["part"] == "A" and record["tier"] == tier
    assert record["id"].endswith(f"_A_mode1-lastseen-{detections}-{split}")
    assert record["git_commit"] == _FAKE_COMMIT
    for key in ("detections", "score_threshold", "script", "script_sha256"):
        assert key in record["config"]
    assert record["config"]["detections"] == detections
    assert record["config"]["script_sha256"] == hashlib.sha256(script.read_bytes()).hexdigest()
    assert record["metrics"] == json.loads(out)

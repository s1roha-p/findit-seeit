"""Contract tests for scripts/annotate_mode1.py (Part A, round A3, LANES.md section 3.2).

Every test works inside pytest's ``tmp_path`` with small synthetic images written from
``cv2.imencode`` bytes; nothing under ``data/`` or any real photo is touched. ``draw`` is tested with
monkeypatched ``cv2.selectROIs`` / ``cv2.namedWindow`` / ``cv2.imshow`` / ``cv2.destroyAllWindows``,
so no window is ever opened.
"""

from __future__ import annotations  # Defer annotation evaluation (PEP 563).

import hashlib  # Independent SHA-256 of the synthetic image bytes.
import json  # Parse the annotation files and the ASCII JSON summaries.
from pathlib import Path  # Portable tmp_path handling.
import sys  # sys.path bootstrap for `scripts.*` and `eval.*` imports.

import cv2  # Synthetic image encoding/decoding and the GUI functions that get monkeypatched.
import numpy as np  # Synthetic pixel arrays.
import pytest  # tmp_path, capsys, monkeypatch.

# Repository root (``<repo>/tests/test_annotate_mode1.py``) and src/ on sys.path, as in the other tests.
_REPO_ROOT: Path = Path(__file__).resolve().parent.parent
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

from eval.eval_mode1_detect import ITEM_KEYS, load_annotations  # noqa: E402  # Format validator, keys.
from findsee.config import TARGET_ITEMS  # noqa: E402  # Canonical item order for status lines.
import scripts.annotate_mode1 as am  # noqa: E402  # Module under test.

# zh-TW synonym for "phone" (canonical item), used to check that labels are stored as given.
_PHONE_ZH: str = "\u624b\u6a5f"

# BGR colour the preview uses for phone boxes (mirrors the script's palette; checked on pixels).
_PHONE_BGR: tuple[int, int, int] = (255, 0, 0)


# ---------------------------------------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------------------------------------


def _image_bytes(width: int, height: int, *, ext: str = ".png", value: int = 90) -> bytes:
    """Encode a flat grey synthetic image with a small gradient so different sizes differ in bytes.

    Args:
        width: pixels.
        height: pixels.
        ext: ``".png"`` or ``".jpg"`` (cv2.imencode format).
        value: base grey level 0..255.

    Returns:
        Encoded file bytes.
    """
    # uint8 BGR array (H, W, 3); the x gradient keeps encodings distinct across sizes.
    pixels = np.full((height, width, 3), value, dtype=np.uint8)
    pixels[:, :, 1] = (np.arange(width, dtype=np.int64) % 50 + value // 2).astype(np.uint8)[None, :]
    ok, encoded = cv2.imencode(ext, pixels)
    assert ok
    return encoded.tobytes()


def _write(path: Path, data: bytes) -> Path:
    """Write ``data`` to ``path`` (creating parents) and return ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _exif_jpeg(width: int = 16, height: int = 16) -> bytes:
    """Return a JPEG with a minimal EXIF APP1 segment inserted right after SOI.

    Returns:
        JPEG bytes that ``eval.manifest.has_image_exif`` reports as carrying EXIF.
    """
    plain = _image_bytes(width, height, ext=".jpg")  # Starts with SOI FF D8.
    # "Exif\0\0" + little-endian TIFF header + IFD0 with zero entries + next-IFD offset 0.
    payload = b"Exif\x00\x00" + b"II*\x00\x08\x00\x00\x00" + b"\x00\x00" + b"\x00\x00\x00\x00"
    segment = b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload  # APP1 marker + length.
    return plain[:2] + segment + plain[2:]


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    """Run ``am.main(argv)`` and return ``(exit code, stdout, stderr)``."""
    code = am.main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _doc(path: Path) -> dict:
    """Parse an annotation file as UTF-8 JSON."""
    return json.loads(path.read_text(encoding="utf-8"))


def _tmp_leftovers(folder: Path) -> list[str]:
    """Names of temporary ``.tmp`` files left in ``folder`` (must stay empty after every command)."""
    return sorted(p.name for p in folder.iterdir() if p.name.endswith(".tmp"))


@pytest.fixture()
def project(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> dict:
    """Image root with two photos (200x100 PNG, 64x48 JPEG) and an initialised annotation file.

    Returns:
        ``{"root", "ann", "big", "small"}``: root folder, annotation path, and the two `file` strings.
    """
    root = tmp_path / "root"  # Image root (--image-root).
    _write(root / "photos" / "a_big.png", _image_bytes(200, 100))
    _write(root / "photos" / "b_small.jpg", _image_bytes(64, 48, ext=".jpg"))
    ann = tmp_path / "ann" / "annotations.json"  # Annotation file (parent created by init).
    code, _out, err = _run(
        ["init", "--images", str(root / "photos"), "--split", "dev", "--session", "s01",
         "--out", str(ann), "--image-root", str(root)],
        capsys,
    )
    assert code == 0, err
    return {"root": root, "ann": ann, "big": "photos/a_big.png", "small": "photos/b_small.jpg"}


# ---------------------------------------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------------------------------------


def test_init_lists_direct_images_sorted_with_digests(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """init lists *.jpg/*.jpeg/*.png in any case, direct children only, sorted, POSIX, sha256, no objects."""
    root = tmp_path / "root"
    folder = root / "shots"
    files = {  # name -> bytes
        "b.PNG": _image_bytes(20, 10),
        "a.jpg": _image_bytes(21, 10, ext=".jpg"),
        "c.JPEG": _image_bytes(22, 10, ext=".jpg"),
        "\u684c.png": _image_bytes(23, 10),  # Non-ASCII name: escaped in JSON, read via np.fromfile.
    }
    for name, data in files.items():
        _write(folder / name, data)
    _write(folder / "notes.txt", b"not an image")  # Ignored suffix.
    _write(folder / "x.gif", b"GIF89a")  # Ignored suffix.
    _write(folder / "sub" / "deep.jpg", _image_bytes(8, 8, ext=".jpg"))  # Not a direct child.
    out = tmp_path / "ann.json"
    code, stdout, err = _run(
        ["init", "--images", str(folder), "--split", "web", "--session", "web_01",
         "--out", str(out), "--image-root", str(root)],
        capsys,
    )
    assert code == 0, err
    assert json.loads(stdout)["images"] == 4
    raw = out.read_bytes()
    assert max(raw) < 128  # ensure_ascii=True.
    assert b'\n  "version": 1' in raw  # indent 2.
    doc = json.loads(raw.decode("utf-8"))
    assert doc["version"] == 1
    names = sorted(files)  # Sorted by file name (Python string order).
    assert [e["file"] for e in doc["images"]] == [f"shots/{n}" for n in names]
    for entry, name in zip(doc["images"], names, strict=True):
        assert entry["split"] == "web" and entry["session"] == "web_01"
        assert entry["sha256"] == hashlib.sha256(files[name]).hexdigest()
        assert entry["objects"] == []
    # The written file is a valid LANES 1.2 document.
    assert len(load_annotations(out, image_root=root)) == 4
    assert _tmp_leftovers(tmp_path) == []


def test_init_refuses_existing_out(project: dict, capsys: pytest.CaptureFixture[str]) -> None:
    """init never overwrites an existing annotation file."""
    before = project["ann"].read_bytes()
    code, _out, err = _run(
        ["init", "--images", str(project["root"] / "photos"), "--split", "dev", "--session", "s02",
         "--out", str(project["ann"]), "--image-root", str(project["root"])],
        capsys,
    )
    assert code == 2 and err
    assert project["ann"].read_bytes() == before


def test_init_refuses_empty_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A folder with no JPEG/PNG files is refused and nothing is written."""
    _write(tmp_path / "root" / "empty" / "readme.txt", b"x")
    out = tmp_path / "ann.json"
    code, _out, err = _run(
        ["init", "--images", str(tmp_path / "root" / "empty"), "--split", "dev", "--session", "s01",
         "--out", str(out), "--image-root", str(tmp_path / "root")],
        capsys,
    )
    assert code == 2 and err
    assert not out.exists()


def test_init_refuses_image_outside_root(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Photos that are not under --image-root are refused."""
    _write(tmp_path / "elsewhere" / "p.png", _image_bytes(10, 10))
    (tmp_path / "root").mkdir()
    out = tmp_path / "ann.json"
    code, _out, err = _run(
        ["init", "--images", str(tmp_path / "elsewhere"), "--split", "dev", "--session", "s01",
         "--out", str(out), "--image-root", str(tmp_path / "root")],
        capsys,
    )
    assert code == 2 and err
    assert not out.exists()


def test_init_refuses_exif_and_points_to_sanitize(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A JPEG with an EXIF APP1 segment is refused with a pointer to build_manifest.py sanitize."""
    root = tmp_path / "root"
    _write(root / "p" / "clean.png", _image_bytes(10, 10))
    _write(root / "p" / "phone.jpg", _exif_jpeg())
    out = tmp_path / "ann.json"
    code, _out, err = _run(
        ["init", "--images", str(root / "p"), "--split", "dev", "--session", "s01",
         "--out", str(out), "--image-root", str(root)],
        capsys,
    )
    assert code == 2
    assert "scripts/build_manifest.py sanitize" in err
    assert not out.exists()
    assert _tmp_leftovers(tmp_path) == []


def test_init_refuses_invalid_session_without_leftovers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A session the LANES 1.2 validator rejects fails the temp-file validation; nothing remains."""
    root = tmp_path / "root"
    _write(root / "p" / "a.png", _image_bytes(10, 10))
    out = tmp_path / "ann.json"
    code, _out, err = _run(
        ["init", "--images", str(root / "p"), "--split", "dev", "--session", "bad session",
         "--out", str(out), "--image-root", str(root)],
        capsys,
    )
    assert code == 2 and err
    assert not out.exists()
    assert _tmp_leftovers(tmp_path) == []


def test_init_refuses_unknown_split_as_usage_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """argparse problems return 2 instead of raising SystemExit."""
    code, _out, err = _run(
        ["init", "--images", str(tmp_path), "--split", "train", "--session", "s01", "--out", str(tmp_path / "a.json")],
        capsys,
    )
    assert code == 2 and "train" in err
    code, _out, err = _run(["nosuchcommand"], capsys)
    assert code == 2 and err


# ---------------------------------------------------------------------------------------------------------
# add / remove
# ---------------------------------------------------------------------------------------------------------


def _add(project: dict, label: str, box: str, capsys: pytest.CaptureFixture[str], file: str | None = None) -> tuple[int, str, str]:
    """Run ``add`` on the fixture project (default file: the 200x100 PNG)."""
    return _run(
        ["add", "--annotations", str(project["ann"]), "--file", file or project["big"], "--label", label,
         "--box", box, "--image-root", str(project["root"])],
        capsys,
    )


def test_add_appends_label_as_given(project: dict, capsys: pytest.CaptureFixture[str]) -> None:
    """add stores the label spelling given (English alias or zh-TW) and the box; output stays ASCII."""
    assert _add(project, "phone", "10,20,30,40", capsys)[0] == 0
    code, stdout, err = _add(project, _PHONE_ZH, "0,0,200,100", capsys)  # Box touching the edges is valid.
    assert code == 0, err
    assert json.loads(stdout)["objects"] == 2
    raw = project["ann"].read_bytes()
    assert max(raw) < 128
    entry = _doc(project["ann"])["images"][0]
    assert entry["objects"] == [
        {"label": "phone", "box": [10, 20, 30, 40]},
        {"label": _PHONE_ZH, "box": [0, 0, 200, 100]},
    ]
    assert _doc(project["ann"])["images"][1]["objects"] == []
    assert _tmp_leftovers(project["ann"].parent) == []


@pytest.mark.parametrize(
    ("label", "box", "file"),
    [
        ("sofa", "1,1,5,5", None),  # Unknown label.
        ("phone", "1,2,3", None),  # Three numbers.
        ("phone", "1,2,3,x", None),  # Not an integer.
        ("phone", "-1,2,3,4", None),  # Negative.
        ("phone", "10,10,10,20", None),  # Empty width.
        ("phone", "30,10,20,20", None),  # Inverted.
        ("phone", "0,0,201,50", None),  # Beyond the 200 px width.
        ("phone", "0,0,50,101", None),  # Beyond the 100 px height.
        ("phone", "0,0,5,5", "photos/missing.png"),  # File not in the annotation file.
    ],
)
def test_add_refusals_leave_file_unchanged(
    project: dict, capsys: pytest.CaptureFixture[str], label: str, box: str, file: str | None
) -> None:
    """Every invalid add returns 2 with a message and leaves the annotation file byte-identical."""
    before = project["ann"].read_bytes()
    code, _out, err = _add(project, label, box, capsys, file=file)
    assert code == 2 and err
    assert project["ann"].read_bytes() == before
    assert _tmp_leftovers(project["ann"].parent) == []


def test_add_refuses_changed_image(project: dict, capsys: pytest.CaptureFixture[str]) -> None:
    """A photo whose bytes no longer match the recorded sha256 is refused."""
    before = project["ann"].read_bytes()
    _write(project["root"] / project["big"], _image_bytes(200, 100, value=91))
    code, _out, err = _add(project, "phone", "1,1,5,5", capsys)
    assert code == 2 and "sha256" in err
    assert project["ann"].read_bytes() == before


def test_failed_revalidation_keeps_target(project: dict, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """When the temp-file validation fails, the target is not replaced and the temp file is removed."""
    before = project["ann"].read_bytes()
    calls: list[Path] = []  # Paths load_annotations was called with.
    real = am.load_annotations

    def failing_second_call(path: Path, *, image_root: Path) -> list[dict]:
        """Pass the initial load, fail the re-validation of the temp file."""
        calls.append(Path(path))
        if len(calls) >= 2:
            raise ValueError("simulated validation failure")
        return real(path, image_root=image_root)

    monkeypatch.setattr(am, "load_annotations", failing_second_call)
    code, _out, err = _add(project, "phone", "1,1,5,5", capsys)
    assert code == 2 and "simulated" in err
    assert calls[1].parent == project["ann"].parent  # Temp file lives in the same folder.
    assert calls[1] != project["ann"]
    assert project["ann"].read_bytes() == before
    assert _tmp_leftovers(project["ann"].parent) == []


def _init_argv(root: Path, out: Path, session: str) -> list[str]:
    """argv for ``init`` over ``root/photos`` into ``out`` (dev split, the given session id)."""
    return ["init", "--images", str(root / "photos"), "--split", "dev", "--session", session,
            "--out", str(out), "--image-root", str(root)]


def test_init_race_file_appearing_after_check_is_kept(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file created by another writer after init's up-front check is kept and init refuses.

    The simulated rival writes its annotation file while this run is re-validating its temp file,
    i.e. after ``_cmd_init``'s ``out.exists()`` check; init must refuse and leave no temp file.
    """
    root = tmp_path / "root"
    _write(root / "photos" / "a.png", _image_bytes(20, 10))
    out = tmp_path / "ann.json"  # Shared destination of both "concurrent" inits.
    rival = b'{"rival": true}\n'  # Content the other run wrote; must survive byte for byte.
    real = am.load_annotations

    def rival_writes_during_validation(path: Path, *, image_root: Path) -> list[dict]:
        """Validate normally, then let the rival create ``out`` (window after the exists check)."""
        result = real(path, image_root=image_root)
        if not out.exists():
            out.write_bytes(rival)
        return result

    monkeypatch.setattr(am, "load_annotations", rival_writes_during_validation)
    code, _out, err = _run(_init_argv(root, out, "s01"), capsys)
    assert code == 2 and "already exists" in err
    assert out.read_bytes() == rival
    assert _tmp_leftovers(tmp_path) == []


def test_init_claims_name_before_the_move(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rival exclusive create in the last moment before the move cannot slip in (finding #7).

    The rival tries ``open(out, "xb")`` immediately before the final ``os.replace``. With the old
    exists-then-replace code the name was still free there, the rival succeeded, and the replace
    then silently overwrote the rival's file. With the atomic claim the name is already taken, so
    the rival is refused and this init's document is the one on disk.
    """
    root = tmp_path / "root"
    _write(root / "photos" / "a.png", _image_bytes(20, 10))
    out = tmp_path / "ann.json"
    rival_won: list[bool] = []  # Whether the rival's exclusive create succeeded.
    real_replace = am.os.replace

    def rival_then_replace(src: object, dst: object) -> None:
        """Let a rival try an exclusive create of ``dst``, then perform the real move."""
        try:
            with open(dst, "xb") as fh:  # noqa: PTH123  # Same O_EXCL semantics a second init uses.
                fh.write(b'{"rival": true}\n')
            rival_won.append(True)
        except FileExistsError:
            rival_won.append(False)
        real_replace(src, dst)

    monkeypatch.setattr(am.os, "replace", rival_then_replace)
    code, _out, err = _run(_init_argv(root, out, "s01"), capsys)
    assert code == 0, err
    assert rival_won == [False]  # The name was claimed before the move.
    assert len(load_annotations(out, image_root=root)) == 1  # Our complete document is on disk.
    assert _tmp_leftovers(tmp_path) == []


def test_init_failed_replace_removes_placeholder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the final move fails after the claim, neither the placeholder nor the temp file remains."""
    root = tmp_path / "root"
    _write(root / "photos" / "a.png", _image_bytes(20, 10))
    out = tmp_path / "ann.json"
    seen_claimed: list[bool] = []  # Whether the target was claimed when os.replace was reached.

    def failing_replace(src: object, dst: object) -> None:
        """Record that the placeholder exists, then fail like a locked file would."""
        seen_claimed.append(Path(dst).exists())
        raise PermissionError("simulated locked target")

    monkeypatch.setattr(am.os, "replace", failing_replace)
    code, _out, err = _run(_init_argv(root, out, "s01"), capsys)
    assert code == 2 and "simulated" in err
    assert seen_claimed == [True]  # The name was claimed before the move.
    assert not out.exists()  # Placeholder removed again, so a retry can succeed.
    assert _tmp_leftovers(tmp_path) == []


def test_init_concurrent_runs_exactly_one_wins(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Several threads init the same file at once: exactly one succeeds and the result is valid."""
    import threading  # Local import: only this stress test needs threads.

    root = tmp_path / "root"
    _write(root / "photos" / "a.png", _image_bytes(20, 10))
    _write(root / "photos" / "b.png", _image_bytes(21, 10))
    out = tmp_path / "ann.json"
    runs = 8  # Number of concurrent init calls.
    barrier = threading.Barrier(runs)  # Releases all threads together to maximise overlap.
    codes: list[int] = []  # Exit codes (list.append is thread-safe in CPython).

    def one(index: int) -> None:
        """Wait for all threads, then run init with a distinct session id."""
        barrier.wait()
        codes.append(am.main(_init_argv(root, out, f"s{index:02d}")))

    threads = [threading.Thread(target=one, args=(i,)) for i in range(runs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    capsys.readouterr()  # Discard the interleaved CLI output.
    assert sorted(codes) == [0] + [2] * (runs - 1)
    # The surviving file is complete and valid (written by the single winner).
    assert len(load_annotations(out, image_root=root)) == 2
    assert _tmp_leftovers(tmp_path) == []


def _two_sessions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> tuple[Path, Path, Path]:
    """Image root with two session folders, each listed into its own annotation file (dev and test).

    Returns:
        ``(root, ann_a, ann_b)``; ``ann_a`` has one box on ``s_a/a.png``, ``ann_b`` none.
    """
    root = tmp_path / "root"
    _write(root / "s_a" / "a.png", _image_bytes(30, 20))
    _write(root / "s_b" / "b.png", _image_bytes(31, 20))
    ann_a, ann_b = tmp_path / "ann" / "s_a.json", tmp_path / "ann" / "s_b.json"
    for folder, split, ann in (("s_a", "dev", ann_a), ("s_b", "test", ann_b)):
        code, _out, err = _run(
            ["init", "--images", str(root / folder), "--split", split, "--session", folder,
             "--out", str(ann), "--image-root", str(root)],
            capsys,
        )
        assert code == 0, err
    code, _out, err = _run(
        ["add", "--annotations", str(ann_a), "--file", "s_a/a.png", "--label", "remote", "--box", "1,1,9,9",
         "--image-root", str(root)],
        capsys,
    )
    assert code == 0, err
    return root, ann_a, ann_b


def test_merge_combines_sessions_in_order(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """merge keeps input order, raw labels and both splits, and writes a valid new file."""
    root, ann_a, ann_b = _two_sessions(tmp_path, capsys)
    out = tmp_path / "ann" / "all.json"
    code, stdout, err = _run(
        ["merge", "--inputs", str(ann_b), str(ann_a), "--out", str(out), "--image-root", str(root)], capsys
    )
    assert code == 0, err
    summary = json.loads(stdout)
    assert (summary["inputs"], summary["images"], summary["objects"]) == (2, 2, 1)
    doc = _doc(out)
    assert [e["file"] for e in doc["images"]] == ["s_b/b.png", "s_a/a.png"]  # --inputs order.
    assert doc["images"][1]["objects"] == [{"label": "remote", "box": [1, 1, 9, 9]}]  # Raw label kept.
    assert {e["split"] for e in doc["images"]} == {"dev", "test"}
    assert len(load_annotations(out, image_root=root)) == 2
    assert _tmp_leftovers(out.parent) == []


def test_merge_refuses_duplicate_photo_and_existing_out(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A photo listed in two inputs, an existing --out, or --out equal to an input are refused untouched."""
    root, ann_a, ann_b = _two_sessions(tmp_path, capsys)
    out = tmp_path / "ann" / "all.json"
    # Same file given twice: every photo is duplicated.
    code, _out, err = _run(
        ["merge", "--inputs", str(ann_a), str(ann_a), "--out", str(out), "--image-root", str(root)], capsys
    )
    assert code == 2 and "appears in both" in err
    assert not out.exists()
    # --out is one of the inputs.
    before = ann_a.read_bytes()
    code, _out, err = _run(
        ["merge", "--inputs", str(ann_a), str(ann_b), "--out", str(ann_a), "--image-root", str(root)], capsys
    )
    assert code == 2 and ann_a.read_bytes() == before
    # Existing --out is never overwritten.
    out.write_bytes(b"keep\n")
    code, _out, err = _run(
        ["merge", "--inputs", str(ann_a), str(ann_b), "--out", str(out), "--image-root", str(root)], capsys
    )
    assert code == 2 and "already exists" in err
    assert out.read_bytes() == b"keep\n"
    assert _tmp_leftovers(out.parent) == []


def test_remove_by_index(project: dict, capsys: pytest.CaptureFixture[str]) -> None:
    """remove deletes object N (0-based) of that image; out-of-range indices change nothing."""
    for box in ("1,1,5,5", "2,2,6,6", "3,3,7,7"):
        assert _add(project, "cup", box, capsys)[0] == 0
    base = ["remove", "--annotations", str(project["ann"]), "--file", project["big"]]
    code, stdout, err = _run(base + ["--index", "1"], capsys)
    assert code == 0, err
    assert json.loads(stdout)["removed"] == {"item": "cup", "box": [2, 2, 6, 6]}
    assert [o["box"] for o in _doc(project["ann"])["images"][0]["objects"]] == [[1, 1, 5, 5], [3, 3, 7, 7]]
    before = project["ann"].read_bytes()
    for bad in ("2", "-1"):
        code, _out, err = _run(base + ["--index", bad], capsys)
        assert code == 2 and err
        assert project["ann"].read_bytes() == before
    code, _out, err = _run(
        ["remove", "--annotations", str(project["ann"]), "--file", project["small"], "--index", "0"], capsys
    )
    assert code == 2 and err  # The small image has no objects.


# ---------------------------------------------------------------------------------------------------------
# draw (no window: GUI functions are monkeypatched)
# ---------------------------------------------------------------------------------------------------------


class _FakeGui:
    """Records GUI calls and returns a scripted ``selectROIs`` result."""

    def __init__(self, rois: object, *, raise_error: bool = False) -> None:
        """Store the scripted result.

        Args:
            rois: what ``selectROIs`` returns (array of (x, y, w, h) or an empty tuple).
            raise_error: raise ``cv2.error`` from ``selectROIs`` instead (headless OpenCV).
        """
        self.rois = rois  # Scripted selection.
        self.raise_error = raise_error  # Simulate an OpenCV without GUI support.
        self.shown: list[tuple[int, ...]] = []  # Shapes of the images passed to selectROIs.
        self.calls: list[str] = []  # Names of GUI functions called, in order.

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Replace the cv2 GUI functions (raising=False: present or not in this OpenCV build)."""
        monkeypatch.setattr(cv2, "namedWindow", self.named_window, raising=False)
        monkeypatch.setattr(cv2, "imshow", self.imshow, raising=False)
        monkeypatch.setattr(cv2, "selectROIs", self.select_rois, raising=False)
        monkeypatch.setattr(cv2, "destroyAllWindows", self.destroy_all, raising=False)

    def named_window(self, *args: object, **kwargs: object) -> None:
        """Fake ``cv2.namedWindow``."""
        self.calls.append("namedWindow")

    def imshow(self, *args: object, **kwargs: object) -> None:
        """Fake ``cv2.imshow``."""
        self.calls.append("imshow")

    def select_rois(self, window: str, image: np.ndarray, *args: object, **kwargs: object) -> object:
        """Fake ``cv2.selectROIs``: record the displayed shape and return the scripted ROIs."""
        self.calls.append("selectROIs")
        assert isinstance(window, str) and window.isascii()
        self.shown.append(tuple(image.shape))
        if self.raise_error:
            raise cv2.error("simulated: no GUI backend")
        return self.rois

    def destroy_all(self) -> None:
        """Fake ``cv2.destroyAllWindows``."""
        self.calls.append("destroyAllWindows")


def _draw(root: Path, ann: Path, file: str, label: str, capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    """Run ``draw``."""
    return _run(
        ["draw", "--annotations", str(ann), "--file", file, "--label", label, "--image-root", str(root)], capsys
    )


def _single_image_project(tmp_path: Path, width: int, height: int, capsys: pytest.CaptureFixture[str]) -> tuple[Path, Path, str]:
    """Create a one-image project of the given size and return ``(root, annotation path, file)``."""
    root = tmp_path / "root"
    _write(root / "p" / "img.png", _image_bytes(width, height))
    ann = tmp_path / "ann.json"
    code, _out, err = _run(
        ["init", "--images", str(root / "p"), "--split", "synthetic", "--session", "s01",
         "--out", str(ann), "--image-root", str(root)],
        capsys,
    )
    assert code == 0, err
    return root, ann, "p/img.png"


def test_draw_scales_back_skips_empty_and_clips(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """A 2560x1280 photo is shown at 1280x640; boxes are scaled x2, empty ones skipped, overflow clipped."""
    root, ann, file = _single_image_project(tmp_path, 2560, 1280, capsys)
    gui = _FakeGui(np.array([[10, 20, 30, 40], [5, 5, 0, 0], [1270, 630, 50, 50]], dtype=np.int32))
    gui.install(monkeypatch)
    code, stdout, err = _draw(root, ann, file, "remote", capsys)
    assert code == 0, err
    assert gui.shown == [(640, 1280, 3)]
    assert gui.calls[-1] == "destroyAllWindows"
    assert json.loads(stdout)["added"] == 2
    assert _doc(ann)["images"][0]["objects"] == [
        {"label": "remote", "box": [20, 40, 80, 120]},
        {"label": "remote", "box": [2540, 1260, 2560, 1280]},
    ]


def test_draw_rounds_outward(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """A 1281 px wide photo maps display x 1..2 to image 1..3 (floor start, ceil end)."""
    root, ann, file = _single_image_project(tmp_path, 1281, 100, capsys)
    gui = _FakeGui(np.array([[1, 1, 1, 1]], dtype=np.int32))
    gui.install(monkeypatch)
    code, _out, err = _draw(root, ann, file, "keys", capsys)
    assert code == 0, err
    assert gui.shown == [(100, 1280, 3)]
    # x: 1 * 1281/1280 = 1.0008 -> 1; 2 * 1281/1280 = 2.0016 -> 3. y: factor 100/100 = 1 -> 1..2.
    assert _doc(ann)["images"][0]["objects"] == [{"label": "keys", "box": [1, 1, 3, 2]}]


def test_draw_small_image_identity(project: dict, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Photos within 1280 px are shown unscaled and boxes are stored as drawn, label as given."""
    gui = _FakeGui(np.array([[3, 4, 10, 20]], dtype=np.int32))
    gui.install(monkeypatch)
    code, _out, err = _draw(project["root"], project["ann"], project["small"], _PHONE_ZH, capsys)
    assert code == 0, err
    assert gui.shown == [(48, 64, 3)]
    assert _doc(project["ann"])["images"][1]["objects"] == [{"label": _PHONE_ZH, "box": [3, 4, 13, 24]}]


def test_draw_escape_without_box_changes_nothing(project: dict, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Esc with no selection (empty tuple) returns 0 and leaves the file byte-identical."""
    before = project["ann"].read_bytes()
    gui = _FakeGui(())
    gui.install(monkeypatch)
    code, stdout, err = _draw(project["root"], project["ann"], project["big"], "cup", capsys)
    assert code == 0, err
    assert json.loads(stdout)["added"] == 0
    assert project["ann"].read_bytes() == before
    assert "destroyAllWindows" in gui.calls


def test_draw_gui_error_closes_windows(project: dict, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """A cv2.error from selectROIs (headless OpenCV) returns 2, closes windows and changes nothing."""
    before = project["ann"].read_bytes()
    gui = _FakeGui((), raise_error=True)
    gui.install(monkeypatch)
    code, _out, err = _draw(project["root"], project["ann"], project["big"], "cup", capsys)
    assert code == 2 and "simulated" in err
    assert gui.calls[-1] == "destroyAllWindows"
    assert project["ann"].read_bytes() == before


def test_draw_unknown_label_opens_no_window(project: dict, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """An unknown label is refused before any GUI call."""
    gui = _FakeGui(np.array([[1, 1, 5, 5]], dtype=np.int32))
    gui.install(monkeypatch)
    code, _out, err = _draw(project["root"], project["ann"], project["big"], "sofa", capsys)
    assert code == 2 and err
    assert gui.calls == []


# ---------------------------------------------------------------------------------------------------------
# preview
# ---------------------------------------------------------------------------------------------------------


def test_preview_writes_boxed_pngs(project: dict, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """One decodable PNG per image, same size, box edge drawn in the item colour; no overwrite."""
    assert _add(project, "phone", "10,30,60,70", capsys)[0] == 0
    out = tmp_path / "preview"
    argv = ["preview", "--annotations", str(project["ann"]), "--out", str(out), "--image-root", str(project["root"])]
    code, stdout, err = _run(argv, capsys)
    assert code == 0, err
    assert json.loads(stdout)["written"] == 2
    assert sorted(p.name for p in out.iterdir()) == ["000_a_big.png", "001_b_small.png"]  # <index>_<stem>.png
    big = cv2.imdecode(np.fromfile(out / "000_a_big.png", dtype=np.uint8), cv2.IMREAD_COLOR)
    assert big.shape == (100, 200, 3)
    # Bottom-right corner pixel of the half-open box [10, 30, 60, 70] is (x=59, y=69).
    assert tuple(int(v) for v in big[69, 59]) == _PHONE_BGR
    small = cv2.imdecode(np.fromfile(out / "001_b_small.png", dtype=np.uint8), cv2.IMREAD_COLOR)
    assert small.shape == (48, 64, 3)
    # Second run refuses to overwrite.
    before = (out / "000_a_big.png").read_bytes()
    code, _out, err = _run(argv, capsys)
    assert code == 2 and err
    assert (out / "000_a_big.png").read_bytes() == before


def test_preview_raw_photos_only_into_private(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Photos under the active data/raw/ preview only into data/private/ (FINDSEE_DATA_DIR in tmp_path)."""
    data_dir = tmp_path / "data"  # Fake active data root; the real data/ is never touched.
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(data_dir))
    _write(data_dir / "raw" / "s01" / "desk.png", _image_bytes(40, 30))
    ann = tmp_path / "ann.json"
    code, _out, err = _run(
        ["init", "--images", str(data_dir / "raw" / "s01"), "--split", "dev", "--session", "s01",
         "--out", str(ann), "--image-root", str(tmp_path)],
        capsys,
    )
    assert code == 0, err
    refused = tmp_path / "preview_public"
    code, _out, err = _run(
        ["preview", "--annotations", str(ann), "--out", str(refused), "--image-root", str(tmp_path)], capsys
    )
    assert code == 2 and err
    assert not refused.exists()
    allowed = data_dir / "private" / "preview"
    code, _out, err = _run(
        ["preview", "--annotations", str(ann), "--out", str(allowed), "--image-root", str(tmp_path)], capsys
    )
    assert code == 0, err
    assert [p.name for p in allowed.iterdir()] == ["000_desk.png"]


# ---------------------------------------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------------------------------------


def test_status_counts_and_empty_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """status prints ASCII totals, a count for every item key, and the files without objects."""
    root = tmp_path / "root"
    _write(root / "p" / "a.png", _image_bytes(50, 50))
    _write(root / "p" / "\u684c.png", _image_bytes(51, 50))
    ann = tmp_path / "ann.json"
    assert _run(
        ["init", "--images", str(root / "p"), "--split", "dev", "--session", "s01", "--out", str(ann),
         "--image-root", str(root)],
        capsys,
    )[0] == 0
    for label, box in (("phone", "1,1,5,5"), (_PHONE_ZH, "2,2,6,6"), ("cup", "3,3,9,9")):
        assert _run(
            ["add", "--annotations", str(ann), "--file", "p/a.png", "--label", label, "--box", box,
             "--image-root", str(root)],
            capsys,
        )[0] == 0
    code, stdout, err = _run(["status", "--annotations", str(ann)], capsys)
    assert code == 0, err
    assert stdout.isascii()
    expected_counts = {"phone": 2, "cup": 1}
    expected = ["images 2", "objects 3"]
    expected += [f"{ITEM_KEYS[item]} {expected_counts.get(ITEM_KEYS[item], 0)}" for item in TARGET_ITEMS]
    expected += ["no_objects p/\\u684c.png"]
    assert stdout.splitlines() == expected


def test_status_invalid_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An invalid or missing annotation file returns 2 with a message."""
    bad = _write(tmp_path / "bad.json", b'{"version": 2, "images": []}')
    code, _out, err = _run(["status", "--annotations", str(bad)], capsys)
    assert code == 2 and err
    code, _out, err = _run(["status", "--annotations", str(tmp_path / "missing.json")], capsys)
    assert code == 2 and err

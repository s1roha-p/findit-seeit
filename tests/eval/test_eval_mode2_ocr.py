"""Exercise the Mode 2 OCR CLI and per-photo metrics with synthetic cards and fake OCR."""

import csv  # Write temporary UTF-8 manifests with the standard CSV dialect.
import hashlib  # Compute fixture digests independently of the evaluator.
import json  # Inspect CLI output and saved records without relying on formatting.
import subprocess  # Build temporary git repositories for real E2 provenance tests.
from dataclasses import asdict, replace  # Compare frozen preset fields across variants.
from datetime import datetime, timezone  # Freeze the test record ID across two invocations.
from pathlib import Path  # Compare resolved fixture and record paths.
from unittest.mock import Mock  # Count real decodes and fake OCR calls.

import cv2  # Encode synthetic cards in two lossless formats.
import numpy as np  # Create BGR pixel arrays and verify decoded images.
import pytest  # Supply fixtures, exception assertions and parametrized cases.

from eval import eval_mode2_ocr as evaluator  # The module under test.
from findsee.mode2.presets import get_preset  # Obtain a known frozen baseline.

# Declare the canonical 7-column manifest schema independently of the script's constants.
FIELDS = ("file", "session", "split", "sha256", "consent", "size_band", "ground_truth")


def _card(path, *, level=30):
    """Write a small two-tone BGR uint8 card and return its uncompressed pixels."""
    # Allocate 24 x 32 pixels with a neutral background and a bright rectangle.
    frame = np.full((24, 32, 3), level, dtype=np.uint8)
    frame[6:18, 8:24] = 230  # Simple synthetic foreground without personal data.
    # Encode in memory so the filesystem write supports Unicode names on Windows.
    ok, data = cv2.imencode(path.suffix, frame)
    assert ok  # The selected PNG or BMP encoder must be available.
    path.write_bytes(data.tobytes())  # Save the encoded fixture under tmp_path.
    return frame  # Lossless formats should decode to these exact pixels.


def _entry(path, *, split="dev", band="small", reference="AB", session=None, consent="mockup"):
    """Label a fixture with its current encoded hash and synthetic ground truth."""
    resolved_session = session if session is not None else ("synthetic-dev" if split == "dev" else "synthetic-test")
    return {
        "file": path.name,  # Relative neutral ASCII path beside base_dir / manifest.
        "session": resolved_session,  # Neutral lowercase ASCII session identifier (no leakage).
        "split": split,  # Dataset subset the fixture contributes to.
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),  # Digest of encoded bytes.
        "consent": consent,  # Coded consent provenance (A-004).
        "size_band": band,  # Text-size band used for grouping.
        "ground_truth": reference,  # Fake text used for CER.
    }


def _manifest(directory, rows, *, fields=FIELDS):
    """Save a temporary OCR manifest and return the CSV path."""
    path = directory / "split.csv"  # Use the usual manifest basename under tmp_path.
    # UTF-8 and explicit newline control preserve quoted content on Windows.
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)  # Use the desired header for this test.
        writer.writeheader()  # Include headers even when the selected split is empty.
        writer.writerows(rows)  # Write fixtures in deterministic order.
    return path  # Used by both the loader and the CLI tests.


def _cli_args(manifest, *, split="dev", condition="cataract"):
    """Build a CLI invocation anchored at a temporary manifest."""
    return [
        "--manifest", str(manifest),  # Always use the test fixture path.
        "--split", split,  # Select the test's chosen subset.
        "--condition", condition,  # Simulate the requested condition.
    ]


def test_load_manifest_validates_whole_file_and_resolves_unicode_dir(tmp_path):
    """An explicit Unicode base resolves neutral files cleanly when the whole CSV is valid."""
    # Place the image in a Unicode base directory away from the manifest.
    base = tmp_path / "images_\u6e2c\u8a66"
    base.mkdir()
    photo = base / "card.png"
    other = base / "other.png"
    _card(photo)
    _card(other, level=40)
    # Include quoted Unicode multiline text and a valid second-split row with its own session.
    selected = _entry(photo, reference="\u6e2c\u8a66,\nAB", session="s01")
    unselected = _entry(other, split="test", session="s02")
    manifest = _manifest(tmp_path, [unselected, selected])
    rows = evaluator.load_manifest(str(manifest), split="dev", base_dir=str(base))
    assert len(rows) == 1  # Only the development image is returned.
    assert all(rows[0][key] == value for key, value in selected.items())  # CSV values survive parsing.
    assert Path(rows[0]["resolved_path"]) == photo.resolve()  # Absolute Unicode target.


@pytest.mark.parametrize(
    "defect",
    [
        "blank_consent",
        "cross_split_leak",
        "mistyped_split",
        "surplus_csv_cell",
        "duplicate_file",
        "invalid_unselected_crop",
        "invalid_unselected_box",
    ],
)
def test_load_manifest_rejects_whole_file_and_unselected_defects(tmp_path, defect):
    """Every A-001 / whole-file invariant is enforced regardless of which split holds the defect."""
    p1 = tmp_path / "a.png"
    p2 = tmp_path / "b.png"
    _card(p1, level=30)
    _card(p2, level=40)
    d1 = hashlib.sha256(p1.read_bytes()).hexdigest()
    d2 = hashlib.sha256(p2.read_bytes()).hexdigest()

    header = "file,session,split,sha256,consent,size_band,ground_truth"
    if defect == "invalid_unselected_crop":
        header += ",target_in_crop"
        lines = [
            f"a.png,s01,dev,{d1},mockup,small,AB,yes",
            f"b.png,s02,test,{d2},mockup,small,AB,bad_token",
        ]
    elif defect == "invalid_unselected_box":
        header += ",target_box"
        lines = [
            f"a.png,s01,dev,{d1},mockup,small,AB,",
            f"b.png,s02,test,{d2},mockup,small,AB,not_a_box",
        ]
    elif defect == "blank_consent":
        lines = [
            f"a.png,s01,dev,{d1},,small,AB",
            f"b.png,s02,test,{d2},mockup,small,AB",
        ]
    elif defect == "cross_split_leak":
        lines = [
            f"a.png,s01,dev,{d1},mockup,small,AB",
            f"b.png,s01,test,{d2},mockup,small,AB",
        ]
    elif defect == "mistyped_split":
        lines = [
            f"a.png,s01,dev,{d1},mockup,small,AB",
            f"b.png,s02,Test,{d2},mockup,small,AB",
        ]
    elif defect == "surplus_csv_cell":
        lines = [
            f"a.png,s01,dev,{d1},mockup,small,take three,after meals",
            f"b.png,s02,test,{d2},mockup,small,AB",
        ]
    else:  # duplicate_file
        lines = [
            f"a.png,s01,dev,{d1},mockup,small,AB",
            f"a.png,s01,dev,{d1},mockup,small,AB",
        ]
    manifest = tmp_path / "bad_split.csv"
    manifest.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        evaluator.load_manifest(manifest, split="dev")


def test_load_manifest_resolves_sidecar_and_rejects_missing_or_mismatch(tmp_path):
    """Sidecar sha256 pointers resolve verified plaintext only when a matching sidecar is supplied."""
    photo = tmp_path / "rx.png"
    _card(photo, level=35)
    img_sha = hashlib.sha256(photo.read_bytes()).hexdigest()
    secret_gt = "\u6bcf\u65e5\u4e00\u6b21"
    gt_sha = hashlib.sha256(secret_gt.encode("utf-8")).hexdigest()
    manifest = _manifest(
        tmp_path,
        [_entry(photo, consent="self", reference=f"sha256:{gt_sha}")],
    )
    with pytest.raises(ValueError, match="ground_truth_sidecar"):
        evaluator.load_manifest(manifest, split="dev")

    bad_sidecar = tmp_path / "bad_sidecar.json"
    bad_sidecar.write_text(json.dumps({img_sha: "tampered"}), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        evaluator.load_manifest(manifest, split="dev", ground_truth_sidecar=bad_sidecar)

    sidecar = tmp_path / "sidecar.json"
    sidecar.write_text(json.dumps({img_sha: secret_gt}, ensure_ascii=True), encoding="utf-8")
    rows = evaluator.load_manifest(manifest, split="dev", ground_truth_sidecar=sidecar)
    assert rows[0]["ground_truth"] == secret_gt


def test_load_manifest_uses_repo_fallback(tmp_path, monkeypatch):
    """A relative path may resolve from the repository when absent beside the CSV."""
    # Substitute a temporary repository root so the fallback only reads synthetic data.
    monkeypatch.setattr(evaluator, "REPO_ROOT", tmp_path)
    manifests = tmp_path / "manifests"  # A distinct location from the image root.
    manifests.mkdir()
    photo = tmp_path / "card.bmp"  # This name is absent from the manifest directory.
    _card(photo)
    manifest = _manifest(manifests, [_entry(photo)])
    rows = evaluator.load_manifest(manifest, split="dev")
    assert Path(rows[0]["resolved_path"]) == photo.resolve()  # Fallback found the right image.


def test_load_manifest_checks_hashes_unless_disabled(tmp_path):
    """A valid-looking stale digest is rejected unless verification is disabled."""
    photo = tmp_path / "card.bmp"  # Ordinary relative image beside the manifest.
    _card(photo)
    manifest = _manifest(tmp_path, [dict(_entry(photo), sha256="0" * 64)])
    # Check the documented error class without depending on the message.
    with pytest.raises(ValueError):
        evaluator.load_manifest(manifest, split="dev")
    rows = evaluator.load_manifest(manifest, split="dev", verify_hashes=False)
    assert Path(rows[0]["resolved_path"]) == photo.resolve()  # Optional digest check permits loading.


@pytest.mark.parametrize("problem", ["split", "header", "band", "missing_image"])
def test_load_manifest_rejects_invalid_inputs(tmp_path, monkeypatch, problem):
    """Enforce split, column, band and file requirements with contract error classes."""
    # Constrain any repo-relative fallback to the synthetic fixture directory.
    monkeypatch.setattr(evaluator, "REPO_ROOT", tmp_path)
    photo = tmp_path / "card.png"  # Valid image used for the malformed label cases.
    _card(photo)
    row = _entry(photo)  # Mutate only the targeted field for each case.
    split = "unknown" if problem == "split" else "dev"
    fields = FIELDS
    if problem == "header":
        # Remove the required OCR label from the header and the fixture row.
        row.pop("ground_truth")
        fields = tuple(field for field in FIELDS if field != "ground_truth")
    if problem == "band":
        row["size_band"] = "unknown"  # Selected row has an invalid font-size group.
    if problem == "missing_image":
        row["file"] = "absent.png"  # Image exists in neither applicable location.
    manifest = _manifest(tmp_path, [row], fields=fields)
    expected_error = FileNotFoundError if problem == "missing_image" else ValueError
    with pytest.raises(expected_error):
        # Even an unchecked manifest still requires valid labels and existing files.
        evaluator.load_manifest(manifest, split=split, verify_hashes=False)


def test_load_manifest_accepts_optional_crop_labels_for_valid_manifest(tmp_path):
    """Validate crop label aliases across the whole CSV while returning only the selected split."""
    assert evaluator.MANIFEST_FIELDS == FIELDS  # A crop annotation is never a required CSV column.
    labels = ("TrUe", "1", "YeS", "FaLsE", "0", "nO", "", " \t ")  # True, false, and unspecified aliases.
    selected = []  # Keep a distinct image for each selected CSV row.
    for index, label in enumerate(labels):
        photo = tmp_path / f"crop_{index}.png"  # Use only synthetic cards.
        _card(photo, level=30 + index)  # Distinct input bytes and digest for each label.
        selected.append(dict(_entry(photo), target_in_crop=label))
    other = tmp_path / "other.png"
    _card(other, level=99)
    unselected = dict(_entry(other, split="test", session="other-test"), target_in_crop="false")
    fields = (*FIELDS, "target_in_crop")  # This manifest opts in to the extra column.
    manifest = _manifest(tmp_path, [unselected, *selected], fields=fields)
    rows = evaluator.load_manifest(manifest, split="dev")
    assert len(rows) == len(labels)  # Only the requested dev split rows are returned.
    assert all(isinstance(row["target_in_crop"], str) for row in rows)
    result = evaluator.evaluate_preset(rows, condition="amd", preset="amd", ocr_backend=lambda _image: "AB")
    assert [item["target_in_crop"] for item in result["per_item"]] == [
        True, True, True, False, False, False, None, None,
    ]  # The annotation is normalized at evaluation time.


def test_load_manifest_rejects_invalid_selected_crop_label(tmp_path):
    """Reject a malformed crop field in an otherwise valid selected CSV row."""
    photo = tmp_path / "crop.png"  # Valid image with an invalid optional annotation.
    _card(photo)
    row = dict(_entry(photo), target_in_crop="unknown")
    manifest = _manifest(tmp_path, [row], fields=(*FIELDS, "target_in_crop"))
    with pytest.raises(ValueError):
        evaluator.load_manifest(manifest, split="dev")


# Direct rows accept actual bools and nullable values in addition to CSV strings.
@pytest.mark.parametrize(
    "annotation,expected",
    [(True, True), (False, False), (None, None), ("yEs", True), ("0", False), (" \t", None)],
)
def test_evaluate_preset_normalizes_direct_crop_label(tmp_path, annotation, expected):
    """Normalize direct crop annotations even when the manifest loader is bypassed."""
    photo = tmp_path / "crop.png"  # Supply the path that the loader would resolve.
    _card(photo)
    row = dict(_entry(photo), resolved_path=str(photo), target_in_crop=annotation)
    result = evaluator.evaluate_preset([row], condition="amd", preset="amd", ocr_backend=lambda _image: "AB")
    assert result["per_item"][0]["target_in_crop"] is expected  # Distinguish booleans from numeric aliases.


# Literal integers are invalid direct annotations, although their CSV spellings are accepted.
@pytest.mark.parametrize("annotation", ["unknown", 1, 0, {}])
@pytest.mark.parametrize("compare", [False, True], ids=["preset", "denoisers"])
def test_evaluators_reject_invalid_direct_crop_label(tmp_path, annotation, compare):
    """Validate direct rows independently of CSV parsing in both evaluation APIs."""
    photo = tmp_path / "crop.png"  # A valid photo isolates the annotation error.
    _card(photo)
    row = dict(_entry(photo), resolved_path=str(photo), target_in_crop=annotation)
    options = {"condition": "amd", "ocr_backend": lambda _image: "AB"}  # No OCR engine required.
    with pytest.raises(ValueError):
        if compare:
            evaluator.compare_denoisers([row], base_preset="amd", denoisers=("median",), **options)
        else:
            evaluator.evaluate_preset([row], preset="amd", **options)


@pytest.mark.parametrize("contents", [None, b"", b"invalid encoded image"])
def test_evaluate_preset_reports_bad_image_as_value_error(tmp_path, contents):
    """A disappeared file, empty encoded buffer, and invalid format are decoding errors."""
    photo = tmp_path / "card.png"  # Establish a valid manifest before changing image contents.
    _card(photo)
    rows = evaluator.load_manifest(_manifest(tmp_path, [_entry(photo)]), split="dev")
    if contents is None:
        photo.unlink()  # Simulate a read failure after manifest validation.
    else:
        photo.write_bytes(contents)  # Replace the valid encoding with an invalid buffer.
    with pytest.raises(ValueError):
        evaluator.evaluate_preset(rows, condition="amd", preset="amd", ocr_backend=lambda image: "AB")


def test_evaluate_preset_arms_and_summary(tmp_path, monkeypatch):
    """OCR sees all three arm inputs, and summaries omit undefined CERs and pairs."""
    # Background values identify the source photo independently of the reference.
    entries = []
    # Allocate disjoint pixel markers to distinguish both source and arm.
    cases = [
        (30, "small", "AB", ("XX", "XX", "AX")),  # Enhancement gains.
        (50, "small", "AB", ("AX", "AB", "AB")),  # Enhancement ties.
        (70, "small", "AB", ("XX", "AB", "XX")),  # Enhancement regresses.
        (90, "medium", " \n ", ("", "", "")),  # CER is undefined.
    ]
    # Attach the three fake responses to the original and transformed markers.
    answers = {}
    for level, band, reference, arm_answers in cases:
        photo = tmp_path / f"card_{level}.png"  # One lossless fixture per row.
        _card(photo, level=level)  # Top-left intensity marks the original.
        entries.append(_entry(photo, band=band, reference=reference))  # Include the reference separately.
        answers.update(zip((level, level + 1, level + 11), arm_answers))  # Match labels to OCR frames.
    # Load the selected fixtures as the evaluator's resolved input rows.
    rows = evaluator.load_manifest(_manifest(tmp_path, entries), split="dev")
    chosen = get_preset("amd")  # Hold the actual preset constant in the fake enhancement.
    # Track which frames each operation receives without requiring a call order.
    events = []

    def fake_simulate(image, condition, params_version):
        """Mark the supplied BGR frame as simulated and record the original marker."""
        assert condition == "amd" and params_version == "v1"  # Same options in both arms.
        events.append(("simulate", int(image[0, 0, 0])))
        return image + 1  # Mark every channel; all fixture pixels have headroom in uint8.

    def fake_enhance(image, preset):
        """Mark a frame as enhanced so the simulator and OCR can identify its provenance."""
        assert preset == chosen  # The original preset reaches enhancement.
        events.append(("enhance", int(image[0, 0, 0])))
        return image + 10  # Distinct from the simulation marker.

    def fake_ocr(image):
        """Identify the input arm and return its controlled OCR response."""
        marker = int(image[0, 0, 0])  # Unique source-and-arm intensity.
        events.append(("ocr", marker))  # Record each invocation.
        return answers[marker]  # An unexpected marker exposes an invalid arm input.

    # Replace only the pixel transforms; use the public OCR adapter with injected recognition.
    monkeypatch.setattr(evaluator, "simulate", fake_simulate)
    monkeypatch.setattr(evaluator, "enhance", fake_enhance)
    # Use a custom-input path through the API by passing the resolved preset directly.
    outcome = evaluator.evaluate_preset(rows, condition="amd", preset=chosen, ocr_backend=fake_ocr)
    # Inventory the protocol operations using their input frame markers.
    expected_events = []
    for level, _band, _reference, _arm_answers in cases:
        # The final simulator must receive the enhanced original.
        expected_events.extend([
            ("ocr", level),
            ("simulate", level),
            ("ocr", level + 1),
            ("enhance", level),
            ("simulate", level + 10),
            ("ocr", level + 11),
        ])
    assert sorted(events) == sorted(expected_events)  # Require each specified arm for each image.
    assert outcome["preset"] == "amd" and outcome["condition"] == "amd"
    assert outcome["simulate_version"] == "v1"
    assert outcome["ocr_engine"] == "paddleocr:chinese_cht"
    assert outcome["n"] == len(outcome["per_item"]) == 4  # Preserve rows with undefined CER.
    # CERs are in halves for these two-character references.
    metrics = {
        "cer_original": 1.0,  # Median of 1, 0.5, and 1.
        "cer_original_sim": 0.0,  # Median of 1, 0, and 0.
        "cer_enhanced_sim": 0.5,  # Median of 0.5, 0, and 1.
        "improved_share": pytest.approx(1 / 3),  # One gain, one tie, and one regression.
    }
    assert all(outcome[key] == value for key, value in metrics.items())
    assert outcome["by_size_band"] == {
        "small": {"n": 3, **metrics},  # Three defined pairs.
        "medium": {"n": 1, **dict.fromkeys(metrics)},  # Populated group with undefined CERs.
        "large": None,  # Empty groups are null.
    }
    # Project the audit fields separately from the existing per-arm CER and size-band contracts.
    audit_fields = (
        "ref_len", "edit_distance_original", "edit_distance_original_sim",
        "edit_distance_enhanced_sim", "null_reason", "paired_diff",
    )
    items = outcome["per_item"]  # The manifest order aligns the expected distances with the source rows.
    expected_audit = [
        (2, 2, 2, 1, None, 0.5),  # Enhancement removes one of two edits in the simulated arms.
        (2, 1, 0, 0, None, 0.0),  # Both simulated arms match the reference.
        (2, 2, 0, 2, None, -1.0),  # Enhancement adds two edits over two reference characters.
        (0, None, None, None, "empty_normalized_reference", None),  # All three CERs are undefined.
    ]
    assert [tuple(item[field] for field in audit_fields) for item in items] == expected_audit
    for item in items:
        # The audit schema contains only identifiers, counts, flags, reasons, and metrics.
        assert set(item) == {
            "file", "size_band", "cer_original", "cer_original_sim", "cer_enhanced_sim", "improved",
            "session", "target_in_crop", *audit_fields,
        }
        assert item["session"] == "synthetic-dev"  # Preserve the source session identifier.
        assert item["target_in_crop"] is None  # These rows use the legacy CSV columns.
    assert outcome["session_summary"] == evaluator.summarize_by_session(items)  # Public top-level audit.


def test_summarize_by_session_equal_band_weighting_and_sorted_sessions():
    """Count all photos and give each band one vote within a complete session."""
    # Zeta has a negative photo-weighted mean and a positive equally weighted band mean.
    pairs = [
        ("zeta", "small", -0.5), ("zeta", "small", -0.25), ("zeta", "small", -0.125),
        ("zeta", "small", -0.125), ("zeta", "small", None),
        ("zeta", "medium", 0.5), ("zeta", "large", 0.0),
        # These complete sessions tie and lose respectively; neither is a session win.
        ("gamma", "small", -0.25), ("gamma", "medium", 0.0), ("gamma", "large", 0.25),
        ("beta", "small", 0.0), ("beta", "medium", -0.25), ("beta", "large", -0.5),
        # Alpha has an undefined band mean despite three populated bands.
        ("alpha", "small", 0.5), ("alpha", "medium", None), ("alpha", "large", 0.0),
        # Delta has an absent band as well as a wholly undefined band.
        ("delta", "small", None), ("delta", "medium", 0.25),
    ]
    items = [
        {"session": session, "size_band": band, "paired_diff": diff}
        for session, band, diff in pairs
    ]  # A grouping input needs only session, band, and paired CER difference.
    assert "summarize_by_session" in evaluator.__all__  # Expose the grouping to record consumers.
    summary = evaluator.summarize_by_session(items)
    assert set(summary) == {
        "n_sessions", "n_complete_sessions", "session_wins", "session_ties_or_losses",
        "wins", "ties", "losses", "undefined_pairs", "sessions",
    }
    assert (
        summary["n_sessions"], summary["n_complete_sessions"],
        summary["session_wins"], summary["session_ties_or_losses"],
    ) == (5, 3, 1, 2)
    assert (summary["wins"], summary["ties"], summary["losses"], summary["undefined_pairs"]) == (4, 4, 7, 3)
    sessions = summary["sessions"]  # Input order deliberately differs from key order.
    assert list(sessions) == ["alpha", "beta", "delta", "gamma", "zeta"]
    assert sessions["zeta"] == {
        "band_counts": {"small": 5, "medium": 1, "large": 1},
        "band_mean_diff": {"small": -0.25, "medium": 0.5, "large": 0.0},
        "has_all_bands": True,
        "equal_band_mean_diff": pytest.approx(0.25 / 3),
        "session_win": True,
    }
    assert sessions["gamma"]["equal_band_mean_diff"] == 0.0 and sessions["gamma"]["session_win"] is False
    assert sessions["beta"]["equal_band_mean_diff"] == -0.25 and sessions["beta"]["session_win"] is False
    assert sessions["alpha"] == {
        "band_counts": {"small": 1, "medium": 1, "large": 1},
        "band_mean_diff": {"small": 0.5, "medium": None, "large": 0.0},
        "has_all_bands": False,
        "equal_band_mean_diff": None,
        "session_win": None,
    }
    assert sessions["delta"] == {
        "band_counts": {"small": 1, "medium": 1, "large": 0},
        "band_mean_diff": {"small": None, "medium": 0.25, "large": None},
        "has_all_bands": False,
        "equal_band_mean_diff": None,
        "session_win": None,
    }


# Bare strings and bytes are sequences, but they cannot represent a collection of paired items.
@pytest.mark.parametrize("items", [None, {}, "x", b"x", bytearray(b"x"), [False]])
def test_summarize_by_session_rejects_invalid_collection(items):
    """Require a non-string sequence of mappings."""
    with pytest.raises(ValueError):
        evaluator.summarize_by_session(items)


# Omitted, blank, and mistyped session keys and invalid band labels all fail validation.
@pytest.mark.parametrize(
    "item",
    [
        {"size_band": "small"},
        {"session": "", "size_band": "small"},
        {"session": " \t", "size_band": "small"},
        {"session": 7, "size_band": "small"},
        {"session": "demo"},
        {"session": "demo", "size_band": "unknown"},
    ],
)
def test_summarize_by_session_rejects_invalid_group_labels(item):
    """Reject paired items that cannot be assigned to a session and known size band."""
    with pytest.raises(ValueError):
        evaluator.summarize_by_session([{**item, "paired_diff": 0.5}])


def test_compare_denoisers_replaces_only_denoise(tmp_path, monkeypatch):
    """The comparison passes copied settings and common options to each evaluation."""
    base = replace(get_preset("cataract"), name="custom", zoom=1.5)  # Preserve custom settings too.
    base_fields = asdict(base)  # Snapshot the values before any replacement.
    photo = tmp_path / "card.png"  # Shared image fixture for all denoisers.
    _card(photo)
    rows = evaluator.load_manifest(_manifest(tmp_path, [_entry(photo)]), split="dev")
    applied = {}  # Map denoiser names to preset copies passed to enhancement.

    def observe_enhance(image, preset):
        """Capture the effective settings while leaving the test pixels intact."""
        applied[preset.denoise] = preset
        return image.copy()  # Mirror the pure transform's new output.

    # Exercise the comparison route using the public evaluator and fake OCR.
    monkeypatch.setattr(evaluator, "enhance", observe_enhance)
    comparisons = evaluator.compare_denoisers(
        rows, condition="amd", base_preset=base, ocr_lang="en", ocr_backend=lambda image: "AB"
    )
    assert set(comparisons) == {"median", "bilateral", "nlm"}  # Default comparison candidates.
    assert set(applied) == set(comparisons)  # Each candidate passed through enhancement.
    for method, result in comparisons.items():
        assert asdict(applied[method]) == {**base_fields, "denoise": method}
        assert result["preset"] == "custom" and result["condition"] == "amd"
        assert result["ocr_engine"] == "paddleocr:en"
    assert asdict(base) == base_fields  # The shared frozen base was preserved.


def test_compare_denoisers_reuses_each_rows_baselines(tmp_path, monkeypatch):
    """Decode and score each baseline once while preserving serialized results per variant."""
    first = tmp_path / "first.png"  # Small-card observation with a defined CER.
    second = tmp_path / "second.png"  # Distinct pixels and a missing reference.
    _card(first, level=30)
    _card(second, level=50)
    rows = evaluator.load_manifest(
        _manifest(tmp_path, [
            dict(_entry(first), target_in_crop="yes"),  # An annotated pair with defined arm scores.
            dict(_entry(second, band="medium", reference=""), session="second-session", target_in_crop="0"),
        ], fields=(*FIELDS, "target_in_crop")),
        split="dev",
    )
    methods = ("median", "bilateral", "nlm")  # Preserve requested variant order.
    increments = dict(zip(methods, (10, 20, 30)))  # Distinct uint8 markers for enhanced arms.

    def simulate_marker(image, condition, version):
        """Mark simulation without overflowing the fixture's uint8 channels."""
        return image + 1  # Distinguish even unchanged images from original input to OCR.

    def enhance_marker(image, preset):
        """Mark the first pixel so each denoiser receives a distinct OCR response."""
        marked = image.copy()  # Preserve the original for the remaining variants.
        marked[0, 0, 0] += increments[preset.denoise]  # Adjust a dark fixture pixel only.
        return marked

    def recognize(image):
        """Map each arm's first-pixel marker to a stable two-character transcript."""
        return {30: "AB", 31: "XX", 41: "AX", 51: "AB", 61: "XX"}.get(int(image[0, 0, 0]), "AB")

    decode = Mock(wraps=evaluator._decode_image)  # Observe actual PNG decoding.
    simulate = Mock(side_effect=simulate_marker)  # Inspect which inputs enter simulation.
    backend = Mock(side_effect=recognize)  # Keep the real OCR adapter and CER computation.
    monkeypatch.setattr(evaluator, "_decode_image", decode)
    monkeypatch.setattr(evaluator, "simulate", simulate)
    monkeypatch.setattr(evaluator, "enhance", enhance_marker)
    options = {"condition": "cataract", "ocr_backend": backend}  # Hold paired settings fixed.

    actual = evaluator.compare_denoisers(rows, base_preset="cataract", denoisers=methods, **options)
    assert backend.call_count == (2 + len(methods)) * len(rows)  # Two baseline arms and K enhanced arms.
    assert decode.call_count == len(rows)  # Each original is decoded once across variants.
    assert simulate.call_count == (1 + len(methods)) * len(rows)  # Share only the baseline simulation.
    # Build the reference output through independent standalone evaluations with stable fake OCR.
    expected = {
        method: evaluator.evaluate_preset(
            rows, preset=replace(get_preset("cataract"), denoise=method), **options
        )
        for method in methods
    }
    for result in actual.values():
        # Exercise the audit fields in both serialized parity paths with non-default labels.
        assert [item["target_in_crop"] for item in result["per_item"]] == [True, False]
        assert list(result["session_summary"]["sessions"]) == ["second-session", "synthetic-dev"]
    assert json.dumps(actual) == json.dumps(expected)  # Preserve values, nulls, schemas, and key order.


@pytest.mark.parametrize("denoisers", [(), ("invalid-filter",)])
def test_compare_denoisers_rejects_empty_and_invalid_choices(denoisers):
    """Invalid comparison options fail even when there are no photos to score."""
    with pytest.raises(ValueError):
        evaluator.compare_denoisers([], condition="amd", base_preset="amd", denoisers=denoisers)


@pytest.mark.parametrize("split,extra", [("dev", []), ("test", ["--no-verify-hashes"])])
def test_main_rejects_unverified_or_development_e2(tmp_path, split, extra):
    """The E2 gate invokes argparse before even opening the missing manifest."""
    args = _cli_args(tmp_path / "missing.csv", split=split) + ["--tier", "E2", *extra]
    with pytest.raises(SystemExit) as error:
        evaluator.main(args, ocr_backend=lambda image: "AB", results_dir=tmp_path)
    assert error.value.code != 0  # Parser rejection is a nonzero exit.
    assert list(tmp_path.iterdir()) == []  # No output files appear on this path.


@pytest.mark.parametrize(
    "args_builder",
    [
        lambda m: _cli_args(m, split="test", condition="amd"),
        lambda m: _cli_args(m, split="test", condition="amd") + ["--tier", "E2"],
        lambda m: _cli_args(m, split="test", condition="amd") + ["--tier", "E2", "--write-record", "--zoom", "1.5"],
        lambda m: _cli_args(m, split="test", condition="amd") + ["--tier", "E2", "--write-record", "--denoisers", "median,nlm"],
        lambda m: _cli_args(m, split="dev", condition="amd") + ["--supersedes", "20261205T000000Z_C_mode2-ocr-amd"],
    ],
)
def test_main_enforces_e2_and_sealed_test_gates_before_manifest(tmp_path, monkeypatch, args_builder):
    """Sealed test split, unregistered E2 presets, and un-persisted E2 fail before manifest I/O."""
    read_manifest = Mock(side_effect=AssertionError("unexpected manifest read"))
    monkeypatch.setattr(evaluator, "load_manifest", read_manifest)
    with pytest.raises(SystemExit) as error:
        evaluator.main(args_builder(tmp_path / "missing.csv"), results_dir=tmp_path)
    assert error.value.code != 0
    read_manifest.assert_not_called()


@pytest.mark.parametrize("suffix,extra", [(".png", []), (".bmp", ["--denoisers", "median,nlm"])])
def test_main_prints_ascii_json_without_writes(tmp_path, capsys, suffix, extra):
    """Unicode paths decode losslessly and stdout contains JSON metrics without a saved record."""
    # Place the manifest and neutral ASCII photo inside a Unicode folder to verify Unicode I/O.
    work_dir = tmp_path / "unicode_\u6e2c\u8a66"
    work_dir.mkdir()
    photo = work_dir / ("card" + suffix)
    original = _card(photo)  # Reference pixels expected in the shared original arm.
    manifest = _manifest(work_dir, [_entry(photo, reference="private-reference")])
    seen = []

    def fake_ocr(image):
        """Capture what the decoder and arm transforms passed to OCR."""
        seen.append(image)
        return "private-hypothesis"  # Sentinel to check that transcripts are omitted.

    # Compare file snapshots including existing fixture bytes to detect unexpected writes.
    before = {path: path.read_bytes() for path in work_dir.iterdir()}
    args = _cli_args(manifest, condition="amd") + extra
    assert evaluator.main(args, ocr_backend=fake_ocr, results_dir=tmp_path / "results") == 0
    raw = capsys.readouterr().out  # JSON must be ASCII-safe even with the Unicode path.
    assert raw.isascii()
    output = json.loads(raw)
    assert output["record_id"] is None  # Persistence requires explicit opt-in.
    assert '"ground_truth"' not in raw  # No serialized reference field in either CLI mode.
    assert "private-reference" not in raw and "private-hypothesis" not in raw
    assert len(seen) == (4 if extra else 3)  # Two baselines plus one call per requested variant.
    assert any(np.array_equal(frame, original) for frame in seen)  # An original arm decodes losslessly.
    assert set(work_dir.iterdir()) == set(before)  # No new files or directories.
    assert all(path.read_bytes() == content for path, content in before.items())  # No overwrites.


def test_main_opt_in_record_is_immutable_and_supersedes_gated(tmp_path, capsys, monkeypatch):
    """Persisted E2 records log provenance, block un-superseded repeats, and support --supersedes."""
    rows = []  # Three held-out photos belong to two distinct sessions.
    for index, session in enumerate(("session-one", "session-two", "session-one")):
        photo = tmp_path / f"card_{index}.png"  # Give each row a distinct synthetic fixture.
        _card(photo, level=30 + index)  # Distinct input bytes and digest for every held-out row.
        rows.append(_entry(photo, split="test", reference="private-reference", session=session))
    manifest = _manifest(tmp_path, rows)
    result_dir = tmp_path / "results"  # Write only to a descendant of tmp_path.
    real_make_id = evaluator.make_record_id  # Public ID helper remains in use.

    def frozen_id(part, slug):
        """Use a fixed UTC second for the initial persisted record."""
        return real_make_id(part, slug, utc_now=datetime(2026, 12, 5, tzinfo=timezone.utc))

    def next_id(part, slug):
        """Advance UTC timestamp by 1 minute for explicit supersession."""
        return real_make_id(part, slug, utc_now=datetime(2026, 12, 5, 0, 1, tzinfo=timezone.utc))

    def fake_ocr(image):
        """Return a sentinel transcript so the record can be checked for leakage."""
        return "private-hypothesis"

    monkeypatch.setattr(evaluator, "make_record_id", frozen_id)
    monkeypatch.setattr(evaluator, "_git_revision", lambda: "a" * 40)
    monkeypatch.setattr(evaluator, "_manifest_git_blob", lambda _p: "b" * 40)
    args = _cli_args(manifest, split="test") + ["--tier", "E2", "--write-record"]
    assert evaluator.main(args, ocr_backend=fake_ocr, results_dir=result_dir) == 0
    output = json.loads(capsys.readouterr().out)  # Reported record location and ID.
    record_path = Path(output["record_path"])
    assert record_path == result_dir / f"{output['record_id']}.json"
    content = record_path.read_bytes()  # Preserve exact bytes across failed repeat runs.
    record = json.loads(content)
    assert record["id"] == output["record_id"]
    assert record["part"] == "C" and record["tier"] == "E2"
    assert record["dataset"]["manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert record["dataset"]["manifest_git_blob"] == "b" * 40
    assert record["dataset"]["split"] == "test" and record["dataset"]["n"] == 3
    assert record["dataset"]["session_count"] == 2  # Distinct sessions, independent of photo count.
    assert record["config"]["preset"] == "cataract"  # Default preset follows the condition.
    assert record["config"]["ocr_engine"] == "paddleocr:chinese_cht"
    assert record["config"]["cer_normalization"] == "nfkc_no_whitespace"
    assert record["config"]["working_max_side"] == 1280
    assert record["runs"] == 1
    for field in ("git_commit", "machine", "environment", "limitations", "command"):
        assert isinstance(record[field], str) and record[field].strip()  # Required evidence metadata.
    assert b'"ground_truth"' not in content  # The persisted report also omits the reference field.
    assert b"private-reference" not in content and b"private-hypothesis" not in content
    # Duplicate E2 without --supersedes must fail even at a new timestamp.
    monkeypatch.setattr(evaluator, "make_record_id", next_id)
    with pytest.raises(FileExistsError):
        evaluator.main(args, ocr_backend=fake_ocr, results_dir=result_dir)
    assert list(result_dir.iterdir()) == [record_path]  # One opted-in record survives.
    assert record_path.read_bytes() == content
    # Explicit --supersedes links the prior E2 record cleanly at a new timestamp.
    assert evaluator.main(args + ["--supersedes", output["record_id"]], ocr_backend=fake_ocr, results_dir=result_dir) == 0
    out2 = json.loads(capsys.readouterr().out)
    rec2 = json.loads(Path(out2["record_path"]).read_bytes())
    assert rec2["supersedes"] == output["record_id"]


# Each option changes a different field from the AMD base, including explicit zero sharpening.
@pytest.mark.parametrize(
    "flag,value,field,expected",
    [
        ("--zoom", "1.75", "zoom", 1.75),
        ("--clahe-clip", "4", "clahe_clip", 4.0),
        ("--sharpen", "0", "sharpen_amount", 0.0),
        ("--display", "plain", "display", "plain"),
        ("--denoise", "none", "denoise", "none"),
        ("--blue-gain", "1.75", "blue_gain", 1.75),
    ],
)
def test_cli_overrides_one_preset_factor(tmp_path, monkeypatch, capsys, flag, value, field, expected):
    """Apply one override to the explicit preset while keeping the simulation condition."""
    photo = tmp_path / "card.png"  # Use a single synthetic row and inject OCR.
    _card(photo)
    manifest = _manifest(tmp_path, [_entry(photo)])  # Resolve the card relative to the split CSV.
    base_settings = asdict(get_preset("amd"))  # Snapshot the named preset before the call.
    enhanced = Mock(wraps=evaluator.enhance)  # Inspect the preset used by the real enhancement.
    monkeypatch.setattr(evaluator, "enhance", enhanced)
    args = _cli_args(manifest, condition="cataract") + ["--preset", "amd", flag, value]
    assert evaluator.main(args, ocr_backend=lambda image: "AB") == 0
    enhanced.assert_called_once()  # One enhanced arm for the single photo.
    effective = enhanced.call_args.args[1]  # Preset supplied to the enhancement arm.
    assert asdict(effective) == {**base_settings, "name": "custom", field: expected}
    metrics = json.loads(capsys.readouterr().out)["metrics"]  # Serialized evaluation identity.
    assert (metrics["preset"], metrics["condition"]) == ("custom", "cataract")
    assert asdict(get_preset("amd")) == base_settings  # Shared defaults retain their original fields.


def test_cli_comparison_keeps_non_denoise_override(tmp_path, monkeypatch, capsys):
    """Compare the requested denoisers at one common overridden zoom."""
    photo = tmp_path / "card.png"  # One synthetic photo for both comparison variants.
    _card(photo)
    manifest = _manifest(tmp_path, [_entry(photo)])
    enhanced = Mock(wraps=evaluator.enhance)  # Observe the full effective settings per variant.
    monkeypatch.setattr(evaluator, "enhance", enhanced)
    args = _cli_args(manifest) + ["--zoom", "1", "--denoisers", "none,median"]
    assert evaluator.main(args, ocr_backend=lambda image: "AB") == 0
    methods = ("none", "median")  # Keep all other fields from the implicit cataract preset.
    base = get_preset("cataract")
    assert [call.args[1] for call in enhanced.call_args_list] == [
        replace(base, name="custom", zoom=1.0, denoise=method) for method in methods
    ]
    assert set(json.loads(capsys.readouterr().out)["metrics"]) == set(methods)


# Use syntactically valid arguments with invalid values, plus mutually exclusive denoise controls.
@pytest.mark.parametrize(
    "extra",
    [
        ("--zoom", "0.5"), ("--clahe-clip", "0"), ("--sharpen", "-1"),
        ("--display", "unknown"), ("--denoise", "unknown"), ("--blue-gain", "nan"),
        ("--denoise", "median", "--denoisers", "median,nlm"),
    ],
)
def test_cli_invalid_override_rejected_before_manifest(tmp_path, monkeypatch, extra):
    """Return a parser error before opening or hashing a manifest for a record."""
    read_manifest = Mock(side_effect=AssertionError("unexpected manifest read"))
    hash_manifest = Mock(side_effect=AssertionError("unexpected manifest hash"))
    monkeypatch.setattr(evaluator, "load_manifest", read_manifest)
    monkeypatch.setattr(evaluator, "file_sha256", hash_manifest)
    args = _cli_args(tmp_path / "missing.csv") + ["--write-record", *extra]
    with pytest.raises(SystemExit) as error:
        evaluator.main(args, results_dir=tmp_path)
    assert error.value.code != 0  # Match the parser failure without relying on error wording.
    read_manifest.assert_not_called()
    hash_manifest.assert_not_called()


def test_cli_reports_preset_resolution_key_error_before_manifest(tmp_path, monkeypatch):
    """Convert a failed preset lookup into a parser exit before manifest I/O."""
    resolve = Mock(side_effect=KeyError("missing preset"))  # Simulate a lookup failure after parsing.
    read_manifest = Mock(side_effect=AssertionError("unexpected manifest read"))
    monkeypatch.setattr(evaluator, "build_preset_from_args", resolve)
    monkeypatch.setattr(evaluator, "load_manifest", read_manifest)
    with pytest.raises(SystemExit) as error:
        evaluator.main(_cli_args(tmp_path / "missing.csv"))
    assert error.value.code != 0
    resolve.assert_called_once()
    read_manifest.assert_not_called()


def test_main_write_record_failure_emits_metrics_to_stderr(tmp_path, capsys, monkeypatch):
    """If write_record fails after OCR completes, stderr still preserves computed metrics."""
    photo = tmp_path / "card.png"
    _card(photo)
    manifest = _manifest(tmp_path, [_entry(photo)])
    monkeypatch.setattr(evaluator, "write_record", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        evaluator.main(_cli_args(manifest) + ["--write-record"], ocr_backend=lambda _img: "AB")
    captured = capsys.readouterr()
    assert captured.out == ""
    err_payload = json.loads(captured.err)
    assert err_payload["record_id"] is None
    assert "disk full" in err_payload["record_error"]
    assert err_payload["metrics"]["n"] == 1


def test_main_e2_real_git_repo_clean_vs_dirty_provenance(tmp_path, capsys, monkeypatch):
    """E2 requires a clean committed tree and committed manifest in a real git checkout (A-003)."""
    repo = tmp_path / "repo"
    manifests_dir = repo / "data" / "manifests"
    images_dir = repo / "data" / "raw" / "s01"
    manifests_dir.mkdir(parents=True)
    images_dir.mkdir(parents=True)
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True, capture_output=True)
    (repo / ".gitignore").write_text("data/raw/\nwork/\n", encoding="utf-8")

    photo = images_dir / "card.png"
    _card(photo)
    img_sha = hashlib.sha256(photo.read_bytes()).hexdigest()
    manifest = manifests_dir / "split.csv"
    with manifest.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerow({
            "file": "data/raw/s01/card.png",
            "session": "s01",
            "split": "test",
            "sha256": img_sha,
            "consent": "mockup",
            "size_band": "small",
            "ground_truth": "AB",
        })
    subprocess.run(["git", "add", ".gitignore", "data/manifests/split.csv"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    monkeypatch.setattr(evaluator, "REPO_ROOT", repo)
    results_dir = repo / "work" / "results"
    args = _cli_args(manifest, split="test", condition="amd") + ["--tier", "E2", "--write-record"]
    assert evaluator.main(args, ocr_backend=lambda _img: "AB", results_dir=results_dir) == 0
    rec_path = Path(json.loads(capsys.readouterr().out)["record_path"])
    saved = json.loads(rec_path.read_text(encoding="utf-8"))
    assert saved["dataset"]["manifest"] == "data/manifests/split.csv"
    assert isinstance(saved["dataset"]["manifest_git_blob"], str) and len(saved["dataset"]["manifest_git_blob"]) == 40
    assert "+" not in saved["git_commit"]

    # Dirtying a tracked file causes E2 to refuse cleanly before touching manifest/OCR.
    (repo / "notes.txt").write_text("untracked", encoding="utf-8")
    with pytest.raises(SystemExit) as dirty_err:
        evaluator.main(args, ocr_backend=lambda _img: "AB", results_dir=results_dir)
    assert dirty_err.value.code != 0


def test_main_cer_normalization_and_working_max_side(tmp_path, capsys, monkeypatch):
    """CLI respects --cer-normalization and downscales oversized photos to working_max_side (A-009, A-010)."""
    large_photo = tmp_path / "large.png"
    large = np.full((1920, 2560, 3), 40, dtype=np.uint8)
    large[400:1500, 600:1900] = 220
    ok, enc = cv2.imencode(".png", large)
    assert ok
    large_photo.write_bytes(enc.tobytes())
    manifest = _manifest(tmp_path, [_entry(large_photo, reference="A\uff11 B")])
    seen_shapes = []

    def observe_ocr(image):
        seen_shapes.append(image.shape)
        return "A1B"

    # Default nfkc_no_whitespace normalizes full-width digits and strips whitespace -> CER 0.0.
    assert evaluator.main(_cli_args(manifest, condition="amd"), ocr_backend=observe_ocr) == 0
    out_norm = json.loads(capsys.readouterr().out)
    assert out_norm["metrics"]["cer_original"] == 0.0
    assert out_norm["metrics"]["cer_normalization"] == "nfkc_no_whitespace"
    assert out_norm["metrics"]["working_max_side"] == 1280
    assert seen_shapes and all(max(shape[:2]) == 1280 for shape in seen_shapes)

    # Raw normalization keeps full-width digit + space distinct -> non-zero CER.
    assert evaluator.main(
        _cli_args(manifest, condition="amd") + ["--cer-normalization", "raw"],
        ocr_backend=observe_ocr,
    ) == 0
    out_raw = json.loads(capsys.readouterr().out)
    assert out_raw["metrics"]["cer_original"] > 0.0
    assert out_raw["metrics"]["cer_normalization"] == "raw"


def test_evaluate_preset_derives_target_in_crop_from_target_box_by_zoom(tmp_path):
    """A target box inside 2x crop but outside 3x crop evaluates True at 2x and False at 3x (A-011)."""
    photo = tmp_path / "framed.png"
    frame = np.full((120, 120, 3), 30, dtype=np.uint8)
    ok, enc = cv2.imencode(".png", frame)
    assert ok
    photo.write_bytes(enc.tobytes())
    # 120x120 -> 2x crop [30, 90) vs 3x crop [40, 80); box (32, 32, 48, 48) fits 2x only.
    manifest = _manifest(
        tmp_path,
        [dict(_entry(photo), target_box="32,32,48,48")],
        fields=(*FIELDS, "target_box"),
    )
    rows = evaluator.load_manifest(manifest, split="dev")
    res_2x = evaluator.evaluate_preset(rows, condition="cataract", preset="cataract", ocr_backend=lambda _img: "AB")
    res_3x = evaluator.evaluate_preset(rows, condition="amd", preset="amd", ocr_backend=lambda _img: "AB")
    assert res_2x["per_item"][0]["target_in_crop"] is True
    assert res_3x["per_item"][0]["target_in_crop"] is False


def test_evaluate_sweep_deduplicates_identical_ocr_inputs_and_matches_standalone(tmp_path, monkeypatch):
    """evaluate_sweep matches standalone evaluate_preset JSON while deduplicating per-photo pixel hashes (A-004)."""
    assert "evaluate_sweep" in evaluator.__all__
    p1 = tmp_path / "p1.png"
    p2 = tmp_path / "p2.png"
    _card(p1, level=30)
    _card(p2, level=40)
    manifest = _manifest(tmp_path, [
        _entry(p1, session="s01", band="small", reference="AB"),
        _entry(p2, session="s02", band="medium", reference="AB"),
    ])
    rows = evaluator.load_manifest(manifest, split="dev")

    amd = get_preset("amd")
    cat = get_preset("cataract")
    # Three variants sharing original across conditions and identical enhanced_sim between amd_base & amd_dup.
    variants = {
        "amd_base": ("amd", amd),
        "amd_dup": ("amd", replace(amd, name="dup")),
        "cat_base": ("cataract", cat),
    }

    def deterministic_sim(image, condition, version):
        """Distinguish amd vs cataract simulation inputs cleanly without external state."""
        delta = 1 if condition == "amd" else 2
        return np.clip(image.astype(np.int16) + delta, 0, 255).astype(np.uint8)

    def deterministic_enhance(image, preset):
        """Differentiate amd vs cataract presets only by functional parameters (ignoring Preset.name)."""
        out = image.copy()
        out[0, 0, 0] = np.uint8(5 if preset.display == "binary_dark" else 9)
        return out

    def recognize(image):
        """Return deterministic mock text keyed by image corners."""
        return f"T{int(image[0, 0, 0])}_{int(image[0, 1, 0])}"

    monkeypatch.setattr(evaluator, "simulate", deterministic_sim)
    monkeypatch.setattr(evaluator, "enhance", deterministic_enhance)
    backend = Mock(side_effect=recognize)
    timing_out: dict[str, object] = {}

    actual = evaluator.evaluate_sweep(rows, variants=variants, ocr_backend=backend, timing_out=timing_out)
    # Per photo: 1 original + 2 original_sim (amd, cat) + 2 unique enhanced_sim (amd, cat) = 5 unique calls (not 9).
    assert backend.call_count == 5 * len(rows)
    assert timing_out["ocr_calls"] == 5 * len(rows)
    assert timing_out["ocr_cache_hits"] == 4 * len(rows)

    expected = {
        label: evaluator.evaluate_preset(rows, condition=cond, preset=preset, ocr_backend=recognize)
        for label, (cond, preset) in variants.items()
    }
    assert json.dumps(actual) == json.dumps(expected)


def test_sweep_json_cli_dev_execution_and_e2_test_guards(tmp_path, capsys, monkeypatch):
    """CLI --sweep-json works on dev with zero-PII timing and refuses E2, test split, or overrides."""
    card = tmp_path / "c1.png"
    _card(card, level=30)
    manifest = _manifest(tmp_path, [_entry(card, session="s01", reference="AB")])
    sweep_file = tmp_path / "sweep.json"
    sweep_specs = [
        {"label": "amd_default", "condition": "amd", "preset": "amd"},
        {"label": "amd_z2", "condition": "amd", "preset": "amd", "zoom": 2.0},
        {"label": "cat_plain", "condition": "cataract", "preset": "cataract", "display": "plain"},
    ]
    sweep_file.write_text(json.dumps(sweep_specs), encoding="utf-8")

    # Dev run succeeds and prints ASCII JSON containing zero-PII timing telemetry.
    assert evaluator.main(
        ["--manifest", str(manifest), "--split", "dev", "--sweep-json", str(sweep_file)],
        ocr_backend=lambda _img: "AB",
    ) == 0
    raw_out = capsys.readouterr().out
    assert raw_out.isascii()
    parsed = json.loads(raw_out)
    assert set(parsed["metrics"]) == {"amd_default", "amd_z2", "cat_plain"}
    timing = parsed["timing"]
    assert set(timing) == {"manifest_load_ms", "eval_ms", "total_ms", "ocr_calls", "ocr_cache_hits"}
    assert timing["ocr_calls"] + timing["ocr_cache_hits"] == 9  # 3 variants * 3 arms on 1 photo.

    # Guard checks: E2, test split, --denoisers, scalar override, and missing --condition without --sweep-json.
    bad_invocations = [
        ["--manifest", str(manifest), "--split", "test", "--sweep-json", str(sweep_file), "--tier", "E2", "--write-record"],
        ["--manifest", str(manifest), "--split", "test", "--sweep-json", str(sweep_file)],
        ["--manifest", str(manifest), "--split", "dev", "--condition", "amd", "--denoisers", "median", "--sweep-json", str(sweep_file)],
        ["--manifest", str(manifest), "--split", "dev", "--zoom", "2.0", "--sweep-json", str(sweep_file)],
        ["--manifest", str(manifest), "--split", "dev"],
    ]
    read_mock = Mock(side_effect=AssertionError("should fail CLI guard before reading manifest"))
    monkeypatch.setattr(evaluator, "load_manifest", read_mock)
    for bad_args in bad_invocations:
        with pytest.raises(SystemExit) as caught:
            evaluator.main(bad_args, ocr_backend=lambda _img: "AB", results_dir=tmp_path)
        assert caught.value.code != 0
    read_mock.assert_not_called()

    # Malformed sweep JSON specs (empty list, duplicate label, unknown field) also fail before manifest read.
    for bad_payload in ([], [{"label": "a", "condition": "amd"}, {"label": "a", "condition": "amd"}], [{"label": "a", "condition": "amd", "unknown_k": 1}]):
        bad_sweep = tmp_path / "bad_sweep.json"
        bad_sweep.write_text(json.dumps(bad_payload), encoding="utf-8")
        with pytest.raises(SystemExit) as caught:
            evaluator.main(
                ["--manifest", str(manifest), "--split", "dev", "--sweep-json", str(bad_sweep)],
                ocr_backend=lambda _img: "AB",
            )
        assert caught.value.code != 0
    read_mock.assert_not_called()

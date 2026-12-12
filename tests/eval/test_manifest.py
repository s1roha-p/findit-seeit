"""Check session isolation, manifest validation, and explicit CSV writes."""

import csv  # Independently inspect headers and construct malformed CSV cases.
import hashlib  # Hash the synthetic file bytes independently of the validator.
import json  # Decode the documented CLI responses.
import random  # Recreate the frozen seeded session ordering.

import pytest  # Supply temporary directories and parameter cases.

from eval import manifest  # Frozen public manifest interface.

# Freeze the protocol header independently of the implementation.
COLUMNS = ("file", "session", "split", "sha256", "consent", "size_band", "ground_truth")


@pytest.fixture
def manifest_rows(tmp_path):
    """Create four synthetic PPM images and rows with repeated dev sessions."""
    rows = []  # Keep CSV row order distinct from the sorted summary order.
    entries = (
        ("z-dev", "dev", "small"),
        ("held-out", "test", "medium"),
        ("a-dev", "dev", "small"),
        ("z-dev", "dev", "large"),
    )
    for index, (session, split, band) in enumerate(entries):
        name = f"card-{index}.ppm"  # Portable filename relative to the CSV.
        payload = b"P6\n8 8\n255\n" + bytes((index, 80, 180)) * 64  # RGB uint8, 8 x 8.
        (tmp_path / name).write_bytes(payload)
        rows.append({
            "file": name,  # Resolved relative to the CSV or an explicit image base.
            "session": session,  # Multiple files may belong to the same capture session.
            "split": split,  # Keep every file from one session on the same side.
            "sha256": hashlib.sha256(payload).hexdigest(),  # Digest of exact image bytes.
            "consent": "mockup",  # Coded consent taxonomy (self, resident-spoken, mockup).
            "size_band": band,  # Expected text-size aggregation bucket.
            "ground_truth": "\u6e2c\u8a66\nSample, card",  # UTF-8 quoting round trip.
        })
    return rows


def _write_csv(path, rows, columns=COLUMNS):
    """Write even invalid rows to exercise the reader independently of the writer."""
    # Use a real CSV writer so the negative cases differ only in their intended fields.
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def test_assign_session_splits_is_deterministic_and_order_independent():
    """Deduplicate and sort before the shuffle, then apply the rounded dev ratio."""
    sessions = ["session-c", "session-a", "session-e", "session-b", "session-d", "session-a"]
    expected_order = ["session-a", "session-b", "session-c", "session-d", "session-e"]
    random.Random(17).shuffle(expected_order)  # Reference ordering fixed by the public contract.
    expected = {name: "dev" if index < 4 else "test" for index, name in enumerate(expected_order)}
    # Five unique sessions at a 0.75 ratio round to four dev sessions.
    assert manifest.assign_session_splits(sessions, dev_ratio=0.75, seed=17) == expected
    assert manifest.assign_session_splits(sessions[::-1], dev_ratio=0.75, seed=17) == expected


@pytest.mark.parametrize("ratio", [0.01, 0.99])  # Clamp both ends of the rounded split.
def test_assign_session_splits_keeps_both_sides_when_possible(ratio):
    """A sole session goes to dev, and two sessions always populate both splits."""
    assert manifest.assign_session_splits(["only", "only"], dev_ratio=ratio) == {"only": "dev"}
    splits = manifest.assign_session_splits(["one", "two"], dev_ratio=ratio)
    assert set(splits) == {"one", "two"}
    assert set(splits.values()) == {"dev", "test"}


# Exercise invalid sequences, invalid member IDs, and invalid ratio/seed values.
@pytest.mark.parametrize(
    "sessions,options",
    [
        ("one", {}), (b"one", {}), ([], {}), ([1], {}), ([" \t"], {}),
        (["one"], {"dev_ratio": True}), (["one"], {"dev_ratio": "0.5"}),
        (["one"], {"dev_ratio": float("nan")}), (["one"], {"dev_ratio": float("inf")}),
        (["one"], {"dev_ratio": 0}), (["one"], {"dev_ratio": 1}),
        (["one"], {"seed": False}), (["one"], {"seed": 1.5}),
    ],
)
def test_assign_session_splits_rejects_invalid_inputs(sessions, options):
    """Invalid sessions or shuffle options are rejected before assignment."""
    with pytest.raises(ValueError):
        manifest.assign_session_splits(sessions, **options)


def test_write_manifest_round_trip_and_write_once_immutability(tmp_path, manifest_rows):
    """Keep required headers first, sort extras, preserve UTF-8 values, and enforce write-once (A-016)."""
    destination = tmp_path / "nested" / "manifest.csv"  # Parent initially absent.
    rows = [{**row, "z_extra": "extra-z", "a_extra": "extra-a"} for row in manifest_rows]
    assert manifest.write_manifest(rows, str(destination)) == destination
    before = destination.read_bytes()  # Remember exact bytes before a conflicting write.
    with destination.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == [*COLUMNS, "a_extra", "z_extra"]
        assert list(reader) == rows
    with pytest.raises(FileExistsError):
        manifest.write_manifest(rows[:1], destination)
    assert destination.read_bytes() == before
    # Resolve image paths against the explicit base after moving the CSV one level deeper.
    assert manifest.validate_manifest(destination, base_dir=str(tmp_path))["total_rows"] == 4


def test_validate_manifest_returns_protocol_summary(tmp_path, manifest_rows):
    """Count files by split and size band and return sorted unique sessions."""
    path = tmp_path / "manifest.csv"
    _write_csv(path, manifest_rows)
    assert manifest.validate_manifest(str(path)) == {
        "manifest": str(path),
        "total_rows": 4,
        "splits": {"dev": 3, "test": 1},
        "sessions": {"dev": ["a-dev", "z-dev"], "test": ["held-out"]},
        "by_size_band": {"small": 2, "medium": 1, "large": 1},
        "verified_hashes": True,
    }


def test_validate_manifest_enforces_consent_and_hash_by_default(tmp_path, manifest_rows):
    """Check consent and SHA-256 independently, including explicit opt-outs."""
    path = tmp_path / "manifest.csv"
    row = manifest_rows[0]  # Only one valid image is needed for isolated failures.
    _write_csv(path, [{**row, "consent": " \t"}])
    with pytest.raises(ValueError):
        manifest.validate_manifest(path)
    manifest.validate_manifest(path, require_consent=False)
    # Change exact bytes while retaining a valid synthetic image at the listed path.
    image_path = tmp_path / row["file"]
    image_path.write_bytes(b"P6\n8 8\n255\n" + bytes((90, 80, 70)) * 64)
    _write_csv(path, [row])
    with pytest.raises(ValueError):
        manifest.validate_manifest(path)
    assert manifest.validate_manifest(path, verify_hashes=False)["verified_hashes"] is False


def test_rejects_cross_split_session_and_names_it(tmp_path, manifest_rows):
    """A session spanning dev and test fails both the reader and writer."""
    leaking_session = manifest_rows[0]["session"]
    rows = [manifest_rows[0], {**manifest_rows[1], "session": leaking_session}]
    path = tmp_path / "leak.csv"
    _write_csv(path, rows)  # Bypass the writer to isolate the reader guard.
    with pytest.raises(ValueError, match=leaking_session):
        manifest.validate_manifest(path)
    output = tmp_path / "absent" / "leak.csv"
    with pytest.raises(ValueError):
        manifest.write_manifest(rows, output)
    assert not output.parent.exists()  # Validate the complete set before creating directories.


# Each override violates a row rule while leaving other fixture values valid.
@pytest.mark.parametrize(
    "field,value",
    [("file", " "), ("session", "\t"), ("split", "training"), ("size_band", "tiny"), ("sha256", "A" * 64)],
)
def test_reader_and_writer_reject_invalid_rows(tmp_path, manifest_rows, field, value):
    """Reject malformed required row data without creating an output directory."""
    rows = [{**manifest_rows[0], field: value}]
    source = tmp_path / "invalid.csv"
    _write_csv(source, rows)
    with pytest.raises(ValueError):
        manifest.validate_manifest(source)
    output = tmp_path / "absent" / "manifest.csv"
    with pytest.raises(ValueError):
        manifest.write_manifest(rows, output)
    assert not output.parent.exists()


def test_missing_files_and_malformed_csv(tmp_path, manifest_rows):
    """Reject absent paths, missing headers, and truncated CSV rows."""
    path = tmp_path / "manifest.csv"
    with pytest.raises(FileNotFoundError):
        manifest.validate_manifest(path)
    row = {**manifest_rows[0], "file": "missing.ppm"}
    manifest.write_manifest([row], path)  # The writer checks metadata without opening images.
    with pytest.raises(FileNotFoundError):
        manifest.validate_manifest(path, verify_hashes=False)
    _write_csv(path, manifest_rows[:1], columns=COLUMNS[:-1])  # Drop the ground-truth header.
    with pytest.raises(ValueError):
        manifest.validate_manifest(path)
    # Include all headers but omit every field after the filename in the only row.
    path.write_text(",".join(COLUMNS) + "\ncard-0.ppm\n", encoding="utf-8")
    with pytest.raises(ValueError):
        manifest.validate_manifest(path)


def test_duplicate_file_is_rejected(tmp_path, manifest_rows):
    """Reject repeated file paths even when both rows are otherwise valid."""
    repeated = manifest_rows[:1] * 2
    path = tmp_path / "duplicate.csv"
    _write_csv(path, repeated)
    with pytest.raises(ValueError):
        manifest.validate_manifest(path)
    with pytest.raises(ValueError):
        manifest.write_manifest(repeated, tmp_path / "output.csv")


@pytest.mark.parametrize("invalid", ["missing", "non-string", "empty-consent"])
def test_writer_checks_every_row_before_writing(tmp_path, manifest_rows, invalid):
    """Reject a bad second row before creating a destination or writing bytes."""
    row = manifest_rows[1].copy()  # Preserve the valid first row for a partial-write regression.
    if invalid == "missing":
        del row["ground_truth"]
    elif invalid == "non-string":
        row["ground_truth"] = None
    else:
        row["consent"] = "  "
    output = tmp_path / "absent" / "output.csv"
    with pytest.raises(ValueError):
        manifest.write_manifest([manifest_rows[0], row], output)
    assert not output.parent.exists()


def test_validate_cli_accepts_explicit_base_and_opt_outs(tmp_path, capsys, manifest_rows):
    """Check CLI forwarding and parsable ASCII output using a Unicode CSV path."""
    directory = tmp_path / "\u6e2c\u8a66"  # Put the CSV apart from its synthetic images.
    directory.mkdir()
    path = directory / "manifest.csv"
    _write_csv(path, [{**manifest_rows[0], "consent": "", "sha256": "0" * 64}])
    arguments = ["validate", "--manifest", str(path), "--base-dir", str(tmp_path)]
    with pytest.raises(SystemExit) as caught:
        manifest.main(arguments)  # The underlying validation error becomes a CLI failure.
    assert caught.value.code != 0
    assert manifest.main([*arguments, "--no-verify-hashes", "--allow-missing-consent"]) == 0
    stdout = capsys.readouterr().out
    assert stdout.isascii()
    summary = json.loads(stdout)
    assert summary["manifest"] == str(path)
    assert summary["total_rows"] == 1 and summary["verified_hashes"] is False


def test_split_sessions_cli_prints_mapping(capsys):
    """Return JSON for requested sessions and reject an invalid split ratio."""
    arguments = ["split-sessions", "--sessions", "one,two,three,one", "--dev-ratio", "0.25", "--seed", "7"]
    assert manifest.main(arguments) == 0
    stdout = capsys.readouterr().out
    assert stdout.isascii()
    assert json.loads(stdout) == {
        "splits": manifest.assign_session_splits(["one", "two", "three", "one"], dev_ratio=0.25, seed=7),
    }
    with pytest.raises(SystemExit) as caught:
        manifest.main(["split-sessions", "--sessions", "one,two", "--dev-ratio", "0"])
    assert caught.value.code != 0


def test_validate_manifest_rejects_bad_consent_bad_session_surplus_cells_and_exif(tmp_path, manifest_rows):
    """Reject free-text consent, non-neutral sessions, surplus CSV columns, and JPEG EXIF (A-001/A-004/A-005)."""
    from PIL import Image

    # 1. Free-text consent note is rejected under VALID_CONSENT_CODES.
    bad_consent = tmp_path / "bad_consent.csv"
    _write_csv(bad_consent, [{**manifest_rows[0], "consent": "grandma spoken yes"}])
    with pytest.raises(ValueError, match="consent"):
        manifest.validate_manifest(bad_consent, base_dir=tmp_path)

    # 2. Session ID with whitespace or uppercase is rejected under NEUTRAL_SESSION_RE.
    for bad_sid in ("Room 1", "WangFamily"):
        bad_sess = tmp_path / "bad_sess.csv"
        _write_csv(bad_sess, [{**manifest_rows[0], "session": bad_sid}])
        with pytest.raises(ValueError, match="session"):
            manifest.validate_manifest(bad_sess, base_dir=tmp_path)

    # 3. Unquoted comma producing surplus columns (None key) is rejected cleanly.
    surplus_csv = tmp_path / "surplus.csv"
    r0 = manifest_rows[0]
    surplus_csv.write_text(
        ",".join(COLUMNS)
        + f"\n{r0['file']},{r0['session']},{r0['split']},{r0['sha256']},{r0['consent']},{r0['size_band']},a,b\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="column"):
        manifest.validate_manifest(surplus_csv, base_dir=tmp_path)

    # 4. JPEG carrying EXIF orientation + metadata fails validation, and sanitize strips it with baked pixels.
    exif_jpg = tmp_path / "raw_exif.jpg"
    src_img = Image.new("RGB", (40, 20), (15, 30, 45))
    exif = src_img.getexif()
    exif[274] = 6  # Rotate 90 CW / portrait EXIF tag
    src_img.save(exif_jpg, format="JPEG", exif=exif)
    assert manifest.has_image_exif(exif_jpg) is True

    exif_manifest = tmp_path / "exif_manifest.csv"
    _write_csv(
        exif_manifest,
        [
            {
                "file": exif_jpg.name,
                "session": "s01",
                "split": "dev",
                "sha256": hashlib.sha256(exif_jpg.read_bytes()).hexdigest(),
                "consent": "self",
                "size_band": "small",
                "ground_truth": "ABC",
            }
        ],
    )
    with pytest.raises(ValueError, match="EXIF"):
        manifest.validate_manifest(exif_manifest)

    # Sanitize writes a metadata-free rotated portrait image (20x40) with zero EXIF.
    clean_jpg = tmp_path / "clean.jpg"
    clean_sha = manifest.sanitize_image_strip_metadata(exif_jpg, clean_jpg)
    assert manifest.has_image_exif(clean_jpg) is False
    with Image.open(clean_jpg) as clean_im:
        assert clean_im.size == (20, 40)
    clean_manifest = tmp_path / "clean_manifest.csv"
    _write_csv(
        clean_manifest,
        [
            {
                "file": clean_jpg.name,
                "session": "s01",
                "split": "dev",
                "sha256": clean_sha,
                "consent": "self",
                "size_band": "small",
                "ground_truth": "ABC",
            }
        ],
    )
    assert manifest.validate_manifest(clean_manifest)["total_rows"] == 1


def test_assign_session_splits_pinned_dev_keeps_pilot_sessions_in_dev(tmp_path, capsys):
    """Pinning dev sessions keeps pilot sessions out of test even when new sessions arrive (A-008)."""
    planned = [f"s{idx:02d}" for idx in range(1, 16)]
    pinned = ("s01", "s02")
    mapping = manifest.assign_session_splits(planned, dev_ratio=0.6, seed=0, pinned_dev=pinned)
    assert mapping["s01"] == "dev" and mapping["s02"] == "dev"
    assert sum(1 for v in mapping.values() if v == "test") == 6

    # Adding two extra sessions leaves pinned_dev sessions in dev.
    extended = [*planned, "s16", "s17"]
    mapping_ext = manifest.assign_session_splits(extended, dev_ratio=0.6, seed=0, pinned_dev=pinned)
    assert mapping_ext["s01"] == "dev" and mapping_ext["s02"] == "dev"

    # CLI --pinned-dev + --out records metadata exclusively and refuses overwrite.
    out_json = tmp_path / "split_plan.json"
    assert (
        manifest.main(
            [
                "split-sessions",
                "--sessions",
                ",".join(planned),
                "--pinned-dev",
                "s01,s02",
                "--out",
                str(out_json),
            ]
        )
        == 0
    )
    saved = json.loads(out_json.read_text(encoding="utf-8"))
    assert saved["pinned_dev"] == ["s01", "s02"]
    assert saved["splits"] == mapping
    capsys.readouterr()
    with pytest.raises(SystemExit):
        manifest.main(["split-sessions", "--sessions", "s01,s02", "--out", str(out_json)])

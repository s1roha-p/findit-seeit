"""Blind contract tests for scripts/build_manifest.py (Part D, Backlog B-12).

Tests are written strictly against the frozen contract in
``work/gemini-main/D-20261201T1815Z-gemini-b12a/LANES.md`` section 1, using only
temporary synthetic Pillow images inside pytest's ``tmp_path`` (never writing to
``data/`` or any repository directory).
"""

from __future__ import annotations

import csv  # Construct and inspect UTF-8 CSV label templates and manifests.
import json  # Parse single-line CLI JSON outputs and verify zero-PII serialization.
import pathlib  # Cross-platform temporary file and directory paths.
import sys  # Ensure repo root and src/ are importable in standalone invocations.
from collections.abc import Mapping, Sequence  # Type annotations for test helpers.

from PIL import Image  # Generate tiny synthetic RGB PNG/BMP/JPEG test images.
import pytest  # Parameterized fixtures, tmp_path isolation, and capsys capture.

# Bootstrap repository root and src/ so both `scripts.build_manifest` and `eval.*` import cleanly.
_REPO_ROOT: pathlib.Path = pathlib.Path(__file__).resolve().parent.parent
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

from eval import manifest as eval_manifest  # Protocol manifest validator and splitter.
from eval.records import file_sha256  # Independent streaming SHA-256 helper.
import scripts.build_manifest as bm  # Module under test (imported by contract only).

# Sentinel PII strings and valid coded consent used to assert zero leakage into stdout.
_CONSENT_CODE: str = "mockup"
_NOTES_PII_SENTINEL: str = "NOTES-SECRET-MARKER-98765"
_GROUND_TRUTH_ZH: str = "\u98ef\u5f8c\u4e09\u6b21\u6bcf\u6b21\u4e00\u9846"
_GROUND_TRUTH_SENTINEL: str = "PII-GT-MARKER-43210-" + _GROUND_TRUTH_ZH


def _make_image(
    path: pathlib.Path,
    *,
    color: tuple[int, int, int] = (24, 48, 72),
    size: tuple[int, int] = (16, 16),
    fmt: str = "PNG",
) -> pathlib.Path:
    """Create a tiny valid Pillow image at ``path`` and return ``path``.

    Varying ``color`` produces distinct image bytes and therefore distinct SHA-256
    digests across synthetic fixtures.
    """
    # Ensure parent directories exist before saving the synthetic image.
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color)
    img.save(path, format=fmt)
    return path


def _unique_color(index: int) -> tuple[int, int, int]:
    """Map a non-negative integer to a distinct RGB triple for unique PNG digests."""
    # Spread index bits across the three 8-bit channels to avoid collisions.
    return ((index * 37) % 251, (index * 73 + 19) % 251, (index * 131 + 53) % 251)


def _write_csv(
    path: pathlib.Path,
    fieldnames: Sequence[str],
    rows: Sequence[Mapping[str, str]],
    *,
    encoding: str = "utf-8",
) -> pathlib.Path:
    """Write a CSV file with explicit ``newline=""`` and configurable UTF-8 encoding."""
    # Create parent directories so callers can target nested paths in tmp_path.
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=encoding, newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def _build_session_images_and_labels(
    raw_dir: pathlib.Path,
    session_bands: Mapping[str, Mapping[str, int]],
    *,
    consent: str = _CONSENT_CODE,
    ground_truth_prefix: str = _GROUND_TRUTH_SENTINEL,
    doc_type: str = "drug_bag",
    redacted_checked: str = "yes",
    target_in_crop: str = "true",
    split_by_session: Mapping[str, str] | None = None,
) -> list[dict[str, str]]:
    """Create unique synthetic PNGs under ``raw_dir/<session>/`` and return label rows.

    Args:
        raw_dir: destination raw image root inside ``tmp_path``.
        session_bands: mapping of ``session_id -> {size_band: photo_count}``.
        consent: consent note placed in every row.
        ground_truth_prefix: prefix for each row's ground-truth string.
        doc_type: document category written to ``doc_type``.
        redacted_checked: value written to ``redacted_checked``.
        target_in_crop: value written to ``target_in_crop``.
        split_by_session: optional mapping adding a ``split`` column per session.

    Returns:
        List of label row dicts ready to serialize into a labels CSV.
    """
    rows: list[dict[str, str]] = []
    counter = 1  # Monotonic counter ensuring every generated PNG has unique bytes.
    for session_id, band_counts in session_bands.items():
        for band, count in band_counts.items():
            for idx in range(1, count + 1):
                rel_posix = f"{session_id}/{band}_{idx:02d}.png"
                img_path = _make_image(raw_dir / rel_posix, color=_unique_color(counter))
                row: dict[str, str] = {
                    "file": rel_posix,
                    "session": session_id,
                    "sha256": file_sha256(img_path),
                    "consent": consent,
                    "size_band": band,
                    "ground_truth": f"{ground_truth_prefix}-{counter}",
                    "doc_type": doc_type,
                    "redacted_checked": redacted_checked,
                    "target_in_crop": target_in_crop,
                    "notes": f"{_NOTES_PII_SENTINEL}-{counter}",
                }
                if split_by_session is not None:
                    row["split"] = split_by_session[session_id]
                rows.append(row)
                counter += 1
    return rows


# ---------------------------------------------------------------------------
# 1. Public exports & frozen constants (LANES.md section 1.1)
# ---------------------------------------------------------------------------


def test_public_exports_and_constants_match_contract() -> None:
    """Verify ``__all__`` and the three frozen tuples match LANES.md section 1.1."""
    expected_exports = {
        "IMAGE_EXTENSIONS",
        "LABEL_TEMPLATE_COLUMNS",
        "VALID_DOC_TYPES",
        "audit_pilot_readiness",
        "build_manifest_from_labels",
        "discover_raw_images",
        "init_label_template",
        "main",
        "sanitize_raw_directory",
    }
    # Every contracted symbol must be listed in __all__ and exist on the module.
    assert set(bm.__all__) == expected_exports
    for name in expected_exports:
        assert hasattr(bm, name)

    # Verify exact frozen constant tuples.
    assert bm.IMAGE_EXTENSIONS == (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    assert bm.VALID_DOC_TYPES == (
        "drug_bag",
        "appointment_slip",
        "menu",
        "price_tag",
        "other",
    )
    assert bm.LABEL_TEMPLATE_COLUMNS == (
        "file",
        "session",
        "sha256",
        "consent",
        "size_band",
        "ground_truth",
        "doc_type",
        "redacted_checked",
        "target_in_crop",
        "notes",
    )


# ---------------------------------------------------------------------------
# 2. discover_raw_images (LANES.md section 1.2.1)
# ---------------------------------------------------------------------------


def test_discover_raw_images_missing_or_non_directory_raises(tmp_path: pathlib.Path) -> None:
    """Missing ``raw_dir`` raises FileNotFoundError; a regular file raises ValueError."""
    # Non-existent path must raise FileNotFoundError.
    with pytest.raises(FileNotFoundError):
        bm.discover_raw_images(tmp_path / "does_not_exist")

    # Existing regular file (not a directory) must raise ValueError.
    not_a_dir = tmp_path / "regular.txt"
    not_a_dir.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError):
        bm.discover_raw_images(not_a_dir)


def test_discover_raw_images_sorts_filters_and_hashes(tmp_path: pathlib.Path) -> None:
    """Discover depth-1 session images sorted by (session, file), skipping hidden/non-images."""
    raw_dir = tmp_path / "raw"
    # Create valid images across two sessions with mixed-case extensions.
    img_b = _make_image(raw_dir / "s02" / "b_card.PNG", color=(10, 20, 30), fmt="PNG")
    img_a2 = _make_image(raw_dir / "s01" / "z_slip.bmp", color=(40, 50, 60), fmt="BMP")
    img_a1 = _make_image(raw_dir / "s01" / "a_bag.jpg", color=(70, 80, 90), fmt="JPEG")

    # Add dotfiles, dot-directories, and non-image files that MUST be ignored.
    _make_image(raw_dir / ".hidden_session" / "ignored.png", color=(1, 1, 1))
    _make_image(raw_dir / "s01" / ".hidden.png", color=(2, 2, 2))
    (raw_dir / "s01" / "notes.txt").write_text("ignore me", encoding="utf-8")
    (raw_dir / "README.md").write_text("ignore top-level non-image", encoding="utf-8")
    (raw_dir / "labels.csv").write_text("file,session\n", encoding="utf-8")

    items = bm.discover_raw_images(raw_dir)
    # Expect deterministic sort order by (session, POSIX relative file) and accurate SHA-256.
    assert items == [
        {"file": "s01/a_bag.jpg", "session": "s01", "sha256": file_sha256(img_a1)},
        {"file": "s01/z_slip.bmp", "session": "s01", "sha256": file_sha256(img_a2)},
        {"file": "s02/b_card.PNG", "session": "s02", "sha256": file_sha256(img_b)},
    ]


def test_discover_raw_images_top_level_image_requires_default_session(
    tmp_path: pathlib.Path,
) -> None:
    """Direct child image in ``raw_dir`` requires a non-blank ``default_session``."""
    raw_dir = tmp_path / "raw"
    top_img = _make_image(raw_dir / "loose.png", color=(99, 88, 77))

    # Without default_session, a top-level image must be rejected with ValueError.
    with pytest.raises(ValueError):
        bm.discover_raw_images(raw_dir)

    # Blank or whitespace-only default_session must also raise ValueError.
    for bad_session in ("", "   ", "\t"):
        with pytest.raises(ValueError):
            bm.discover_raw_images(raw_dir, default_session=bad_session)

    # Non-blank default_session is stripped and assigned to the top-level image.
    items = bm.discover_raw_images(raw_dir, default_session="  desk_s01  ")
    assert items == [
        {"file": "loose.png", "session": "desk_s01", "sha256": file_sha256(top_img)},
    ]


def test_discover_raw_images_empty_and_corrupt_rejected(tmp_path: pathlib.Path) -> None:
    """Zero supported images or corrupt image bytes raise ValueError."""
    # Directory containing only a non-image file yields zero images -> ValueError.
    empty_raw = tmp_path / "empty_raw"
    empty_raw.mkdir()
    (empty_raw / "notes.txt").write_text("no images here", encoding="utf-8")
    with pytest.raises(ValueError):
        bm.discover_raw_images(empty_raw)

    # Corrupt PNG bytes inside a session directory must fail Pillow verification -> ValueError.
    corrupt_raw = tmp_path / "corrupt_raw"
    (corrupt_raw / "s01").mkdir(parents=True)
    (corrupt_raw / "s01" / "broken.png").write_bytes(b"not-a-valid-png-payload")
    with pytest.raises(ValueError):
        bm.discover_raw_images(corrupt_raw)


# ---------------------------------------------------------------------------
# 3. init_label_template (LANES.md section 1.2.2)
# ---------------------------------------------------------------------------


def test_init_label_template_writes_utf8_csv_overwrite_and_duplicates(
    tmp_path: pathlib.Path,
) -> None:
    """Write UTF-8 (no BOM) template CSV, enforce overwrite guard, and report duplicate hashes."""
    raw_dir = tmp_path / "raw"
    # Create two identical images (same color/size -> same SHA-256) and one distinct image.
    img_dup1 = _make_image(raw_dir / "s01" / "a.png", color=(50, 60, 70))
    img_dup2 = _make_image(raw_dir / "s02" / "b.png", color=(50, 60, 70))
    img_uniq = _make_image(raw_dir / "s01" / "c.png", color=(200, 100, 50))
    assert file_sha256(img_dup1) == file_sha256(img_dup2)

    out_csv = tmp_path / "nested" / "labels_template.csv"
    summary = bm.init_label_template(raw_dir, out_csv)

    # Verify summary structure and duplicate SHA-256 reporting.
    assert summary == {
        "output_csv": str(out_csv),
        "image_count": 3,
        "session_count": 2,
        "sessions": ["s01", "s02"],
        "duplicate_sha256_groups": [["s01/a.png", "s02/b.png"]],
    }

    # Verify UTF-8 without BOM and exact header + blank annotation columns.
    raw_bytes = out_csv.read_bytes()
    assert not raw_bytes.startswith(b"\xef\xbb\xbf")
    with out_csv.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        assert tuple(reader.fieldnames or ()) == bm.LABEL_TEMPLATE_COLUMNS
        rows = list(reader)
    assert len(rows) == 3
    blank_cols = (
        "consent",
        "size_band",
        "ground_truth",
        "doc_type",
        "redacted_checked",
        "target_in_crop",
        "notes",
    )
    for row in rows:
        for col in blank_cols:
            assert row[col] == ""
    assert rows[1]["file"] == "s01/c.png"
    assert rows[1]["sha256"] == file_sha256(img_uniq)

    # Existing file must raise FileExistsError unless overwrite=True.
    with pytest.raises(FileExistsError):
        bm.init_label_template(raw_dir, out_csv, overwrite=False)
    summary_overwrite = bm.init_label_template(raw_dir, out_csv, overwrite=True)
    assert summary_overwrite["image_count"] == 3


# ---------------------------------------------------------------------------
# 4. build_manifest_from_labels (LANES.md section 1.2.3)
# ---------------------------------------------------------------------------


def test_build_manifest_happy_path_bom_and_zero_pii(tmp_path: pathlib.Path) -> None:
    """Build manifest from a UTF-8-with-BOM CSV, verify validate_manifest, and assert zero PII."""
    raw_dir = tmp_path / "raw"
    specs = {
        "s01": {"small": 2, "medium": 2, "large": 2},
        "s02": {"small": 2, "medium": 2, "large": 2},
        "s03": {"small": 1, "medium": 1, "large": 1},
    }
    label_rows = _build_session_images_and_labels(raw_dir, specs)
    # Verify case-insensitive redaction and target_in_crop normalization.
    label_rows[0]["redacted_checked"] = " YES "
    label_rows[0]["target_in_crop"] = "True"
    label_rows[1]["target_in_crop"] = "UNKNOWN"
    # Blank sha256 in the labels CSV must be filled from the file on disk.
    label_rows[2]["sha256"] = ""

    labels_csv = _write_csv(
        tmp_path / "labels_excel.csv",
        bm.LABEL_TEMPLATE_COLUMNS,
        label_rows,
        encoding="utf-8-sig",  # Simulate Excel UTF-8 BOM export.
    )
    out_csv = tmp_path / "split.csv"

    result = bm.build_manifest_from_labels(
        labels_csv,
        raw_dir,
        out_csv,
        dev_ratio=0.6,
        seed=0,
    )

    # Return dict must carry expected metadata and zero PII.
    assert result["output_csv"] == str(out_csv)
    assert result["total_rows"] == 15
    assert result["by_size_band"] == {"small": 5, "medium": 5, "large": 5}
    assert result["base_dir"] == str(tmp_path.resolve())
    serialized = json.dumps(result, ensure_ascii=True)
    assert _NOTES_PII_SENTINEL not in serialized
    assert _GROUND_TRUTH_SENTINEL not in serialized

    # Verify auto splits match eval.manifest.assign_session_splits deterministically.
    expected_splits = eval_manifest.assign_session_splits(
        ["s01", "s02", "s03"], dev_ratio=0.6, seed=0
    )
    expected_dev = sorted(s for s, sp in expected_splits.items() if sp == "dev")
    expected_test = sorted(s for s, sp in expected_splits.items() if sp == "test")
    assert result["sessions"] == {"dev": expected_dev, "test": expected_test}

    # Written manifest must pass eval.manifest.validate_manifest with base_dir=None.
    validated = eval_manifest.validate_manifest(out_csv, base_dir=None, verify_hashes=True)
    assert validated["total_rows"] == 15

    # Verify normalized target_in_crop values were persisted in lowercase.
    with out_csv.open("r", encoding="utf-8", newline="") as fh:
        written_rows = list(csv.DictReader(fh))
    assert written_rows[0]["target_in_crop"] == "true"
    assert written_rows[1]["target_in_crop"] == "unknown"


def test_build_manifest_write_once_immutability(tmp_path: pathlib.Path) -> None:
    """Refuse to overwrite an existing output manifest and mention ``split_v2.csv``."""
    raw_dir = tmp_path / "raw"
    rows = _build_session_images_and_labels(
        raw_dir, {"s01": {"small": 1}, "s02": {"small": 1}}
    )
    labels_csv = _write_csv(tmp_path / "labels.csv", bm.LABEL_TEMPLATE_COLUMNS, rows)
    out_csv = tmp_path / "split.csv"
    out_csv.write_text("existing-immutable-manifest\n", encoding="utf-8")

    with pytest.raises(FileExistsError) as exc_info:
        bm.build_manifest_from_labels(labels_csv, raw_dir, out_csv)
    assert "split_v2.csv" in str(exc_info.value)
    # Existing file contents must remain untouched.
    assert out_csv.read_text(encoding="utf-8") == "existing-immutable-manifest\n"


def test_build_manifest_missing_inputs_and_malformed_csv(tmp_path: pathlib.Path) -> None:
    """Reject missing raw_dir/labels_csv, empty CSV, missing columns, zero rows, truncated rows."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    out_csv = tmp_path / "split.csv"

    # Missing labels CSV raises FileNotFoundError.
    with pytest.raises(FileNotFoundError):
        bm.build_manifest_from_labels(tmp_path / "missing.csv", raw_dir, out_csv)

    # Missing raw_dir raises FileNotFoundError.
    valid_empty = tmp_path / "empty.csv"
    valid_empty.write_text("", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        bm.build_manifest_from_labels(valid_empty, tmp_path / "missing_raw", out_csv)

    # Empty CSV (no header) raises ValueError.
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(valid_empty, raw_dir, out_csv)

    # Missing required column (redacted_checked omitted) raises ValueError.
    missing_col_csv = tmp_path / "missing_col.csv"
    _write_csv(
        missing_col_csv,
        ("file", "session", "consent", "size_band", "ground_truth"),
        [],
    )
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(missing_col_csv, raw_dir, out_csv)

    # Header-only CSV with zero data rows raises ValueError.
    zero_rows_csv = _write_csv(tmp_path / "zero.csv", bm.LABEL_TEMPLATE_COLUMNS, [])
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(zero_rows_csv, raw_dir, out_csv)

    # Truncated data row (fewer columns than header -> None values) raises ValueError.
    truncated_csv = tmp_path / "truncated.csv"
    truncated_csv.write_text(
        ",".join(bm.LABEL_TEMPLATE_COLUMNS) + "\ns01/a.png,s01\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(truncated_csv, raw_dir, out_csv)


@pytest.mark.parametrize(
    "field,bad_value",
    [
        ("redacted_checked", "no"),
        ("redacted_checked", ""),
        ("redacted_checked", "partial"),
        ("consent", ""),
        ("consent", "   "),
        ("consent", "free-text consent note"),
        ("size_band", "tiny"),
        ("size_band", ""),
        ("ground_truth", ""),
        ("ground_truth", "  "),
        ("session", ""),
        ("session", "Bad Session"),
        ("doc_type", "receipt"),
        ("target_in_crop", "maybe"),
    ],
)
def test_build_manifest_rejects_invalid_row_fields(
    tmp_path: pathlib.Path,
    field: str,
    bad_value: str,
) -> None:
    """Reject unredacted photos, missing consent/truth/session, and invalid enum values."""
    raw_dir = tmp_path / "raw"
    rows = _build_session_images_and_labels(raw_dir, {"s01": {"small": 1}})
    rows[0][field] = bad_value
    labels_csv = _write_csv(tmp_path / "labels.csv", bm.LABEL_TEMPLATE_COLUMNS, rows)
    out_csv = tmp_path / "split.csv"

    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(labels_csv, raw_dir, out_csv)
    # Failed build must never leave behind a partial manifest.
    assert not out_csv.exists()


def test_build_manifest_rejects_path_traversal_absolute_missing_corrupt_and_bad_hash(
    tmp_path: pathlib.Path,
) -> None:
    """Enforce relative-path containment, file existence, Pillow decode, SHA-256, and unique files."""
    raw_dir = tmp_path / "raw"
    outside_img = _make_image(tmp_path / "outside.png", color=(5, 10, 15))
    valid_rows = _build_session_images_and_labels(raw_dir, {"s01": {"small": 1}})

    # 1. Path traversal escaping raw_dir -> ValueError.
    traversal_rows = [dict(valid_rows[0], file="../outside.png", sha256=file_sha256(outside_img))]
    labels_trav = _write_csv(tmp_path / "trav.csv", bm.LABEL_TEMPLATE_COLUMNS, traversal_rows)
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(labels_trav, raw_dir, tmp_path / "out_trav.csv")

    # 2. Absolute file path -> ValueError.
    abs_rows = [
        dict(valid_rows[0], file=str((raw_dir / valid_rows[0]["file"]).resolve()))
    ]
    labels_abs = _write_csv(tmp_path / "abs.csv", bm.LABEL_TEMPLATE_COLUMNS, abs_rows)
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(labels_abs, raw_dir, tmp_path / "out_abs.csv")

    # 3. Missing image file inside raw_dir -> FileNotFoundError.
    missing_rows = [dict(valid_rows[0], file="s01/missing.png", sha256="")]
    labels_miss = _write_csv(tmp_path / "miss.csv", bm.LABEL_TEMPLATE_COLUMNS, missing_rows)
    with pytest.raises(FileNotFoundError):
        bm.build_manifest_from_labels(labels_miss, raw_dir, tmp_path / "out_miss.csv")

    # 4. Corrupt image bytes inside raw_dir -> ValueError.
    corrupt_path = raw_dir / "s01" / "corrupt.png"
    corrupt_path.write_bytes(b"corrupt-bytes")
    corrupt_rows = [dict(valid_rows[0], file="s01/corrupt.png", sha256="")]
    labels_corr = _write_csv(tmp_path / "corr.csv", bm.LABEL_TEMPLATE_COLUMNS, corrupt_rows)
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(labels_corr, raw_dir, tmp_path / "out_corr.csv")

    # 5. Stale / mismatched SHA-256 digest -> ValueError.
    bad_hash_rows = [dict(valid_rows[0], sha256="0" * 64)]
    labels_hash = _write_csv(tmp_path / "hash.csv", bm.LABEL_TEMPLATE_COLUMNS, bad_hash_rows)
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(labels_hash, raw_dir, tmp_path / "out_hash.csv")

    # 6. Duplicate file path across rows -> ValueError.
    dup_file_rows = [dict(valid_rows[0]), dict(valid_rows[0])]
    labels_dup = _write_csv(tmp_path / "dup.csv", bm.LABEL_TEMPLATE_COLUMNS, dup_file_rows)
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(labels_dup, raw_dir, tmp_path / "out_dup.csv")


def test_build_manifest_explicit_and_column_splits_and_leakage_rejection(
    tmp_path: pathlib.Path,
) -> None:
    """Support explicit ``session_splits`` and CSV ``split`` column; reject partial or leaking splits."""
    raw_dir = tmp_path / "raw"
    rows = _build_session_images_and_labels(
        raw_dir,
        {"s01": {"small": 1, "medium": 1}, "s02": {"small": 1}},
    )
    labels_csv = _write_csv(tmp_path / "labels.csv", bm.LABEL_TEMPLATE_COLUMNS, rows)

    # Explicit session_splits assigns splits exactly as requested.
    out_explicit = tmp_path / "split_explicit.csv"
    res = bm.build_manifest_from_labels(
        labels_csv,
        raw_dir,
        out_explicit,
        session_splits={"s01": "test", "s02": "dev"},
    )
    assert res["sessions"] == {"dev": ["s02"], "test": ["s01"]}

    # Missing session in session_splits raises ValueError.
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(
            labels_csv,
            raw_dir,
            tmp_path / "split_missing_sess.csv",
            session_splits={"s01": "dev"},
        )

    # Invalid split value in session_splits raises ValueError.
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(
            labels_csv,
            raw_dir,
            tmp_path / "split_bad_val.csv",
            session_splits={"s01": "val", "s02": "dev"},
        )

    # Pre-populated split column works when complete and consistent per session.
    cols_with_split = (*bm.LABEL_TEMPLATE_COLUMNS, "split")
    good_split_rows = [
        dict(r, split=("dev" if r["session"] == "s01" else "test")) for r in rows
    ]
    labels_col = _write_csv(tmp_path / "labels_col.csv", cols_with_split, good_split_rows)
    out_col = tmp_path / "split_col.csv"
    res_col = bm.build_manifest_from_labels(labels_col, raw_dir, out_col)
    assert res_col["sessions"] == {"dev": ["s01"], "test": ["s02"]}

    # Partial split column (some filled, some blank) raises ValueError.
    partial_rows = [dict(r) for r in good_split_rows]
    partial_rows[1]["split"] = ""
    labels_partial = _write_csv(tmp_path / "labels_partial.csv", cols_with_split, partial_rows)
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(labels_partial, raw_dir, tmp_path / "out_partial.csv")

    # Cross-split session leakage inside the split column raises ValueError.
    leaking_rows = [dict(r) for r in good_split_rows]
    leaking_rows[1]["split"] = "test"  # s01 now appears in both dev and test.
    labels_leak = _write_csv(tmp_path / "labels_leak.csv", cols_with_split, leaking_rows)
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(labels_leak, raw_dir, tmp_path / "out_leak.csv")


def test_build_manifest_duplicate_sha256_same_split_and_cross_split(
    tmp_path: pathlib.Path,
) -> None:
    """Cross-split duplicate image hashes ALWAYS fail; same-split duplicates require opt-in."""
    raw_dir = tmp_path / "raw"
    # Create two identical images in s01 (same split) and one identical image in s02 (other split).
    img_s1_a = _make_image(raw_dir / "s01" / "a.png", color=(42, 42, 42))
    img_s1_b = _make_image(raw_dir / "s01" / "b.png", color=(42, 42, 42))
    img_s2_a = _make_image(raw_dir / "s02" / "a.png", color=(42, 42, 42))
    digest = file_sha256(img_s1_a)
    assert digest == file_sha256(img_s1_b) == file_sha256(img_s2_a)

    def _row(rel: str, sess: str, band: str) -> dict[str, str]:
        return {
            "file": rel,
            "session": sess,
            "sha256": digest,
            "consent": "self",
            "size_band": band,
            "ground_truth": _GROUND_TRUTH_ZH,
            "doc_type": "menu",
            "redacted_checked": "yes",
            "target_in_crop": "true",
            "notes": "",
        }

    # Case A: Same-split duplicates fail by default, succeed with allow_duplicate_hashes=True.
    same_split_csv = _write_csv(
        tmp_path / "same_dup.csv",
        bm.LABEL_TEMPLATE_COLUMNS,
        [_row("s01/a.png", "s01", "small"), _row("s01/b.png", "s01", "medium")],
    )
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(
            same_split_csv,
            raw_dir,
            tmp_path / "out_same_fail.csv",
            session_splits={"s01": "dev"},
            allow_duplicate_hashes=False,
        )
    res_allowed = bm.build_manifest_from_labels(
        same_split_csv,
        raw_dir,
        tmp_path / "out_same_ok.csv",
        session_splits={"s01": "dev"},
        allow_duplicate_hashes=True,
    )
    assert res_allowed["total_rows"] == 2

    # Case B: Cross-split duplicates MUST fail even when allow_duplicate_hashes=True.
    cross_split_csv = _write_csv(
        tmp_path / "cross_dup.csv",
        bm.LABEL_TEMPLATE_COLUMNS,
        [_row("s01/a.png", "s01", "small"), _row("s02/a.png", "s02", "small")],
    )
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(
            cross_split_csv,
            raw_dir,
            tmp_path / "out_cross_fail.csv",
            session_splits={"s01": "dev", "s02": "test"},
            allow_duplicate_hashes=True,
        )


def test_build_manifest_path_base_fallback_and_validation(tmp_path: pathlib.Path) -> None:
    """Fallback to ``raw_dir`` when ``output_csv`` is in a sibling folder; reject invalid ``path_base``."""
    raw_dir = tmp_path / "raw"
    rows = _build_session_images_and_labels(raw_dir, {"s01": {"small": 1}})
    labels_csv = _write_csv(tmp_path / "labels.csv", bm.LABEL_TEMPLATE_COLUMNS, rows)

    # Output in a sibling directory: neither output.parent nor repo root contains tmp_path/raw,
    # so resolved_base falls back to raw_dir.resolve().
    sibling_out = tmp_path / "manifests" / "split.csv"
    res = bm.build_manifest_from_labels(
        labels_csv, raw_dir, sibling_out, session_splits={"s01": "dev"}
    )
    assert res["base_dir"] == str(raw_dir.resolve())
    assert eval_manifest.validate_manifest(sibling_out, base_dir=res["base_dir"])["total_rows"] == 1

    # Explicit path_base that does not exist or does not contain raw_dir raises ValueError.
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(
            labels_csv,
            raw_dir,
            tmp_path / "bad_base_missing.csv",
            session_splits={"s01": "dev"},
            path_base=tmp_path / "no_such_dir",
        )
    unrelated_dir = tmp_path / "other"
    unrelated_dir.mkdir()
    with pytest.raises(ValueError):
        bm.build_manifest_from_labels(
            labels_csv,
            raw_dir,
            tmp_path / "bad_base_unrelated.csv",
            session_splits={"s01": "dev"},
            path_base=unrelated_dir,
        )


# ---------------------------------------------------------------------------
# 5. audit_pilot_readiness (LANES.md section 1.2.4)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_dev_sessions": 0},
        {"min_dev_sessions": -2},
        {"min_dev_sessions": True},
        {"min_photos_per_dev_cell": 0},
        {"min_photos_per_dev_cell": False},
        {"min_test_sessions": 0},
        {"min_test_sessions": True},
    ],
)
def test_audit_pilot_readiness_rejects_invalid_thresholds(
    tmp_path: pathlib.Path,
    kwargs: dict[str, object],
) -> None:
    """Reject non-int, bool, or < 1 readiness thresholds with ValueError."""
    raw_dir = tmp_path / "raw"
    rows = _build_session_images_and_labels(raw_dir, {"s01": {"small": 1}})
    labels_csv = _write_csv(tmp_path / "labels.csv", bm.LABEL_TEMPLATE_COLUMNS, rows)
    out_csv = tmp_path / "split.csv"
    bm.build_manifest_from_labels(
        labels_csv, raw_dir, out_csv, session_splits={"s01": "dev"}
    )

    with pytest.raises(ValueError):
        bm.audit_pilot_readiness(out_csv, **kwargs)  # type: ignore[arg-type]


def test_audit_pilot_readiness_deficient_balanced_and_confirmatory(
    tmp_path: pathlib.Path,
) -> None:
    """Verify deficient dev cells, balanced 2-session pilot, and 6-session confirmatory readiness."""
    expected_keys = {
        "manifest",
        "total_rows",
        "splits",
        "sessions",
        "by_size_band",
        "session_band_counts",
        "complete_dev_sessions",
        "balanced_dev_sessions",
        "complete_test_sessions",
        "deficient_dev_cells",
        "duplicate_sha256_groups",
        "cross_split_duplicate_sha256",
        "pilot_ready",
        "confirmatory_test_ready",
        "warnings",
    }

    # Case 1: 2 dev sessions where d02/large has only 1 photo -> deficient cell, pilot_ready=False.
    raw_def = tmp_path / "case_def" / "raw"
    rows_def = _build_session_images_and_labels(
        raw_def,
        {
            "d01": {"small": 2, "medium": 2, "large": 2},
            "d02": {"small": 2, "medium": 2, "large": 1},
        },
        split_by_session={"d01": "dev", "d02": "dev"},
    )
    labels_def = _write_csv(
        tmp_path / "case_def" / "labels.csv",
        (*bm.LABEL_TEMPLATE_COLUMNS, "split"),
        rows_def,
    )
    manifest_def = tmp_path / "case_def" / "split.csv"
    bm.build_manifest_from_labels(labels_def, raw_def, manifest_def)

    rep_def = bm.audit_pilot_readiness(manifest_def)
    assert set(rep_def.keys()) == expected_keys
    assert rep_def["complete_dev_sessions"] == ["d01", "d02"]
    assert rep_def["balanced_dev_sessions"] == ["d01"]
    assert rep_def["deficient_dev_cells"] == [
        {"session": "d02", "size_band": "large", "count": 1, "needed": 2}
    ]
    assert rep_def["pilot_ready"] is False
    assert rep_def["confirmatory_test_ready"] is False
    assert isinstance(rep_def["warnings"], list)
    assert all(isinstance(w, str) for w in rep_def["warnings"])

    # Case 2: Balanced 2-session dev pilot + 6 complete test sessions -> both flags True.
    raw_full = tmp_path / "case_full" / "raw"
    full_specs: dict[str, dict[str, int]] = {
        "d01": {"small": 2, "medium": 2, "large": 2},
        "d02": {"small": 2, "medium": 2, "large": 2},
    }
    full_splits: dict[str, str] = {"d01": "dev", "d02": "dev"}
    for idx in range(1, 7):
        sid = f"t{idx:02d}"
        full_specs[sid] = {"small": 1, "medium": 1, "large": 1}
        full_splits[sid] = "test"

    rows_full = _build_session_images_and_labels(
        raw_full, full_specs, split_by_session=full_splits
    )
    labels_full = _write_csv(
        tmp_path / "case_full" / "labels.csv",
        (*bm.LABEL_TEMPLATE_COLUMNS, "split"),
        rows_full,
    )
    manifest_full = tmp_path / "case_full" / "split.csv"
    bm.build_manifest_from_labels(labels_full, raw_full, manifest_full)

    rep_full = bm.audit_pilot_readiness(manifest_full)
    assert rep_full["pilot_ready"] is True
    assert rep_full["confirmatory_test_ready"] is True
    assert rep_full["deficient_dev_cells"] == []
    assert rep_full["balanced_dev_sessions"] == ["d01", "d02"]
    assert rep_full["complete_test_sessions"] == ["t01", "t02", "t03", "t04", "t05", "t06"]
    assert rep_full["duplicate_sha256_groups"] == []
    assert rep_full["cross_split_duplicate_sha256"] == []

    # Verify zero PII in audit report.
    serialized = json.dumps(rep_full, ensure_ascii=True)
    assert _NOTES_PII_SENTINEL not in serialized
    assert _GROUND_TRUTH_SENTINEL not in serialized


def test_audit_pilot_readiness_detects_cross_split_duplicate_hashes(
    tmp_path: pathlib.Path,
) -> None:
    """Hand-crafted manifest with a cross-split duplicate hash forces both readiness flags False."""
    # Create a manifest directly via eval.manifest.write_manifest that has 2 balanced dev
    # sessions and 6 complete test sessions, PLUS one image hash shared across dev and test.
    shared_color = (123, 123, 123)
    manifest_rows: list[dict[str, str]] = []
    counter = 1

    # 2 balanced dev sessions (2 photos/band) and 6 complete test sessions (1 photo/band).
    sessions_plan = [("d01", "dev", 2), ("d02", "dev", 2)] + [
        (f"t{i:02d}", "test", 1) for i in range(1, 7)
    ]
    for sid, split_name, per_band in sessions_plan:
        for band in ("small", "medium", "large"):
            for idx in range(1, per_band + 1):
                rel = f"raw/{sid}/{band}_{idx:02d}.png"
                # Force identical image bytes on d01/small_01 and t01/small_01.
                is_shared = (sid in ("d01", "t01")) and band == "small" and idx == 1
                color = shared_color if is_shared else _unique_color(counter)
                img_path = _make_image(tmp_path / rel, color=color)
                manifest_rows.append(
                    {
                        "file": rel,
                        "session": sid,
                        "split": split_name,
                        "sha256": file_sha256(img_path),
                        "consent": _CONSENT_CODE,
                        "size_band": band,
                        "ground_truth": f"{_GROUND_TRUTH_SENTINEL}-{counter}",
                    }
                )
                counter += 1

    manifest_path = tmp_path / "split_cross.csv"
    eval_manifest.write_manifest(manifest_rows, manifest_path)

    report = bm.audit_pilot_readiness(manifest_path)
    assert report["duplicate_sha256_groups"] == [
        ["raw/d01/small_01.png", "raw/t01/small_01.png"]
    ]
    assert report["cross_split_duplicate_sha256"] == [
        ["raw/d01/small_01.png", "raw/t01/small_01.png"]
    ]
    # Even though session counts are met, cross-split duplicate content blocks readiness.
    assert report["pilot_ready"] is False
    assert report["confirmatory_test_ready"] is False


# ---------------------------------------------------------------------------
# 6. CLI main(argv) (LANES.md section 1.2.5)
# ---------------------------------------------------------------------------


def test_cli_end_to_end_init_build_and_check_readiness(
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Exercise init-labels -> build -> check-readiness via CLI and verify ASCII JSON + zero PII."""
    raw_dir = tmp_path / "raw"
    # Populate 2 balanced dev sessions and 1 test session.
    specs = {
        "d01": {"small": 2, "medium": 2, "large": 2},
        "d02": {"small": 2, "medium": 2, "large": 2},
        "t01": {"small": 1, "medium": 1, "large": 1},
    }
    expected_rows = _build_session_images_and_labels(raw_dir, specs)

    # Step 1: init-labels subcommand.
    template_csv = tmp_path / "labels_template.csv"
    rc_init = bm.main(
        ["init-labels", "--raw-dir", str(raw_dir), "--output", str(template_csv)]
    )
    assert rc_init == 0
    out_init = capsys.readouterr().out
    assert out_init.isascii()
    assert len(out_init.strip().splitlines()) == 1
    payload_init = json.loads(out_init)
    assert payload_init["image_count"] == 15
    assert payload_init["session_count"] == 3

    # Fill the generated template CSV with valid annotations and pre-populated splits.
    lookup = {r["file"]: r for r in expected_rows}
    filled_rows: list[dict[str, str]] = []
    with template_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            src = lookup[row["file"]]
            row["consent"] = src["consent"]
            row["size_band"] = src["size_band"]
            row["ground_truth"] = src["ground_truth"]
            row["doc_type"] = src["doc_type"]
            row["redacted_checked"] = "yes"
            row["target_in_crop"] = "true"
            row["split"] = "dev" if row["session"].startswith("d") else "test"
            filled_rows.append(row)

    filled_csv = _write_csv(
        tmp_path / "labels_filled.csv",
        (*bm.LABEL_TEMPLATE_COLUMNS, "split"),
        filled_rows,
    )

    # Step 2: build subcommand.
    manifest_csv = tmp_path / "split.csv"
    rc_build = bm.main(
        [
            "build",
            "--labels",
            str(filled_csv),
            "--raw-dir",
            str(raw_dir),
            "--output",
            str(manifest_csv),
        ]
    )
    assert rc_build == 0
    out_build = capsys.readouterr().out
    assert out_build.isascii()
    assert len(out_build.strip().splitlines()) == 1
    assert _NOTES_PII_SENTINEL not in out_build
    assert _GROUND_TRUTH_SENTINEL not in out_build
    payload_build = json.loads(out_build)
    assert payload_build["total_rows"] == 15
    assert payload_build["readiness"]["pilot_ready"] is True

    # Step 3: check-readiness subcommand.
    rc_check = bm.main(["check-readiness", "--manifest", str(manifest_csv)])
    assert rc_check == 0
    out_check = capsys.readouterr().out
    assert out_check.isascii()
    assert len(out_check.strip().splitlines()) == 1
    assert _NOTES_PII_SENTINEL not in out_check
    assert _GROUND_TRUTH_SENTINEL not in out_check
    payload_check = json.loads(out_check)
    assert payload_check["pilot_ready"] is True
    assert payload_check["confirmatory_test_ready"] is False


def test_cli_errors_exit_nonzero(tmp_path: pathlib.Path) -> None:
    """Bad CLI invocations exit non-zero via argparse ``parser.error``."""
    # Missing raw directory on init-labels.
    with pytest.raises(SystemExit) as exc_init:
        bm.main(
            [
                "init-labels",
                "--raw-dir",
                str(tmp_path / "missing_raw"),
                "--output",
                str(tmp_path / "out.csv"),
            ]
        )
    assert exc_init.value.code != 0

    # Missing manifest on check-readiness.
    with pytest.raises(SystemExit) as exc_check:
        bm.main(["check-readiness", "--manifest", str(tmp_path / "missing.csv")])
    assert exc_check.value.code != 0


def test_sanitize_exif_rejection_and_real_drug_bag_sidecar(
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Exercise sanitize EXIF stripping, EXIF rejection on build, and sidecar-isolated real drug bags."""
    # Create an EXIF-laden raw photo under raw_dirty/s01/.
    raw_dirty = tmp_path / "raw_dirty"
    exif_jpg = raw_dirty / "s01" / "bag.jpg"
    exif_jpg.parent.mkdir(parents=True)
    img = Image.new("RGB", (32, 16), (30, 60, 90))
    exif = img.getexif()
    exif[274] = 6  # Orientation=6
    img.save(exif_jpg, format="JPEG", exif=exif)

    # Attempt to build directly from EXIF-laden JPEG without sanitize -> ValueError.
    dirty_labels = _write_csv(
        tmp_path / "dirty_labels.csv",
        bm.LABEL_TEMPLATE_COLUMNS,
        [
            {
                "file": "s01/bag.jpg",
                "session": "s01",
                "sha256": file_sha256(exif_jpg),
                "consent": "self",
                "size_band": "small",
                "ground_truth": "Take 1 tab",
                "doc_type": "menu",
                "redacted_checked": "yes",
                "target_in_crop": "true",
                "notes": "",
            }
        ],
    )
    with pytest.raises(ValueError, match="EXIF"):
        bm.build_manifest_from_labels(dirty_labels, raw_dirty, tmp_path / "split_dirty.csv")

    # Sanitize via CLI into raw_clean/.
    raw_clean = tmp_path / "raw_clean"
    assert bm.main(["sanitize", "--input-dir", str(raw_dirty), "--output-dir", str(raw_clean)]) == 0
    san_out = json.loads(capsys.readouterr().out)
    assert san_out["image_count"] == 1
    clean_sha = san_out["files"][0]["sha256"]
    assert not eval_manifest.has_image_exif(raw_clean / "s01" / "bag.jpg")

    # Real drug_bag with non-mockup consent without sidecar must fail; with sidecar succeeds cleanly.
    real_labels = _write_csv(
        tmp_path / "real_labels.csv",
        bm.LABEL_TEMPLATE_COLUMNS,
        [
            {
                "file": "s01/bag.jpg",
                "session": "s01",
                "sha256": clean_sha,
                "consent": "self",
                "size_band": "small",
                "ground_truth": "Secret Clinic Rx",
                "doc_type": "drug_bag",
                "redacted_checked": "yes",
                "target_in_crop": "true",
                "notes": "",
            }
        ],
    )
    with pytest.raises(ValueError, match="sidecar"):
        bm.build_manifest_from_labels(
            real_labels,
            raw_clean,
            tmp_path / "split_no_sidecar.csv",
            pinned_dev=["s01"],
        )

    sidecar_json = tmp_path / "private" / "gt_sidecar.json"
    split_csv = tmp_path / "split_sidecar.csv"
    res = bm.build_manifest_from_labels(
        real_labels,
        raw_clean,
        split_csv,
        pinned_dev=["s01"],
        ground_truth_sidecar=sidecar_json,
    )
    assert res["sessions"] == {"dev": ["s01"], "test": []}
    assert "Secret Clinic Rx" not in split_csv.read_text(encoding="utf-8")
    sidecar_data = json.loads(sidecar_json.read_text(encoding="utf-8"))
    assert sidecar_data[clean_sha] == "Secret Clinic Rx"

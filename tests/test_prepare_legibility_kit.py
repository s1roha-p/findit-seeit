"""Verify the B-14 proctor kit and its round trip through the legibility scorer.

All writes are synthetic test artifacts under ``tmp_path``. Real chart generation
is exercised for kit, overwrite, and CLI integration. Small answer-key fixtures
isolate reader scheduling and validation without writing PNGs.
"""

from __future__ import annotations

from hashlib import sha256  # Check that persisted digests match the PNG bytes.
import json  # Load manifests, score entries, and CLI responses.
from pathlib import Path  # Resolve script and test output paths on all platforms.
import subprocess  # Exercise the standalone script in an isolated Python process.
import sys  # Use the same project interpreter for the standalone test.

import pytest

from eval import legibility
from scripts import prepare_legibility_kit as kit

# Frozen generator filenames, deliberately independent of the new script's internals.
_CHARTS = (
    "form_a_sim.png", "form_b_enhanced_sim.png", "form_b_sim.png", "form_a_enhanced_sim.png",
)
_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare_legibility_kit.py"


@pytest.fixture
def answer_keys() -> dict[str, dict]:
    """Make minimal in-memory answer keys with distinct per-condition and per-file digests."""
    return {
        condition: {
            # Opaque metadata keys force the implementation to match on the file field.
            "sheets": {
                f"sheet_{idx}": {
                    "file": filename,
                    "sha256": sha256(f"{condition}/{filename}".encode("ascii")).hexdigest(),
                }
                for idx, filename in enumerate(_CHARTS)
            },
            "schedules": {
                "sim_first": {
                    "first_sheet": _CHARTS[0], "second_sheet": _CHARTS[1],
                    "sim_sheet": _CHARTS[0], "enhanced_sheet": _CHARTS[1],
                },
                "enhanced_first": {
                    "first_sheet": _CHARTS[3], "second_sheet": _CHARTS[2],
                    "sim_sheet": _CHARTS[2], "enhanced_sheet": _CHARTS[3],
                },
            },
        }
        for condition in ("amd", "cataract")
    }


def test_public_contract_and_ascii() -> None:
    """Check the frozen public names and seven-bit source encoding."""
    assert kit.__all__ == [
        "DEFAULT_CONDITIONS", "DEFAULT_READER_COUNT", "build_reader_ids", "build_scores_template",
        "render_proctor_guide", "prepare_legibility_kit", "main",
    ]
    assert kit.DEFAULT_CONDITIONS == ("amd", "cataract")
    assert kit.DEFAULT_READER_COUNT == 10
    assert _SCRIPT.read_bytes().isascii()


def test_build_reader_ids() -> None:
    """Check default reader codes, padding at 100, and a whitespace-trimmed prefix."""
    assert kit.build_reader_ids() == [f"R{index:02d}" for index in range(1, 11)]
    ids = kit.build_reader_ids(100, prefix=" P ")
    assert len(ids) == len(set(ids)) == 100
    assert ids[:2] == ["P001", "P002"]
    assert ids[-1] == "P100"


@pytest.mark.parametrize("count", [0, -1, True, 1.5, "10"])
def test_build_reader_ids_rejects_invalid_counts(count: object) -> None:
    """Reject non-integer or non-positive roster sizes before formatting codes."""
    with pytest.raises(ValueError, match="count"):
        kit.build_reader_ids(count)


@pytest.mark.parametrize("prefix", ["", " \t ", "P R", 7])
def test_build_reader_ids_rejects_invalid_prefixes(prefix: object) -> None:
    """Reject non-string, blank, or internally spaced prefixes."""
    with pytest.raises(ValueError, match="prefix"):
        kit.build_reader_ids(3, prefix=prefix)


def test_counterbalanced_template_and_guide(answer_keys: dict[str, dict]) -> None:
    """Check condition order, A/B assignment, and per-arm digests against the guide."""
    reader_ids = [" R01 ", "R02", "R03"]
    entries = kit.build_scores_template(reader_ids, answer_keys)
    expected = [
        ("R01", "amd_then_cataract", "amd", "sim_first", "A", "B"),
        ("R01", "amd_then_cataract", "cataract", "sim_first", "A", "B"),
        ("R02", "cataract_then_amd", "cataract", "enhanced_first", "B", "A"),
        ("R02", "cataract_then_amd", "amd", "enhanced_first", "B", "A"),
        ("R03", "amd_then_cataract", "amd", "sim_first", "A", "B"),
        ("R03", "amd_then_cataract", "cataract", "sim_first", "A", "B"),
    ]
    schedule_fields = ("reader_id", "condition_order", "condition", "order", "sim_form", "enhanced_form")
    assert [tuple(row[field] for field in schedule_fields) for row in entries] == expected

    guide = kit.render_proctor_guide(reader_ids, answer_keys, scores_filename="custom_template.json")
    guide_rows = [line for line in guide.splitlines() if line.startswith("| R")]
    expected_guide_rows = []
    for entry, (reader_id, condition_order, condition, order, _, _) in zip(entries, expected, strict=True):
        # Check that assigned filenames and digests correspond to the intended arm order.
        key = answer_keys[condition]
        schedule = key["schedules"][order]
        digests = {sheet["file"]: sheet["sha256"] for sheet in key["sheets"].values()}
        assert entry["chart_sha256"] == {
            "sim": digests[schedule["sim_sheet"]], "enhanced": digests[schedule["enhanced_sheet"]],
        }
        assert entry["smallest_sim_pt"] is None and entry["smallest_enhanced_pt"] is None
        assert entry["sim_status"] == entry["enhanced_status"] == "missing"
        assert entry["missing_reason"] == "not_yet_administered"
        assert entry["target_in_crop"] is True
        assert entry["display_setup"] == {
            "viewing_distance_cm": None, "screen_dpi": None, "zoom_percent": 100, "ambient_lux": None,
        }
        expected_guide_rows.append(
            f"| {reader_id} | {condition_order} | {condition} | {order} | "
            f"{schedule['first_sheet']} | {schedule['second_sheet']} |"
        )
    assert guide_rows == expected_guide_rows
    assert "3 counterbalanced readers" in guide
    assert "`custom_template.json`" in guide
    assert "100% actual pixel scale" in guide
    assert "{28, 24, 20, 16, 13, 10}" in guide
    assert "AMD is the primary endpoint. Cataract is descriptive." in guide
    assert "eval/legibility.py score --input reader_scores_filled.json --tier E2 --write-record" in guide


def test_single_condition_and_caller_order(answer_keys: dict[str, dict]) -> None:
    """Preserve the caller's ordering and label a one-condition session explicitly."""
    single = kit.build_scores_template(["R01", "R02"], answer_keys, conditions=("cataract",))
    assert [row["condition_order"] for row in single] == ["cataract_only", "cataract_only"]
    assert [row["order"] for row in single] == ["sim_first", "enhanced_first"]
    reverse = kit.build_scores_template(["R01", "R02"], answer_keys, conditions=("cataract", "amd"))
    assert [row["condition"] for row in reverse] == ["cataract", "amd", "amd", "cataract"]


@pytest.mark.parametrize("conditions", [(), "amd", b"amd", ("amd", "amd"), ("unknown",), (42,)])
def test_rejects_invalid_conditions(answer_keys: dict[str, dict], conditions: object) -> None:
    """Require a nonempty sequence of unique, supported condition names."""
    with pytest.raises(ValueError, match="conditions"):
        kit.build_scores_template(["R01"], answer_keys, conditions=conditions)


def test_rejects_missing_condition_and_reverse_schedule(answer_keys: dict[str, dict]) -> None:
    """Require both answer keys and both arm orders regardless of roster length."""
    with pytest.raises(ValueError, match="cataract answer key"):
        kit.build_scores_template(["R01"], {"amd": answer_keys["amd"]})
    del answer_keys["amd"]["schedules"]["enhanced_first"]
    with pytest.raises(ValueError, match="enhanced_first"):
        kit.build_scores_template(["R01"], answer_keys)


def test_rejects_unlisted_scheduled_sheet(answer_keys: dict[str, dict]) -> None:
    """Prevent a score row from referring to a file without an answer-key digest."""
    answer_keys["amd"]["schedules"]["sim_first"]["sim_sheet"] = "wrong.png"
    with pytest.raises(ValueError, match="sim_sheet"):
        kit.build_scores_template(["R01"], answer_keys)


@pytest.mark.parametrize(
    "options, error, message",
    [
        ({"reader_ids": ["R01", " R01 "]}, ValueError, "duplicate reader_id"),
        ({"preset_map": [("amd", "amd")]}, ValueError, "preset_map"),
        ({"preset_map": {"amd": "amd"}}, KeyError, "cataract"),
        ({"preset_map": {"amd": "amd", "cataract": "unknown"}}, KeyError, "unknown preset"),
        ({"simulate_version": "unknown"}, KeyError, "params_version"),
        ({"seed": -1}, ValueError, "seed"),
        ({"seed": True}, ValueError, "seed"),
    ],
)
def test_invalid_configuration_leaves_no_files(
    tmp_path: Path, options: dict, error: type[Exception], message: str,
) -> None:
    """Reject an invalid configuration before generating even the first condition."""
    out_dir = tmp_path / "kit"
    with pytest.raises(error, match=message):
        kit.prepare_legibility_kit(out_dir, **options)
    assert not out_dir.exists()


def test_output_cannot_write_into_project_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Check protection against a data destination using a synthetic project root."""
    monkeypatch.setattr(kit, "_REPO_ROOT", tmp_path)
    with pytest.raises(ValueError, match="data directory"):
        kit.prepare_legibility_kit(tmp_path / "data" / "kit")
    assert not (tmp_path / "data").exists()


def test_prepare_and_score_round_trip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Generate a default kit, verify every file, and score a synthetic completed copy."""
    monkeypatch.setattr(legibility, "_git_revision", lambda: "b" * 40)
    out_dir = tmp_path / "kit"
    summary = kit.prepare_legibility_kit(out_dir)
    assert summary == {
        "out_dir": str(out_dir), "conditions": ["amd", "cataract"],
        "reader_ids": [f"R{index:02d}" for index in range(1, 11)], "entry_count": 20,
        "template_path": str(out_dir / "reader_scores_template.json"),
        "guide_path": str(out_dir / "PROCTOR_GUIDE.md"),
        "manifest_path": str(out_dir / "kit_manifest.json"),
        "condition_dirs": {condition: str(out_dir / condition) for condition in ("amd", "cataract")},
        "template_audit_missing_pairs": 20,
    }
    assert {path.name for path in out_dir.iterdir()} == {
        "amd", "cataract", "reader_scores_template.json", "PROCTOR_GUIDE.md", "kit_manifest.json",
    }
    guide_text = (out_dir / "PROCTOR_GUIDE.md").read_text(encoding="utf-8")
    assert "10 counterbalanced readers" in guide_text

    # Verify relative manifest paths and hashes directly against the PNGs and answer keys.
    manifest = json.loads((out_dir / "kit_manifest.json").read_text(encoding="utf-8"))
    assert manifest["reader_count"] == 10 and manifest["entry_count"] == 20 and manifest["sheet_count"] == 8
    assert manifest["reader_ids"] == summary["reader_ids"] and manifest["conditions"] == summary["conditions"]
    assert manifest["template_audit_missing_pairs"] == 20
    for condition in manifest["conditions"]:
        chart_dir = out_dir / condition
        assert {path.name for path in chart_dir.iterdir()} == {*_CHARTS, "answer_key.json"}
        key = json.loads((chart_dir / "answer_key.json").read_text(encoding="utf-8"))
        assert {sheet["path"] for sheet in manifest["sheets"][condition]} == {
            f"{condition}/{filename}" for filename in _CHARTS
        }
        answer_digests = {sheet["file"]: sheet["sha256"] for sheet in key["sheets"].values()}
        for sheet in manifest["sheets"][condition]:
            chart_path = out_dir / sheet["path"]
            png_bytes = chart_path.read_bytes()
            assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
            assert sheet["sha256"] == answer_digests[chart_path.name] == sha256(png_bytes).hexdigest()

    # The untouched template passes the audit with all observations explicitly missing.
    template_text = (out_dir / "reader_scores_template.json").read_text(encoding="utf-8")
    assert template_text.startswith("[\n  {") and template_text.endswith("\n")
    entries = json.loads(template_text)
    initial = legibility.audit_legibility_scores(entries)["overall"]
    assert initial["missing_pairs"] == len(entries) == 20
    assert initial["completed_pairs"] == initial["unreadable_sim"] == initial["unreadable_enhanced"] == 0

    # Cycle through numeric and unreadable outcomes to exercise all completed-pair classifications.
    outcomes = [(24, 16), (None, None), (20, None), (None, 28), (13, 24)]
    for index, entry in enumerate(entries):
        sim_pt, enhanced_pt = outcomes[index % len(outcomes)]
        entry.update(
            smallest_sim_pt=sim_pt, smallest_enhanced_pt=enhanced_pt,
            sim_status="unreadable" if sim_pt is None else "read",
            enhanced_status="unreadable" if enhanced_pt is None else "read",
        )
        del entry["missing_reason"]
    audit = legibility.audit_legibility_scores(entries)
    assert [audit["overall"][key] for key in ("wins", "ties", "losses", "missing_pairs")] == [8, 4, 8, 0]

    # Write the synthetic scorer record only into the pytest temporary directory.
    filled = tmp_path / "reader_scores_filled.json"
    filled.write_text(json.dumps(entries), encoding="utf-8")
    results_dir = tmp_path / "records"
    assert legibility.main(
        [
            "score", "--input", str(filled),
            "--answer-key", str(out_dir / "amd" / "answer_key.json"),
            "--answer-key", str(out_dir / "cataract" / "answer_key.json"),
            "--tier", "E2", "--write-record",
        ],
        results_dir=results_dir,
    ) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["audit"] == audit
    record_path = Path(result["record_path"])
    assert record_path.parent == results_dir
    assert json.loads(record_path.read_text(encoding="utf-8"))["metrics"]["audit"] == audit


@pytest.mark.parametrize(
    "artifact", ["PROCTOR_GUIDE.md", "reader_scores_template.json", "kit_manifest.json",
                 "cataract/answer_key.json", *(f"cataract/{filename}" for filename in _CHARTS)],
)
def test_overwrite_guard_detects_each_artifact(tmp_path: Path, artifact: str) -> None:
    """Refuse an existing artifact even when the rest of the kit has yet to be generated."""
    out_dir = tmp_path / "kit"
    occupied = out_dir / artifact
    occupied.parent.mkdir(parents=True)
    occupied.write_bytes(b"original bytes")
    with pytest.raises(FileExistsError, match=occupied.name):
        kit.prepare_legibility_kit(out_dir)
    assert occupied.read_bytes() == b"original bytes"
    assert not (out_dir / "amd").exists()


def test_overwrite_replaces_existing_kit(tmp_path: Path) -> None:
    """Refresh artifacts only on an explicit overwrite and keep caller-selected presets."""
    out_dir = tmp_path / "kit"
    first = kit.prepare_legibility_kit(out_dir, reader_count=1, conditions=("amd",))
    key_path = out_dir / "amd" / "answer_key.json"
    first_key = json.loads(key_path.read_text(encoding="utf-8"))
    second = kit.prepare_legibility_kit(
        out_dir, reader_count=2, conditions=("amd",), preset_map={"amd": "cataract"}, seed=9, overwrite=True,
    )
    second_key = json.loads(key_path.read_text(encoding="utf-8"))
    assert first["entry_count"] == 1 and second["entry_count"] == 2
    assert first_key["preset"] == "amd" and second_key["preset"] == "cataract" and second_key["seed"] == 9
    assert first_key["sheets"]["form_a_sim"]["sha256"] != second_key["sheets"]["form_a_sim"]["sha256"]


def test_cli_emits_one_ascii_json_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Check CLI inputs, explicit-reader precedence, and generator stdout suppression."""
    out_dir = tmp_path / "kit"
    assert kit.main([
        "--out-dir", str(out_dir), "--readers", "4", "--reader-ids", "R07, R09",
        "--conditions", "cataract", "--simulate-version", "v1", "--seed", "7",
    ]) == 0
    captured = capsys.readouterr()
    assert captured.out.isascii() and not captured.err
    summary = json.loads(captured.out)
    assert summary["reader_ids"] == ["R07", "R09"]
    assert summary["conditions"] == ["cataract"] and summary["entry_count"] == 2
    paths = [summary["template_path"], summary["guide_path"], summary["manifest_path"]]
    assert all(Path(path).is_file() for path in paths)


@pytest.mark.parametrize(
    "args", [("--readers", "0"), ("--reader-ids", "R01,"), ("--conditions", "amd,amd"),
             ("--simulate-version", "unknown"), ("--seed", "-1")],
)
def test_cli_reports_invalid_options(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], args: tuple[str, ...],
) -> None:
    """Use argparse's non-zero exit and error stream for invalid kit configuration."""
    out_dir = tmp_path / "kit"
    with pytest.raises(SystemExit) as caught:
        kit.main(["--out-dir", str(out_dir), *args])
    assert caught.value.code != 0
    captured = capsys.readouterr()
    assert "error:" in captured.err and not captured.out
    assert not out_dir.exists()


def test_script_bootstraps_imports(tmp_path: Path) -> None:
    """Run the script by path from another directory with PYTHONPATH disabled by -I."""
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(_SCRIPT), "--help"],
        cwd=tmp_path, capture_output=True, text=True, check=True,
    )
    assert "--out-dir" in result.stdout and "--reader-ids" in result.stdout

"""Check tier guards and immutable record opt-in for the synthetic FPS benchmark."""

import json  # Parse the ASCII JSON summary.
import re  # Confirm the record ID uses the frozen Part C slug.
from unittest.mock import Mock  # Detect frame construction for invalid E2 options.

import pytest  # Parameterize E2 guard violations and isolate record paths.

from eval import bench_mode2_fps as bench, records  # Public benchmark and writer modules.

# Keep the end-to-end unit runs short while exercising the actual CPU benchmark.
SMALL_RUN = ["--preset", "cataract", "--width", "64", "--height", "48", "--frames", "2", "--warmup", "0"]
# Exact protocol boundaries, used for argument validation without a timed E2 run.
E2_ARGS = ["--tier", "E2", "--width", "1280", "--height", "720", "--frames", "300", "--warmup", "30"]


def test_default_run_is_stdout_only(tmp_path, monkeypatch, capsys):
    """A regular call produces E0 JSON and creates no result or working files."""
    monkeypatch.chdir(tmp_path)  # Also catch accidental writes to the working directory.
    monkeypatch.setattr(records, "DEFAULT_RESULTS_DIR", tmp_path / "default-records")
    destination = tmp_path / "override-records"  # Passing a directory does not opt into writing.
    assert bench.main(SMALL_RUN, results_dir=destination) == 0
    stdout = capsys.readouterr().out
    assert stdout.isascii()
    summary = json.loads(stdout)
    assert summary["tier"] == "E0"
    assert summary["record_id"] is None
    assert summary["record_id_reason"] == "--write-record not passed"
    assert summary["frame_shape"] == [48, 64, 3]
    assert set(summary["results"]) == {"cataract"}
    assert list(tmp_path.iterdir()) == []


# In each case the other three E2 inputs remain valid and only one value is changed.
@pytest.mark.parametrize(
    "override", [("--frames", "299"), ("--warmup", "29"), ("--width", "1279"), ("--height", "721")],
    ids=["few-frames", "few-warmups", "wrong-width", "wrong-height"],
)
def test_e2_rejects_wrong_parameters_before_frame_creation(tmp_path, monkeypatch, override):
    """Even without a record request, invalid E2 settings fail before timing."""
    build_frame = Mock(side_effect=AssertionError("invalid E2 settings reached frame construction"))
    monkeypatch.setattr(bench, "build_synthetic_frame", build_frame)
    arguments = E2_ARGS.copy()  # Replace only the option under test.
    option, value = override
    arguments[arguments.index(option) + 1] = value
    with pytest.raises(SystemExit) as caught:
        bench.main(arguments, results_dir=tmp_path)
    assert caught.value.code != 0
    build_frame.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_e2_accepts_protocol_boundary_and_larger_sample_counts():
    """E2 validates exact dimensions and treats sample counts as minimums."""
    boundary = bench.parse_args(E2_ARGS)
    assert (boundary.tier, boundary.frames, boundary.warmup, boundary.width, boundary.height) == (
        "E2", 300, 30, 1280, 720,
    )
    assert boundary.write_record is False
    more = bench.parse_args(["--tier", "E2", "--frames", "301", "--warmup", "31", "--write-record"])
    assert (more.frames, more.warmup, more.write_record) == (301, 31, True)


def test_tier_rejects_unrecognized_value():
    """Keep the public tier flag limited to the three protocol choices."""
    with pytest.raises(SystemExit) as caught:
        bench.parse_args(["--tier", "E3"])
    assert caught.value.code != 0


def test_write_record_round_trips_through_shared_writer(tmp_path, capsys):
    """Persist one valid Part C record and link it from the JSON summary."""
    destination = tmp_path / "\u6e2c\u8a66-results"  # Exercise ASCII-escaped output and a string path.
    arguments = [*SMALL_RUN, "--tier", "E1", "--write-record"]
    assert bench.main(arguments, results_dir=str(destination)) == 0
    stdout = capsys.readouterr().out
    assert stdout.isascii()
    summary = json.loads(stdout)
    record_id = summary["record_id"]
    assert re.fullmatch(r"[0-9]{8}T[0-9]{6}Z_C_mode2-fps-synthetic", record_id)
    path = destination / f"{record_id}.json"
    assert summary["record_path"] == str(path)
    assert list(destination.iterdir()) == [path]
    # Read with the public loader and check both the common schema and the benchmark values.
    record = records.load_record(path)
    records.validate_record(record)
    assert record["id"] == record_id
    assert record["part"] == "C"
    assert record["tier"] == summary["tier"] == "E1"
    assert record["runs"] == 1
    assert record["dataset"] == {"synthetic": True, "width": 64, "height": 48, "seed": 0}
    assert record["metrics"] == summary["results"]

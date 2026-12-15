"""Check tier guards and immutable record opt-in for the synthetic FPS benchmark."""

import json  # Parse the ASCII JSON summary.
import re  # Confirm the record ID uses the frozen Part C slug.
from dataclasses import asdict, replace  # Compare effective settings against named presets.
from unittest.mock import Mock  # Detect frame construction for invalid E2 options.

import numpy as np  # Build a small BGR uint8 frame for direct benchmark calls.
import pytest  # Parameterize E2 guard violations and isolate record paths.

from eval import bench_mode2_fps as bench, records  # Public benchmark and writer modules.
from findsee.mode2.presets import get_preset  # Read the frozen base for each variant.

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


def test_benchmark_preset_accepts_override_under_an_unregistered_label():
    """Use the supplied Preset and return its config with the caller's result label."""
    frame = np.zeros((8, 12, 3), dtype=np.uint8)  # Valid non-square BGR frame.
    base = get_preset("amd")  # Snapshot the named base before benchmarking.
    override = replace(base, name="target", denoise="none", zoom=1.0)
    result = bench.benchmark_preset(frame, "amd:trial", warmup=1, frames=2, preset_override=override)
    assert result["preset"] == "amd:trial"  # The result label and the preset name may differ.
    assert result["preset_config"] == asdict(override)
    assert {"median_ms", "p90_ms", "fps"} <= set(result)
    assert result["median_ms"] >= 0 and result["p90_ms"] >= 0  # Do not assert wall-clock timing.
    assert get_preset("amd") == base  # A comparison must leave the registered preset intact.


# Exercise both invalid override inputs independently of the named-preset lookup.
@pytest.mark.parametrize(
    "label,override,error",
    [
        ("amd", {"denoise": "none"}, TypeError),
        ("", get_preset("amd"), ValueError),
        ("  ", get_preset("amd"), ValueError),
        (1, get_preset("amd"), ValueError),
    ],
)
def test_benchmark_preset_rejects_invalid_override_and_label(label, override, error):
    """Require a Preset override together with a nonblank string label."""
    frame = np.zeros((8, 8, 3), dtype=np.uint8)  # Keep all other arguments valid.
    with pytest.raises(error):
        bench.benchmark_preset(frame, label, warmup=0, frames=1, preset_override=override)


@pytest.mark.parametrize("methods", ["", " ", "none,none", "none,unknown", "none,,median"])
def test_fps_cli_rejects_invalid_sweep_before_frame_build(tmp_path, monkeypatch, methods):
    """Reject empty, duplicate, or invalid denoiser lists before allocating a frame."""
    build_frame = Mock(side_effect=AssertionError("invalid sweep reached frame construction"))
    monkeypatch.setattr(bench, "build_synthetic_frame", build_frame)
    with pytest.raises(SystemExit) as caught:
        bench.main([*SMALL_RUN, "--denoisers", methods], results_dir=tmp_path)
    assert caught.value.code != 0  # Match a parser failure without pinning its error text.
    build_frame.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_fps_cli_sweep_records_each_target_and_denoiser(tmp_path, capsys):
    """Time every requested variant and record the effective settings and sweep slug."""
    arguments = SMALL_RUN[2:]  # Remove the explicit preset to exercise the default target selection.
    assert bench.main(arguments, results_dir=tmp_path) == 0
    default_report = json.loads(capsys.readouterr().out)  # Read the unchanged default target keys.
    targets = default_report["results"]
    assert targets and "denoisers" not in default_report
    assert list(tmp_path.iterdir()) == []

    methods = ["none", "nlm"]  # Preserve this CLI order in the summary and record configuration.
    assert bench.main([*arguments, "--denoisers", ",".join(methods), "--write-record"], results_dir=tmp_path) == 0
    stdout = capsys.readouterr().out  # Include the record ID and path in ASCII JSON.
    assert stdout.isascii()
    report = json.loads(stdout)
    assert report["denoisers"] == methods
    expected = {
        f"{target}:{method}": asdict(replace(get_preset(target), denoise=method))
        for target in targets for method in methods
    }  # Every pair changes only the denoiser field from its named base.
    assert {key: result["preset_config"] for key, result in report["results"].items()} == expected
    record_id = report["record_id"]  # Separate denoiser runs from the default synthetic bench.
    assert record_id.endswith("_C_mode2-fps-denoisers")
    path = tmp_path / f"{record_id}.json"  # There should be only the opted-in record.
    assert list(tmp_path.iterdir()) == [path]
    saved = records.load_record(path)
    assert saved["config"]["denoisers"] == methods
    assert saved["metrics"] == report["results"]


@pytest.mark.parametrize("dirty_rev", ["0123456+dirty", "unknown"])
def test_e2_fps_cli_refuses_dirty_or_unknown_commit_before_frame_build(
    tmp_path, monkeypatch, dirty_rev
):
    """Confirmatory E2 FPS benchmark writes fail fast on uncommitted or unknown git state."""
    build_frame = Mock(side_effect=AssertionError("dirty E2 reached frame construction"))
    monkeypatch.setattr(bench, "build_synthetic_frame", build_frame)
    monkeypatch.setattr(bench, "_git_revision", lambda: dirty_rev)
    with pytest.raises(SystemExit) as caught:
        bench.main([*E2_ARGS, "--write-record"], results_dir=tmp_path)
    assert caught.value.code != 0
    build_frame.assert_not_called()


def test_fps_stage_breakdown_opt_in_default_vs_enabled(tmp_path, capsys):
    """Default FPS benchmark omits stage_breakdown; --stage-breakdown adds per-stage metrics."""
    import math

    frame = np.full((32, 48, 3), 120, dtype=np.uint8)
    plain = bench.benchmark_preset(frame, "amd", warmup=0, frames=2)
    assert "stage_breakdown" not in plain

    with pytest.raises(TypeError):
        bench.benchmark_preset(frame, "amd", warmup=0, frames=1, stage_breakdown="yes")

    detailed = bench.benchmark_preset(frame, "amd", warmup=0, frames=2, stage_breakdown=True)
    breakdown = detailed["stage_breakdown"]
    expected_stages = {"validate_copy", "crop", "denoise", "clahe", "upscale", "unsharp", "display"}
    assert set(breakdown["stages"]) == expected_stages
    assert math.isfinite(breakdown["sum_stage_medians_ms"]) and breakdown["sum_stage_medians_ms"] >= 0.0
    assert math.isfinite(breakdown["instrumented_median_ms"]) and breakdown["instrumented_median_ms"] >= 0.0
    for stage_stats in breakdown["stages"].values():
        assert {"median_ms", "p90_ms", "share"} <= set(stage_stats)
        assert all(math.isfinite(stage_stats[k]) and stage_stats[k] >= 0.0 for k in ("median_ms", "p90_ms", "share"))

    # CLI default run omits stage_breakdown; --stage-breakdown includes it and records config flag.
    assert bench.main(SMALL_RUN, results_dir=tmp_path) == 0
    default_out = json.loads(capsys.readouterr().out)
    assert "stage_breakdown" not in default_out["results"]["cataract"]
    assert list(tmp_path.iterdir()) == []

    assert bench.main([*SMALL_RUN, "--stage-breakdown", "--write-record"], results_dir=tmp_path) == 0
    detailed_out = json.loads(capsys.readouterr().out)
    assert set(detailed_out["results"]["cataract"]["stage_breakdown"]["stages"]) == expected_stages
    saved_path = tmp_path / f"{detailed_out['record_id']}.json"
    saved = records.load_record(saved_path)
    assert saved["config"]["stage_breakdown"] is True
    assert set(saved["metrics"]["cataract"]["stage_breakdown"]["stages"]) == expected_stages
    assert list(tmp_path.iterdir()) == [saved_path]

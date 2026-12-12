"""Check the frozen camera benchmark contract using synthetic frames and time."""

import json  # Parse CLI JSON and opted-in records.
from collections import UserDict  # Exercise the Mapping API with a non-dict input.
from dataclasses import replace  # Build alternate settings without mutating a named preset.
from pathlib import Path  # Compare record paths without separator assumptions.
from unittest.mock import Mock  # Emulate capture handles, clock calls, and camera opening.

import numpy as np  # Supply valid synthetic BGR frames.
import pytest  # Isolate writes and parameterize contract boundaries.

from eval import bench_mode2_camera as bench, records  # Benchmark and shared record API.
from findsee import mode2  # Also expose the package-level alias for the enhancement spy.
from findsee.mode2 import live, pipeline  # Observe public camera and enhancement calls.
from findsee.mode2.presets import get_preset  # Select baselines for override tests.

# Tiny 4:3 BGR uint8 frame. The requested bounds halve both dimensions exactly.
FRAME = np.full((48, 64, 3), 128, dtype=np.uint8)
# The minimum E2 sample sizes and protocol's exact requested dimensions.
E2_ARGS = ["--tier", "E2", "--width", "1280", "--height", "720", "--frames", "300", "--warmup", "30"]


def test_camera_benchmark_exports():
    """Expose the frozen entry points and default mode order."""
    assert set(bench.__all__) == {"DEFAULT_MODES", "benchmark_camera_stream", "main"}
    assert bench.DEFAULT_MODES == ("raw", "cataract", "amd")


@pytest.mark.parametrize("cap_to_requested,draw_overlay", [(True, True), (False, False)])
def test_camera_benchmark_times_and_sizes(cap_to_requested, draw_overlay):
    """Warm-ups read without timing, raw times the loop, and cataract also times enhancement."""
    events = []  # Capture the relative order of reads and time samples.
    # Two equal loop durations per mode make the median and p90 independent of percentile convention.
    ticks = iter((0.0, 0.125, 1.0, 1.125, 2.0, 2.0625, 2.125, 2.25, 3.0, 3.0625, 3.125, 3.25))

    def read():
        """Return a fresh synthetic frame as a camera would."""
        events.append("read")  # Distinguish acquisition from timing in the event sequence.
        return True, FRAME.copy()  # Fresh pixels for each pipeline invocation.

    def clock():
        """Consume exactly one time in seconds per timing event."""
        events.append("clock")  # An unexpected extra sample also exhausts the iterator.
        return next(ticks)

    capture = Mock()  # Only a read-capable handle is needed by the direct benchmark.
    capture.read.side_effect = read
    summary = bench.benchmark_camera_stream(
        capture, modes=("raw", "cataract"), warmup=1, frames=2,
        max_width=32, max_height=24, cap_to_requested=cap_to_requested,
        draw_overlay=draw_overlay, clock=clock,
    )
    raw_iteration = ["clock", "read", "clock"]  # Loop timer brackets acquisition and processing.
    enhanced_iteration = ["clock", "read", "clock", "clock", "clock"]  # Includes enhancement timing.
    assert events == ["read", *(raw_iteration * 2), "read", *(enhanced_iteration * 2)]
    assert next(ticks, None) is None  # All 12 timestamps were consumed, even with overlay enabled.

    dimensions = [32, 24] if cap_to_requested else [64, 48]  # Metrics store [width, height].
    assert summary["capture_size"] == [64, 48] and summary["process_size"] == dimensions
    assert summary["total_frames"] == 4  # Count timed frames only, across both modes.
    assert summary["cap_to_requested"] is cap_to_requested
    assert summary["draw_overlay"] is draw_overlay
    assert summary["modes"] == {
        "raw": {
            "mode": "raw", "frames": 2, "loop_n": 2, "loop_median_ms": 125.0,
            "loop_p90_ms": 125.0, "loop_fps": 8.0, "enhance_median_ms": None,
            "enhance_p90_ms": None, "capture_size": [64, 48], "process_size": dimensions,
        },
        "cataract": {
            "mode": "cataract", "frames": 2, "loop_n": 2, "loop_median_ms": 250.0,
            "loop_p90_ms": 250.0, "loop_fps": 4.0, "enhance_median_ms": 62.5,
            "enhance_p90_ms": 62.5, "capture_size": [64, 48], "process_size": dimensions,
        },
    }  # Assert only the frozen metrics with identical timed samples within each mode.


def test_zero_loop_duration_has_no_fps():
    """A clock with no elapsed time yields a missing FPS value."""
    capture = Mock()  # Reuse a valid frame without opening a camera.
    capture.read.return_value = (True, FRAME.copy())
    clock = Mock(return_value=1.0)  # Zero elapsed seconds across the single raw frame.
    summary = bench.benchmark_camera_stream(capture, modes=("raw",), warmup=0, frames=1, clock=clock)
    assert clock.call_count == 2  # Start and end of the raw loop only.
    assert summary["modes"]["raw"]["loop_fps"] is None


# Exercise both camera failure signals during both phases of the loop.
@pytest.mark.parametrize("failed_read", [(False, FRAME), (True, None)], ids=["false-flag", "missing-frame"])
@pytest.mark.parametrize("warmup", [0, 1], ids=["timed", "warmup"])
def test_failed_read_raises_immediately(warmup, failed_read):
    """Neither a false read status nor an absent frame triggers another read."""
    capture = Mock()  # A second read would succeed and expose a silently retried operation.
    capture.read.side_effect = [failed_read, (True, FRAME.copy())]
    clock = Mock(return_value=0.0)  # Only a timed iteration samples its starting timestamp.
    with pytest.raises(RuntimeError):
        bench.benchmark_camera_stream(capture, modes=("raw",), frames=1, warmup=warmup, clock=clock)
    capture.read.assert_called_once_with()
    assert clock.call_count == (0 if warmup else 1)


# Each invalid option fails before acquisition. Bool is invalid where an int is required.
@pytest.mark.parametrize(
    "options,error",
    [
        ({"modes": "raw"}, ValueError), ({"modes": b"raw"}, ValueError),
        ({"modes": bytearray(b"raw")}, ValueError), ({"modes": ()}, ValueError),
        ({"modes": ("raw", "raw")}, ValueError), ({"modes": ("unknown",)}, ValueError),
        ({"warmup": -1}, ValueError), ({"warmup": False}, ValueError),
        ({"frames": 0}, ValueError), ({"frames": True}, ValueError),
        ({"max_width": 7}, ValueError), ({"max_height": 7}, ValueError),
        ({"cap_to_requested": 1}, TypeError), ({"draw_overlay": 0}, TypeError),
    ],
)
def test_invalid_stream_options_fail_before_capture(options, error):
    """Reject invalid size, sample, mode, and flag inputs before reading frames."""
    capture = Mock()  # Observe whether validation touched the capture.
    clock = Mock()  # Validation also needs no timing samples.
    with pytest.raises(error):
        bench.benchmark_camera_stream(capture, clock=clock, **options)
    assert capture.mock_calls == []
    clock.assert_not_called()


@pytest.fixture
def fake_camera(monkeypatch, tmp_path):
    """Provide camera spies and keep any default result writes in a temporary directory."""
    capture = Mock()  # OpenCV-like object with read and release calls.
    capture.read.side_effect = lambda: (True, FRAME.copy())  # Fresh BGR frame each time.
    open_camera = Mock(spec=live.open_camera, return_value=(capture, (64, 48)))  # Handle and negotiated size.
    monkeypatch.setattr(live, "open_camera", open_camera)
    monkeypatch.setattr(bench, "open_camera", open_camera, raising=False)
    monkeypatch.setattr(records, "DEFAULT_RESULTS_DIR", tmp_path / "default-records")
    return open_camera, capture


def test_default_cli_writes_no_files(tmp_path, monkeypatch, capsys, fake_camera):
    """Passing a result directory alone leaves both result paths and the current directory empty."""
    open_camera, capture = fake_camera  # Capture can also verify release on success.
    monkeypatch.chdir(tmp_path)
    result_dir = tmp_path / "explicit-records"  # Directory stays absent unless explicitly requested.
    args = ["--modes", "raw", "--frames", "1", "--warmup", "0", "--no-cap", "--no-overlay"]
    assert bench.main(args, results_dir=result_dir) == 0
    stdout = capsys.readouterr().out  # Stdout is ASCII JSON even without a saved run.
    assert stdout.isascii()
    report = json.loads(stdout)
    assert report["record_id"] is None
    assert report["record_id_reason"] == "--write-record not passed"
    open_camera.assert_called_once_with(0, 1280, 720)  # Camera index and requested dimensions default together.
    capture.read.assert_called_once_with()
    capture.release.assert_called_once_with()
    assert list(tmp_path.iterdir()) == []


def test_camera_override_keeps_frozen_export_order():
    """Preserve the original three public names in their declared order."""
    assert bench.__all__ == ["DEFAULT_MODES", "benchmark_camera_stream", "main"]


# Invalid override entries are rejected even when the requested mode would skip enhancement.
@pytest.mark.parametrize(
    "overrides,error",
    [
        ([], TypeError), ({"": get_preset("amd")}, ValueError),
        ({"   ": get_preset("amd")}, ValueError), ({1: get_preset("amd")}, ValueError),
        ({"raw": get_preset("amd")}, ValueError), ({"amd": "amd"}, TypeError),
    ],
)
def test_camera_rejects_invalid_preset_overrides_before_capture(overrides, error):
    """Check the whole mapping before reading from the camera or timing a frame."""
    capture = Mock()  # Any call indicates the benchmark started too early.
    clock = Mock()  # Invalid input needs no timing sample.
    with pytest.raises(error):
        bench.benchmark_camera_stream(capture, modes=("raw",), clock=clock, preset_overrides=overrides)
    assert capture.mock_calls == []
    clock.assert_not_called()


def test_camera_overrides_take_precedence_and_add_an_unregistered_mode(monkeypatch):
    """Use overrides in both loop phases while preserving the clock and metrics contract."""
    base = get_preset("cataract")  # Leave the registered cataract settings untouched.
    named = replace(base, denoise="none")  # Prefer the override even though the key is registered.
    custom = replace(get_preset("amd"), name="custom", zoom=1.0)
    overrides = UserDict({"cataract": named, "custom-speed": custom})  # A Mapping, independent of Preset.name.
    capture = Mock()  # Synthetic frame source with the existing capture interface.
    capture.read.side_effect = lambda: (True, FRAME.copy())
    clock = Mock(side_effect=[0.0, 0.125, 1.0, 1.0625, 1.125, 1.25, 2.0, 2.0625, 2.125, 2.25])
    # Spy on the public enhancer whether accessed through its module or an imported alias.
    enhance = Mock(wraps=pipeline.enhance)
    monkeypatch.setattr(pipeline, "enhance", enhance)
    monkeypatch.setattr(mode2, "enhance", enhance)
    monkeypatch.setattr(bench, "enhance", enhance, raising=False)
    modes = ("raw", "cataract", "custom-speed")  # Mix raw, replaced, and custom labels.
    result = bench.benchmark_camera_stream(
        capture, modes=modes, warmup=1, frames=1, draw_overlay=False, clock=clock, preset_overrides=overrides,
    )
    assert capture.read.call_count == 6  # One warmup and one timed frame per mode.
    assert clock.call_count == 10  # Two raw and four enhanced timestamps per timed frame.
    assert [call.args[1] for call in enhance.call_args_list] == [named, named, custom, custom]
    assert get_preset("cataract") == base
    mode_stats = result["modes"]  # Every row keeps the original schema, including the custom mode.
    assert set(mode_stats) == set(modes)
    assert mode_stats["raw"]["enhance_median_ms"] is None
    for label in modes[1:]:
        assert mode_stats[label] == {
            "mode": label, "frames": 1, "loop_n": 1, "loop_median_ms": 250.0,
            "loop_p90_ms": 250.0, "loop_fps": 4.0, "enhance_median_ms": 62.5,
            "enhance_p90_ms": 62.5, "capture_size": [64, 48], "process_size": [64, 48],
        }


@pytest.mark.parametrize("modes,method", [("raw", "median"), ("cataract", "unknown")])
def test_camera_cli_rejects_unusable_denoise_before_opening(tmp_path, fake_camera, modes, method):
    """Reject a raw-only override and an unrecognized denoiser before camera acquisition."""
    open_camera, capture = fake_camera  # Any call would cross the validation boundary.
    args = ["--modes", modes, "--denoise", method, "--write-record"]
    with pytest.raises(SystemExit) as caught:
        bench.main(args, results_dir=tmp_path)
    assert caught.value.code != 0  # Error wording is unspecified.
    open_camera.assert_not_called()
    assert capture.mock_calls == [] and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("write_record", [False, True])
def test_camera_cli_denoise_targets_only_enhanced_modes(tmp_path, monkeypatch, capsys, fake_camera, write_record):
    """Apply one denoiser to every enhanced mode and include it in opted-in records."""
    monkeypatch.chdir(tmp_path)  # Catch output placed in the current directory.
    _open_camera, capture = fake_camera  # Test the CLI without acquiring a physical device.
    benchmark = Mock(wraps=bench.benchmark_camera_stream)  # Observe the public benchmark call.
    monkeypatch.setattr(bench, "benchmark_camera_stream", benchmark)
    args = ["--modes", "raw,cataract,amd", "--frames", "1", "--warmup", "0", "--no-overlay", "--denoise", "none"]
    if write_record:
        args.append("--write-record")  # Disk persistence stays opt-in.
    assert bench.main(args, results_dir=tmp_path) == 0
    benchmark.assert_called_once()
    assert benchmark.call_args.kwargs["preset_overrides"] == {
        name: replace(get_preset(name), denoise="none") for name in ("cataract", "amd")
    }  # The raw mode has no enhancement preset.
    stdout = capsys.readouterr().out  # Both CLI routes print a single ASCII JSON report.
    assert stdout.isascii()
    report = json.loads(stdout)
    assert report["denoise_override"] == "none"
    assert set(report["modes"]) == {"raw", "cataract", "amd"}
    capture.release.assert_called_once_with()
    if write_record:
        record_id = report["record_id"]  # The slug identifies the fixed denoiser.
        assert record_id.endswith("_C_mode2-camera-bench-none")
        path = tmp_path / f"{record_id}.json"
        assert list(tmp_path.iterdir()) == [path]
        saved = records.load_record(path)
        assert saved["config"]["denoise_override"] == "none" and saved["metrics"] == report["modes"]
    else:
        assert report["record_id"] is None and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("option,value", [("--frames", "299"), ("--warmup", "29"),
                                           ("--width", "1279"), ("--height", "721")])
def test_invalid_e2_cli_exits_before_camera(tmp_path, fake_camera, option, value):
    """Each E2 limit is enforced before acquisition, even with an explicit record request."""
    open_camera, _capture = fake_camera  # Validation should stop at argument parsing.
    args = [*E2_ARGS, "--write-record"]  # Leave the other three E2 values at the valid boundaries.
    args[args.index(option) + 1] = value
    with pytest.raises(SystemExit) as caught:
        bench.main(args, results_dir=tmp_path)
    assert caught.value.code != 0
    open_camera.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_valid_e2_cli_can_write_one_shared_record(tmp_path, monkeypatch, capsys, fake_camera):
    """The protocol boundaries permit opt-in persistence when the checkout is clean."""
    # Mock clean HEAD revision because unit tests may run while working tree changes are staged.
    monkeypatch.setattr(bench, "_git_revision", lambda: "a" * 40)
    open_camera, capture = fake_camera  # Run the full raw benchmark on synthetic camera reads.
    args = [*E2_ARGS, "--camera-index", "2", "--modes", "raw", "--no-overlay", "--write-record"]
    assert bench.main(args, results_dir=str(tmp_path)) == 0
    stdout = capsys.readouterr().out  # Report the record even when results_dir is supplied as str.
    assert stdout.isascii()
    report = json.loads(stdout)
    record_id = report["record_id"]  # The shared ID format includes the part and slug.
    assert record_id.endswith("_C_mode2-camera-bench")
    record_path = Path(report["record_path"])  # CLI reports the actual record location.
    assert list(tmp_path.iterdir()) == [record_path]  # No frames or other files are written.
    assert record_path == tmp_path / f"{record_id}.json"
    record = records.load_record(record_path)
    assert (record["id"], record["part"], record["tier"], record["runs"]) == (record_id, "C", "E2", 1)
    assert record["git_commit"] == "a" * 40
    assert set(record["metrics"]) == {"raw"}
    assert record["metrics"]["raw"]["frames"] == record["metrics"]["raw"]["loop_n"] == 300
    open_camera.assert_called_once_with(2, 1280, 720)
    assert capture.read.call_count == 330  # Includes 30 untimed reads.
    capture.release.assert_called_once_with()


@pytest.mark.parametrize("dirty_rev", ["0123456+dirty", "unknown"])
def test_e2_cli_refuses_dirty_or_unknown_commit_before_opening_camera(
    tmp_path, monkeypatch, fake_camera, dirty_rev
):
    """Confirmatory E2 camera writes fail before touching the camera if git tree is dirty or unknown."""
    open_camera, _capture = fake_camera
    monkeypatch.setattr(bench, "_git_revision", lambda: dirty_rev)
    args = [*E2_ARGS, "--modes", "raw", "--write-record"]
    with pytest.raises(SystemExit) as caught:
        bench.main(args, results_dir=tmp_path)
    assert caught.value.code != 0
    open_camera.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_cli_releases_camera_on_read_failure(tmp_path, fake_camera):
    """A benchmark read failure still releases the opened camera and writes no record."""
    _open_camera, capture = fake_camera  # Override the fake's first acquisition result.
    capture.read.side_effect = [(False, None)]
    args = ["--modes", "raw", "--frames", "1", "--warmup", "0", "--write-record"]
    # The CLI's failure presentation is unspecified. Require a failed invocation and release.
    try:
        status = bench.main(args, results_dir=tmp_path)
    except RuntimeError:
        pass  # The read error may propagate directly through main.
    except SystemExit as caught:
        assert caught.code != 0
    else:
        assert status != 0  # An integer status must likewise indicate failure.
    capture.release.assert_called_once_with()
    assert list(tmp_path.iterdir()) == []


def test_camera_stage_breakdown_opt_in_preserves_exports_and_records_stage_metrics(
    tmp_path, capsys, fake_camera
):
    """Default camera bench omits stage_breakdown; stage_breakdown=True exposes 4 loop stages."""
    assert bench.__all__ == ["DEFAULT_MODES", "benchmark_camera_stream", "main"]

    capture = Mock()
    capture.read.side_effect = lambda: (True, FRAME.copy())

    with pytest.raises(TypeError):
        bench.benchmark_camera_stream(capture, modes=("raw",), warmup=0, frames=1, stage_breakdown=1)

    summary = bench.benchmark_camera_stream(
        capture,
        modes=("raw", "cataract"),
        warmup=1,
        frames=2,
        max_width=32,
        max_height=24,
        cap_to_requested=True,
        draw_overlay=True,
        stage_breakdown=True,
    )
    raw_bd = summary["modes"]["raw"]["stage_breakdown"]
    cat_bd = summary["modes"]["cataract"]["stage_breakdown"]
    assert set(raw_bd) == {"read_ms", "fit_ms", "enhance_ms", "overlay_ms"}
    assert raw_bd["enhance_ms"] is None
    assert {"median_ms", "p90_ms"} <= set(raw_bd["read_ms"])
    assert {"median_ms", "p90_ms"} <= set(raw_bd["fit_ms"])
    assert {"median_ms", "p90_ms"} <= set(raw_bd["overlay_ms"])
    assert {"median_ms", "p90_ms"} <= set(cat_bd["enhance_ms"])

    summary_no_overlay = bench.benchmark_camera_stream(
        capture,
        modes=("cataract",),
        warmup=0,
        frames=1,
        draw_overlay=False,
        stage_breakdown=True,
    )
    assert summary_no_overlay["modes"]["cataract"]["stage_breakdown"]["overlay_ms"] is None

    # CLI --stage-breakdown records config flag and stage breakdown without affecting default schema.
    _open_camera, _cam = fake_camera
    args = ["--modes", "raw,cataract", "--frames", "1", "--warmup", "0", "--stage-breakdown", "--write-record"]
    assert bench.main(args, results_dir=tmp_path) == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert set(cli_out["modes"]["cataract"]["stage_breakdown"]) == {"read_ms", "fit_ms", "enhance_ms", "overlay_ms"}
    saved = records.load_record(tmp_path / f"{cli_out['record_id']}.json")
    assert saved["config"]["stage_breakdown"] is True

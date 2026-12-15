"""Synthetic Mode 2 CPU timing (tier E0) for CI, with same-runner A/B regression analysis.

Three uses:

* ``python ci/cpu.py --profile quick|standard`` - run the repository's own benchmark CLI
  (``eval/bench_mode2_fps.py``, 1280x720 synthetic frame, every preset) once and print its JSON report
  plus a ``ci`` provenance block.
* ``python ci/cpu.py --profile quick --baseline-tree DIR [--rounds 3] [--threshold 10]`` - A/B: time
  the candidate (this checkout) and a baseline source tree DIR on the SAME runner, alternating the order
  each round, and report per-preset percentage changes. A preset whose median latency is worse by more
  than the threshold in EVERY round is listed under ``regressions``. Hosted runners are noisy shared
  VMs, so this is informational (E0): it warns, it never fails a build.
* ``python ci/cpu.py --compare NEW.json BASE.json`` - offline comparison of two single reports; refuses
  (exit 1, reason printed) unless hardware, versions, benchmark code, inputs and profile all match.

``--summarize FILE`` appends a Markdown table for FILE to ``$GITHUB_STEP_SUMMARY``. Nothing is downloaded,
no camera is opened and no result record is written (records need the protocol's E1/E2 path).
"""

import argparse
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # Candidate repository root (this file is ci/cpu.py).
BENCH = Path("eval") / "bench_mode2_fps.py"  # Benchmark CLI, relative to a source tree root.
# Report fields that must be identical for two measurements to be comparable.
FIELDS = (
    "frame_shape", "frames", "warmup", "machine", "cpu_count", "python_version",
    "numpy_version", "cv2_version", "cv2_num_threads", "platform",
)
# ci-block fields that must also match (same runner type, CPU model, profile, execution and benchmark code).
CI_FIELDS = ("runner", "cpu", "profile", "execution", "protocol")
METRICS = ("median_ms", "p90_ms", "fps")  # Per-preset timing metrics (ms per frame; frames per second).
PROFILES = {"quick": (10, 2), "standard": (100, 10)}  # Profile -> (timed frames, warm-up frames) per preset.


def check(report: dict) -> None:
    """Raise ValueError unless ``report`` is a synthetic E0 report with positive finite timings for >= 2 presets."""
    if report.get("tier") != "E0" or report.get("synthetic") is not True:
        raise ValueError("Expected only synthetic E0 results")
    if set(FIELDS) - report.keys() or len(report.get("results", {})) < 2:
        raise ValueError("Missing hardware metadata or preset results")
    for row in report["results"].values():
        for key in METRICS:
            value = row.get(key)
            # bool is an int subclass; reject it explicitly along with None, NaN, inf and non-positive values.
            if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid {key}")


def cpu_name() -> str:
    """Return the processor model string of this host, or "unknown" (named hardware only, no host names)."""
    info = Path("/proc/cpuinfo")  # Linux (x86_64 "model name"; some arm64 kernels give "Hardware").
    if info.is_file():
        lines = info.read_text(encoding="utf-8", errors="replace").splitlines()
        for line in lines:
            if line.startswith(("model name", "Hardware")) and ":" in line:
                return line.split(":", 1)[1].strip()
        # Many arm64 kernels (GitHub's ubuntu-24.04-arm, the arm64 container) give no model name, only the
        # ARM "CPU implementer" and "CPU part" codes; together they identify the core design (e.g. 0x41/0xd0c
        # = Arm Neoverse N1), which is enough to keep comparisons on the same hardware.
        codes = {}
        for line in lines:
            key, _, value = line.partition(":")
            if key.strip() in ("CPU implementer", "CPU part") and key.strip() not in codes:
                codes[key.strip()] = value.strip()
        if len(codes) == 2:
            return f"arm64 implementer {codes['CPU implementer']} part {codes['CPU part']}"
    if sys.platform == "darwin":
        try:  # macOS: Apple M-series and Intel both report a brand string.
            return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                  text=True, check=True, timeout=10).stdout.strip() or "unknown"
        except (OSError, subprocess.SubprocessError):
            return "unknown"
    if sys.platform == "win32":
        try:  # Windows: the marketing name is in the registry (platform.processor() is only the family).
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                 r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    return platform.processor() or "unknown"


def measure(profile: str, execution: str, source: Path = ROOT, revision_env: str = "FINDSEE_REVISION") -> dict:
    """Run the benchmark CLI of source tree ``source`` once and return its checked report plus a ``ci`` block.

    The candidate interpreter and packages are used for both trees, so an A/B isolates code changes
    (Mode 2 pipeline and benchmark), not dependency changes. ``revision_env`` names the environment variable
    holding the commit under test (unset -> "unrecorded").
    """
    frames, warmup = PROFILES[profile]
    command = [
        sys.executable, "-m", "eval.bench_mode2_fps", "--preset", "both",
        "--width", "1280", "--height", "720", "--frames", str(frames),
        "--warmup", str(warmup), "--tier", "E0",
    ]
    # Import the tree's own findsee (src/) and eval/ packages; same convention on Windows and POSIX.
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(source / "src"), str(source)])
    # stdout carries only the CLI's JSON; its stderr (warnings) passes through to the CI log. 15 min cap.
    result = subprocess.run(command, cwd=source, env=env, stdout=subprocess.PIPE, check=True, timeout=900)
    report = json.loads(result.stdout)
    check(report)
    if (report["frames"], report["warmup"], report["frame_shape"]) != (frames, warmup, [720, 1280, 3]):
        raise ValueError("Unexpected benchmark input")
    report["ci"] = {
        "revision": os.environ.get(revision_env, "unrecorded"),  # Commit SHA under test.
        "runner": os.environ.get("FINDSEE_RUNNER", "local"),  # Hosted runner label, or "local".
        "cpu": cpu_name(),  # Processor model string.
        "profile": profile,
        "execution": execution,  # "native" (runner OS) or "container" (Linux image).
        # Hash of the benchmark source: different timing code means incomparable numbers.
        "protocol": hashlib.sha256((source / BENCH).read_bytes()).hexdigest(),
    }
    return report


def _provenance(report: dict) -> None:
    """Raise ValueError unless ``report`` carries the ``ci`` provenance block added by measure()."""
    block = report.get("ci")
    if not isinstance(block, dict) or set(CI_FIELDS) - block.keys():
        raise ValueError("Missing ci provenance block")
    # A revision label must be present (local runs say "unrecorded"); an absent one is unknown provenance.
    if not isinstance(block.get("revision"), str) or not block["revision"]:
        raise ValueError("Missing revision in the ci provenance block")
    # Every preset must report its effective settings, or a workload change could go unnoticed.
    if any(not isinstance(row.get("preset_config"), dict) for row in report["results"].values()):
        raise ValueError("Missing preset_config (effective preset settings)")


def _configs(report: dict) -> dict:
    """Return {preset: effective preset settings} (the benchmark's ``preset_config``; {} if absent)."""
    return {name: row.get("preset_config") for name, row in report["results"].items()}


def _same_setup(current: dict, previous: dict) -> None:
    """Raise ValueError unless both checked reports share hardware, versions, inputs, profile and code hash."""
    for key in FIELDS:
        if previous[key] != current[key]:
            raise ValueError(f"Baseline differs in {key}")
    for key in CI_FIELDS:
        if previous["ci"][key] != current["ci"][key]:
            raise ValueError(f"Baseline differs in {key}")
    if current["ci"]["cpu"] == "unknown":
        raise ValueError("Cannot verify the processor for comparison")
    if previous["results"].keys() != current["results"].keys():
        raise ValueError("Preset set changed")


def _deltas(current: dict, previous: dict) -> dict:
    """Return unrounded {preset: {metric: percent change of current vs previous}} for same-setup reports."""
    return {
        name: {metric: 100 * (row[metric] / previous["results"][name][metric] - 1) for metric in METRICS}
        for name, row in current["results"].items()
    }


def _rounded(deltas: dict) -> dict:
    """Round every percentage to 3 decimals for output (decisions use the unrounded values)."""
    return {name: {m: round(v, 3) for m, v in row.items()} for name, row in deltas.items()}


def comparison(current: dict, previous: dict) -> dict:
    """Return {preset: {metric: percent change of current vs previous}}; raise ValueError if incomparable.

    Strict like-for-like check for two single reports: same hardware, versions, inputs, profile, benchmark
    code AND the same effective preset settings. Positive ``median_ms``/``p90_ms`` changes are slower;
    positive ``fps`` changes are faster.
    """
    for report in (current, previous):
        check(report)
        _provenance(report)
    _same_setup(current, previous)
    if _configs(current) != _configs(previous):
        raise ValueError("Preset configuration changed (different workload)")
    return _rounded(_deltas(current, previous))


def _stable(reports: list[dict], side: str) -> None:
    """Raise ValueError unless every round of one side has the same setup, configs and revision as round 1."""
    first = reports[0]
    for index, report in enumerate(reports[1:], start=2):
        try:
            _same_setup(report, first)
        except ValueError as exc:
            raise ValueError(f"{side} round {index} differs from round 1: {exc}") from None
        if _configs(report) != _configs(first) or report["ci"].get("revision") != first["ci"].get("revision"):
            raise ValueError(f"{side} round {index} changed preset settings or revision")


def summarize_ab(candidate: list[dict], baseline: list[dict], threshold: float) -> dict:
    """Combine paired rounds into an A/B verdict (pure function; unit-tested without running anything).

    ``candidate[i]`` and ``baseline[i]`` are the two reports of round i. Every report must be valid and carry
    provenance; each side must be stable across rounds (setup, preset settings, revision) and both sides
    must share the setup (hardware, versions, inputs, profile, benchmark code). Otherwise the result has
    ``comparable: False`` and a reason, and no verdict. ``delta_percent`` is the per-preset median over
    rounds. A preset whose effective settings differ between the sides is listed in ``workload_changed``
    and gets no regression/improvement verdict (its timing changed because its work changed). Of the
    others, ``regressions`` are slower than ``threshold`` percent in EVERY round (unrounded comparison)
    and ``improvements`` faster by more than it in every round. ``threshold`` must be finite and >= 0.
    """
    if not math.isfinite(threshold) or threshold < 0:
        raise ValueError("threshold must be a finite, non-negative percentage")
    out = {"kind": "ab", "threshold_percent": threshold, "rounds": len(candidate),
           "candidate": candidate, "baseline": baseline, "comparable": False, "reason": "",
           "rounds_delta_percent": [], "delta_percent": {}, "workload_changed": [],
           "regressions": [], "improvements": []}
    if not candidate or len(candidate) != len(baseline):
        out["reason"] = "rounds missing or unpaired"
        return out
    try:
        for report in candidate + baseline:
            check(report)
            _provenance(report)
        _stable(candidate, "candidate")
        _stable(baseline, "baseline")
        _same_setup(candidate[0], baseline[0])
    except ValueError as exc:
        out["reason"] = str(exc)
        return out
    rounds = [_deltas(c, b) for c, b in zip(candidate, baseline)]  # Unrounded, one dict per round.
    presets = list(rounds[0])  # Identical preset set on both sides in every round (checked above).
    changed = [n for n in presets if _configs(candidate[0])[n] != _configs(baseline[0])[n]]
    same = [n for n in presets if n not in changed]
    out.update(comparable=True, rounds_delta_percent=[_rounded(r) for r in rounds], workload_changed=changed)
    out["delta_percent"] = {
        name: {m: round(statistics.median(r[name][m] for r in rounds), 3) for m in METRICS}
        for name in presets
    }
    # A change of exactly the threshold is not a regression: floating point turns 11 vs 10 ms into
    # 10.000000000000009 %, so allow a 1e-9 percentage-point tolerance before calling it "above".
    limit = threshold + 1e-9
    out["regressions"] = [n for n in same if all(r[n]["median_ms"] > limit for r in rounds)]
    out["improvements"] = [n for n in same if all(r[n]["median_ms"] < -limit for r in rounds)]
    return out


def run_ab(profile: str, execution: str, baseline_tree: Path, rounds: int, threshold: float) -> dict:
    """Time candidate and baseline alternately (C,B then B,C ...) on this host and summarize the pairs."""
    if not (baseline_tree / BENCH).is_file():
        # E.g. the baseline predates the benchmark: no comparison, but still measure the candidate.
        result = summarize_ab([], [], threshold)
        result["reason"] = f"baseline has no {BENCH.as_posix()}"
        result["candidate"] = [measure(profile, execution)]
        return result
    candidate, baseline = [], []
    for index in range(rounds):
        # Alternate the order so warm caches or thermal drift do not always favour the same side.
        order = ("c", "b") if index % 2 == 0 else ("b", "c")
        for side in order:
            if side == "c":
                candidate.append(measure(profile, execution))
            else:
                baseline.append(measure(profile, execution, baseline_tree, "FINDSEE_BASELINE_REVISION"))
    return summarize_ab(candidate, baseline, threshold)


def markdown(data: dict) -> str:
    """Render a single report or an A/B result as a short Markdown section for the job summary."""
    lines = ["### Synthetic Mode 2 CPU timing (E0, informational)", ""]
    reports = data["candidate"] if data.get("kind") == "ab" else [data]
    if data.get("kind") == "ab" and not data["comparable"]:
        # Rounds may disagree (e.g. a renamed preset), so aggregating them could fail: show round 1 only.
        reports = reports[:1]
    if reports:
        first = reports[0]
        # Absolute timings: per preset, the median over all candidate rounds of each metric.
        label = (f"median of {len(reports)} rounds" if len(reports) > 1
                 else "first round only" if data.get("kind") == "ab" else "one run")
        lines += [f"Runner `{first['ci']['runner']}`, CPU `{first['ci']['cpu']}`, "
                  f"{first['ci']['execution']}, profile `{first['ci']['profile']}`; candidate {label}.", "",
                  "| Preset | Median ms | P90 ms | FPS from median |", "|---|---:|---:|---:|"]
        for name in first["results"]:
            agg = {m: statistics.median(r["results"][name][m] for r in reports) for m in METRICS}
            lines.append(f"| {name} | {agg['median_ms']:.2f} | {agg['p90_ms']:.2f} | {agg['fps']:.2f} |")
    if data.get("kind") == "ab":
        lines.append("")
        if not data["comparable"]:
            lines.append(f"A/B vs baseline: not comparable ({data['reason']}).")
        else:
            lines += [f"A/B vs baseline over {data['rounds']} alternating rounds "
                      f"(median of per-round changes; + = slower latency):", "",
                      "| Preset | Median ms % | P90 ms % |", "|---|---:|---:|"]
            for name, row in data["delta_percent"].items():
                note = " (workload changed)" if name in data.get("workload_changed", []) else ""
                lines.append(f"| {name}{note} | {row['median_ms']:+.1f} | {row['p90_ms']:+.1f} |")
            lines.append("")
            lines.append(f"Slower by more than {data['threshold_percent']}% in every round: "
                         f"{', '.join(data['regressions']) or 'none'}.")
    return "\n".join(lines) + "\n"


def main() -> int:
    """Parse arguments and run one of: measure, A/B, compare, summarize. Return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", choices=tuple(PROFILES), default="quick")
    parser.add_argument("--execution", choices=("native", "container"), default="native")
    parser.add_argument("--baseline-tree", type=Path, help="baseline source tree for a same-runner A/B")
    parser.add_argument("--rounds", type=int, default=3, choices=range(1, 11), help="A/B rounds (1-10)")
    parser.add_argument("--threshold", type=float, default=10.0, help="regression threshold, percent")
    parser.add_argument("--output", type=Path, help="write JSON here; stdout then gets a text summary")
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("NEW", "BASE"))
    parser.add_argument("--summarize", type=Path, metavar="FILE", help="append FILE to the job summary")
    args = parser.parse_args()
    if not math.isfinite(args.threshold) or args.threshold < 0:
        parser.error("--threshold must be a finite, non-negative percentage")

    if args.compare:
        reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.compare]
        try:
            print(json.dumps({"delta_percent": comparison(*reports)}, indent=2))
        except ValueError as exc:
            print(f"not comparable: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.summarize:
        data = json.loads(args.summarize.read_text(encoding="utf-8"))
        text = markdown(data)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")  # Set by GitHub Actions; absent locally.
        if summary:
            with Path(summary).open("a", encoding="utf-8", newline="") as handle:
                handle.write(text)
        else:
            print(text)
        return 0

    if args.baseline_tree:
        data = run_ab(args.profile, args.execution, args.baseline_tree.resolve(), args.rounds, args.threshold)
    else:
        data = measure(args.profile, args.execution)
    text = json.dumps(data, indent=2, allow_nan=False, ensure_ascii=True)  # Strict, ASCII-safe JSON.
    if not args.output:
        print(text)  # stdout stays machine-readable (also when run inside the container).
        return 0
    args.output.write_text(text + "\n", encoding="utf-8", newline="")
    print(markdown(data))
    if data.get("kind") == "ab":
        if not data["comparable"]:
            print(f"::notice title=Mode 2 CPU A/B::not comparable ({data['reason']})")
        for name in data["regressions"]:
            # GitHub Actions annotation: visible on the run page; informational, the job still passes.
            print(f"::warning title=Mode 2 CPU regression::{name}: median latency change "
                  f"{data['delta_percent'][name]['median_ms']:+.1f}% vs baseline (median of rounds); slower "
                  f"than {data['threshold_percent']}% in every round (E0, informational)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

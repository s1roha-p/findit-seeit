"""Unit tests for ci/cpu.py's comparison and A/B logic (stdlib only; no ML packages, no timing runs).

Run with ``python -m unittest discover -s ci -t . -p "test_*.py"`` from the repository root (the CI lint
job does). The records below are invented fixtures for the tests only, never results.
"""

import unittest
from copy import deepcopy

from ci.cpu import check, comparison, markdown, summarize_ab


def sample(median: float = 10.0) -> dict:
    """Return a minimal valid synthetic E0 report with two presets whose median latency is ``median`` ms."""
    # preset_config mirrors the benchmark's effective settings field (used to detect workload changes).
    row = {"median_ms": median, "p90_ms": 12, "fps": 1000 / median, "preset_config": {"denoise": "bilateral"}}
    return {
        "tier": "E0", "synthetic": True, "frames": 10, "warmup": 2,
        "frame_shape": [720, 1280, 3], "machine": "x86_64", "cpu_count": 4,
        "python_version": "3.11", "numpy_version": "test", "platform": "test",
        "cv2_version": "test", "cv2_num_threads": 2,
        "results": {"a": row, "b": deepcopy(row)},
        "ci": {"runner": "example", "cpu": "example", "profile": "quick",
               "execution": "native", "protocol": "test", "revision": "x"},
    }


class CompareTests(unittest.TestCase):
    """comparison()/check() fail closed on missing data and incomparable measurements."""

    def test_latency_increase(self):
        """A 10 -> 11 ms median is reported as +10 percent."""
        before = sample()
        after = deepcopy(before)
        after["results"]["a"]["median_ms"] = 11
        self.assertEqual(comparison(after, before)["a"]["median_ms"], 10)

    def test_bad_timing(self):
        """None, zero, booleans, NaN and infinity are rejected as timings."""
        for bad in (None, 0, False, True, float("nan"), float("inf"), -1):
            report = sample()
            report["results"]["b"]["p90_ms"] = bad
            with self.assertRaises(ValueError):
                check(report)

    def test_different_inputs(self):
        """Different machine, frame count or a non-synthetic report cannot be compared."""
        for key, value in (("machine", "arm64"), ("frames", 100), ("synthetic", False)):
            report = sample()
            report[key] = value
            with self.assertRaises(ValueError):
                comparison(report, sample())

    def test_different_runner(self):
        """A different processor or benchmark code (protocol hash) cannot be compared."""
        for key in ("cpu", "protocol"):
            report = sample()
            report["ci"][key] = "different"
            with self.assertRaises(ValueError):
                comparison(report, sample())


class ABTests(unittest.TestCase):
    """summarize_ab() flags only consistent changes and refuses incomparable pairs."""

    def test_consistent_regression_flagged(self):
        """+20 percent in all three rounds exceeds a 10 percent threshold."""
        result = summarize_ab([sample(12)] * 3, [sample(10)] * 3, threshold=10)
        self.assertTrue(result["comparable"])
        self.assertEqual(result["regressions"], ["a", "b"])
        self.assertEqual(result["delta_percent"]["a"]["median_ms"], 20)

    def test_noisy_round_not_flagged(self):
        """A slowdown in only two of three rounds is noise, not a regression; the headline is the median."""
        result = summarize_ab([sample(12), sample(12), sample(10)], [sample(10)] * 3, threshold=10)
        self.assertEqual(result["regressions"], [])
        self.assertEqual(result["delta_percent"]["a"]["median_ms"], 20)

    def test_improvement(self):
        """-20 percent in every round is an improvement."""
        result = summarize_ab([sample(8)] * 2, [sample(10)] * 2, threshold=10)
        self.assertEqual(result["improvements"], ["a", "b"])

    def test_incomparable_pair(self):
        """A protocol change in any round yields no verdict and a reason."""
        changed = sample()
        changed["ci"]["protocol"] = "new"
        result = summarize_ab([sample(), changed], [sample(), sample()], threshold=10)
        self.assertFalse(result["comparable"])
        self.assertIn("protocol", result["reason"])
        self.assertEqual(result["regressions"], [])

    def test_unpaired(self):
        """Missing baseline rounds give no verdict."""
        self.assertFalse(summarize_ab([sample()], [], threshold=10)["comparable"])

    def test_workload_change_is_not_a_regression(self):
        """A preset whose effective settings differ between sides is reported as changed, not regressed."""
        slower = [sample(12) for _ in range(3)]
        for report in slower:
            report["results"]["a"]["preset_config"] = {"denoise": "median"}
        result = summarize_ab(slower, [sample(10)] * 3, threshold=10)
        self.assertTrue(result["comparable"])
        self.assertEqual(result["workload_changed"], ["a"])
        self.assertEqual(result["regressions"], ["b"])
        with self.assertRaises(ValueError):
            comparison(slower[0], sample(10))  # The strict offline comparison refuses it.

    def test_drift_on_both_sides_is_refused(self):
        """A protocol change in round 2 on BOTH sides still breaks round-to-round stability."""
        changed_c, changed_b = sample(), sample()
        changed_c["ci"]["protocol"] = changed_b["ci"]["protocol"] = "new"
        result = summarize_ab([sample(), changed_c], [sample(), changed_b], threshold=10)
        self.assertFalse(result["comparable"])
        self.assertIn("round 2", result["reason"])

    def test_renamed_preset_is_refused_not_crashing(self):
        """Renaming a preset in a later round gives a reason instead of a KeyError."""
        renamed_c, renamed_b = sample(), sample()
        for report in (renamed_c, renamed_b):
            report["results"]["c"] = report["results"].pop("a")
        result = summarize_ab([sample(), renamed_c], [sample(), renamed_b], threshold=10)
        self.assertFalse(result["comparable"])
        # The job summary must still render (first round only) and show the reason, not raise KeyError.
        text = markdown(result)
        self.assertIn("not comparable", text)
        self.assertIn("first round only", text)

    def test_missing_provenance_is_refused(self):
        """Reports without the ci block, a revision or preset settings cannot be compared."""
        bare = sample()
        del bare["ci"]
        self.assertFalse(summarize_ab([bare], [sample()], threshold=10)["comparable"])
        with self.assertRaises(ValueError):
            comparison(bare, sample())
        no_revision, no_config = sample(), sample()
        del no_revision["ci"]["revision"]
        del no_config["results"]["a"]["preset_config"]
        for broken in (no_revision, no_config):
            self.assertFalse(summarize_ab([broken], [broken], threshold=10)["comparable"])

    def test_threshold_boundary_and_validation(self):
        """Exactly +-10 % is not flagged; +10.0004 % is (no rounding first); bad thresholds are rejected."""
        exact = summarize_ab([sample(11)] * 2, [sample(10)] * 2, threshold=10)
        self.assertEqual(exact["regressions"], [])
        self.assertEqual(summarize_ab([sample(9)] * 2, [sample(10)] * 2, threshold=10)["improvements"], [])
        result = summarize_ab([sample(11.00004)] * 2, [sample(10)] * 2, threshold=10)
        self.assertEqual(result["regressions"], ["a", "b"])
        for bad in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                summarize_ab([sample()], [sample()], threshold=bad)

    def test_markdown_renders_both_kinds(self):
        """The job-summary renderer handles single reports and A/B results."""
        self.assertIn("| a |", markdown(sample()))
        text = markdown(summarize_ab([sample(12)] * 3, [sample(10)] * 3, threshold=10))
        self.assertIn("+20.0", text)
        self.assertIn("Slower by more than 10% in every round: a, b", text)


if __name__ == "__main__":
    unittest.main()

# E0 Mode 1 CPU implementation and verification

CI-20261214T1659Z-codex-inf under the lead's CI workboard claim. All numbers and outputs below are E0 local diagnostics on Windows, Intel Core i7-11370H, conda findsee. Source part-a/mode1 at 59f1d07 with the uncommitted tests/mode1/test_ranking.py torch skip. The lead's workboard metadata was also dirty. No demo source edits, installs, downloads, git writes or hosted runs by this worker.

The CI worktree lacks the detector. The helper selects the demo source before imports, verifies local files, measures the small fused synonym path at 0.30 and redirects setup chatter to stderr. The fixture digest covers annotations.json. The evaluation reader checks declared image hashes. Process peak working set includes imports, initialization, warm-up and inference. Per-image timings exclude decoding and warm-up. Repeats of a tiny E0 panel are not independent accuracy evidence.

## E0 commands from C:/git/findit-seeit

PowerShell process settings and commands for the final runs follow. The helper wrote stdout and stderr separately. All three returned 0. Sample order follows the manifest within each cycle. CPU load snapshots before the final synthetic, web and detailed starts were 2%, 6% and 10% respectively, with no other active Python work detected at those checks. This shared laptop was not reserved exclusively. Background activity during a run cannot be excluded.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:YOLO_CONFIG_DIR='C:/git/findit-seeit/work/tmp/ci-codex/yolo'
$env:FINDSEE_REVISION='part-a/mode1 59f1d07 + uncommitted tests/mode1/test_ranking.py torch skip'
conda run -n findsee --no-capture-output python work/tmp/ci-wt/ci/mode1_cpu.py --source C:/git/findit-seeit --split synthetic --cycles 3 --output work/tmp/ci-codex/synthetic.copy
conda run -n findsee --no-capture-output python work/tmp/ci-wt/ci/mode1_cpu.py --source C:/git/findit-seeit --split web --cycles 3 --output work/tmp/ci-codex/web.copy
conda run -n findsee --no-capture-output python work/tmp/ci-wt/ci/mode1_cpu.py --source C:/git/findit-seeit --split web --cycles 3 --detailed --output work/tmp/ci-codex/detailed.copy
conda run -n findsee --no-capture-output python work/tmp/ci-wt/ci/device_probe.py cuda:0
conda run -n findsee --no-capture-output python work/tmp/ci-wt/ci/mode1_cpu.py
conda run -n findsee --no-capture-output python work/tmp/ci-codex/check.py
```

| E0 panel | Images | Samples | p50 ms | p90 ms | Init ms | Peak RSS bytes |
|---|---:|---:|---:|---:|---:|---:|
| Synthetic | 3 | 9 | 194.2 | 241.8 | 11480.1 | 2126454784 |
| Web | 9 | 27 | 230.7 | 376.5 | 10296.5 | 2173865984 |
| Web detailed | 9 | 27 | 760.6 | 974.8 | 12620.2 | 2174676992 |

## E0 checks

CUDA probe exited 1 with "CUDA unavailable" and empty stdout. Torch 2.15.0+cpu reported cuda.is_available() False. No GPU inference. Default-source helper exited 3 with "Part A detector absent; nothing measured" and empty stdout. Validation script exited 0. All five extracted bash -n commands returned 0. Extra local Bash execution of the absent branch stalled twice and was stopped, then timed out after 6 seconds with --noprofile --norc. No summary produced locally. Hosted behavior remains unverified.

```text
Expected refusal: Weight hash mismatch: fake.pt
PyYAML 6.0.2 expressions 11 inputs ['cycles', 'model', 'os'] skip guards 8
ASCII Python and summary compile OK
synthetic samples, output, percentiles OK 9 194.19980002567172 241.83697996195406 11480.11309991125 2126454784
web samples, output, percentiles OK 27 230.70029995869845 376.4618399553004 10296.467799926177 2173865984
detailed samples, output, percentiles OK 27 760.5793999973685 974.8431999934837 12620.209999964572 2174676992
```

### E0 synthetic-final

```json
{"tier": "E0", "device": "cpu", "model": "small", "detailed": false, "ranking": "fused", "prompts": "synonyms", "threshold": 0.3, "split": "synthetic", "images": 3, "warmup": 3, "cycles": 3, "count": 9, "fixtures_sha256": "82dca9580f51069d4d75403cde61a7c473ef1a647c40c2e7ae9e40fb6abb7101", "weights_sha256": ["9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792", "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"], "revision": "part-a/mode1 59f1d07 + uncommitted tests/mode1/test_ranking.py torch skip", "machine": "AMD64", "os": "Windows", "python": "3.11.18", "torch": "2.15.0+cpu", "threads": 7, "torchvision": "0.29.2+cpu", "ultralytics": "8.4.235", "numpy": "2.3.5", "peak_rss_bytes": 2126454784, "peak_rss_reason": null, "init_ms": 11480.11309991125, "p50_ms": 194.19980002567172, "p90_ms": 241.83697996195406, "samples_ms": [220.63999995589256, 194.19980002567172, 145.60319995507598, 265.39969991426915, 178.2462999690324, 118.53550001978874, 235.94629997387528, 206.8124000215903, 133.96959996316582]}
```

### E0 web-final

```json
{"tier": "E0", "device": "cpu", "model": "small", "detailed": false, "ranking": "fused", "prompts": "synonyms", "threshold": 0.3, "split": "web", "images": 9, "warmup": 9, "cycles": 3, "count": 27, "fixtures_sha256": "0a934765712bf101297fdf216fd7c33e2ca827eccaa2b0277d693b367aea7b57", "weights_sha256": ["9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792", "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"], "revision": "part-a/mode1 59f1d07 + uncommitted tests/mode1/test_ranking.py torch skip", "machine": "AMD64", "os": "Windows", "python": "3.11.18", "torch": "2.15.0+cpu", "threads": 7, "torchvision": "0.29.2+cpu", "ultralytics": "8.4.235", "numpy": "2.3.5", "peak_rss_bytes": 2173865984, "peak_rss_reason": null, "init_ms": 10296.467799926177, "p50_ms": 230.70029995869845, "p90_ms": 376.4618399553004, "samples_ms": [187.60029994882643, 156.75510000437498, 254.71710006240755, 146.36729995254427, 228.4296000143513, 227.7947999536991, 146.98139997199178, 305.7691000867635, 199.14939999580383, 191.02200004272163, 169.62199995759875, 314.71559999044985, 208.70970003306866, 249.0935999667272, 230.70029995869845, 147.08410005550832, 231.95189994294196, 452.6504999957979, 788.3444000035524, 248.96340002305806, 570.1648000394925, 177.15460003819317, 278.0596000375226, 252.41610000375658, 225.13949999120086, 325.6693999283016, 265.394699992612]}
```

### E0 detailed-final

```json
{"tier": "E0", "device": "cpu", "model": "small", "detailed": true, "ranking": "fused", "prompts": "synonyms", "threshold": 0.3, "split": "web", "images": 9, "warmup": 9, "cycles": 3, "count": 27, "fixtures_sha256": "0a934765712bf101297fdf216fd7c33e2ca827eccaa2b0277d693b367aea7b57", "weights_sha256": ["9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792", "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"], "revision": "part-a/mode1 59f1d07 + uncommitted tests/mode1/test_ranking.py torch skip", "machine": "AMD64", "os": "Windows", "python": "3.11.18", "torch": "2.15.0+cpu", "threads": 7, "torchvision": "0.29.2+cpu", "ultralytics": "8.4.235", "numpy": "2.3.5", "peak_rss_bytes": 2174676992, "peak_rss_reason": null, "init_ms": 12620.209999964572, "p50_ms": 760.5793999973685, "p90_ms": 974.8431999934837, "samples_ms": [985.1529999868944, 621.7589000007138, 1018.0852999910712, 669.7908999631181, 878.3372000325471, 777.2032000357285, 558.5678999777883, 967.9699999978766, 597.6310999831185, 953.8709999760613, 585.7634000713006, 774.7372000012547, 483.3963999990374, 786.1162000335753, 812.2653999598697, 652.7900999644771, 1186.1869000131264, 840.2605999726802, 774.9152999604121, 480.1477000582963, 703.9141999557614, 437.4453000491485, 742.5595999229699, 760.5793999973685, 565.7545999856666, 954.3629999971017, 600.3859000047669]}
```

## E0 earlier attempts

Initial commands used the same source, splits and cycles without --output. Both normal runs succeeded. Other CPU activity was observed during web, so both were repeated after checking load. PowerShell splatted the initial detailed flag into individual characters and argparse exited 2 before measuring. The rerun used an argument array. A metadata query including optional scipy raised PackageNotFoundError. The installed Ultralytics direct requirements do not include scipy. Retrying the relevant metadata queries confirmed the requested versions plus requests 2.34.2 and psutil 7.2.2. Initial Ultralytics settings creation was redirected to scratch. Torch emitted a torch.jit.load deprecation warning during the runs.

### E0 synthetic

```json
{"tier": "E0", "device": "cpu", "model": "small", "detailed": false, "ranking": "fused", "prompts": "synonyms", "threshold": 0.3, "split": "synthetic", "images": 3, "warmup": 3, "cycles": 3, "count": 9, "fixtures_sha256": "82dca9580f51069d4d75403cde61a7c473ef1a647c40c2e7ae9e40fb6abb7101", "weights_sha256": ["9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792", "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"], "revision": "part-a/mode1 59f1d07 + uncommitted tests/mode1/test_ranking.py torch skip", "machine": "AMD64", "os": "Windows", "python": "3.11.18", "torch": "2.15.0+cpu", "threads": 7, "torchvision": "0.29.2+cpu", "ultralytics": "8.4.235", "numpy": "2.3.5", "peak_rss_bytes": 1828835328, "peak_rss_reason": null, "init_ms": 19018.997699953616, "p50_ms": 191.00290001370013, "p90_ms": 222.8211399866268, "samples_ms": [220.65739997196943, 194.33630001731217, 120.45610009226948, 231.47610004525632, 191.00290001370013, 106.9296000059694, 206.1160000739619, 174.8464999254793, 110.92640005517751]}
```

### E0 web

```json
{"tier": "E0", "device": "cpu", "model": "small", "detailed": false, "ranking": "fused", "prompts": "synonyms", "threshold": 0.3, "split": "web", "images": 9, "warmup": 9, "cycles": 3, "count": 27, "fixtures_sha256": "0a934765712bf101297fdf216fd7c33e2ca827eccaa2b0277d693b367aea7b57", "weights_sha256": ["9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792", "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"], "revision": "part-a/mode1 59f1d07 + uncommitted tests/mode1/test_ranking.py torch skip", "machine": "AMD64", "os": "Windows", "python": "3.11.18", "torch": "2.15.0+cpu", "threads": 7, "torchvision": "0.29.2+cpu", "ultralytics": "8.4.235", "numpy": "2.3.5", "peak_rss_bytes": 2148237312, "peak_rss_reason": null, "init_ms": 14914.97280006297, "p50_ms": 259.34099999722093, "p90_ms": 390.21830002311617, "samples_ms": [325.7384999888018, 213.93450000323355, 372.85739998333156, 349.0186999551952, 532.9489000141621, 392.98999996390194, 384.1805000556633, 388.3705000625923, 222.69179997965693, 234.2615999514237, 211.12950006499887, 293.9238999970257, 170.32490007113665, 300.3239999525249, 296.5603000484407, 170.97699991427362, 217.98990003298968, 224.22049997840077, 234.50749996118248, 199.46050003636628, 301.05889996048063, 169.98929996043444, 563.9324999647215, 297.7113000815734, 158.5626999149099, 259.34099999722093, 224.31680001318455]}
```

## E0 review and limitations

The starting patch fixed its source root to the script checkout, returned a generic failure for missing Part A and allowed framework stdout to corrupt JSON. It lacked peak RSS and artifact output. The probe now disables MPS fallback before importing torch. The fetch script iterates WEIGHT_FILES only, so the workflow separately provisions and verifies MEDIUM_WORLD when selected. Source review of eval/mode1_ap.py found only stdout JSON lines for both panels and both scan modes, with no work/results writer. The workflow keeps the sweep separate from the latency measurement.

No MPS, medium run, fresh installation, hosted workflow, real-weight pytest or AP execution in this task. Runner wheel availability remains unverified. CPU claim returned to the lead.

## E0 validation script retained for reproducibility

```python
"""Validate the workflow and offline helper without modifying the demo or real weights."""
from pathlib import Path
from types import SimpleNamespace
import json
import re
import sys
import yaml
import numpy as np

# Import the lightweight verification function from the CI checkout.
scratch = Path(__file__).resolve().parent
ci = scratch.parent / "ci-wt"
sys.path.insert(0, str(ci / "ci"))
from mode1_cpu import verify

# Use a temporary invalid checkpoint with an intentionally wrong SHA-256.
fake = scratch / "fake.pt"
with fake.open("xb") as stream:
    stream.write(b"invalid")
try:
    verify(scratch, (SimpleNamespace(relative=fake.name, sha256="0" * 64),))
except ValueError as error:
    assert str(error) == "Weight hash mismatch: fake.pt"
    print("Expected refusal:", error)
else:
    raise AssertionError("wrong digest accepted")
finally:
    fake.unlink()

# Parse manual dispatch, match all input names and ensure skips cover every later step.
source = (ci / ".github/workflows/findsee-inference.yml").read_text(encoding="ascii")
doc = yaml.safe_load(source)
assert list(doc["on"]) == ["workflow_dispatch"]
inputs = doc["on"]["workflow_dispatch"]["inputs"]
expressions = re.findall(r"\$\{\{(.*?)\}\}", source)
used = set(re.findall(r"inputs\.(\w+)", " ".join(expressions)))
assert used == set(inputs) == {"model", "cycles", "os"}
assert all(value["default"] in value["options"] for value in inputs.values())
steps = doc["jobs"]["inference"]["steps"]
assert all(step["if"] == "steps.detector.outputs.present == 'true'" for step in steps[2:])
print("PyYAML", yaml.__version__, "expressions", len(expressions), "inputs", sorted(used), "skip guards", len(steps)-2)

# Check Python and shell source without running workflow operations.
for name in ("mode1_cpu.py", "device_probe.py"):
    compile((ci / "ci" / name).read_text(encoding="ascii"), name, "exec")
for index, step in enumerate(steps):
    if "run" in step:
        if step.get("shell") == "python {0}":
            compile(step["run"], "summary", "exec")
        else:
            (scratch / f"step{index}.sh").write_text(step["run"], encoding="ascii", newline="")
print("ASCII Python and summary compile OK")

# Independently validate every saved timing distribution and optional output copy.
for case in ("synthetic", "web", "detailed"):
    raw = (scratch / f"{case}-final.json").read_text(encoding="ascii")
    assert raw == (scratch / f"{case}.copy").read_bytes().decode("ascii")
    row = json.loads(raw)
    assert row["count"] == len(row["samples_ms"]) == row["images"] * row["cycles"]
    assert row["warmup"] == row["images"] and row["detailed"] == (case == "detailed")
    assert row["peak_rss_bytes"] > 0
    for percentile in (50, 90):
        assert row[f"p{percentile}_ms"] == np.percentile(row["samples_ms"], percentile)
    print(case, "samples, output, percentiles OK", row["count"], row["p50_ms"], row["p90_ms"], row["init_ms"], row["peak_rss_bytes"])
```


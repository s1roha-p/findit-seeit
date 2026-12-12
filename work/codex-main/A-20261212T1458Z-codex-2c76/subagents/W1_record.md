# W1 Mode 1 web and capture regression tests

`tests/mode1/test_web.py` covers photo submission through the registered Gradio callback, RGB-to-BGR conversion, JPEG and SQLite persistence, recent sighting order and source, missing input, no-hit submissions preserving earlier sightings, periodic failure and retry, normal and exceptional worker shutdown, and eight invalid CLI combinations.

The detector is injected and emits canonical labels through the configured synonym map. Timer waits and worker lifecycle are deterministic mocks. SQLite and JPEG I/O use pytest scratch with synthetic pixels. Gradio callbacks run in-process. Browser and server behavior, camera hardware, real inference, and model recall were outside this check.

## Verification

Windows PowerShell with conda `findsee`, from the repository root:

```powershell
New-Item -ItemType Directory -Force -Path work/tmp/A-20261212T1458Z-codex-2c76/W1 | Out-Null
$env:PYTHONPATH = 'src;.'
$env:GRADIO_ANALYTICS_ENABLED = 'False'
conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider --basetemp work/tmp/A-20261212T1458Z-codex-2c76/W1/temp tests/mode1/test_web.py
```

- Attempt 1 produced 11 passes and 5 fixture setup errors because the `--basetemp` parent was absent. Created the specified W1 scratch directory.
- Attempt 2 produced 13 passes and 3 failures because the fake detector used English aliases where the production detector emits canonical Traditional Chinese labels. Updated the fake labels to use `ITEM_SYNONYMS`.
- Final run passed all 16 cases in 31.82 seconds with exit code 0. The test file passed the ASCII check. No source failure remained for the lead.

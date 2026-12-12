# W1 - Mode 1 local photo and capture regression tests

The lead owns source and integration. The current local backend supports browser submissions and an optional timer. See src/findsee/mode1/backend.py, __main__.py and ui.py. Existing tests cover one-shot use.

1. Read AGENTS.md and CLAUDE.md. Inspect the above source and existing tests.
2. Write only tests/mode1/test_web.py and this stage's sibling W1_record.md. Cover photo ingestion, recent sightings, missing input or no hits, periodic retry and stop, invalid CLI combinations. Use injected fake detection, synthetic arrays and tmp_path. No camera, real model, network, downloads, installs, git mutations, shared tracking edits, secrets or outside access. ASCII Python with docstrings and detailed comments.
3. Set PYTHONPATH to src;. and GRADIO_ANALYTICS_ENABLED to False in PowerShell. Run `conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider --basetemp work/tmp/A-20261212T1458Z-codex-2c76/W1/temp tests/mode1/test_web.py`. Failures in source go to lead. Keep scratch under this W1 directory.
4. Record scope, command, result, failures and limits in W1_record.md. Return paths, counts and any decisions to the lead.

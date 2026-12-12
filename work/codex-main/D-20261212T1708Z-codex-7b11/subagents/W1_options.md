# W1 bilingual labels

1. Write only tests/app/test_option_labels.py and W1_record.md beside this brief. Read project rules. No git mutations, source edits, network, camera, downloads or real model. ASCII Python with comments and docstrings.
2. Build the headless demo app and check all preset, display and denoise choices have English plus Traditional Chinese labels (cataract = U+767D U+5167 U+969C), canonical ordered values and defaults unchanged. Check preset changes still give valid dropdown keys. Do not inspect main.py. Use isolated tmp_path.
3. Run conda run -n findsee --no-capture-output python -B -m pytest -q -p no:cacheprovider --basetemp work/tmp/D-20261212T1708Z-codex-7b11/worker tests/app/test_option_labels.py with PYTHONPATH=src;. and GRADIO_ANALYTICS_ENABLED=False. Record results, hand back promptly.

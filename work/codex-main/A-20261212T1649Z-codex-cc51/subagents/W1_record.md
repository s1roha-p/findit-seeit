# W1 upload regression record

Codex MAIN A/D, shared checkout. Used W1_upload.md and existing test conventions without
reading either implementation file. Ran the brief's exact pytest command once on Windows
in conda findsee, PYTHONPATH=src;. and GRADIO_ANALYTICS_ENABLED=False.
All 15 tests passed in 9.83 s. No test failures or timeouts.

Coverage includes CLI startup, callback registration, rejection before loading for sharing,
missing weights, synthetic MJPG BGR timing, size bound, invalid requests and capture release.
The detector was mocked. No launch, model inference, live upload, hardware or other codecs
were tested. This is regression evidence only.

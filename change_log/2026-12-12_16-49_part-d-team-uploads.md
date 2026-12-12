# Main app uploads for team testing

Codex MAIN Part A/D, A-20261212T1649Z-codex-cc51, C-A5 on part-a/mode1 from 45cb37c.

## User decision 2026-12-13, temporary for team demo testing

The main CLI defaults to local Mode 1 photo and short-video indexing. The startup line reports
the requested and effective backend. Missing weights produce an explicit error with a demo command.
Local sharing stays disabled. Direct build_app() and injected controllers keep their existing behavior.
Use `python -m findsee.app --mode1 demo` to run with built-in data and no detector weights.

Mode 2 accepts upload-only video on either backend. A timestamp lets the user choose the desired
object or text, even if another moment is sharper. The first frame at or after that timestamp
within 60 seconds is reduced to a maximum long side of 1280 and replaces the source. It clears the
old enhanced image and OCR. Gradio manages its local cache. The grabber writes no files and
releases the decoder. The enhancement pipeline and presets are unchanged.

## Evidence

Windows CPU, conda findsee, Gradio 6.32. E0 HTTP checks on port 7864 with isolated runtime directories
passed with explicit local and again with the new CLI default. The synthetic desk PNG returned phone
and remote at Desk. A four-second mp4v clip moved both to Studio, sampling four and saving two frames.
The remote query returned the respective room after each submission. Mode 2 extracted the blue
section at 2.4 seconds, cleared stale outputs and enhanced the frame with the cataract preset.
Four image GETs per run returned HTTP 200 at 900 x 600. Test servers stopped. No camera or personal data.

W1 passed 15 blind cases before the default decision. The lead then expanded routing to cover both
explicit choices and the new default. In tests/app/test_main.py the headless, host/port/share and
sample-cache cases now select demo explicitly to retain weight-free behavior. An initial combined
run passed 466 with one failure in the raw output policy test because work/tmp is ignored by git.
The retry uses a non-ignored isolated test directory. No policy test was modified.
With FINDSEE_TEST_WORLD=1, all 468 tests in tests/app, tests/mode1 and tests/mode2 passed in
52.70 seconds, including the 16 final upload cases. CLIP issued a torch.jit.load deprecation warning.
This run includes the pre-existing Gemini Round 12 working-tree edits, excluded from the commits.

## Rollback

Members can select --mode1 demo immediately. To restore the earlier CLI default, change the parser
default to demo and update the corresponding routing tests and bilingual instructions. Preserve local records.

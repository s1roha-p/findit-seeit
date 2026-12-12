# B-13 enhanced image viewer

Codex MAIN, Part D, D-20261212T1440Z-codex-e74a. DONE.

In `src/findsee/app/main.py` the enhanced output now has local viewer controls.
`src/findsee/app/viewer.js` handles Ctrl or Command plus wheel, buttons, reset,
and bounded pointer dragging at 1x to 8x. The display transform leaves the
source, downloaded file, enhancement settings and OCR inputs intact.

Windows CPU, conda findsee, Python 3.11.18 and Gradio 6.32.0. All 82 app tests
passed in the working tree with the existing local optimization edits. Verified
with the synthetic bag on port 7862 after 7861 refused the connection.
An ordinary wheel event passed through, Ctrl+wheel went from 100% to 122% and
back, and the buttons reached 800% and reset. The first automated drag timed
out at maximum zoom. Retesting at 125% confirmed translation in both axes.
Replacing the sample cleared the result and reset zoom. E0 only.

Rollback by reverting this viewer commit and restarting the app.

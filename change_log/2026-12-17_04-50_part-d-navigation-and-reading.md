# Consistent navigation, local typography and OCR playback

- **Status** DONE, Part D, Codex MAIN
- **Baseline** 51947da
- **Commit** Unify scrolling and offline typography and honor OCR playback preferences

Both modes now scroll the document, preserving the width of the PC phone
preview. Opening a library section moves its heading below the compact
search bar. The magnifier waits for the source image to load before moving
it into view. The settings overlay shares the feathered blur of the action
buttons. Standalone actions are rounded, the six library headers retain
their shape, and the demo loader follows the video chooser.

The packaged Taipei Sans TC faces and license are served from a fixed
allowlist, including the Docker and PyInstaller packaging paths. Search
motion skips redundant style and accessibility writes. The global autoplay
preference now covers a new OCR result after a user tap. The local browser
voice reads the warning first and the speaker remains available for manual
use. Commands cannot start the OCR reader.

The [E0 session](../work/codex-main/D-20261217T0417Z-codex-e4ec/SESSION.md) records browser
and unit checks, original font hashes and limitations. Revert this commit
as a unit to restore the previous UI, packaging and speaker-only reading.
No model, user data or persisted preference format changes.

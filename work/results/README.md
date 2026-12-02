# work/results/ — evaluation records

One JSON file per evaluation run, `<UTC stamp>_<part>_<slug>.json`, with the fields in
`docs/project/EVALUATION_PROTOCOL.md` section 4. Records are immutable: a correction is a new record that cites the
old one. No images or audio of people here - numbers only.

## Erratum: Pre-`A-003` E0/E1 Records (2026-11-29)

Before [`eval/records.py`](../../eval/records.py) added clean-tree (`+dirty`) detection and `get_git_blob_sha` in Round 11
(`A-003`), the ten early `E0`/`E1` records below recorded `git rev-parse HEAD` before the code or fixtures created in
those same rounds were committed. Those immutable JSON files are retained untouched, and their provenance discrepancies
are documented here for auditability:

| Record ID | Cited `git_commit` | What that commit lacked at the time |
|---|---|---|
| `20261129T165300Z_C_mode2-live-webcam` | `0a3077e+dirty` | Marked dirty (hand-assembled, `python -c` command) |
| `20261129T173429Z_C_mode2-fps-synthetic` | `1cc2da4` | `--write-record` was absent from `eval/bench_mode2_fps.py` |
| `20261129T174212Z_C_mode2-ocr-cataract-denoisers` | `1cc2da4` | `tests/fixtures/mode2_zh_synth/` contained only `.gitkeep`; `manifest_sha256` (`a5a8b8c5...5a1e`) predated committed manifest (`b2d6124d...320b`) |
| `20261129T174846Z_C_mode2-ocr-amd-denoisers` | `1cc2da4` | Same as `20261129T174212Z_C_mode2-ocr-cataract-denoisers` |
| `20261129T184841Z_C_mode2-camera-bench` | `de01852` | `eval/bench_mode2_camera.py` did not exist yet at `de01852` |
| `20261129T234000Z_C_mode2-fps-denoisers`, `20261129T234201Z_C_mode2-fps-denoisers` | `e331a76` | `--denoisers` was absent from `eval/bench_mode2_fps.py` at `e331a76` |
| `20261129T234219Z_C_mode2-camera-bench-median`, `234237Z-...-bilateral`, `234342Z-...-nlm` | `e331a76` | `--denoise` was absent from `eval/bench_mode2_camera.py` at `e331a76` |

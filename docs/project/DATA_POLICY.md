# Data policy — photos, recordings and personal information

The project photographs homes, drug bags and appointment slips, and records voices. These rules apply to every member
and every agent. The guard asks before any write under `data/` (`docs/project/HOOKS.md`, R7).

## What may be collected

- Photos of the team's own homes or a staged desk/shelf scene, taken by a team member who lives there or with the
  resident's spoken consent.
- Strip all photo metadata (EXIF, GPS, device tags) and apply orientation transforms (`scripts/build_manifest.py sanitize`)
  before computing SHA-256 hashes or indexing manifests; validators refuse raw photos that retain EXIF/XMP segments.
- Drug bags, slips and menus with **every personal field covered** before the photo is taken (name, ID number, birth
  date, chart number, phone, address, barcode/QR that encodes them). Prefer printed mock-ups with realistic fonts and
  layouts; real `drug_bag` ground truth must stay off tracked files via a git-ignored `--ground-truth-sidecar` JSON
  inside `data/private/` (leaving only `sha256:<64hex>` in `split.csv`).
- Voice recordings of team members and of volunteers who agreed (an elder relative only with their agreement and a
  family member present). No recordings of anyone who did not agree, including people in the background.
- Human legibility test readers (`B-14`) participate only with spoken/written consent logged off-repository alongside the
  consent ledger; persisted legibility records allow only coded IDs (`^R[0-9]{2}$`), fixed `missing_reason` codes, and
  numeric-only whitelisted `display_setup` fields (never names or health remarks).
- No photos in which a non-consenting person's face is visible; crop or retake.

## Where it lives

| Path | Content | In git? |
|---|---|---|
| `data/raw/<session>/` | sanitized original photos and recordings | **no** (`.gitignore`) |
| `data/runtime/` | snapshots, memory store, and Gradio upload cache written by the app | **no** |
| `data/private/` | ground-truth sidecars and any images derived from `data/raw/` | **no** |
| `data/manifests/*.csv` | neutral ASCII `file`/`session`, `split`, `sha256`, coded `consent` (`self`, `resident-spoken`, `mockup`), `size_band`, `ground_truth` (or `sha256:<digest>`) | yes |
| `tests/fixtures/` | a handful of small, fully redacted or synthetic images and clips for unit tests | yes |
| `work/results/` | numeric result records (no images of people, no transcript/medical text) | yes |

Keep the human consent log (names/dates/contact details) off the repository; commit only the three consent provenance codes (`self`, `resident-spoken`, `mockup`). Share raw data and private sidecars between members through the team's private drive, not the repository. Any derived image created from `data/raw/` must be written under `data/private/` (or another git-ignored path) and never into tracked evidence folders.

## Runtime privacy design (what the slides claim)

- Mode 1 keeps snapshots only for the retention period set in `src/findsee/config.py` (default proposal: 24 hours) and
  deletes older ones (`MemoryStore.prune`).
- If a cloud VLM is used, only the single image that answers a question is sent, only when the user asks; periodic
  snapshots never leave the machine. The slide names the provider.
- The Gradio app (`findsee.app`) refuses public `--share` tunnels when backed by a non-stub live controller, keeps Gradio
  upload/temp caches under `data/runtime/` (cleaned on exit with `delete_cache=(3600, 86400)`), and hides the Mode 1
  microphone input whenever the active backend does not support audio (both the offline stub demo and local Mode 1
  before Part B is wired).
- API keys live in `.env` on each member's machine; agents never read it (`CLAUDE.md` rule 2); the variable names are
  in `ENVIRONMENT.md`.

## Medication safety

Mode 2 makes text easier to see; it does not interpret prescriptions. Any OCR read-out in the app carries the label
「僅供參考，以藥師說明為準」 and is not presented as a dosage instruction.

## Removing data

A member or volunteer who withdraws consent: delete their files from `data/raw/` and the shared drive, remove their
rows from the manifests, mark affected result records as superseded (a new record), and note it in `PROGRESS.md`.

# Mode 1 one-click demo scene

Codex MAIN C-A6, A-20261212T1702Z-codex-6c21, part-a/mode1. The lead published Round A4
through bc2b9ab while this lane was active. Only the scene, tests, README pair and lane records
are included here.

The local Mode 1 panel offers **載入示範場景** with Wikimedia Commons credit and a pointer to
tests/fixtures/mode1/web/SOURCES.md. On click, validate the five scripted images, then index
their saved JPEGs through the active backend. Captures span the preceding four minutes in script
order. Show actual detected labels and suggested questions, refresh recent rows and reset stale
answers. Each click adds five records subject to normal retention. Existing newer sightings may
win. A failed inference can leave earlier successful frames indexed. The panel reports incomplete
loading in that case. No startup replay or change to the weight-free demo.

The READMEs cover usage, explicit timer selection, interrupted Gradio cache cleanup and the
weight-free CLI per advisor A-022. Other guides and the advisor ledger remain with the lead.

## E0 evidence

Windows CPU, conda findsee, working tree with unrelated Gemini changes. Both W1 blind tests
passed. The lead reran tests/app and tests/mode1 with 159 passed, one opt-in real-weight desk
test skipped. ASCII checks passed for scene.py, ui.py and test_scene.py.

Real-model loopback on port 7864, isolated data. Before clicking, the remote query had no image.
Each of two clicks reported five captures, phone in bedroom, cup on dining table, remote in
living room, no glasses. Both 遙控器在哪裡 queries returned 客廳 and HTTP 200 for the 70586-byte
annotated image. Server stopped by listener PID. No personal data or camera. These fixture
checks do not estimate recall.

## Rollback

Skip the button or launch with --mode1 demo. Removing the callback and helper leaves existing
scene records subject to the ordinary local expiry policy.

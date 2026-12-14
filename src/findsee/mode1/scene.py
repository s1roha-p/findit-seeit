"""Replay the repository's licensed scene into the active local sighting index."""

from datetime import timedelta

from findsee.config import REPO_ROOT
from findsee.mode1.backend import LocalBackend
from findsee.mode1.capture import _save_frame


def index_demo_scene(backend: LocalBackend) -> str:
    """Return a summary of actual predictions and example questions after an explicit click.

    Validate the entire fixture before publishing the first frame. The evaluator's
    replay runner owns a separate scratch store, so only reuse its input readers.
    """
    from eval.eval_mode1_detect import _read_image
    from eval.eval_mode1_lastseen import load_script

    # The UI accepts no script or path arguments. Verify all pinned image hashes first.
    script = load_script(REPO_ROOT / "tests/fixtures/mode1/lastseen_demo.json", image_root=REPO_ROOT)
    captures = [step for step in script["steps"] if step["kind"] == "capture"]
    frames = [_read_image(script["images"][step["image"]]) for step in captures]

    # Compress the script timeline into the last few minutes. Repeating the scene
    # preserves relative order and does not delete any member's existing sightings.
    backend.prune_expired()
    now = backend._clock()
    labels: dict[str, None] = {}
    for index, (step, frame) in enumerate(zip(captures, frames, strict=True)):
        taken_at = now - timedelta(minutes=len(captures) - index - 1)
        snapshot = _save_frame(frame, step["location"], "web", taken_at)
        # The regular photo path handles JPEG decoding, detector locking and failure cleanup.
        for detection in backend._index(snapshot):
            labels[detection.label] = None

    # Suggest questions only for items the detector actually saw. Never insert oracle boxes.
    found = "\u3001".join(labels) or "\u672a\u5075\u6e2c\u5230\u76ee\u6a19\u7269\u54c1"
    # "Loaded" (zh-TW) matches the button label; the count is the number of demo photos indexed.
    message = f"\u5df2\u8f09\u5165 {len(captures)} \u5f35\u793a\u7bc4\u7167\u7247\u3002\u5075\u6e2c\u7d50\u679c\uff1a{found}\u3002"
    if labels:
        # Full-width quotes already separate the examples; no ASCII spaces in zh-TW text.
        examples = "".join(f"\u300c{label}\u5728\u54ea\u88e1\uff1f\u300d" for label in list(labels)[:3])
        message += f"\u53ef\u4ee5\u554f\uff1a{examples}"
    return message

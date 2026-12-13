"""Check history navigation and the optional high-resolution photo scan without weights."""

from types import SimpleNamespace
from unittest.mock import Mock

import gradio as gr
import numpy as np
import pytest

from findsee.app import AppController, build_app
from findsee.config import TARGET_ITEMS
from findsee.mode1.backend import LocalBackend
from findsee.mode1.detect import ClipRescue, Detector
from findsee.mode1.memory import MemoryStore
from findsee.types import Detection


def test_medium_cli_selects_only_requested_checkpoint(tmp_path, monkeypatch):
    """A medium-model request must not silently load or fetch the small detector."""
    from findsee.app.main import main
    from findsee.mode1 import detect, weights

    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(detect, "MODELS_DIR", tmp_path)
    # Stop at the download seam before any network access or model initialization.
    fetch = Mock(side_effect=OSError("offline"))
    monkeypatch.setattr(weights, "download", fetch)
    with pytest.raises(SystemExit) as error:
        main(["--mode1-model", "medium", "--no-launch"])
    assert error.value.code == 2
    fetch.assert_called_once_with(weights.MEDIUM_WORLD, tmp_path)


def test_browse_distinct_frames_and_handoff(tmp_path, monkeypatch):
    """An uncertain latest match must not hide earlier boxes, even after a store reopen."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "cache"))
    detector = Mock()
    backend = LocalBackend(MemoryStore(), detector=detector)
    remote = TARGET_ITEMS[2]
    # Two boxes in one photo count as one sighting. The last upload is a weak prediction.
    for i in range(7):
        detector.detect.return_value = [
            Detection(remote, 0.36 if i == 6 else 0.9, (8, 8, 32, 32)),
            Detection(remote, 0.31, (40, 40, 60, 60)),
        ]
        backend.index_photo(np.full((80, 80, 3), i * 30, np.uint8), str(i))
    store = MemoryStore()
    assert [s.snapshot.location for s in store.history(remote)] == ["6", "5", "4", "3", "2"]
    # Missing photos should not consume one of the available navigation slots.
    store.history(remote)[1].snapshot.path.unlink()
    assert [s.snapshot.location for s in store.history(remote)] == ["6", "4", "3", "2", "1"]
    controller = AppController(backend=backend)
    app = build_app(controller)
    actions = {event.api_name: event.fn for event in app.fns.values()}
    latest = controller.ask_mode1("remote")
    assert "36%" in latest.answer_text
    text, _, selected, status = actions["older_sighting"](latest)
    assert "2/5" in text and selected.sighting.snapshot.location == "4" and status == ""
    # The handoff must use the older unboxed source, not the newest frame or its overlay.
    assert np.all(controller.handoff_to_mode2(selected).cropped_bgr == 120)
    assert actions["newer_sighting"](selected)[2].sighting == latest.sighting
    with pytest.raises(gr.Error):
        actions["newer_sighting"](latest)
    with pytest.raises(gr.Error):
        actions["older_sighting"](None)


def test_detailed_rechecks_ambiguous_box_without_changing_next_scan():
    """Model the reported 0.36 remote error with a strong second opinion for keys."""
    model = Mock()
    boxes = SimpleNamespace(xyxy=np.array([[4, 4, 40, 40]]), conf=np.array([0.36]), cls=np.array([2]))
    model.predict.return_value = [SimpleNamespace(boxes=boxes)]
    # Only the detailed action should recheck this above-threshold prediction.
    classify = Mock(return_value=np.array([0, 0, 0.02, 0.98, 0, 0, 0]))
    detector = Detector(model=model, rescue=ClipRescue(TARGET_ITEMS, classify=classify))
    frame = np.zeros((80, 80, 3), np.uint8)
    assert detector.detect(frame, detailed=True) == [Detection(TARGET_ITEMS[3], 0.36, (4, 4, 40, 40))]
    assert model.predict.call_args.kwargs["imgsz"] > 640
    assert detector.detect(frame)[0].label == TARGET_ITEMS[2]
    assert model.predict.call_args.kwargs["imgsz"] == 640
    classify.assert_called_once()


def test_detailed_rejects_charm_and_checks_new_targets():
    """A distractor may win without inventing another label, even if the box repeats."""
    model = Mock()
    # The second scale repeats the charm and proposes a separate wallet and phone.
    first = SimpleNamespace(xyxy=np.array([[2, 2, 42, 14]]), conf=np.array([0.36]), cls=np.array([2]))
    extra = SimpleNamespace(
        xyxy=np.array([[2, 2, 42, 14], [50, 50, 80, 80], [100, 40, 120, 70]]),
        conf=np.array([0.6, 0.4, 0.35]), cls=np.array([2, 4, 5]),
    )
    model.predict.side_effect = [[SimpleNamespace(boxes=first)], [SimpleNamespace(boxes=extra)]]
    # Index seven is the first background prompt. An uncertain phone should be ignored.
    classify = Mock(side_effect=[np.eye(8)[7], np.eye(8)[7], np.eye(8)[4], np.full(8, 0.125)])
    detector = Detector(model=model, rescue=ClipRescue(TARGET_ITEMS, classify=classify))
    frame = np.zeros((128, 128, 3), np.uint8)
    assert detector.detect(frame, detailed=True) == [Detection(TARGET_ITEMS[4], 0.4, (50, 50, 80, 80))]
    assert [call.kwargs["imgsz"] for call in model.predict.call_args_list] == [640, 960]
    assert classify.call_args_list[0].args[0].shape == (40, 40, 3)


def test_panorama_crop_has_bounded_padding():
    """A long, thin box must not require a square buffer at the original width."""
    classify = Mock(return_value=np.eye(7)[2])
    rescue = ClipRescue(TARGET_ITEMS, classify=classify)
    # Preserve at least one row when the aspect ratio exceeds the padding limit.
    panorama = np.zeros((1, 4096, 3), dtype=np.uint8)
    box = Detection(TARGET_ITEMS[2], 0.36, (0, 0, 4096, 1))
    assert rescue.check_crop(panorama, box) == TARGET_ITEMS[2]
    assert classify.call_args.args[0].shape == (1280, 1280, 3)

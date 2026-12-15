"""Deleting manually uploaded Mode 1 captures: store semantics, backend rows and the Gradio wiring.

Manual captures (browser photo / webcam, uploaded-video frames, the demo scene) are stored with
``camera == "web"``; fixed-camera captures use a numeric camera id and must never be reachable from the
upload-deletion controls. Every test keeps its JPEGs and SQLite file under pytest's ``tmp_path``.
"""

import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import gradio as gr
import pytest

from findsee.config import DEFAULT_RETENTION_HOURS, ITEM_SYNONYMS
from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore
from findsee.mode1.ui import build_memory_panel
from findsee.types import Detection, Snapshot

# Canonical labels with in-frame boxes; the scores fix the label order inside one capture (highest first).
CUP = Detection(ITEM_SYNONYMS["cup"], 0.91, (2, 3, 12, 14))
KEYS = Detection(ITEM_SYNONYMS["keys"], 0.75, (3, 4, 14, 15))
CUP_LOW = Detection(ITEM_SYNONYMS["cup"], 0.40, (20, 20, 30, 30))  # Second, weaker box of the same label.
NONE_FOUND = "\u672a\u5075\u6e2c\u5230\u7269\u54c1"  # "No item detected" label for an empty capture.


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> MemoryStore:
    """Return a store whose JPEGs, SQLite file and Gradio cache live in this test's scratch folder."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "gradio"))
    return MemoryStore()


@pytest.fixture
def now() -> datetime:
    """Return one aware UTC reference time, so captures can be spaced by whole minutes."""
    return datetime.now(timezone.utc)


def add(store: MemoryStore, name: str, taken: datetime, camera: str = "web", location: str = "kitchen",
        detections: list[Detection] | tuple[Detection, ...] = (CUP,)) -> Snapshot:
    """Create a placeholder JPEG file and record it with the given camera id and detections.

    The file holds no pixels: no code path under test decodes it, and a stray decode would fail visibly.
    """
    snapshot = Snapshot(store.directory / name, taken, location, camera)  # Capture inside the store folder.
    snapshot.path.touch()
    store.record(snapshot, list(detections))
    return snapshot


def table_rows(store: MemoryStore, name: str) -> tuple[int, int]:
    """Count the ``snapshots`` and ``detections`` rows left for one snapshot name, straight from SQLite."""
    with closing(sqlite3.connect(store.database)) as db:
        snapshots = db.execute("SELECT COUNT(*) FROM snapshots WHERE name=?", (name,)).fetchone()[0]
        detections = db.execute("SELECT COUNT(*) FROM detections WHERE name=?", (name,)).fetchone()[0]
    return snapshots, detections


def lock(monkeypatch: pytest.MonkeyPatch, locked_name: str) -> list[str]:
    """Make ``Path.unlink`` raise ``PermissionError`` once for ``locked_name`` (a Windows-locked JPEG).

    Returns the list that records each refused attempt, so a test can prove the lock was hit.
    """
    original: Callable[..., None] = Path.unlink  # Real method, used for every other file and later calls.
    refused: list[str] = []  # Names whose unlink was refused.

    def fake_unlink(self: Path, *args: object, **kwargs: object) -> None:
        """Refuse the first unlink of the locked name; delegate everything else to the real method."""
        if self.name == locked_name and not refused:
            refused.append(self.name)
            raise PermissionError(13, "locked")
        original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fake_unlink)
    return refused


# ---------------------------------------------------------------------------------------------------------
# MemoryStore.uploads / MemoryStore.delete
# ---------------------------------------------------------------------------------------------------------


def test_uploads_lists_only_retained_web_captures_newest_first(store: MemoryStore, now: datetime) -> None:
    """List web captures newest first with distinct labels by score; camera captures are left out."""
    add(store, "old.jpg", now - timedelta(minutes=3), detections=[CUP_LOW, KEYS, CUP])
    add(store, "empty.jpg", now - timedelta(minutes=2), location="hall", detections=[])
    add(store, "cam.jpg", now - timedelta(minutes=1), camera="0")

    uploads = store.uploads()
    assert [upload.name for upload in uploads] == ["empty.jpg", "old.jpg"]
    # The cup appears once although it has two boxes; the strongest box decides the order.
    assert uploads[1].labels == [CUP.label, KEYS.label]
    assert uploads[0].labels == [] and uploads[0].location == "hall"
    # The stored UTC time comes back as the same aware instant.
    assert uploads[1].taken == now - timedelta(minutes=3)


def test_delete_hides_and_removes_file_and_rows(store: MemoryStore, now: datetime) -> None:
    """A deleted upload loses its JPEG, its snapshot row and its detection rows, and no lookup returns it."""
    snapshot = add(store, "web.jpg", now, detections=[CUP, KEYS])
    assert store.delete(["web.jpg", "web.jpg"]) == 1  # Duplicates in the request count once.
    assert not snapshot.path.exists()
    assert table_rows(store, "web.jpg") == (0, 0)
    assert store.last_seen(CUP.label) is None and store.last_seen(KEYS.label) is None
    assert store.uploads() == [] and store.recent_frames(CUP.label) == []


def test_delete_ignores_camera_captures_and_unknown_names(store: MemoryStore, now: datetime) -> None:
    """A fixed-camera capture or an unknown name is untouched and not counted."""
    camera = add(store, "cam.jpg", now, camera="0")
    assert store.delete(["cam.jpg", "missing.jpg"]) == 0
    assert camera.path.is_file() and table_rows(store, "cam.jpg") == (1, 1)
    sighting = store.last_seen(CUP.label)
    assert sighting is not None and sighting.snapshot.path.name == "cam.jpg"


# A sub-folder, a parent-folder escape, a non-JPEG and an empty name; all fail on every OS.
@pytest.mark.parametrize("bad", ["sub/web.jpg", "../web.jpg", "web.png", ""])
def test_delete_rejects_path_like_names_before_any_change(store: MemoryStore, now: datetime, bad: str) -> None:
    """A name that is not a plain JPEG file name in the store raises, and nothing in the list is deleted."""
    snapshot = add(store, "web.jpg", now)
    with pytest.raises(ValueError):
        store.delete(["web.jpg", bad])
    # The valid name listed before the bad one is still there: names are validated before any write.
    assert snapshot.path.is_file() and table_rows(store, "web.jpg") == (1, 1)
    assert [upload.name for upload in store.uploads()] == ["web.jpg"]


def test_locked_file_stays_hidden_and_next_prune_removes_it(
    store: MemoryStore, now: datetime, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    """A JPEG locked during deletion is hidden at once; the next prune deletes its file and rows."""
    snapshot = add(store, "web.jpg", now)
    with monkeypatch.context() as patch:
        refused = lock(patch, "web.jpg")
        with caplog.at_level(logging.WARNING, logger="findsee.mode1.memory"):
            # Counted as deleted: the capture is out of every lookup even though its file remains.
            assert store.delete(["web.jpg"]) == 1
    assert refused == ["web.jpg"]
    assert any("retrying on next prune" in record.getMessage() for record in caplog.records)
    assert snapshot.path.is_file() and table_rows(store, "web.jpg") == (1, 1)
    assert store.last_seen(CUP.label) is None and store.uploads() == []
    # Deleting again neither fails nor counts the capture twice.
    assert store.delete(["web.jpg"]) == 0
    # The retained capture is not expired, yet its marker makes the next prune remove it.
    store.prune(now - timedelta(days=1))
    assert not snapshot.path.exists() and table_rows(store, "web.jpg") == (0, 0)


def test_last_seen_falls_back_to_older_capture(store: MemoryStore, now: datetime) -> None:
    """Deleting the newest upload of an item makes the previous capture its last-seen place again."""
    add(store, "older.jpg", now - timedelta(minutes=5), location="hall")
    add(store, "newer.jpg", now, location="kitchen")
    assert store.last_seen(CUP.label).snapshot.location == "kitchen"
    assert store.delete(["newer.jpg"]) == 1
    sighting = store.last_seen(CUP.label)
    assert sighting is not None and sighting.snapshot.location == "hall"
    assert [entry.snapshot.path.name for entry in store.history(CUP.label)] == ["older.jpg"]


def test_prune_still_counts_expired_rows_after_refactor(store: MemoryStore, now: datetime) -> None:
    """Prune keeps its contract after sharing the removal loop: expired rows of any camera, counted."""
    expired = now - timedelta(hours=DEFAULT_RETENTION_HOURS + 1)  # Older than the retention window.
    add(store, "web_old.jpg", expired)
    add(store, "cam_old.jpg", expired, camera="0")
    kept = add(store, "web_new.jpg", now)
    assert store.prune(now - timedelta(hours=DEFAULT_RETENTION_HOURS)) == 2
    assert [upload.name for upload in store.uploads()] == ["web_new.jpg"] and kept.path.is_file()


# ---------------------------------------------------------------------------------------------------------
# LocalBackend.uploaded_captures / LocalBackend.delete_uploads
# ---------------------------------------------------------------------------------------------------------


def test_uploaded_captures_rows_and_expiry(store: MemoryStore, now: datetime) -> None:
    """Choices read "MM/DD HH:MM room: items" in local time; expired and camera captures are not offered."""
    add(store, "both.jpg", now - timedelta(minutes=1), detections=[KEYS, CUP])
    add(store, "empty.jpg", now, location="hall", detections=[])
    add(store, "cam.jpg", now, camera="0")
    add(store, "expired.jpg", now - timedelta(hours=DEFAULT_RETENTION_HOURS + 1))
    choices = LocalBackend(store).uploaded_captures()

    def stamp(minutes: int) -> str:
        """Format ``now - minutes`` the way the selector does (local time, minute precision)."""
        return (now - timedelta(minutes=minutes)).astimezone().strftime("%m/%d %H:%M")

    assert choices == [
        (f"{stamp(0)} hall\uff1a{NONE_FOUND}", "empty.jpg"),
        (f"{stamp(1)} kitchen\uff1a{CUP.label}\u3001{KEYS.label}", "both.jpg"),
    ]
    # The expired capture was pruned by the listing itself.
    assert not (store.directory / "expired.jpg").exists()


def test_delete_all_uploads_keeps_camera_captures(store: MemoryStore, now: datetime) -> None:
    """Delete-all removes every web capture and leaves fixed-camera captures and their sightings."""
    add(store, "web1.jpg", now - timedelta(minutes=2))
    add(store, "web2.jpg", now - timedelta(minutes=1), detections=[KEYS])
    camera = add(store, "cam.jpg", now - timedelta(minutes=3), camera="0", location="desk")
    backend = LocalBackend(store)
    assert backend.delete_uploads() == 2
    assert backend.uploaded_captures() == [] and camera.path.is_file()
    # Only the camera's cup sighting is left in the recent table.
    assert [row[:2] for row in backend.recent_sightings()] == [[CUP.label, "desk"]]
    assert backend.delete_uploads(["cam.jpg"]) == 0 and camera.path.is_file()


# ---------------------------------------------------------------------------------------------------------
# Gradio wiring in build_memory_panel
# ---------------------------------------------------------------------------------------------------------


def build(backend: LocalBackend) -> tuple[gr.Blocks, dict, list]:
    """Build the panel headlessly with stand-in answer and voice outputs; return demo, events by name, voice."""
    with gr.Blocks(analytics_enabled=False) as demo:
        # Part D's answer text, boxed image, saved answer state and handoff status, in the app's order.
        answer_outputs = [gr.Textbox(), gr.Image(), gr.State(), gr.Textbox()]
        # Part B's transcript, spoken answer and voice status.
        voice = [gr.Textbox(), gr.Audio(), gr.Textbox()]
        build_memory_panel(demo, backend, answer_outputs, clear_outputs=voice)
    # Callback name -> event; the panel's own callbacks have unique names.
    events = {getattr(event.fn, "__name__", ""): event for event in demo.fns.values()}
    return demo, events, voice


def test_delete_selected_requires_selection_and_confirmation(store: MemoryStore, now: datetime) -> None:
    """Without a ticked box or a selection nothing is deleted and a plain error is shown."""
    add(store, "web.jpg", now)
    _, events, _ = build(LocalBackend(store))
    delete_selected = events["delete_selected_uploads"].fn
    delete_all = events["delete_all_uploads"].fn
    for call in (lambda: delete_selected(["web.jpg"], False), lambda: delete_selected([], True),
                 lambda: delete_selected(None, True), lambda: delete_all(False)):
        with pytest.raises(gr.Error):
            call()
    assert [upload.name for upload in store.uploads()] == ["web.jpg"]


def test_delete_selected_refreshes_list_table_and_clears_answers(store: MemoryStore, now: datetime) -> None:
    """A confirmed deletion returns one value per output: status, list, unticked box, table, resets."""
    add(store, "older.jpg", now - timedelta(minutes=2), location="hall")
    add(store, "newer.jpg", now, location="kitchen")
    _, events, voice = build(LocalBackend(store))
    event = events["delete_selected_uploads"]
    # The selector and the confirmation box are the event's inputs.
    selector, confirm = event.inputs
    assert isinstance(selector, gr.Dropdown) and selector.multiselect and isinstance(confirm, gr.Checkbox)

    result = event.fn(["newer.jpg"], True)
    assert len(result) == len(event.outputs) == 3 + 1 + 4 + 3
    status, picker, ticked, rows, *rest = result
    assert status == "\u5df2\u522a\u9664 1 \u5f35\u7167\u7247\u3002"  # "Deleted 1 photo."
    assert [value for _, value in picker.choices] == ["older.jpg"] and ticked is False
    assert rows[0][:2] == [CUP.label, "hall"]  # The table falls back to the older capture.
    assert rest == ["", None, None, "", None, None, None]  # Answer outputs, then the three voice outputs.
    assert all(component in event.outputs for component in voice)

    # Deleting the same, now missing, capture again reports that nothing was left to delete.
    status, *_ = event.fn(["newer.jpg"], True)
    assert status == "\u6c92\u6709\u53ef\u522a\u9664\u7684\u7167\u7247\uff0c\u6e05\u55ae\u5df2\u66f4\u65b0\u3002"


def test_delete_all_button_keeps_camera_captures(store: MemoryStore, now: datetime) -> None:
    """The delete-all button removes every upload, keeps camera captures and has the same outputs."""
    add(store, "web1.jpg", now - timedelta(minutes=1))
    add(store, "web2.jpg", now)
    camera = add(store, "cam.jpg", now - timedelta(minutes=2), camera="0", location="desk")
    _, events, _ = build(LocalBackend(store))
    event = events["delete_all_uploads"]
    result = event.fn(True)
    assert len(result) == len(event.outputs)
    assert result[0] == "\u5df2\u522a\u9664 2 \u5f35\u7167\u7247\u3002" and result[1].choices == []
    assert result[3][0][:2] == [CUP.label, "desk"] and camera.path.is_file()


def test_delete_error_shows_plain_message_without_paths(
    store: MemoryStore, now: datetime, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    """A store failure becomes a plain zh-TW error; neither the UI nor the log shows the machine path."""
    add(store, "web.jpg", now)
    backend = LocalBackend(store)
    secret = "C:/Users/someone/private/web.jpg"  # Path-like text a real OSError message could carry.

    def fail(names: list[str] | None = None) -> int:
        """Stand-in for LocalBackend.delete_uploads that fails like a locked database."""
        raise sqlite3.OperationalError(f"database is locked: {secret}")

    monkeypatch.setattr(backend, "delete_uploads", fail)
    _, events, _ = build(backend)
    with caplog.at_level(logging.ERROR, logger="findsee.mode1.ui"):
        with pytest.raises(gr.Error) as error:
            events["delete_selected_uploads"].fn(["web.jpg"], True)
    assert secret not in str(error.value) and "\u522a\u9664\u5931\u6557" in str(error.value)
    assert "OperationalError" in caplog.text and secret not in caplog.text


def test_upload_list_refreshes_on_load_refresh_and_every_indexing_action(store: MemoryStore) -> None:
    """Page load, refresh, scene, photo, detailed photo and video all return the selector and an unticked box."""
    demo, events, _ = build(LocalBackend(store))
    selector, confirm = events["delete_selected_uploads"].inputs
    refresh = events["refresh_memory_panel"]
    assert refresh.outputs[1:] == [selector, confirm]
    # One registration is the page load and one the refresh button (both use the same callback).
    loads = [event for event in demo.fns.values() if getattr(event.fn, "__name__", "") == "refresh_memory_panel"]
    assert len(loads) == 2
    assert any(target[1] == "load" for event in loads for target in event.targets)
    rows, picker, ticked = refresh.fn()
    assert rows == [] and picker.choices == [] and ticked is False
    for name in ("load_demo_scene", "index_photo", "index_detailed_photo", "index_video"):
        # The selector and its confirmation box are the last two outputs of each indexing action.
        assert events[name].outputs[-2:] == [selector, confirm], name


def add_jpeg(store: MemoryStore, name: str, taken: datetime, camera: str = "web",
             size: tuple[int, int] = (600, 900)) -> Snapshot:
    """Record a capture backed by a real, decodable JPEG of ``size`` (height, width) pixels (flat grey)."""
    import cv2  # Encode the synthetic frame exactly like real snapshots are stored.
    import numpy as np  # Synthetic pixels; no people or personal data.

    snapshot = Snapshot(store.directory / name, taken, "kitchen", camera)
    ok, encoded = cv2.imencode(".jpg", np.full((*size, 3), 128, dtype=np.uint8))
    assert ok
    snapshot.path.write_bytes(encoded.tobytes())
    store.record(snapshot, [CUP])
    return snapshot


def test_upload_previews_show_selected_uploads_only(store: MemoryStore, now: datetime) -> None:
    """Previews: selected manual uploads, downscaled RGB, captioned like the list; others are skipped."""
    from findsee.mode1.backend import PREVIEW_MAX_SIDE

    add_jpeg(store, "a.jpg", now - timedelta(minutes=2))
    add_jpeg(store, "cam.jpg", now - timedelta(minutes=1), camera="0")  # fixed camera: never previewed
    backend = LocalBackend(store)
    captions = dict((value, label) for label, value in backend.uploaded_captures())  # name -> list label
    previews = backend.upload_previews(["a.jpg", "cam.jpg", "missing.jpg", "a.jpg"])  # duplicates collapse
    assert len(previews) == 1
    image, caption = previews[0]
    assert caption == captions["a.jpg"]
    assert image.dtype.name == "uint8" and image.shape[2] == 3 and max(image.shape[:2]) == PREVIEW_MAX_SIDE
    assert backend.upload_previews([]) == [] and backend.upload_previews(None) == []


def test_upload_previews_skip_deleted_and_broken_files(store: MemoryStore, now: datetime) -> None:
    """A deleted capture or an undecodable file simply has no preview (never an error)."""
    add_jpeg(store, "gone.jpg", now - timedelta(minutes=3))
    add(store, "broken.jpg", now - timedelta(minutes=2))  # empty placeholder file: not decodable
    backend = LocalBackend(store)
    backend.delete_uploads(["gone.jpg"])
    assert backend.upload_previews(["gone.jpg", "broken.jpg"]) == []


def test_preview_gallery_follows_the_selection(store: MemoryStore, now: datetime) -> None:
    """The panel has a gallery fed by every selection change (including refresh and deletion resets)."""
    add_jpeg(store, "a.jpg", now - timedelta(minutes=1))
    demo, events, _ = build(LocalBackend(store))
    selector = events["delete_selected_uploads"].inputs[0]
    preview = events["preview_selected"]
    assert preview.inputs == [selector] and isinstance(preview.outputs[0], gr.Gallery)
    assert any(target[1] == "change" for target in preview.targets)  # .change: fires on resets too
    assert len(preview.fn(["a.jpg"])) == 1 and preview.fn([]) == []

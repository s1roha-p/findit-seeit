"""Check personal registration and visual retrieval without camera or downloaded weights."""

import sqlite3
from unittest.mock import Mock

import cv2
import gradio as gr
import numpy as np
import pytest

from findsee.app import AppController, build_app
from findsee.config import TARGET_ITEMS
from findsee.mode1.backend import LocalBackend
from findsee.mode1.memory import MemoryStore
from findsee.mode1.personal import PersonalItems
from findsee.types import Detection


@pytest.fixture
def backend(tmp_path, monkeypatch):
    """Keep the registry, cache and scene JPEGs under this test's directory."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(tmp_path / "cache"))
    return LocalBackend(MemoryStore(), detector=Mock())


def test_registration_is_not_a_sighting(backend):
    """Profiles survive reopening, use unique names and delete independently."""
    items = PersonalItems(backend.store)
    photo = np.full((80, 80, 3), 100, np.uint8)
    for index, label in enumerate(TARGET_ITEMS):
        items.register(f"Item {index}", label, [photo])
    assert len(PersonalItems(MemoryStore()).names()) == 7
    assert not backend.recent_sightings()
    assert not list(backend.store.directory.glob("*.jpg"))
    with pytest.raises(sqlite3.IntegrityError):
        items.register(" item 0 ", TARGET_ITEMS[1], [photo])
    for name, category, photos in [("", TARGET_ITEMS[0], [photo]), ("x", "invalid", [photo]),
                                   ("x", TARGET_ITEMS[0], []), ("x", TARGET_ITEMS[0], [photo] * 4)]:
        with pytest.raises(ValueError):
            items.register(name, category, photos)
    items.delete("Item 0")
    assert len(items.names()) == 6
    with pytest.raises(ValueError):
        items.search("Item 0")


def test_two_wallets_one_frame_and_reopen(backend):
    """The lower confidence box can match the reference better than the category winner."""
    wallet = TARGET_ITEMS[4]
    blue = np.full((100, 100, 3), (255, 0, 0), np.uint8)
    red = blue[:, :, ::-1].copy()
    backend._detector.detect.return_value = [
        Detection(wallet, 0.91, (0, 0, 100, 100)), Detection(wallet, 0.4, (100, 0, 200, 100)),
    ]
    backend.index_photo(np.hstack((red, blue)), "Desk")
    backend._detector.detect.return_value = [Detection(wallet, 0.8, (0, 0, 100, 100))]
    backend.index_photo(red, "Kitchen")
    items = PersonalItems(backend.store)
    items.register("Blue wallet", wallet, [blue, blue.copy()])
    matches = PersonalItems(MemoryStore()).search("Blue wallet")
    assert len(matches) == 1 and matches[0].snapshot.location == "Desk"
    assert matches[0].box == (100, 0, 200, 100)
    assert backend.last_seen(wallet)[0].snapshot.location == "Kitchen"
    items.delete("Blue wallet")
    assert backend.last_seen(wallet)[0].snapshot.location == "Kitchen"


def test_textured_reference_can_recover_an_empty_scene(backend):
    """A rotated distinctive pattern can match without any detector box."""
    rng = np.random.default_rng(13)
    reference = rng.integers(0, 256, (200, 260, 3), dtype=np.uint8)
    scene = np.zeros((450, 550, 3), np.uint8)
    scene[50:310, 100:300] = cv2.rotate(reference, cv2.ROTATE_90_CLOCKWISE)
    backend._detector.detect.return_value = []
    backend.index_photo(scene, "Study")
    items = PersonalItems(backend.store)
    items.register(" patterned ", TARGET_ITEMS[5], [reference])
    match, = items.search("patterned")
    assert np.allclose(match.box, (100, 50, 300, 310), atol=6)
    assert not backend.recent_sightings()


def test_ui_register_find_and_delete(backend):
    """The picker drives a separate gallery and requires confirmation for deletion."""
    backend._detector.detect.return_value = [Detection(TARGET_ITEMS[2], 0.6, (0, 0, 96, 96))]
    backend.index_photo(np.zeros((96, 96, 3), np.uint8), "Desk")
    app = build_app(AppController(backend=backend))
    callbacks = {event.api_name: event.fn for event in app.fns.values()}
    name = "\u6211\u7684\u9059\u63a7\u5668"
    photo = np.zeros((96, 96, 3), np.uint8)
    saved = callbacks["register_personal"](name, TARGET_ITEMS[2], photo, None, None)
    # The zh-TW-only status still ends with "registered" (Gemini zh-TW review dropped "/ English").
    assert saved[1].endswith("\u5df2\u767b\u8a18\u3002") and saved[-3:] == (None, None, None)
    _, gallery = callbacks["find_personal"](name)
    assert len(gallery) == 1 and "Desk" in gallery[0][1]
    with pytest.raises(gr.Error):
        callbacks["delete_personal"](name, False)
    callbacks["delete_personal"](name, True)
    assert not PersonalItems(backend.store).names()


def test_search_bounds_and_missing_images(backend):
    """Search only the latest twenty scenes, skipping missing and corrupt files."""
    cup = TARGET_ITEMS[6]
    frame = np.full((72, 72, 3), 160, np.uint8)
    backend._detector.detect.return_value = [Detection(cup, 0.81, (0, 0, 72, 72))]
    items = PersonalItems(backend.store)
    items.register("Gray", cup, [frame])
    for index in range(21):
        backend.index_photo(frame, str(index))
    assert [m.snapshot.location for m in items.search("Gray")] == ["20", "19", "18"]
    # Simulate an interrupted write and a concurrent retention sweep.
    recent = backend.store.recent_frames(cup)
    assert len(recent) == 20 and recent[-1][0].location == "1"
    recent[0][0].path.write_bytes(b"bad jpeg")
    recent[1][0].path.unlink()
    assert items.search("Gray")[0].snapshot.location == "18"


def test_ui_skips_corrupt_candidate_and_locate_clamps_odd_bounds(backend, monkeypatch):
    """UI preview skips a JPEG corrupted after search, and _locate stays within odd scene bounds."""
    from findsee.mode1 import personal as personal_mod

    rng = np.random.default_rng(19)
    reference = rng.integers(0, 256, (200, 260, 3), dtype=np.uint8)
    odd_scene = np.zeros((451, 551, 3), np.uint8)
    odd_scene[50:310, 100:300] = cv2.rotate(reference, cv2.ROTATE_90_CLOCKWISE)
    backend._detector.detect.return_value = []
    backend.index_photo(odd_scene, "Hall")
    items = PersonalItems(backend.store)
    items.register("OddPattern", TARGET_ITEMS[5], [reference])
    match, = items.search("OddPattern")
    x1, y1, x2, y2 = match.box
    assert 0 <= x1 < x2 <= 551 and 0 <= y1 < y2 <= 451

    # Corrupt the JPEG between registry.search() and UI read_snapshot() without crashing UI.
    app = build_app(AppController(backend=backend))
    callbacks = {event.api_name: event.fn for event in app.fns.values()}
    real_search = PersonalItems.search

    def corrupt_after_search(self, item_name):
        """Return search candidates after simulating post-search JPEG corruption."""
        hits = real_search(self, item_name)
        hits[0].snapshot.path.write_bytes(b"corrupt")
        return hits

    monkeypatch.setattr(personal_mod.PersonalItems, "search", corrupt_after_search)
    status, gallery = callbacks["find_personal"]("OddPattern")
    assert gallery == [] and "\u627e\u4e0d\u5230\u76f8\u4f3c" in status  # zh-TW "no similar item found"

"""Local reference matching for named items, independent of last-seen records."""

from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3
import unicodedata

import cv2
import numpy as np

from findsee.config import TARGET_ITEMS
from findsee.mode1.capture import read_snapshot
from findsee.mode1.memory import MemoryStore
from findsee.types import Snapshot


@dataclass
class Candidate:
    """One unconfirmed visual match, with the box in original snapshot coordinates."""

    snapshot: Snapshot
    box: tuple[int, int, int, int]
    similarity: float


def _features(frame: np.ndarray, side: int) -> tuple:
    """Bound feature extraction cost and return keypoints in resized coordinates."""
    height, width = frame.shape[:2]
    scale = min(1.0, side / max(height, width))
    if scale < 1:
        frame = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))),
                           interpolation=cv2.INTER_AREA)
    # Short edge exclusion keeps distinctive details near the rim of a small item.
    engine = cv2.ORB_create(nfeatures=500 if side == 480 else 1800, edgeThreshold=12)
    points, descriptors = engine.detectAndCompute(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), None)
    return frame, scale, (height, width), np.asarray([point.pt for point in points], np.float32), descriptors


def _appearance(frame: np.ndarray) -> np.ndarray:
    """Describe color and coarse layout for low-texture, same-category candidates."""
    # A small Lab grid tolerates JPEG noise. A histogram is less sensitive to rotation.
    lab = cv2.cvtColor(cv2.resize(frame, (48, 48), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB)
    hist = cv2.calcHist([lab], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3).ravel()
    grid = cv2.resize(lab, (4, 4), interpolation=cv2.INTER_AREA).ravel()
    return np.concatenate((np.sqrt(hist / hist.sum()), grid / 255.0))


def _reference(frame: np.ndarray) -> dict:
    """Serialize only visual descriptors. Registration never creates a snapshot."""
    if (not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3
            or frame.dtype != np.uint8 or min(frame.shape[:2]) < 32):
        raise ValueError("Use a color close-up at least 32 pixels on each side.")
    image, _, _, points, descriptors = _features(frame, 480)
    return dict(shape=image.shape[:2], appearance=_appearance(image).tolist(), points=points.tolist(),
                descriptors=descriptors.tobytes().hex() if descriptors is not None else "")


def _locate(ref: dict, scene: tuple) -> tuple | None:
    """Find a textured object by geometric agreement even without a category box."""
    image, scale, (orig_h, orig_w), points, descriptors = scene
    if not ref["descriptors"] or descriptors is None or len(descriptors) < 2:
        return None
    source = np.frombuffer(bytes.fromhex(ref["descriptors"]), dtype=np.uint8).reshape(-1, 32)
    matches = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(source, descriptors, k=2)
    # Reject repeated patterns with two similarly good matches, guarding short kNN pairs.
    good = [pair[0] for pair in matches if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance]
    if len(good) < 8:
        return None
    before = np.float32([ref["points"][m.queryIdx] for m in good])
    after = np.float32([points[m.trainIdx] for m in good])
    transform, mask = cv2.estimateAffinePartial2D(before, after, ransacReprojThreshold=3)
    if transform is None or int(mask.sum()) < max(8, len(good) * 0.5):
        return None
    # Do not project a whole object from one tiny cluster of features.
    h, w = ref["shape"]
    inliers = before[mask.ravel().astype(bool)]
    if cv2.contourArea(cv2.convexHull(inliers)) < 0.02 * h * w:
        return None
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    mapped = corners @ transform[:, :2].T + transform[:, 2]
    x, y = np.maximum(mapped.min(axis=0), 0)
    right, bottom = np.minimum(mapped.max(axis=0), image.shape[1::-1])
    if min(right - x, bottom - y) < 12:
        return None
    # Convert resized match coordinates back and clamp strictly within original scene bounds.
    x1, y1, x2, y2 = (round(float(v / scale)) for v in (x, y, right, bottom))
    x1, y1 = max(0, min(orig_w, x1)), max(0, min(orig_h, y1))
    x2, y2 = max(0, min(orig_w, x2)), max(0, min(orig_h, y2))
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1, y1, x2, y2), int(mask.sum())


def _similarity(ref: dict, crop: np.ndarray) -> float:
    """Rank existing boxes by a blend of color overlap and rotation-tolerant layout."""
    a, b = np.asarray(ref["appearance"]), _appearance(crop)
    layout = b[512:].reshape(4, 4, 3)
    delta = min(np.abs(a[512:] - np.rot90(layout, k).ravel()).mean() for k in range(4))
    return float(0.65 * (a[:512] @ b[:512]) + 0.35 * max(0, 1 - 4 * delta))


class PersonalItems:
    """Named appearance profiles shared by clients of this local app installation."""

    def __init__(self, store: MemoryStore):
        """Use the runtime database, keeping reference features separate from detections."""
        self.store = store
        with closing(store._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS personal_items (
                key TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, features TEXT NOT NULL
            )""")

    def names(self) -> list[str]:
        """List registered names for the local picker without reading feature payloads."""
        with closing(self.store._connect()) as db:
            return [r[0] for r in db.execute("SELECT name FROM personal_items ORDER BY key")]

    def register(self, name: str, category: str, photos: list[np.ndarray]) -> str:
        """Create a profile atomically from one to three BGR close-ups."""
        name = unicodedata.normalize("NFKC", name or "").strip()
        if not 1 <= len(name) <= 48 or not name.isprintable() or any(c in name for c in "<>"):
            raise ValueError("Enter a short item name (1-48 characters).")
        if category not in TARGET_ITEMS or not 1 <= len(photos) <= 3:
            raise ValueError("Choose a category and one to three reference photos.")
        payload = json.dumps([_reference(photo) for photo in photos])
        with closing(self.store._connect()) as db, db:
            # Duplicate display names must not silently replace a saved profile.
            db.execute("INSERT INTO personal_items VALUES (?, ?, ?, ?)",
                       (name.casefold(), name, category, payload))
        return name

    def delete(self, name: str) -> None:
        """Remove only the selected profile. Retained scene history is independent."""
        with closing(self.store._connect()) as db, db:
            db.execute("DELETE FROM personal_items WHERE name=?", (name,))

    def search(self, name: str) -> list[Candidate]:
        """Return up to three similar scenes from the latest twenty retained frames."""
        with closing(self.store._connect()) as db:
            row = db.execute("SELECT category, features FROM personal_items WHERE name=?", (name,)).fetchone()
        if row is None:
            raise ValueError("Select an existing item.")
        category, payload = row
        refs = json.loads(payload)
        candidates = []
        # Uniform references have no usable local keypoints. Avoid computing
        # scene descriptors in this case and compare only existing category boxes.
        textured = any(ref["descriptors"] for ref in refs)
        for snapshot, boxes in self.store.recent_frames(category):
            if not boxes and not textured:
                continue
            try:
                frame = read_snapshot(snapshot)
            except (FileNotFoundError, ValueError, OSError):
                continue  # Pruned, unreadable, or locked JPEGs cannot provide visual evidence.
            scene = _features(frame, 1280) if textured else None
            matches = []
            for ref in refs:
                located = _locate(ref, scene) if scene is not None else None
                if located:
                    # Geometrically consistent detail outranks broad color similarity.
                    box, count = located
                    matches.append(Candidate(snapshot, box, 1 + count / 500))
                for detection in boxes:
                    x, y, right, bottom = detection.box
                    crop = frame[y:bottom, x:right]
                    if crop.size:
                        score = _similarity(ref, crop)
                        if score >= 0.5:
                            matches.append(Candidate(snapshot, detection.box, score))
            if matches:
                candidates.append(max(matches, key=lambda match: match.similarity))
        # Stable ordering retains newest-first ties. Never write a guess into history.
        return sorted(candidates, key=lambda match: -match.similarity)[:3]

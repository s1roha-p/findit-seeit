"""Editable Mode 1 quick-search list: validation, loading and atomic saving (Part D).

The unified app shows one \u300c\u5feb\u901f\u67e5\u8a62\uff1a<item>\u300d button per entry of this list. The user edits the list in
the \u300c\u7de8\u8f2f\u5feb\u901f\u67e5\u8a62\u300d panel; this module holds the UI-independent rules so they can be tested without Gradio:

- Allowed entries are canonical item names that the active backend's ``parse_query`` resolves to themselves
  (the same parse used by ``AppController.ask_mode1``), so every button gives a real answer path.
- A list holds 1..``MAX_QUICK_ITEMS`` entries, no duplicates; its order is the button order.
- With a persistent path (local backend) the list is stored as a UTF-8 JSON array of labels, written through a
  temporary file in the same folder and ``os.replace`` (atomic on Windows, macOS and Linux). An unreadable or
  invalid file falls back to the default list (logged, never raised); entries no longer allowed are dropped.
- Without a path (offline demo) nothing is ever written: edits live only in the caller's session state.

Source encoding: pure 7-bit ASCII with ``\\uXXXX`` escapes for zh-TW, like ``findsee.app.main``.
"""

from __future__ import annotations

import json  # Serialize the list as a plain JSON array of label strings.
import logging  # Report ignored or broken settings files to the server log (never to the browser).
import os  # os.replace for the atomic swap and os.close for the mkstemp descriptor.
import tempfile  # mkstemp creates the temporary file beside the target for an atomic replace.
from collections.abc import Callable, Iterable  # Parameter types of the pure helpers below.
from pathlib import Path  # Cross-platform settings path handling.

from findsee.config import TARGET_ITEMS  # Canonical household targets, in their documented order.

# Public names of this module.
__all__ = [
    "MAX_QUICK_ITEMS",
    "QUICK_ITEMS_FILENAME",
    "QuickItems",
    "QuickItemsError",
    "allowed_quick_items",
    "validate_quick_items",
]

# Module logger: file problems are logged with the exception class only (no file contents).
_LOGGER = logging.getLogger(__name__)

# Upper bound on the number of quick buttons (int, entries); also the size of the UI's fixed button pool.
MAX_QUICK_ITEMS: int = 12

# File name of the saved list inside ``findsee.config.get_runtime_data_dir()`` (git-ignored runtime folder).
QUICK_ITEMS_FILENAME: str = "quick_items.json"


class QuickItemsError(ValueError):
    """A proposed quick-search list breaks one of the list rules.

    Attributes:
        reason: machine-readable cause, one of ``"type"`` (not a list of strings), ``"empty"`` (no entry),
            ``"too_many"`` (more than ``MAX_QUICK_ITEMS``), ``"duplicate"`` (an entry repeated) or
            ``"unknown"`` (an entry the search cannot resolve). The UI maps it to a zh-TW message.
    """

    def __init__(self, reason: str, message: str) -> None:
        """Store the ``reason`` code and pass the ASCII ``message`` to ``ValueError``."""
        super().__init__(message)
        # Stable cause code for callers; the English message is for logs and tests only.
        self.reason: str = reason


def allowed_quick_items(
    defaults: Iterable[str],
    parse: Callable[[str], str | None],
    candidates: Iterable[str] = TARGET_ITEMS,
) -> tuple[str, ...]:
    """Return the labels a quick button may carry, defaults first, each resolved by ``parse``.

    Args:
        defaults: today's default buttons (``AppController.known_demo_items()``), kept first in their order.
        parse: function mapping a question to its canonical item (``backend.parse_query(text).item``), or None.
        candidates: further labels to offer after the defaults (default: ``findsee.config.TARGET_ITEMS``).

    Returns:
        Ordered tuple of unique labels ``x`` with ``parse(x) == x``: a button with that label is answered by
        the same lookup as typing it. Labels the search does not resolve to themselves are left out.
    """
    # Ordered, duplicate-free result; a dict keeps insertion order and gives O(1) membership checks.
    allowed: dict[str, None] = {}
    for label in (*defaults, *candidates):
        # Skip non-strings and repeats before calling the backend's parser.
        if not isinstance(label, str) or label in allowed:
            continue
        # Offer the label only when the real query parser maps it back onto itself.
        if parse(label) == label:
            allowed[label] = None
    return tuple(allowed)


def validate_quick_items(items: object, allowed: Iterable[str]) -> tuple[str, ...]:
    """Check a proposed list against the rules and return it as a tuple in the given order.

    Args:
        items: proposed list (from the multiselect dropdown: a list of label strings in selection order).
        allowed: labels permitted by ``allowed_quick_items``.

    Returns:
        The same entries as a tuple, order preserved.

    Raises:
        QuickItemsError: with ``reason`` ``"type"``, ``"empty"``, ``"too_many"``, ``"duplicate"`` or
            ``"unknown"`` (checked in that order).
    """
    # Accept only a list/tuple of strings; a bare string would otherwise iterate per character.
    if not isinstance(items, (list, tuple)) or not all(isinstance(entry, str) for entry in items):
        raise QuickItemsError("type", "quick items must be a list of strings")
    # A row without any quick button is not allowed: keep at least one entry.
    if not items:
        raise QuickItemsError("empty", "at least one quick item is required")
    # The UI owns exactly MAX_QUICK_ITEMS pooled buttons, so longer lists cannot be shown.
    if len(items) > MAX_QUICK_ITEMS:
        raise QuickItemsError("too_many", f"at most {MAX_QUICK_ITEMS} quick items are allowed")
    # Two buttons with the same label would only duplicate the same query.
    if len(set(items)) != len(items):
        raise QuickItemsError("duplicate", "quick items must not repeat")
    # Every label must be answerable by the search (see allowed_quick_items).
    allowed_set: set[str] = set(allowed)
    if any(entry not in allowed_set for entry in items):
        raise QuickItemsError("unknown", "quick items must be chosen from the allowed labels")
    return tuple(items)


class QuickItems:
    """The quick-search list of one app instance: defaults, allowed labels and optional file storage.

    ``path`` set (local backend): ``load`` reads the saved file, ``save`` writes it atomically and ``reset``
    removes it so the defaults apply again. ``path`` None (offline demo): no method touches the disk and the
    caller keeps the edited list in per-session state.
    """

    def __init__(self, defaults: Iterable[str], allowed: Iterable[str], path: Path | None = None) -> None:
        """Store the rules and the storage location.

        Args:
            defaults: default list (``known_demo_items()``); restricted to ``allowed`` and capped at
                ``MAX_QUICK_ITEMS`` so the default itself always passes validation.
            allowed: labels permitted on a button (``allowed_quick_items``).
            path: JSON file for persistence, or None for a session-only list.

        Raises:
            ValueError: no default label is allowed (the app would have no quick button to fall back to).
        """
        # Ordered tuple of permitted labels; the dropdown offers them in this order.
        self.allowed: tuple[str, ...] = tuple(allowed)
        # Allowed set for fast membership tests in the loader.
        allowed_set: set[str] = set(self.allowed)
        # Default list, kept in its given order, filtered and capped so it is always a valid list.
        self.defaults: tuple[str, ...] = tuple(
            dict.fromkeys(label for label in defaults if label in allowed_set)
        )[:MAX_QUICK_ITEMS]
        if not self.defaults:
            raise ValueError("no default quick item is answerable by the search")
        # Settings file path (Path) or None when edits must stay in the browser session.
        self.path: Path | None = path

    @property
    def persistent(self) -> bool:
        """True when edits are written to ``path`` (local backend), False for a session-only list."""
        return self.path is not None

    def load(self) -> tuple[str, ...]:
        """Return the saved list, or the defaults when nothing usable is saved.

        A missing file is the normal first-start case and is not logged. An unreadable file, invalid JSON
        or a value that is not a list falls back to the defaults with a warning. Entries that are not
        strings, no longer allowed, or repeated are dropped (logged); an empty remainder gives the defaults.
        Never raises for file problems.
        """
        # Session-only mode never reads the disk.
        if self.path is None:
            return self.defaults
        try:
            # Explicit UTF-8: the labels are Traditional Chinese on every platform.
            raw: object = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            # Nothing saved yet: the defaults apply silently.
            return self.defaults
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            # Unreadable or corrupt settings must never stop the app; report only the exception class.
            _LOGGER.warning("Quick-search list unreadable (%s); using the default list", type(exc).__name__)
            return self.defaults
        if not isinstance(raw, list):
            _LOGGER.warning("Quick-search list is not a JSON list; using the default list")
            return self.defaults
        # Allowed set for the per-entry filter below.
        allowed_set: set[str] = set(self.allowed)
        # Keep valid entries in saved order; dict.fromkeys removes repeats while preserving order.
        kept: tuple[str, ...] = tuple(
            dict.fromkeys(entry for entry in raw if isinstance(entry, str) and entry in allowed_set)
        )[:MAX_QUICK_ITEMS]
        if len(kept) != len(raw):
            # Counts only: labels may be personal wording, so they are not written to the log.
            _LOGGER.info("Quick-search list: dropped %d of %d saved entries", len(raw) - len(kept), len(raw))
        return kept or self.defaults

    def save(self, items: object) -> tuple[str, ...]:
        """Validate ``items`` and, when persistent, store them atomically; return the accepted tuple.

        Raises:
            QuickItemsError: the list breaks a rule (nothing is written).
            OSError: the file could not be written (the previous file, if any, is left unchanged).
        """
        # Validate first so an invalid list never reaches the disk.
        accepted: tuple[str, ...] = validate_quick_items(items, self.allowed)
        if self.path is not None:
            self._write_atomic(accepted)
        return accepted

    def reset(self) -> tuple[str, ...]:
        """Return the defaults and, when persistent, delete the saved file so future defaults apply.

        Raises:
            OSError: the saved file exists but could not be removed.
        """
        if self.path is not None:
            # missing_ok: resetting twice, or before any save, is not an error.
            self.path.unlink(missing_ok=True)
        return self.defaults

    def _write_atomic(self, items: tuple[str, ...]) -> None:
        """Write ``items`` as a UTF-8 JSON array via a sibling temporary file and ``os.replace``."""
        # Narrow the Optional for type checkers; save() only calls this when a path is set.
        assert self.path is not None
        # Folder of the settings file; created on the first save only (never at import or load).
        folder: Path = self.path.parent
        folder.mkdir(parents=True, exist_ok=True)
        # Temporary file in the same folder, so os.replace stays on one filesystem and is atomic.
        handle, temp_name = tempfile.mkstemp(prefix=".quick_items-", suffix=".tmp", dir=folder)
        # Path of the temporary file, removed below if anything fails before the swap.
        temp_path = Path(temp_name)
        try:
            # Hand the descriptor to a text stream (UTF-8, LF newlines); closing it closes the descriptor.
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
                # ensure_ascii=False keeps the labels readable in the file; indent for hand inspection.
                json.dump(list(items), stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            # Atomically swap the complete new file into place (readers see the old or the new list).
            os.replace(temp_path, self.path)
        except BaseException:
            # Leave no half-written temporary file behind; re-raise the original error.
            temp_path.unlink(missing_ok=True)
            raise

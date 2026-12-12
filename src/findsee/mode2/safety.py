"""Mode 2 medication safety helpers (Part C): OCR disclaimer constants and formatter.

Policy source: ``docs/project/DATA_POLICY.md`` (Medication safety section).
Mode 2 enhances images to make text easier to see; it does not interpret prescriptions. Any OCR read-out in the app
carries the Traditional Chinese disclaimer label and is never presented as a dosage instruction.

Public interface (``work/gemini-main/C-20261129T1720Z-gemini-9a4e/LANES.md`` section 1.1):

- ``MEDICATION_DISCLAIMER``: the exact Traditional Chinese disclaimer string required by ``DATA_POLICY.md``.
- ``MEDICATION_DISCLAIMER_ASCII``: an ASCII-safe English equivalent for console logs or ASCII-only surfaces.
- ``format_ocr_output(text, *, include_disclaimer=True, ascii_only=False) -> str``: normalize OCR text and append the
  required disclaimer idempotently without duplicating an existing label.

Source encoding: pure ASCII (all bytes < 128); Traditional Chinese characters are written as ``\\uXXXX`` escapes.
Libraries: Python standard library only; performs no I/O and holds no mutable state.
"""

from __future__ import annotations

# Names exported by ``from findsee.mode2.safety import *``.
__all__ = ["MEDICATION_DISCLAIMER", "MEDICATION_DISCLAIMER_ASCII", "format_ocr_output"]

# Exact Traditional Chinese medication disclaimer from docs/project/DATA_POLICY.md line 41 (without outer corner
# quotes). Encoded with \uXXXX escapes so this source file stays strictly 7-bit ASCII (bytes < 128).
MEDICATION_DISCLAIMER: str = "\u50c5\u4f9b\u53c3\u8003\uff0c\u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96"

# ASCII-only equivalent disclaimer for terminal/log outputs where non-ASCII glyphs are avoided (CLAUDE.md rule 1.4).
MEDICATION_DISCLAIMER_ASCII: str = "For reference only; follow pharmacist instructions."


def format_ocr_output(
    text: str,
    *,
    include_disclaimer: bool = True,
    ascii_only: bool = False,
) -> str:
    """Format OCR read-out text with the Mode 2 medication safety disclaimer.

    Strips leading and trailing whitespace from ``text`` and, when ``include_disclaimer`` is ``True``, appends the
    medication disclaimer on a new line unless that exact disclaimer is already present in the cleaned text.

    Args:
        text: raw OCR read-out string (may be empty or whitespace-only; must be a ``str``).
        include_disclaimer: whether to ensure the disclaimer label is attached (``bool``, default ``True``).
        ascii_only: when ``True``, use ``MEDICATION_DISCLAIMER_ASCII`` instead of ``MEDICATION_DISCLAIMER``
            (``bool``, default ``False``).

    Returns:
        A formatted ``str``. If ``include_disclaimer`` is ``False``, returns ``text.strip()``. Otherwise returns the
        disclaimer alone when ``text.strip()`` is empty, returns ``text.strip()`` unchanged when the selected label is
        already contained in it (idempotent), or returns ``f"{cleaned}\\n{label}"``.

    Raises:
        TypeError: ``text`` is not a ``str``, or ``include_disclaimer`` / ``ascii_only`` is not a ``bool``.
    """
    # Validate text type: reject None, bytes, numbers, or sequences rather than coercing silently.
    if not isinstance(text, str):
        raise TypeError(f"text must be a str; got {type(text).__name__}")
    # Validate include_disclaimer strictly as bool (reject ints like 0/1, None, or strings).
    if not isinstance(include_disclaimer, bool):
        raise TypeError(f"include_disclaimer must be a bool; got {type(include_disclaimer).__name__}")
    # Validate ascii_only strictly as bool (reject ints like 0/1, None, or strings).
    if not isinstance(ascii_only, bool):
        raise TypeError(f"ascii_only must be a bool; got {type(ascii_only).__name__}")

    # Trim leading and trailing whitespace so empty/blank OCR strings do not leave stray blank lines.
    cleaned = text.strip()
    # Caller explicitly opted out of appending the disclaimer (e.g. raw OCR evaluation text).
    if not include_disclaimer:
        return cleaned

    # Select the ASCII-safe English label or the policy-mandated Traditional Chinese label.
    label = MEDICATION_DISCLAIMER_ASCII if ascii_only else MEDICATION_DISCLAIMER
    # When OCR produced no visible text, return just the disclaimer without a leading newline.
    if not cleaned:
        return label
    # Idempotency guard: if the selected disclaimer is already present, avoid appending a duplicate line.
    if label in cleaned:
        return cleaned
    # Standard read-out format: cleaned OCR text followed by the disclaimer on its own line.
    return f"{cleaned}\n{label}"

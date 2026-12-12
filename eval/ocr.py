"""PP-OCR (``paddleocr``) adapter and character error rate (CER) metrics (Part D harness).

Interface (frozen): ``work/gemini-main/C-20261129T1900Z-gemini-9e4b/LANES.md`` section 1.1.
OCR engine decision: PP-OCR (``paddleocr``, default language ``"chinese_cht"``).

``paddleocr`` is imported lazily ONLY inside ``read_text`` when ``backend is None``, so importing this
module, running ``extract_paddle_text``, ``compute_cer``, or ``compute_cer_details``, and testing with
injectable fake backends all work with zero optional OCR packages installed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping  # typing and safe runtime container checks
import logging  # package-style logging (never prints)
import unicodedata  # NFKC normalization for full-width/half-width CER consistency (A-009)

import numpy as np  # array type for image validation and defensive copying

from findsee.mode2.pipeline import _validate_image  # shared BGR uint8 (H, W, 3) H, W >= 8 validator

# Public API exported by ``from eval.ocr import *``.
__all__ = [
    "DEFAULT_CER_NORMALIZATION",
    "DEFAULT_OCR_LANG",
    "OCR_ENGINE_NAME",
    "VALID_CER_NORMALIZATIONS",
    "compute_cer",
    "compute_cer_details",
    "extract_paddle_text",
    "get_ocr_engine_spec",
    "read_text",
]

# Module logger; used for debug traces only.
logger = logging.getLogger(__name__)

# Canonical OCR engine identifier recorded in evaluation configs.
OCR_ENGINE_NAME: str = "paddleocr"

# Default PP-OCR language model for Traditional Chinese medication bags and slips.
DEFAULT_OCR_LANG: str = "chinese_cht"

# Named CER normalization modes recorded in config (A-009).
VALID_CER_NORMALIZATIONS: tuple[str, ...] = ("nfkc_no_whitespace", "no_whitespace", "raw")
DEFAULT_CER_NORMALIZATION: str = "nfkc_no_whitespace"

# Per-language cache of lazily initialized PaddleOCR instances (populated only when backend is None).
_OCR_INSTANCES: dict[str, object] = {}


def get_ocr_engine_spec(lang: str = DEFAULT_OCR_LANG) -> str:
    """Return the canonical OCR engine specification string ``"paddleocr:<lang>"``.

    Args:
        lang: non-empty PP-OCR language code (default ``"chinese_cht"``).

    Returns:
        Formatted specification string ``f"paddleocr:{lang}"``.

    Raises:
        ValueError: ``lang`` is not a ``str`` or is empty / whitespace-only.
    """
    # Require a non-empty, non-whitespace-only string language code.
    if not isinstance(lang, str) or not lang.strip():
        raise ValueError(f"lang must be a non-empty string; got {lang!r}")
    return f"{OCR_ENGINE_NAME}:{lang}"


def _append_non_empty_texts(items: object, out: list[str]) -> None:
    """Append stripped non-empty ``str`` elements from an iterable into ``out``.

    Args:
        items: candidate iterable of recognized text strings (e.g. PaddleOCR v3 ``rec_texts``).
        out: accumulator list of cleaned text segments.
    """
    # Guard against strings/bytes being iterated character-by-character or non-iterables.
    if isinstance(items, (str, bytes)) or not isinstance(items, Iterable):
        return
    # Strip surrounding whitespace and keep only non-empty text entries.
    for entry in items:
        if isinstance(entry, str):
            cleaned = entry.strip()
            if cleaned:
                out.append(cleaned)


def _is_v2_line_entry(node: object) -> bool:
    """Return ``True`` if ``node`` matches a PaddleOCR v2 line item ``[box, (text, score)]``.

    Args:
        node: candidate list or tuple inside a PaddleOCR v2 result tree.

    Returns:
        ``True`` when ``node`` has length >= 2 and ``node[1]`` is a non-empty sequence whose first
        element is a ``str`` (the recognized line text).
    """
    # A v2 line entry is [box, (text, score)] or [box, [text, score]]; a page list has boxes at [1][0], not str.
    return (
        isinstance(node, (list, tuple))
        and len(node) >= 2
        and isinstance(node[1], (list, tuple))
        and len(node[1]) >= 1
        and isinstance(node[1][0], str)
    )


def _collect_paddle_texts(node: object, out: list[str]) -> None:
    """Recursively extract recognized text lines from PaddleOCR v2 or v3 result structures.

    Args:
        node: current node in the PaddleOCR output structure.
        out: accumulator list of stripped, non-empty recognized text strings.
    """
    # Empty pages or missing detections are represented as None in PaddleOCR.
    if node is None:
        return

    # PaddleOCR v3 page dict: {"rec_texts": [...]} or {"res": {"rec_texts": [...]}}.
    if isinstance(node, Mapping):
        if "rec_texts" in node:
            _append_non_empty_texts(node["rec_texts"], out)
            return
        res_sub = node.get("res")
        if isinstance(res_sub, Mapping):
            _collect_paddle_texts(res_sub, out)
        return

    # PaddleOCR v3 page object exposing a ``.rec_texts`` attribute.
    if hasattr(node, "rec_texts"):
        _append_non_empty_texts(getattr(node, "rec_texts"), out)
        return

    # Sequence container: either a single v2 line entry or a list of pages / lines / v3 page dicts.
    if isinstance(node, (list, tuple)):
        if _is_v2_line_entry(node):
            # Extract the text string from (text, score) and keep it if non-empty after stripping.
            cleaned = node[1][0].strip()
            if cleaned:
                out.append(cleaned)
            return
        # Otherwise traverse child elements (pages, lines, or v3 result items) in order.
        for child in node:
            _collect_paddle_texts(child, out)


def extract_paddle_text(raw_result: object) -> str:
    """Normalize raw PaddleOCR v2 or v3 output into a newline-joined string.

    This is a pure helper that does not import ``paddleocr``.

    Args:
        raw_result: raw return value from ``PaddleOCR.ocr(...)`` (v2 nested list format) or
            ``PaddleOCR.predict(...)`` (v3 list of page dicts / objects with ``rec_texts``),
            or ``None`` / ``[]`` / ``[None]``.

    Returns:
        Newline-joined string of non-empty stripped text lines, or ``""`` when no text was detected.
    """
    # Accumulate cleaned text lines in reading order as emitted by PaddleOCR.
    texts: list[str] = []
    _collect_paddle_texts(raw_result, texts)
    # Join non-empty lines with a single ASCII newline.
    return "\n".join(texts)


def _get_paddle_instance(lang: str) -> object:
    """Lazily import ``paddleocr`` and return a cached ``PaddleOCR`` instance for ``lang``.

    Args:
        lang: validated non-empty PP-OCR language code.

    Returns:
        Cached ``PaddleOCR`` instance configured for ``lang``.

    Raises:
        RuntimeError: ``paddleocr`` is not installed in the active Python environment.
    """
    # Return cached instance immediately if already initialized for this language.
    if lang in _OCR_INSTANCES:
        return _OCR_INSTANCES[lang]

    # Lazy import so module import and backend-injected tests never require paddleocr.
    try:
        from paddleocr import PaddleOCR  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "paddleocr is not installed in the active environment; install paddleocr "
            "or pass an explicit backend callable to read_text()"
        ) from exc

    # Construct PaddleOCR preferring v3 with oneDNN disabled (PaddlePaddle 3.3 PIR CPU workaround) and falling back cleanly.
    constructor_variants: tuple[dict[str, object], ...] = (
        {"lang": lang, "use_textline_orientation": True, "enable_mkldnn": False},
        {"lang": lang, "use_textline_orientation": True},
        {"lang": lang, "use_angle_cls": True, "enable_mkldnn": False},
        {"lang": lang, "use_angle_cls": True},
    )
    # Try each candidate signature in priority order until keyword arguments match the installed PaddleOCR version.
    instance: object | None = None
    last_type_error: TypeError | None = None
    for ctor_kwargs in constructor_variants:
        try:
            instance = PaddleOCR(**ctor_kwargs)
            break
        except TypeError as exc:
            # Record the keyword incompatibility and probe the next narrower v3/v2 constructor signature.
            last_type_error = exc
    if instance is None:
        assert last_type_error is not None
        raise last_type_error

    # Cache per language to avoid repeated model initialization across frames.
    _OCR_INSTANCES[lang] = instance
    return instance


def read_text(
    image: np.ndarray,
    *,
    lang: str = DEFAULT_OCR_LANG,
    backend: Callable[[np.ndarray], str] | None = None,
) -> str:
    """Run OCR on a BGR ``uint8`` image using an injected backend or lazy ``paddleocr``.

    Args:
        image: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        lang: PP-OCR language code (default ``"chinese_cht"``). Validated even when ``backend`` is given.
        backend: optional callable ``(image_copy: np.ndarray) -> str`` used for testing or custom
            wrappers. When ``None``, lazily imports and invokes ``paddleocr``.

    Returns:
        Recognized text string.

    Raises:
        ValueError: ``image`` fails ``_validate_image`` or ``lang`` is empty/invalid.
        TypeError: an injected ``backend`` returns a non-``str`` value.
        RuntimeError: ``backend is None`` and ``paddleocr`` is not installed (no silent fallback).
    """
    # Validate image shape/dtype/channels and language string before invoking any backend.
    _validate_image(image)
    get_ocr_engine_spec(lang)

    # Injectable backend path: pass a defensive copy so the backend can never mutate the caller's array.
    if backend is not None:
        text = backend(image.copy())
        if not isinstance(text, str):
            raise TypeError(
                f"OCR backend must return str; got {type(text).__name__}"
            )
        return text

    # Default PP-OCR path: lazily obtain cached engine and run inference on a private copy.
    engine = _get_paddle_instance(lang)
    img_copy = image.copy()
    logger.debug("read_text paddleocr lang=%s shape=%s", lang, img_copy.shape)

    # Prefer PaddleOCR v3 ``predict`` when available; fall back to v2 ``ocr`` API.
    predict_fn = getattr(engine, "predict", None)
    if callable(predict_fn):
        raw_result = predict_fn(img_copy)
    else:
        ocr_fn = getattr(engine, "ocr")
        try:
            raw_result = ocr_fn(img_copy, cls=True)
        except TypeError:
            raw_result = ocr_fn(img_copy)

    # Normalize v2/v3 output to a single newline-joined string.
    return extract_paddle_text(raw_result)


def _normalize_cer_text(text: str, normalization: str) -> str:
    """Normalize ``text`` under the named CER comparison mode (A-009)."""
    if normalization == "nfkc_no_whitespace":
        return "".join(unicodedata.normalize("NFKC", text).split())
    if normalization == "no_whitespace":
        return "".join(text.split())
    if normalization == "raw":
        return text
    raise ValueError(
        f"normalization must be one of {VALID_CER_NORMALIZATIONS}; got {normalization!r}"
    )


def compute_cer_details(
    reference: str,
    hypothesis: str,
    *,
    ignore_whitespace: bool = True,
    normalization: str | None = None,
) -> dict[str, object]:
    """Compute character error rate (CER) together with zero-PII character-count audit fields.

    Args:
        reference: ground-truth text string. Never included in the returned dictionary.
        hypothesis: OCR-predicted text string. Never included in the returned dictionary.
        ignore_whitespace: fallback switch when ``normalization`` is ``None`` (``True`` selects
            ``"nfkc_no_whitespace"``; ``False`` selects ``"raw"``). Must be a ``bool``.
        normalization: optional explicit mode in ``VALID_CER_NORMALIZATIONS``.

    Returns:
        Dictionary with four zero-PII keys: ``"cer"``, ``"ref_len"``, ``"edit_distance"``,
        and ``"null_reason"``.

    Raises:
        TypeError: ``reference``, ``hypothesis``, or ``normalization`` has wrong type, or
            ``ignore_whitespace`` is not a ``bool``.
        ValueError: ``normalization`` is not in ``VALID_CER_NORMALIZATIONS``.
    """
    # Enforce string inputs explicitly so non-strings fail fast instead of producing wrong counts.
    if not isinstance(reference, str):
        raise TypeError(
            f"reference must be a str; got {type(reference).__name__}"
        )
    if not isinstance(hypothesis, str):
        raise TypeError(
            f"hypothesis must be a str; got {type(hypothesis).__name__}"
        )
    # Require a strict bool for ignore_whitespace so integer or string flags do not coerce silently.
    if not isinstance(ignore_whitespace, bool):
        raise TypeError(
            f"ignore_whitespace must be a bool; got {type(ignore_whitespace).__name__}"
        )
    if normalization is None:
        effective_mode = DEFAULT_CER_NORMALIZATION if ignore_whitespace else "raw"
    elif not isinstance(normalization, str):
        raise TypeError(
            f"normalization must be a str or None; got {type(normalization).__name__}"
        )
    elif normalization not in VALID_CER_NORMALIZATIONS:
        raise ValueError(
            f"normalization must be one of {VALID_CER_NORMALIZATIONS}; got {normalization!r}"
        )
    else:
        effective_mode = normalization

    # Normalize reference and hypothesis consistently under the chosen policy (A-009).
    ref = _normalize_cer_text(reference, effective_mode)
    hyp = _normalize_cer_text(hypothesis, effective_mode)

    # Protocol rule: missing / empty reference yields None (null in JSON) with an explicit reason.
    ref_len = len(ref)
    if ref_len == 0:
        return {
            "cer": None,  # Undefined CER when normalized reference has zero characters.
            "ref_len": 0,  # Exact normalized reference length (characters).
            "edit_distance": None,  # Edit distance is not scored on an empty reference.
            "null_reason": "empty_normalized_reference",  # Machine-readable null explanation.
        }

    # Fast paths for exact match (0 edits) and empty hypothesis (ref_len deletions).
    hyp_len = len(hyp)
    if ref == hyp:
        edit_distance = 0
    elif hyp_len == 0:
        edit_distance = ref_len
    else:
        # Standard 1-D Wagner-Fischer dynamic programming row for Levenshtein edit distance.
        # prev_row[j] holds the edit distance between ref[:i-1] and hyp[:j].
        prev_row: list[int] = list(range(hyp_len + 1))

        # Iterate over reference characters (1-indexed) to compute each DP row.
        for ref_idx, ref_char in enumerate(ref, start=1):
            # First column: deleting ref_idx characters transforms ref[:ref_idx] into "".
            curr_row: list[int] = [ref_idx]
            # Iterate over hypothesis characters (1-indexed).
            for hyp_idx, hyp_char in enumerate(hyp, start=1):
                # Substitution costs 0 on identical characters, 1 on mismatch.
                sub_cost = 0 if ref_char == hyp_char else 1
                # Optimal edit distance among deletion, insertion, and substitution.
                best = min(
                    prev_row[hyp_idx] + 1,
                    curr_row[hyp_idx - 1] + 1,
                    prev_row[hyp_idx - 1] + sub_cost,
                )
                curr_row.append(best)
            # Advance DP row for the next reference character.
            prev_row = curr_row

        # Final cell holds exact character-level Levenshtein distance (>= 0).
        edit_distance = prev_row[-1]

    # Package exact CER, reference length, and edit distance with null_reason cleared.
    return {
        "cer": float(edit_distance / ref_len),  # Non-negative float CER (may exceed 1.0 on insertions).
        "ref_len": int(ref_len),  # Positive normalized reference character count.
        "edit_distance": int(edit_distance),  # Exact Levenshtein character edit distance (>= 0).
        "null_reason": None,  # Defined observation has no null reason.
    }


def compute_cer(
    reference: str,
    hypothesis: str,
    *,
    ignore_whitespace: bool = True,
    normalization: str | None = None,
) -> float | None:
    """Compute character error rate (CER): character-level Levenshtein distance divided by reference length.

    Delegates to ``compute_cer_details`` to keep normalization, validation, and DP logic in one place.

    Args:
        reference: ground-truth text string.
        hypothesis: OCR-predicted text string.
        ignore_whitespace: fallback flag when ``normalization`` is ``None``.
        normalization: optional explicit mode in ``VALID_CER_NORMALIZATIONS``.

    Returns:
        ``float`` CER ``>= 0.0``, or ``None`` when the normalized reference is empty.
    """
    # Delegate to the canonical detail helper and narrow the CER value for typed callers.
    details = compute_cer_details(
        reference,
        hypothesis,
        ignore_whitespace=ignore_whitespace,
        normalization=normalization,
    )
    cer = details["cer"]
    return cer if isinstance(cer, float) else None

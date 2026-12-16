"""PP-OCR (``paddleocr``) adapter and character error rate (CER) metrics (Part D harness).

Interface (frozen): ``work/gemini-main/C-20261129T1900Z-gemini-9e4b/LANES.md`` section 1.1.
OCR engine decision: PP-OCR (``paddleocr``, default language ``"chinese_cht"``).

Paddle imports are deferred to real reads or explicit preparation of a fully cached magnifier.
Importing this module, computing metrics and using injected readers need no OCR packages.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping  # typing and safe runtime container checks
from importlib.metadata import version  # Prepare only the exact PaddleOCR pipeline pinned by the app.
import logging  # package-style logging (never prints)
import os  # Avoid network probes while opening existing local models.
from threading import Lock  # serialize cold starts when several app requests arrive together
import unicodedata  # NFKC normalization for full-width/half-width CER consistency (A-009)

import numpy as np  # array type for image validation and defensive copying

from findsee.config import CACHE_DIR  # Only consider the Git-ignored model cache in this checkout.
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
    "prepare_cached_ocr",
    "read_text",
]

# Report device selection once per initialization without recording OCR inputs or results.
logger = logging.getLogger(__name__)

# Canonical OCR engine identifier recorded in evaluation configs.
OCR_ENGINE_NAME: str = "paddleocr"

# Default PP-OCR language model for Traditional Chinese medication bags and slips.
DEFAULT_OCR_LANG: str = "chinese_cht"

# Named CER normalization modes recorded in config (A-009).
VALID_CER_NORMALIZATIONS: tuple[str, ...] = ("nfkc_no_whitespace", "no_whitespace", "raw")
DEFAULT_CER_NORMALIZATION: str = "nfkc_no_whitespace"

# Cache by language and device policy so auto probes only once and cannot override explicit requests.
_OCR_INSTANCES: dict[tuple[str, str], object] = {}
_OCR_INIT_LOCK = Lock()  # Protect construction and cache publication, never inference.

# All five stages of the pinned Traditional Chinese pipeline. Pass every directory explicitly
# so entering the magnifier cannot request a model download or choose a different OCR family.
_LOCAL_MODELS = {
    "doc_orientation_classify": "PP-LCNet_x1_0_doc_ori",
    "doc_unwarping": "UVDoc",
    "textline_orientation": "PP-LCNet_x1_0_textline_ori",
    "text_detection": "PP-OCRv6_medium_det",
    "text_recognition": "PP-OCRv6_medium_rec",
}


def prepare_cached_ocr(device: str) -> None:
    """Load an installed reader on the magnifier's worker, with no image, result or prediction."""
    if device not in ("cpu", "auto", "cuda"):
        return  # Invalid policies keep their ordinary error on an explicit read.
    try:
        # Repeated visits cost a cache lookup. Respect an operator's request to check model
        # sources by leaving initialization to the explicit OCR action on those installations.
        with _OCR_INIT_LOCK:
            if (DEFAULT_OCR_LANG, device) in _OCR_INSTANCES:
                return
        if os.environ.get("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "true").lower() != "true":
            return
        # Do not scan another cache, follow a redirected directory, or prepare a partial install.
        options = {}
        for part, model in _LOCAL_MODELS.items():
            folder = CACHE_DIR / "paddlex" / "official_models" / model
            for name in ("inference.json", "inference.pdiparams", "inference.yml"):
                file = folder / name
                if file.resolve() != file or not file.is_file() or not file.stat().st_size:
                    return
            options[part + "_model_dir"] = str(folder)
            options[part + "_model_name"] = model
        if version("paddleocr") != "3.7.0":
            return  # Other versions negotiate their own defaults at the first explicit read.
        _get_paddle_instance(DEFAULT_OCR_LANG, device, local_models=options)
    except Exception as exc:
        # Preparation is optional. An import or model error must not disable ordinary enlargement.
        # The next explicit OCR request can retry through the normal path with its user-facing error.
        logger.warning("OCR preparation skipped (%s)", type(exc).__name__)


def _open_cached_models(device: str, options: dict[str, str]) -> object:
    """Construct the fully local pipeline while holding the initialization lock."""
    # PaddleX can probe remote sources during import. Explicit directories also prevent
    # a model lookup. This flag is process-wide, including any subprocess spawned during
    # initialization. Change it only for the cold load and restore it on success or failure.
    setting = "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"
    unset = setting not in os.environ
    if unset:
        os.environ[setting] = "True"
    try:
        from paddleocr import PaddleOCR

        return PaddleOCR(device=device, use_textline_orientation=True, enable_mkldnn=False, **options)
    finally:
        if unset:
            os.environ.pop(setting, None)


def _resolve_device(requested: str) -> tuple[str, str]:
    """Return the Paddle device and a safe diagnostic, without probing CUDA for CPU callers."""
    if requested == "cpu":
        return "cpu", ""

    # A driver alone is insufficient: require both CUDA support in Paddle and a visible GPU.
    try:
        import paddle  # type: ignore[import-not-found]

        if not paddle.is_compiled_with_cuda():
            reason = "CPU-only Paddle build"
        elif paddle.device.cuda.device_count() < 1:
            reason = "no visible CUDA device"
        else:
            return "gpu:0", ""
    except (ImportError, AttributeError, OSError, RuntimeError):
        # Driver/library errors may contain private paths; never copy their messages into logs.
        reason = "Paddle CUDA probe failed"

    # Only auto permits a downgrade. Keep strict CUDA actionable on CPU-only installations.
    if requested == "cuda":
        raise RuntimeError(
            f"OCR CUDA unavailable ({reason}). Use device='cpu' or a CUDA-enabled "
            "PaddlePaddle build with a working driver and visible GPU."
        )
    return "cpu", reason


def _keep_paddlex_record(record: logging.LogRecord) -> bool:
    """Drop only routine PaddleX model/cache notices, preserving warnings and failures."""
    return record.levelno >= logging.WARNING or not record.getMessage().startswith(
        ("Creating model:", "Model files already exist. Using cached files.")
    )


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


class _UnsupportedGPU(RuntimeError):
    """Signal a constructor without device support, distinct from a broken model."""


def _get_paddle_instance(lang: str, device: str = "cpu", *, local_models: dict[str, str] | None = None) -> object:
    """Initialize once per language and policy, reusing an equivalent explicit engine for auto."""
    with _OCR_INIT_LOCK:
        key = (lang, device)
        if key in _OCR_INSTANCES:
            return _OCR_INSTANCES[key]

        if local_models:
            # Use the same Windows DLL order as an explicit read. The lock also protects an
            # immediate tap on OCR while the first tab-select event is preparing the reader.
            from findsee.accelerator import prepare_ocr_runtime

            prepare_ocr_runtime()

        # The public cuda policy maps to Paddle's first visible GPU, never a CPU engine.
        effective, reason = _resolve_device(device)
        target = (lang, "cuda" if effective == "gpu:0" else "cpu")
        if target not in _OCR_INSTANCES:
            # Scope filters to PaddleX startup; leave root handlers and process streams alone.
            channels = [logging.getLogger(name) for name in ("paddlex", "PaddleX", "paddlex.utils.logging")]
            for channel in channels:
                channel.addFilter(_keep_paddlex_record)
            try:
                if local_models:
                    _OCR_INSTANCES[target] = _open_cached_models(effective, local_models)
                else:
                    _OCR_INSTANCES[target] = _create_paddle_instance(lang, effective)
            except _UnsupportedGPU:
                # Only auto may retry a legacy constructor without device support.
                if device != "auto":
                    raise
                effective, reason = "cpu", "PaddleOCR lacks device support"
                target = (lang, "cpu")
                if target not in _OCR_INSTANCES:
                    _OCR_INSTANCES[target] = _create_paddle_instance(lang, effective)
            finally:
                for channel in channels:
                    channel.removeFilter(_keep_paddlex_record)

        # Publish only successful resolutions. No per-frame probe or log on subsequent requests.
        _OCR_INSTANCES[key] = _OCR_INSTANCES[target]
        logger.info("OCR requested=%s effective=%s%s", device, effective, f" ({reason})" if reason else "")
        return _OCR_INSTANCES[key]


def _create_paddle_instance(lang: str, effective: str) -> object:
    """Construct PaddleOCR with an explicit device, retaining legacy CPU-only signatures."""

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
    # Never drop a GPU request when negotiating keywords with older constructors.
    options: list[dict[str, object]] = [{"device": effective}]
    if effective == "cpu":
        options.extend([{"use_gpu": False}, {}])
    for device_kwargs in options:
        for ctor_kwargs in constructor_variants:
            try:
                return PaddleOCR(**ctor_kwargs, **device_kwargs)
            except TypeError as exc:
                # Retry signature mismatches only; propagate failures inside model setup.
                if "unexpected keyword argument" not in str(exc):
                    raise
                last_type_error = exc
    if effective == "gpu:0":
        raise _UnsupportedGPU("CUDA requires PaddleOCR device support. Use device='cpu'.") from last_type_error
    raise last_type_error


def read_text(
    image: np.ndarray,
    *,
    lang: str = DEFAULT_OCR_LANG,
    device: str = "cpu",
    backend: Callable[[np.ndarray], str] | None = None,
) -> str:
    """Run OCR on a BGR ``uint8`` image using an injected backend or lazy ``paddleocr``.

    Args:
        image: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        lang: PP-OCR language code (default ``"chinese_cht"``). Validated even when ``backend`` is given.
        device: "cpu" (default), "auto" (prefer CUDA and retry a runtime GPU failure once on CPU),
            or "cuda" (require GPU 0).
            Injected backends own device selection and skip all Paddle imports and probes.
        backend: optional callable ``(image_copy: np.ndarray) -> str`` used for testing or custom
            wrappers. When ``None``, lazily imports and invokes ``paddleocr``.

    Returns:
        Recognized text string.

    Raises:
        ValueError: invalid image, language, or device policy.
        TypeError: an injected ``backend`` returns a non-``str`` value.
        RuntimeError: missing PaddleOCR or unavailable explicitly requested CUDA.
    """
    # Validate image shape/dtype/channels and language string before invoking any backend.
    _validate_image(image)
    get_ocr_engine_spec(lang)
    # Validate even with an injected backend so configuration mistakes fail consistently.
    if not isinstance(device, str) or device not in ("cpu", "auto", "cuda"):
        raise ValueError("device must be 'cpu', 'auto', or 'cuda'")

    # Injectable backend path: pass a defensive copy so the backend can never mutate the caller's array.
    if backend is not None:
        text = backend(image.copy())
        if not isinstance(text, str):
            raise TypeError(
                f"OCR backend must return str; got {type(text).__name__}"
            )
        return text

    # Keep initialization errors visible. Only an automatic GPU prediction can retry on CPU.
    engine = _get_paddle_instance(lang, device)
    try:
        return _predict_text(engine, image)
    except (RuntimeError, OSError) as exc:
        with _OCR_INIT_LOCK:
            if device != "auto" or engine is not _OCR_INSTANCES.get((lang, "cuda")):
                raise
        # Never hold the initialization lock during inference. The GPU may have modified its
        # input, so a retry gets an independent copy. Only a successful retry changes policy.
        cpu = _get_paddle_instance(lang, "cpu")
        text = _predict_text(cpu, image)
        with _OCR_INIT_LOCK:
            if _OCR_INSTANCES.get((lang, "auto")) is engine:
                _OCR_INSTANCES[(lang, "auto")] = cpu
                logger.warning("OCR requested=auto effective=cpu (GPU prediction failed: %s)", type(exc).__name__)
        return text


def _predict_text(engine: object, image: np.ndarray) -> str:
    """Run one Paddle prediction without mutating the caller's pixels."""
    img_copy = image.copy()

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

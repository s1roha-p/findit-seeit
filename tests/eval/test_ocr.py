"""Blind contract tests for PaddleOCR adaptation and character error rate."""

# The module registry lets pytest simulate a missing PaddleOCR package.
import sys
# SimpleNamespace models a v3 page that exposes rec_texts as an attribute.
from types import SimpleNamespace

# NumPy creates synthetic BGR frames and verifies copy isolation.
import numpy as np
# Pytest supplies exception checks, test parametrization, and module isolation.
import pytest

# Import public OCR APIs only; successful recognition uses injected callables.
# Empty module imports let regression tests isolate cached PaddleOCR instances cleanly.
import eval.ocr as eval_ocr
from eval.ocr import (
    DEFAULT_CER_NORMALIZATION,
    DEFAULT_OCR_LANG,
    OCR_ENGINE_NAME,
    VALID_CER_NORMALIZATIONS,
    compute_cer,
    compute_cer_details,  # Public CER audit fields for all three OCR arms.
    extract_paddle_text,
    get_ocr_engine_spec,
    read_text,
)

# Synthetic Traditional Chinese text for the first recognized line.
FIRST_LINE = "\u7b2c\u4e00\u884c"
# The second line differs from the first by exactly one character.
SECOND_LINE = "\u7b2c\u4e8c\u884c"


def test_ocr_engine_spec():
    """Expose the selected engine, default language, and explicit language."""
    # The constants and formatted specs are observable public values.
    assert OCR_ENGINE_NAME == "paddleocr"
    assert DEFAULT_OCR_LANG == "chinese_cht"
    assert get_ocr_engine_spec() == "paddleocr:chinese_cht"
    assert get_ocr_engine_spec("en") == "paddleocr:en"


# raw_result covers the three documented no-result PaddleOCR shapes.
@pytest.mark.parametrize("raw_result", [None, [], [None]], ids=["none", "empty", "empty-page"])
def test_extract_paddle_text_empty_result(raw_result):
    """Return the empty string when PaddleOCR provides no recognition result."""
    # Each known empty shape has the same normalized representation.
    assert extract_paddle_text(raw_result) == ""


def test_extract_paddle_text_v2():
    """Strip v2 recognized lines, drop blanks, and join in reading order."""
    # A synthetic quadrilateral uses image pixel coordinates.
    box = [[0, 0], [7, 0], [7, 7], [0, 7]]
    # The page includes both supported text/score container representations.
    raw_result = [[
        [box, (" " + FIRST_LINE + "\t", 0.99)],
        [box, (" \t", 0.65)],
        [box, ["\n" + SECOND_LINE + " ", 0.92]],
    ]]
    # Score values are fixture metadata. Output contains only normalized text.
    assert extract_paddle_text(raw_result) == FIRST_LINE + "\n" + SECOND_LINE


# Both page representations expose the same recognized text.
@pytest.mark.parametrize(
    "page_type",
    [dict, SimpleNamespace],
    ids=["page-dict", "page-object"],
)
def test_extract_paddle_text_v3(page_type):
    """Read v3 recognized text from dictionary and attribute-based pages."""
    # rec_texts contains padded strings and a whitespace-only entry.
    page = page_type(rec_texts=[" " + FIRST_LINE, "\t ", SECOND_LINE + "\n"])
    # Normalize text while preserving the order of the two non-empty entries.
    assert extract_paddle_text([page]) == FIRST_LINE + "\n" + SECOND_LINE


def test_ocr_rejects_empty_language():
    """Reject the unambiguously invalid empty language string at both APIs."""
    # Use a valid frame to isolate language validation in read_text.
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    # The pure engine spec and injected recognition path validate the language.
    with pytest.raises(ValueError):
        get_ocr_engine_spec("")
    with pytest.raises(ValueError):
        read_text(image, lang="", backend=lambda _image: "")


# Only the image is invalid. The language and synthetic backend are valid.
@pytest.mark.parametrize(
    "image",
    [
        pytest.param(None, id="not-array"),
        pytest.param(np.zeros((8, 8, 3), dtype=np.float32), id="dtype"),
        pytest.param(np.zeros((8, 8), dtype=np.uint8), id="rank"),
        pytest.param(np.zeros((8, 8, 4), dtype=np.uint8), id="channels"),
        pytest.param(np.zeros((7, 8, 3), dtype=np.uint8), id="height"),
        pytest.param(np.zeros((8, 7, 3), dtype=np.uint8), id="width"),
    ],
)
def test_read_text_rejects_invalid_image(image):
    """Reject objects outside the BGR uint8 frame contract."""
    # The injected callable would return valid text if image validation passed.
    with pytest.raises(ValueError):
        read_text(image, backend=lambda _image: FIRST_LINE)


# Cover the 8x8 boundary and a valid noncontiguous BGR view.
@pytest.mark.parametrize("strided", [False, True], ids=["minimum", "strided"])
def test_read_text_passes_private_image_copy_to_backend(strided):
    """Pass matching pixels to the injected backend and preserve caller memory."""
    # A patterned uint8 buffer makes indexing and unintended writes observable.
    width = 16 if strided else 8
    backing = (np.arange(8 * width * 3) % 256).astype(np.uint8).reshape(8, width, 3)
    # Both inputs are 8x8x3, but the view skips alternating columns.
    image = backing[:, ::2, :] if strided else backing
    # Keep every pixel in the backing array, including columns outside the view.
    before = backing.copy()
    # The backend deliberately returns surrounding whitespace and a line break.
    text = " " + FIRST_LINE + "\n" + SECOND_LINE + " "

    def backend(received):
        """Mutate only the backend-visible BGR uint8 buffer and return text."""
        # Check the shape, dtype, content, and storage before destructive writes.
        assert received.dtype == np.uint8
        np.testing.assert_array_equal(received, image)
        assert not np.shares_memory(received, backing)
        # Overwrite all backend-visible pixels to exercise the copy guarantee.
        received.fill(0)
        return text

    # The wrapper returns the exact injected result and keeps all source pixels.
    assert read_text(image, lang="en", backend=backend) == text
    np.testing.assert_array_equal(backing, before)


def test_read_text_rejects_non_string_backend_result():
    """Reject successful backend calls whose return is outside the str contract."""
    # The valid frame reaches the backend, which returns a non-string integer.
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    with pytest.raises(TypeError):
        read_text(image, backend=lambda _image: 1)


def test_read_text_reports_missing_paddleocr(monkeypatch):
    """Name the unavailable engine when the optional import fails."""
    # A None module entry forces import failure even if PaddleOCR is installed.
    monkeypatch.setitem(sys.modules, "paddleocr", None)
    # No injected backend means the valid frame takes the lazy import path.
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    with pytest.raises(RuntimeError, match=r"(?i)paddleocr"):
        read_text(image)


# Cases cover exact matching, each edit direction, and mixed-operation alignment.
@pytest.mark.parametrize(
    "reference,hypothesis,expected",
    [
        pytest.param(FIRST_LINE, FIRST_LINE, 0.0, id="identical"),
        pytest.param(FIRST_LINE, SECOND_LINE, 1 / 3, id="substitution"),
        pytest.param("abc", "ac", 1 / 3, id="deletion"),
        pytest.param("ab", "axb", 1 / 2, id="insertion"),
        pytest.param("kitten", "sitting", 3 / 6, id="mixed-edits"),
        pytest.param("a", "abcd", 3.0, id="above-one"),
        pytest.param("abc", "", 1.0, id="empty-hypothesis"),
    ],
)
def test_compute_cer_edit_distance(reference, hypothesis, expected):
    """Divide character-level Levenshtein distance by reference length."""
    # All these cases have non-empty reference strings and a floating result.
    result = compute_cer(reference, hypothesis)
    assert isinstance(result, float)
    assert result == expected


def test_compute_cer_whitespace_modes():
    """Ignore all whitespace by default and compare raw strings on request."""
    # Include internal ASCII whitespace and an ideographic Unicode space.
    reference = "\t\u7b2c \u3000\u4e00\u884c\n"
    hypothesis = "\u7b2c\u4e00\r\u884c"
    # Default and explicit normalization remove whitespace from both strings.
    assert compute_cer(reference, hypothesis) == 0.0
    assert compute_cer(reference, hypothesis, ignore_whitespace=True) == 0.0
    # This raw pair differs by one inserted character over a four-character reference.
    assert compute_cer("a bc", "a \tbc", ignore_whitespace=False) == 1 / 4


# Empty raw and whitespace-only references both normalize to length zero.
@pytest.mark.parametrize("reference", ["", " \t\u3000\n"], ids=["empty", "whitespace"])
def test_compute_cer_empty_normalized_reference(reference):
    """Return None for CER when the normalized reference has no characters."""
    # A non-empty hypothesis must not cause division by zero or a numeric result.
    assert compute_cer(reference, FIRST_LINE) is None


def test_compute_cer_empty_raw_reference_and_whitespace_reference():
    """Treat a raw whitespace character as valid reference content."""
    # Disabling normalization preserves the space, but an empty string stays empty.
    assert compute_cer("", "x", ignore_whitespace=False) is None
    assert compute_cer(" ", "", ignore_whitespace=False) == 1.0


def test_compute_cer_details_is_exported():
    """Expose CER components alongside the existing public OCR APIs."""
    # Keep every existing export and add the audit function to the public API.
    assert {
        "DEFAULT_OCR_LANG", "OCR_ENGINE_NAME", "compute_cer", "compute_cer_details",
        "extract_paddle_text", "get_ocr_engine_spec", "read_text",
    } <= set(eval_ocr.__all__)


# Each case supplies the exact reference character count and Levenshtein distance.
@pytest.mark.parametrize(
    "reference,hypothesis,ignore_whitespace,ref_len,distance",
    [
        pytest.param(FIRST_LINE, SECOND_LINE, True, 3, 1, id="unicode-substitution"),
        pytest.param("kitten", "sitting", True, 6, 3, id="mixed-edits"),
        pytest.param("a", "abcd", True, 1, 3, id="cer-over-one"),
        pytest.param("abc", "", True, 3, 3, id="no-ocr-text"),
        pytest.param("a \u3000b", "a\tb", True, 2, 0, id="normalized-whitespace"),
        pytest.param("a b", "a \tb", False, 3, 1, id="raw-whitespace"),
        pytest.param(" ", "", False, 1, 1, id="raw-space-reference"),
        pytest.param(" \u3000\t\n", "text", True, 0, None, id="normalized-empty"),
        pytest.param("", "text", False, 0, None, id="raw-empty"),
    ],
)
def test_compute_cer_details_components_and_scalar_parity(
    reference, hypothesis, ignore_whitespace, ref_len, distance
):
    """Return reconstructable CER components and the same CER as the scalar API."""
    details = compute_cer_details(reference, hypothesis, ignore_whitespace=ignore_whitespace)
    expected_cer = None if distance is None else distance / ref_len  # Missing denominators stay null.
    assert details == {
        "cer": expected_cer,  # Character error rate per normalized reference character.
        "ref_len": ref_len,  # Count Unicode characters, including whitespace in raw mode.
        "edit_distance": distance,  # Undefined when the normalized reference is empty.
        "null_reason": "empty_normalized_reference" if ref_len == 0 else None,
    }
    assert type(details["ref_len"]) is int  # Persist an integer character count.
    if distance is not None:
        assert type(details["edit_distance"]) is int and type(details["cer"]) is float
    assert compute_cer(reference, hypothesis, ignore_whitespace=ignore_whitespace) == details["cer"]
    if ignore_whitespace:
        # Omitting the flag must still strip whitespace from both inputs.
        assert compute_cer_details(reference, hypothesis) == details


# Invalid values isolate each argument, including int values that compare equal to bools.
@pytest.mark.parametrize(
    "reference,hypothesis,ignore_whitespace",
    [
        pytest.param(None, "abc", True, id="non-string-reference"),
        pytest.param("abc", b"abc", True, id="non-string-hypothesis"),
        pytest.param("abc", "abc", 0, id="integer-false"),
        pytest.param("abc", "abc", 1, id="integer-true"),
        pytest.param("abc", "abc", "false", id="string-flag"),
        pytest.param("", "abc", None, id="null-flag-with-empty-reference"),
    ],
)
def test_compute_cer_details_rejects_invalid_argument_types(reference, hypothesis, ignore_whitespace):
    """Reject invalid text or whitespace flags even when CER would be undefined."""
    with pytest.raises(TypeError):
        compute_cer_details(reference, hypothesis, ignore_whitespace=ignore_whitespace)


def test_read_text_prefers_v3_with_enable_mkldnn_false(monkeypatch):
    """Pass enable_mkldnn=False on v3 constructors to avoid PaddlePaddle 3.3 PIR CPU errors."""
    # Isolate both cached OCR engines and the synthetic paddleocr module within this test.
    monkeypatch.setattr(eval_ocr, "_OCR_INSTANCES", {})
    # Record exact constructor kwargs and frames passed into predict().
    captured_calls: list[dict[str, object]] = []

    class FakeV3PaddleOCR:
        """Minimal PaddleOCR 3.x stub accepting explicit v3 orientation and oneDNN flags."""

        def __init__(self, *, lang, use_textline_orientation, enable_mkldnn):
            # Capture constructor arguments so the regression guards against dropping enable_mkldnn=False.
            captured_calls.append(
                {
                    "lang": lang,
                    "use_textline_orientation": use_textline_orientation,
                    "enable_mkldnn": enable_mkldnn,
                }
            )

        def predict(self, img):
            # Verify read_text hands predict() a uint8 BGR copy matching the input shape.
            assert img.dtype == np.uint8 and img.shape == (8, 8, 3)
            return [{"rec_texts": [FIRST_LINE, SECOND_LINE]}]

    # Register fake module and invoke the real lazy-import read_text path.
    monkeypatch.setitem(sys.modules, "paddleocr", SimpleNamespace(PaddleOCR=FakeV3PaddleOCR))
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    assert read_text(image, lang="chinese_cht") == FIRST_LINE + "\n" + SECOND_LINE
    assert captured_calls == [
        {"lang": "chinese_cht", "use_textline_orientation": True, "enable_mkldnn": False}
    ]


def test_read_text_falls_back_to_v2_when_enable_mkldnn_rejected(monkeypatch):
    """Fall back to v2 use_angle_cls + ocr() when constructors reject v3 or enable_mkldnn kwargs."""
    # Clear cached instances so the fallback probe executes fresh.
    monkeypatch.setattr(eval_ocr, "_OCR_INSTANCES", {})
    captured_calls: list[dict[str, object]] = []
    box = [[0, 0], [7, 0], [7, 7], [0, 7]]

    class FakeV2PaddleOCR:
        """Minimal PaddleOCR 2.x stub rejecting use_textline_orientation and enable_mkldnn."""

        def __init__(self, *, lang, use_angle_cls):
            captured_calls.append({"lang": lang, "use_angle_cls": use_angle_cls})

        def ocr(self, img, cls=False):
            # Verify the v2 cls=True path works end to end when predict() is absent.
            assert cls is True
            assert img.dtype == np.uint8 and img.shape == (8, 8, 3)
            return [[[box, (FIRST_LINE, 0.98)]]]

    monkeypatch.setitem(sys.modules, "paddleocr", SimpleNamespace(PaddleOCR=FakeV2PaddleOCR))
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    assert read_text(image, lang="en") == FIRST_LINE
    assert captured_calls == [{"lang": "en", "use_angle_cls": True}]


def test_cer_normalization_modes_handle_fullwidth_width_and_invalid_modes():
    """NFKC folds full-width digits/colons to half-width under the default mode (A-009)."""
    assert DEFAULT_CER_NORMALIZATION == "nfkc_no_whitespace"
    assert VALID_CER_NORMALIZATIONS == ("nfkc_no_whitespace", "no_whitespace", "raw")
    assert "DEFAULT_CER_NORMALIZATION" in eval_ocr.__all__
    assert "VALID_CER_NORMALIZATIONS" in eval_ocr.__all__

    # Full-width '12:' in Traditional Chinese vs ASCII '12:' from OCR output.
    fullwidth_ref = "\uff11\uff12\uff1a"
    halfwidth_hyp = "12:"
    assert compute_cer(fullwidth_ref, halfwidth_hyp) == 0.0
    assert compute_cer(fullwidth_ref, halfwidth_hyp, normalization="nfkc_no_whitespace") == 0.0
    assert compute_cer(fullwidth_ref, halfwidth_hyp, normalization="no_whitespace") == 1.0
    assert compute_cer(fullwidth_ref, halfwidth_hyp, normalization="raw") == 1.0

    with pytest.raises(ValueError):
        compute_cer_details("AB", "AB", normalization="unknown_norm")
    with pytest.raises(TypeError):
        compute_cer_details("AB", "AB", normalization=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        compute_cer_details("AB", "AB", normalization="unknown")

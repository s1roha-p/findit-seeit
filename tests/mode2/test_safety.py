"""Check the frozen medication label and OCR formatting contract."""

from pathlib import Path  # Locate src for an isolated import check.
import subprocess  # Check imports in a fresh interpreter.
import sys  # Reuse the interpreter running pytest.

import pytest  # Exercise the formatter's type guards independently.

from findsee import mode2  # Public package re-exports.
from findsee.mode2 import safety  # Source of the public medication labels.

# Traditional Chinese label from the data policy, escaped for ASCII source files.
LABEL = "\u50c5\u4f9b\u53c3\u8003\uff0c\u4ee5\u85e5\u5e2b\u8aaa\u660e\u70ba\u6e96"
# ASCII alternative for consoles that cannot display the primary label.
ASCII_LABEL = "For reference only; follow pharmacist instructions."


def test_safety_exports():
    """Expose the exact labels and formatter at both public import paths."""
    # Check the exported names independently of their values.
    names = {"MEDICATION_DISCLAIMER", "MEDICATION_DISCLAIMER_ASCII", "format_ocr_output"}
    assert set(safety.__all__) == names
    assert names | {"PRESETS", "enhance", "get_preset", "make_custom"} <= set(mode2.__all__)
    # The package's re-exports refer to the same public values and function.
    assert mode2.MEDICATION_DISCLAIMER == safety.MEDICATION_DISCLAIMER == LABEL
    assert mode2.MEDICATION_DISCLAIMER_ASCII == safety.MEDICATION_DISCLAIMER_ASCII == ASCII_LABEL
    assert mode2.format_ocr_output is safety.format_ocr_output


def test_package_import_does_not_load_live():
    """Import Mode 2 in a fresh process so other tests cannot preload live."""
    # Pass src as an argument to avoid relying on pytest's in-process sys.path.
    src_dir = Path(__file__).resolve().parents[2] / "src"
    script = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import findsee.mode2\n"
        "assert 'findsee.mode2.live' not in sys.modules\n"
    )  # Check after a normal package import before any other Mode 2 test runs.
    subprocess.run([sys.executable, "-B", "-c", script, str(src_dir)], check=True)


def test_formatter_defaults_to_primary_label():
    """Trim only the surrounding whitespace before adding the policy label."""
    # Preserve the internal newline and the recognized text verbatim.
    assert safety.format_ocr_output("  Sample\ncard \t") == f"Sample\ncard\n{LABEL}"


@pytest.mark.parametrize("ascii_only,label", [(False, LABEL), (True, ASCII_LABEL)])
def test_formatter_handles_empty_text_and_is_idempotent(ascii_only, label):
    """Return the selected label alone for blank text and avoid duplicates."""
    # Selecting the ASCII label preserves recognized non-ASCII text.
    text = "\u6e2c\u8a66"  # Synthetic OCR text meaning test.
    formatted = safety.format_ocr_output(text, ascii_only=ascii_only)
    assert formatted == f"{text}\n{label}"
    assert safety.format_ocr_output(" \n\t", ascii_only=ascii_only) == label
    # An existing label anywhere in the cleaned text suppresses a second one.
    existing = f"{label}\n{text}"
    assert safety.format_ocr_output(f"  {existing}\n", ascii_only=ascii_only) == existing


def test_formatter_can_omit_label():
    """The opt-out returns only the stripped OCR text, including empty text."""
    # Explicitly disable the label, leaving other settings at their defaults.
    assert safety.format_ocr_output("  Sample\t", include_disclaimer=False) == "Sample"
    assert safety.format_ocr_output(" \t", include_disclaimer=False) == ""


# Check one non-string input and both flags with truthy/falsy integer substitutes.
@pytest.mark.parametrize(
    "text,options",
    [(b"Sample", {}), ("Sample", {"include_disclaimer": 1}), ("Sample", {"ascii_only": 0})],
    ids=["non-string", "disclaimer-integer", "ascii-integer"],
)
def test_formatter_rejects_wrong_types(text, options):
    """The public flags require bool and the OCR result requires str."""
    # Exception text is outside the public contract.
    with pytest.raises(TypeError):
        safety.format_ocr_output(text, **options)

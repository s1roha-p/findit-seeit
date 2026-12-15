"""Closed Mandarin command vocabulary for the magnifier.

Only fixed control labels and bounded numbers may enter confirmations. Never read OCR,
medicine text, raw transcripts or image metadata aloud. No OCR action exists here.
"""

import re  # Match the entire utterance so negations and unrelated sentences cannot trigger actions.
import unicodedata  # Normalize full-width digits, punctuation and Latin abbreviations.
from dataclasses import dataclass, replace  # Copy frozen settings without modifying registered presets.

from findsee.mode2.presets import get_preset
from findsee.types import Preset

# Commands are limited to one operation per recording. No user-supplied string is a reply template.
HELP = "\u6c92\u807d\u61c2\uff0c\u53ef\u4ee5\u8aaa\uff1a\u653e\u5927\u4e00\u9ede\u3001\u5c0d\u6bd4\u9ad8\u4e00\u9ede\u3001\u767d\u5167\u969c\u6a21\u5f0f\u3002"
# Slider field -> inclusive minimum, maximum, step and spoken label. Kept in sync with the Gradio sliders.
SLIDERS = {
    "zoom": (1.0, 4.0, 0.25, "\u653e\u5927\u500d\u7387"),
    "clahe_clip": (0.5, 8.0, 0.5, "\u5c0d\u6bd4\u5ea6"),
    "sharpen_amount": (0.0, 3.0, 0.25, "\u92b3\u5229\u5ea6"),
    "blue_gain": (1.0, 2.5, 0.1, "\u6e1b\u9ec3\u88dc\u511f"),
}


@dataclass(frozen=True)
class Command:
    """An allowlisted action and its choice, signed step count or absolute zoom factor."""

    action: str
    value: str | float = ""


# Action and internal choice -> spoken label and accepted Mandarin or Latin alternatives.
_CHOICES = {
    ("preset", "cataract"): ("\u767d\u5167\u969c", "\u767d\u5167\u969c|\u767d\u5185\u969c"),
    ("preset", "amd"): ("\u9ec3\u6591\u90e8\u75c5\u8b8a", "\u8001\u5e74\u6027\u9ec3\u6591\u90e8\u75c5\u8b8a|\u9ec3\u6591\u90e8\u75c5\u8b8a|\u9ec3\u6591\u75c5\u8b8a|\u9ec4\u6591\u90e8\u75c5\u53d8|\u9ec4\u6591\u75c5\u53d8|amd"),
    ("display", "plain"): ("\u4e00\u822c\u986f\u793a", "\u4e00\u822c|\u4e00\u822c\u986f\u793a|\u666e\u901a|\u6a19\u6e96|\u666e\u901a\u986f\u793a"),
    ("display", "binary_dark"): ("\u9ed1\u5e95\u9ec3\u5b57", "\u9ad8\u5c0d\u6bd4|\u9ad8\u5c0d\u6bd4\u5ea6|\u9ad8\u5bf9\u6bd4|\u9ed1\u5e95\u9ec3\u5b57|\u9ed1\u5e95\u9ec4\u5b57"),
    ("display", "color_precomp"): ("\u6e1b\u9ec3\u88dc\u511f", "\u6e1b\u9ec3\u88dc\u511f|\u6e1b\u9ec3|\u51cf\u9ec4\u8865\u507f"),
    ("denoise", "none"): ("\u95dc\u9589\u53bb\u96dc\u8a0a", "\u95dc\u9589\u53bb\u96dc\u8a0a|\u95dc\u6389\u53bb\u96dc\u8a0a|\u4e0d\u8655\u7406|\u95dc\u9589\u964d\u566a|\u4e0d\u964d\u566a|\u5173\u95ed\u964d\u566a"),
    ("denoise", "median"): ("\u53bb\u9846\u7c92\u96dc\u9ede", "\u53bb\u9846\u7c92\u96dc\u9ede|\u53bb\u9846\u7c92|\u4e2d\u503c\u6ffe\u6ce2|\u4e2d\u503c\u964d\u566a|median"),
    ("denoise", "bilateral"): ("\u67d4\u5316\u4e26\u4fdd\u7559\u5b57\u908a", "\u67d4\u5316\u4e26\u4fdd\u7559\u5b57\u908a|\u67d4\u5316|\u96d9\u908a\u6ffe\u6ce2|\u96d9\u908a\u964d\u566a|bilateral"),
    ("denoise", "nlm"): ("\u7d30\u7dfb\u53bb\u96dc\u8a0a", "\u7d30\u7dfb\u53bb\u96dc\u8a0a|\u7d30\u7dfb\u964d\u566a|\u7cbe\u7d30\u964d\u566a|nlm"),
}
# The direction is independent of the noun so the same step phrases work for each slider.
_FIELDS = {"clahe_clip": "\u5c0d\u6bd4\u5ea6?|\u5bf9\u6bd4\u5ea6?", "sharpen_amount": "(?:\u5b57\u9ad4)?\u92b3\u5229(?:\u5ea6|\u5316)?|\u92b3\u5316|\u9510\u5316|\u6e05\u6670\u5ea6",
           "blue_gain": "\u6e1b\u9ec3(?:\u88dc\u511f)?|\u51cf\u9ec4(?:\u8865\u507f)?"}
_DIRECTIONS = {1: "\u9ad8|\u5f37|\u591a|\u5927|\u8abf\u9ad8|\u63d0\u9ad8|\u589e\u52a0|\u52a0\u5f37|\u8abf\u5f37|\u52a0", -1: "\u4f4e|\u5f31|\u5c11|\u5c0f|\u8abf\u4f4e|\u964d\u4f4e|\u6e1b\u5c11|\u6e1b\u5f31|\u8abf\u5f31|\u6e1b"}
# Convert Mandarin digits only inside a zoom expression. Other commands retain words such as "a little".
_DIGITS = str.maketrans("\u96f6\u4e00\u4e8c\u5169\u4e24\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u9ede\u70b9", "012223456789..")


def parse_command(text: str) -> Command | None:
    """Parse one complete request, allowing polite prefixes and common Whisper punctuation."""
    phrase = unicodedata.normalize("NFKC", text).casefold()
    # Preserve decimal points within numbers while dropping sentence punctuation and spacing.
    phrase = re.sub(r"[\s,\u3002!?\u3001:]", "", phrase).strip(".")
    phrase = re.sub("^(?:\u8acb|\u8bf7)?(?:\u5e6b\u6211|\u5e2e\u6211)?(?:\u628a)?(?:\u5207\u63db\u6210|\u5207\u63db\u5230|\u5207\u63db|\u63db\u6210|\u6539\u6210|\u8abf\u6210|\u958b\u555f|\u4f7f\u7528)?", "", phrase)
    # Whisper twice rendered the first syllable as its exact Mandarin homophone (dev row 21).
    if phrase in ("\u8f09\u5165\u793a\u7bc4\u85e5\u888b", "\u518d\u5165\u793a\u7bc4\u85e5\u888b", "\u8f09\u5165\u793a\u7bc4", "\u8f09\u5165\u7bc4\u4f8b", "\u52a0\u8f7d\u793a\u8303\u836f\u888b"):
        return Command("sample")
    if phrase in ("\u589e\u5f37\u5f71\u50cf", "\u589e\u5f3a\u5f71\u50cf", "\u770b\u6e05\u695a", "\u5f71\u50cf\u589e\u5f37"):
        return Command("enhance")
    for (action, choice), (_, aliases) in _CHOICES.items():
        if re.fullmatch(f"(?:{aliases})(?:\u6a21\u5f0f)?", phrase):
            return Command(action, choice)
    # A relative zoom changes one notch. Absolute zoom uses Mandarin or Arabic decimals.
    if re.fullmatch("(?:\u653e\u5927|\u518d\u653e\u5927|\u7e2e\u5c0f|\u7f29\u5c0f|\u518d\u7e2e\u5c0f)(?:\u4e00?[\u9ede\u70b9]|\u4e00\u4e9b)?", phrase):
        return Command("zoom", 1 if "\u5927" in phrase else -1)
    factor = re.fullmatch(r"(?:\u653e\u5927|\u7e2e\u5c0f|\u500d\u7387)(?:\u5230|\u6210|\u70ba)?([0-9]{1,3}(?:[.][0-9]{1,3})?)\u500d",
                          phrase.translate(_DIGITS))
    if factor:
        return Command("factor", float(factor[1]))
    for field, noun in _FIELDS.items():
        for step, direction in _DIRECTIONS.items():
            # Both "contrast higher" and "increase contrast" are conventional spoken orders.
            if re.fullmatch(f"(?:(?:{noun})(?:\u518d)?(?:{direction})|(?:{direction})(?:{noun}))(?:\u4e00?[\u9ede\u70b9]|\u4e00\u4e9b)?", phrase):
                return Command(field, step)
    return None


def apply_command(command: Command | None, current: Preset) -> tuple[Preset, str]:
    """Return immutable controls and safe speech. The UI confirms image actions only after success."""
    if command is None:
        return current, HELP
    action, value = command.action, command.value
    if action in ("sample", "enhance"):
        # Image actions have no effect on settings and need a success check at the UI boundary.
        return current, ""
    if action in ("preset", "display", "denoise"):
        label = _CHOICES[action, value][0]  # Only preconfigured labels can be spoken.
        if action == "preset":
            preset = get_preset(value)  # Reset all six controls, just like a manual preset selection.
            return preset, f"\u5df2\u5207\u63db\u6210{label}\u6a21\u5f0f\uff0c\u653e\u5927{preset.zoom:g}\u500d\u3002"
        return replace(current, **{action: value}), f"\u5df2\u5207\u63db\u6210{label}\u3002"

    # Round to the nearest slider notch, clamp, then remove floating-point noise from 0.1 steps.
    field = "zoom" if action == "factor" else action
    low, high, step, label = SLIDERS[field]
    requested = float(value) if action == "factor" else getattr(current, field) + step * float(value)
    bounded = min(high, max(low, requested))
    effective = round(low + round((bounded - low) / step) * step, 2)
    updated = replace(current, **{field: effective})
    if field == "blue_gain":
        # Gain only affects the color-precompensation display. Make the requested change visible.
        updated = replace(updated, display="color_precomp")
    unit = "\u500d" if field == "zoom" else ""
    return updated, f"{label}\u5df2\u8a2d\u70ba{effective:g}{unit}\u3002"

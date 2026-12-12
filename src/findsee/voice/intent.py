"""Map a typed or transcribed question to one canonical household item."""

import re
import unicodedata

from findsee.config import ITEM_SYNONYMS
from findsee.types import Query

# Whisper can emit Simplified Chinese even when a Traditional Chinese prompt is supplied.
_ASR_ALIASES = {"眼镜": "眼鏡", "药": "藥", "药袋": "藥袋", "药包": "藥包", "遥控": "遙控",
                "遥控器": "遙控器", "钥匙": "鑰匙", "钱包": "錢包", "手机": "手機"}
_ALIASES = {**ITEM_SYNONYMS, **{alias: ITEM_SYNONYMS[key] for alias, key in _ASR_ALIASES.items()}}


def _pattern(alias: str) -> str:
    """Avoid English substring matches while accepting English words next to Chinese text."""
    escaped = re.escape(alias)
    if alias.isascii():
        return rf"(?<![a-z0-9]){escaped}(?![a-z0-9])"
    return escaped


# Greedy matching consumes longer aliases before a shorter alias can match the same span.
_ITEM_PATTERN = re.compile("|".join(_pattern(alias) for alias in sorted(_ALIASES, key=len, reverse=True)))


def parse_query(text: str) -> Query:
    """Preserve the raw transcript and ask for clarification if it names several items."""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    items = {_ALIASES[match.group()] for match in _ITEM_PATTERN.finditer(normalized)}
    return Query(next(iter(items)) if len(items) == 1 else None, text)

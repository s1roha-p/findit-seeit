"""Map a typed or transcribed question to one canonical household item."""

import re
import unicodedata

from findsee.config import ITEM_SYNONYMS
from findsee.types import Query

# Whisper can emit Simplified Chinese even when a Traditional Chinese prompt is supplied.
# Simplified -> Traditional spellings of glasses, medicine, medicine bag/pack, remote, keys, wallet, phone, and
# of the Taiwan everyday synonyms in config.ITEM_SYNONYMS (keys, billfold, long/short wallet, telephone, mug,
# vacuum cup); each value must be a key of ITEM_SYNONYMS.
_ASR_ALIASES = {
    "\u773c\u955c": "\u773c\u93e1", "\u836f": "\u85e5",
    "\u836f\u888b": "\u85e5\u888b", "\u836f\u5305": "\u85e5\u5305",
    "\u9065\u63a7": "\u9059\u63a7", "\u9065\u63a7\u5668": "\u9059\u63a7\u5668",
    "\u94a5\u5319": "\u9470\u5319", "\u9501\u5319": "\u9396\u5319",
    "\u94b1\u5305": "\u9322\u5305", "\u76ae\u5939": "\u76ae\u593e",
    "\u957f\u5939": "\u9577\u593e", "\u77ed\u5939": "\u77ed\u593e",
    "\u624b\u673a": "\u624b\u6a5f", "\u7535\u8bdd": "\u96fb\u8a71",
    "\u9a6c\u514b\u676f": "\u99ac\u514b\u676f", "\u4fdd\u6e29\u676f": "\u4fdd\u6eab\u676f",
}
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

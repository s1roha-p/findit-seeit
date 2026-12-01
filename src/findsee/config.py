"""Shared paths, target item vocabulary, defaults, and environment variable names for FindSee.

This module centralizes repository-relative directories (``docs/project/DATA_POLICY.md`` and
``docs/project/ENVIRONMENT.md``), the Mode 1 target item list (``docs/project/WORK_SPLIT.md``),
read-only synonym mappings, retention/detection defaults, and the documented environment variable
names.

Privacy and safety guarantees:
- Pure Python standard library only (``os``, ``pathlib``, ``types.MappingProxyType``).
- Never reads ``.env`` or ``.env.*`` files, never reads API key environment variables, and never
  dumps ``os.environ``.
- Only ``get_data_dir()`` inspects ``os.environ.get("FINDSEE_DATA_DIR")``.
- Performs zero filesystem writes (never creates directories or files on import or call).
"""

from __future__ import annotations

import os  # os.environ.get("FINDSEE_DATA_DIR") inside get_data_dir() only
from pathlib import Path  # cross-platform filesystem paths anchored at REPO_ROOT
from types import MappingProxyType  # read-only view for ITEM_SYNONYMS so callers cannot mutate it

# Public symbols exported by ``findsee.config`` (exact frozen interface in LANES.md section 1.2).
__all__ = [
    "CACHE_DIR",
    "DATA_DIR",
    "DEFAULT_DETECTION_SCORE_THRESHOLD",
    "DEFAULT_RETENTION_HOURS",
    "DEFAULT_SNAPSHOT_CADENCE_SECONDS",
    "ENV_VAR_NAMES",
    "ITEM_SYNONYMS",
    "MANIFESTS_DIR",
    "MODELS_DIR",
    "PRESETS_FILE",
    "RAW_DATA_DIR",
    "REPO_ROOT",
    "RUNTIME_DATA_DIR",
    "SNAPSHOTS_DIR",
    "TARGET_ITEMS",
    "get_data_dir",
]

# Repository root derived from ``src/findsee/config.py`` -> parents[0]=findsee, parents[1]=src, parents[2]=root.
REPO_ROOT: Path = Path(__file__).resolve().parents[2]

# Top-level data directory (``data/raw/`` and ``data/runtime/`` are git-ignored; ``data/manifests/`` is tracked).
DATA_DIR: Path = REPO_ROOT / "data"

# Consented original photos and voice recordings (git-ignored per DATA_POLICY.md).
RAW_DATA_DIR: Path = DATA_DIR / "raw"

# Runtime Mode 1 artifacts such as periodic snapshots and the memory store (git-ignored per DATA_POLICY.md).
RUNTIME_DATA_DIR: Path = DATA_DIR / "runtime"

# Directory where periodic Mode 1 camera snapshots are stored before retention pruning.
SNAPSHOTS_DIR: Path = RUNTIME_DATA_DIR / "snapshots"

# Tracked CSV manifests (sha256, session, split, consent note, size band, ground-truth text).
MANIFESTS_DIR: Path = DATA_DIR / "manifests"

# Optional JSON file path for persisted custom Mode 2 presets under ``data/``.
PRESETS_FILE: Path = DATA_DIR / "presets.json"

# Git-ignored local directory for downloaded model weights (YOLO / Whisper).
MODELS_DIR: Path = REPO_ROOT / "models"

# Git-ignored local cache directory for Hugging Face, PyTorch, and PaddleX caches.
CACHE_DIR: Path = REPO_ROOT / ".cache"

# Canonical Mode 1 target items in WORK_SPLIT.md order, written with pure-ASCII \uXXXX escapes:
#   1. "\u8001\u82b1\u773c\u93e1" = reading glasses (lao-hua yan-jing)
#   2. "\u85e5\u888b"             = drug bag (yao-dai)
#   3. "\u9059\u63a7\u5668"       = remote control (yao-kong-qi)
#   4. "\u9470\u5319"             = keys (yao-shi)
#   5. "\u9322\u5305"             = wallet (qian-bao)
#   6. "\u624b\u6a5f"             = phone (shou-ji)
#   7. "\u676f\u5b50"             = cup (bei-zi)
TARGET_ITEMS: tuple[str, ...] = (
    "\u8001\u82b1\u773c\u93e1",
    "\u85e5\u888b",
    "\u9059\u63a7\u5668",
    "\u9470\u5319",
    "\u9322\u5305",
    "\u624b\u6a5f",
    "\u676f\u5b50",
)

# Private mutable backing dict for ITEM_SYNONYMS; immediately wrapped in MappingProxyType below.
# Maps every canonical TARGET_ITEMS entry, common zh-TW synonyms, and lowercase English aliases
# to a canonical value strictly in TARGET_ITEMS.
_ITEM_SYNONYMS_DATA: dict[str, str] = {
    # Canonical Traditional Chinese target items (identity mappings).
    "\u8001\u82b1\u773c\u93e1": "\u8001\u82b1\u773c\u93e1",  # reading glasses -> reading glasses
    "\u85e5\u888b": "\u85e5\u888b",  # drug bag -> drug bag
    "\u9059\u63a7\u5668": "\u9059\u63a7\u5668",  # remote control -> remote control
    "\u9470\u5319": "\u9470\u5319",  # keys -> keys
    "\u9322\u5305": "\u9322\u5305",  # wallet -> wallet
    "\u624b\u6a5f": "\u624b\u6a5f",  # phone -> phone
    "\u676f\u5b50": "\u676f\u5b50",  # cup -> cup
    # Traditional Chinese everyday synonyms (WORK_SPLIT.md & LANES.md section 1.2).
    "\u773c\u93e1": "\u8001\u82b1\u773c\u93e1",  # glasses -> reading glasses
    "\u85e5": "\u85e5\u888b",  # medicine -> drug bag
    "\u85e5\u5305": "\u85e5\u888b",  # medicine pack -> drug bag
    "\u85e5\u55ae": "\u85e5\u888b",  # prescription slip -> drug bag
    "\u9059\u63a7": "\u9059\u63a7\u5668",  # remote (short) -> remote control
    "\u76ae\u593e": "\u9322\u5305",  # billfold / wallet -> wallet
    "\u6c34\u676f": "\u676f\u5b50",  # water cup -> cup
    # Lowercase English aliases for bilingual prompts and tests.
    "glasses": "\u8001\u82b1\u773c\u93e1",
    "reading glasses": "\u8001\u82b1\u773c\u93e1",
    "medicine": "\u85e5\u888b",
    "drug bag": "\u85e5\u888b",
    "remote": "\u9059\u63a7\u5668",
    "keys": "\u9470\u5319",
    "key": "\u9470\u5319",
    "wallet": "\u9322\u5305",
    "phone": "\u624b\u6a5f",
    "cup": "\u676f\u5b50",
}

# Read-only synonym lookup table mapping aliases to canonical TARGET_ITEMS entries.
ITEM_SYNONYMS: MappingProxyType[str, str] = MappingProxyType(_ITEM_SYNONYMS_DATA)

# Default minimum confidence score (unitless, in [0.0, 1.0]) for Mode 1 object detections.
DEFAULT_DETECTION_SCORE_THRESHOLD: float = 0.30

# Default Mode 1 snapshot retention window in hours (DATA_POLICY.md privacy design: 24 hours).
DEFAULT_RETENTION_HOURS: int = 24

# Default interval in seconds between periodic Mode 1 snapshots (5 minutes = 300 seconds).
DEFAULT_SNAPSHOT_CADENCE_SECONDS: int = 300

# Documented environment variable names from docs/project/ENVIRONMENT.md (names only; values are never read here).
ENV_VAR_NAMES: tuple[str, ...] = (
    "FINDSEE_VLM_PROVIDER",
    "FINDSEE_VLM_MODEL",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "FINDSEE_DATA_DIR",
    "HF_HOME",
    "TORCH_HOME",
    "PADDLE_PDX_CACHE_HOME",
)


def get_data_dir() -> Path:
    """Return the active FindSee data directory without creating it on disk.

    Reads only ``os.environ.get("FINDSEE_DATA_DIR")`` (never reads ``.env`` files or any other
    environment variables). When ``FINDSEE_DATA_DIR`` is set to a non-empty string after stripping
    surrounding whitespace, returns ``Path(cleaned_value)``; otherwise falls back to ``DATA_DIR``.

    Returns:
        ``Path`` pointing to the overridden data directory or the default ``DATA_DIR``.
    """
    # Read only the single documented non-secret data-directory override variable.
    raw_override: str | None = os.environ.get("FINDSEE_DATA_DIR")
    # Use the override only when it is set and contains non-whitespace characters.
    if raw_override is not None:
        cleaned_override: str = raw_override.strip()
        if cleaned_override:
            return Path(cleaned_override)
    # Fall back to the repository-relative default data directory when unset or blank.
    return DATA_DIR

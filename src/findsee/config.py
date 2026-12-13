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
import subprocess  # read-only `git check-ignore -q` query inside ensure_safe_derived_output
from types import MappingProxyType  # read-only view for ITEM_SYNONYMS so callers cannot mutate it

# Public symbols exported by ``findsee.config`` (sorted alphabetically).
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
    "PRIVATE_DATA_DIR",
    "RAW_DATA_DIR",
    "REPO_ROOT",
    "RUNTIME_DATA_DIR",
    "SNAPSHOTS_DIR",
    "TARGET_ITEMS",
    "ensure_safe_derived_output",
    "get_data_dir",
    "get_manifests_dir",
    "get_presets_file",
    "get_private_data_dir",
    "get_raw_data_dir",
    "get_runtime_data_dir",
    "get_snapshots_dir",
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

# Git-ignored home for derived artifacts and PII sidecars generated from data/raw/ (A-007).
PRIVATE_DATA_DIR: Path = DATA_DIR / "private"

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
    # Further everyday Taiwan words (Gemini zh-TW review 5.1). Each key maps to exactly one item and
    # never occurs inside another item's alias, so longest-first substring matching stays unambiguous.
    "\u9396\u5319": "\u9470\u5319",  # keys (colloquial variant) -> keys
    "\u99ac\u514b\u676f": "\u676f\u5b50",  # mug -> cup
    "\u4fdd\u6eab\u676f": "\u676f\u5b50",  # thermos cup -> cup
    "\u8336\u676f": "\u676f\u5b50",  # tea cup -> cup
    "\u76ae\u5305": "\u9322\u5305",  # purse / leather wallet -> wallet
    "\u9577\u593e": "\u9322\u5305",  # long wallet -> wallet
    "\u77ed\u593e": "\u9322\u5305",  # short (bifold) wallet -> wallet
    "\u96fb\u8a71": "\u624b\u6a5f",  # telephone -> phone (the only phone-like target)
    "\u884c\u52d5\u96fb\u8a71": "\u624b\u6a5f",  # mobile telephone -> phone
    "\u8001\u82b1": "\u8001\u82b1\u773c\u93e1",  # "presbyopia", colloquial for reading glasses -> reading glasses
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
    "mug": "\u676f\u5b50",  # matched as a whole word by LocalBackend.parse_query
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


def get_raw_data_dir() -> Path:
    """Return the active raw media directory derived from :func:`get_data_dir`."""
    # Derive dynamically so FINDSEE_DATA_DIR overrides apply consistently across Parts A/B/C/D.
    return get_data_dir() / "raw"


def get_runtime_data_dir() -> Path:
    """Return the active runtime scratch/cache directory derived from :func:`get_data_dir`."""
    # Runtime snapshots, memory stores, and Gradio upload caches share this git-ignored parent.
    return get_data_dir() / "runtime"


def get_snapshots_dir() -> Path:
    """Return the active Mode 1 snapshot directory derived from :func:`get_runtime_data_dir`."""
    # Keep capture and pruning pointed at the exact same directory regardless of FINDSEE_DATA_DIR.
    return get_runtime_data_dir() / "snapshots"


def get_manifests_dir() -> Path:
    """Return the active manifest directory derived from :func:`get_data_dir`."""
    # Ensures default manifest discovery honors the shared data root configuration.
    return get_data_dir() / "manifests"


def get_private_data_dir() -> Path:
    """Return the active git-ignored private directory derived from :func:`get_data_dir`."""
    # Holds derived images from data/raw/ and real-drug-bag ground-truth sidecars (A-004, A-007).
    return get_data_dir() / "private"


def get_presets_file() -> Path:
    """Return the active custom Mode 2 presets JSON path derived from :func:`get_data_dir`."""
    # Custom presets live inside the active data root rather than a stale import-time constant.
    return get_data_dir() / "presets.json"


def ensure_safe_derived_output(
    input_path: Path | str,
    output_path: Path | str,
    *,
    repo_root: Path | None = None,
) -> None:
    """Refuse tracked/non-ignored output paths when ``input_path`` comes from ``data/raw/``.

    Enforces ``DATA_POLICY.md`` (A-007): images derived from consented raw photos under
    ``data/raw/`` may be saved inside ``data/private/`` (or a path explicitly ignored by git,
    or external test directories outside the active data root), never into tracked repo paths.

    Args:
        input_path: source photo path supplied by the caller.
        output_path: destination path for a derived image or sidecar artifact.
        repo_root: optional repository root override (primarily for isolated tests).

    Raises:
        ValueError: ``input_path`` resides under ``data/raw/`` and ``output_path`` targets a
            tracked/non-ignored repository location or a non-``private`` folder under ``data/``.
    """
    # Resolve repository root, active raw/private roots, and both caller paths cleanly.
    root: Path = (REPO_ROOT if repo_root is None else Path(repo_root)).resolve()
    raw_active: Path = get_raw_data_dir().resolve()
    raw_repo: Path = (root / "data" / "raw").resolve()
    private_active: Path = get_private_data_dir().resolve()
    private_repo: Path = (root / "data" / "private").resolve()
    data_active: Path = get_data_dir().resolve()

    in_resolved: Path = Path(input_path).resolve()
    out_resolved: Path = Path(output_path).resolve()

    # Non-raw inputs (synthetic fixtures, temp test cards) are unrestricted by this policy check.
    is_raw_input: bool = in_resolved.is_relative_to(raw_active) or in_resolved.is_relative_to(raw_repo)
    if not is_raw_input:
        return

    # Writes directly inside data/private/ (active or repo-anchored) are explicitly sanctioned.
    is_private_output: bool = (
        out_resolved.is_relative_to(private_active) or out_resolved.is_relative_to(private_repo)
    )
    if is_private_output:
        return

    # Even when FINDSEE_DATA_DIR points outside repo_root, forbid non-private subfolders of data/.
    if out_resolved.is_relative_to(data_active):
        raise ValueError(
            f"Derived output from data/raw/ must live under data/private/; refused {output_path}"
        )

    # For paths inside the git checkout, query `git check-ignore -q` (argv list, no shell).
    if out_resolved.is_relative_to(root):
        try:
            check = subprocess.run(
                ["git", "check-ignore", "-q", str(out_resolved)],
                cwd=root,
                capture_output=True,
                check=False,
            )
            ignored: bool = check.returncode == 0
        except OSError:
            ignored = False
        if not ignored:
            raise ValueError(
                "Derived image from data/raw/ must be written inside data/private/ "
                f"(or a git-ignored path); refused {output_path}"
            )

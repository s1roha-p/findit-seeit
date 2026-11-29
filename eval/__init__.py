"""Evaluation harness package for FindSee (Part D shared modules and part scripts).

This file marks ``eval/`` as an importable Python package without triggering disk I/O or importing heavy optional
dependencies (such as ``paddleocr``). Submodules are imported explicitly by callers, e.g. ``eval.simulate``,
``eval.records``, and ``eval.ocr``.
"""

from __future__ import annotations

# Keep the top-level package namespace empty so importing ``eval`` never loads optional or heavy submodules.
__all__: list[str] = []

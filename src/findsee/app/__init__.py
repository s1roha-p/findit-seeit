"""FindSee unified Gradio app package (Part D: ``B-13`` & ``B-17``).

Contract: ``work/gemini-main/D-20261201T0951Z-gemini-c68b/LANES.md`` section 1.3.

Public exports:
- ``AppController``, ``DemoBackend``, ``create_demo_controller``: UI-agnostic orchestration and offline demo stub.
- ``Mode1Answer``, ``HandoffResult``, ``Mode2Result``: frozen result dataclasses exchanged across Mode 1 and Mode 2.
- ``build_app``: Gradio 6.32.0 ``Blocks`` builder for the unified two-tab interface.
"""

from __future__ import annotations

from findsee.app.controller import (  # UI-agnostic Mode 1/2 controller, demo backend, and result dataclasses.
    AppController,
    DemoBackend,
    HandoffResult,
    Mode1Answer,
    Mode2Result,
    create_demo_controller,
)
from findsee.app.main import build_app  # Gradio 6 Blocks application factory.

# Public API exported by ``from findsee.app import *`` (frozen in LANES.md section 1.3).
__all__ = [
    "AppController",
    "DemoBackend",
    "HandoffResult",
    "Mode1Answer",
    "Mode2Result",
    "build_app",
    "create_demo_controller",
]

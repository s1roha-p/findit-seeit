"""Package entry point for ``python -m findsee.app`` (Part D: ``B-13`` & ``B-17``).

Contract: ``work/gemini-main/D-20261201T0951Z-gemini-c68b/LANES.md`` section 1.3.
Delegates directly to ``findsee.app.main.main()`` and exits with its integer status code.
"""

from __future__ import annotations

from findsee.app.main import main  # Gradio app CLI entry point returning integer exit code.

# Execute the app CLI only when invoked as a module (``python -m findsee.app``).
if __name__ == "__main__":
    raise SystemExit(main())

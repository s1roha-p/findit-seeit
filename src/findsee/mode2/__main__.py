"""Package entry point for ``python -m findsee.mode2`` (Part C).

Contract: ``work/gemini-main/C-20261129T1830Z-gemini-4c2a/LANES.md`` section 1.2.
Delegates directly to ``findsee.mode2.cli.main()`` and exits with its return status.
"""

from __future__ import annotations

from findsee.mode2.cli import main  # Mode 2 CLI entry point returning integer exit code.

# Forward CLI exit code to the Python process when executed via ``python -m findsee.mode2``.
raise SystemExit(main())

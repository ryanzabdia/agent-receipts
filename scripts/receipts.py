"""Run agent-receipts straight from a checkout or plugin folder: no install, no PATH setup.

    python scripts/receipts.py check
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent_receipts.cli import main  # noqa: E402

raise SystemExit(main())

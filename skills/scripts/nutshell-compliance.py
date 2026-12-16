#!/usr/bin/env python3
"""Use the same validator as the phone bridge, without importing ADK."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from lead import load_draft, main, validate_draft

__all__ = ["load_draft", "main", "validate_draft"]

if __name__ == "__main__":
    raise SystemExit(main())

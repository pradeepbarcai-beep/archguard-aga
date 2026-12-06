#!/usr/bin/env python3
"""Compatibility wrapper for verify_setup.py."""

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPTS_DIR))

try:
    from verify_setup import main
except ImportError:
    import importlib.util
    spec = importlib.util.spec_from_file_location("verify_setup", _SCRIPTS_DIR / "verify_setup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    main = module.main

if __name__ == "__main__":
    sys.exit(main())

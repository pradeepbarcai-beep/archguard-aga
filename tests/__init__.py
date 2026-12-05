"""Test package. The archguard engine is shipped inside the waf-assess skill, so
its folder is put on ``sys.path`` before any test module imports it."""

import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1] / ".apm" / "skills" / "waf-assess" / "scripts"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

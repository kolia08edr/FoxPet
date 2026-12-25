"""Где лежат файлы программы."""

import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)

# В собранной программе config и assets лежат рядом с .exe, чтобы их можно было менять.
ROOT = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
ASSETS_DIR = ROOT / "assets"

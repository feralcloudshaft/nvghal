# free signals: https://194-242-56-10.sslip.io/m/gh
import sys
from pathlib import Path

# Ensure package root is always in sys.path regardless of execution CWD
PKG_ROOT = Path(__file__).resolve().parent.parent
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

"""Allow unittest discovery from the checkout or its parent directory."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

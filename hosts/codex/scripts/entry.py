"""Run Trellis with the Codex host adapter selected by this entry point."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    from trellis.__main__ import run

    raise SystemExit(run(sys.argv[1:], host_name="codex"))

"""Entry point for `python -m trellis` and for running a checkout directory directly."""

from __future__ import annotations

import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trellis.cli import main


def run(argv: list[str], *, host_name: str | None = None) -> int:
    try:
        return main(argv, host_name=host_name)
    except (ValueError, OSError) as exc:
        print(f"trellis: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))

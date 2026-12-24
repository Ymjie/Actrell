"""Run a CLI command in a child process that dies at a transaction boundary."""

import os
import sys
from pathlib import Path


def interrupt(*args, **kwargs):
    os._exit(79)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from trellis.__main__ import run
    from trellis.kernel import store as state
    from trellis.capabilities.delivery import transactions as delivery

    point = sys.argv[1]
    if point == "copy":
        delivery.shutil.copyfileobj = interrupt
    elif point == "rename":
        delivery.publish_directory = interrupt
    elif point == "verify":
        delivery.verify = interrupt
    elif point in ("before", "after"):
        write = state.write_json

        def write_or_exit(path, value):
            if path.name == "work.json" and point == "before":
                interrupt()
            write(path, value)
            if path.name == "work.json" and point == "after":
                interrupt()

        state.write_json = write_or_exit
    else:
        raise ValueError(point)

    raise SystemExit(run(sys.argv[2:], host_name="codex"))

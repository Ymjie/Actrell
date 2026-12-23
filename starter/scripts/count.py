"""Read and write only the file ports supplied by Trellis."""
import json
import os
from pathlib import Path


def main():
    source = Path(os.environ["TRELLIS_INPUT_DOCUMENT"])
    target = Path(os.environ["TRELLIS_OUTPUT_RESULT"])
    lines = source.read_text(encoding="utf-8").splitlines()
    with target.open("x", encoding="utf-8") as stream:
        json.dump({"lines": len(lines)}, stream)


if __name__ == "__main__":
    main()

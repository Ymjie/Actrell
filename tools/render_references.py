"""Verify the shipped Markdown and run its examples against the public API."""

import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from actrell import Runtime
from actrell.interaction.content import Guidance


def main():
    package = Path(__file__).resolve().parents[1] / "actrell"
    with TemporaryDirectory() as home, patch.dict(os.environ, ACTRELL_HOME=home):
        verify(package)


def verify(package):
    print("Interaction", Guidance().version)
    pages = sorted(package.rglob("*.md"))
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", text):
            target = (page.parent / link.split("#")[0]).resolve()
            if not target.is_relative_to(package) or not target.exists():
                raise ValueError(f"{page}: broken local link {link}")
        for language, block in re.findall(r"```(python|json)\n(.*?)```", text, re.S):
            if language == "python":
                exec(compile(block, str(page), "exec"), {})
            else:
                json.loads(block)
    with TemporaryDirectory() as root:
        runtime = Runtime(root)
        for item in runtime.architectures()["architectures"]:
            name = item["qualified_name"]
            info = runtime.architectures(name)
            if info["diagnostics"] or info["definition_source"] != "package":
                raise ValueError(f"invalid builtin definition: {name}")
            definition = runtime.definitions(name, ref=info["definition_id"])["definition"]
            runtime.compile(name, definition=definition, version=info["version"], check=True)
            print(name, info["version"], info["constraints"])
    print(f"Verified {len(pages)} Markdown files")


if __name__ == "__main__":
    main()

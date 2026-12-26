"""Validate the packaged guidance independently of any running instance."""

import hashlib
import re
from pathlib import Path

from .sections import SECTIONS

ROOT = Path(__file__).resolve().parent
TOKEN = re.compile(r"{{([a-z_]+)}}")


class Guidance:
    def __init__(self, root=ROOT):
        self.sections = {}
        digest = hashlib.sha256()
        for path in sorted(root.glob("*.py")) + sorted((root / "guidance").glob("*.md")):
            content = path.read_bytes()
            digest.update(path.name.encode())
            digest.update(content)
            if path.suffix == ".md":
                self._read(path, content.decode("utf-8"))
        missing = SECTIONS.keys() - self.sections.keys()
        if missing:
            raise ValueError(f"missing guidance: {sorted(missing)}")
        self.version = digest.hexdigest()[:16]

    def _read(self, path, text):
        for link in re.findall(r"\]\(([^)]+)\)", text):
            target = (path.parent / link.split("#")[0]).resolve()
            if not target.is_relative_to(path.parents[2]) or not target.is_file():
                raise ValueError(f"{path}: broken link {link}")
        parts = re.split(r"^## ([^\n]+)$", text, flags=re.MULTILINE)
        for key, body in zip(parts[1::2], parts[2::2]):
            if key in self.sections:
                raise ValueError(f"duplicate guidance: {key}")
            if key not in SECTIONS or not body.strip():
                raise ValueError(f"invalid guidance: {key}")
            remainder = TOKEN.sub("", body)
            if "{{" in remainder or "}}" in remainder or set(TOKEN.findall(body)) != set(SECTIONS[key].split()):
                raise ValueError(f"invalid placeholders: {key}")
            self.sections[key] = body.strip()

    def text(self, section, **values):
        return TOKEN.sub(lambda match: str(values[match[1]]), self.sections[section])

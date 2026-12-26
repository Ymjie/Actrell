"""Markdown discovery, content versions and first-writer definition publication."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .kernel.constraints import constraints
from .kernel.definition import EXTRACTION, extract, GUIDANCE
from .kernel.errors import DeclarationError, InvalidRequest
from .kernel.idempotency import signature
from .kernel.values import canonical, decode, plain


def version(bundle):
    return signature(bundle.get("protocol", "6.0"), bundle)


def read_bundle(directory):
    original = (directory / "ARCHITECTURE.md").read_bytes().decode("utf-8")
    if not original.strip():
        raise DeclarationError("empty ARCHITECTURE.md")
    module = directory / "constraints.py"
    package = directory / "constraints"
    files = {}
    if package.exists() or package.is_symlink():
        if module.exists() or not (package / "__init__.py").is_file():
            raise DeclarationError("provide either constraints.py or a constraints package with __init__.py")
        paths = sorted(package.rglob("*.py"))
    elif module.exists() or module.is_symlink():
        paths = [module]
    else:
        paths = []
    for path in paths:
        files[path.relative_to(directory).as_posix()] = path.read_bytes().decode("utf-8")
    return {"protocol": "6.1", "original": original, "files": files}


class Catalog:
    def __init__(self, root):
        self.roots = (Path(__file__).parent / "architectures", root / "actrell_architectures")
        self.cache = root / ".actrell" / "definitions"

    def entries(self):
        entries = {}
        for root in self.roots:
            for path in sorted(root.glob("*/ARCHITECTURE.md")):
                name = path.parent.name
                if name in entries:
                    raise DeclarationError(f"duplicate architecture: {name}")
                entries[name] = path.parent
        return entries

    def load(self, name):
        directory = self.entries().get(name)
        if directory is None:
            raise InvalidRequest("unknown architecture", field="name")
        bundle = read_bundle(directory)
        digest = version(bundle)
        path = self.cache / (digest + ".json")
        try:
            saved = decode(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            saved = None
        else:
            saved = extract(bundle["original"], saved)
        return bundle, digest, saved

    def describe(self, name):
        bundle, digest, saved = self.load(name)
        with constraints(bundle["files"]) as hooks:
            if saved is not None:
                hooks.call("validate_definition", {"definition": saved})
            return {"name": name, "version": digest, "original": bundle["original"],
                    "constraints": list(hooks.callbacks), "definition": saved,
                    "guidance": GUIDANCE if saved is None else None,
                    "extraction": plain(EXTRACTION) if saved is None else None}

    def prepare(self, name, data, expected):
        bundle, digest, saved = self.load(name)
        if (data is not None or expected is not None) and expected != digest:
            raise InvalidRequest("read architectures NAME and supply its current version", field="version")
        if data is not None:
            if not isinstance(data, dict) or "goal" not in data:
                raise InvalidRequest("将含 goal、basis、rules、kinds、completion 的定义放入 --definition，"
                                     "名称后的位置参数只填写本次输入", field="definition.goal")
            proposed = extract(bundle["original"], data)
            if saved is not None and canonical(saved) != canonical(proposed):
                raise InvalidRequest("definition conflict, reuse registered definition", field="definition")
            saved = proposed
        if saved is None:
            raise InvalidRequest("activate NAME 输入JSON --version 版本 --definition 定义JSON，版本来自 architectures NAME", field="definition")
        return {"architecture": {"name": name, "version": digest}, "bundle": bundle, "definition": saved}

    def publish(self, digest, definition):
        # Link a complete file once. A concurrent winner can never be overwritten.
        self.cache.mkdir(parents=True, exist_ok=True)
        path = self.cache / (digest + ".json")
        with TemporaryDirectory(dir=self.cache) as tmp:
            source = Path(tmp, "definition")
            with source.open("wb") as stream:
                stream.write(canonical(definition).encode())
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(source, path)
            except FileExistsError:
                if canonical(decode(path.read_text(encoding="utf-8"))) != canonical(definition):
                    raise InvalidRequest("definition conflict, reuse registered definition", field="definition")

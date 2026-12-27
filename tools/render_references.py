"""Verify the shipped Markdown and run its examples against the public API."""

import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from actrell import Runtime, __version__
from actrell.catalog.reviews import REPORT
from actrell.catalog.schema import EXTRACTION, RESERVED, SYSTEM_ACTIONS
from actrell.interaction.guidance import DESIGN_SKILL
from actrell.interaction.advice import GUIDANCE
from actrell.kernel.contracts import BOUNDS, TYPES, field_paths, parse
from actrell.runtime.extension import HOOKS
from actrell.tools import TOOLS


def main():
    package = Path(__file__).resolve().parents[1] / "actrell"
    with TemporaryDirectory() as home, patch.dict(os.environ, ACTRELL_HOME=home):
        verify(package)


def verify_signatures(text):
    signatures = dict(re.findall(r"^(\w+)\((.*)\)$", text, re.M))
    if signatures.keys() != TOOLS.keys():
        raise ValueError("Skill signatures must cover every shared command")
    for name, fields in TOOLS.items():
        expected = []
        for key, field in fields.items():
            optional = "" if field["required"] else "?"
            kind = field["type"]
            suffix = "" if kind == "string" else ":" + kind
            expected.append(key + optional + suffix)
        if sorted(signatures[name].split(", ")) != sorted(expected):
            raise ValueError(f"Expected Skill signature {name}({', '.join(expected)})")


def verify_request_table(package):
    skills = package / "skills"
    protocol = skills / "actrell-protocol/SKILL.md"
    text = protocol.read_text(encoding="utf-8")
    verify_signatures(text)
    commands = set()
    actions = set()
    for line in text.splitlines():
        if not line.startswith("| ") or "`{" not in line:
            continue
        _, _, operation, template, _ = line.split("|")
        values = json.loads(template.strip().strip("`"))
        command = operation.strip()
        if command in TOOLS:
            parse(TOOLS[command], values)
            commands.add(command)
        else:
            parse(TOOLS["act"], {"view_id": "<视图号>", "action": command, "values": values})
            actions.add(command)
    if commands != TOOLS.keys():
        raise ValueError("Skill request table does not cover the shared commands")
    if actions != RESERVED:
        raise ValueError("Skill action templates must match the reserved business actions")

    # Resolve the cross-references in the declaration before publishing its template.
    design = (package / DESIGN_SKILL).read_text(encoding="utf-8")
    template = design.split("## 当场生成")[1].split("~~~json\n")[1].split("~~~")[0]
    definition = json.loads(template.replace("<输入类型>", "string").replace("<字段类型>", "integer"))
    with TemporaryDirectory() as root:
        runtime = Runtime(root)
        path = runtime.catalog.project.path("project/检查")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(definition, ensure_ascii=False), encoding="utf-8")
        method = runtime.read(name="检查", ref="architecture")
        if method.get("diagnostics") or runtime.instances():
            raise ValueError("Skill declaration must be usable without creating an instance")
        runtime.start("检查", {"<输入名>": "检查"}, version=method["version"], check=True)

    # The host and each transport consume the same request table.
    for page in (package / "SKILL.md", skills / "actrell-cli/SKILL.md", skills / "actrell-mcp/SKILL.md"):
        text = page.read_text(encoding="utf-8")
        links = re.findall(r"\]\(([^)#]+)", text)
        if protocol.resolve() not in {(page.parent / link).resolve() for link in links}:
            raise ValueError(f"{page}: missing link to the protocol Skill")
        if any(f"| {name} | `{{" in text for name in TOOLS):
            raise ValueError(f"{page}: keep request templates in the protocol Skill")


def verify_authoring(package):
    guide = package / DESIGN_SKILL
    text = guide.read_text(encoding="utf-8")
    keys = RESERVED | SYSTEM_ACTIONS
    for path in field_paths({"fields": EXTRACTION}, ""):
        keys.update(re.findall(r"[a-zA-Z_]+", path))
    keys.update(TYPES.values())
    for bounds in BOUNDS.values():
        keys.update(bounds)
    contracts = (package / "references/contracts.md").read_text(encoding="utf-8")
    prose = re.sub(r"\]\([^)]+\)", "]", text + contracts)
    missing = keys - set(re.findall(r"@?[a-zA-Z_]+", prose))
    if missing:
        raise ValueError(f"{guide}: missing architecture capabilities {sorted(missing)}")
    developer = (package / "skills/actrell-develop/SKILL.md").read_text(encoding="utf-8")
    for hook in HOOKS:
        signature = f"{hook}(ctx)"
        if signature not in text or signature not in developer:
            raise ValueError(f"Design and development Skills must cover {signature}")

    with TemporaryDirectory() as root:
        runtime = Runtime(root)
        reply = runtime.read(ref="authoring")
        if reply["detail"] != text:
            raise ValueError("The tool must return the same design Skill")
        sources = {package / source for source in reply["refs"].values()}
        manuals = {package / "SKILL.md", *(package / "skills").rglob("*.md"), *(package / "references").glob("*.md")}
        if sources != manuals:
            raise ValueError(f"Public guide index mismatch: {sources ^ manuals}")
        example = text.split("~~~json\n")[1].split("~~~")[0]
        path = Path(reply["directory"]) / "分派.json"
        path.parent.mkdir(parents=True)
        path.write_text(example, encoding="utf-8")
        if runtime.read(name="分派", ref="architecture").get("diagnostics"):
            raise ValueError(f"{guide}: invalid example")


def verify(package):
    print("Actrell", __version__)
    verify_request_table(package)
    verify_authoring(package)
    pages = sorted(package.rglob("*.md"))
    for page in pages:
        text = page.read_text(encoding="utf-8")
        targets = set()
        for link in re.findall(r"\]\(([^)]+)\)", text):
            path, _, anchor = link.partition("#")
            target = (page.parent / path).resolve() if path else page
            if not anchor:
                targets.add(target)
            if not target.is_relative_to(package) or not target.is_file():
                raise ValueError(f"{page}: broken local link {link}")
            if anchor:
                headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
                if anchor not in {title.lower().replace(" ", "-") for title in headings}:
                    raise ValueError(f"{page}: broken section link {link}")
        if page.name == "SKILL.md" and page != package / DESIGN_SKILL and package / DESIGN_SKILL not in targets:
            raise ValueError(f"{page}: missing link to the full design Skill")
        for _, language, block in re.findall(r"^(~~~|```)(python|json)\n(.*?)^\1", text, re.S | re.M):
            if language == "python":
                exec(compile(block, str(page), "exec"), {})
            elif page == package / "references/guidance.md":
                parse(GUIDANCE, json.loads(block))
            elif page == package / "skills/actrell-compile/SKILL.md":
                parse(REPORT, json.loads(block.replace("<核对方式>", "self")))
            else:
                json.loads(block)
    with TemporaryDirectory() as root:
        runtime = Runtime(root)
        for item in runtime.architectures()["architectures"]:
            name = item["qualified_name"]
            info = runtime.architectures(name)
            if info["diagnostics"] or info["definition_source"] != "package":
                raise ValueError(f"invalid builtin definition: {name}")
            candidate = runtime.definitions(name, ref=info["definition_id"])
            if not candidate["approved"]:
                raise ValueError(f"missing semantic review: {name}")
            definition = candidate["definition"]
            checked = runtime.compile(name, definition=definition, version=info["version"], check=True)
            if checked.get("diagnostics") or checked["definition_id"] != info["definition_id"]:
                raise ValueError(f"invalid release or guidance: {name}")
            print(name, info["version"], info["code"])
    print(f"Verified {len(pages)} Markdown files")


if __name__ == "__main__":
    main()

"""Refresh the shipped API pages from the same declarations as runtime discovery."""

from pathlib import Path
from tempfile import TemporaryDirectory

from actrell import Runtime
from actrell.composition import atoms


SKILL = Path(__file__).resolve().parents[1] / "actrell"
NOTES = "## 使用边界"


def signature(fields):
    def annotation(spec):
        if "anyOf" in spec:
            return " | ".join(map(annotation, spec["anyOf"]))
        if "enum" in spec:
            return "Literal[" + ", ".join(map(repr, spec["enum"])) + "]"
        if "items" in spec:
            return f"list[{annotation(spec['items'])}]"
        if "additionalProperties" in spec:
            return f"dict[str, {annotation(spec['additionalProperties'])}]"
        types = {"integer": "int", "string": "str", "boolean": "bool", "number": "float",
                 "null": "None", "array": "list", "object": "dict"}
        return types.get(spec.get("type"), "Any")

    params = []
    for name, field in fields.items():
        default = "" if field["required"] else f" = {field['default']!r}"
        params.append(f"{name}: {annotation(field)}{default}")
    return "(" + ", ".join(params) + ")"


def atom_api(info):
    yield info["state"]
    yield info["guarantees"]
    yield "## Python 接口"
    for name, method in info["methods"].items():
        yield f"- `{name}{method['signature']}` {method['description']}"
    yield "## 独立分区示例"
    for code in info["examples"]:
        yield f"```python\nfrom actrell.atoms import {info['name']}\n\n{code}\n```"


def dependencies(items):
    return "、".join(f"`{item['name']}` {item['version']}" for item in items) or "无"


def architecture_api(info):
    yield f"启动 `initial_state{signature(info['inputs'])}`"
    yield info["instructions"]
    yield f"原子依赖 {dependencies(info.get('atoms', []))}。完整架构依赖 {dependencies(info.get('parts', {}).values())}。"
    yield info["authoring"]
    for key, field in info["inputs"].items():
        if "description" in field:
            yield f"- 参数 `{key}` {field['description']}"
    if info["actions"]:
        yield "## 可供组合的内部处理函数"
    for name, spec in info["actions"].items():
        mode = "查询" if spec["read_only"] else "写入"
        yield f"- {mode} `{name}{signature(spec['params'])}` {spec['description']}"


def pages():
    index = ["# 随包能力索引",
             "按需求选择接口。每页给出模块路径、版本和使用限制。项目启用范围和启动默认值以目标项目配置为准。",
             "## 原子",
             "在项目架构中导入 Python 模块，每次 new 创建独立 JSON 分区。架构负责调用和公开结果。"
             "入口直接导入的原子模块可自动识别。多文件定义用 `used_atoms = (模块, ...)` 声明依赖，"
             "用 `authoring` 字符串说明扩展入口。"]
    for entry in atoms():
        info = atoms(entry["name"])
        path = SKILL / "atoms" / (info["name"] + ".md")
        yield path, page(info, atom_api(info), path, index)
    index.extend(["## 完整架构", "直接启动，或在项目中按版本引用。"])
    with TemporaryDirectory() as root:
        runtime = Runtime(root)
        for entry in runtime.architectures():
            info = runtime.describe(entry["name"], development=True)
            module = SKILL.joinpath(*info["module"].split(".")[1:])
            path = module / "README.md" if module.is_dir() else module.with_suffix(".md")
            yield path, page(info, architecture_api(info), path, index)
    yield SKILL / "references/capabilities.md", "\n\n".join(index) + "\n"


def page(info, sections, path, index):
    title = f"{info['name']} {info['version']}"
    index.append(f"- [{title}](../{path.relative_to(SKILL).as_posix()}) {info['description']}")
    header = [f"# {title}", info["description"], f"模块 `{info['module']}`"]
    return "\n\n".join([*header, *sections, NOTES]) + "\n"


if __name__ == "__main__":
    for path, generated in pages():
        notes = path.read_text(encoding="utf-8").partition(NOTES)[2] if path.exists() else ""
        path.write_text(generated.rstrip() + (notes or "\n"), encoding="utf-8")

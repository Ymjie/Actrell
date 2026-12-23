"""Two standalone fixture apps. They exchange files using only declared ports."""
import json
from pathlib import Path


def save(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def install(root: Path, app, name, inputs, outputs, source, criterion):
    folder = root / "extensions" / app
    save(folder / "application.json", {"schema_version": 1, "id": app, "version": "1.1", "modules": "modules",
                                       "summary": criterion, "policies": ["保留原始清单"]})
    module = folder / "modules" / "files"
    save(module / "module.json", {"schema_version": 1, "catalogs": ["local.json"],
                                  "materials": {"guide": "guide.md"}, "acceptance": [criterion]})
    item = {"id": name, "version": "1.2", "summary": criterion, "title": name, "questions": [criterion],
            "limits": "使用同一编号体系", "default_timeout_seconds": 10, "input": inputs, "output": outputs,
            "effect": "local-files", "argv": ["{python}", "{root}/tool.py"]}
    save(module / "local.json", {"schema_version": 1, "capabilities": [item, dict(item, id="internal", public=False)]})
    (module / "tool.py").write_text(source, encoding="utf-8")
    (module / "guide.md").write_text("按编号合并。来源由原件和行号组成。保留有分歧的负责人。", encoding="utf-8")


def project(root: Path):
    save(root / ".trellis/config.json", {"schema_version": 1, "apps": "extensions", "architectures": "models",
                                         "default_architecture": "shared-work"})
    (root / "A.csv").write_text("01,甲\n02,乙\n03,丙\n", encoding="utf-8")
    (root / "B.csv").write_text("02,乙\n03,丁\n", encoding="utf-8")
    install(root, "lists", "merge", {"a": "csv/v1", "b": "csv/v1"}, {"table": "sourced/v1"}, MERGE, "各行来源可追溯")
    install(root, "sheets", "render", {"table": "sourced/v1"}, {"book": "xlsx/v1"}, RENDER, "回读工作簿并核对内容")


MERGE = '''
import csv
import json
import os
from pathlib import Path

groups = {}
for origin in ("A", "B"):
    with open(os.environ["TRELLIS_INPUT_" + origin], encoding="utf-8") as stream:
        for line, (asset, owner) in enumerate(csv.reader(stream), 1):
            groups.setdefault(asset, {}).setdefault(owner, []).append(f"{origin}:{line}")
output = Path(os.environ["TRELLIS_OUTPUT_TABLE"])
output.write_text(json.dumps(groups, ensure_ascii=False), encoding="utf-8")
'''


RENDER = '''
import json
import os
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

source = json.loads(Path(os.environ["TRELLIS_INPUT_TABLE"]).read_text(encoding="utf-8"))
rows = [["编号", "负责人", "来源", "状态"]]
for asset, owners in source.items():
    refs = [name + "=" + ",".join(lines) for name, lines in owners.items()]
    rows.append([asset, "/".join(owners), " / ".join(refs), "冲突" if len(owners) > 1 else "一致"])
body = []
for index, row in enumerate(rows, 1):
    cells = [f'<c r="{column}{index}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
             for column, value in zip("ABCD", row)]
    body.append(f'<row r="{index}">' + "".join(cells) + '</row>')
base = "http://schemas.openxmlformats.org/"
rel = base + "officeDocument/2006/relationships"
sheet = base + "spreadsheetml/2006/main"
content = "application/vnd.openxmlformats-officedocument.spreadsheetml."
with ZipFile(os.environ["TRELLIS_OUTPUT_BOOK"], "x") as archive:
    archive.writestr("[Content_Types].xml", f'<Types xmlns="{base}package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/xl/workbook.xml" ContentType="{content}sheet.main+xml"/>'
        f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{content}worksheet+xml"/></Types>')
    for path, kind, target in [("_rels/.rels", "officeDocument", "xl/workbook.xml"),
                               ("xl/_rels/workbook.xml.rels", "worksheet", "worksheets/sheet1.xml")]:
        archive.writestr(path, f'<Relationships xmlns="{base}package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/{kind}" Target="{target}"/></Relationships>')
    archive.writestr("xl/workbook.xml", f'<workbook xmlns="{sheet}" xmlns:r="{rel}"><sheets>'
        '<sheet name="清单" sheetId="1" r:id="rId1"/></sheets></workbook>')
    archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{sheet}"><sheetData>'
        + "".join(body) + '</sheetData></worksheet>')
'''

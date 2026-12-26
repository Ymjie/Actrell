"""Choose the first view of an architecture and its optional capabilities."""

from shlex import quote

from .forms import describe, template
from .schema import object_schema


def extraction(guide, fields):
    describe(guide, "definition", fields)
    describe(guide, "role", fields["roles"]["additionalProperties"]["fields"])
    describe(guide, "work_type", fields["kinds"]["additionalProperties"]["fields"])
    describe(guide, "completion", fields["completion"]["fields"])
    return fields


def architecture(guide, info, ref, *, compiling=False):
    if ref == "original":
        return info
    if ref == "extraction":
        return extraction(guide, info)
    if ref:
        return {**info, "usage": guide.text("capability." + ref)}
    fields = info.pop("extraction")
    name = quote(info["qualified_name"])
    if info["trust_status"] == "required":
        info["authorization"] = guide.text("trust.guide", name=name, version=info["version"])
    if info["diagnostics"]:
        info["recovery"] = guide.text("definition.repair")
    definition = info.pop("definition")
    info["extraction_command"] = guide.text("extraction.inspect", name=name)
    if compiling:
        info.update(contract=extraction(guide, fields), guidance=guide.text("extraction.guide"),
                    compile=guide.text("compile.command", name=name, version=info["version"]),
                    usage=guide.text("compile.guide"))
        return info
    info.pop("candidates")
    if definition is not None:
        info.pop("capabilities")
        info.pop("extraction_command")
        info.update(template=template(definition["inputs"]), input_schema=object_schema(definition["inputs"]),
                    activate=guide.text("extraction.reuse", name=name), usage=guide.text("definition.reuse"))
        return info
    extraction(guide, fields)
    basic = {key: fields[key] for key in ("goal", "basis", "rules", "inputs", "roles", "kinds",
                                          "open", "dynamic_roles", "completion")}
    role = basic["roles"]["additionalProperties"]["fields"]
    basic["roles"]["additionalProperties"]["fields"] = {"duties": role["duties"]}
    kind = basic["kinds"]["additionalProperties"]["fields"]
    for key in ("key", "replace", "bind", "review", "reviewer"):
        del kind[key]
    end = basic["completion"]["fields"]
    basic["completion"]["fields"] = {key: end[key] for key in ("final", "requires")}
    sample = template(basic)
    sample["inputs"] = {}
    info.update(guidance=guide.text("extraction.guide"), extraction=basic, definition_template=sample,
                input_guide=guide.text("extraction.inputs"),
                activate=guide.text("extraction.command", name=name, version=info["version"]))
    return info

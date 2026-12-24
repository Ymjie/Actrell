"""Command hints shared by interactive entry points."""


def render_context(result):
    for fields in result.get("missing", {}).values():
        fields[:] = [{"sources": "source", "refs": "ref"}.get(field, field) for field in fields]
    if result.get("pending"):
        result["retry"] = "context --wait-bound 15"
    publication = result.get("publication")
    if not publication:
        return result
    if len(publication["rows"]) > 1:
        command = ["publish", "--batch", "-", "--request-id", publication["request_id"]]
    else:
        output, = publication["rows"]
        command = ["publish", output["name"], output["path"], "--format", output["format"]]
        for source in output["sources"]:
            command.extend(["--source", source])
    result["publish_commands"] = [command]
    return result

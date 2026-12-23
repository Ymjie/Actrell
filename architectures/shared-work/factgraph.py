#!/usr/bin/env python3
"""Lightweight shared fact graph for collaborating agents.

The graph is an append-only JSONL file. Each line is a full snapshot of one
fact revision; readers fold by id and keep the highest revision. Writes use an
adjacent lock file and fsync so concurrent subagents do not clobber one
another. This intentionally stays inspectable and avoids a mandatory database.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import secrets
import sys
from pathlib import Path
from typing import Any, Iterable


DEFAULT_GRAPH = ".trellis/facts.jsonl"
FACT_FIELDS = (
    "id",
    "type",
    "title",
    "summary",
    "evidence",
    "source_agent",
    "status",
    "tags",
    "data",
    "artifacts",
    "created_at",
    "updated_at",
    "revision",
)


OPEN_QUESTION_STATUSES = {
    "blocked",
    "candidate",
    "deferred",
    "open",
    "partial",
    "unknown",
    "unresolved",
}
OPEN_QUESTION_TYPES = {"discrepancy", "open_question", "unresolved"}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def as_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item is not None and str(item).strip()]
    if str(value).strip():
        return [str(value)]
    return []


def parse_key_value(raw: str) -> tuple[str, Any]:
    if "=" not in raw:
        raise ValueError(f"expected key=value, got: {raw!r}")
    key, value = raw.split("=", 1)
    key = key.strip()
    if not key:
        raise ValueError(f"empty key in: {raw!r}")
    value = value.strip()
    if not value:
        return key, ""
    try:
        return key, json.loads(value)
    except json.JSONDecodeError:
        return key, value


def kv_list(values: Iterable[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for raw in values:
        key, value = parse_key_value(raw)
        result[key] = value
    return result


def slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return cleaned[:28] or "fact"


def new_id(fact_type: str) -> str:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{slug(fact_type)}-{stamp}-{secrets.token_hex(3)}"


class FactStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()
        self.lock_path = self.path.with_name(self.path.name + ".lock")

    def _lock(self, exclusive: bool):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.lock_path.open("a+", encoding="utf-8")
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        return handle

    def _read_unlocked(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        records: list[dict[str, Any]] = []
        with self.path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as exc:
                    print(
                        f"[!] ignoring malformed factgraph line {line_number}: {exc}",
                        file=sys.stderr,
                    )
                    continue
                if isinstance(item, dict) and item.get("id"):
                    records.append(item)
        return records

    def history(self) -> list[dict[str, Any]]:
        with self._lock(exclusive=False) as handle:
            try:
                return self._read_unlocked()
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def latest(self) -> dict[str, dict[str, Any]]:
        folded: dict[str, dict[str, Any]] = {}
        for record in self.history():
            fact_id = str(record["id"])
            current = folded.get(fact_id)
            if current is None or int(record.get("revision", 0)) >= int(current.get("revision", 0)):
                folded[fact_id] = record
        return folded

    def append(self, records: Iterable[dict[str, Any]]) -> None:
        payload = "".join(
            json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            for record in records
        )
        if not payload:
            return
        with self._lock(exclusive=True) as handle:
            try:
                with self.path.open("a", encoding="utf-8") as output:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def add(self, payload: dict[str, Any]) -> dict[str, Any]:
        fact_type = str(payload.get("type") or "evidence").strip()
        title = str(payload.get("title") or "").strip()
        if not title:
            raise ValueError("title is required")
        fact_id = str(payload.get("id") or new_id(fact_type)).strip()
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{2,96}", fact_id):
            raise ValueError("id must contain 2-96 letters, digits, dot, colon, underscore or hyphen")

        with self._lock(exclusive=True) as handle:
            try:
                records = self._read_unlocked()
                latest: dict[str, dict[str, Any]] = {}
                for record in records:
                    current = latest.get(str(record["id"]))
                    if current is None or int(record.get("revision", 0)) >= int(current.get("revision", 0)):
                        latest[str(record["id"])] = record
                if fact_id in latest:
                    raise ValueError(f"fact already exists: {fact_id}; use update")
                now = utc_now()
                fact = normalize_fact(payload, fact_id=fact_id, fact_type=fact_type, title=title)
                fact.update({"created_at": now, "updated_at": now, "revision": 1})
                with self.path.open("a", encoding="utf-8") as output:
                    output.write(json.dumps(fact, ensure_ascii=False, separators=(",", ":")) + "\n")
                    output.flush()
                    os.fsync(output.fileno())
                return fact
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def update(self, fact_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        with self._lock(exclusive=True) as handle:
            try:
                records = self._read_unlocked()
                current: dict[str, Any] | None = None
                for record in records:
                    if str(record.get("id")) != fact_id:
                        continue
                    if current is None or int(record.get("revision", 0)) >= int(current.get("revision", 0)):
                        current = record
                if current is None:
                    raise ValueError(f"fact not found: {fact_id}")
                updated = dict(current)
                for key in ("type", "title", "summary", "source_agent", "status"):
                    if key in changes and changes[key] is not None:
                        updated[key] = changes[key]
                for key in ("tags", "artifacts", "evidence"):
                    if key in changes and changes[key] is not None:
                        updated[key] = changes[key]
                if "data" in changes and changes["data"] is not None:
                    updated["data"] = changes["data"]
                if not str(updated.get("title", "")).strip():
                    raise ValueError("title cannot be empty")
                updated["updated_at"] = utc_now()
                updated["revision"] = int(current.get("revision", 1)) + 1
                with self.path.open("a", encoding="utf-8") as output:
                    output.write(json.dumps(updated, ensure_ascii=False, separators=(",", ":")) + "\n")
                    output.flush()
                    os.fsync(output.fileno())
                return updated
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def list_open_questions(run_dir: Path, graph: str = DEFAULT_GRAPH) -> list[dict[str, Any]]:
    graph_path = run_dir / graph
    if not graph_path.exists():
        return []
    facts = FactStore(graph_path).latest().values()
    selected: list[dict[str, Any]] = []
    for fact in facts:
        status = str(fact.get("status") or "").strip().casefold()
        fact_type = str(fact.get("type") or "").strip().casefold()
        tags = {str(tag).strip().casefold() for tag in fact.get("tags", [])}
        if (
            status in OPEN_QUESTION_STATUSES
            or fact_type in OPEN_QUESTION_TYPES
            or "open_question" in tags
        ):
            selected.append(fact)
    return sorted(
        selected,
        key=lambda item: (
            str(item.get("updated_at") or item.get("created_at") or ""),
            str(item.get("id") or ""),
        ),
        reverse=True,
    )


def normalize_fact(
    payload: dict[str, Any],
    *,
    fact_id: str,
    fact_type: str,
    title: str,
) -> dict[str, Any]:
    data = payload.get("data")
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("data must be an object")
    evidence = payload.get("evidence", [])
    if isinstance(evidence, (str, dict)):
        evidence = [evidence]
    if not isinstance(evidence, list):
        raise ValueError("evidence must be a list, string or object")
    artifacts = as_string_list(payload.get("artifacts"))
    tags = [tag.strip() for tag in as_string_list(payload.get("tags")) if tag.strip()]
    summary = str(payload.get("summary") or "").strip()
    if not summary:
        first_evidence = evidence[0] if evidence else ""
        summary = str(first_evidence)[:200] if first_evidence else title
    fact: dict[str, Any] = {
        "id": fact_id,
        "type": fact_type,
        "title": title,
        "summary": summary,
        "evidence": evidence,
        "source_agent": str(payload.get("source_agent") or "main").strip() or "main",
        "status": str(payload.get("status") or "observed").strip() or "observed",
        "tags": tags,
        "data": data,
        "artifacts": artifacts,
    }
    for key, value in payload.items():
        if key not in FACT_FIELDS and not str(key).startswith("_"):
            fact[key] = value
    return fact


def fact_matches(fact: dict[str, Any], args: argparse.Namespace) -> bool:
    if getattr(args, "type", None) and str(fact.get("type", "")).lower() != args.type.lower():
        return False
    if getattr(args, "status", None) and str(fact.get("status", "")).lower() != args.status.lower():
        return False
    if getattr(args, "source_agent", None) and str(fact.get("source_agent", "")).lower() != args.source_agent.lower():
        return False
    wanted_tags = {tag.lower() for tag in (getattr(args, "tag", None) or [])}
    if wanted_tags and not wanted_tags.issubset({str(tag).lower() for tag in fact.get("tags", [])}):
        return False
    return True


def score_fact(fact: dict[str, Any], query: str) -> float:
    needle = query.strip().lower()
    if not needle:
        return 0.0
    fields = [
        str(fact.get("id", "")),
        str(fact.get("type", "")),
        str(fact.get("title", "")),
        str(fact.get("summary", "")),
        " ".join(str(tag) for tag in fact.get("tags", [])),
        str(fact.get("source_agent", "")),
        str(fact.get("status", "")),
        json.dumps(fact.get("data", {}), ensure_ascii=False),
        json.dumps(fact.get("evidence", []), ensure_ascii=False),
    ]
    haystack = "\n".join(fields).lower()
    if needle in haystack:
        return 10.0 + min(haystack.count(needle), 5)
    terms = [token for token in re.findall(r"[0-9a-zA-Z_\u4e00-\u9fff]+", needle) if token]
    return float(sum(1 for term in terms if term in haystack))


def print_fact_line(fact: dict[str, Any]) -> None:
    tags = ",".join(fact.get("tags", []))
    print(
        f"{fact.get('id')}  {fact.get('type')}  {fact.get('status')}  "
        f"[{tags}]  rev={fact.get('revision')}"
    )
    print(f"  {fact.get('title')}")
    if fact.get("summary"):
        print(f"  {fact.get('summary')}")


def print_fact_detail(fact: dict[str, Any]) -> None:
    print(f"ID: {fact.get('id')}")
    print(f"Type: {fact.get('type')}")
    print(f"Title: {fact.get('title')}")
    print(f"Status: {fact.get('status')}")
    print(f"Source agent: {fact.get('source_agent')}")
    print(f"Revision: {fact.get('revision')}  Updated: {fact.get('updated_at')}")
    print(f"Tags: {', '.join(fact.get('tags', []))}")
    print()
    print(f"Summary: {fact.get('summary', '')}")
    if fact.get("data"):
        print()
        print("Data:")
        print(json.dumps(fact["data"], ensure_ascii=False, indent=2))
    if fact.get("evidence"):
        print()
        print("Evidence:")
        for item in fact["evidence"]:
            print(f"- {json.dumps(item, ensure_ascii=False) if not isinstance(item, str) else item}")
    if fact.get("artifacts"):
        print()
        print("Artifacts:")
        for item in fact["artifacts"]:
            print(f"- {item}")


def read_payload_file(path: str) -> list[dict[str, Any]]:
    raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    payload = json.loads(raw)
    if isinstance(payload, dict):
        return [payload]
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return payload
    raise ValueError("JSON input must be an object or an array of objects")


def payload_from_args(args: argparse.Namespace) -> dict[str, Any]:
    title = args.title or " ".join(args.title_words).strip()
    return {
        "id": args.id or "",
        "type": args.type or "evidence",
        "title": title,
        "summary": args.summary or "",
        "evidence": args.evidence,
        "source_agent": args.source_agent or "main",
        "status": args.status or "observed",
        "tags": args.tag,
        "data": kv_list(args.data),
        "artifacts": args.artifact,
    }


def command_add(args: argparse.Namespace) -> int:
    store = FactStore(args.file)
    payloads = read_payload_file(args.from_json) if args.from_json else [payload_from_args(args)]
    if getattr(args, "actor", None):
        for payload in payloads:
            payload["source_agent"] = args.actor
    added = [store.add(payload) for payload in payloads]
    if args.json:
        print(json.dumps(added if len(added) > 1 else added[0], ensure_ascii=False, indent=2))
    else:
        for fact in added:
            print(f"[+] added {fact['id']} ({fact['type']}, rev={fact['revision']})")
    return 0


def command_list(args: argparse.Namespace) -> int:
    facts = [fact for fact in FactStore(args.file).latest().values() if fact_matches(fact, args)]
    facts.sort(key=lambda item: (str(item.get("updated_at", "")), str(item.get("id", ""))), reverse=True)
    if args.limit is not None:
        facts = facts[: max(0, args.limit)]
    if args.json:
        print(json.dumps(facts, ensure_ascii=False, indent=2))
    else:
        if not facts:
            print("[!] no facts")
        for fact in facts:
            print_fact_line(fact)
    return 0


def command_search(args: argparse.Namespace) -> int:
    query = " ".join(args.query).strip()
    facts = FactStore(args.file).latest().values()
    scored: list[tuple[float, dict[str, Any]]] = []
    for fact in facts:
        if not fact_matches(fact, args):
            continue
        score = score_fact(fact, query)
        if score > 0:
            scored.append((score, fact))
    scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("updated_at", ""))), reverse=False)
    facts = [fact for _, fact in scored]
    if args.limit is not None:
        facts = facts[: max(0, args.limit)]
    if args.json:
        print(json.dumps(facts, ensure_ascii=False, indent=2))
    else:
        if not facts:
            print("[!] no matching facts")
        for fact in facts:
            print_fact_line(fact)
    return 0 if facts else 1


def command_show(args: argparse.Namespace) -> int:
    history = [fact for fact in FactStore(args.file).history() if str(fact.get("id")) == args.id]
    if not history:
        print(f"[!] fact not found: {args.id}", file=sys.stderr)
        return 1
    history.sort(key=lambda item: int(item.get("revision", 0)))
    if args.history:
        if args.json:
            print(json.dumps(history, ensure_ascii=False, indent=2))
        else:
            for fact in history:
                print_fact_detail(fact)
                print("\n---")
        return 0
    fact = history[-1]
    if args.json:
        print(json.dumps(fact, ensure_ascii=False, indent=2))
    else:
        print_fact_detail(fact)
    return 0


def command_update(args: argparse.Namespace) -> int:
    store = FactStore(args.file)
    current = store.latest().get(args.id)
    if current is None:
        print(f"[!] fact not found: {args.id}", file=sys.stderr)
        return 1
    changes: dict[str, Any] = {}
    if args.type is not None:
        changes["type"] = args.type
    if args.title:
        changes["title"] = " ".join(args.title).strip()
    if args.summary is not None:
        changes["summary"] = args.summary
    if args.source_agent is not None:
        changes["source_agent"] = args.source_agent
    if args.status is not None:
        changes["status"] = args.status

    if args.add_evidence or args.replace_evidence:
        evidence = list(args.add_evidence)
        if not args.replace_evidence:
            evidence = list(current.get("evidence", [])) + evidence
        changes["evidence"] = evidence
    if args.add_tag or args.remove_tag:
        tags = list(current.get("tags", []))
        for tag in args.add_tag:
            if tag not in tags:
                tags.append(tag)
        remove = set(args.remove_tag)
        tags = [tag for tag in tags if tag not in remove]
        changes["tags"] = tags
    if args.add_artifact or args.replace_artifacts:
        artifacts = list(args.add_artifact)
        if not args.replace_artifacts:
            artifacts = list(current.get("artifacts", [])) + artifacts
        changes["artifacts"] = artifacts
    if args.set_data or args.remove_data or args.replace_data:
        data = dict(args.replace_data if args.replace_data is not None else current.get("data", {}))
        for raw in args.set_data:
            key, value = parse_key_value(raw)
            data[key] = value
        for key in args.remove_data:
            data.pop(key, None)
        changes["data"] = data
    if not changes:
        raise ValueError("no update fields supplied")

    updated = store.update(args.id, changes)
    if args.json:
        print(json.dumps(updated, ensure_ascii=False, indent=2))
    else:
        print(f"[+] updated {updated['id']} -> rev={updated['revision']}")
    return 0


def add_filter_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--type", help="fact type")
    parser.add_argument("--status", help="fact status")
    parser.add_argument("--tag", action="append", default=[], help="required tag (repeatable)")
    parser.add_argument("--source-agent", help="source agent")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--json", action="store_true", help="JSON output")


def build_parser(default_graph: str = DEFAULT_GRAPH) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Append-only JSONL shared fact graph")
    parser.add_argument(
        "--file",
        default=default_graph,
        help=f"fact graph path (default: {default_graph})",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    add = subparsers.add_parser("add", help="add one or more facts")
    add.add_argument("title_words", nargs="*", help="short fact title")
    add.add_argument("--title", help="short fact title (alternative to positional title)")
    add.add_argument("--id", default="")
    add.add_argument("--type", default="evidence")
    add.add_argument("--summary", default="")
    add.add_argument("--evidence", action="append", default=[], help="evidence string (repeatable)")
    add.add_argument("--source-agent", default="main")
    add.add_argument("--status", default="observed")
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--data", action="append", default=[], help="key=value; value may be JSON")
    add.add_argument("--artifact", action="append", default=[])
    add.add_argument("--from-json", help="read one object or an array from a file, or '-' for stdin")
    add.add_argument("--json", action="store_true", help="JSON output")
    add.set_defaults(func=command_add)

    listing = subparsers.add_parser("list", help="list latest facts")
    add_filter_options(listing)
    listing.set_defaults(func=command_list)

    search = subparsers.add_parser("search", help="search latest facts")
    search.add_argument("query", nargs="+")
    add_filter_options(search)
    search.set_defaults(func=command_search)

    show = subparsers.add_parser("show", help="show one fact")
    show.add_argument("id")
    show.add_argument("--history", action="store_true", help="show every revision")
    show.add_argument("--json", action="store_true")
    show.set_defaults(func=command_show)

    update = subparsers.add_parser("update", help="append a new revision of a fact")
    update.add_argument("id")
    update.add_argument("--type")
    update.add_argument("--title", nargs="*")
    update.add_argument("--summary")
    update.add_argument("--source-agent")
    update.add_argument("--status")
    update.add_argument("--add-evidence", action="append", default=[])
    update.add_argument("--replace-evidence", action="store_true")
    update.add_argument("--add-tag", action="append", default=[])
    update.add_argument("--remove-tag", action="append", default=[])
    update.add_argument("--add-artifact", action="append", default=[])
    update.add_argument("--replace-artifacts", action="store_true")
    update.add_argument("--set-data", action="append", default=[])
    update.add_argument("--remove-data", action="append", default=[])
    update.add_argument(
        "--replace-data",
        help="replace data with a JSON object or key=value pairs separated by commas",
    )
    update.add_argument("--json", action="store_true")
    update.set_defaults(func=command_update)
    return parser


def main(argv: list[str] | None = None, *, default_graph: str = DEFAULT_GRAPH, actor: str | None = None) -> int:
    parser = build_parser(default_graph)
    args = parser.parse_args(argv)
    if actor and args.func in (command_add, command_update):
        args.actor = actor
        args.source_agent = actor
    if hasattr(args, "replace_data") and args.replace_data:
        raw = args.replace_data.strip()
        if raw.startswith("{"):
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("--replace-data JSON must be an object")
            args.replace_data = parsed
        else:
            args.replace_data = kv_list(part for part in raw.split(",") if part.strip())
    try:
        return int(args.func(args))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[!] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

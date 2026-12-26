"""Build host-facing forms and bounded decision views from the runtime schemas."""

from collections import Counter
from itertools import islice

from . import changes, obligations, organization
from .contracts import template
from .definition import EXTRACTION, GUIDANCE, ensure
from .ledger import ACTIVE, ticket
from .storage import PARTITIONS
from .values import plain
from .work import CANCEL, PROPOSAL

PAGE = 20
INTENTS = {
    "work": "按目标创建工作，submission 填新增字段规格",
    "role": "增设或修订角色，更新时带 version",
    "work_type": "登记或调整可复用的工作标准",
    "business": "写入正式业务分区，value 为完整新值",
    "decision": "记录或修订决定及其依据",
    "resource": "调整全局或指定工作类型的并行上限",
    "obligation": "登记必做事项、改派、判断或有据撤销",
    "cancel": "处置未领取工作，已领取用 submit --control cancel",
    "delivery": "选择当前已采纳成果并提供收尾依据",
}
CAPABILITIES = {
    "review": "kinds.<类型>.review=true 强制独立复核；条件复核只填 reviewer 角色，提议具体工作时设 review=true。",
    "identity": "kinds.<类型>.key 指向必填字符串提交字段或 $participant；允许新成果替换旧版时加 replace=true。",
    "coverage": '逐项覆盖使用 completion.covers 数组，每项 {"kind":"前置类型","field":"提交字段","input":"数组输入名"}。',
    "references": "固定交付要求引用时，用 completion.references 列出引用数组字段名，内核自动生成 reference 数组。",
    "capacity": "parallel 为并发数或输入名，limits 按工作类型限制，ceiling 为硬上限。允许调整时设 permissions.resource=true。",
    "roles": "roles.<名称> 的 participants 为姓名数组或输入数组名，一人也用数组。kinds 限制执行类型，materials 限制成果类型。",
    "organization": "dynamic_roles=true 允许增设角色，预置角色用 mutable 列出可改属性；revoke_claims=true 修订时撤销旧领取。",
    "authority": "permissions 按 business、decision、work_type、role、resource、obligation、withdraw、delivery 设置布尔值或操作者姓名数组。approvals 按变更名指定审核角色。",
    "obligation": "开放实例可登记、改派、判断、撤销必做事项。permissions.withdraw=false 禁止撤销。",
    "dependencies": "工作提议用 depends_on 引用 W、R 或 obligation/名称，依赖满足后可领取。",
}


def discovery(original, digest, saved, revision, hooks):
    basic = plain({k: EXTRACTION[k] for k in ("goal", "basis", "rules", "inputs", "roles", "kinds",
                                              "open", "dynamic_roles", "completion")})
    basic["roles"]["additionalProperties"]["fields"] = {"duties": {"type": "string", "required": True}}
    kind = basic["kinds"]["additionalProperties"]["fields"]
    for key in ("key", "replace", "bind", "review", "reviewer"):
        del kind[key]
    end = basic["completion"]["fields"]
    basic["completion"]["fields"] = {k: end[k] for k in ("final", "requires")}
    response = {"version": digest, "original": original, "constraints": list(hooks.callbacks),
                "definition": saved, "definition_revision": revision, "extraction": None,
                "capabilities": CAPABILITIES, "extraction_command": "architectures NAME --ref extraction"}
    if saved is None:
        response.update(guidance=GUIDANCE, extraction=basic, definition_template=template(basic),
                        input_guide="位置参数只填写定义中 inputs 声明的键和值。未声明输入时传 {}。--definition 单独传完整定义。",
                        activate="activate NAME '输入JSON' --version " + digest + " --definition '定义JSON'")
    else:
        response.update(template=template(saved["inputs"]), activate="activate NAME '输入JSON'")
    return plain(response)


def enabled(flow):
    present = set()
    if flow.roles:
        present.add("roles")
    if flow.definition["dynamic_roles"]:
        present.add("organization")
    if flow.doc["parallel"] or flow.doc["resources"]:
        present.add("capacity")
    if flow.end.get("covers"):
        present.add("coverage")
    if flow.end.get("references"):
        present.add("references")
    if flow.definition.get("permissions") or flow.definition.get("approvals"):
        present.add("authority")
    if flow.doc["obligations"]:
        present.add("obligation")
    for spec in (*flow.definition["kinds"].values(), *flow.doc["work_types"].values()):
        if spec.get("review") or spec.get("reviewer"):
            present.add("review")
        if spec.get("key"):
            present.add("identity")
    for work in flow.works.values():
        if work.get("review") or work["kind"] == "review":
            present.add("review")
        if work.get("depends_on"):
            present.add("dependencies")
    return sorted(present)


def available_kinds(flow):
    names = dict.fromkeys([*flow.definition["kinds"], *flow.doc["work_types"]])
    return [name for name in names if not flow.kind_blocker(name)]


def intents(flow):
    if flow.doc["sealed"]:
        return []
    available = [key for key in changes.SCHEMAS if changes.permission(flow.definition, key)]
    if not flow.exclusive() and (flow.definition["open"] or available_kinds(flow)):
        available.insert(0, "work")
    if any(w["status"] in ("queued", "ready") for w in flow.works.values()):
        available.append("cancel")
    return available


def proposal_form(flow, intent):
    ensure(intent in intents(flow), "ref", "unavailable, inspect context.operations")
    if intent == "work":
        fields = PROPOSAL
    elif intent == "cancel":
        fields = CANCEL
    else:
        fields = changes.schema(intent)
    sample = template(fields)
    if intent == "role":
        sample["duties"] = "<职责>"
    if intent == "delivery" and flow.doc["delivery"]:
        sample["version"] = flow.doc["delivery"]["version"]
    form = {"operation": "propose", "intent": intent, "description": INTENTS[intent],
            "template": sample if intent == "work" else {intent: sample}, "fields": fields}
    if intent == "work":
        roles = [name for name, row in flow.roles.items() if row.get("status", "active") == "active"]
        kinds = available_kinds(flow)[:PAGE]
        bindings = {}
        for name in kinds:
            spec = flow.spec(name)
            automatic = {key: spec[key] for key in ("role", "reviewer", "bind") if spec.get(key)}
            if automatic:
                bindings[name] = automatic
        form.update(usage="直接传 template 的字段，kind、objective 位于顶层。无需 work 包裹。",
                    available_roles=roles[:PAGE], dynamic_kind_allowed=flow.definition["open"],
                    available_kinds=kinds, automatic=bindings,
                    fields_guide=EXTRACTION["inputs"]["description"])
    if intent == "obligation":
        form["usage"] = ("创建填 name、reason。后续带 version，assign 填 works，satisfy 填 results 和 reason，"
                         "仅按该事项的 submission 填 judgment，withdraw 填 basis。")
        form["satisfy_templates"] = {}
        pending = (item for item in flow.doc["obligations"].values() if item["status"] not in ("withdrawn", "satisfied"))
        for item in islice(pending, PAGE):
            data = {"name": item["name"], "action": "satisfy", "version": item["version"],
                    "reason": "<判断依据>", "results": ["<当前成果编号>"]}
            if item["submission"]:
                data["judgment"] = template(item["submission"])
            form["satisfy_templates"][item["name"]] = {"obligation": data}
    if intent in changes.SCHEMAS:
        form["usage"] = (f"仅有一个顶层键 {intent}。fields 中所有字段，包括 by、reason、version 和 basis，"
                         f"都放入 {intent} 内。" + form.get("usage", ""))
        if intent != "delivery":
            sample["reason"] = "<变更理由>"
        form.update(authorized=changes.permission(flow.definition, intent),
                    approval=flow.definition.get("approvals", {}).get(intent))
    if intent == "resource":
        form.update(ceiling=flow.definition.get("ceiling"), current=flow.doc["parallel"])
    if intent in changes.PARTITIONS:
        rows = flow.doc[changes.PARTITIONS[intent]]
        form["versions"] = {name: row["version"] for name, row in islice(rows.items(), PAGE)}
    form["current_results"] = list(islice((ref for ref in reversed(flow.results) if flow.current(ref, {})), PAGE))
    return form


def compact(value, depth=0):
    if isinstance(value, str) and len(value) > 240:
        return value[:240] + "…"
    if isinstance(value, (list, dict)):
        if depth == 3:
            return {"count": len(value)}
        limit = PAGE if depth == 0 else 5
        if isinstance(value, dict):
            return {k: compact(v, depth + 1) for k, v in islice(value.items(), limit)}
        return [compact(v, depth + 1) for v in value[:limit]]
    return value


def summary(flow, gaps=None):
    doc = flow.doc
    definition = flow.definition
    sealed = doc["sealed"] is not None
    progress = Counter({key: 0 for key in sorted(ACTIVE | {"done"})})
    progress.update(w["status"] for w in flow.works.values())
    active = [w for w in flow.works.values() if w["status"] in ACTIVE]
    actions = ["context", "memory"]
    proposals = intents(flow)
    if not sealed:
        actions.append("advance")
        if proposals:
            actions.append("propose")
        if flow.slots() and any(w["status"] == "ready" and organization.available(flow, w) for w in active):
            actions.append("claim")
        if progress["running"] or progress["blocked"]:
            actions.append("submit")
    if gaps is None:
        gaps = [] if sealed else flow.gaps()
    recent = []
    for result in list(flow.results.values())[-8:]:
        work = flow.works[result["work_id"]]
        fields = {key: result[key] for key in ("result_id", "kind", "work_id", "author", "version")}
        recent.append({**fields, "objective": compact(work["objective"]), "summary": compact(result["values"], 2),
                       "current": flow.current(result["result_id"], {})})
    candidate = doc["delivery"] or {}
    pending = {k: obligations.status(flow, v) for k, v in doc["obligations"].items()
               if v["status"] not in ("withdrawn", "satisfied")}
    history = [{k: compact(entry[k]) for k in ("ref", "intent", "name", "reason", "by")}
               for entry in list(doc["history"].values())[-5:]]
    shown = [{k: compact(w[k]) for k in ("work_id", "kind", "role", "objective", "status", "participant", "reason", "target")
              if k in w} for w in active[:PAGE]]
    blockers = {w["work_id"]: w.get("reason") or obligations.unmet(flow, w) or "角色、类型或名额受限"
                for w in active if w["status"] == "blocked" or obligations.unmet(flow, w)
                or w["status"] == "ready" and not organization.available(flow, w)}
    operations = {"contracts/propose/" + key: INTENTS[key] for key in proposals}
    for command in ("claim", "submit"):
        if command in actions:
            operations["contracts/" + command] = "领取" if command == "claim" else "提交及工作控制"
    return {"goal": definition["goal"], "inputs": compact(doc["inputs"]), "rules": compact(definition["rules"]),
            "roles": compact(flow.roles), "dynamic_roles": definition["dynamic_roles"], "open": definition["open"],
            "kinds": list(dict.fromkeys([*definition["kinds"], *doc["work_types"]]))[:PAGE],
            "completion": compact(flow.end), "parallel": doc["parallel"], "resources": compact(doc["resources"]),
            "free": flow.slots() if doc["parallel"] else None, "progress": progress, "active": shown,
            "recent": recent, "changes": doc["events"][-6:], "gaps": gaps, "actions": actions,
            "permissions": definition.get("permissions", {}), "capabilities": enabled(flow),
            "business": compact(doc["business"]), "obligations": pending, "blockers": blockers,
            "formal_decisions": compact(doc["decisions"]), "history": history,
            "operations": operations,
            "decisions": [w["work_id"] for w in active if w["kind"] == "review"],
            "definition_revision": doc.get("definition_revision", 1),
            "delivery": doc["delivery"], "rationale": candidate.get("rationale"),
            "deliverables": candidate.get("results", []) if candidate.get("valid") else [],
            "sealed": sealed, "final": flow.state["final"],
            "refs": ["original", "definition", "inputs", "state", "roles", "works", "results", "delivery", *PARTITIONS],
            "page_size": PAGE, "counts": {key: len(doc[key]) for key in (*PARTITIONS, "works", "roles", "results")}}


def detail_row(flow, partition, row):
    if partition == "works":
        return ticket(row)
    if partition == "obligations":
        return {**row, "status": obligations.status(flow, row)}
    return row


def details(flow, ref, offset, limit):
    doc = flow.doc
    ensure(isinstance(ref, str) and ref, "ref", "expected reference")
    if ref.startswith("contracts/propose/"):
        return {"detail": proposal_form(flow, ref.split("/", 2)[2])}
    if ref == "contracts/claim":
        return {"detail": {"command": "claim ID --by 姓名 [--work W编号] [--limit 数量]",
                           "ready": [w["work_id"] for w in flow.works.values() if w["status"] == "ready"
                                     and flow.slots() and organization.available(flow, w)][:PAGE]}}
    if ref == "contracts/submit":
        return {"detail": {"command": "submit ID CLAIM 字段值JSON，按领取或 W 详情的 template",
                           "controls": "--control block --reason 原因 | resume | release | cancel"}}
    if ref == "original":
        return {"detail": doc["bundle"]["original"]}
    if ref in ("definition", "state", "inputs", "delivery"):
        return {"detail": doc[ref]}
    if ref in (*PARTITIONS, "works", "results", "roles"):
        ensure(type(offset) is int and 0 <= offset <= len(doc[ref]), "offset", "invalid page offset")
        ensure(type(limit) is int and 1 <= limit <= 200, "limit", "expected 1..200")
        rows = {key: detail_row(flow, ref, row)
                for key, row in islice(doc[ref].items(), offset, offset + limit)}
        return {"detail": rows, "total": len(doc[ref]),
                "next_offset": offset + limit if offset + limit < len(doc[ref]) else None}
    if ref in doc["works"]:
        return {"detail": ticket(doc["works"][ref])}
    for key in ("results", "history"):
        if ref in doc[key]:
            return {"detail": doc[key][ref]}
    category, _, name = ref.partition("/")
    category = changes.PARTITIONS.get(category, category)
    ensure(category in (*PARTITIONS, "roles") and name in doc[category], "ref", "unknown reference")
    return {"detail": detail_row(flow, category, doc[category][name])}

"""Host views."""

from itertools import islice

from . import changes, obligations, organization
from .contracts import template
from .definition import EXTRACTION, GUIDANCE, ensure
from .facts import COLLECTIONS, PAGE, facts, operation
from .ledger import ticket
from .values import plain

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


def proposal_form(flow, intent):
    form = operation(flow, intent)
    sample = template(form["fields"])
    if intent == "role":
        sample["duties"] = "<职责>"
    if "version" in form:
        sample["version"] = form["version"]
    form.update(description=INTENTS[intent], template={intent: sample} if form["wrapper"] else sample)
    if intent == "work":
        form.update(usage="直接传 template 的字段，kind、objective 位于顶层。无需 work 包裹。",
                    fields_guide=EXTRACTION["inputs"]["description"])
    if intent == "obligation":
        form["usage"] = ("创建填 name、reason。后续带 version，assign 填 works，satisfy 填 results 和 reason，"
                         "仅按该事项的 submission 填 judgment，withdraw 填 basis。")
        form["satisfy_templates"] = {}
        for item in form.pop("pending"):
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


GAPS = {
    "gap.result": "缺少成果 {kind}", "gap.coverage": "尚未覆盖 {value}", "gap.active": "尚有工作未结束",
    "gap.business": "缺少 {ref}", "gap.final": "缺少最终交付 {kind}", "gap.delivery": "请选择成果并提出 delivery",
    "gap.stale": "交付成果已失效", "gap.obligation": "{ref} · {status}", "gap.business_rule": "{message}",
    "gap.type": "类型 {kind} 当前不可用", "gap.role": "角色 {role} 当前不可用", "gap.exclusive": "独占工作执行中",
}


def summary(flow, gaps=None):
    data = facts(flow, gaps)
    data["gaps"] = [GAPS[g["code"]].format(ref=g.get("ref"), **g["parameters"]) for g in data["gaps"]]
    for key in ("inputs", "rules", "roles", "completion", "resources", "business", "formal_decisions"):
        data[key] = compact(data[key])
    proposals = data.pop("intents")
    actions = data["actions"]
    operations = {"contracts/propose/" + key: INTENTS[key] for key in proposals}
    for command in ("claim", "submit"):
        if command in actions:
            operations["contracts/" + command] = "领取" if command == "claim" else "提交及工作控制"
    return {**data, "operations": operations}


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
    if ref in COLLECTIONS:
        ensure(type(offset) is int and 0 <= offset <= len(doc[ref]), "offset", "invalid page offset")
        ensure(type(limit) is int and 1 <= limit <= 200, "limit", "expected 1..200")
        rows = {key: detail_row(flow, ref, row)
                for key, row in islice(doc[ref].items(), offset, offset + limit)}
        return {"detail": rows, "total": len(doc[ref]),
                "next_offset": offset + limit if offset + limit < len(doc[ref]) else None}
    for key in ("works", "results", "history"):
        if ref in doc[key]:
            return {"detail": detail_row(flow, key, doc[key][ref])}
    category, _, name = ref.partition("/")
    category = changes.PARTITIONS.get(category, category)
    ensure(category in COLLECTIONS and name in doc[category], "ref", "引用不存在，请用分区名/记录名或 W、R、H 编号")
    return {"detail": detail_row(flow, category, doc[category][name])}

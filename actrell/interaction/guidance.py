"""Host-facing instructions shared by all transports."""

from pathlib import Path

DESIGN_SKILL = "skills/actrell-design/SKILL.md"
AUTHORING_HINT = "设计架构用 read 的 ref=authoring 查能力和最小写法。"
PUBLIC_GUIDES = {
    "authoring": DESIGN_SKILL,
    "guidance": "references/guidance.md",
    "skill": "SKILL.md",
    "protocol": "skills/actrell-protocol/SKILL.md",
    "participation": "references/participation.md",
    "contracts": "references/contracts.md",
    "multi-agent": "skills/actrell-multi-agent/SKILL.md",
    "develop": "skills/actrell-develop/SKILL.md",
    "extensions": "references/authoring.md",
    "compile": "skills/actrell-compile/SKILL.md",
    "compilation": "references/compilation.md",
    "commands": "skills/actrell-cli/commands.md",
    "cli": "skills/actrell-cli/SKILL.md",
    "mcp": "skills/actrell-mcp/SKILL.md",
    "project": "references/cli.md",
    "tools": "references/tools.md",
    "recovery": "references/recovery.md",
}

GUIDE = {
    "start": "按已有架构 name 和本次 inputs 创建实例。省略 inputs 查表单，check=true 预演。",
    "read": "ref=architectures 查架构，ref=authoring 查设计入口，ref=protocol 查请求格式，help/规则号 查帮助。name 加 ref=architecture 取摘要。仅 name 查实例清单，instance_id 接续，ref 查局部。",
    "act": "必填 view_id 和 action。照抄最新菜单的完整操作名，按 fields 填 values，空表单可省。待补件时留在办，finish 永久封存。",
}

HINTS = {
    "field.required": "按 need 补齐必填项，沿用已校验的值。",
    "field.type": "按 field 定位，使用 expected 要求的 JSON 类型。",
    "field.enum": "从 expected 中原样选择一个合法值。",
    "field.bound": "核对 bound 与 expected，修正越界值。",
    "field.unknown": "只提交 allowed 中的键，核对字段层级。",
    "design.purpose": "流程操作只填 to 和可选 fields。把 purpose 放在 intelligence.操作名 下。",
    "design.checklist": "将原文依据和待核事项放入独立审核底稿，编译时用 --checklist 传入。",
    "design.criteria": "必要判断条件写入 criteria，示例和修复建议写入独立指引。",
    "design.literal_question": "声明中的 ? 属于字段名，表单显示为 ??。若想设为选填，去掉末尾 ? 并在规格中写 required=false。",
    "definition.review_invalid": "核对 reviews 中对应定义号的审核历史、架构版本与试跑依据。",
    "flow.no_finish_path": "这些状态无法到达封存阶段，请核对是否需要持续运行或增加返回路径。",
    "finish.source_gap": "此路径可能缺少交付原值，请核对分支和选填字段。",
    "participation.source_gap": "此路径可先到达受限操作，缺少前置署名时将被阻止。",
    "participation.cycle": "署名互为前提，无法产生第一条提交。",
    "claim.waiting": "所列任务由其他参与者持有或预留，等待完成或交接。",
    "claim.required": "从当前菜单领取相应任务。",
    "claim.stale": "核对最新持有人和业务对象，再选择可用操作。",
    "finish.incomplete": "核对 gaps 中的缺口，补齐依据后用含 finish 的视图封存。",
    "request.conflict": "按原视图和原参数取回结果，新提交先 read。",
    "view.expired": "核对 latest 或按实例号 read，重新判断后用新视图提交。",
    "view.invalid": "从当前项目回执复制完整 view_id。",
    "cli.json": "按 line、column 修正 JSON。已有文件用 - < 文件路径 读入。",
    "mcp.sdk_unavailable": "在独立环境安装 requirement 并重连。也可用相同项目和 ACTRELL_HOME 执行 RUN read --json '{}' 接续。",
    "identity.required": "请核对接入配置，受信身份由签发方提供。",
    "identity.view": "请用本人接入配置按实例号重新 read。",
    "identity.same_subject": "需要与来源提交者不同的受信主体。",
    "identity.source_missing": "先核实前置操作是否已有已核验的提交。",
    "cli.arguments": "start、read、act 使用 --json。管理命令直接传参数，如 RUN config。最终封存用 act 提交 finish。",
    "architecture.missing": "用 RUN architectures 查 qualified_name，原样填写库名/目录名。",
    "architecture.ambiguous": "请从 choices 核对点名的架构，用库名/名称指定。",
    "project.missing": AUTHORING_HINT,
    "activation.definition": AUTHORING_HINT + "项目架构在文件顶层填写 goal，用 read 的 name 和 ref=architecture 核对。外部包用 RUN compile NAME 查契约，登记时同时传 --version VERSION 和 --definition JSON。",
    "architecture.trust_required": "由宿主核对外部代码和版本，按作者指南授权。",
    "definition.basis": "--checklist 的 basis 须逐字摘自独立原文。",
    "definition.gaps": "落实未决要求，再用 --checklist 更新审核底稿。",
    "definition.review_required": "按 skills/actrell-compile/SKILL.md 反推、核对和选版，再启动。",
    "retry.unavailable": "用 read 取得当前状态。",
    "request.pending": "按 read 给出的 retry 操作恢复原请求。",
    "revision.conflict": "读取最新版本，核对变化后重新填写。",
    "intelligence.stale": "用 read 取得当前视图，重新判断，携带 view_id 提交。",
    "reference.stale": "核对 current 并重新读取相关材料，按最新内容判断。",
    "reference.ambiguous": "只从 candidates 核对同名对象，选择符合原意的一项，使用其 ref。",
    "reference.unknown": "请核对业务名称或当前引用。仅查操作字段时给 actions 的键加 action/ 前缀。",
    "action.unavailable": "按最新视图的 actions 选择操作。",
}

REPLAY = "历史回执，用 read 取得最新状态。"
PREVIEW = "预演通过，去掉 check 后正式启动。"
AUTHORIZE = "用户核对代码和版本后用 trust NAME --version VERSION 授权。"
VERBATIM = AUTHORING_HINT + "按 skills/actrell-compile/SKILL.md 编译、核对并选版，纯文字可直接做轻量核对。"


def core_help(rule):
    hint = HINTS.get(rule, "核对 message 和字段路径，按当前契约修正。")
    if rule.startswith("field."):
        detail = "核对当前表单的嵌套层级，去掉选填标记 ?。need 中的数字键是数组下标，保留其余已验证的元素。"
        ref = "contracts"
    elif rule.startswith(("design.", "definition.", "flow.", "activation.")):
        detail = "核对声明路径和当前版本，先按名检查或使用 compile --check，再登记候选。"
        ref = "authoring"
    elif rule.startswith(("cli.", "mcp.")):
        detail = GUIDE["read"]
        ref = rule.split(".")[0]
    else:
        detail = "核对当前实例、参与者和最近提交结果。提交结果未知时，用原视图和原参数重放 act。"
        ref = "recovery"
    return {"owner": "core", "rule_id": rule, "hint": hint, "detail": detail,
            "manual_ref": ref, "source": PUBLIC_GUIDES[ref]}


def participation_hint(result):
    denied = result.get("blocked", {}).values()
    reason = next((code for code in ("identity.required", "identity.same_subject", "identity.source_missing")
                   if code in denied), None)
    if not reason and result.get("waiting") and not result["actions"]:
        reason = "claim.waiting"
    if reason:
        result.update(hint=HINTS[reason], help_ref="help/" + reason)


def diagnostic(row):
    rule = row["code"]
    return {**row, "owner": "core", "rule_id": rule, "hint": HINTS[rule], "help_ref": "help/" + rule}


def rejection(info):
    code = info.get("code", "invalid")
    rule = info.get("rule_id", code)
    field = info.get("field") or ""
    if code == "field.unknown" and field.startswith("flow.states.") and field.endswith(".purpose"):
        rule = "design.purpose"
    if code == "field.unknown" and field.startswith("intelligence.") and field.endswith(".guidance"):
        rule = "design.criteria"
    result = {"owner": info.get("owner", "core"), "rule_id": rule,
              "hint": core_help(rule if rule in HINTS else code)["hint"], "help_ref": "help/" + rule}
    return result


def public_guide(ref, directory):
    source = PUBLIC_GUIDES[ref]
    path = Path(__file__).resolve().parents[1] / source
    result = {"ref": ref, "source": source, "detail": path.read_text(encoding="utf-8")}
    if ref == "authoring":
        result.update(directory=str(directory), refs=PUBLIC_GUIDES.copy())
    return result


def generation(listing):
    items = listing["architectures"]
    guide = {
        "project": [{"name": item["qualified_name"], "goal": item["goal"][:100], "version": item["version"],
                     "required_inputs": item["required_inputs"][:6], "operations": item["operations"][:8]}
                    for item in items[:8]],
        "directory": listing["directory"],
        "hint": AUTHORING_HINT + "项目文件在该目录写 <名称>.json。用已有 name 和 inputs 启动，read 的 ref=architectures 查全部。",
    }
    if len(items) > len(guide["project"]):
        guide["total"] = len(items)
    if listing["diagnostics"]:
        guide["diagnostics"] = listing["diagnostics"][:3]
    return guide

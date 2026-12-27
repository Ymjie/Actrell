"""Host-facing instructions shared by all transports."""

from pathlib import Path

DESIGN_SKILL = "skills/actrell-design/SKILL.md"
AUTHORING_HINT = f"生成或修订架构前通读 {DESIGN_SKILL}（也可用 read 的 ref=authoring），逐项对照声明和 Python 扩展能力。"
PUBLIC_GUIDES = {
    "authoring": DESIGN_SKILL,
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
    "read": "ref=architectures 查架构，生成前用 ref=authoring 取完整设计说明和手册索引，ref=protocol 查请求格式。name 加 ref=architecture 取摘要。仅 name 查实例清单，instance_id 接续，ref 查局部。",
    "act": "传 instance_id、action、values。action 取 actions 的完整键，按 fields 填 values，选填键去掉末尾 ?。署名带 credential，领取操作按 fields 填 task_id。写入前生成唯一 request_id 以便重放。判断和 finish 必须在顶层携带本人所见的 view_id。待补件时保留在办实例，finish 永久封存。",
}

HINTS = {
    "identity.required": "local 可用 @join 申请，verified 由受信签发方提供。带本人 credential 重新 read。",
    "identity.view": "用本人 credential 重新 read，按新的 view_id 办理。",
    "identity.same_subject": "需要与来源提交者不同的受信主体。",
    "identity.source_missing": "先核实前置操作是否已有已核验的提交。",
    "cli.arguments": "start、read、act 使用 --json。管理命令直接传参数，如 RUN config。最终封存用 act 提交 finish。",
    "architecture.missing": "用 RUN architectures 查 qualified_name，原样填写库名/目录名。",
    "architecture.ambiguous": "请从 choices 核对点名的架构，用库名/名称指定。",
    "project.missing": AUTHORING_HINT,
    "activation.definition": AUTHORING_HINT + "项目架构在文件顶层填写 goal，用 read 的 name 和 ref=architecture 核对。外部包用 RUN compile NAME 查契约，登记时同时传 --version VERSION 和 --definition JSON。",
    "architecture.trust_required": "由宿主核对外部代码和版本，按作者指南授权。",
    "definition.basis": "project/ 项目声明请删除 basis，业务原则写入 rules。架构包的 basis 须逐字摘自独立原文。",
    "definition.gaps": "先落实 gaps 中的要求并更新定义。",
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

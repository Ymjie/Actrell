"""Host-facing instructions shared by all transports."""

GUIDE = {
    "define": "传 name=project/名称、definition 单独保存工作方法，返回启动表单。check=true 只检查。修订带原 version。",
    "start": "点名已有架构用 name（唯一短名或库名/名称）取表单，加 inputs 新建实例。{} 查项目架构或绑定表单。新方法用 name=project/名称、definition、inputs 一次生成并启动。check=true 仅预演。",
    "read": "传 instance_id 接续，ref 查局部或 action/完整操作名，since 查增量。{} 列出实例，name 按架构过滤正式实例。",
    "act": "传 instance_id、action、values。action 取 actions 的完整键，按 fields 填 values，选填键去掉末尾 ?。署名带 credential，领取操作按 fields 填 task_id。写入前生成唯一 request_id 以便重放。判断和 finish 必须在顶层携带本人所见的 view_id。",
}

HINTS = {
    "identity.required": "local 可用 @join 申请，verified 由受信签发方提供。带本人 credential 重新 read。",
    "identity.view": "用本人 credential 重新 read，按新的 view_id 办理。",
    "identity.same_subject": "需要与来源提交者不同的受信主体。",
    "identity.source_missing": "先核实前置操作是否已有已核验的提交。",
    "cli.arguments": "define、start、read、act 使用 --json。管理命令直接传参数，如 RUN config。最终封存用 act 提交 finish。",
    "architecture.missing": "用 RUN architectures 查 qualified_name，原样填写库名/目录名。",
    "architecture.ambiguous": "请从 choices 核对点名的架构，用库名/名称指定。",
    "activation.definition": "项目架构用 start 传 name、含 goal 的 definition 和 inputs。外部包用 RUN compile NAME 查契约，登记时同时传 --version VERSION 和 --definition JSON。",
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
VERBATIM = "请宿主按 skills/actrell-compile/SKILL.md 编译、核对并选版，纯文字可直接做轻量核对。"


def generation(listing):
    items = listing["architectures"]
    guide = {
        "project": [{"name": item["qualified_name"], "goal": item["goal"][:100], "version": item["version"],
                     "required_inputs": item["required_inputs"][:6], "operations": item["operations"][:8]}
                    for item in items[:8]],
        "example": {"name": "project/校对", "definition": {"goal": "核对稿件", "rules": ["说明改动依据"]},
                    "inputs": {"委托": "校对展签"}},
        "hint": "只存方法可用 define。按任务自拟 name 和 definition，具体材料填 inputs。goal 必填，按需加 rules、inputs 字段规格、flow、finish、intelligence。已有架构传 name 查表单，加 inputs 启动。RUN architectures 查全部。",
    }
    if len(items) > len(guide["project"]):
        guide["total"] = len(items)
    if listing["diagnostics"]:
        guide["diagnostics"] = listing["diagnostics"][:3]
    return guide

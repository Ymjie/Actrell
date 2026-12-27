"""Host-facing instructions shared by all transports."""

GUIDE = {
    "start": "用 {} 取表单。按 inputs 的规格传 {\"inputs\":{…}} 创建。check=true 仅预演。",
    "read": "传 instance_id 接续，ref 查局部或 action/完整操作名，since 查增量。{} 列出实例。",
    "act": "传 instance_id、action、values。action 取 actions 的完整键，按 fields 填 values，选填键去掉末尾 ?。写入前生成唯一 request_id 以便重放。判断和 finish 必须在顶层携带本人所见的 view_id。",
}

HINTS = {
    "cli.arguments": "只有 start、read、act 使用 --json。管理命令直接传参数，如 RUN config。最终封存用 act 提交 finish。",
    "architecture.missing": "用 RUN architectures 查 qualified_name，原样填写库名/目录名。",
    "activation.definition": "仅查契约用 RUN compile NAME。登记时同时传 --version VERSION 和 --definition JSON，定义须含 goal。",
    "project.binding": "请宿主在项目 .actrell/config.json 设置 architecture。",
    "architecture.trust_required": "由宿主核对外部代码和版本，按作者指南授权。",
    "definition.basis": "basis 的每一项需逐字摘自原文。",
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

# 参与者、署名与任务

编写协作架构前通读[架构设计](../skills/actrell-design/SKILL.md)，再按业务目标确定需要署名、领取或异人核验的操作。

架构在 definition 的 participation 数组中声明需要保护的操作。每个操作名至多出现一次。单人直接办理可省略 participation。宿主负责派工和成员隔离，内核按每次调用者持有的凭据检查操作。任务属于具体实例，架构可跨实例复用。

## 本地办理

将以下内容写入项目的 `.actrell/v9.3/architectures/样片检查.json`。启动用 start 传 name 和本次 inputs。

~~~json
{
  "goal":"保留检查意见并提交结论",
  "records":false,
  "flow":{"initial":"检查中","states":{
    "检查中":{"actions":{"记意见":{"to":"检查中","fields":{"意见":{"type":"string"}}},"确认":{"to":"已核"}}},
    "已核":{"can_finish":true}
  }},
  "participation":[{"level":"local","task":"看片","actions":["记意见","确认"]}]
}
~~~

- 已有身份时给 start、read 或 act 在顶层传本人 credential。首次申请本地身份用 act，传 instance_id、action 为 @join、values 为空对象和随机唯一的 request_id。回执给出本人 credential 引用、公开 actor.actor_id 和本人 view_id。保留申请时的 credential 引用供本人复用，后续回执只给公开身份。RUN 仅代表执行入口，每个请求通过顶层字段选择身份。申请只写个人凭据目录。同一目录、实例和申请编号会找回原凭据，成员各用自己的目录和编号。
- 用顶层 credential 显式选择本人身份，每次 act 都显式传 instance_id、本次唯一 request_id、本人所见 view_id、action、values。启用 participation 时 @join、@claim、@release、@transfer 为保留操作。blocked 说明缺少的身份、前置提交或领取，按 actions 选择当前操作。
- 从 tasks 选工作。@claim、@release 在 values 填 {"task_id":"工作号"}。@transfer 填 {"task_id":"工作号","to":"接手者公开 actor_id"}。同一任务同一时刻由一位参与者持有。转交后原 claim_id 失效，目标成员 read 后用自己的凭据重新领取。转出者和接收者均可用 @release 取消预留。待接手者未知时直接释放。
- 同一领取允许多次业务提交。本人持有多项同类任务时，业务 act 在顶层加 task_id，values 只填业务字段。回执中的任务号、领取版本和身份由视图关联。若 tasks 提供 ref，请 read 传 ref=tasks 查分页明细。用 ref=events 查历史署名及领取。
- 省略规则中的 task 即可直接署名。声明 task 时，同一项工作的互斥选项放在同一个 actions 数组。该任务在流程中至少一个关联操作持续存在期间保留编号，退出后再进入生成新号。实例封存时结束全部在办任务。是否允许交付由架构的流程、观察和交付校验决定。

## 受信复核

下面的片段适用于有送审、通过、退回操作的架构。

~~~json
{"participation":[
  {"level":"verified","actions":["送审"]},
  {"level":"verified","task":"终审","actions":["通过","退回"],"different_from":"送审","release_by":"送审"}
]}
~~~

- different_from 指向最近一次成功的同名业务操作。来源和复核操作都须为 verified，校验签发方及主体组成的身份。换发凭据后同一主体仍被识别。前置提交更新后重新核实该业务版本。independent=true 提醒宿主组织独立判断。
- 可选 release_by 指定另一项同级或更高等级的署名操作。其最近提交者可以解除遗留领取。接手人重新领取，原提交历史可查。维护写入在启用参与者时须由当前架构最高等级的凭据署名，CLI 用 --credential 传入。受保护的业务操作走 act。
- 身份校验能核实提交来源。材料访问范围、不同会话和独立判断由宿主落实。共享调用进程可使用其有权读取的凭据。需要隔离时给每位参与者独立的运行权限和凭据目录，MCP 使用各自的服务进程。只在成员间传公开 actor_id、实例号和任务号。

## 部署与签发

- 个人凭据目录为 ACTRELL_HOME/credentials。工具持有密钥，模型使用 k- 加 32 位小写十六进制的随机引用。local 申请使用标准库生成随机密钥和 HMAC-SHA256 持有证明。一个人可以申请多个本地身份。
- verified 由部署者提供。运行时安装 cryptography，ACTRELL_HOME/issuers.json 是签发方名称到 Ed25519 原始公钥小写十六进制的映射。新实例固定启动时的信任列表。用受控的运行环境保护信任配置、实例存储和签发方私钥。
- 签发方核实主体后签署 certificate 对象。该对象恰含 issuer、subject、public_key、expires。前两项为签发方名称和稳定主体字符串，public_key 为参与者原始 Ed25519 公钥十六进制，expires 为 UTC Unix 秒整数。签名输入是 Python 的 json.dumps(certificate, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()。参与者在个人目录以 凭据引用.json 保存 certificate、attestation（签名十六进制）和 secret（本人 32 字节原始私钥十六进制），只授权该参与者读取。
- 工具按本次项目、实例、操作、参数、请求编号、本人视图、所选任务及预演模式签名并核验。正式事件另记录校验后字段摘要、任务和领取来源。用 read 传事件的 proof_ref 可展开原始证明、签名内容及受信主体的公开证书。证书过期时向签发方更新凭据，恢复时核实当前主体和中断时的原始署名。[错误恢复](recovery.md)

## 动态任务

Python 架构可实现 tasks(ctx)，在初始化和每次业务变更后根据实例事实返回任务类型到当前业务键数组的映射。示例中 definition 声明 task 为“盘点”，actions 可为“清点”和“核准”。同一类每个业务键独立领取。将轮次纳入业务键可让指定工作重新领取。

~~~python
def tasks(ctx):
    return {"盘点": list(ctx.state["待盘柜号"])}
~~~

tasks 只读，按实例统一计算，ctx.actor 和 ctx.task 此时为 None。返回空数组关闭该类任务，省略某类时沿用声明式单任务。每个键在本类内唯一。ctx.tasks 是当前任务副本，业务 act 可用 ctx.actor、ctx.task["key"]、ctx.task["claim_id"] 取得来源，在业务事务内核实该对象的实际版本和适用条件。

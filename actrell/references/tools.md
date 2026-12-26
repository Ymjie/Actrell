# 原生工具与宿主回执

## 进程内使用

将安装目录的父目录加入 Python 模块搜索路径。工具目录只需 Python 3.10+ 标准库。

```python
from actrell.tools import call_tool, list_tools

tools = list_tools()
assert len(tools) == 12
info = call_tool("actrell_architectures", {"name": "research-brief"}, project=".")
assert "topic" in info["input_schema"]["required"]
```

宿主从 `list_tools()` 读取 name、description、inputSchema 并注册。通过 `call_tool(name, arguments, project=业务目录)` 传入对象。project 由宿主绑定。每次调用按项目配置和 ACTRELL_HOME 打开运行时。实例与试跑列表分别包在 instances 和 trials 下。

| 工具 | 参数与用途 |
|---|---|
| actrell_architectures | 省略 name 列出来源，提供 name 读取原文和启动要求，ref 可填 original、extraction 或能力名 |
| actrell_instances | 列出业务实例 |
| actrell_activate | name、inputs，按需传 definition 和 version 或 definition_id。trial 开启隔离试跑 |
| actrell_context | instance_id，按需传 ref、offset、limit、memory_id |
| actrell_advance | instance_id，推进队列、检查缺口、正式封存 |
| actrell_propose | instance_id、proposal 对象 |
| actrell_claim | instance_id、by，可指定 work_id、limit |
| actrell_submit | instance_id、claim、values 对象。工作控制用 control 和可选 reason |
| actrell_memory | instance_id，读取传 memory_id，新建传 content，更新三者及 version |
| actrell_compile | name 获取编译契约，附 definition、version 登记候选，model 记录来源 |
| actrell_definitions | name 查看候选，ref 展开单份，diff 传两个候选编号比较 |
| actrell_trials | 列出独立试跑 |

预演写入用 check。对已有实例的写入可传 request_id、expected_revision。中断后相同请求可通过不同入口重放，reused 回执属于原修订。授权、选版、导出和清理见[创作](authoring.md)和[编译手册](compilation.md)中的管理命令。

## 本地 stdio MCP

将 Skill 解压到用户目录后，在业务项目执行以下示例。服务独立使用 Python 3.11+ 与官方 SDK。示例使用 uv 和支持 MCP 的 Codex CLI。

```sh
uv venv --python 3.12 ~/.local/share/actrell-mcp
uv pip install --python ~/.local/share/actrell-mcp/bin/python 'mcp==2.4.1'
codex mcp add actrell -- ~/.local/share/actrell-mcp/bin/python -B ~/.agents/skills/actrell/__main__.py --project "$PWD" mcp
```

该示例绑定注册时的当前项目。多项目使用时为宿主的各项目配置对应绝对路径。自定义用户目录时在服务环境设置 ACTRELL_HOME。授权架构的外部依赖也装入该解释器。服务只使用标准输入输出传输 MCP，返回 structuredContent 和等价的 JSON 文本，业务拒绝设 isError。每条结果读取一种表示即可。工具目录更新后重启服务。

## 大材料与文件交付

宿主用自己的文件工具把长清单、草稿和成品写入业务项目。改版换新文件名，交接时保留文件和相对路径。用 string 声明路径字段，示例提交值为 {"文件":"artifacts/导览-v1.md","摘要":"东门无障碍入口"}。MCP 放在 values，CLI 直接传对象。materials 和 reference 仍只填成果编号。复核、接续和交付时由宿主核对路径与文件版本，按段读取。Actrell 只处理字段值，实例封存范围限于这些记录。文件保存、访问和版本管理由宿主负责。

每个字符串及字段名最多 1,024 个 Unicode 字符。启动输入、单次提议或操作参数、补齐默认值与绑定后的成果各限 4,096 个紧凑 JSON 字符。提交参数包含 claim 和控制字段。声明式定义限 16,384 字符，默认值合计限 4,096。超限返回 payload.too_large、field、actual 和 limit。先将大内容移到文件，按契约改填路径。若字段必须填正文，先调整工作声明再领取。禁止拆成多条记忆、多个字段或多次操作来保存正文。

## 如何读回执

- 正式启动返回当前状态。forms 是可直接填写的有效模板，取其中 template 作为 proposal。每次最多两项，合计 800 字符。optional 映射可选字段及类型，数组用 [] 标识，多个可选类型用 | 分隔，automatic 给出已有类型的自动绑定。按需查 ref 展开完整 Schema。
- claimable 是当前领取候选，最多五项、合计 1,200 字符。participants 表示可选成员，exclude 表示独立性限制。选定实际的 by，领取时校验当时的容量、成员资格和外部约束。contracts/claim 给出完整候选。
- 上下文压缩后只传 instance_id 调 context，交接可加 memory_id。唯一在途工作的冻结详情见 resume（3,000 字符内），多份时从 resume_choices 选 W 编号。受阻工作解除原因后先用原 claim 提交 control=resume。记忆中的旧领取以当前实例为准。
- material_results 优先包含复核目标及工作材料（合计 2,500 字符）。submit 的 outcome 区分 adopted、pending_review、approved 和 rejected。review_work_id 是新复核工作，target 是原业务成果。submit 给出 forms.delivery 且目标已满足时可以直接提议交付，随后 advance。delivery 的 current_results 为当前业务成果，reviews 单列复核记录。
- business 摘要合计 1,200 字符，含版本和引用，完整值和契约用 business/名称 获取。default_is_value 表示默认值等于当前值。仅一个现成类型时，工作模板预填该类型。开放组织可改填自定类型。工作表单 automatic 中的 declared 为已声明的提交字段名，bind 给出自动填入的来源，versions 标明当前业务版本，领取时以冻结的 business_versions 为准。
- 正式提交的 result 全文最多 2,500 字符。超预算时返回成果标识，result_refs 提供版本、引用和完整对象字符数。正式 advance 返回 completed=true 后，按 deliverables 核对 delivered_results（合计 4,000 字符）。预算按紧凑 JSON 字符计，只纳入完整对象。truncated 的 ref 或 refs 指向其余内容，remaining 给出余数。
- 同会话、同实例、相同 R 编号和版本的成果全文可复用。以当前正式交付清单为准。只有摘要、跨会话或上下文压缩丢失全文、替换为新成果时，用 context 按 R 编号读取。明确要求封存后读回时，使用封存回执中的全文并补查其余编号。预演结果仅供校验。记忆写入回执确认编号和版本，读取时返回全文。

- 发现时按 input_schema 填启动参数。运行定义详情用 definitions 的 ref 或实例 context 的 definition。首次创建可复用定义的字段规格见[数据契约](contracts.md)。
- 封存后实例和记忆只读。用 context 取目标、规则、输入、业务分区、决定和在途工作。actions 给出操作名，context 的 operations 列出完整可用契约引用，advance 只显示与当前推进相关的入口，空的辅助集合和 progress 的零计数可省略。控制回执含当前状态、有效 claim 和 W 引用，恢复后直接按 template 继续。ready 是当前资源允许的候选工作编号，实际领取还要校验 by 和独立性。active 优先显示可领取、待复核和受阻工作。
- 过长的输入用 inputs 取回，规则和授权见 definition。阻塞原因可用 blockers 展开。自动展示的活动工作、角色、决定和缺口等每组限 1,800 字符。带有 truncated 的摘要给出 total、shown 和 ref 或 refs。用 ref 从头读取完整分区，返回 next_offset 时继续翻页。原文、输入、单项 W/R/H、指定记忆和操作详情完整返回。
- 错误和缺口以 code、parameters 和可选 ref 定位，message 供模型阅读。CLI 成功输出至 stdout，参数解析失败以退出码 2 返回 JSON，操作失败以退出码 1 返回 JSON，诊断位于 stderr。Python Runtime 的异常提供 violation 和 feedback。
- 使用 proposal_schema、submission_schema 校对外层结构与字段类型。format 为 actrell-reference 的字符串填当前实例有效成果编号。模板是可编辑示例，枚举按实际情况选择。多名授权人可用时，从 authorized 中选择实际提出变更的人填入 by。业务约束、引用有效性、版本和权限由内核在执行时核验。

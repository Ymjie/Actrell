# 纯 CLI 执行手册

## 长任务与压缩恢复

宿主先将长材料和中间稿写入项目文件，提交路径字段，例如 RUN submit ID CLAIM '{"文件":"artifacts/清单-v1.txt"}'。记忆只留进度和路径。压缩后 RUN context ID 取回 resume，按需用 sed -n '1,10p' artifacts/清单-v1.txt 读取局部。标准输入适合复杂转义，同样遵守[写入上限和文件约定](tools.md#大材料与文件交付)。

## 从业务项目启动

安装包需要 Python 3.10+ 标准库。将 RUN 设为解压目录中 run 的绝对路径。每次独立 Shell 使用实际路径或重新设置变量。路径含空格时加双引号。全局参数 --project 放在子命令前。

~~~sh
RUN="$HOME/.agents/skills/actrell/run"
"$RUN" architectures research-brief
"$RUN" activate research-brief '{"topic":"会议室库存","questions":["可用白板数"]}'
~~~

第二条命令返回实例上下文。将下文 ID 换为 instance_id，W1 换为工作编号，CLAIM 换为领取标识。只有排队成功后才推进，检查每份回执再执行下一步。

~~~sh
"$RUN" propose ID '{"kind":"research","objective":"清点可用白板"}'
"$RUN" advance ID
"$RUN" claim ID --work W1 --by 清点人
"$RUN" submit ID CLAIM - <<'JSON'
{
  "question": "可用白板数",
  "answer": "3",
  "evidence": [{"source": "现场台账", "content": "一层两块，二层一块"}]
}
JSON
"$RUN" advance ID
~~~

按 gaps 和当前表单继续。固定架构按 completion.final 提议最终工作。开放交付按 forms.delivery 选择成果。以正式 advance 的 completed=true 和 deliverables 核对成果编号、版本和全文。材料复用规则见[回执](tools.md#如何读回执)。

## 输入与纠错

- 每个 JSON 参数是一份对象。直接传单引号包围的 JSON，或将该参数替换为 -。使用带引号的 here-document 可保留单引号、美元符号及反斜杠。JSON 字符串内换行写成 `\n`。一次命令只有一处可以读取标准输入。
- 首次启动用 `activate NAME '输入JSON' --definition - --version 版本 --check` 预演，标准输入仅传定义。复用相同输入及定义，去掉 --check 正式启动。
- 工作直接填 kind 和 objective，角色等正式变更只用一个顶层键。提交成果直接传领取模板填好的字段。运行中受阻用 `submit ID CLAIM --control block --reason '缺材料'`，恢复用 `submit ID CLAIM --control resume`。
- 参数错看 stderr 的 usage，JSON 错看 violation.parameters 的行列，业务拒绝看 field、template 和 hint。响应丢失时对已有实例使用同一 --request-id 及原参数重放。预演与正式写入分别调用。
- 交接前取得有效 claim，用 `memory ID --content -` 写入说明。下一会话用 `context ID --memory M` 取得在途工作，必要时用 `context ID --ref W1` 读取完整规格。

复杂规则按需查[数据字段](contracts.md#数据字段)、[架构创作](authoring.md)、[比较与选择](compilation.md#比较与选择)、[外部 Python](constraints.md)。

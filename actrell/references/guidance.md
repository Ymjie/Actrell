# 指引与问题定位

执行所必需的判断条件写在 intelligence 的 criteria 中，字段含义写在 description 中。选择操作前看当前事实、purpose 和 criteria。需要解释时，把回执里的 help_ref 原样作为 read 的 ref 传入。

- 命令协议、视图、署名与恢复由核心维护。核心帮助可直接 read {"ref":"help/identity.same_subject"}。
- 实例中使用 read {"view_id":"本人视图号","ref":"help/bill.amount"}，也可用 instance_id。查启动字段时用 name 代替实例号。detail 包含提示、来源和适用的示例。查看单个操作及其适用帮助用 action/操作名。
- owner 标明拒绝来自 core 或 architecture。code 是校验结果，rule_id 定位违反的规则，help_ref 定位呈现的解释。同一 field.type 在工具外层归核心，在业务表单内归架构。架构可在 architecture_help 补充核心错误的业务说明。
- 首次拒绝按 hint 和 need 修正。保留已校验的 arguments、inputs 或 values。同一视图修正后再次违反同一规则会补 detail 或 example。原样重发沿用已有深度。预演、冲突、成功重放各自处理。新视图从当前事实判断。

## 编写指引

项目用 read 的 name 和 ref=architecture，架构包用 compile --check，按返回的 guidance_path 写入独立 JSON 对象。项目路径为 .actrell/v9.5/guidance/<名称>/<definition_id>.json，架构包用 guidance/<definition_id>.json。按定义号发布，guidance_version 按解析后的指引内容计算。新实例固定当时的指引。修改解释后重新核对显示效果即可。

~~~json
{
  "rules": {
    "bill.check": {
      "when": {"phase":"待核","action":"确认","field":"行[].金额"},
      "hint":"对照票面逐行核对。"
    },
    "bill.amount": {
      "when": {"action":"确认","field":"行[].金额","code":"field.type"},
      "hint":"金额按分填写整数。",
      "detail":"核对单位，一元等于一百分。",
      "example":{"金额":150}
    },
    "bill.pending": {
      "when":{"action":"确认","signal":"pending"},
      "hint":"还有 {count} 份待查凭证。"
    },
    "bill.total": {
      "hint":"核对明细合计以及冲销项。",
      "detail":"先按票据编号去重，再加总有效行。"
    }
  }
}
~~~

每条规则用独立编号，支持文字、数字、点、下划线和短横线，最长 120 字符。hint 必填，detail 和 example 可省。when 各项必须同时满足。action 使用原始操作名，启动时用 start。field 用点分层，[] 匹配数组下标。code 仅在对应拒绝时触发。省略 when 时可由程序指定规则编号或手动查阅。拒绝时优先匹配指定编号，再按错误码、条件数量和声明顺序选择。指引缺失或损坏时，业务校验仍然执行，相关拒绝带 diagnostic 和通用修复。

## 程序提供事实

observe(ctx) 的 signals 将信号名映射到参数对象。信号存在即触发，条件消失时省去该键。hint 中的 {count} 取参数值。只提供允许展示的事实。程序校验在提交前抛 InvalidRequest，给出业务原因、字段和稳定编号。下例可与声明式流程组合。

~~~python
from actrell import InvalidRequest


def observe(ctx):
    count = len(ctx.state.get("pending", []))
    return {"signals": {"pending": {"count": count}} if count else {}}


def act(ctx):
    if ctx.action == "确认" and sum(row["金额"] for row in ctx.values["行"]) != ctx.inputs["总额"]:
        raise InvalidRequest("明细与总额不符", field="行", rule_id="bill.total")
~~~

触发条件只控制解释的呈现。影响准入的事实由 flow、程序校验或 evaluate 处理。影响宿主判断的材料放入 context，参与依据版本检查。

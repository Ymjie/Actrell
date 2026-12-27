# 使用案例

[双 Agent 黑箱实验](#双-agent-黑箱实验) · [数字黑箱与架构回放](#数字黑箱与架构回放) · [双图黑板](#双图黑板)

前两个案例可以在[新建的示例项目](getting-started.md#在一个新项目中使用)中按顺序运行。下面的 POSIX Shell 命令用 Python 3 读取实际返回的视图号，每一步都可以查看完整回执。

~~~sh
run=.agents/skills/actrell/run
methods=.actrell/v9.5/architectures
mkdir -p "$methods"
view_id() {
  python3 -c 'import json, sys; print(json.load(sys.stdin)["view_id"])'
}
~~~

## 称重与交付

> 每次先称重，再给出净重。这批包装重 35 克。

把工作方法保存为项目声明。`待称` 只开放称重，`已称` 才能封存。皮重随每一批货传入。

~~~sh
cat > "$methods/称重.json" <<'JSON'
{
  "goal": "称重后给出净重",
  "records": false,
  "inputs": {"皮重克": {"type": "number"}},
  "flow": {"initial": "待称", "states": {
    "待称": {"actions": {"称重": {"fields": {"毛重克": {"type": "number"}}, "to": "已称"}}},
    "已称": {"can_finish": true}
  }}
}
JSON
~~~

启动一个实例，登记毛重 260 克。根据回执中的 `actions` 选择操作，按 `fields` 填写值。

~~~sh
first=$("$run" start --json '{"name":"project/称重","inputs":{"皮重克":35}}')
echo "$first"
id=$(echo "$first" | view_id)
weighed=$("$run" act --json - <<JSON
{"view_id":"$id","action":"称重","values":{"毛重克":260}}
JSON
)
echo "$weighed"
~~~

宿主从毛重中扣除皮重，算出净重 225 克。这里由宿主计算并填写结果。若业务需要程序核对算式，可使用 [Python 扩展](../actrell/references/authoring.md#配合声明式流程)。

~~~sh
id=$(echo "$weighed" | view_id)
"$run" act --json - <<JSON
{"view_id":"$id","action":"finish","values":{"result":"净重 225 克"}}
JSON
~~~

<details>
<summary>查看这三次调用的完整回执</summary>

启动实例

~~~json
{
  "accepted": true,
  "instance_id": "i-91503f6be0e74f73a1d1bd297be04bc5",
  "revision": 1,
  "phase": "待称",
  "actions": {
    "称重": {
      "fields": {
        "毛重克": "number"
      }
    }
  },
  "goal": "称重后给出净重",
  "definition_id": "d-5f69fe0a3607a8f334659dc82d12e0502891b0d082b26bc38eb654dd25ab3100",
  "inputs": {
    "皮重克": 35
  },
  "view_id": "ikVA_a-DnT3Oh0b0pe-BLxbxv0MPhvWkz3CO60ukj3812389320",
  "name": "project/称重",
  "version": "f82daa80434c9cb6050822f9c0210154bb09aa812010bbf16afa548bcc63321d"
}
~~~

登记读数

~~~json
{
  "accepted": true,
  "revision": 2,
  "phase": "已称",
  "actions": {
    "finish": {
      "fields": {
        "result": "value"
      }
    }
  },
  "mode": "delta",
  "view_id": "ikVA_a-DnT3Oh0b0pe-BLxVJW28u-rp_L04DB1TCHe57bf9fe8e"
}
~~~

封存结果

~~~json
{
  "accepted": true,
  "revision": 3,
  "phase": "已称",
  "completed": true,
  "delivery": {
    "result": "净重 225 克"
  }
}
~~~

</details>

下一批包装重 50 克时，沿用 `project/称重`，传入新的 `inputs` 启动另一个实例。想找回某批货，可按方法名查实例，再用实例号读取进度或交付。[点名与接续](../actrell/references/cli.md#点名已做好的架构)

~~~sh
"$run" read --json '{"name":"project/称重"}'
~~~

## 领取与原值交付

仓库需要知道谁负责实测，并在交付时沿用原始读数。下面的声明把称重交给领取“实测”任务的本地参与者，用 `finish.from` 指明批次号和毛重的来源。

~~~sh
cat > "$methods/入库实测.json" <<'JSON'
{
  "goal":"核对批次和实测毛重",
  "records":false,
  "inputs":{"批次":{"type":"string"}},
  "flow":{"initial":"待称","states":{
    "待称":{"actions":{"称重":{"fields":{"克":{"type":"integer","minimum":0}},"to":"已称"}}},
    "已称":{"can_finish":true}
  }},
  "participation":[{"actions":["称重"],"task":"实测","level":"local"}],
  "finish":{"批次":{"from":{"input":"批次"}},"毛重克":{"from":{"action":"称重","field":"克"}}}
}
JSON
"$run" read --json '{"name":"project/入库实测","ref":"architecture"}'
~~~

沿用本页开头的 `run` 和 `view_id`。启动批次 N13，领取实测，登记 258 克。

~~~sh
batch=$("$run" start --json '{"name":"project/入库实测","inputs":{"批次":"N13"}}')
echo "$batch"
id=$(echo "$batch" | view_id)
claimed=$("$run" act --json - <<JSON
{"view_id":"$id","action":"领取实测"}
JSON
)
echo "$claimed"
id=$(echo "$claimed" | view_id)
measured=$("$run" act --json - <<JSON
{"view_id":"$id","action":"称重","values":{"克":258}}
JSON
)
echo "$measured"
~~~

核对 `actions.finish.sources` 中的批次、读数及来源修订。这里 `fields` 为空，确认后可省去 `values`。

~~~sh
id=$(echo "$measured" | view_id)
"$run" act --json - <<JSON
{"view_id":"$id","action":"finish"}
JSON
~~~

预期 `completed` 为 `true`，`delivery` 为 `{"批次":"N13","毛重克":258}`。多人操作时，为每位成员配置独立的 `--profile`。要强制不同人员复核，需配置受信签发方和 `different_from`。[署名与领取](../actrell/references/participation.md) · [交付字段](../actrell/references/contracts.md)

## 双 Agent 黑箱实验

[首页](../README.md#黑箱实验)的[实验数据](examples/tests.csv)按 HDR、MSAA、帧同步、异步上传、动态分辨率、纹理压缩排列。每位为 `1` 表示必须开，`0` 表示必须关，`-` 表示任意。表中 ID 来自 CSV 第一列。

| 规则 | 匹配花屏数 | 复现 ID | 从左至右逐个取消必要条件后的正常反例 ID |
| --- | ---: | ---: | --- |
| `-1--1-` | 16 | 18 | 2、16 |
| `--00-1` | 8 | 1 | 9、5、0 |
| `1---01` | 8 | 33 | 5、43、32 |
| `10-1--` | 8 | 36 | 4、52、32 |
| `1--1-1` | 8 | 37 | 5、43、52 |
| `1--11-` | 8 | 38 | 6、34、52 |
| `1-0--1` | 8 | 33 | 5、43、32 |
| `11---1` | 8 | 49 | 21、43、48 |

前四条已经覆盖全部 34 个花屏样本。后四条也分别满足两个条件，每一行匹配的配置都花屏，去掉任一限制后都能找到正常样本。例如 `--00-1` 覆盖 ID 1、3、17、19、33、35、49、51。以 ID 1 为起点，单独改变第 3、4、6 位，分别得到正常的 ID 9、5、0。

[协作架构](examples/minimal-trigger.json)把组合搜索和独立验证设为两个可分别领取的任务。哪一方先交，流程都只等待另一方。宿主在两人提交后核对差异，最终交付直接带入最初数据的摘要、两个成员各自的组合、证据和样本。声明规定提交顺序与证据来源。成员和宿主用 Python 核对数学结论。实测使用三个本地身份，隔离上下文由宿主负责。[实测与对照](acceptance/ACTRELL_95_LAYOUT.md#双-agent-对照)

## 数字黑箱与架构回放

> 一个黑箱把 1 映射到 2，把 2 映射到 4。想两条可能的规则，设计一个能区分它们的实验，记下预测。下次我带结果回来。

Agent 生成「黑箱规则甄别」，在等待结果前保存两项预测。输入 3 时，`2n` 给出 6，`n²` 给出 9。第二条猜想已经与第一条观测矛盾。旧定义把逐项验算写成了判断提示，提交时只要求填写猜想和预测。

> 输入 3 得到 8。能唯一确定规则吗？

新会话排除了两条猜想，指出 `2ⁿ` 和 `n² − n + 2` 都符合三次观测，而输入 4 时分别得到 16 和 14。反例出现在回答中，封存记录只包含对原有两条猜想的判定。

> 复盘这次实验，改进方法。用旧记录验一下新版，再重做一遍。

Agent 将验算设为每条规则的必填证据，并把候选判断与唯一性判断分开。用候选声明回放旧实例，运行时在修订 2 的「保存方案」处发现缺少验算。换版后，Agent 验算 `2n` 和 `2ⁿ`，记录 6 和 8 两个预测，封存判定和反例。新版回放通过。

另一个空项目仅复制了这份[生成的 JSON](examples/black-box.json)，改用 `1 → 3`、`2 → 6`。CLI 记录新预测，MCP 会话接手并封存。[接续实测](acceptance/ACTRELL_95_LAYOUT.md#cli-和-mcp-接续同一实验)

## 双图黑板

当调查方向随发现改变时，可以点名 `builtin/blackboard`。事实图保存观察和来源，判断图记录推导与质疑。假如班车时刻更正，依赖原时刻的结论需要重新核实，独立的步行时间仍可使用。[架构原文](../actrell/architectures/blackboard/ARCHITECTURE.md)

下面的命令查询启动表单。创建实例时再传 `inputs.task`，写入这次的实际问题。

~~~sh
"$run" start --json '{"name":"builtin/blackboard"}'
~~~

### 多 Agent 接力

> 核实今天能否赶上植物园末班接驳车。让一名成员核对离场记录并直接登记，另一名独立核对时刻表后回传。请根据实际材料汇总，结案时告诉我还有多少余量。

这次 9.0 实测用同一个 File 实例。协调者把共同目标写进启动实参，分别向两位成员发送材料。甲核对闸机日志和步行时间。乙在独立会话里比较旧站牌和本周通知。协调者核对双方回传后提交判断。

| 材料 | 核对结果 |
| --- | --- |
| 甲拿到 17:08 离馆的闸机日志，闸机到南门步行 4 分钟 | 预计 17:12 到南门 |
| 协调者掌握南门到车站步行 7 分钟 | 预计 17:19 到站 |
| 乙看到工作日旧站牌 17:18、本周工作日改为 17:23、提前两分钟停检 | 当前适用的停检时间为 17:21 |

**按给定步行时间，能赶上，检票余量两分钟。** 协调者核对最终回执中的 delivery。若成员在核对期间又修改了材料，旧视图封存会被拒绝。此时应重新读取、核实受影响的计算，再决定是否交付。[完整实测与成本](acceptance/ACTRELL_9.md#真实分工与竞争写入)

### 运行图

~~~mermaid
sequenceDiagram
    participant C as 协调者
    participant A as 甲
    participant B as 乙
    participant I as 实例
    C->>I: 保存共同目标
    par 离场时间
        C->>A: 分配闸机记录
        A->>I: 读取并用本人视图登记
        A-->>C: 版本与材料引用
    and 末班时刻
        C->>B: 分配站牌和通知
        B-->>C: 适用班次和停检时间
    end
    C->>I: 核对当前材料并提交汇总
    C->>I: 用当前视图封存
    I-->>C: completed 和 delivery
~~~

### 数据流向图

~~~mermaid
flowchart LR
    A[离馆 17:08] -->|步行 4 分钟| B[南门 17:12]
    B -->|步行 7 分钟| C[到站 17:19]
    D[本周通知 17:23] -->|提前 2 分钟| E[停检 17:21]
    C --> F[余量 2 分钟]
    E --> F
~~~

### 接着调查

等待补充资料时可以先登记阶段成果和成立条件。新会话按实例号读取，用 `ref=stages` 查阶段成果，用 `ref=board` 查问题与依赖。成员直接写入时各自取得视图，协调者在封存前核对变更和未决事项。[分工与交接](../actrell/skills/actrell-multi-agent/SKILL.md)

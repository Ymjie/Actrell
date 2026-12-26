# 从架构原文到可运行版本

用 `RUN start --json '{"name":"user/名称"}'` 查 original、version 和启动表单。项目已绑定时直接 start {}。首次遇到原文，宿主逐条判断需要哪种实现。同一份架构可以组合使用三种方式。

- 理解和判断交给模型。仅需原文时直接 start 填 inputs，首次正式启动自动保存轻量定义。
- 固定的字段、先后顺序、分支、循环与封存条件提取为声明。
- 跨字段计算、动态操作和持久化业务数据由宿主按需在架构目录生成 [Python 扩展](authoring.md)。先用 RUN architectures NAME 查路径，保留用户原文和已有实现。只读库在个人 architectures 下另建副本。写完后重新取内容版本。

## 声明

goal 是使命，rules 数组保留交给模型的指引。填写 rules 后执行者优先看到它，要包含操作含义和必要的判断标准。basis 数组逐字引用原文连续片段。gaps 记录尚未落实的要求，补齐后才能登记。inputs 和 finish 各为[字段规格](contracts.md)。settings 存可复用配置。具体委托只填在启动实参中。

例如原文要求“先送审，退回可修改，核准后才能交付”。

~~~json
{
  "goal": "完成审稿",
  "basis": ["先送审，退回可修改，核准后才能交付"],
  "rules": ["按读者需求审稿，退回时说明理由。"],
  "records": false,
  "flow": {
    "initial": "起草",
    "states": {
      "起草": {"actions": {"送审": {"fields": {"稿件": {"type": "string"}}, "to": "待审"}}},
      "待审": {"actions": {
        "退回": {"fields": {"理由": {"type": "string"}}, "to": "起草"},
        "核准": {"to": "通过"}
      }},
      "通过": {"can_finish": true}
    }
  }
}
~~~

flow 可选。initial、to 均指向 states 中的状态名。状态必须可达，有可用操作或 can_finish=true。每个操作的 to 必填，指向当前状态即循环。fields 默认空对象。操作名保留 record、finish、retry。通用笔记 record 默认独立开放，严格流程设 records=false。can_finish 默认 false，可与继续办理的操作共存，整个架构也可持续运行。顶层 finish 只规定最终封存表单，默认填 result。

回执 phase 是当前状态。act 的 check=true 返回 would_phase。正式提交后用 read 的 ref=events 查每一步的 from、to 和实际 values。可配合 since 取增量。

## 校验、试跑和选版

RUN 为安装包的 run，NAME 原样取 RUN architectures 列表中的 qualified_name，VERSION 取最近一次查到的 version。以下管理命令使用 CLI。候选由宿主写成 JSON 对象，--definition - 从标准输入读取该对象。

1. 仅查原文和提取契约用 `RUN compile NAME`。准备好包含 goal 的完整定义后，一起传版本和定义。用 `RUN compile NAME --version VERSION --definition - --check < candidate.json` 静态校验字段、状态图和 Python 语法，检查结果含 trust_status。核对原文、规则和代码，按[作者指南](authoring.md)授权外部代码。
2. 去掉 --check 登记候选，按需加 --model MODEL 记录实际模型。RUN definitions NAME 列出候选，--ref ID 查详情，--diff ID1 ID2 比较。ID 取 definition_id。
3. 用 `RUN start --json '{"name":"NAME","definition_id":"ID","inputs":{},"trial":true}'` 在隔离目录试跑，inputs 按表单填写。验证关键拒绝、纠错和成功路径。RUN trials 列举，--remove 试跑实例号 清理。试跑可跨项目接续。
4. 对照原文和 rules 核实各分支，尤其检查退回后的目标状态、重做条件和复用数据。语义核对通过后用 RUN definitions NAME --select ID --expected-revision REV 选版，REV 取 definitions 清单的 revision。正式 start 重新填本次委托。按需用 --export ID --output DIR 导出 DEFINITION.json，覆盖时提供 --overwrite OLD_ID。

新实例依次采用显式定义、选定版、精选版或原文。原文、程序、资料或依赖改变后重新编译并核对授权。既有实例固定启动时的完整快照。

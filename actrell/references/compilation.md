# 从架构原文到可运行版本

## 选择来源

生成定义时查[架构设计](../skills/actrell-design/SKILL.md)，按全部能力逐条核对原文。项目内直接编写的声明按[项目架构](cli.md#项目架构)使用下方声明语法，省去独立原文、候选登记和选版。以下编译步骤适用于有 ARCHITECTURE.md 的架构包。

用 `RUN start --json '{"name":"user/名称"}'` 查 version 和启动表单，read 带 name 和 ref=original 查原文。项目已绑定时直接 start {}。首次遇到原文，宿主逐条判断需要哪种实现。同一份架构可以组合使用三种方式。

- 理解和判断交给宿主模型。用 goal、rules 表达整体目标与原则，某一步有明确的判断问题时写入 intelligence。纯文字架构可由宿主轻量编译、核对和选版后办理原委托。
- 固定的字段、先后顺序、分支、循环与封存条件提取为声明。
- 跨字段计算、动态操作和持久化业务数据由宿主按需在架构目录生成 [Python 扩展](authoring.md)。先用 RUN architectures NAME 查路径，保留用户原文和已有实现。只读库在个人 architectures 下另建副本。写完后重新取内容版本。

## 声明

以下 JSON 可直接作为 compile 的定义参数。导出后位于 DEFINITION.json 的 definition 内。inputs 和 finish 各为[字段规格](contracts.md)。settings 存可复用配置。具体委托只填在启动实参中。

例如原文要求“先送审，退回可修改，核准后才能交付”。

~~~json
{
  "goal": "完成审稿",
  "rules": ["按读者需求审稿，退回时说明理由。"],
  "records": false,
  "intelligence": {
    "退回": {"purpose": "哪些结论缺少依据，作者需要补什么？"},
    "核准": {"purpose": "稿件里的结论有依据吗？", "criteria": ["对照读者需求检查是否答全。"]}
  },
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

送审后，回执的 actions 同时给出退回和核准的判断问题。宿主读稿、核对依据，选择退回并填写理由，或选择核准。换会话时用 ref=events 找到最近一次送审的稿件。内核按所选操作校验字段和状态转换，稿件质量由宿主判断。[智能行为](authoring.md#智能行为)

flow 可选。initial、to 均指向 states 中的状态名。状态必须可达，有可用操作或 can_finish=true。每个操作的 to 必填，指向当前状态即循环。fields 默认空对象。操作名保留 record、finish、retry。通用笔记 record 默认独立开放，严格流程设 records=false。can_finish 默认 false，可与继续办理的操作共存，整个架构也可持续运行。顶层 finish 只规定最终封存表单，默认填 result。

诊断 flow.no_finish_path 列出无法到达封存阶段的状态和入口操作。核对是否需要持续运行，或补上退回后的再办路径。finish.source_gap 对应可能缺少原值的交付字段，participation.source_gap 指出可能先抵达需要前置署名的操作，participation.cycle 表示互相等待的署名链。path 是从起点到受影响操作的一条最短结构路径，环诊断给出循环。程序动态约束和业务意义由核对者结合试跑验证。参与者约束见[署名与领取](participation.md)，交付沿用已核准的字段见[数据契约](contracts.md)。

回执 phase 是当前状态。act 的 check=true 返回 would_phase。正式提交后用 read 的 ref=events 查每一步的 from、to 和实际 values。可配合 since 取增量。

## 校验、试跑和选版

RUN 见[命令手册](cli.md)，NAME 原样取 RUN architectures 列表中的 qualified_name，VERSION 取最近一次查到的 version。以下管理命令使用 CLI。候选由宿主写成 JSON 对象，--definition - 从标准输入读取该对象。

1. 仅查原文和提取契约用 `RUN compile NAME`。准备好包含 goal 的完整定义后，一起传版本和定义。用 `RUN compile NAME --version VERSION --definition - --check < candidate.json` 静态校验字段、状态图和 Python 语法，检查结果含 trust_status。核对原文、规则和代码，按[作者指南](authoring.md)授权外部代码。
2. 去掉 --check 登记候选，按需加 --model MODEL 记录实际模型。RUN definitions NAME 列出候选，--ref ID 查详情，--diff ID1 ID2 比较。ID 取 definition_id。
3. 用 `RUN start --json '{"name":"NAME","definition_id":"ID","inputs":{},"trial":true}'` 在隔离目录试跑，inputs 按表单填写。验证关键拒绝、纠错和成功路径。RUN trials 列举，--remove 试跑实例号 清理。试跑可跨项目接续。
4. 反推者只读 `RUN definitions NAME --behavior ID`、业务材料和对应试跑回执。用 `RUN start --json '{"name":"NAME","definition_id":"ID","trial":true}'` 取表单，加 inputs 启动。观察不同选择、拒绝和恢复，先独立写出使命、规则、自由度、例外和交付方式，再由核对者与原文双向对照。静态视图省略原文引句和核对记录。涉及程序的动态操作以试跑为准。
5. 用 `RUN definitions NAME --review ID --report - < report.json` 提交核对。通过后 `RUN definitions NAME --select ID --expected-revision REV` 选版，REV 取 definitions 清单的 revision。正式 start 重新填本次委托。可用 `--export ID --output DIR` 导出定义、审核历史和可选指引，覆盖时提供 --overwrite OLD_ID。

## 从执行材料还原原文

`RUN definitions <名称> --reconstruct <ID>` 读取指定候选，返回执行声明、同一内容版本的 Python 源码与定义号。它允许独立核对者在没有原文和历史报告的情况下，先写出一份 ARCHITECTURE.md。[双向核对步骤](../skills/actrell-compile/SKILL.md#双向核对)

核对者随后用原文的每条要求查实现证据，再用反推出来的每条限制查原文依据。记录漏表达、过度约束和无法确定的地方。反推稿留在单独目录，修改源包会产生新版本。

## 业务可用性

--behavior 返回 usability 的核对问题与成本项目。检查业务覆盖、内部封装、状态完整性、自由度和交互独立性。对照原文尝试替代路径，检查缺少材料、否定、待核实、已核实和失效的区别。试跑只给宿主业务委托和原始材料，检查能否仅通过公开能力办理。trials[].maintenance_writes 单列精确维护写入次数，performed 只统计公开操作。

程序或 flow 候选通过核对时，至少引用一次零维护写入的试跑，在报告中加入如下 usability 对象。轻量纯文字核对可省略。保留尚有差异的报告时可以先记录发现。登记、导出和加载使用同一要求。

~~~json
{"usability":{"completeness":"已覆盖退回与通过","encapsulation":"审核人只作业务判断","states":"待审与否决可区分","freedom":"可退回重写","independence":"审核规则仅涉及稿件和审核意见","cost":{"calls":5,"mistakes":0,"rejections":1,"receipt_chars":2080,"extra_reads":0}}}
~~~

cost 记录实际运行调用、误填、拒绝、累计回执字符和额外阅读次数。可得时另记 uncached_input（未缓存输入 token）。这些由验收宿主计量，核对命令校验结构、版本和试跑归属。业务语义由核对者判断。

## 核对记录

编译可另带 --checklist，Python 用 checklist 参数。底稿的 basis 逐条引用原文连续片段，gaps 保存未落实项。初次可省略，后续省略沿用已有底稿。改动底稿会在 reviews 历史追加待核记录。未决项可先登记差异，补齐后重新编译提交最新底稿并审核。

~~~json
{"basis":["先送审，退回可修改，核准后才能交付"],"gaps":[]}
~~~

本地历史位于 ACTRELL_HOME/definitions/9.5/<architecture_version>/reviews/<definition_id>.json。发布包使用 reviews/<definition_id>.json，各条按 architecture_version 和 definition_id 核对。相同定义可以配不同原文和程序，试跑也须匹配架构名与版本。发布先写审核历史和可选[指引](guidance.md)，最后原子替换 DEFINITION.json。安装时通过架构发现核验这组文件。损坏或错配时查 diagnostics，重新发布匹配的版本。

--behavior 返回 trial_start，原样作为 start 参数获取该候选的试跑表单，再在同一对象加入 inputs 启动。trials[].performed 列出每个现存试跑实际提交过的操作，untested_intelligence 列出尚未提交过的静态智能操作。列表会随试跑清理改变，历史核对保存当时引用的试跑摘要。只看到拒绝或提前终止路径时，还要实际验证原文允许的成功路径。

~~~json
{"mode":"self","reconstruction":"必须先审核。可退回起草，核准才可交付。","checks":[{"source":"先送审，退回可修改，核准后才能交付","implementation":"flow.states","scenario":"退回后直接交付，再送审通过","result":"首次拒绝，重审通过后交付"}],"differences":[],"corrections":["退回目标改为起草"],"trials":["t-实际试跑编号"]}
~~~

- reconstruction 写反推描述。mode 可填 self 或 blind，blind 表示反推时使用未见原文的新上下文。checks 逐项写原文连续片段、实现位置、场景和观察，每条 basis 需要整体出现在至少一个 source 中，长句可原样复制。
- differences 列仍有的遗漏、曲解、过度约束或新增义务，发现问题也要保存。corrections 写已修正事项。trials 填该候选的试跑实例号，程序或 flow 通过前至少提供一次，纯文字可省略。宿主负责语义判断，命令核实引用、版本与试跑身份，保存当时的修订和结果摘要。用 --ref ID 查看历次核对。
- 最新核对 approved=true 才能选版、正式启动和导出。待修订版本可继续 trial 和 check。新实例依次采用显式定义、选定版、随包版。原文、程序、资料或依赖改变后重新编译并核对授权。既有实例按启动快照接续。

---
name: actrell-compile
description: 把含独立原文的 Actrell 架构包编译成候选定义，验证内容版本、试跑、反推、登记核对、选版和导出。
---

# 架构包生命周期

先保留触发本次编译的委托与实参。生成候选时查[架构设计](../actrell-design/SKILL.md)，逐项核对全部能力，包括交给模型判断的问题、程序必须校验的条件和允许的例外。以下流程适用于有 ARCHITECTURE.md 的包。普通项目方法按[项目声明](../actrell-design/SKILL.md#当场生成)办理。

## 定义与依赖

取[管理接口](../actrell-cli/commands.md)返回的 qualified_name 和 version。架构名定位库与目录，version 锁定原文、程序、资料及依赖。definition_id 定位当前版本下的候选。definitions 清单的 revision 是选版历史修订。试跑凭 trial_id 引用。

候选和报告已存成文件时，用标准输入传入。登记候选用 RUN compile <架构名> --version <内容版本> --definition - < "<候选文件>"，预演加 --check。命令选项见[管理接口](../actrell-cli/commands.md)。

底稿通过独立参数提交，例如 `RUN compile NAME --version VERSION --definition - --checklist '{"basis":["原文连续片段"],"gaps":[]}' < candidate.json`。省略沿用已有底稿。修改底稿后重新审核，gaps 须在通过前清空。解释与示例按 guidance_path 写入[指引](../../references/guidance.md)。

## 状态转换

| 当前条件 | 操作 | 通过条件或去向 |
| --- | --- | --- |
| 只有包名 | compile 查原文、fields、候选和授权状态 | 已核对且适用的候选可复用 |
| 需要编译 | 按[设计映射](../actrell-design/SKILL.md#逐项映射)写完整定义，按需另备 --checklist | 底稿存在待核项时先试跑核验，需动态行为则[开发程序](../actrell-develop/SKILL.md) |
| 内容确定 | 按新 version 做 compile --check | 校验结构、流程及语法，核对 diagnostics 和 trust_status |
| 外部程序待授权 | 核对代码与依赖，由有权者按全名和版本 trust | 当前版本获准执行。代码在运行进程内执行 |
| 可登记 | compile 提交同一版本和定义，去掉 --check | 记录 definition_id。--definition 接收定义本身 |
| 已登记 | definitions --behavior 取 behavior、trial_start | 将 trial_start 交给试跑者 |
| 可试跑 | [start](../actrell-protocol/SKILL.md#按意图选请求) 先用 trial_start 取表单，再合入 inputs 创建 | 用公开操作走完成功、拒绝、改道与恢复，保留试跑号及计量 |
| 已核对 | definitions --review 提交下方报告 | approved=true 才能选用。差异未清先修正并重新验证 |
| 可选版 | 取最新选版修订后 definitions --select | 核对返回的 definition_id 和修订，再查清单的 selected，按原委托重新正式启动，或 --export 发布 DEFINITION.json、reviews 和可选 guidance |

改原文、代码、资料或依赖后重新取版本，核对授权与候选。选版冲突先比较当前选择。改声明后核对新 definition_id。试跑材料与正式实参分别提交。

## 双向核对

从原文到实现，逐条为义务、例外、可选路径找对应的声明或代码。反向核对有两种独立材料可选。

- 体验实际行为。只发 --behavior 的行为视图、试跑入口和业务材料。
- 从实现反推。--reconstruct 输出候选的 definition、files 和 definition_id。向新上下文提供其中的声明与 Python 源码，隔离原文、basis、历史报告和试跑答案。请它在独立目录写一份 ARCHITECTURE.md，列出推断依据与无法确定之处。

保留首稿，再公开原文。核对原文中未能反推的要求、实现额外强制的规则、同一要求是否仍允许全部合法路径。以具体反例或试跑区分实现偏差与描述歧义。把结论和依据写入报告，保留原文供作者决定如何修正。

## 核对报告

--report 接收下列对象。数字 0 是整数占位，按实测替换。mode 取 self 或 blind。blind 由未见原文的独立上下文先根据公开行为或执行材料反推，再与原文比较。

~~~json
{
  "mode":"<核对方式>","reconstruction":"<反推的使命与合法路径>",
  "checks":[{"source":"<原文连续片段>","implementation":"<实现位置>","scenario":"<验证场景>","result":"<观察结果>"}],
  "differences":[],"corrections":[],"trials":["<试跑号>"],
  "usability":{
    "completeness":"<业务覆盖>","encapsulation":"<内部结构封装>","states":"<可区分状态>",
    "freedom":"<替代路径>","independence":"<与接入方式的独立性>",
    "cost":{"calls":0,"mistakes":0,"rejections":0,"receipt_chars":0,"extra_reads":0}
  }
}
~~~

- checks 至少一条，每段 basis 必须完整出现在某条 source 中。differences 逐条填未解差异，空数组表示已核对通过。corrections 记录已修正事项。
- 含程序或 flow 的通过报告需要 usability，trials 引用同候选的实际试跑，至少一项 maintenance_writes=0。纯文字可省 usability 和 trials。核对 performed、untested_intelligence 以及动态操作覆盖。
- cost 依次记录调用、误填、拒绝、回执字符及额外读取。可另记 uncached_input。试跑 calls 为正，rejections 至多等于 calls。[核对与导出](../../references/compilation.md#核对记录)

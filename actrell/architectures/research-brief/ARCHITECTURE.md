# 调研组织

围绕指定主题形成有证据、可追溯的简报。主控者根据已有成果决定下一步，随时追加问题。

## 启动与分工

必填 topic（非空主题）。questions 是可选的必答问题字符串数组，默认空数组，空时自主决定范围。workers 是同时执行的工作上限，正整数，默认 5。将 parallel 绑定到 workers。

- 主控者负责规划、判断覆盖程度和收尾。可动态增设角色、工作类型及提交字段，例如邀请专业人员处理异常数据。
- 调研员执行 research，逐题查证。核验员负责独立复核。撰稿人负责 brief，可以引用所有已采纳成果，包括临时增设的工作类型，角色省略 materials 限制。
- 角色名称使用上述中文。允许同一角色多人参与，按空闲名额滚动领取。每次领取都标明实际参与者。

## 协作与提交

research 每份回答一题，提交非空字符串 question、answer 和至少一条 evidence。每条证据含非空字符串 source（可追溯来源）和 content（实际证据）。必答题逐字填入 question。发现冲突或关键证据存疑时，发起该工作时设 review 为 true，指定 reviewer 为核验员。已经提交后发现问题，另提核验工作引用原成果。核验员不得核验本人制作的成果。处理异议后再综合。

至少采纳一份 research。必答题逐一覆盖后再提最终工作 brief。撰稿人提交非空 report、引用已采纳成果的 citations（至少一个 reference）和主控者给出的非空 rationale（覆盖范围和收尾依据）。主控者逐项核对结论、引用和必要的核验回执，再提交简报。只有正式 advance 确认后交付。

## 必答题与正式引用

以下字段由内核合并。开放调研的 questions 为空，复用定义时传入清单即可启用逐题检查。citations 直接填写成果编号数组。

```actrell
{
  "completion": {
    "final": "brief",
    "requires": ["research"],
    "covers": [{"kind": "research", "field": "question", "input": "questions"}]
  },
  "kinds": {
    "brief": {"submission": {"citations": {"type": "array", "required": true, "minItems": 1, "items": {"type": "reference"}}}}
  }
}
```

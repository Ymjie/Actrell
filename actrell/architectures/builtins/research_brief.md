# research-brief 1.0

围绕主题自主调研，按需覆盖必答问题，引用可追溯证据交付简报。

模块 `actrell.architectures.builtins.research_brief`

启动 `initial_state(topic: str, workers: int = 5, questions: list[str] | None = None)`

主控自主决定调研方向。提出 research 工作时可用 inputs.question 选择必答题编号，通过 materials 引用已有成果，按需扩展提交字段或要求复核。只登记真实来源。核对覆盖范围后单独提出 brief 工作，交付简报并说明收尾依据。

原子依赖 无。完整架构依赖 无。

按 workers 补位。receive 保存已通过的调研和证据引用。completion 只采纳已核对覆盖的简报。

- 参数 `topic` 调研主题

- 参数 `workers` 同时在做的调研工作上限

- 参数 `questions` 可选的必答问题清单，省略时由主控决定覆盖范围

## 使用边界

启动传 topic，可选 workers 和 questions。只提供主题时由主控自主规划。指定清单时使用 context.questions 中的 Q 编号关联回答；每个必答题至少有一份有效调研。按 workers 滚动开放已提议的工作。

调研提议示例为 `{"kind":"research","objective":"核对三年的收入","inputs":{"question":"Q1"},"submission":{"amounts":{"type":"array","items":{"type":"number"},"minItems":3}}}`。开放式调研省略 question。结论填 conclusion，evidence 为至少一条含 source 和 content 的对象，可追加自定义字段。需复核时传 review=true，按实际参与者记名。可通过 materials 引用前序成果设计补充工作。

调研全部结清并覆盖必答题后，主控决定是否提议 brief。提交 report、收尾判断 basis 和调研成果 references。引用应逐题覆盖。正式推进返回最终简报。证据真实性、语义充分性和收尾判断由实际参与者核验。

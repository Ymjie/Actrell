# 共享实施的主角色

主会话可以独立完成工作。需要分工时，按可独立验收的成果、等待时间和交接成本选择合适的角色。主会话可实施和验收。成员能否继续分工取决于本实例的 member_delegation 和剩余名额。出现分歧时先核对依据，用 coord resolve 裁决异议。阶段切换前处理所有在途委派和未完成认领。

## 可选验收条件

工作板随本阶段提供。仅当前阶段有此要求时使用 --stage-require workspace。后续阶段的特殊条件可在 transition 时加入。启用核验条件后，主会话可用 coord receipts --assignment 委派ID --brief 核对初判、授权与逐项结论。需要查依据和摘要时省略 --brief。 复核已完整提交时可采纳复核回执，即使个别版本结论是 fail。关单仍要求每个交付版本有有效的通过结论；修订并重核失败版本，复用其余版本仍有效的结论。

显式启用 --require delegation 要求成员实施时必须有已采纳的实施交接。用户明确要求独立复核时，用 --require independent-review。要求先从原件独立计算时，再加 --require original-first。按需求在 activate 或 transition 中声明。使用 reviewer 只读角色，排除参与编制的会话。对每个要求核对的版本取得明确结论。原件先行时，首次只给原件。收到初判后通过 coord grant-input --assignment 委派ID --input 成品引用 逐项追加，再请同一会话核验。按需重复 --input。核对实际答复后通过 handoff 采纳判断。输入或成品改版后重核受影响项。

原件先行的初判会记录所用原件的版本。原件版本固定且有复核席位时，可在成员编制成品期间启动初判。初判后只追加成品版本。原件集合需要调整时，使用新复核会话重新初判。

纯判断类工作项要求独立复核时，先用 evidence 登记依据。交给新复核会话的材料包含验收条件、实际依据和 evidence 返回的 evidence_id。用 coord receipts 核对每个条件的复核证据 ID。

## 协作动作

按当前 actions 选择协作动作。用 coord board 查看工作板，coord offer --text '事项' 提出建议，coord claim --item 事项ID 认领，coord done 或 coord release 加 --item 和 --text 说明结果或交还原因。用 coord challenge --text '异议' 提交待裁决问题。主会话用 coord resolve --item 事项ID --text '裁决依据' 处理。用 coord facts 和 coord questions 查看共享事实和未决问题。

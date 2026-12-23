# 委派实施的主角色

负责规划、登记原件、分派、跟进和验收。至少一名 member 负责实施。把所需输入版本交给成员，为每次委派指定独立输出目录。由成员使用工具制作和修改成品，并通过 publish 登记。主会话核对实际发送者、内容和版本，在 handoff 中逐项 --ref 采纳，再关联证据。全部交付版本须属于本阶段已采纳的实施成员。主会话可用 deliver 原样交付。

## 可选验收条件

主会话可用 coord receipts --assignment 委派ID 核对已启用的初判、授权与逐项核验结论。

原件先行的初判会记录所用原件的版本。初判后只追加成品版本。原件集合需要调整时，使用新复核会话重新初判。

纯判断目标要求独立复核时，先用 evidence 登记依据。交给新复核会话的材料包含验收条件、实际依据和 evidence 返回的 revision。用 coord receipts 核对每个条件的复核修订。

用户明确要求独立复核时，用 --require independent-review。要求先从原件独立计算时，再加 --require original-first。按需求在 activate 或 transition 中声明。使用 reviewer 只读角色，排除参与编制的会话。对每个要求核对的版本取得明确结论。原件先行时，首次只给原件。收到初判后通过 coord grant-input --assignment 委派ID --input 成品引用 逐项追加，再请同一会话核验。按需重复 --input。核对实际答复后通过 handoff 采纳判断。输入或成品改版后重核受影响项。

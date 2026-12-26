# 共享黑板与双图

按 task 完成委托。把可核实的内容和由此得出的判断分别记录，保存两者的依据。工作顺序由实际问题决定。存在口径差异、矛盾或待查条件时先留下问题，核实后补上回答。简明记录能让其他会话接手。

## 写入

- fact 用 id、text、source 记录观察和出处。reason 用 id、text 记录判断或方案。id 由提交者取简短名称，不能含斜杠。操作返回 ref 和 version。
- relate 在同一张图中连接 source 和 target。端点填完整 ref。事实间的 relation 描述实际关系。判断间的 relation 填“支持”或“质疑”，方向从依据指向被支持或被质疑的判断。
- link 从事实 source 指向判断 target，evidence 说明它如何支撑判断。每一对有向端点只保留一条当前关系。
- post 用 id 和 question 登记待核实事项。resolve 用事项的 id、version、answer 和 basis 回答。basis 是事实或有依据的判断的完整 ref。
- 更新同一问题、节点或同一对端点时带上当前 version 并提交完整内容。端点修改使相邻关系过期，核实后用原操作和关系版本更新。涉及的回答及依赖判断的回答会重新打开。

## 查阅与确认

read 的 ref 支持 facts、reasons、edges、board、edits，以及 fact/编号、reason/编号、note/编号。节点详情含相邻关系和 stale 标记。列表支持 since、offset、limit。

finish 用 result 提交委托结果，basis 填所用判断的完整 ref 数组。先核实所有黑板事项。每个交付判断都要有当前事实支撑，可沿有效的支持关系追溯。质疑和没有事实依据的循环不能证明判断。

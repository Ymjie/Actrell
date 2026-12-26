# 共享黑板与双图

围绕委托反复探索。可以先猜测、先找材料、同时追查几个问题，也可根据反例改变方向。事实、判断和任务随时可追加或修订。每次选择对解决委托最有帮助的工作，已有进展会影响下一轮可见的任务。

## 任务从哪里来

- Planner 自动把 task 登记为黑板主任务 root。每对判断第一次形成质疑时自动登记一项 review- 开头的复核任务。问题跟随实例保存，修订后重新核实。pending 显示尚未回答的前五项，完整列表查 board。
- 模型根据委托和新发现规划具体子任务。用 post 提交 id、question，可用 parent 指向已有任务 id，默认 root。任务可继续拆分。root 和 review- 前缀保留给 Planner。更新提问时保留原父任务。
- Planner 根据当前双图生成 agenda，给出需要重核的关系、缺证的假设、孤立材料和可继续推导的判断。多项事实指向同一判断时，按引用顺序取相邻事实对，若有孤立事实就提出对照建议。核实确有关系才用 relate。摘要取前三项，查 agenda 可翻页。可并行探索、暂缓或放弃这些线索；值得持续追踪的问题用 post 登记。

## 探索和修订

- fact 用 id、text、source 记录观察和出处。reason 用 id、text 记录假设、判断或方案。可反复提交，按需带 task 关联任务 id。新节点默认属于 root。id 自取短名，不能含斜杠。操作返回 ref 和 version。
- relate 连接同图的两个节点。事实间的 relation 写实际关系，判断间填“支持”或“质疑”。source 指向 target，端点使用完整 ref。link 从事实 source 指向判断 target，evidence 写明具体依据。可以先建立假设间关系再寻找证据，也可以先跨图连接再补事实关系。每对有向端点保留一条当前关系。
- 更新问题、节点或同一对端点时带上当前 version。端点修改使相邻关系过期，核实后用原操作和关系版本更新。受影响的回答会重新打开。
- read 的 ref 支持 facts、reasons、edges、board、edits，以及 fact/编号、reason/编号、note/编号。节点详情含相邻关系和 stale 标记，任务详情含关联节点。列表支持 since、offset、limit。agenda、grounded、conclusions、confirmed 按 offset 和 limit 读取当前集合。

## 核实与交付

resolve 用任务 id、version、answer 和 basis 回答。子任务和质疑可引用 grounded 中有依据的判断。root 引用 conclusions 中的结论。有效推导要求至少两项相互关联的事实，其中一项通过 link 支撑中间判断，判断沿一条或多条支持关系指向不同结论。质疑、失效关系、无根循环及绕回起点均无法充当推导。

所有黑板任务均已核实才可封存。finish 用 result 提交委托结果，basis 填 confirmed 中已核实的结论引用数组，须含 root 的依据。核实后仍可继续探索，交付前再查缺口。

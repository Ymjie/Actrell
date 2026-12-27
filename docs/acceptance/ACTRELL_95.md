# Actrell 9.5.0 独立安装与宿主验收

2026-12-27。首轮用 e1dbfd1，最终用 e3b53d9。两次均只归档 actrell/，解压到独立目录。最终归档内 69 个文件逐一比对通过，根目录 actrell.tar.gz 与验收包逐字节一致，SHA-256 为 6cd7ca7da8ec292ef3531c9532b06765056ab289d43260c7d7aca48167cbb4d0。

## 复测方式

~~~sh
git archive --format=tar.gz -o actrell.tar.gz e3b53d9 actrell/
tar -xzf actrell.tar.gz -C <安装目录>
ACTRELL_HOME=<隔离目录> codex --no-daemon -a never exec --ephemeral --skip-git-repo-check -s workspace-write --add-dir <隔离目录> --add-dir <临时目录> -m icompify/deepseek-v4.1-flash -c 'model_reasoning_effort="medium"' --json -c 'notify=[]' --disable hooks --disable plugins --disable apps --disable multi_agent -
~~~

Codex CLI 0.172.0，每个会话使用 icompify/deepseek-v4.1-flash、medium，服务内部路由未独立核实。逐项禁用本机 MCP 服务。各题从空业务项目开始，用 .actrell/config.json 指定后端，.agents/skills/actrell 链接到独立安装。续办使用同一项目和个人目录，启动新会话。宿主使用通用 Skill、公开手册、业务材料和命令回执。原始会话和业务文件留在本机。

## 真实宿主

调用计入查询、管理和试跑。回执按单行 JSON 字符数累计。首个菜单栏按取得首个正式实例视图或续办目标视图时的调用序号和累计字符数计。输入和缓存列取 Codex 终态 usage 的 input_tokens 和 cached_input_tokens，覆盖整个会话。两轮各自生成业务声明，调用路径和阅读材料有差异。

| 项目 | 包 | 调用 | 回执字符 | 首个菜单（次 / 字符） | 输入 token | 缓存输入 token | 拒绝 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 体检余量 File | 首轮 | 9 | 8261 | 3 / 3828 | 199884 | 182272 | 2 次指定误填 |
| 体检余量 File | 最终 | 8 | 8237 | 2 / 3769 | 188560 | 171904 | 2 次指定误填 |
| 灯具签收 SQLite | 首轮 | 22 | 16285 | 6 / 7228 | 883780 | 848256 | 1 |
| LX82 续办 SQLite | 首轮 | 8 | 3776 | 3 / 1402 | 140140 | 128064 | 0 |
| 灯具签收 SQLite | 最终 | 12 | 5835 | 3 / 1861 | 566061 | 537088 | 0 |
| LX82 续办 SQLite | 最终 | 9 | 3674 | 3 / 1369 | 125555 | 113600 | 0 |

### 同一规则的修正尝试

最终包用 read 查 builtin/blackboard，start 创建 i-4ec86006。首个工作视图 3132 字符，含 finish、提交进展和调整方向。一次 act 登记限额 57、已约 23。两次故意用两条记录作“直接”判断，第二次仅修改依据说明。两次拒绝均指向 architecture、board.direct、判断.引用，保留修订 2 的同一视图。首次 566 字符，第二次 713 字符，新增 detail 和局部 example。随后读取 help/board.direct 一次，502 字符。改用“推导”得到 R3，修订 4 正式封存 34 个余量。两轮均未展开 action/。

宿主在最终交付文字里把提示加深归因于依据说明的内容。触发条件由同一视图内的规则和提交指纹决定。跨入口复测中对同一错误原样重发、预演、更改输入和成功重放分别核对了深度。

### 新建与接续

两轮均生成 .actrell/v9.5/architectures/灯具签收.json。首轮修正版紧凑 JSON 为 2120 字符，最终轮为 1880 字符。

- 首轮把选填标记写入字段名 备注?，回执显示 备注??，漏填被 field.required 拒绝。宿主改成 required=false，重新开单，原实例停在修订 1。另做一次隔离试跑并清理。最终包已在架构检查时提示 design.literal_question，回归确认合法问号字段可继续使用。
- 最终轮首次启动的视图 680 字符。初稿把照片设为退回复点的前提。登记 17 盏以后，宿主从菜单发现没有退回操作，修改声明，允许先退回。查阅管理接口时曾误查 references/commands.md，随后找到 skills/actrell-cli/commands.md。原实例 i-0a586fee 保留在修订 2。第 6 次调用取得修正版实例 i-bd944855 的工作视图，累计 3604 字符。登记、退回、重登 16 盏、留待补证后读取当前视图和 delivery_sources。
- 两轮续办都由新会话根据 LX82 查清单并辨别两个实例。最终轮读取两份 records 和目标 events，确认复点结果后补交照片说明、验收、封存。材料为委托给出的文字确认，宿主把它表述成亲眼查验照片。验收核实了流程与原值沿用，未做图像识别。两轮均在修订 8 完成，单号来自修订 1，最终数量 16 来自修订 4，判断来自修订 7。重新读取交付并回放均为 compatible。两轮灯具任务均未展开 action/ 或 help/。

## 独立发布与回归

- 按[编译与核对](../../actrell/references/compilation.md)重编三个包。双图黑板三次试跑合计 14 次调用、20458 字符，含一次额外读取。投票试跑 6 次、2789 字符，故意漏掉零票项后修正。调研简报试跑 2 次、849 字符。三个包都核对了四个顶层键、对应审核历史、试跑版本和指引文件。
- File、SQLite 各用独立个人库从“核准后才能交付。”创建核签包。CLI 执行 compile --version VERSION --definition - --checklist JSON --check，登记后验证审核前选版被拒。经 definitions --behavior、试跑、--review、--select、--export，再复制到全新个人库。两端得到相同定义号 d-2763a9c4 开头，试跑各 4 次、881 字符。修改 guidance 后核对 --ref 中的审核历史、旧实例帮助、新实例版本和重放，两端均封存《天问》和《九歌》。
- 独立安装副本旁放置 tests 和 tools。Python 3.10.22、3.11.15、3.12.13、3.13.14、3.14.6、3.15.0rc2 各执行 python -B -m unittest，114 项中 110 项通过、4 项可选依赖跳过。Python 3.12.13 配 MCP 2.4.1 和 cryptography 51.0.1 全部 114 项通过。覆盖多进程并发、提交中断、恢复、重放、试跑、选版、正式交付、审核失配与发布中断。
- 两个后端各用真实 stdio MCP、CLI、Python 交替执行 17 个[协议模板](../../actrell/skills/actrell-protocol/SKILL.md)，交付 T7 和 7，回放 compatible。另对两次 board.direct 拒绝逐字段比对三个入口，核对帮助、修正、重放及封存，连接前后三个工具的描述和签名一致。
- 各环境执行 python -B -m tools.render_references，18 份 Markdown 校验通过。两个后端实跑 README 示例，交付净重 225 克和 N13 毛重 258 克。Ruff E4/E7/E9/F 通过。与 9eff143 比较，通用 Skill 从 1509 字符减至 916，共用协议从 4987 减至 3042，设计 Skill 从 6621 减至 2870。

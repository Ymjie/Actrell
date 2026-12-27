# 运行命令

RUN 代表 python3 /安装目录/actrell/__main__.py，在 POSIX Shell 中也可以直接执行 /安装目录/actrell/run。在业务目录执行，或把 --project 目录放在子命令前。read、start、act 都接收一份完整的 UTF-8 JSON 参数对象，与[原生工具](tools.md)共用字段。

按[共用请求表](../skills/actrell-protocol/SKILL.md#按意图选请求)选命令与对象。成功读标准输出，拒绝读标准错误的 JSON。跨入口接续时沿用项目、实例号、本人凭据目录和最新视图。[接续与恢复](recovery.md)

## 点名已做好的架构

仅传 name 给 start 查询表单，加 inputs 新建实例。完整名称优先于项目配置，短名跨库重名时按 architecture.ambiguous 的 choices 核对。read 按 name 筛选正式实例。已移走的架构用完整名称查实例快照。

## 项目架构

生成或修订时查[架构设计](../skills/actrell-design/SKILL.md)。`RUN read --json '{"ref":"authoring"}'` 在 detail 中返回同一份说明，directory 指向当前项目架构目录。refs 列出公开手册，单独传入键名即可取正文。例如用 `RUN read --json '{"ref":"protocol"}'` 查请求模板。

项目方法直接写入业务项目的 `.actrell/v9.5/architectures/<名称>.json`。文件名对应 project/名称。用宿主文件工具创建目录并写入[声明](../skills/actrell-design/SKILL.md#当场生成)。架构文件只保存方法，材料在 start 的 inputs 中传入。

- read 的 ref=architectures 逐页列出项目及其他库的架构。可按名称、目标、操作名或字段名做文本检索。返回的 directory 是项目架构目录。
- read 用 name 和 ref=architecture 查看表单、版本、主要操作、[指引路径](guidance.md)与诊断，成功检查当前项目文件时按内容版本归档。ref=definition 取得完整声明。只做方法时到此结束。
- start 省略 inputs 查表单，未绑定时 start {} 给出文件位置与最多八个项目摘要。传 inputs 创建实例，version 可锁定文件内容。check=true 只预演。trial=true 创建个人目录中的隔离试跑。
- 按名检查项目文件（read 的 architecture 或 RUN architectures project/名称）和正式启动时的有效内容归档到 .actrell/v9.5/history/。扫描目录、比较、回放和预演都按需读取文件。修改后新实例使用新内容，已启动实例保留原快照。
- 协作时各自写候选，用 `RUN architectures project/<目标> --replace project/<候选> --version <目标所见版本>` 做受锁保护的原子替换。直接编辑的冲突由宿主文件工具管理。跨项目复用可以主动复制架构文件。

## 查询与回放

按[请求表](../skills/actrell-protocol/SKILL.md#检查与演化)使用 versions、diff、usage、replay。版本列表只列已归档的有效内容。diff 从左到右按字段展开，before 为旧值，after 为新值，new_required_inputs 列出新增必填项。

usage 按版本和定义号汇总正式实例。steps 为每件业务步骤数的频数表，含封存。controls 单列领取、释放与转交，participants 统计有提交记录的主体。revisits 是重复进入各状态的次数。sources 列出实际交付来源。只按已提交事件计算，维护另行处理。

replay 依次核对启动实参、实际操作、字段、已登记主体与领取事实、来源及封存结果。compatible 表示历史路径可办理，在办实例只覆盖已走步骤。incompatible 标出首次差异所在修订 at。insufficient 表示记录被覆盖、运行依赖动态程序或证据不足。回放只在内存中检查声明，历史署名只作为既有事实。对照后由宿主判断是否采用新版本。

## 架构包试跑与盲测

取得 definitions NAME --behavior ID 的 trial_start 后，把整个对象原样传给 start 取表单。再在同一对象加入 inputs，保留 name、definition_id、trial=true。这样即使项目尚未绑定架构，也能准确试跑指定候选。查看结果用 read，继续试跑用 act。反推者根据实际行为写出自己的理解，再由核对者查阅原文。[试跑与选版](compilation.md)

## 宿主管理

管理命令直接传参数。例如用 `RUN config` 查当前项目绑定，用 `RUN architectures` 列出架构。架构名取回执中的 qualified_name，如 user/editor，斜杠后是架构目录名。

- 项目 .actrell/config.json 可写 {"architecture":"user/名称"}。可绑定 project/名称，或显式指定 builtin/blackboard 体验复杂参考实现。`RUN start --json '{"name":"库名/名称"}'` 获取启动表单，read 带 name 和 ref=original 查原文。编译及选版见[编译手册](compilation.md)。
- RUN instances 和 RUN trials 提供含版本与来源的清单。外部代码的授权见[作者指南](authoring.md)。

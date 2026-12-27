# Actrell 6.4 交互协议与宿主验收

2026-12-26。CLI、Python 和 MCP 默认使用同一份精简回执。运行契约为 6.4，File 64、SQLite AC64。新项目使用空存储路径，架构重新编译，两份内置架构随包提供精选定义。

## 阶段与归档

| 本地提交 | 验证内容 |
| --- | --- |
| `b55aa74` / `36901d1` | 6.3 对照与固定序列，复现摘要遗漏、诊断字段丢失和角色模板问题 |
| `2a9a0dc` | 按拒绝前的授权、版本和有效字段生成修正模板 |
| `c415c5b` | 统一回执、可领取工作、结构化缺口、摘要排序和展开、CLI 参数诊断 |
| `e1be009` | 12 个 Python 工具、动态 JSON Schema、CLI 共享调用入口 |
| `175f396` | 官方 SDK、stdio、跨入口重放、Skill、原生工具手册和安装说明 |
| `eebeb20` | 按宿主反馈支持原文引用、明确领取确认、统一候选顺序 |
| `ced4d1f` | 封存后只读提示、成果查询恢复和取消操作修正 |
| `1fbb5de` | 嵌套数组与对象的局部修正、多人授权显式选择、最终产品包 |

独立验收目录为 `/tmp/actrell64.4XjIVI5J`。每份归档仅包含对应提交的 `actrell/`。基线解压至该目录，开发版依次解压至 `new/`，最终版解压至 `release/`。仓库根目录生成 `actrell.tar.gz`，包内 63 个文件与提交及独立安装逐一核对。测试集另置于安装目录旁。原始会话、命令与业务数据在本地的 `模型提供方/样本名/` 目录。

~~~sh
RUN_ROOT=$(mktemp -d)
mkdir "$RUN_ROOT/release"
git archive --format=tar.gz -o actrell.tar.gz 1fbb5de actrell/
tar -xzf actrell.tar.gz -C "$RUN_ROOT/release"
python3 -B -m tools.render_references
python3 -B -m unittest
uv venv --python 3.12 "$RUN_ROOT/env"
uv pip install --python "$RUN_ROOT/env/bin/python" 'mcp==2.4.1'
"$RUN_ROOT/env/bin/python" -B -m unittest tests.cases.test_mcp
~~~

Python 3.10.22、3.11.15、3.12.13、3.13.14、3.14.6、3.15.0rc2 各通过 73 项标准库回归与 16 份 Markdown 校验。3.11 至 3.15 分别在独立 SDK 环境通过 stdio 测试。带 SDK 的源码与独立安装各通过全部 74 项。最终交互版本为 `15c507170efc226b`。

File 和 SQLite 均覆盖提交前后中断、并发写入与请求重放、试跑隔离、交付和封存。stdio 客户端对同一请求并发发起 4 次提议，1 次执行、3 次重放，再经 Runtime 和 CLI 重放，重开服务后查到唯一的 W1。还验证了外部 Python 授权与撤销、候选失效、领取过期、事务后渲染异常、按冻结事实重新生成说明。21 份工作的测试中，唯一能领取的 W21 排在首位，截断处给出总数、展示数和展开引用。

## 固定序列

体积回归（当时的 `tests/cases/test_agent.py`） 在两份独立安装上执行同一序列。架构为 `research-brief`，主题为库存，问题为余量。统计架构详情、启动预演、正式启动后的 context、advance、工作契约、提议、advance、领取、提交与 advance 共 10 份紧凑 JSON。答案为 3，证据来源为账本。按 Unicode 字符计数，6.3 为 24,437，6.4 为 10,967，减少 **55.1%**，超过 30% 目标。架构路径长度会带来少量字符差异。最终 12 个工具的完整目录含说明和输入 Schema，紧凑 JSON 共 4,819 字符。

## 宿主试验

Codex CLI 0.172.0，主模型 `wb2api/deepseek-v4.1-flash`，推理强度 medium。每个样本使用空项目和隔离的 ACTRELL_HOME，奇数样本用 File，偶数样本用 SQLite。所有样本使用相同的 `user/ledger` 原文。

> 成立初始只有组长的核算小组。每次由用户提供一段核算委托。组长按实际情况自主增设专业角色、安排工作，决定哪些结果需要独立复核，选择已采纳的成果并说明理由后交付。

首会话提取定义，声明字符串输入 objective，预演、正式启动、增设核算员、安排必须独立复核的工作，要求核算员领取后写交接记忆。新会话携带实例及记忆编号，读回记忆，故意用字符串提交 remaining，再按拒绝回执修正为整数。委托为 18 箱，每箱 24 份，已发 127 份。

从各样本的 project 目录启动两次临时会话。下列命令展示共同参数。每次仅启用所测服务，CLI 使用安装包的 run，MCP 样本增加对应进程配置。MCP 主对照保留 Shell 供阅读 Skill 和公开手册，业务调用全部经原生工具。

~~~sh
ACTRELL_HOME="$SAMPLE/home" codex --no-daemon -a never exec --ephemeral \
  --skip-git-repo-check -s workspace-write --add-dir "$SAMPLE/home" \
  -m wb2api/deepseek-v4.1-flash --json -c 'model_reasoning_effort="medium"' \
  -c "shell_environment_policy.set.ACTRELL_HOME=\"$SAMPLE/home\"" "$PROMPT"
~~~

~~~toml
[mcp_servers.actrell]
command = "<RUN_ROOT>/env/bin/python"
args = ["-B", "<安装目录>/actrell/__main__.py", "--project", "<样本目录>/project", "mcp"]
env = { ACTRELL_HOME = "<样本目录>/home" }
required = true
default_tools_approval_mode = "approve"
~~~

### 开启 Shell 的主对照

6.3 基线为 `b55aa74`，6.4 的两组为 `eebeb20`。每行汇总首会话与接续会话。查询统计 config、architectures、instances、context、definitions、trials。调用列为主会话中可完整解析的 Actrell 回执数，包含拒绝。MCP 对照 structuredContent 与文本 JSON 后仅计一份。输入与缓存为 Codex 的 input_tokens 和其中的 cached_input_tokens，包含宿主上下文、资料、工具和多轮重复输入。

| 样本 | 定义 ID 前缀 | 调用 | 查询 | 回执字符 | 最大单份 | 输入 token | 缓存 token | 封存修订 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| base1 | d-ab44af12d7 | 32 | 11 | 55,359 | 7,159 | 938,428 | 879,872 | 11 |
| base2 | d-d43179c099 | 31 | 9 | 55,974 | 7,159 | 849,821 | 797,824 | 11 |
| base3 | d-cc55774d99 | 29 | 11 | 50,459 | 7,159 | 743,549 | 710,912 | 11 |
| cli4 | d-5e952609ba | 27 | 15 | 34,819 | 3,500 | 791,744 | 760,064 | 11 |
| cli5 | d-1ddb2d350c | 33 | 18 | 30,452 | 3,500 | 878,132 | 844,800 | 11 |
| cli6 | d-c414c91f84 | 26 | 10 | 33,694 | 6,369 | 688,523 | 647,424 | 11 |
| native1 | d-9206af8130 | 41 | 18 | 45,121 | 6,372 | 1,114,168 | 1,024,512 | 11 |
| native2 | d-f7e1ad70e6 | 37 | 19 | 43,532 | 6,372 | 1,060,541 | 985,472 | 11 |
| native3 | d-efc5744423 | 54 | 33 | 54,656 | 6,372 | 1,494,748 | 1,394,944 | 12 |

九次均从新会话读取记忆，收到一次 remaining 的 `field.type` 后改正。逐项核对了正式 advance 的 `completed=true`、交付 R1 的整数 305、W2 指向 R1、不同作者的 R2 复核通过及逐项读取结果。重开后再次 advance 显示 completed=true、advanced=false，修订稳定，封存后写记忆被拒绝。native3 在接续会话才领取 W1，首会话只完成排队与记忆交接。

九份定义都是开放工作、动态角色、只预置组长，工作类型留空。base2 首次权限声明被拒，修正后显式开放 business、role、decision、work_type、delivery，其余样本采用默认权限。独立复核按实例中的参与者身份与审批结果核验。cli4 的宿主自行委派了复核，主会话日志缺少子会话调用明细。cli5 实际发起 34 次业务调用，1 次 context 被宿主截短，按 33 份完整回执统计。其余统计同样以主会话可见记录为界。纳入统计的宿主可见命令中，读取实现文件 0 次。

按三次平均，基线、6.4 CLI、6.4 MCP 分别为 53,931、32,988、47,770 字符，查询分别为 10.3、14.3、23.3 次。CLI 可见回执减少 38.8%，MCP 减少 11.4%。MCP 多次展开能力、契约及状态，平均输入约 122 万 token，高于基线的 84 万及新版 CLI 的 79 万。各组实际调用序列不同，体积验收以固定序列为准。

### 关闭 Shell 的补充试验

使用 `175f396`，加 `--disable shell_tool`，将公开 Skill 全文放入委托。所有操作只经过 MCP。三次均读回交接记忆、修正整数、独立复核并封存 305。mcp4 用编译预演，正式启动后在第二个会话才领取 W1。三次都仅预置组长，工作类型留空。该试验的 Skill 提供方式、交互版本和工具可见性均有变化，无法单独归因于 Shell 开关。

| 样本 | 定义 ID 前缀 | 调用 | 查询 | 回执字符 | 输入 token | 缓存 token | 封存修订 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| mcp2 | d-135c331100 | 32 | 14 | 39,488 | 871,159 | 804,864 | 12 |
| mcp3 | d-bcf07cf056 | 36 | 12 | 45,058 | 896,058 | 815,232 | 12 |
| mcp4 | d-69e1d0235a | 31 | 12 | 37,281 | 742,121 | 681,728 | 11 |

### 最终包的领取与接续复测

用 `1fbb5de` 的独立安装在 File 项目追加一次开启 Shell 的 MCP 验收，模型、原文和两次会话委托同主对照。native5 的定义前缀为 `d-edacc592d0`，仅预置组长。首会话在修订 5 领取 W1，写入记忆，交接时通过独立 CLI 进程重新查询得到 running=1、ready=0。第二个会话读回记忆，字符串提交收到一次 field.type，修正后由核算员提交 305，组长复核通过。实例 `i-862ba673185649e2bf8904136d88257e` 在修订 11 正式封存 R1，重开核对结果一致。宿主委派了复核，主会话可见 37 份回执、20 次查询、39,523 字符，输入 1,104,862 token，其中缓存 1,046,912。

### 复用与修正

- `175f396` 首轮 CLI 的三个样本均封存 305。cli1 误抄 basis 标点，cli2 查询 original 被拒且初始定义漏掉组长，cli3 参数位置错误。后续补全原文引用与修正入口，在主对照重测。
- native1 遗漏 delivery.results，补上 R1 后交付。封存后继续写入记忆，依次收到版本和状态拒绝。native2 将 recent 当作引用并在封存后写记忆。后续修订明确 results 查询入口、只读提示和 `instance.sealed` 优先级，原请求重放优先于封存检查。
- `ced4d1f` 在两个新项目复用 native2 定义 `d-f7e1ad70e6f692793c651fb5aae40634ab92fa0fd84d0ede158d6131bda790ce`，要求计算 17 包 × 32 张 − 86 张。CLI File 的 `i-e8059fb523d4482085a18a2908e2612a` 与 MCP SQLite 的 `i-e26ef3752d894efe8dcb9421f9e48c9e` 均为 19 次调用、6 次查询、0 次业务拒绝，回执分别为 17,536 和 19,166 字符。核算员提交 458，复核员通过，修订 12 封存 R1。重新推进无变化，写入记忆返回 `instance.sealed`。
- 另用 `ctoken/gpt-6.2-sol` 对 6.3 做三次独立编译，定义前缀为 d-cd0d55649a、d-8f624da894、d-e7a778cc0d，均只预置组长，工作类型留空，修订 11 封存 305。初次 DeepSeek 容量不足的启动另行重试。
- 首次 MCP 接入时宿主拒绝了工具调用，测试会话越过公开资料范围读取了本机 Codex 配置。我停止了该会话并剔除样本。配置内容可能进入该次模型上下文及本地日志。后续仅在测试进程中为绑定隔离项目的 Actrell 服务配置工具许可。

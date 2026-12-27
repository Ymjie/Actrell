# 安装与接入

准备 Python 3.10 或更新版本。CLI、嵌入式 Python 和本地署名使用标准库。选择 SQLite 后端或使用双图黑板时，解释器需提供 `sqlite3`。受信署名另需 `cryptography`，本地 MCP 另需 MCP SDK 2.x。

## 在一个新项目中使用

在本仓库根目录执行下面的 POSIX Shell 命令。示例使用相邻的新目录 `actrell-demo`，把当前提交中的发行包直接安装为项目 Skill。

~~~sh
mkdir -p ../actrell-demo/.agents/skills
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cd ../actrell-demo
.agents/skills/actrell/run read --json '{}'
~~~

空项目的 `instances` 是空列表。从该目录启动 Codex，像平时一样直接说明目标。支持项目级 `.agents/skills` 的宿主会发现通用 Skill，根据任务自行选择是否启用。也可以按宿主约定手动注册 [SKILL.md](../actrell/SKILL.md)。

## 跨会话示例

在刚创建的项目中，任选一种语言完成下面的两轮对话。第二次回到同一目录，开启一个全新会话。

**先把稿件交给 Agent**

> 以后这类技术稿都要先核实数字，核准后才能交付。延迟报告里写着“平均延迟从 200 ms 降至 150 ms，降低了 50%”。帮我审一下，有问题就退回，记下理由，等我改完再继续。

**在同一项目开启新会话**

> 接着审上次那篇延迟报告。我把降幅改成了 25%，请复审，通过后把定稿给我。

第一轮，Agent 应指出 50 ms 是减少的时间，降幅是 25%。第二轮，它应能找回原稿和退回理由，核对后交付修改过的句子。

<details>
<summary>English · Resume a review in a new session</summary>

**First session**

> For all our technical drafts, check the numbers and only deliver approved copy. Please review this sentence from the latency report. “Average latency fell from 200 ms to 150 ms, a 50% drop.” If it’s wrong, send it back, record the reason and wait for my revision.

**Start a new session in the same project**

> Let’s pick up the latency report. I’ve changed the drop to 25%. Please review it again and send me the final copy if it passes.

The first review should explain that latency fell by 50 ms, or 25%. In the new session, the agent should find the draft and the reason it was returned, check the correction and deliver the revised sentence.

</details>

## 在多个项目间共用安装

从仓库根目录制作安装包。下面以全新的 `$HOME/tools/actrell` 为例。已有 `actrell.tar.gz` 时直接执行解压步骤。

~~~sh
git archive --format=tar.gz -o actrell.tar.gz HEAD actrell/
mkdir -p "$HOME/tools"
tar -xzf actrell.tar.gz -C "$HOME/tools"
~~~

支持用户级 Skill 和符号链接的宿主可注册通用入口。在业务项目根目录运行最后一行，核对回执中的 `project`、`home` 和 `storage`。

~~~sh
mkdir -p "$HOME/.agents/skills"
ln -s "$HOME/tools/actrell" "$HOME/.agents/skills/actrell"
"$HOME/tools/actrell/run" --project "$PWD" config
~~~

通用入口会按需引用专项 Skill。若希望在宿主中逐个点名这些 Skill，可再执行下面的命令。

~~~sh
for skill in "$HOME/tools/actrell/skills"/actrell-*; do
  ln -s "$skill" "$HOME/.agents/skills/"
done
~~~

## 选择调用方式

| 接入 | 使用方法 |
| --- | --- |
| CLI | 在业务目录执行 `run`，或用 `python3 -B /安装目录/actrell/__main__.py`。指定项目时将 `--project` 放在子命令前。[命令示例](examples.md) |
| Python | 将安装包的父目录加入模块搜索路径，用 `Runtime(project)` 绑定项目。[嵌入宿主](../actrell/references/tools.md#嵌入-python) · [完整示例](../actrell/references/tools.md#视图与流程工具) |
| MCP | 为 stdio 服务配置解释器、项目绝对路径和个人目录。注册后调用 `actrell_read` 核对项目。[安装和注册](../actrell/references/tools.md#选装本地-mcp) |

三个入口共用 `read`、`start`、`act`。切换入口时沿用同一项目、个人目录和参与者配置，按实例号重新读取。授权、编译、试跑审核和发布由 CLI 或 Python 办理。[运行协议](../actrell/skills/actrell-protocol/SKILL.md) · [管理命令](../actrell/skills/actrell-cli/commands.md)

## 项目与个人目录

- **个人目录**由 `ACTRELL_HOME` 指定，默认是 `~/.actrell`。个人架构库存放在 `architectures/`，其他库可在个人目录的 `config.json` 中登记，例如 `{"libraries":{"company":"/path/to/library"}}`。跨库重名时用 `company/名称`。
- **项目方法**保存在业务目录的 `.actrell/v9.5/architectures/`。需要绑定默认架构时，在 `.actrell/config.json` 中设置 `architecture`，例如 `"project/称重"`。[生成与修订](../actrell/references/cli.md#项目架构)
- **项目数据**包括实例存储和 `.actrell/v9.5/data/` 下按实例号保存的架构数据。迁移时一并备份，保留对应的运行版本和个人目录。

项目的 `.actrell/config.json` 支持以下存储配置。

~~~json
{
  "storage": {
    "backend": "auto",
    "path": ".actrell/v9.5/instances",
    "timeout_ms": 5000
  }
}
~~~

`auto` 沿用已有路径的后端。新路径在支持文件锁和目录同步的 POSIX 环境优先采用 `file`，其他环境采用 `sqlite`。需要指定后端时，在新路径首次使用前设置 `backend`。

## 升级与授权

将新发行包解压到独立目录，切换 Skill 或 MCP 注册位置。已启动的实例按创建时的架构快照运行。使用旧扩展导入路径的在办实例交由原安装接续，新包按[版本记录](CHANGELOG.md)中的扩展接口重新发布。

Python 扩展在运行时进程内执行。外部代码按架构全名和内容版本授权，修改原文、程序、资料或依赖后需重新核对。部署环境负责进程和资料隔离。[作者指南](../actrell/references/authoring.md) · [接续与恢复](../actrell/references/recovery.md)

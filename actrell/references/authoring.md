# 编写和安装架构

在 `~/.actrell/architectures/<名称>/ARCHITECTURE.md` 写下组织规则。目录名就是架构名。一段自然语言即可运行。

> 成立一家初始只有 CEO 的公司。CEO 根据用户给出的创业方向自主组建团队、制定制度、开展业务、调整方向并最终交付成果。

写清哪些事实要核对、谁有权调整组织、哪些条件必须满足。允许探索的部分留给运行中的宿主决定。需要精确计算和跨对象校验时，同目录添加[可选 Python 约束](constraints.md)。参考[调研组织](../architectures/research-brief/ARCHITECTURE.md)和[定额投票](../architectures/quorum-vote/ARCHITECTURE.md)。

## 独立架构库

`RUN` 指本 Skill 的 run。`RUN config` 展示实际用户目录、库与项目存储。`ACTRELL_HOME` 可替换默认用户目录 `~/.actrell`。库根目录下每个架构各占一个子目录。复制目录即可安装，用文件系统或 Git 管理更新与移除。

内置库 builtin 和个人库 user 自动发现。可在用户目录的 config.json 登记多个库。

```json
{"libraries":{"company":"~/work/company-architectures","community":"shared"}}
```

相对路径从用户配置所在目录解析。用 `RUN architectures` 查看诊断，`RUN architectures company/startup` 查看原文和版本。唯一名称可简写。项目目录的 .actrell/config.json 管理该项目的存储。

## 执行授权

查看架构先核对 path、constraints 和 version。Python 在宿主进程中运行。用户明确同意执行该版本后，使用 `RUN trust company/startup --version VERSION`。`RUN trust` 列出本机记录，原文或约束变更后需重新授权。使用 `RUN trust company/startup --version VERSION --revoke` 撤销，包括已移除架构的旧版本。授权绑定限定名称与内容版本，重新编译同一原文可复用授权。架构更新或移除后，可从 `RUN instances` 或 `RUN trials` 核对旧快照的限定名与版本，经用户确认后在原项目用同一授权命令恢复该版本的执行权限。

## 第一次启动

根据 [编译指南](compilation.md) 提取规则和[数据契约](contracts.md)。只有原文时，首次正式启动可同时登记首版。多个业务项目共享选定定义。实例保存启动时的原文、代码和定义快照。编辑架构或更换默认版后，旧实例保留原有语义，执行快照中的外部 Python 仍须有对应版本的授权。

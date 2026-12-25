# 变更记录

## 未发布

- 新增 [independent-consensus](reference/builtins.md#independent-consensus)。两人独立分析，收齐后统一公开。按分歧转入受控讨论和开放交流，发现通信违规后作废受影响的结果并重开。
- 新增 [可选协作组件](reference/collaboration.md) 和 `run_round` 参考调用器，支持按参与者分发材料、核对宿主能力、恢复部分提交和报告通信违规。精简分发包增加 `collaboration.py`。

- 新增 `.trellis/config.json`、`Runtime(config=...)` 和 `config` 命令，支持选择内置架构和设置启动默认值。`architectures.modules` 中的项目模块在首次发现或使用架构时自动注册。
- 通过项目配置选择 File 或 SQLite 存储、数据路径和锁等待时间。SQLite 使用 WAL、独立回执表和项目级事务，支持原生 Windows 的 Python 入口。
- 公开 `Storage` 和 `Transaction` 协议，支持向 Runtime 注入存储对象。POSIX 文件锁和原子替换由文件后端管理。

## 4.0.0

- Python 入口改为 `Runtime`、`Instance`、`ExecutionOptions`、`action` 和 `collect`。架构的 Python 签名和说明直接生成可发现的接口契约。
- 实例格式从 1 开始，新实例写入 `.trellis/instances/`。旧工作项数据保留在 `.trellis/work/`，4.0 使用新实例格式。
- 运行时按实例处理并发、预演、修订校验和请求重放。业务生命周期、验收和参与者字段由架构自行定义。
- 重写 `vote`、`solo`、`delegated-work`、`shared-work`。任务和工作板可以按需记名，成果采用版本化引用，调用者负责实际文件处理。
- 移除旧工作项 API、CLI 和 Codex 宿主集成。新的 [通用 Skill](../SKILL.md) 自带 `run` 命令，自动启动 Runtime，支持架构发现、实例创建与接续、动作执行及自定义模块注册。详见[使用指南](README.md#直接运行命令)。
- Skill 支持 Python 3.10 及以上版本。`run` 优先选择本机解释器，缺少时尝试通过 `uv` 获取。可将[精简包](README.md#通过-agent-使用)安装到用户级 Skill 目录，供多个项目共用。

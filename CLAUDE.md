# Trellis 开发约定

面向框架开发。[使用说明](docs/README.md) · [设计与插件接口](docs/DESIGN.md) · [版本记录](docs/PROGRESS.md)

## 约束

- Python 3.12 标准库，POSIX。目录 `trellis` 本身就是包。外部驱动从 `trellis.plugins` 导入 `Driver`、`read_json` 和 `write_json`。
- 公共 API 3 覆盖 CLI 参数、JSON、退出码、宿主与架构接口。项目配置格式 2，工作项状态格式 3，架构声明结构版本 1。操作只读写当前格式，单独的迁移命令保留旧版原件。API 2 插件按扩展接口的兼容规则装载。
- `cli/` 组装运行时依赖并向适配器请求原生调用建议。`core/` 使用宿主身份、适配器声明和项目限制，提供目标事务、通用授权、版本、交接及恢复。角色、拓扑、人数、额外验收、工作板和共享事实放在架构。业务工具、执行权限、业务调用与重试留给宿主。
- 查询和预检保持只读。提交前检查修订和已读文件身份。架构驱动读取独立的协作事实快照，通过 `self.state` 保存策略状态。核心拥有目标及实例快照的落盘路径。重试可能重新求值，副作用会破坏一致性。

## 分层

只导入更低的层，同包内部除外。新增顶层模块时同步登记到[分层测试](tests/test_layers.py)。

| 层 | 模块 | 职责 |
| --- | --- | --- |
| 0 | `core/` | 目标、阶段、身份、版本、回执、持久化和恢复 |
| 1 | `plugins/` | 驱动接口及供插件使用的 JSON 读写 |
| 2 | `hosts/` | 宿主入口、能力声明、身份报告和原生调用转换 |
| 3 | `cli/` | 参数、发现、配置、插件装配、分发和输出 |

`architectures/` 插件可导入同插件的模块、`trellis.plugins` 和可选的 `trellis.architectures.receipts`。内置架构的角色指南统一放在各自的 `roles/` 下。`hosts/<宿主>/adapter.py` 只依赖标准库，宿主入口脚本通过 `trellis.__main__.run` 接入通用 CLI。成员凭核心签发的接单密钥直接进入目标事务。主会话的原生调用建议由适配器生成。更换全部内置插件后验证接续和验收。

## 验证

改动后从 APIList 根目录执行下列回归。在独立包目录使用 `python3.12 -IBS -m unittest discover -s tests`。

```sh
runtime/python/bin/python3 -IBS -m unittest discover -s trellis/tests -v
```

维护协作入口时同步核对宿主 Skill、软链、引用、角色指南和项目索引。保留原始提案与历史工作记录。

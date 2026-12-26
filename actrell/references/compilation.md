# 编译、比较和分享运行定义

编译由宿主大模型完成。Actrell 提供结构契约、确定性校验、存储和试跑环境。下文 RUN 表示本 Skill 的 run，NAME 可使用库名/架构名。VERSION 是原文与约束源码共同确定的内容版本，ID 是完整 definition_id。

## 生成候选

1. `RUN compile NAME` 读取 original、contract、guidance 和已有候选。把明确的角色、职责、授权与验收条件提取成 JSON。basis 逐段引用原文，rules 记录语义条件。按需采用通用能力。
2. 只在 inputs 声明可复用字段。实际启动实参、临时部门、工作清单和运行决定属于实例。原文授权自主规划时保留开放性，不预先锁定步骤和交付类型。
3. `RUN compile NAME --version VERSION --definition - --check` 从标准输入读取定义并校验。去掉 --check 正式登记，可用 --model 记录编译模型。每次登记保留来源和验证结果。语义忠实度需要人或宿主核对。

以下定义适用于[创作示例](authoring.md)。

```json
{
  "goal": "围绕委托人的创业方向组织业务并交付成果",
  "basis": ["初始只有 CEO", "自主组建团队、制定制度、开展业务、调整方向"],
  "inputs": {"objective": {"type": "string"}},
  "roles": {"CEO": {"duties": "组织团队、调整方向和交付"}},
  "open": true,
  "dynamic_roles": true,
  "rules": ["CEO 自主组建团队和制定制度", "允许根据业务情况调整方向"]
}
```

## 比较与选择

- `RUN definitions NAME` 查看候选、选版历史与 revision。`--ref ID` 查看完整定义和本次输入模板。`--diff ID1 ID2` 比较原文依据、输入、角色、工作类型、实际权限和完成规则。
- `RUN activate NAME '{"objective":"经营一家咖啡店"}' --definition-id ID --trial` 在用户目录试跑。使用相同委托比较各版。试跑编号以 t- 开头，可按[宿主指南](../SKILL.md)继续工作。`RUN trials` 查看进度、写操作拒绝次数和交付。`RUN trials --remove TRIAL_ID` 清理指定试跑。隔离范围是 Actrell 数据，外部业务动作由宿主控制。
- 核对原文中的硬性要求和开放范围，再由用户选定。`RUN definitions NAME --select ID --expected-revision REV` 用当前选择修订号防止覆盖并发变更。独立编译和试跑只产生候选或实验记录。
- 正式启动依次采用显式 --definition-id、本地选定版、有效的随包精选版。只有原文时，`RUN activate NAME 输入JSON --version VERSION --definition 定义JSON` 通过初始化检查后自动固定首版。并发首版冲突保留候选。`--check` 仅预演。

## 发布

`RUN definitions NAME --export ID --output DIR` 将 DEFINITION.json 写到指定目录。已有文件时先核对旧 definition_id，再用 --overwrite OLD_ID 覆盖。与原文和可选约束一起分享。导出仅包含完整定义、架构版本、契约版本和定义标识。作者应核对定义文本中的业务信息适合公开。

文件自身不参与架构版本计算。原文、Python 或内核契约失配时，按诊断重新编译并选择。交互说明和模型来源独立于定义身份。切换选定版只影响新实例。

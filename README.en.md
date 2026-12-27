# Actrell

**A language and runtime for self-organizing agents**

[简体中文](README.md) · [Design philosophy](#design-philosophy) · [Quick start](#quick-start) · [Architecture design (中文)](actrell/skills/actrell-design/SKILL.md) · [Changelog (中文)](docs/CHANGELOG.md)

Actrell lets agents turn their own problem-solving methods into architectures they can run, test and revise.

As it explores a question, the host agent can generate an architecture that describes how to represent hypotheses, connect evidence and coordinate with other agents. Actrell preserves those relationships across sessions. Another agent can pick up the investigation or use its history to test a different approach.

## Design philosophy

### Autonomy

A discovery can change the answer or the question itself. Agents remain free to challenge assumptions, reframe the problem and use their native tools. The architecture governs which changes they can commit to shared state.

### Structure emerges from the problem

One observation can support several hypotheses. A change in a single premise can undermine an entire argument. An agent can start with a single goal and express these relationships in the architecture as its understanding grows.

### Methods as hypotheses

Every method makes assumptions about the problem. Actrell keeps versions of the architecture alongside the history of each instance. An agent can replay past attempts against a proposed rule to see where their paths would diverge.

## How it works

~~~mermaid
flowchart LR
    U[User] <-->|Conversation| A[Host agent]
    A -->|Generate · reuse · revise| W[Architecture]
    W -->|Load definition| R[Actrell Runtime]
    A -->|Submit changes| R
    R -->|State and feedback| A
    R <--> S[(Persistent instances)]
~~~

JSON declarations express criteria, state transitions and collaboration rules. Optional Python extensions compute results and expose actions as the state changes. The host connects through the CLI, Python or MCP as needed.

[Runtime design (中文)](docs/architecture.md) · [Compilation (中文)](actrell/references/compilation.md) · [Dual-graph blackboard (中文)](actrell/architectures/blackboard/ARCHITECTURE.md)

## Quick start

You need Python 3.10+. This example uses Codex CLI. Run these commands in a POSIX shell from the root of your checkout to install Actrell as a skill in a separate project.

~~~sh
mkdir -p ../actrell-demo/.agents/skills
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cd ../actrell-demo
codex
~~~

Talk to your agent as usual. The host decides when to use Actrell.

> A black box maps 1 to 2 and 2 to 4. Find two possible rules and check each against both observations. Save their different predictions for input 3. I’ll bring the result next time.

Start a new session in the same directory and share a new observation.

> Back to the black box. An input of 3 gave 8. Which hypotheses can we rule out? Do we know the rule uniquely now? Show me why.

For example, `2ⁿ` and `n² − n + 2` fit all three observations but give different predictions for input 4.

## Documentation in Chinese

[Installation](docs/getting-started.md) · [Two-session example (English included)](docs/getting-started.md#跨会话示例) · [Authoring](docs/README.md#编写工作架构) · [Multi-agent collaboration](actrell/skills/actrell-multi-agent/SKILL.md) · [All guides](docs/README.md)

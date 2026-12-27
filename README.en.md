# Actrell

**A programmable runtime that extends the agent you already use**

[简体中文](README.md) · [Quick start](#quick-start) · [Design philosophy](#design-philosophy) · [Authoring guide (中文)](docs/README.md#编写工作架构) · [Changelog (中文)](docs/CHANGELOG.md)

Talk to your agent as usual. When a task spans several sessions, needs another round of edits or has to wait for input, the agent can use Actrell behind the scenes to save progress and enforce the rules you set.

Tell your agent to review every technical draft before delivery. It can turn that instruction into a reusable workflow. The agent judges whether the data supports each claim. Actrell checks that the draft has been approved before it ships.

~~~mermaid
flowchart LR
    U[User] -->|Request| A[Host agent]
    A -->|Answer or deliverable| U
    A -->|Create or reuse| W[Workflow]
    W -->|JSON · optional Python| R[Actrell Runtime]
    A -->|read · start · act| R
    R -->|State and available actions| A
    R --> S[(Saved instance)]
~~~

## Design philosophy

**Leave room for judgment**

Start with a goal. Declare the steps that must happen in order. Add Python when a condition calls for a calculation. The agent can still follow a lead or change course as new evidence comes in.

**Give work a life beyond the conversation**

When work needs to continue, the agent saves a snapshot of the workflow and a record of committed actions in a task instance. A reviewer in a fresh session can see the last draft, why it was sent back and what they can do next.

**Put the workflow itself to the test**

Suppose reviewers now require a source for every figure. Replay past submissions against the revised declaration to see which drafts would have been blocked and at what step. Use those results to decide whether to adopt the change.

[How the runtime works (中文) →](docs/architecture.md)

## Quick start

You need Python 3.10+ and an agent that supports project skills. This example uses Codex CLI. Run these commands in a POSIX shell from the root of your checkout to create a separate demo project.

~~~sh
mkdir -p ../actrell-demo/.agents/skills
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cd ../actrell-demo
codex
~~~

**First session**

> For all our technical drafts, check the numbers and only deliver approved copy. Please review this sentence from the latency report. “Average latency fell from 200 ms to 150 ms, a 50% drop.” If it’s wrong, send it back, record the reason and wait for my revision.

**Start a new session in the same project**

> Let’s pick up the latency report. I’ve changed the drop to 25%. Please review it again and send me the final copy if it passes.

The first review should explain that latency fell by 50 ms, or 25%. In the new session, the agent should find the draft and the reason it was returned, check the correction and deliver the revised sentence.

## Documentation in Chinese

[Installation](docs/getting-started.md) · [Examples](docs/examples.md) · [CLI](actrell/references/cli.md) · [Python and MCP](actrell/references/tools.md) · [Multi-agent collaboration](actrell/skills/actrell-multi-agent/SKILL.md) · [Development](docs/development.md)

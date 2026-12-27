# Actrell

**A language and runtime for self-organizing agents**

[简体中文](README.md) · [Quick start](#quick-start) · [Black-box experiment](#a-black-box-experiment) · [Design philosophy](#design-philosophy) · [Architecture design (中文)](actrell/skills/actrell-design/SKILL.md) · [Changelog (中文)](docs/CHANGELOG.md)

Actrell lets agents turn their own problem-solving methods into architectures they can run, test and revise.

As it explores a question, the host agent can generate an architecture that describes how to represent hypotheses, connect evidence and coordinate with other agents. Actrell preserves those relationships across sessions. Another agent can pick up the investigation or use its history to test a different approach.

## Design philosophy

**Autonomy.** A discovery can change the answer or the question itself. Agents remain free to challenge assumptions, reframe the problem and use their native tools. The architecture governs which changes they can commit to shared state.

**Structure emerges from the problem.** One observation can support several hypotheses. A change in a single premise can undermine an entire argument. An agent can start with a single goal and express these relationships in the architecture as its understanding grows.

**Methods as hypotheses.** Every method makes assumptions about the problem. Actrell keeps versions of the architecture alongside the history of each instance. An agent can replay past attempts against a proposed rule to see where their paths would diverge.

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

## A black-box experiment

> A black box maps 1 to 2 and 2 to 4. Keep two possible rules in play. Pick a test that distinguishes them and save both predictions. I’ll bring the result next time.

**Generate an architecture.** In one run, the agent wrote a JSON definition and Actrell started an instance that tracked the experiment from design through observation to a verdict. It had to record both rules and their predictions before it could submit a verdict and seal the result.

**Save the predictions.** The agent chose input 3. It predicted 6 under `2n` and 9 under `n²`. Actrell saved both predictions with a snapshot of the architecture. The second rule already failed the first observation, since `1² = 1`.

> Back to the black box. An input of 3 gave 8. Which hypotheses can we rule out? Do we know the rule uniquely now? Show me why.

**Resume in a new session.** The agent retrieved both predictions and ruled out both candidates. It found two alternatives, `2ⁿ` and `n² − n + 2`. Both fit all three observations, yet they give 16 and 14 for input 4. The agent explained this counterexample in its reply. The sealed record captured only the verdict on the original pair.

> Review the experiment. Require a check against every observation before saving a prediction. Test the change against the old record, then repeat the experiment.

**Revise the architecture.** The agent turned a reminder to check each rule into a required evidence field for each one. It also separated “Which rule fits?” from “Is it unique?” Replaying the old instance against the new definition exposed the missing evidence at revision 2, when the predictions were saved.

**Repeat the experiment.** The agent adopted the new definition, checked `2n` and `2ⁿ` and recorded predictions of 6 and 8. The result ruled out `2n`. Both `2ⁿ` and `n³ − 5n² + 10n − 4` fit all three points, but they predict 16 and 20 for input 4. The new instance preserved the checks, verdict and counterexample alongside the original experiment.

## Documentation in Chinese

[Installation](docs/getting-started.md) · [Two-session example (English included)](docs/getting-started.md#跨会话示例) · [Authoring](docs/README.md#编写工作架构) · [Multi-agent collaboration](actrell/skills/actrell-multi-agent/SKILL.md) · [All guides](docs/README.md)

<p align="center"><img alt="Actrell" src="./assets/logo.png" width="120"></p>

<h1 align="center">Actrell</h1>

<p align="center"><strong>A programmable runtime for multi-agent collaboration</strong></p>

<p align="center"><a href="README.md">简体中文</a> · <a href="#design-philosophy">Design philosophy</a> · <a href="#quick-start">Quick start</a> · <a href="#black-box-experiment">Black-box experiment</a> · <a href="docs/CHANGELOG.md">Changelog (中文)</a></p>

Actrell lets your agent design a collaboration architecture for the problem at hand, run it with subagents and refine it based on the results.

Suppose one subagent searches for a solution and another looks for counterexamples. The host dispatches both. Actrell can require both submissions before the host draws a conclusion and carry each contributor’s original evidence into the final answer.

## Design philosophy

**Keep exploration open.** The architecture defines the evidence a conclusion requires. Agents choose their own reasoning strategies and tools.

**Preserve disagreement.** Each contributor records a judgment and the evidence behind it. The host can trace where the accounts diverge and decide how to test them.

**Treat methods as hypotheses.** Agents can replay past actions against proposed rules or rerun the same experiment to compare outcomes.

## Quick start

Use Python 3.10+ and Codex CLI with subagents enabled. From the repository root, install the skill, collaboration architecture and test data in a new project.

~~~sh
mkdir -p ../actrell-demo/.agents/skills ../actrell-demo/.actrell/v9.5/architectures
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cp docs/examples/minimal-trigger.json ../actrell-demo/.actrell/v9.5/architectures/
cp docs/examples/tests.csv ../actrell-demo/
cd ../actrell-demo
codex
~~~

> Use the project’s black-box architecture to analyze tests.csv. Dispatch two subagents, one to search and one to verify independently. Have each claim its task and submit its own evidence under a separate profile. Reconcile the results and give me every minimal trigger and the steps to reproduce it.

## Black-box experiment

> A program has six switches. We tested all 64 configurations and saw image corruption in 34. Find **every** minimal combination that reproduces the fault.

For example, turn on switches 2 and 5. The image breaks in all 16 settings of the remaining switches. Drop either requirement and some configurations work normally. That makes this pair a minimal trigger.

We gave Codex a [simulated test matrix](docs/examples/tests.csv) and asked it to generate a collaboration architecture and dispatch two subagents in parallel. Each submitted its own evidence.

~~~mermaid
flowchart TD
    H[Host agent] -->|Dispatch| A[Subagent A · Search]
    H -->|Dispatch| B[Subagent B · Independent verification]
    A -->|Triggers and test cases| R[Actrell · Require both submissions]
    B -->|Results and counterexamples| R
    R -->|Both ready| M[Host reconciles and delivers]
~~~

**A searches for triggers**, checking that every matching configuration fails. **B looks for counterexamples**, using the 30 healthy configurations to test whether each condition is necessary.

**The host reconciles the results.** We tested both completion orders. With only one submission, Actrell blocked the host’s attempt to finalize the analysis. Once both arrived, the host could compare the results and submit its conclusion.

**What if both agents agree and still miss something?** The first architecture asked which switches had to be on. Both agents found the same four rules. Yet in test ID 1, the image broke with only switch 6 on. Why?

We revised the architecture to allow three states per switch — on, off or unrestricted. Both agents found a trigger they could now express. **Turn off switches 3 and 4 and turn on switch 6.** The other switches can take any value.

| Two subagents per run | Minimal triggers found | Failures explained |
| --- | ---: | ---: |
| Direct delegation (control) | 8 | 34 / 34 |
| Initial Actrell architecture | 4 | 26 / 34 |
| Revised Actrell architecture | **8** | **34 / 34** |

The revised run delivered two separately signed sets of evidence alongside the host’s conclusion. A tester can use the sample IDs to reproduce every trigger and check the 23 condition tests showing why each condition matters.

[Architecture definition](docs/examples/minimal-trigger.json) · [All eight triggers and counterexamples (中文)](docs/examples.md#双-agent-黑箱实验) · [Control runs (中文)](docs/acceptance/ACTRELL_95_LAYOUT.md#双-agent-对照)

[CLI and MCP](docs/getting-started.md) · [Authoring](actrell/skills/actrell-design/SKILL.md) · [Multi-agent collaboration](actrell/skills/actrell-multi-agent/SKILL.md) · [Runtime design](docs/architecture.md) · [Documentation in Chinese](docs/README.md)

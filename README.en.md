<p align="center">
  <img alt="Actrell" src="./assets/logo.png" width="120">
</p>

<h1 align="center">Actrell</h1>

<p align="center"><strong>A language and runtime for self-organizing agents</strong></p>

<p align="center">
  <a href="README.md">简体中文</a> ·
  <a href="#the-six-failures-a-perfect-fit-missed">Black-box experiment</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#design-philosophy">Design philosophy</a> ·
  <a href="docs/CHANGELOG.md">Changelog (中文)</a>
</p>

Actrell lets agents develop reusable methods as they solve problems.

Your agent can write an architecture that defines what evidence to keep, how to coordinate with others and what a conclusion requires. Actrell runs that architecture and preserves the state of each investigation. A later session can pick up the evidence, change the method and test the change against earlier work.

## The six failures a perfect fit missed

> Our renderer has six switches. Some combinations corrupt the image. Test results will arrive in batches. Find the smallest sets of conditions that reproduce the problem, and give us a way to repeat the investigation on the next build.

In this run, Codex worked with two batches of simulated test results. **Once you can reproduce a failure, how do you know you’ve found every way to trigger it?**

**The agent designs the investigation.** It writes a Python analysis script and [an architecture](docs/examples/renderer-v1.json) that defines how to preserve evidence, check a new batch and reach a verdict. With HDR and MSAA both on, all eight failures in the first 32 tests are accounted for. But every test had asynchronous uploads switched off. The agent saves the evidence, the command to reproduce the analysis and that gap in coverage. Actrell keeps the investigation open.

**A fresh session finds a second trigger.** The next agent retrieves the first result and runs the analysis over all 64 configurations. [Configuration 5](docs/examples/补测.csv) fails even with HDR and MSAA both off.

| Conditions tested against all 64 configurations | Failures explained | Missed | False positives |
| --- | ---: | ---: | ---: |
| HDR and MSAA enabled | 16 / 22 | 6 | 0 |
| Either trigger | 22 / 22 | 0 | 0 |

The second trigger requires asynchronous uploads and texture compression with frame sync off. It accounts for eight failures, two of which also match the first trigger.

**The agent revises its method.** The first architecture accepted a general statement about coverage. The agent now requires separate evidence for test coverage, missed failures, false positives and why each switch is necessary. Replaying the old run against the candidate reveals a missing coverage field at the verdict step. The new run passes replay with all four pieces of evidence.

**The next investigation inherits the change.** We copied [the revised architecture](docs/examples/renderer-v2.json) into a fresh project and omitted the false-positive results. Actrell rejected the verdict. We added the evidence for zero false positives across 42 healthy configurations and sealed the result. The next agent can choose a different approach while keeping the same standard of evidence.

## Quick start

With Python 3.10+ and Codex CLI installed, run these commands from the root of your checkout. They install Actrell as a project skill and copy the first batch into a fresh directory.

~~~sh
mkdir -p ../actrell-demo/.agents/skills
git archive HEAD actrell/ | tar -xf - -C ../actrell-demo/.agents/skills
cp docs/examples/首批.csv ../actrell-demo/
cd ../actrell-demo
codex
~~~

> Start with 首批.csv. Design a reusable architecture for investigating these six switches. Find the smallest combinations that trigger image corruption, save the evidence and wait for the next batch.

Copy [补测.csv](docs/examples/补测.csv) into `actrell-demo` and start a fresh session there.

> Now check 补测.csv. What did the earlier explanation miss? Revise the architecture to check for this kind of omission in future runs. Test it against the earlier record, then give me all the triggers.

The host decides when to use Actrell. The guides below are in Chinese. [CLI and MCP](docs/getting-started.md) · [Authoring](actrell/skills/actrell-design/SKILL.md) · [Multi-agent collaboration](actrell/skills/actrell-multi-agent/SKILL.md)

## Design philosophy

**Keep exploration open.** New evidence can change the question itself. Agents choose their tools, reasoning strategies and collaborators. The architecture governs which changes they can commit.

**Let knowledge outlive the session.** Each investigation retains its state, evidence and architecture snapshot. Another agent can trace a judgment back to its sources.

**Treat methods as hypotheses.** Replay the same history against different architectures. The first point where their verdicts diverge tells you where to look more closely.

~~~mermaid
flowchart LR
    A[Host agent] -->|Generate and revise| W[Architecture]
    W -->|JSON · Python| R[Actrell Runtime]
    A <-->|CLI or MCP| R
    R --> S[(Instances and evidence)]
    S -->|Replay against| W
~~~

[Runtime design](docs/architecture.md) · [More examples](docs/examples.md) · [Experiment log](docs/acceptance/ACTRELL_95_LAYOUT.md) · [Documentation in Chinese](docs/README.md)

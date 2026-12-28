# Which way to work

Most work needs nothing but a message. The Orchestrator does small jobs itself and opens other agents where a bigger job
needs them. Start with the smallest way that fits: each extra agent means more model calls.

## At a glance

| You want… | Use… | What it costs |
|---|---|---|
| a job done, small or big | **Just ask** | The fewest calls |
| a certain role, or a certain order | **Say so in your message** | Each agent's calls |
| to see the plan before anything changes | **Plan first** | One planning pass more |
| the same job tried several ways, the best kept | [**Candidates**](../use/candidates.md) (`/candidates`, or say it so) | 2 to 5 agents' work |
| tries round after round until a score is reached | **Evolve** (`/evolve`, or say it so) | 2 to 5 agents' work, in up to four rounds |
| a question thought through, nothing changed | [**A discussion**](discussions.md) | More than the talk looks: each speaker's work so far is sent again at each step |
| jobs done while you are away | **A message**: "do these, I'm going" ([how](../automation/overnight.md)) | Set a token limit first |
| a list worked through in order | [**To-do**](../automation/todo.md) | The agents of each task |

## An order of work that sticks

Say the order in your message: "a spec first, then the build, then a review". To keep it for every message, write it in
the project's `AGENTS.md` or in your preferences ([Memory](../memory.md)), for example "before a change, have the Spec
writer write a spec for me to approve". The Orchestrator reads both each time, but a cheap model may not keep to it.

To make sure that other agents do the changes, take the tools for it from the Orchestrator: on the Agents page, on its
**Tools** tab, untick **Write files**, **Edit files** and **Diagram pictures**. A command can change files too: untick
**Run commands** as well if nothing may slip through ([What a role may do](roles.md#what-a-role-may-do)).

Switch a role off on [**Agents**](roles.md#the-roles) to keep the Orchestrator from choosing it unless you name it.

## Examples

**"Fix the failing date test."** Just ask. The Orchestrator does it itself or opens one Coder, and runs your tests.

**"Add a password reset page, with review and tests."** Just ask, or name the order: "have the Spec writer write a spec for me
to approve, then a Coder build it, then the UI designer look at the screens".

**"Fix this crash, and make sure it stays fixed."** Say how: "first a test that shows the crash, then the fix".

**"Should we keep SQLite or move to Postgres?"** A discussion: ask the Orchestrator to have the Architect and the Database
engineer discuss it. Nothing changes. Set its token limit first.

**"Make this function faster, and keep the fastest version."** `/evolve make this function faster`. Set a **Measure
command** first ([Project page](../use/project-page.md#tests-and-git)): the last line it prints is a score from 0 to 100.
Without one, Evolve runs a single round. After each round the Orchestrator looks at the scores and goes on or takes the best;
four rounds is the most, unless you set another number. That can be a dozen agents or more, the most expensive way on this page ([Example](../examples/candidates.md)).

**"Update the dependencies, tidy the docs, and add tests to the parser - I'm going out."** Say it as it is and go. Leave
KOLONİ running ([Example](../examples/long-job.md)).

## Keeping the cost down

- Start with one agent. It can still hand work on.
- Ask for a review that only reports: "have the Reviewer look and change nothing".
- Set a token limit before a discussion or a long job.
- Give roles a tier, so that easy jobs go to a fast model ([Tiers](../models/tiers.md), [Keeping costs
  down](../money/cost.md)).

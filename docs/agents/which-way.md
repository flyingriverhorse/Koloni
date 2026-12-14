# Which way to work

KOLONİ offers several ways to get work done, from one message to work you leave running. Start with the
smallest that fits: every extra agent is more model calls, so more tokens, money or plan use.

## At a glance

| You want… | Use… | Because… | What it costs |
|---|---|---|---|
| a small, clear job done | **just ask**, in a chat | the Orchestrator does small jobs itself, or opens one sub-agent | the fewest calls |
| to see the plan before anything changes | **Plan first** | each message first gets a plan to approve - with `/candidates`, several plans to pick from | one planning pass more (each candidate's, with `/candidates`) |
| a bigger piece of work, built, reviewed and tested | **a team** with a **recipe** | the recipe runs the steps in order, loops back on findings, and asks you where the recipe says (Feature: the spec, and the work at the end) | one agent per step, more for each loop (Feature: 3 to 7) |
| two or more agents to build one thing at the same time | **sub-agents**, or a recipe step **All at once** | each works on its own part, then the work is taken in | each agent's calls |
| agents to think a question through, with nothing changed | **a discussion** | agents talk in rounds and nobody writes anything | each speaker's whole work so far is sent again at each step, so tokens grow faster than the talk |
| the best of several attempts | **Evolve**, or **Candidates** attached to a step of your recipe | 2 to 5 agents try the same job, each is scored by your measure command (with none, in an Evolve, by the built-in Judge) and its tests run in its copy; KOLONİ's gate puts out one with new failures or no change; in a recipe KOLONİ's Reviewer looks, before the pick, at the one KOLONİ would pick; the best of the rest goes on - at Full auto by itself only where a score or the Judge's two readings pick one with no flag and the Reviewer said MERGE (or no look was due), else on a card | each candidate in each round, plus the measure runs, Judge requests and the Reviewer's looks |
| the same message tried several ways, from the chat | **Candidates** (`/candidates`, `/evolve`, or More) | the Orchestrator picks the role and has 2 to 5 of it try your message, each on a git branch of its own; KOLONİ measures each and tells its order, and the Orchestrator takes in the one it judges best | each candidate's work |
| several jobs left running while you do something else | a message: "do these, I'm going" ([Leaving work running](../automation/overnight.md)) | the Orchestrator opens an agent for each in the background, each on a branch of its own; each report wakes its next answer, which takes the work in where you asked and goes on, at the chat's permission level | the token limit for the message |
| a list of tasks worked through in order | **To-do** | a list you and the Orchestrator both edit; you tell it which tasks to work on, nothing starts by itself | the agents opened for each task |

## Examples

**"Fix the failing date test."**
Just ask. One bug in one place is a job for the Orchestrator, or one Coder it opens. Under
**Orchestrator decides** too, a change of a few lines in one or two files gets no team: it says why
in one line, and runs your tests with `run_checks` once the work is in. With **Teams for this chat** →
**No teams**, it never brings in a team.

**"Add a password reset page, with review and tests."**
A team with the **Feature** recipe: in **Teams for this chat** choose **Manual**, then the **Web app**
team, whose default recipe is Feature. A Spec writer writes the spec for you to approve, a Coder builds
it, then a UI designer looks at its screens; findings go back to the Coder, at most twice: 3 to 7 agents
as its recipe counts them, the team's lead on top. The work is on the lead's git branch; at the end it
waits on the lead's card, and the Orchestrator asks you before it takes it in with `take_in` - or you
press **Merge** on the card yourself. See [A web app with a team](../examples/team-web-app.md).

**"Fix this crash, and make sure it stays fixed."**
The **Bugfix** recipe: in **Teams for this chat** choose **Manual**, then a team - the **Web app** team,
say - and **Bugfix** as its recipe. A Debugger reproduces the crash with a test that fails, a Coder fixes
it and runs that test, and the work waits on the lead's card; once the Orchestrator takes it in, it runs
your tests with `run_checks`. Cheaper than Feature: two agents, no spec and no review step.

**"The backend and frontend teams must agree the API first."**
Two teams. Ask the Orchestrator for both: each team's coordinator writes the contract into the shared
folder (`contracts/`) and asks the other team for its part with `request_work`. To have the
coordinators talk it over, ask for a [discussion](discussions.md) between them: it takes a coordinator
in once it waits (its part done, or waiting for the other team). (Rooms,
where 2 to 6 agents wrote in one copy at once, are gone since 0.1.10.)

**"Should we keep SQLite or move to Postgres?"**
A discussion. Ask the Orchestrator to have the Architect and a Database engineer discuss it. Nobody
changes anything; you can join in and end it. Set a token limit under Settings › Limits and money › More limits › **A discussion's tokens, at most**. See [Discussions](discussions.md).

**"Make this function faster, and keep the fastest version."**
**Evolve**. First set a **Measure command** if you have one ([the Project page](../use/project-page.md#tests-and-git)) whose last line is a score
from 0 to 100 - with none, Evolve runs one round, the Judge picking once (a small model's reading, not a test). Evolve has three Coders try the job, each their own way, and tries again while the
best score is under 80, for at most four rounds. That is up to twelve Coders: the most expensive way on
this page. See [Picking the best of several candidates](../examples/candidates.md).

**"Update the dependencies, tidy the docs, and add tests to the parser - I'm going out."**
Say it as it is and go: the Orchestrator opens an agent for each piece in the background, each on a
branch of its own, and each report wakes its next answer, which takes the work in where you asked and
goes on. The token limit for one message bounds the whole chain. Leave KOLONİ running: closing it stops
the agents. See [Leaving a long job running](../examples/long-job.md).

## The ready recipes

The Recipes tab starts with five ready recipes: **Feature**, **Bugfix**, **Quality check**, **Docs**
and **Evolve**. Nine more are a click away under its list, in **More ready recipes**: **Review only**,
**Integration**, **Model change**, **Pipeline change**, **Infra change**, **Research**, **Spec**,
**Analysis** and **Upkeep** - press **Add** beside one before you pick it. The
[Recipe cookbook](recipe-cookbook.md) lists each one's steps and which team runs it by default.

## Keeping the cost down

- Start small. A single agent that is not enough can still hand work on; a team that was too much has
  already spent.
- **Review only** and **Research** report what they found and change nothing (add them from **More ready
  recipes** first).
- A discussion has a budget: set it before you start.
- Give roles a tier, so easy jobs go to a fast model. See [Tiers and Agents may use](../models/tiers.md)
  and [Keeping costs down](../money/cost.md).

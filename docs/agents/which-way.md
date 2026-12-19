# Which way to work

Most work needs nothing but a message: the Orchestrator does small jobs itself and opens the roles it
judges a bigger job needs. Start with the smallest way that fits: every extra agent is more model calls,
so more tokens, money or plan use.

## At a glance

| You want… | Use… | Because… | What it costs |
|---|---|---|---|
| a job done, small or big | **just ask**, in a chat | the Orchestrator does small jobs itself, and opens the roles a bigger one needs - each agent on a git branch of its own, with its own card | the fewest calls for the job |
| a certain role, or work done in a certain order | **say so in your message** ("have the Reviewer look at it", "a spec first, then the build, then a review") | the Orchestrator opens the roles you name, in the order you give | each agent's calls |
| to see the plan before anything changes | **Plan first** | each message first gets a plan to approve - with `/candidates`, several agents write plans and the Orchestrator proposes one | one planning pass more (each candidate's, with `/candidates`) |
| the same job tried several ways, the best kept | **Candidates** (`/candidates`, or More) | the Orchestrator has 2 to 5 agents try your message, each on a branch of its own; KOLONİ measures each and tells its order, and the Orchestrator takes in the one it judges best | each candidate's work |
| tries round after round until a score is reached | **Evolve** (`/evolve`, or More) | Candidates again and again, each round from the work taken in, until your measure command's score reaches the target or the rounds run out | each candidate in each round |
| agents to think a question through, with nothing changed | **a discussion** | agents talk in rounds and nobody writes anything | each speaker's whole work so far is sent again at each step, so tokens grow faster than the talk |
| several jobs left running while you do something else | a message: "do these, I'm going" ([Leaving work running](../automation/overnight.md)) | the Orchestrator opens an agent for each in the background, each on a branch of its own; each report wakes its next answer, which takes the work in where you asked and goes on, at the chat's permission level | the token limit for the message |
| a list of tasks worked through in order | **To-do** | a list you and the Orchestrator both edit; you tell it which tasks to work on, nothing starts by itself | the agents opened for each task |

## An order of work that sticks

To have work done in an order - a spec first, then the build, then a review - say so in your message,
or keep it in the project's AGENTS.md: the Orchestrator opens the roles in that order. A preference
works too ("before a change, have the Spec writer write a spec for me to approve"): the Orchestrator
reads your preferences and the project's AGENTS.md at every message ([What the project
knows](../memory.md)). A role you never want opened, switch off on the Agents page: an off role opens
only when your message names it ([Roles](roles.md#the-roles)).

Until 0.2.1 KOLONİ also had recipes and teams: saved orders of roles that a team's lead ran step by
step. Measured with real models, the same work done by the Orchestrator alone and through a team's
recipe passed the same hidden acceptance tests, and the recipe took two to three times as long; they
are gone ([upgrade notes](../reference/upgrade-notes.md#021)).

## Examples

**"Fix the failing date test."**
Just ask. One bug in one place is a job for the Orchestrator itself, or one Coder it opens; it runs
your tests once the work is in.

**"Add a password reset page, with review and tests."**
Just ask, or name the order you want: "have the Spec writer write a spec for me to approve, then a
Coder build it, then the UI designer look at the screens". The Orchestrator opens each role in turn;
each agent that writes works on a git branch of its own, and its work waits on its card until the
Orchestrator takes it in with `take_in` - or you press **Merge** on the card yourself.

**"Fix this crash, and make sure it stays fixed."**
Just ask - or say how: "first a test that shows the crash, then the fix". A Debugger can find the
cause, a Coder fix it; once the work is in, the Orchestrator runs your tests itself.

**"Should we keep SQLite or move to Postgres?"**
A discussion. Ask the Orchestrator to have the Architect and a Database engineer discuss it. Nobody
changes anything; you can join in and end it. Set a token limit under Settings › Limits and money › More limits › **A discussion's tokens, at most**. See [Discussions](discussions.md).

**"Make this function faster, and keep the fastest version."**
`/evolve make this function faster`. First set a **Measure command** if you have one ([the Project
page](../use/project-page.md#tests-and-git)) whose last line is a score from 0 to 100 - with none,
Evolve runs one round. Each round the Orchestrator has 2 to 5 agents try the job, takes in the one it
judges best, and opens the next round while the best score is under 80, for at most four rounds. That
can be a dozen agents: the most expensive way on this page. See [Candidates from the
chat](../use/candidates.md) and [Picking the best of several candidates](../examples/candidates.md).

**"Update the dependencies, tidy the docs, and add tests to the parser - I'm going out."**
Say it as it is and go: the Orchestrator opens an agent for each piece in the background, each on a
branch of its own, and each report wakes its next answer, which takes the work in where you asked and
goes on. The token limit for one message bounds the whole chain. Leave KOLONİ running: closing it stops
the agents. See [Leaving a long job running](../examples/long-job.md).

## Keeping the cost down

- Start small. A single agent that is not enough can still hand work on; several agents that were too
  many have already spent.
- Ask for a review or research that only reports: "have the Reviewer look and change nothing".
- A discussion has a budget: set it before you start.
- Give roles a tier, so easy jobs go to a fast model. See [Tiers and Agents may use](../models/tiers.md)
  and [Keeping costs down](../money/cost.md).

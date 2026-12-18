# Teams

A team is a named group of roles, set out in stages. A role can be in more than one team. Teams are on
the Agents page, tab **Teams & roles**.

## The ready teams

KOLONİ comes with three teams: **Web app** (with the **Feature** recipe), **Quality** (**Quality
check**) and **Docs** (**Docs**). You can change them, or make your own with **New team**.

Until 0.1.10 there were eleven. At the first start of 0.1.10 the other eight - Backend / API, Data,
DevOps, Research, Product, Maintenance, ML and DataOps - are taken away where they are as they came.
One you changed (renamed it, put a role in or took one out, changed its stages or moved a role to
another stage, its lead, its default recipe or whether the Orchestrator may pick it) stays as
your own, and so does one you use:
picked for a chat in **Manual**, kept for a project's new chats, or named by a recipe's step. Their
roles all stay: put the ones you need in a team with **New team**, and give it the ready recipe of
your choice (**Bugfix**, **Spec**, **Research**, **Analysis**, **Upkeep**, **Model change**,
**Pipeline change** or **Infra change**) as its **Default recipe** - all but Bugfix are added first
from **More ready recipes**, under the Recipes tab's list ([Recipes](recipes.md#making-a-recipe)). A chat the Orchestrator had picked
one of them for keeps its other teams; with none left, the Orchestrator picks again.

Fourteen built-in roles are in none of the three: Architect, Database engineer, Performance engineer,
Data analyst, Researcher, DevOps, Dependency keeper, Hive keeper, Scout, Data scientist, ML engineer,
Model evaluator, MLOps engineer and Data engineer. The Orchestrator still opens any of them when the work
needs one: with **No teams**, and with **Orchestrator decides** too - the teams it picks are where it
starts, not a fence (see [Which roles the Orchestrator opens](#which-roles-the-orchestrator-opens)). In
**Manual** it reaches one only when you name it in your message, when a recipe's step names it (the
team's lead opens it then), or when you put it in one of the chat's teams.

To build a website, the Web app team also has a Copywriter for the site's words and an SEO specialist
in **Build**, and an Accessibility reviewer in **Check**: the SEO specialist makes the site easy to
find, the reviewer checks it is easy to use with a keyboard or a screen reader.

## Stages

A team starts with four stages: **Plan**, **Build**, **Check** and **Write & keep up**. Drag a role
from the role list into a stage. You can rename, move or remove a stage (one must stay), and add one
with **+ Add a stage**. Each stage has an "all at once" box for roles that work at the same time.

Each team also has a **Default recipe**, the recipe it runs by unless a chat picks another, and
**The Orchestrator may pick it**.

## Leads

Each team has its own lead, shown as "*Team* lead". It runs the team where the chat has
another team too, and whenever the team runs a recipe: "Runs its team’s recipe, one team in the chat
too; with no recipe, steps in only when this team works beside another team - else the Orchestrator
runs it." The Orchestrator then opens the lead with your message, and the lead opens the recipe's
steps one after another - the recipe is its instructions; where it opens a role a step does not
name or leaves a step out, the strip on the Canvas shows it and its report says why. Switched off, the Orchestrator runs the team itself only where it has **No
recipe**; a recipe still runs under its lead. Where the Orchestrator does a team's work with its roles
itself, the recipe is not used, and KOLONİ says so under the answer ([How a recipe runs and ends](recipes.md#how-a-recipe-runs-and-ends)).

The lead works on a git branch of its own, and the steps' agents write in its worktree. When the recipe
ends, the lead reports and the whole team's work waits on one card, the lead's
(**Merge koloni/… into main?**): the Orchestrator takes it in with `take_in`, sends it back to the lead,
or asks you - its judgement, as for any work; KOLONİ does not make it ask you first. Two teams are two
branches and two cards. See [How a recipe runs and ends](recipes.md#how-a-recipe-runs-and-ends).

## Teams for a chat

On the canvas, **Teams for this chat** chooses how the chat uses teams:

| Mode | What it does |
|---|---|
| **Orchestrator decides** | "It picks the teams and a recipe for each, and says why. A small change (a few lines in one or two files) needs no team: it makes it with one agent (or itself, where the project lets it write)." It says why in one line, and sees how many agents each recipe opens ("Feature: 3-7 agents") to weigh the cost. |
| **Manual** | "You pick the teams it may use; it opens only those a message needs." For each team, pick its default recipe, **No recipe**, or another recipe. **+ Add a team with a recipe** adds one. |
| **No teams** | "As before: it calls any role itself." |

**Use for new chats in this project** keeps the choice for the project's new chats (the Project page's
[New chats here start with](../use/project-page.md#new-chats-here-start-with) shows and changes it). **Plan first** is the switch in the permission level's
menu under the message box, not here. While a team runs,
**Stop** stops it and **Finish now** ends it with what it has.

### Which roles the Orchestrator opens

- **Orchestrator decides**: the teams it picks are where it starts, not a fence. It opens their roles,
  and beside them any built-in role the work needs (an Architect, a Researcher), as the note under its
  picks says: "Beside its picks it calls any built-in role the work needs, though not while a recipe
  runs." A role of your own keeps to your teams: outside its picks it does not open. Before it picks,
  any role opens. Before and after, a role that is only in teams with **The Orchestrator may pick it**
  off does not.
- **Manual**: only the roles of the teams you picked.
- **No teams**: any role.

In every mode:

- A role you name in your message opens, even one switched off.
- A team's recipe is run by its lead, one team in the chat too: while it runs, the Orchestrator
  opens only the lead (and a role you name), and the lead only the roles of the current
  step. In a chat of one team, once the recipe has ended in the answer, the Orchestrator opens the team's
  roles and built-in roles again as with no recipe. The three ready teams each have a default recipe; a
  team with no **Default recipe**, or set to **No recipe**, has no lead in a chat of its own.
- With two or more teams, those with a recipe or with their lead on are run by their
  leads: the Orchestrator opens only the leads, and each opens roles by the rules above.
- A role the Orchestrator opens beside the chat's teams is drawn on the canvas outside their frames.

### A team that was not opened

In **Manual**, an answer that did work may open some of the teams you gave the chat and not others. The
Orchestrator is first told once to open the missing team or say why not. If it still does not, a line
at the answer's end says so, just above the Orchestrator's words: "Quality was not opened in this
answer." (or "… were not opened in this answer." for several). An answer that opened none of them, because the
Orchestrator answered itself, gets no such line.

## Asking another team for work

An agent of one team can ask another team of the chat for a piece of work it needs (an endpoint, a
change on its side) with `request_work`. Where that team's lead is already at work - in this
answer, or one that works on past an earlier answer - the request goes **to that lead**: it is
handed the request at its next step, as a message, and the agent that asked is told so ("sent to
Backend / API lead, at work for Backend / API already"). It never opens a second lead beside
the one at work: one team's recipe is run by one lead, on its own branch. Only where none is at
work does the request open the team's lead, which hands it to one of its members or declines,
and the asker gets its answer.

## Waiting for another team

An agent of one team, its lead for example, can wait for the work of another team of the chat
that has a lead: a file or an endpoint it needs. Waiting spends none of its steps, and it holds
no place among the agents at work: its box says it is waiting.

- When the other team's work in this answer has ended, the waiting agent is told how it ended, its
  lead's report and the files it changed.
- When a message reaches the waiting agent, the wait ends there: it is told a message came, reads it,
  and may wait again.
- One wait lasts at most 10 minutes. After that the agent is told the other team is still at work,
  and may wait again, go on without it, or end with what is left undone.
- An agent may wait as often as it needs; no count of its waits is kept.
- Two teams cannot wait for each other, nor three or more in a ring (each waiting for the next):
  the one whose wait would close it is told at once to do its part first.
- A team not opened in this answer has nothing to wait for.
- **Stop** on the waiting team ends the wait, and its work.

A team's lead counts no steps, as no agent does since 0.2.0: see [What stops an agent](step-limits.md).

<video src="../videos/team.webm" poster="../../videos/team.jpg" controls muted loop playsinline preload="none" style="width: 100%; height: auto" aria-label="Video: a message to a chat with the Web app team; the team's frame fills with its recipe's step, its lead and its Coder, and the step is ticked done"></video>

*A team at work: its frame on the canvas fills as its recipe runs.*

![The canvas with a team: You, the Orchestrator, and the Web app team's frame with its recipe's step strip (Build it ✓, You ✓), its lead and its Coder, all done](../images/team-canvas.png)

*The Web app team's work done: its frame holds the recipe's steps, its lead and the Coder.*

Only recipes kept in KOLONİ are offered here, not a folder's own recipes.

See [Recipes and candidates](recipes.md).

# Roles

A role is what an agent is for: a description, instructions, the tools it may use and, if you like,
its own model. Open **Agents** on the left rail ("Who does the work: the roles the Orchestrator opens
agents in"). The page has two tabs: **Roles** and **History**.

## The roles

The Orchestrator is the agent you talk to. It opens other roles as sub-agents when a part of the work
needs them - whichever roles it judges fit, as a Claude Code session opens its subagents. The roles are
one flat list; KOLONİ comes with these 31:

Orchestrator, Planner, Coder, Tester, Reviewer, Researcher, Debugger, Architect, Security reviewer,
Docs writer, Refactorer, UI designer, Data analyst, DevOps, Spec writer, Performance engineer,
Database engineer, Dependency keeper, Translator, Summarizer, Hive keeper, Scout, Data engineer,
ML engineer, Data scientist, Model evaluator, MLOps engineer, Designer, SEO specialist, Copywriter,
Accessibility reviewer.

Two are named for KOLONİ's hive. The **Hive keeper** keeps the To-do list: it turns a goal into
tasks, each with what makes it done, and puts them in order. The **Scout** keeps watch on the To-do
list: it splits vague tasks, asks what is missing, flags duplicates, stale and blocked tasks, and
checks finished tasks against what makes them done. A role
of your own that already had one of these names keeps it; the built-in one is then "Hive keeper
(built-in)" or "Scout (built-in)". A slash command of yours named `scout` would hide behind the
role's chip in the message box: it is renamed `scout-command`.

Before 0.1.7 they were the Product owner and the Assistant product owner. Your saved slash commands
that named the old roles were changed to name the new ones, and an agent that asks for an old name is
told the new one ("Product owner is now the Hive keeper"). Past conversations keep the names they had.

The **Roles** tab shows them all across the page: the Orchestrator on top, then each category with its
roles as cards - a role's name, what it does and its switch. **Filter roles…** searches them by name and
by what they do and stays at the top as you scroll, and the buttons **All** and **Off** say how many there
are and narrow them. Each role has an on / off switch, and that switch is your
limit on what the Orchestrator opens: it opens any role that is on, as its judgement says, and a role
that is off only where your message names it ("have the Translator do it" opens the Translator even
while it is off; the Orchestrator is told so otherwise: "the Translator role is off: it is opened only
when the user names it in their message or in their answer to a question of yours"). Your answer to the
Orchestrator's own question card counts too: where it asks "Shall I bring in a translator?" and you
choose or type "Use the Translator", it opens - the question's own words do not, nor an answer the
Orchestrator gave for you, one that went on unanswered, or one to an earlier message. Only words you
typed count: a role's name in text you pasted into the message - a mail, a log - opens nothing. The Orchestrator is always on. Every other
role is yours to switch off, the Planner, Coder, Tester, Reviewer, Debugger and Security reviewer too
(the Planner since 0.2.1; **Plan first** is the Orchestrator's own step, and plans with it off). **Open**
on the Orchestrator's strip opens its panel.

To have roles work in an order - a spec first, then the build, then a review - say so in your message,
or keep it in the project's AGENTS.md: the Orchestrator opens the roles in that order ([Which way to
work](which-way.md#an-order-of-work-that-sticks)). Until 0.2.1 roles also sat in teams with a lead and
stages, run by recipes; those are gone ([upgrade notes](../reference/upgrade-notes.md#021)).

A category's name folds and unfolds its cards; its **⋯** renames it, gives it another colour, moves it up or
down, folds all the others, or deletes it once it is empty (one you made: KOLONİ's own four stay). To put a
role in another category, drag its card onto it, or open the role and pick its **Category**. **+ New
category** is under the last one.

## A role's panel

Click a role's card to open its panel on the right, with the cards beside it; in a window of 860 px or
narrower the panel takes their place until you close it. **×** or Esc closes it (Esc not while you edit the role: **Cancel**
does). It has four tabs:

- **Overview**: its category, what it may do, and its **Model** as four answers:
  **Which model**, **How hard it thinks**, **How much it reads** and **Who may move it** (and **Runs as**
  where a role can run inside the CLI). Click an answer, or **Edit**, to change it.
- **Instructions**: what the role is told.
- **Tools**: the tools it may use, grouped (Files, Commands, Web, Browser, Team, To-do, Memory). A
  click switches a tool on or off and saves at once. A role needs at least one tool. Every tile is
  yours, the built-in roles' too (since 0.2.1), and **Reset to default** gives a built-in role its own
  tools back (with **Look up**, and **Learn** in **Full**, while it uses a knowledge). A Tester without **Run commands** checks by reading. A role can do what its tiles say, and no more: the Reviewer and Security
  reviewer come with **Run commands** ticked, yours to untick, and Full auto's judge looks at their commands as at any agent's (for one on a CLI run Native, the CLI's [own check](../models/setup-cli.md#how-it-runs) does). Each looks
  at the work where it is, with no copy or branch of its own; give the role a tool that writes a
  file and it works as any agent that writes, on a branch of its own. The Orchestrator's
  tiles are its own too (since 0.2.1): as it comes it has every tile, so it does small jobs itself and decides
  what to hand on; untick **Write files**, **Edit files** and **Diagram pictures** and it hands every change
  on (it is told it has no tool that writes here: to hand a change to a role that writes, with no need to ask
  you, and not to make the change itself through a command). Without them it still runs commands where **Run commands** is ticked, reads the web and opens agents;
  a command can change files then, except on Codex, which starts in its read-only sandbox (its commands
  write nothing, test caches included).
  A sub-agent has its own role's tiles, never fewer because its opener lacks one - a Coder opened by an
  Orchestrator that cannot write still writes (its MCP servers are another matter: an agent has none its
  opener lacks, [MCP servers](../tools/mcp.md)). Web search, web requests, attachments, earlier output and
  diagram pictures you switch off for everyone on the [Tools page](../tools/built-in.md); any other tile
  (**Run commands**, **Write files**) you untick on each role that should not have it. A role an agent makes
  (`create_role`) gets no tool its maker's role lacks - but an expert it makes gets **Ask questions**, **Look up**
  and **Learn** all the same. No tile waits for your yes: what leaves the
  ordinary goes to Full auto's judge ([Permission levels](../use/permissions.md)). Below, the MCP servers and skills the
  role has; you change those on the Tools page.
  Two Memory tiles work only for a role that uses a knowledge here (its **Knowledge** tab): **Look up**
  ("in its knowledge's pages": a question looked up in the pages of the knowledge it uses) and **Learn**
  ("read its sources again": an expert reads its sources again and writes its guide). They are offered
  only then; a role given a knowledge gets **Look up** ticked, and **Learn** too in **Full** - untick
  them as any tile.
- **Knowledge**: a switch for each Knowledge topic. On, choose **Full** ("its whole guide at each
  step") or **Map** ("its guide, read when its work touches it"). Any role may use one in **Full**, a
  built-in one too: it is then an expert in it, and what it may do is still on its tiles.

## Editing a role

**Edit** opens the role's form:

- **Name**, and **What it does**: "The Orchestrator reads it to pick the role."
- **Category** and **Instructions**.
- **Model**: a card for each question. Each says one line; **Learn more** holds the rest.

  **Which model** asks **Who picks it?**, then only what that choice needs:

| Choice | What it needs | What it means |
|---|---|---|
| **Orchestrator** | **From** and **to** | "It picks a tier for each job, inside this range, and says why." (Given no why, the agent opens all the same: its **Details** say "no reason given".) |
| **As the chat** | nothing | "Whatever the chat's model picker says." |
| **One tier** | **Fast**, **Balanced** or **Strongest** | "Always this tier. The Orchestrator can't change it." |
| **One model** | a **Provider** and a **Model name** | "Always this model, whatever the job." |

  The Orchestrator itself has no **Orchestrator** choice. **Try first** lists up to 5 models from the
  team guide, tried in order before the choice above; **+ Add a model** adds one. See
  [Tiers](../models/tiers.md).

  Whatever the choice, an agent KOLONİ starts runs on a model you allowed for agents; where a
  provider has no list, on its Default. Where it has a list, that is a row with **Agents may use**
  on, the provider's **Default model** too only where it is such a row. Also when the Orchestrator
  goes on with an agent in a later answer: it runs on the model it ran on before if that model is
  still allowed for agents; otherwise on the tier's allowed model, or it is refused and says why.
  **Try first** passes over a model off the list. With no model named, it takes the list's model of
  its tier, else the allowed Default, else the list's first allowed model. Where nothing allowed is
  left for it (a role's **One model** off the list or switched off for agents, or a list with no
  allowed model), the agent does not open, and the Orchestrator is told what you can do about it. Not covered: a
  role run inside a CLI by the CLI itself (**Run inside the CLI**), a CLI's web search or page read, and a role
  set to a provider with no list whose **Agents may use this provider** is off - see
  [Agents may use](../models/tiers.md#agents-may-use).

  **How hard it thinks** (Thinking) is **Auto** or **One fixed level**, and one ladder of the levels Off
  to Max:

  - **Auto**: the agent that opens a sub-agent picks a level for each task: Low for reading or
    summarizing, Medium for normal code, High for hard bugs or design. The levels it may pick are shaded,
    from Low up to the one marked **most** (High unless you move it, or the nearest lower level a model
    without High takes); click a level to move it. Its pick, and its reason, show under **Details** in the
    agent's window. Auto never picks Off. If it picks nothing, KOLONİ sends Medium (or the most, where that
    is lower), and the agent's window says "Thinking Medium, KOLONİ's default for Auto (the opener gave no
    level)".
  - **One fixed level**: every task gets the level you click, any level its model takes; the
    Orchestrator doesn't change it.

  An agy model whose name ends in its level, such as `gemini-3.8-flash-low`, takes no other: it is sent
  none, and the agent's window says so. Under **How hard it thinks**, the role's Model
  card says "The model's own" and "its name sets its level: none is sent".

  A role from before may still have a most next to a fixed level, or a most of Off under Auto. A line
  under the ladder says so ("The Orchestrator may also go up to High (set earlier)"), and **Remove** takes
  it away.

  Struck levels are ones the role's model does not take, named under the ladder. A model without a level
  gets the nearest lower level it takes, never down to Off; one whose levels are not known gets none.
  Back to Auto, a most of Off, or one the model is known not to take, is taken away.

  Nobody opens the Orchestrator, so it has no **most**: a click sets its level, and with **Auto** no level
  of its own is sent, and the chat's level, or the model's own, applies.

  **How much it reads** (the context window) says the window found for its model, and where from. Past the
  % set in **Settings › How agents work** ("Summarise a long context at (%)", under More) KOLONİ summarizes the older part, unless its CLI
  keeps its own session: Claude Code compacts its own; Copilot's and Codex's start anew past that % of
  their bound ([Going on from the last answer](../models/setup-cli.md#going-on-from-the-last-turn)). Where the window is unknown there is no fullness meter and
  nothing is summarized early - but a CLI lead that starts each answer anew, which is summarized after its answer
  against the catalogue's window for its model where there is one, which only a very long chat reaches
  ([Set up a CLI](../models/setup-cli.md#going-on-from-the-last-turn)). **Set by hand** takes a window of your own.

  **Who may move it**: **Any provider in the team guide**, **Only these**, or **No one**. An agent that
  moves a sub-agent to another provider says why; given none, it opens all the same and its **Details**
  say "no reason given".

  **Run inside the CLI**: only when the agent that opens it runs in Claude Code or GitHub Copilot CLI run
  **Native** - Copilot where its provider is in the team guide. Cheaper, and counts neither as
  one of the answer's sub-agents nor toward a role limit; it is not its own agent on the canvas, and stops with the agent that opened it.
  Not for the Orchestrator. The agent's window and the
  canvas show it as an **own sub-agent**, "Checker (inside GitHub Copilot CLI)", with what it did inside
  it. It has its role's own tools only, each held as its agent's own tools are: none of KOLONİ's tools, which are its agent's, and no sub-agent of its own. In Copilot it
  runs on the agent's own model; Copilot is given only these roles, none of its built-in sub-agents, and
  opens one only while it waits for it - one it asks to open in the background, by another name, or
  with a model, level or anything else of its own choosing, is refused. Nothing asks you before one opens
  (0.2.1), as for a sub-agent KOLONİ opens.
- **It may**: **Read and search**, **Write code**, **Run commands**, **Use the web** (search, requests, read
  pages), or
  **Pick tools one by one**.
- **This role will** sums up what the role will do, as you change the form.

Press **Save**. A built-in role has **Reset to default**; your own has **Delete role**.

## A new role

**New role** (on the **Roles** tab) opens a form. "Agents in this role are opened by the
Orchestrator." Start from:

- **Blank**;
- **An expert**: a role that carries a whole knowledge and can be asked - made with reading, **Ask
  questions**, **Look up** and **Learn** ticked; give it more tiles as any role's;
- **A copy** of another role: it gets that role's servers, skills and knowledge.

Press **Create role**. An agent can also propose a role while it works: it is made at once (its **Create this
role?** card went with Auto-edit files in 0.2.1). A name is taken where another role's reads the same, whatever its case or a
look-alike letter - "çevirmen" beside "Çevirmen", "Docſ writer" beside **Docs writer** - for a new role,
a rename and an agent's proposal alike: pick another.

## History

The **History** tab shows what the roles did in the **Last 30 days** or **Last 7 days**: how many agents
were opened and ended done, and the answers the Orchestrator gave. Filter by role, or tick **Failed
only**. Each row shows when, the role, the chat, the model and how it
ended; click the chat to open it.

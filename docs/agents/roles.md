# Roles

A role says what an agent is for: a description, instructions, the tools it may use and, if you like, its own model.
Open **Agents** on the left rail. The tab **Roles** shows them all; **History** shows what they did.

## The roles

You talk to the **Orchestrator**. It does small jobs itself. It opens another role as a sub-agent when a part of the
work is a separate job for that role, or when a big job splits into independent parts. Which one is its judgement. You
steer it in three ways:

- **Name a role in your message**: "have the Reviewer look at it".
- **Switch a role off** on its card. The Orchestrator then opens it only in a chat where you name it, in a message (one you
  send into a running answer too) or in your answer to its question. Named once, it stays open in that chat, and in no other. Say "do not use it any more" and the
  Orchestrator closes it there again, until you next name it.
  To say it for every chat of the project, say so: "in this project never use the Translator". Switching it off after you
  named it closes it there too. A name in text you pasted does not count.
- **Say an order of work**: a spec first, then the build, then a review ([Which way to
  work](which-way.md#an-order-of-work-that-sticks)).

The Orchestrator is always on. Every other role can be switched off.

KOLONİ comes with 31 roles, grouped here by what they do. As they come, those marked ✎ can change files, and those marked ▶ can run commands.

**Plan and find out**

| Role | What it is for |
|---|---|
| **Orchestrator** ✎ ▶ | Talks with you and carries the work, alone or by handing parts on |
| **Planner** | Breaks a job into steps and says which role does each |
| **Researcher** | Finds things out in the code and on the web, with its own browser |
| **Architect** | Designs how something should be built and weighs the options |
| **Spec writer** ✎ | Makes a request precise: requirements and test scenarios |
| **Hive keeper** | Turns a goal into To-do tasks, each with what makes it done, in order |
| **Scout** | Keeps watch on the To-do list: vague, duplicate, stale and blocked tasks |

**Build**

| Role | What it is for |
|---|---|
| **Coder** ✎ ▶ | Writes and changes code |
| **Debugger** ✎ ▶ | Finds why something fails and fixes the cause |
| **Refactorer** ✎ ▶ | Simplifies code without changing what it does |
| **UI designer** ✎ | Designs and fixes how a page looks and reads |
| **Designer** ✎ | Makes standalone designs, page mockups and slide decks as HTML |
| **DevOps** ✎ ▶ | Looks after CI, Docker, build and deployment scripts |
| **Dependency keeper** ✎ ▶ | Updates dependencies, checks licences and security notices |
| **Database engineer** ✎ ▶ | The schema, migrations and queries |
| **Performance engineer** ✎ ▶ | Measures where time or memory goes and removes the bottleneck |

**Check**

| Role | What it is for |
|---|---|
| **Tester** ▶ | Runs the tests and reports what passes and fails |
| **Reviewer** ▶ | Reviews changes and reports problems |
| **Security reviewer** ▶ | Reviews code for security problems |
| **Accessibility reviewer** | Reviews a site against WCAG 2.2 AA |

**Write**

| Role | What it is for |
|---|---|
| **Docs writer** ✎ | Writes and updates documentation |
| **Translator** ✎ | Translates interface text and documents |
| **Summarizer** ✎ | Turns long work or a discussion into a short summary |
| **Copywriter** ✎ | Writes a site's headlines, buttons and messages |
| **SEO specialist** ✎ | Makes a site easy to find: titles, meta, sitemap |

**Data and machine learning**

| Role | What it is for |
|---|---|
| **Data analyst** ✎ ▶ | Reads data, analyses it and shows a chart |
| **Data engineer** ✎ ▶ | Builds and changes data pipelines |
| **Data scientist** | Designs the experiment and says what the results show |
| **ML engineer** ✎ ▶ | Writes training and evaluation code |
| **Model evaluator** ▶ | Runs a model's evaluation and compares it with the one before |
| **MLOps engineer** ✎ ▶ | Looks after the model registry, deployment and monitoring |

A role of your own that already had the name of a new built-in one keeps it; the built-in one then has "(built-in)"
after its name.

On the page the roles are cards in categories: **Plan**, **Build**, **Data**, **ML**, **Ops**, **Check** and **Write & keep up**, and your own. **Filter roles…** searches names and descriptions. Drag a card to another
category to move it. A role in **Check** ends its report with findings for the other roles; the others report in their own
words. A category's **⋯** renames, colours, moves or deletes it (one you made, once it is empty).

## A role's panel

Click a card to open the role's panel.

| Tab | What it shows |
|---|---|
| **Overview** | Its category, what it may do, and its **Model** |
| **Instructions** | What the role is told. Left empty, it is told what stands under **What it does** (not the Orchestrator) |
| **Tools** | The tools it may use. Under them, its MCP servers and skills, which you change on the **Tools** page |
| **Knowledge** | Which [knowledge](../knowledge.md#giving-knowledge-to-a-role) it uses, in **Full** or as a **Map** |

### What a role may do

On **Tools**, click a tile to switch it on or off. It is saved at once. The groups are Files, Commands, Web, Browser,
Computer (on Windows and a Mac), Team, To-do and Memory ([every tool](../tools/built-in.md#every-tool-by-group)). A role needs at least one.
**Reset to default** gives a built-in role its own tiles back.

- **A role can do what its tiles say.** But **Run commands** is a wide one: a command can change files even where **Write
  files** is off. Only Codex starts such a role in its read-only sandbox. There its commands can write
  temporary files, in a folder of their own, so the project's tests can run (Codex 0.179.0; one that does not know such
  a folder writes nothing at all). KOLONİ removes the folder at the end; on Windows what a test left in it may stay in
  your temp folder.
- **No tile waits for your yes.** What leaves the ordinary goes to Full auto's judge ([Permission
  levels](../use/permissions.md)).
- **Writing means a branch.** A role that can write files works on a branch of its own. One that cannot looks at the work
  where it is, and the Orchestrator reads "changes no files" beside it when it picks a role.
- **The Orchestrator** comes with every tile. To have it hand every change on, untick **Write files**, **Edit files**
  and **Diagram pictures**. It is then told not to make the change through a command.
- **A sub-agent has its own role's tiles**, also those its opener lacks. MCP servers differ: an agent has none its
  opener lacks ([MCP servers](../tools/mcp.md)).

## Editing a role

**Edit** opens the form: **Name**, **What it does** ("The Orchestrator reads it to pick the role."), **Category**,
**Instructions**, the **Model** cards, and **It may** for its tools. **This role will** sums it up. Press **Save**. **Reset
to default** brings a built-in role back; your own has **Delete role**.

### Which model

| Who picks it | What it means |
|---|---|
| **Orchestrator** | It picks the model for each job, and says why ([how](../models/tiers.md#how-the-orchestrator-chooses)). Where it names none, the tier lists are tried between **From** and **to** |
| **As the chat** | Whatever the chat's model picker says |
| **One tier** | Always **Fast**, **Balanced** or **Strongest**, also when you name a model in the chat |
| **One model** | Always this model of this provider |

**Try first** lists up to 5 models that are tried before that choice. The Orchestrator itself has no **Orchestrator**
choice.

An agent runs only on a model you allowed for agents ([Agents may use](../models/tiers.md#agents-may-use)). Where none
is left for it, it does not open, and the Orchestrator is told what you can do.

??? note "What this limit does not cover"
    A role run inside a CLI by the CLI itself, a CLI's web search or page read, and a role set to a provider with no
    model list whose **Agents may use this provider** is off.

### How hard it thinks

- **Auto**: the agent that opens it picks a level for each task together with the model, from Low up to the level marked **most** (High unless
  you move it). Without a pick, KOLONİ sends Medium.
- **One fixed level**: every task gets the level you click.

Struck levels are ones the model does not take; it gets the nearest lower one. The Orchestrator has no **most**, since nobody opens
it: on **Auto** the chat's level, or the model's own, applies. The pick stands on the agent's line in the chat, and under
**Details** in its window.

??? note "Special cases"
    An agy model saved by a name that ends in its level, such as `gemini-3.8-flash-low`, is sent none: pick
    `gemini-3.8-flash` to choose the level here. A model whose levels are not
    known is sent none. An older role may still say "The Orchestrator may also go up to High (set earlier)"; **Remove**
    takes that away.

### How much it reads

The model's context window, and where KOLONİ found it. Past **Summarise a long context at** (Settings › How agents
work, under Rarely needed) KOLONİ summarizes the older part, unless the CLI does so in a session of its own ([Going on from the last
answer](../models/setup-cli.md#going-on-from-the-last-turn)). Where the window is unknown, nothing is summarized early: use **Set by
hand**.

### Who may move it

Whether an agent may open this role on another provider: **Any provider in the team guide**, **Only these**, or **No
one**.

### Run inside the CLI

Lets Claude Code or GitHub Copilot, run **Native**, open the role as a sub-agent of its own. It is cheaper. In return it
gets none of KOLONİ's tools, has no place of its own on the canvas, does not count toward the limits on sub-agents, and
stops with its opener. In Copilot it runs on the opener's model. Not for the Orchestrator.

## A new role

1. On the **Roles** tab, press **New role**.
2. Start from **Blank**, **An expert** (it carries a [knowledge](../knowledge.md#experts) and can be asked) or **A
   copy** of a role, with its servers, skills and knowledge.
3. Under **It may**, choose **Read and search**, **Write code**, **Run commands** and **Use the web**, or **Pick tools
   one by one**. The browser and the computer tools are only in the last.
4. Press **Create role**.

An agent can make a role too, at once and without asking you. The role gets no tool its maker lacks; an expert gets **Ask
questions**, **Look up** and **Learn** all the same. A name that reads like another role's is refused.

## History

What the roles did in the **Last 30 days** or **Last 7 days**: when, the role, the chat, the model and how it ended.
Filter by role, or tick **Failed only**. Click a chat to open it.

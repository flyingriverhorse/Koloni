# Roles

A role says what an agent is for: a description, instructions, the tools it may use and, if you like, its own model.
Open **Agents** on the left rail. The tab **Roles** shows them all; **History** shows what they did.

## The roles

You talk to the **Orchestrator**. It does small jobs itself. It opens another role as a sub-agent when a part of the
work is a separate job for that role, or when a big job splits into independent parts. Which one is its judgement. For
more than a small change it is told to look at a good example of its kind first, and to use the result as you would
before it shows it to you. Where it is a matter of taste, it is told to show you an early version with its own pick.

You steer it in three ways:

- **Name a role in your message**: "have the Reviewer look at it".
- **Switch a role off** on its cell. The Orchestrator then opens it only in a chat where you name it, in a message (one you
  send into a running answer too) or in your answer to its question. Named once, it stays open in that chat, and in no other. Say "do not use it any more" and the
  Orchestrator closes it there again, until you next name it.
  To say it for every chat of the project, say so: "in this project never use the Translator". Switching it off after you
  named it closes it there too. A name in text you pasted does not count.
- **Say an order of work**: a spec first, then the build, then a review ([Which way to
  work](which-way.md#an-order-of-work-that-sticks)).

The Orchestrator is always on. Every other role can be switched off.

KOLONİ comes with 31 roles, grouped here by what they do. As they come, those marked ✎ can change files, and those marked ▶ can run commands. Those marked with both can use the web and open sub-agents too.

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
| **Tester** ▶ | Runs tests, or uses the app as the person it is made for, and reports what passes and fails |
| **Reviewer** ▶ | Reviews changes and reports problems |
| **Security reviewer** ▶ | Reviews code for security problems. The Orchestrator is told to open it unasked for work on passwords, sign-in, permissions, secrets, payments or input from outside; a small model may leave it out, so ask for it where it matters |
| **Accessibility reviewer** | Reviews a site against WCAG 2.2 AA |

After a big change you can see, the Orchestrator is told to have a Tester try it as the person it is made for would, from
start to end. What a Tester or Reviewer finds is mended and looked at again, by the same agent or a new one, until
nothing more is wrong. A later look keeps to what was mended: what it finds new beside what you asked for goes on the
To-do list. All this takes longer: say so where you want it quick. What is only a matter of taste may stay, and the answer
names it.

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

## The page

![The Agents page: each role a six-sided cell in its category's frame, and the Reviewer read beside them](../images/agents-page.png)

The **Orchestrator** has the row on top, with how many agents are at work as you open the page. Under it each role is a
six-sided cell, in the frame of its category: **Plan**, **Build**, **Data**, **ML**, **Ops**, **Check** and **Write & keep up**, and your
own. The sides of a cell say what the role can do:

| Side | The tools it stands for |
|---|---|
| **Read files** | List folders, Read files, Search, Look at images |
| **Change files** | Write files, Edit files |
| **Run commands** | Run commands |
| **Use the web** | The group Web |
| **Use a screen** | The groups Browser and Computer |
| **Open agents** | Open sub-agents |

A lit side: it can. A dotted one: with a part of those tools. An empty one: it cannot. The same is said in words when you
open the role, and to a screen reader on each cell. A tool switched off on the [Tools page](../tools/built-in.md) lights
no side: no role can use it, and the side says **off on the Tools page**.

In the cell stand the role's name, the first words of what it does, and the model it last ran on, or the rule you set
for it, such as **Always strongest**. Its switch turns the role on and off and opens nothing.

- **Find a role** searches names and what they do. **Off** shows only the roles switched off, and **Who can** those that
  can change files, run commands, use the web, use a screen or open agents.
- Drag a cell to another frame to move the role, or pick its **Category** in the panel. It keeps its tools. A line
  at the foot of the page says where it is now, with **Undo**.
  A role in **Check** ends its report with findings for the other roles; the others report in their own words.
  When one looks again, its row shows what it found last.
- A frame's **⋯** renames, colours, moves or deletes the category (one you made, once it is empty) and folds the others.

## A role's panel

Click a cell to read the role beside the others. On a narrow window it stands under them, with **Back to the roles**.
Every change is saved at once, and the line over the tab says what was saved, with **Undo**. Undo takes back that
change and no other. Only the role's words have a **Save**.

A role can be open in two windows. A change goes over the role as it is by then, so a permission you took away in one
window does not come back with something you change in the other. Where both change the same thing, the first stays and
the page says so. An Undo or a **Reset to default** does nothing where the role was changed somewhere else first: look
at it as it is now, and press **Reset to default** again if you still want it.

| Tab | What it shows |
|---|---|
| **Overview** | What it can do, its model, its category; **Make a copy**, and **Reset to default** or **Delete role** |
| **Instructions** | Its name, what it does ("The Orchestrator reads it to pick the role.") and what it is told, with **Save**. Left empty, it is told what stands under **What it does** (not the Orchestrator you talk to) |
| **Tools** | The tools it may use, one by one. Under them, its MCP servers and skills, which you change on the **Tools** page |
| **Knowledge** | Which [knowledge](../knowledge.md#giving-knowledge-to-a-role) it uses, in **Full** or as a **Map** |
| **Lately** | Its last jobs: the task, the model, how hard it thought, why that model, when, and how it ended. Click one to open its chat |

### What to write as instructions

Say what a good model would not do by itself: how the role tries what it reports, what to hand back, what it must not
touch, how it knows it is done. Two or three sentences are enough. Leave out today's files and goal, as each task says
them. For example:

> Check subtitles against the film's script. Work out overlaps and reading speed with a small script, not by eye; read
> the words yourself. Report each fault with its time, the line as it is and as it should be, and say how many lines you
> checked and which you could not judge. Change no file.

Give the role the tools for that too: this one needs **Read files** and **Run commands**.

What you typed and did not save stays while KOLONİ's page is open, also when you look at another role or another page:
back on **Agents**, that role is open on what you typed. **Save** keeps it, **Cancel** throws it away.

### What a role may do

On **Overview**, press a side of the big cell. Where the role has none of its tools, that gives all of them. Where it has
some or all, that takes them away. Point at it first: the line under the cell names each tool that will move, and for
**Use a screen** which work in a browser and which on your computer. On **Tools** a tile moves one tool. The groups there
are Files, Commands, Web, Browser, Computer (on Windows and a Mac), Team, To-do and Memory ([every
tool](../tools/built-in.md#every-tool-by-group)). A role needs at least one, so the last one cannot be turned off.
**Reset to default** gives a built-in role its own words, tools and category back.

- **A tool switched off on the [Tools page](../tools/built-in.md#the-switches)** is given to no role. Its tile stays ticked
  here and says **off on the Tools page**.
- **A role can do what its tools say.** But **Run commands** is a wide one: a command can change files even where
  **Change files** is off. Only Codex starts such a role in its read-only sandbox. There its commands can write
  temporary files, in a folder of their own, so the project's tests can run (Codex 0.179.0; one that does not know such
  a folder writes nothing at all). KOLONİ removes the folder at the end; on Windows what a test left in it may stay in
  your temp folder.
- **No tool waits for your yes.** What leaves the ordinary goes to Full auto's judge ([Permission
  levels](../use/permissions.md)). On a CLI run **Native**, the CLI's own check looks at its own tools.
- **On a CLI run Native** an empty tile takes the CLI's own tool of that kind too: commands, the web and opening agents.
  A few it cannot take. The **Tools** tab names those of this role in a line, and has no line where every tile holds
  ([Tiles on a Native CLI](#tiles-on-a-native-cli)).
- **Writing means a branch.** A role that can write files or run commands works on a branch of its own. One that can do
  neither looks at the work where it is, and so do the built-in **Reviewer** and **Security reviewer**, their commands
  too. Beside a role that cannot write files the Orchestrator reads "changes no files" when it picks one.
- **The Orchestrator** comes with every tool. To have it hand every change on, untick **Write files**, **Edit files**
  and **Diagram pictures** on its **Tools** tab. It is then told not to make the change through a command.
- **A sub-agent has its own role's tools**, also those its opener lacks. MCP servers differ: an agent has none its
  opener lacks ([MCP servers](../tools/mcp.md)).

### Tiles on a Native CLI

| Empty tile | Claude Code | Codex | Copilot | agy |
|---|---|---|---|---|
| **Search the web** | does not search | does not search | does not search | does not search |
| **Web requests** and **Read pages**, both | opens no page | its search, where the role has it, still opens pages | opens no page | opens no page |
| **Open sub-agents** | opens none but the one that reads a page, where the role may open pages | opens none in any case | opens none | opens none |
| Reading files | still reads | still reads, by command, where the role has **Run commands** | still reads | still reads |
| One of **Write files** and **Edit files** | still does both | holds | still does both, where the role has **Run commands** | still does both |

- **A role with Run commands** can reach the web by a command, on every model. Switch the web off on the [Tools
  page](../tools/built-in.md#the-switches) to have such a command refused.
- **While the Orchestrator plans** it has no web tools, on a CLI run Native either. Only where you asked for [several
  plans](../use/candidates.md#with-plan-first-on-the-candidates-write-plans) does a CLI run Native keep its own.
- **Codex** leaves its connected apps off too where the role has not both, the search and a tile that opens pages. That it leaves
  its search and its apps off is not measured for Native.
- **An agy provider saved to only read** does not ask KOLONİ about its own tools: there the web tiles take nothing from it.

## Editing a role

On **Overview** each question about the model is one line with its answer. Click it to change the answer.

### Which model

| Who picks it | What it means |
|---|---|
| **Orchestrator** | It picks the model for each job, and says why ([how](../models/tiers.md#how-the-orchestrator-chooses)). Where it names none, the tier lists are tried between **From** and **to** |
| **As the chat** | Whatever the chat's model picker says |
| **One tier** | Always **Fast**, **Balanced** or **Strongest**, also when you name a model in the chat |
| **One model** | This model of this provider, unless you name another in the chat |

**Try first** lists up to 5 models that are tried before that choice. The Orchestrator itself has no **Orchestrator**
choice.

An agent runs only on a model you allowed for agents ([Agents may use](../models/tiers.md#agents-may-use)). Where none
is left for it, it does not open, and the Orchestrator is told what you can do.

??? note "What this limit does not cover"
    A role run inside a CLI by the CLI itself on a model your list does not name, a CLI's web search or page read, and a
    role set to a provider with no model list whose **Agents may use this provider** is off.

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

Each agent reads as much as the model it runs on, so a role has no number of its own. The list shows every model the role
may run on, with its number and where that is from. You need to set nothing: the number is found by itself.

Press **Change**, or **not known, set it** where none was found, to type your own. Do that for a model server that does
not say its size, or where a CLI takes less than its model's catalogue says. Your number is kept on the model, for every
role and chat that runs on it, and is used before the one found. It may be from 1,000 to 100,000,000 tokens, typed as
`200000`, `200,000` or `200.000`. **Back to automatic** takes it away. **Esc** and
**Close** save nothing.

Past **Summarise a long context at** (Settings › How agents work, under Rarely needed) KOLONİ summarizes the older part,
unless the CLI goes on in a session of its own ([Going on from the last
answer](../models/setup-cli.md#going-on-from-the-last-turn)). Where the number is not known, nothing is summarized early.

### Who may move it

Whether an agent may open this role on another provider: **Any provider in the team guide**, **Only these**, or **No
one**.

### Runs as

**Its own agent**, or, with **Run inside the CLI of the agent that opens it** ticked, a helper inside the CLI: Claude Code
or GitHub Copilot, run **Native**, may then open the role as a sub-agent of its own. It is cheaper. In return it works
without its skills, MCP servers, knowledge, thinking level and KOLONİ's own tools, has no place of its own on the canvas,
does not count toward the limits on sub-agents, and stops with its opener. In Copilot it runs on the opener's model. In
Claude Code a role with web tools opens as its own agent where its opener has none. Not for the Orchestrator.

### Safety stop

The most tokens one agent of the role may use ([What stops an agent](step-limits.md#what-holds-an-agent)). Empty: no limit.

## A new role

1. On the **Roles** tab, press **New role**, or the one in a category's frame.
2. Start from **Blank**, **An expert** (it carries a [knowledge](../knowledge.md#experts) and can be asked) or **A
   copy** of a role, with its tools, model, servers, skills and knowledge.
3. Give it a name, and under **It may** press the sides it needs, or **Pick tools one by one**. A new role has only the
   tools you give it here.
4. **This role will** sums it up. Press **Create role**: there is no role before that. Until it has a name and a tool,
   the button is off, and what is missing stands beside it.

**Close** leaves what you filled in for later: **New role** shows it again, also after another page. **Cancel** throws it
away.

### A role for one chat

When no role fits, an agent can make one just for this chat. It is told to use a fitting role first, and to write the new
one as [above](#what-to-write-as-instructions). Open **Made a role for this chat** to see its tools,
MCP servers, skills and model. It can only use tools, servers and skills its maker still has and you have switched on.
Its model must be open to agents. An expert may have **Ask questions**, **Learn** and **Look up** beside that, and its maker
needs the web tools its sources call for.

A role that only looks and reports can be made as a checker. KOLONİ then asks it for findings as it asks a **Tester**,
keeps them with the agent, and the Orchestrator can hand them to the one who mends them. A test run of its own that
failed counts as a finding too. Whether to make it one is the maker's judgement. Once you keep it, it stands in **Check**.

If the role would help in other chats, the Orchestrator asks whether to keep it. Ask for somebody for work that comes back,
and where no role fits it is told to make the role first, have an agent in it do this round, and ask. For example:
*I need somebody to check our price list every month.* So the role has done the work once before you decide. A new chat
does not know what the Orchestrator promised in this one; a role you keep is there. Nothing runs by itself: next month,
open a chat and ask for the work.

The Orchestrator is told which roles are your own, kept or made on **Agents**, and to open one for the work it is for,
also where you do not name it. That takes longer than doing it itself. For it not to be used, switch the role off.

The question says why. Open **What it is told, and all it may use** to read the role's instructions, tools and sources first.
**Keep this role** adds it to **Agents** for every chat, with no more than what is shown there. If its maker has lost a
tool since, or its model is closed to agents now, the role goes without it. If you do nothing, the role goes when the
chat is deleted. What an expert learned stays on the project's **Knowledge** page.

If a name is taken only in another chat, the new role gets a number, including when you create it on **Agents**.

## History

What the roles did in the **Last 30 days** or **Last 7 days**: a bar for each role, then the jobs, each with when, the
role, the chat, the model and how it ended. Tick **Failed only** for those that failed, and click a chat to open it.

Press a role's bar to see its jobs alone and, beside them, its record of the last 30 days model by model: how many ran and
how they ended, and under **Steps, tokens and cost** what they took. Where not every agent reported a number, the line says
so and shows none.

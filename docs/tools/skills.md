# Skills

A skill is a folder with a `SKILL.md`: instructions for one kind of work, with files beside it. **Tools** › **Skills** is
one shelf for all of them. The Orchestrator and every agent see each skill that is switched on, by its name and one line,
and read the whole of it when their work is of that kind.

!!! warning "A skill steers every agent that reads it"
    Its text is what those agents are told, and its scripts are programs that run on your computer. Read a skill before
    you add it.

## The shelf

Each jar is a skill, with its name on the label. The colour of the honey only tells two jars apart.

![The Skills tab: each skill a jar with who read it lately on the shelf's edge, and the panel of the open one](../images/tools-skills.png)

| You see | It means |
|---|---|
| A bee, and a role's name under the jar | An agent in that role read the skill in the last 30 days. More than six bees are said in words |
| "Not read lately" | No agent read it in the last 30 days |
| An empty jar | It is turned off: no agent sees it |

Press a jar to open its panel: what the skill is for, where it came from, who read it and in how many jobs, **Read it** for
its whole text, **Turn off** and **Remove**. **Turn off** acts at once, for agents at work too. Only a Claude Code at work
run **Native** keeps the skill until its next answer. Removing asks first, and deletes KOLONİ's copy.

## Adding a skill

**What else should they know how to do?** lists ready skills by what they do. Search them at the top of the page.

1. Press **Add**. KOLONİ reads the skill from GitHub. Nothing is added yet.
2. Look at the card: the licence, the files, which of them run as programs, and what was not copied. **Show SKILL.md**
   shows the text.
3. Leave **Run the scripts of … without asking** ticked only if you have read the scripts. It is on at first.
4. Press **Add skill**. It is on the shelf, and every agent sees it.

For a skill of your own:

1. **Tools** › **Add your own** › **A skill · from a folder or GitHub**.
2. Give a folder's path and press **Read the folder**, use **Choose folder…** (at most 5 MiB) or **Upload .zip…** (at most 25
   MiB), or give a public GitHub address and press **Read from GitHub**.
3. Look at the same card, then press **Add skill**, or **Replace skill** for one you have already.
4. Its jar opens, and every agent sees it.

KOLONİ keeps its own copy, which no agent writes. Secrets, links and special files are not copied.

!!! note "Skills in your project's `.claude/skills`"
    KOLONİ's agents do not use them. To have one used, add its folder to the shelf as above.

## Who reads a skill { #giving-a-skill-to-roles }

The model does, by the skill's one line. So the line matters: it should say for which work the skill is. A line longer than
400 characters is cut in the list.

You need not name one: the Orchestrator and every agent are told to open those that are for the work first, and the
Orchestrator names them to the agent it hands the work to. A small model may still leave one unopened on a small job. To be
sure of one, name it yourself: "write the letter with the company-letter skill".

An agent reads a skill with `use_skill`, and runs its scripts with `run_skill_script` where its role has **Run commands**.
A skill that asks for a tool or an MCP server the agent does not have is not given to it. The agent's **Details** say which,
and why. Tools named only in the skill's text are not checked.

??? note "In a CLI run Native"
    | CLI | How it has the skills |
    |---|---|
    | Claude Code | As skills of its own, named `koloni:…`. Where the project has its own `.claude` skills, your own setup is on, or Claude Code is older than 2.1.311, KOLONİ's `use_skill` and `run_skill_script` |
    | Codex, Copilot, agy | KOLONİ's `use_skill` and `run_skill_script` |
    | Codex, for a role without **Write files** or **Edit files** | `use_skill` only |
    | agy set to **Reads with its own tools** | `use_skill` only |
    | agy older than 1.4.9, or a model that takes no tools | The names and lines only. It cannot open one, and says so in its answer when its work needed it |

    A Claude Code in a role without **Run commands** or without **Write files** and **Edit files** opens only the skills KOLONİ
    gives it. Its other skills, built in or your own, can run a command as they open, before KOLONİ sees it.

## Scripts

Files ending in `.py`, `.js`, `.mjs`, `.cjs`, `.sh` or `.ps1` are scripts. No card waits for you before one runs.

| The script | What happens |
|---|---|
| **Run without asking** is chosen | It runs, for every agent with **Run commands** |
| **A second model looks at each run first** is chosen | Full auto's judge reads the script before each run, and refuses one that does harm. Claude Code run **Native** runs it as its own command, under its own check |
| A file of the skill changed since you added it | The judge looks, told so |
| An agent runs it with arguments | The judge looks, as at any command. [What never runs](../use/permissions.md#what-never-runs) holds |

Where the judge is off or cannot look, the script runs ([Known limits](../reference/known-limits.md#commands)).

??? note "Which Python runs a script"
    The first one on your PATH that starts. On Windows the Microsoft Store's stand-in is passed over: KOLONİ takes `py -3`,
    else the Python it was made from itself, without KOLONİ's packages. Where none starts, the agent is told so.

    Arguments reach a script as they are, with no shell between. A `.ps1` gets them as PowerShell reads them.

## When an agent adds a skill { #when-an-agent-proposes-a-skill }

An agent can add a skill from GitHub with **New skills**. No card asks you. The judge looks first and is told to refuse it
unless you asked for that skill. Where the judge is off or cannot look, the skill is added, and the row says so.

Once added it is on the shelf for every agent. Its scripts go to the judge at each run, until you choose **Run without
asking** in its panel. Read a skill an agent added, and turn it off or remove it if you do not want it.

## The ready skills

They are public skills from four places. KOLONİ reads them as they are on GitHub that day, and keeps the copy you were shown.

| Skill | What it does | From |
|---|---|---|
| `frontend-design` | Gives a page a look of its own, not one like every other | [Anthropic](https://github.com/anthropics/claude-plugins-official), Apache 2.0 |
| `ponytail` | Makes the smallest change that does the whole job | [ponytail](https://github.com/DietrichGebert/ponytail), MIT |
| `ponytail-review` | Finds what a change got wrong, and what it could do without | ponytail |
| `brainstorming` | Asks how it goes today before it designs anything | [KOLONİ](https://github.com/flyingriverhorse/Koloni/tree/main/skills), after superpowers, MIT |
| `writing-plans` | Writes plans that several agents can work from side by side | KOLONİ, after superpowers, MIT |
| `test-driven-development` | Writes the test first, then the code | [superpowers](https://github.com/obra/superpowers), MIT |
| `requesting-code-review` | Has its work looked at before calling it done | superpowers |
| `receiving-code-review` | Checks whether a remark is right before acting on it | superpowers |
| `systematic-debugging` (has scripts) | Finds why something broke before anything is changed | superpowers |
| `verification-before-completion` | Runs the check before it says "it works" | superpowers |

**`brainstorming` and `writing-plans`** are superpowers' own, changed for KOLONİ. You still approve on the
[card](../use/plan-first.md), and the documents go to `.koloni/`:

- With `brainstorming` on the shelf, the Orchestrator turns [Spec and plan](../use/plan-first.md#spec-and-plan) on when you
  bring something that is not settled yet. Its first question is how it goes today, not which solution you want. Write "just
  do it" to go without. The chat keeps Spec and plan until you turn it off in the level's menu. For something you choose by
  eye, such as a page, it draws two or three drafts and shows them beside the chat. They stay in `.koloni/drafts/`; delete
  them when you like.
- With `writing-plans`, the part under **Details** settles the names, values and expected results that the agents share, so
  more of them can work side by side. It gets longer; you need not open it.

Do not add superpowers' own two beside them: they ask in the chat and write to other folders. Leave `using-superpowers`,
`executing-plans` and `subagent-driven-development` off too: the last one kept a branch and notes of its own beside KOLONİ's
in a trial. Skills written for Claude Code's own worktrees and sub-agents fit KOLONİ poorly.

## How a skill did

The panel says who read it: "Read in 4 jobs in the last 30 days: Coder 3, Worker 1".

**How it did** shows each model and role that read it, with **Taken in**, **Cost** and **Steps** once there are 5 jobs or
more.

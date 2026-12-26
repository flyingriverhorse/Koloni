# Skills

A skill is a folder with a `SKILL.md`: instructions for one kind of work, with files beside it. A role that has a skill
is told about it and can use it.

!!! warning "A skill steers every agent that has it"
    Its text is what those agents are told, and its scripts are programs that run on your computer. Read a skill before
    you add it, and give it only to the roles that need it.

## The shelf

**Tools** › **Skills** is a shelf of jars. Each jar is a skill, with its name on the label. The colour of the honey only
tells two jars apart.

![The Skills tab: each skill a jar with who knows it on the shelf's edge, and the panel of the open one](../images/tools-skills.png)

| You see | It means |
|---|---|
| A bee, and a role's name under the jar | An agent in that role can use the skill. More than six bees are said in words |
| "No one knows it yet" | No role has it |
| "Coder can't use it yet" | The role has it, but lacks a tool or an MCP server the skill asks for. The panel says which |
| An empty jar | It is turned off: no agent is given it |

Press a jar to open its panel: what the skill is for, where it came from, how often it was read, **Read it** for its whole
text, **Turn off** and **Remove**. Removing asks first. It takes the skill from every role and deletes KOLONİ's copy.

## Adding a skill

**What else should they know how to do?** lists ready skills by what they do. Search them at the top of the page.

1. Press **Add**. KOLONİ reads the skill from GitHub. Nothing is added yet.
2. Look at the card: the licence, the files, which of them run as programs, and what was not copied. **Show SKILL.md**
   shows the text.
3. Leave **Run the scripts of … without asking** ticked only if you have read the scripts. It is on at first.
4. Press **Teach it to the Coder** (or the role it names). The skill is added and that role knows it.

For a skill of your own:

1. **Tools** › **Add your own** › **A skill · from a folder or GitHub**.
2. Give a folder's path and press **Read the folder**, use **Choose folder…** (at most 5 MiB) or **Upload .zip…** (at most 25
   MiB), or give a public GitHub address and press **Read from GitHub**.
3. Look at the same card, then press **Add skill**, or **Replace skill** for one you have already.
4. Its jar opens. Say under **Who knows this** which roles may use it.

KOLONİ keeps its own copy, which no agent writes. Secrets, links and special files are not copied.

## Giving a skill to roles

Press a role under **Who knows this** to teach it the skill, and again to take it away. **Teach it to others** shows every
role. If a role lacks tools the skill needs, the panel says so and offers to give them. Tools named only in the skill's text
are not checked.

An agent is told each skill's name and one line. It reads the rest with `use_skill`, and runs its scripts with
`run_skill_script` where its role has **Run commands**.

??? note "In a CLI run Native"
    | CLI | How it has a skill |
    |---|---|
    | Claude Code | As a skill of its own. Where it cannot, for example because the project has its own, the text is in its instructions |
    | Codex, Copilot, agy | KOLONİ's `use_skill` and `run_skill_script`. Not tried yet with agy |
    | Codex, for a role without **Write files** or **Edit files** | `use_skill` only |
    | agy set to **Reads with its own tools** | `use_skill` only |
    | agy older than 1.4.9 | The text in its instructions. It cannot open the other files |

## Scripts

Files ending in `.py`, `.js`, `.mjs`, `.cjs`, `.sh` or `.ps1` are scripts. No card waits for you before one runs.

| The script | What happens |
|---|---|
| **Run without asking** is chosen | It runs |
| **A second model looks at each run first** is chosen | Full auto's judge looks at each run, and refuses it unless your words ask for that script |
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

Say who it is for: "add it for the Coder". Added for no role, no agent uses it. Its scripts go to the judge at each run,
until you choose **Run without asking** in its panel. Read a skill an agent added, and remove it if you do not want it.

## The ready skills

They come from [superpowers](https://github.com/obra/superpowers), a public set of skills under the MIT licence. KOLONİ reads
them as they are on GitHub that day, and keeps the copy you were shown.

| Skill | What it does | Good for |
|---|---|---|
| `test-driven-development` | Writes the test first, then the code | Coder |
| `requesting-code-review` | Has its work looked at before calling it done | Coder |
| `receiving-code-review` | Checks whether a remark is right before acting on it | Coder |
| `systematic-debugging` (has scripts) | Finds why something broke before anything is changed | Debugger |
| `verification-before-completion` | Runs the check before it says "it works" | Tester |

Do not give a workflow skill (`brainstorming`, `writing-plans`, `using-superpowers`) to the Orchestrator: it then plans and
decides in your place. Skills written for Claude Code's own worktrees and sub-agents fit KOLONİ's roles poorly.

## How a skill did

The panel says how many agents that had the skill read it: "Read in 4 of 6 jobs in the last 30 days". "Given in full in the
brief" means the agent could not open skills, so it got the whole text.

**How it did** shows each model and role, with **Taken in**, **Cost** and **Steps** once there are 5 jobs or more. For a skill
that was "given, not read" the numbers say little.

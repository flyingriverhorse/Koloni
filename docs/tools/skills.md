# Skills

A skill is a folder with a `SKILL.md`: instructions for one kind of work, with files beside it. A role that has a skill
is told about it and can use it.

!!! warning "A skill steers every agent that has it"
    Its text is what those agents are told, and its scripts are programs that run on your computer. Read a skill before
    you add it, and give it only to the roles that need it.

## Adding a skill

1. **Tools** › **Skills** › **Add** › **A skill · from a folder or GitHub**.
2. Give a folder's path and press **Read the folder**, use **Choose folder…** (at most 5 MiB) or **Upload .zip…** (at most 25
   MiB), or give a public GitHub address and press **Read from GitHub**.
3. Look at the card: the licence, the files, which of them run as programs, and what was not copied. **Show SKILL.md**
   shows the text.
4. Leave **Run the scripts of … without asking** ticked only if you have read the scripts. It is on at first.
5. Press **Add skill**, or **Replace skill** for one you have already.
6. Open its card and tick **Roles that may use it**.

KOLONİ keeps its own copy, which no agent writes. Secrets, links and special files are not copied.

## Giving a skill to roles

Tick the roles on the skill's card. If a role lacks tools the skill needs, the card says so and offers to give them.
Tools named only in the skill's text are not checked.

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
| **Run the scripts of … without asking** is ticked | It runs |
| The box is not ticked | Full auto's judge looks at each run, and refuses it unless your words ask for that script |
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
until you tick the box on its card. Read a skill an agent added, and delete it if you do not want it.

## Example: skills from superpowers

[superpowers](https://github.com/obra/superpowers) is a public set of skills under the MIT licence. To give the Coder its
test-driven-development skill, press **Read from GitHub** with
`https://github.com/obra/superpowers/tree/main/skills/test-driven-development`, read it, add it and tick the Coder.

| Skill | May fit |
|---|---|
| `test-driven-development`, `receiving-code-review`, `requesting-code-review` | Coder |
| `systematic-debugging` (has scripts) | Debugger |
| `verification-before-completion` | Coder, Tester |

Do not give a workflow skill (`brainstorming`, `writing-plans`, `using-superpowers`) to the Orchestrator: it then plans and
decides in your place. Skills written for Claude Code's own worktrees and sub-agents fit KOLONİ's roles poorly.

## How a skill did

![The Skills tab: each skill a card with where it came from, its line, its roles and the last 30 days](../images/tools-skills.png)

A card shows the last 30 days: which models and roles had the skill, and how many of their agents read it ("read in 4 of 6").
Open it for **Did lately**, with **Taken in**, **Cost** and **Steps** once there are 5 jobs or more. For a skill that was "given,
not read" the numbers say little. "Given in full in its brief" means the agent could not open skills, so it got the whole text.

The switch on the card gives the skill to no agent. **Delete skill** takes it from every role and removes KOLONİ's copy.

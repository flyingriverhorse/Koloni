# Skills

A skill is a folder with a `SKILL.md`, in the form Claude Code reads: a name and a description at the
top, instructions below, and files beside it. A role that has a skill is told its instructions and can
use its files.

Skills are on the Tools page, tab **Skills**: "KOLONİ's own store: a copy no agent writes."

![The Skills tab: each skill a card with where it came from, its line, its roles and the last 30 days](../images/tools-skills.png)

Each skill is a card: its on / off switch, its name, where it came from ("from …") and how many files it
has, its line, the roles it is given to (✗ before one that cannot run it there) and the last 30 days
(see [How a skill did](#how-a-skill-did)). Click its name to unfold it across the page. A skill an agent added is
a card like any ([When an agent adds a skill](#when-an-agent-proposes-a-skill)).

## Adding a skill

Press **Add** → **A skill · from a folder or GitHub**. Then:

- **Skill folder**: type the folder's full path and press **Read the folder**. Or **Choose folder…**
  (at most 5 MiB) or **Upload .zip…** (at most 25 MiB) from your browser.
- **From GitHub**: a public repository, or a folder in it, such as
  `https://github.com/owner/repository/tree/main/folder`. Press **Read from GitHub**. First only the list
  of files, the `SKILL.md`, the licence and the scripts are read; the rest is downloaded when you add it.

KOLONİ keeps its own copy. Secrets, links and special files (a device, a FIFO, a socket) in the folder are not
copied; each is listed as skipped.

Before you add it, a card shows what the skill holds: its licence (or that it is unknown), its files,
which files run as programs, what was not copied, and a look at its scripts. **Show SKILL.md** shows its
text. Press **Add skill**, or **Replace skill** if a skill of that name is kept already.

## Example: skills from superpowers

[superpowers](https://github.com/obra/superpowers) is a public set of skills under the MIT licence;
each is a folder under `skills/`. To add its test-driven-development skill for the Coder:

1. Press **Add** → **A skill · from a folder or GitHub**.
2. In **From GitHub**, type `https://github.com/obra/superpowers/tree/main/skills/test-driven-development`
   and press **Read from GitHub**.
3. Read its `SKILL.md` on the card (**Show SKILL.md**), then press **Add skill**.
4. Open the skill's card and tick the Coder under **Roles that may use it**.

Some of them may fit these built-in roles:

| Skill | May fit |
|---|---|
| `test-driven-development` | Coder |
| `systematic-debugging` | Debugger |
| `verification-before-completion` | Coder, Tester |
| `receiving-code-review` | Coder |
| `requesting-code-review` | Coder; the Reviewer may use its template |

Don't give them to the Orchestrator: its own way of working is KOLONİ's, and a workflow skill there
(`brainstorming`, `writing-plans`, `using-superpowers`) makes it plan and decide in your place.

Several are written for Claude Code's own way of working: they name its tools, worktrees, sub-agents
and a browser companion. These fit KOLONİ's roles poorly: `brainstorming`, `subagent-driven-development`,
`using-git-worktrees`, `executing-plans`, `dispatching-parallel-agents` and `using-superpowers`. A
skill's card says when a role lacks a tool its `allowed-tools` line lists; tools named only in its text
are not checked. `brainstorming` and `systematic-debugging` hold scripts: on the card, before **Add
skill**, untick **Run the scripts of … without asking** unless you have read them.

A skill steers every agent that has it, so give each one only to the roles that need it.

## Scripts

Files ending in `.py`, `.js`, `.mjs`, `.cjs`, `.sh` or `.ps1` count as scripts. **Run the scripts of …
without asking** is on by default. "Saying yes to this is agreeing to run them. Any other command goes to Full
auto’s judge as before, and once a file of the skill has changed since it was added its scripts go to the judge too,
told so." No card waits for you: the judge is told "a script of a skill that changed since it was copied: …", or,
where you left the box unticked, "a script of a skill whose user wants each of its runs looked at: …", and calls it
risky unless your words ask for that skill's script now. A skill an agent added when you asked for it, none of
its copied files changed since, is told apart: the judge is given what you typed in that message (nothing you pasted), that the agent's role has the skill, and the script
itself, and judges what the script does - you need not name it again in another chat, nor in another project: there the judge is told that you asked for the
skill in another project's chat and that a judge let it be added on your words, which are not quoted. A refusal says where you can
allow it for good: this box. With the judge off, or where it cannot look, it runs
([known limits](../reference/known-limits.md#commands)).

An agent can hand a script arguments (`run_skill_script`'s `args`): the script gets each one as it is, with no shell
in between (a `.ps1` gets them as PowerShell reads them: `-x:1` as two, `--%` not at all), and the command's row
shows them, a line break or a mark that does not print written out (`\n`, `\x1b`). Your tick is for the script, not
for what an agent hands it: with arguments a script goes to the judge as any command, told that you let the script
run, and [what never runs](../use/permissions.md#what-never-runs) holds for them.

A `.py` runs on the first Python on your PATH that starts (`python`, or `python3` on Linux and macOS). On Windows the
Microsoft Store puts a `python` there that only says Python was not found: KOLONİ then takes `py -3`, else the Python
its own was made from, without KOLONİ's packages. Where none starts, the agent is told so and nothing runs.

A skill's scripts need the role to be able to run commands. Which CLIs run **Native** have them:
[below](#giving-a-skill-to-roles).

## Giving a skill to roles

Open the skill's card and tick **Roles that may use it**. If a role lacks a group of tools the skill
needs, the card says so and offers to give it.

A skill's text is what the agents that have it are told, so a skill from elsewhere can steer them. Read
it before you give it to a role.

An agent is told each skill's name and line. It reads the whole, and the skill's other files, with `use_skill`, and runs
its scripts with `run_skill_script` where its role may run commands. A CLI run **Native** has its skills so:

| CLI | How it has them |
|---|---|
| Claude Code | As skills of its own. Where it cannot take them so - the project has skills or commands of its own, say - their text is in its instructions. |
| Codex, GitHub Copilot, agy | `use_skill` and `run_skill_script` from KOLONİ, as a session has them: a script runs by the same leave and the same judge ([Scripts](#scripts)), not by the CLI's own check. Not tried yet with agy. |
| Codex, for a role that lacks **Write files** or **Edit files** (the Reviewer, say) | `use_skill` only: it works in Codex's read-only sandbox, where its commands write nothing, and KOLONİ would run a script outside it. Run as a session, a role with **Run commands** has the scripts. |
| agy set to **Reads with its own tools** | `use_skill` only: it runs nothing. |
| agy older than 1.4.9, or one that did not start KOLONİ's bridge (its record says so) | Their text in its instructions: no tool of KOLONİ's reaches it, so it cannot open a skill's other files. |

## When an agent adds a skill { #when-an-agent-proposes-a-skill }

An agent can add a skill (`add_skill`). Since 0.2.1 no card waits for you: Full auto's judge looks first, told "it
adds a skill from the GitHub repository "…" to KOLONİ for ["Coder"]: its instructions steer later answers and its
scripts run as commands", and calls it risky unless you asked for this skill ([how](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)). Before it looks only the
skill's listing, its `SKILL.md`, its licence and its scripts are read; the rest is downloaded only on its fine. Its
fine adds the skill and gives it to the roles named; with the judge off, or where it cannot look, it is added too,
its row saying so. Added for no role, no agent uses it, and the agent is told so: say who it is for when you ask ("add
it for the Coder"), or tick a role on its card ([Giving a skill to roles](#giving-a-skill-to-roles)). A skill added so has **Run the scripts of … without asking** unticked: each run of a script goes to
the judge until you tick it here ([Scripts](#scripts)). A judge is a second model's reading, not a wall - read a
skill an agent added, and delete it here if you do not want it.

## How a skill did

A skill's card shows the last 30 days at a glance: each model and role it was given with, and how many of
their agents read it ("read in 4 of 6"), with a bar once there are 5 jobs or more. Up to three rows; the
rest are under it, unfolded. With no agent given it: "No agent had it in the last 30 days". While the
record cannot be read, the card says nothing of it.

Open a skill's card: **Did lately** shows the last 30 days, one row per provider, model and role that had
the skill. Its bars show **Taken in**, **Cost** or **Steps**, once there are 5 jobs or more. Each row says
how many of those agents read the skill whole ("read in 2 of 6"), or "given, not read", in grey: then its
numbers say little of the skill. An agent that cannot read a skill itself (it has no `use_skill`: a model that takes
no tools, an agy that KOLONİ's tools do not reach) is given its skills in full in its brief instead.
The row counts those too, as "given in full in its brief in 3 of 6", not as "given, not read".

## Switching off and deleting

Each skill has an on / off switch. **Delete skill** removes it: "Every role that has it loses it, and
KOLONİ's copy of it is removed."

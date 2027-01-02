# Skill format and `.koloni/`

The files you can write yourself: a skill, and what is in a project's `.koloni/` folder. Roles have no file format: you make
and change them on the Agents page.

## Skills

A skill is a folder with a `SKILL.md`, in Claude Code's form:

```markdown
---
name: my-skill
description: What it is for, in a sentence or two.
license: MIT
allowed-tools: Bash, Read
---

Instructions for the agent.
```

| Field | What it takes |
|---|---|
| `name` (required) | Letters, digits, `.`, `_` and `-`, starting with a letter or digit, at most 64 |
| `description` | At most 1,024 characters are kept |
| `license` | Used if the folder has no `LICENSE` or `COPYING` file |
| `allowed-tools` | KOLONİ maps these to its groups of tools and to MCP servers. An agent without one of them is not given the skill. A name KOLONİ does not know keeps it from no agent |

At most 200 files and 5 MiB in all; `SKILL.md` at most 256 KiB; a `.zip` at most 25 MiB. Secret files are not copied. See
[Skills](../tools/skills.md).

## The folder's `.koloni/`

KOLONİ keeps its own files of a project here.

**Yours, and your agents' to read and write:**

| Path | What it is |
|---|---|
| `rules.md` | The project's rules, from the Memory page: at most 1,500 characters. Every agent is given them: as yours where they are what you saved, else in quotes as the folder's, because an agent may write this file too. |
| `specs/`, `plans/` | The designs and plans you approved, [written by KOLONİ](../use/plan-first.md#the-document) as `YYYY-MM-DD-<name>.md`, and those the Orchestrator writes itself with [Spec and plan](../use/plan-first.md#spec-and-plan). Commit, edit or delete them as you like. |
| `knowledge/` | Each Knowledge topic's guide. The pages it read are kept out of git. |
| `drafts/` | Drafts of a page an agent made for you to choose from. Kept out of git. Delete them as you like. |
| `tries/` | What agents tried on the way to a result: `tries/<job>/<way>/` holds one way's files and its result, such as `tries/digit-reader/svm/`. A `README.md` beside the ways says which one was chosen, and the scores; the chosen one is in your project. The ways of [Best way](../use/best-way.md#the-others) that were not taken are here too, by the chat's title and the branch's name. Kept out of git. Delete them as you like. |

**In git or not.** Where KOLONİ made the folder a git repository, its `.gitignore` has the line `.koloni/`, and nothing here is in git.
To share your rules, specs and plans, take that line out and commit them: what is said here to be kept out of git stays out. In
a repository that was there before, KOLONİ does not touch your `.gitignore`.

**KOLONİ's own, kept out of git:**

| Path | What it is |
|---|---|
| `worktrees/`, `copies/` | The agents' working copies: git worktrees, or plain copies where the project has no git. [No agent changes them from outside](../use/permissions.md#the-folders-koloni). |
| `browser/` | The agents' browser. Its profile holds cookies and saved logins. [No agent's tool opens it](../security/model.md#places-agents-never-open). Screenshots in `shots/` go after a week unless an answer in the same chat names them. |
| `images/` | Copies of the pictures agents looked at, those of your computer's windows too. They go after a week, as new ones come. |

**Left by older versions, yours to delete:** `recipes/`, `shared/`, `knowledge/code/`, `settings.json` and `tmp/`. KOLONİ reads them no more.
`tmp/browser/profile-…` held cookies of sites.

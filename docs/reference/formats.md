# Role and skill formats

Recipes, and their JSON files in a folder's `.koloni/recipes/`, are gone since 0.2.1: KOLONİ reads such a
file no more and leaves it on disk, yours to keep or delete ([upgrade notes](upgrade-notes.md#021)).

## Roles

Roles have no file format. You make and change them on the Agents page.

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

- **name** (required): letters, digits, `.`, `_` and `-`, starting with a letter or digit, at most 64.
- **description**: at most 1024 characters are kept.
- **license**: used if the folder has no `LICENSE` or `COPYING` file.
- **allowed-tools**: KOLONİ maps these to its groups of tools. A role that lacks them is shown, with a way
  to give them.
- At most 200 files and 5 MiB in all; `SKILL.md` at most 256 KiB; a `.zip` at most 25 MiB. Secret files
  are not copied.

## The folder's `.koloni/`

| Path | What it is |
|---|---|
| `rules.md` | The project's rules (Memory page, at most 1500 characters). Every agent is told them - as yours where they are what you saved, else in quotes as the folder's (an agent may write this file). |
| `specs/` | Designs the Orchestrator writes with [Spec and plan](../use/plan-first.md#spec-and-plan) on, `YYYY-MM-DD-<name>.md`. Yours to commit, edit or delete; KOLONİ reads none of it. |
| `plans/` | Their plans, under the same file name; likewise. |
| `recipes/` | Recipes kept in this folder before 0.2.1: read no more, left as they are. |
| `knowledge/` | Knowledge topics: each one's guide; the pages read are kept out of git. |
| `shared/` | Files the teams of an older KOLONİ shared (before 0.2.1); written and read no more, kept out of git. |
| `browser/` | KOLONİ's own browser: its profiles (`browser/profile-…`: their cookies, never read by an agent's tools - [why](../security/model.md#places-agents-never-open)) and its screenshots (`browser/shots/`, gone after a week, as new ones come - an agent that wants one in the project gives the screenshot tool a `path`, and KOLONİ saves it there too); kept out of git. |
| `images/` | Copies of the images an agent looked at, a folder each look's, shown under its step; gone after a week, as new ones come; kept out of git. |
| `tmp/` | Before 0.2.1, the agents' scratch and where KOLONİ kept the two above: written no more, and yours to delete. Its `browser/profile-…` held sites' cookies. |
| `worktrees/` | KOLONİ's git worktrees for the agents on a branch of their own (a ☾ Away job's too, before 0.2.0), each KOLONİ's in a folder of its own; kept out of git by the repository's `.git/info/exclude` and by `.koloni/.gitignore` ([where](../use/workspace.md#where-copies-and-worktrees-are)). |
| `copies/` | Plain copies of the project that KOLONİ makes where it has no git (an older KOLONİ's too); likewise. |

Agents may read and write everything here but `worktrees/`, `copies/` and `browser/`, which are KOLONİ's own
([The folder's `.koloni/`](../use/permissions.md#the-folders-koloni)).

A `settings.json` an older KOLONİ wrote there (where commands ran: this machine or Docker) is read no more since 0.2.1,
and left as it is.


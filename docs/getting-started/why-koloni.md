# Why KOLONİ

An agent CLI on its own works in one terminal, one session at a time. KOLONİ puts the agents you already
use, and the models you choose, in one place on your own machine, and shows you what they really did.

## What it adds

- **Many agents, one chat.** The Orchestrator hands parts of a job to other roles (Coder, Reviewer, Tester
  and more), each on a git branch of its own, so your folder changes only when the work is taken in. The
  Orchestrator's answer can end while they work: you go on talking, and each agent's report wakes it.
- **Any model you have.** Claude Code, Codex, GitHub Copilot CLI and agy on your own plans, an API
  key, or a model server on your own machine, side by side. Each agent shows the provider and model it
  really ran on.
- **Evidence, not a story.** The canvas draws every answer from the record: the agents, their tools,
  commands and the files they changed, with real diffs. Each command an agent ran has its own row with how
  it ended, and under a sub-agent's report KOLONİ says what it did from its record. A value KOLONİ does not know
  is shown as unknown.
- **Your words decide.** What leaves the ordinary is looked at first by a second model you choose, Full auto's judge:
  what it finds risky is refused, and you ask for it again in your own words. A push goes only where you asked for it,
  and an agent's finished work waits on a card with its diff until it is taken in. (The own tools of a CLI run
  **Native**, as a new Claude Code, Codex or Copilot starts, go by [its own check](../models/setup-cli.md#how-it-runs),
  its `git push` too.)
- **Memory with sources.** Facts rest on lines of files and are checked again each time; a fact whose
  source changed is not used until you look.
- **Work that goes on.** Work you leave running goes on: say "do these two,
  I'm going" and the agents work on, each on its branch, each report waking the Orchestrator's next answer.
- **Local.** KOLONİ listens on `127.0.0.1` only, keeps its data in a folder on your machine, and sends no
  telemetry.

## What it is not

- Not finished: KOLONİ is an alpha, so expect rough edges. See [Known limits](../reference/known-limits.md).
- Not a sandbox. Agents' commands run on this machine, as you; KOLONİ reads a command's line, it is no wall. See
  [Security model](../security/model.md).

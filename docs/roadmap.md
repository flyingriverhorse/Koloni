# Roadmap

What KOLONİ is now, and what is planned next. Plans change; nothing here is promised.

## 0.2.0

0.2.0 brought none of the plans below. It changed how KOLONİ works with your agents, to work as a
Claude Code session does: each agent works on a git branch of its own, the Orchestrator's answer ends
while agents work and each agent's report wakes its next answer, and the Orchestrator - not KOLONİ by
itself - takes their work in and runs the checks. It also took out what no longer fitted: ☾ Away and
its nights, To-do starting work by itself, KOLONİ's own Undo, and smaller checks and settings. See the
[Upgrade notes](reference/upgrade-notes.md#020) for all of it.

## 0.2.1

0.2.1 goes on the same way, and takes more out than it puts in: recipes, teams and team leads, Docker for agents'
commands, KOLONİ's own test runs, the permission level Auto-edit files and nearly every approval card. What leaves the
ordinary now goes to Full auto's judge, a second model, and a push goes on your own words. New are **Full access**, a
level you pick for a chat, with no judge and no card, and **Native** as the way a new Claude Code, Codex or Copilot
starts: with its own tools, on its own check, in one session for a whole topic. See the
[Upgrade notes](reference/upgrade-notes.md#021).

## Planned next

- **Go back to any step of an answer** and run it again from there. KOLONİ keeps a hidden snapshot of each
  step.
- **Watch a pull request**: its checks and reviews on the canvas as a **Watch** node, and an agent that
  fixes what fails.
- **Add a GitHub issue to the To-do** (a chat can already start from one).
- **Pull requests outside GitHub**, such as GitLab.
- **Who wrote this line**: the agent and the answer behind each change.
- **Voice**: your own speech server, hands-free spoken conversation, and a voice for each role.
- **Models that make images, audio and video**, on the canvas and for roles.
- **Remote MCP servers** (reached over HTTP, with sign-in).
- **Plugins** that install a package's parts into KOLONİ.
- **Arranging agents on the canvas**: tools to group and place them.
- **Screen control**: only apps you pick, each action or session asked, never for an agent nobody watches.
  This needs a design first.

## May come later

- Versioned documentation, and a "What's new" note after an update.
- New screenshots and videos in this guide.

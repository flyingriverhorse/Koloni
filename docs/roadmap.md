# Roadmap

What is out, what comes next, and what is planned after it. Plans change; nothing here is promised.

## Out now: 0.2.3

- **[Memory](memory.md) that writes itself**: agents keep what they learned, and the next chat starts with it. The page is a
  hive that shows at a look what the project knows.
- **[Work](use/ready.md) begins with what stops you**: a question, a plan or a secret, answered right there. Below it, what
  was decided for you, who is at work, and what is finished.
- **[The Canvas](use/chat-and-canvas.md#the-canvas) goes down**, and one request is one picture: your message, its answer,
  the agents, and the answers their reports started.
- **[Plans you can read](use/plan-first.md)**, approved step by step, and
  [the steps of a job](use/chat-and-canvas.md#the-steps-of-a-job) shown live while the work goes on.
- **Say it in your own words**: [a plan first](use/plan-first.md#in-words), or
  [several tries at one task](use/candidates.md#in-words). `/grill` asks you about a job before it starts, and `/explain`
  tells you about it [afterwards](use/plan-first.md#grill-and-explain).
- **[Put in uncommitted](use/workspace.md#put-in-uncommitted)**: take in an agent's work while you have changes of your own.
- **New pages**: [Chats](use/chats.md), [Usage](money/usage.md), Models, Agents, Tools, Settings and
  [Source control](use/source-control.md), under a top bar that says what is at work and what is left of your plans.

See the [Changelog](changelog.md) and the [Upgrade notes](reference/upgrade-notes.md#023).

## Next: 0.2.4

- **The Workspace beside the Canvas**, in tabs, and the plan you approved drawn as a map of its steps.
- **See the result**: a picture before and after the work, and a button to open it.
- **Agents that run your app on their own branch**, on a free port. They get your `.env` file only if you allow it.
- **Ask another model**: a button for a second opinion.
- **A role for one chat**: where none of yours fits, the Orchestrator makes one with the tools the job needs.
- **A switch for every tool of KOLONİ**: off there, no role has it.

## Planned

In the order we mean to do it:

1. **An easier start**: install with one line, and a CLI you just installed is seen without a restart.
2. **When a plan runs out**: hand the work to another model, or go on by itself when the plan refills. The computer stays
   awake while agents work.
3. **From your phone**: read, answer a question, press Stop. How to do that safely comes first.
4. **Git and teams**: a pull request, its commits and its tests joined on the Canvas; GitLab; a GitHub issue added to the
   To-do (a chat can already start from one); and who wrote this line.
5. **Watching long jobs**: a service, a file or a long command.
6. **Starting with what is known**: KOLONİ says how it understood your project, and you can group agents on the Canvas.
7. **Fewer gaps in permissions**, a page of measurements, and checked skills.
8. **Remote MCP servers**, with sign-in, and **plugins**.
9. **0.3.0**, a stable release: no new features, only what makes it solid.
10. **Models that make images, audio and video**.

## May come later

- Going back to any step of an answer, and running it again from there.
- Voice: a speech server of your own, a word that starts the talk, and a voice for each role.
- Documentation for each version, and a "What's new" note after an update.

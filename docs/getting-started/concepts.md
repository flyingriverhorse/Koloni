# KOLONİ in 5 minutes

KOLONİ's words, each in two or three sentences, with a link to the page that goes deeper.

[![Concept map: a project has chats, memory and a To-do list; a message starts an answer of the Orchestrator's; it opens sub-agents, each in a role; Full auto's judge looks at what leaves the ordinary; a sub-agent's finished work waits on a branch card and goes into the project](../diagrams/concept-map.svg)](../diagrams/concept-map.svg)

*The main words. A CLI run Native goes by its own check, not by Full auto's judge.*

## Where you work

**Project**
: A folder of yours that agents work in. It has its own chats, memory, To-do list and
  [Project page](../use/project-page.md). Settings are the same in every project. To only talk, choose
  **No folder · a plain chat**.

**Chat**
: One conversation with the Orchestrator, in a project. Each chat keeps its own model, permission level and **Before the
  work starts**, and other folders can join it, read only or read & write. See
  [Chat and canvas](../use/chat-and-canvas.md).

**Answer**
: The Orchestrator's reply to your message, or to an agent's report: its steps, the agents it opened and their changes.
  The canvas draws one request at a time, from what was recorded: your message, its answer, the agents, and the answers
  their reports started. (Before 0.2.0 an answer was called a *turn*.)

**Send now** and **After this answer**
: While an answer runs, **Send now** puts your message into it. **After this answer** queues it for an answer of its own.
  See [Talking while agents work](../use/talk-while-agents-work.md).

**Talk**
: Say your message, and hear the answer, with speech models on your computer. See [Voice](../use/voice.md).

## Who does the work

**The Orchestrator**
: The agent you talk to. It plans, asks and checks. It does small jobs itself and hands bigger ones to sub-agents; untick
  its write tiles on the Agents page, and it hands every change on.

**Sub-agent**
: An agent opened for one part of the work. One the Orchestrator opens changes files on a git branch of its own, such as
  `koloni/coder-3f2a91`, not in your folder. Where git can hold no branch, it works in the project itself. Nothing asks
  you before one opens. Its window's **Details** say its model, who picked it and why.

**Background agent**
: A sub-agent that works on after the answer that opened it ended. Its report wakes a new answer. **Stop** on it, or
  **Stop everything**, ends it; **Stop** on the answer does not. **A background agent runs at most** (Settings ›
  Limits and money) bounds it. See
  [Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background).

**Role**
: What an agent is for: its instructions, its tools and, if you like, its own model. Coder, Reviewer, Tester and Researcher
  are roles, and you can add your own. The Orchestrator opens the ones it judges fit. A role you switched off opens in
  a chat where you name it in a message or in your answer to the Orchestrator's question. See [Roles](../agents/roles.md).

**Tier**
: How strong you say a model is: **fast**, **balanced** or **strongest**. A role or a job can ask for a tier instead of
  one model; a model with no tier is only picked by name. See [Tiers and Agents may use](../models/tiers.md).

**Discussion**
: Several agents talk one question through in rounds, and nobody changes anything. You can join in or end it. See
  [Discussions](../agents/discussions.md).

## Your say

**Before the work starts**
: A chat's choice in the permission level's menu. **Off** starts at once. **Plan first** shows you a plan to approve.
  **Spec and plan** asks you what is open first, then shows you a design to approve. What you approve is kept in the project. See
  [Plan first](../use/plan-first.md).

**Permission level**
: What agents may do without asking, per chat. At **Full auto**, the default, Full auto's judge looks first at what leaves
  the ordinary. At **Full access** nothing does: no judge, no push question. A few things never run at either level. See
  [Permission levels](../use/permissions.md).

**Full auto's judge**
: A second, small model. It looks at a command that is neither a read nor ordinary work, at a file step outside the
  project or on a secret file, and at a web request that sends data, and refuses what it finds risky. A CLI run
  **Native**, as a new Claude Code, Codex or Copilot starts, goes by [its own check](../models/setup-cli.md#how-it-runs)
  instead. Neither is a wall.

**Card**
: A box that waits for your answer: finished work, a plan, a question, a secret an agent needs. All of them are listed on the **Work** page.
  No command waits on a card. See [Work and approval cards](../use/ready.md).

**Branch card** and **Take in**
: A sub-agent's finished work waits on **Merge koloni/coder-3f2a91 into main?**, with each file's diff. The Orchestrator
  takes it in when it judges it ready, unless you said you want to look first; or you press **Put it in** or **Throw it away**. Say
  "take that back" to have it reverted. See [Branches and Take in](../use/workspace.md).

**Tests**
: KOLONİ runs no tests by itself. Each agent that changes code runs the tests of its own change and looks at
  what it made. The Orchestrator runs the project's tests where it judges them worth it, or where you ask, and says what
  ran and how it ended. See
  [The Orchestrator's own tools](../tools/built-in.md#the-orchestrators-own-tools).

## What it remembers

**Memory**
: What a project remembers between chats. Your preferences and rules reach every agent. What you wrote and what
  agents learned reaches the Orchestrator at the start of its work, and another agent when its task names the subject. See [Memory](../memory.md).

**Knowledge**
: Reading for your agents: a docs site, files, a repository or a topic, read once and turned into a short guide. Every
  agent in the project is told of it. It is on the Memory page's **Sources** tab. See
  [Sources to look things up in](../knowledge.md).

## Work over time

**To-do**
: A project's stories, tasks and bugs, on the **Work** page. Nothing on it starts by itself: tell the Orchestrator which
  tasks to work on. It adds and changes tasks too, each on the record. See [To-do](../automation/todo.md).

**Leaving work running**
: Say what to do and go. The agents work on in the background, by the same permission rules, as long as KOLONİ runs. See
  [Leaving work running](../automation/overnight.md).

## Next

- [Which way to work](../agents/which-way.md): the Orchestrator alone, a role you name, the best of several ways or a discussion.
- [Glossary](../reference/glossary.md): every word KOLONİ uses on screen.

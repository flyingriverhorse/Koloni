# KOLONİ in 5 minutes

KOLONİ's words, each in two or three sentences, with a link to the page that goes deeper. The map shows
how they hang together.

[![Concept map: project, chat, answer, Orchestrator, sub-agent, role, team, recipe, discussion, memory, knowledge, To-do (story, task or bug) and card](../diagrams/concept-map.svg)](../diagrams/concept-map.svg)

*KOLONİ's words and how they hang together.*

## Where you work

**Project**
: A folder of yours that agents work in. Each project has its own settings, memory, knowledge and
  To-do list. To only talk, with no files and no commands, choose **No folder · a plain chat**.
  See [Quick start](quick-start.md#3-choose-a-folder).

**Chat**
: One conversation with the Orchestrator, in a project. Each chat has its own permission level, and
  other folders can join it, read only or read & write. While the Orchestrator answers, **Send now** puts a
  new message into the answer at work, and **After this answer** keeps it in a queue for an answer of its
  own. See [Chat and canvas](../use/chat-and-canvas.md) and [Talking while agents work](../use/talk-while-agents-work.md).

**Answer**
: The Orchestrator's reply to your message, or to an agent's report: its steps, the agents it opened and
  their changes. It can end while agents it opened work on; a report wakes a new one. The canvas draws one
  answer at a time, from what really happened. (Before 0.2.0 KOLONİ called a message and the work it
  started a *turn*.) See [Chat and canvas](../use/chat-and-canvas.md).

**Background agent**
: An agent that works on after the answer that opened it ended. Its report wakes a new answer of the
  Orchestrator's; its own **Stop** or **Stop everything** ends it, and **A background agent runs at most
  (hours)** (Settings › Limits and money) bounds it. See
  [Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background).

## Who does the work

**The Orchestrator**
: The agent you talk to in a chat. It plans, asks and checks, and hands parts of the work to
  sub-agents; a small job it does itself, and it decides what to hand on. Its role's Tools tiles say what
  it may do: untick its write tiles and it hands every change on. Behind the scenes its role is named
  Lead. See [Roles](../agents/roles.md).

**Sub-agent**
: An agent that the Orchestrator, or another agent, opens for one part of the work. One the
  Orchestrator opens changes files on a git branch of its own (`koloni/coder-3f2a91`), not in your folder;
  where git can hold no branch it works in the project itself, and the Orchestrator waits for it. The Orchestrator's answer can end while
  the agent works: you go on writing, and the agent's report wakes the Orchestrator's next answer. Opening one can ask you first (Settings › When you're asked › **Opening a sub-agent**). See [Permission levels](../use/permissions.md#sub-agents).

**Role**
: What an agent is for: a description, instructions, the tools it may use and, if you like, its own
  model. KOLONİ comes with roles such as Coder, Reviewer, Tester, Planner and the Hive keeper (it keeps the
  To-do list), and you can
  add your own on the Agents page. See [Roles](../agents/roles.md).

**Tier**
: How strong you say a model is: **fast**, **balanced** or **strongest**, set for each model on the
  Models page. A role or a job can ask for a tier instead of one model; a model with no tier is only
  ever picked by name. See [Tiers and Agents may use](../models/tiers.md).

## Working together

**Team**
: A named group of roles, set out in stages: Plan, Build, Check, and Write & keep up. KOLONİ comes with
  three teams: Web app, Quality and Docs. **Teams for this chat** on the canvas decides
  whether the Orchestrator picks teams, you pick them, or no teams are used. See [Teams](../agents/teams.md).

**Recipe**
: The drawn steps of a piece of work: who does each step, what runs at once, where it loops back and
  how it ends. A team runs by a recipe, such as **Feature**, **Bugfix** or **Evolve**. See
  [Recipes and candidates](../agents/recipes.md) and the [Recipe cookbook](../agents/recipe-cookbook.md).

**Discussion**
: Several agents talking one question through in rounds, while nobody changes anything. An agent with
  the `discuss` tool starts it (the Orchestrator has it); you can join in or end it. See
  [Discussions](../agents/discussions.md).

## Your say

**Branch and Take in**
: A sub-agent's work is committed on its branch, so your folder does not change until the work is taken
  in. It waits on a card, **Merge koloni/coder-3f2a91 into main?**, with each file's diff. The Orchestrator
  takes it in with `take_in` when it judges it ready, unless you said you want to look first or that it
  should not go in yet, or you press **Merge**; **Discard** throws the branch away. Say "take that back"
  and the Orchestrator reverts the merge's commit with git. A team's recipe works the same way: its work
  is its lead's branch, on the lead's card. See [Working copies and Take in](../use/workspace.md).

**Tests**
: KOLONİ runs no tests of its own (since 0.2.1; the **Checked** section under an answer is gone). Each
  agent that changes code runs the tests of its own change and says what ran; the Orchestrator runs the
  project's tests itself once the work is together and says in its answer what ran and how it ended.
  Every command shows on its own row with how it ended, from KOLONİ's record. See
  [The Orchestrator's own tools](../tools/built-in.md#the-orchestrators-own-tools).

**Ready for you (cards)**
: A card is a box that waits for your answer, such as "Run this command?" or a file change. Everything
  that waits is listed on the **Work** page's **Ready for you** tab (the left rail's **Work**, with
  its count) and in the **Ready for you** panel the chat opens. A recipe's work ends on its team lead's branch card, as any agent's work
  does (since 0.2.0). See [Ready and approval cards](../use/ready.md).

**Permission levels**
: What agents may do without asking: **Full auto**, the one level since 0.2.1.
  Each chat has its own. Harmful commands, secret files and files that steer agents ask at every level,
  with a few exceptions for CLIs run with their own tools ([Known limits](../reference/known-limits.md#secrets)).
  See [Permission levels](../use/permissions.md).

## What it remembers

**Memory**
: What a project remembers between chats: your preferences, the project's rules, facts you approved,
  and notes agents wrote while they worked. Your preferences and rules reach every agent; a fact reaches
  an agent whose task names its subject; notes are found only when an agent looks. See
  [Memory](../memory.md).

**Knowledge**
: What agents can look things up in: a docs site, files, a repository or a topic, read once and turned
  into a short guide. A role uses a knowledge only if you give it to the role. Memory is what the project
  learned; knowledge is reading you hand to agents - both on the Memory page, its two parts, and one
  tool, **Recall**, looks in both. See [Sources to look things up in](../knowledge.md).

## Work over time

**To-do**
: A project's tasks, in your order, on the **Work** page's **To-do** tab, beside **Ready for you**: a story holds tasks
  and bugs, with a short notebook. Nothing on it starts by itself: tell the Orchestrator in a chat which tasks to
  work on. The Orchestrator adds and changes tasks itself, each on the record, and marks one done only with its evidence; you delete or reopen what you do not want.
  See [To-do](../automation/todo.md).

**Leaving work running**
: Tell the Orchestrator what to do and go. Its agents work on in the background, each on its branch;
  each report wakes its next answer, and the same permission rules hold whether you are there or not. See
  [Leaving work running](../automation/overnight.md).

## Next

- [Which way to work](../agents/which-way.md): a single agent, a team, a discussion?
- [Glossary](../reference/glossary.md): every word KOLONİ uses on screen.

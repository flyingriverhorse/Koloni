# Glossary

KOLONİ's own words, as they appear on screen.

**Advisor model**
: A model the Orchestrator may ask for advice on a hard choice (`ask_advisor`). You choose it in Settings › How
  agents work, under **Rarely needed**. Where it is paid per token, it is asked at most 3 times in one answer unless you change
  that there. See [Talking while agents
  work](../use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).

**After this answer**
: A button of the message box while an answer runs: your message waits in the queue and gets an answer of
  its own. See **Send now**.

**Agent**
: One worker in a chat: a role running on a model. The canvas draws each agent as a small box with its
  name, its model, its state and what it did. Its tools, commands and files are in the Inspector.

**Agents may use**
: A switch for each model on the Models page. When it is on, agents may pick that model by
  themselves, not only you.

**Answer**
: The Orchestrator's reply to your message, or to an agent's report: its steps, the agents it opened and
  their changes. It can end while agents it opened work on. The canvas draws one request at a time: your message, its
  answer, the agents, and the answers their reports started. **Stop** ends the answer, not the agents it opened in the
  background. See [Chat and canvas](../use/chat-and-canvas.md).

**Background agent**
: An agent the Orchestrator opened without waiting for it. It may work on after the answer that opened it has ended;
  its report then wakes a new answer. Its own **Stop** or **Stop everything** ends it; **Stop** on the answer does
  not. So do the token limit for its message and two time limits in Settings › Limits and money:
  **Stuck after** and **A background agent runs at most**, 8 unless you change it.
  See [Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background).

**Bell**
: The top bar's **Recent notifications**, newest first, each with **Open**: something waits in another chat, an
  answer ended, the budget reached 80%. Its number counts the notes since you last opened it.
  See [Chat and canvas](../use/chat-and-canvas.md#the-bell).

**Branch (an agent's) and its card**
: Each agent the Orchestrator opens works on a git branch of its own, `koloni/coder-3f2a91`, in a folder of its
  own (a worktree) under your project's `.koloni/worktrees/`. It starts from your folder as it is, your uncommitted
  files too. Its finished work waits on a card, **Merge koloni/coder-3f2a91 into main?**, with **Merge** and
  **Discard**, and **Open pull request** where the project's origin is on GitHub. Where git can hold no branch, the
  agent works in the project itself. See [Branches](../use/workspace.md#branches).

**Candidates**
: `/candidates` before a message: the Orchestrator has 2 to 5 agents of one role try the same task, each on a branch of
  its own, and takes in the one it judges best. `/evolve` goes on round after round. KOLONİ measures each with the
  project's **Measure command** and tells the Orchestrator their order. See [Candidates from the
  chat](../use/candidates.md).

**Card**
: A box that waits for your answer: a plan, a question of the Orchestrator's, a secret an agent asks for, finished
  work. No command, web request or MCP tool waits on a card: Full auto's judge looks at those. See [What still waits on
  a card](../use/permissions.md#the-cards).

**Checks (GitHub's)**
: The tests GitHub runs after a push. The Orchestrator can ask KOLONİ to watch them: a line in the chat says
  "Watching GitHub's checks of #12 · 8 of 49 done", with its own **Stop**, and their end wakes an answer. See [Waiting
  for GitHub's checks](../tools/built-in.md#waiting-for-githubs-checks).

**Computer**
: The group of tools with which agents see and use the programs open on your computer (Windows; a Mac as
  Experimental). See [Your computer](../tools/computer.md).

**Decided for you**
: The list of what was decided without asking you: the Orchestrator's noted decisions ("Decided: …"), work it took in,
  tasks it changed, reads outside the project the judge let through, commands no judge could look at, a push that
  went on your word. The project's whole list is on the **Work** page, with **OK** and **Change**. See
  [Decisions](../use/decisions.md).

**Discussion**
: Several agents talking one question through in rounds, with nobody changing anything meanwhile.
  An agent starts one; it has a token budget. See [Discussions](../agents/discussions.md).

**Expert**
: A role that uses a [knowledge](../knowledge.md#experts) in **Full**: its guide at each step (a CLI: once, as it starts), up to 12,000 characters.
  What it may do is on its tiles, as for any role.

**Fact**
: On the canvas and in an agent's window: a learned sentence of the project's [memory](../memory.md), yours or an agent's.

**Full access**
: The permission level above Full auto, picked per chat: no judge and no question before a push. KOLONİ's own data
  stays closed. It holds for an answer you start; one that wakes by itself goes at Full auto. See
  [Full access](../use/permissions.md#full-access).

**Full auto**
: The usual permission level: agents work without asking you, and **Full auto's judge** looks at what leaves the
  ordinary. See [Permission levels](../use/permissions.md).

**Full auto's judge**
: A second, small model you choose (Settings › When you're asked › **Judge model**). It reads a command, or a step
  outside the ordinary, before it runs: **fine** runs it, **risky** refuses it. Where it cannot look, the step runs and
  its row says so. It is a net, not a wall. See [Full auto's judge](../use/permissions.md#full-autos-judge).

**Hive keeper**
: The built-in role that keeps the To-do list: it turns a goal into stories and tasks, each with what
  makes it done, and puts them in order. See [To-do](../automation/todo.md).

**Kept card**
: A card for work kept on disk as files, not as a branch to merge, with **Take in** and **Discard**. It comes from
  before 0.2.0, or from a worktree that could not be read. Only your click takes it in: it writes every file
  your project did not change since, and lists the rest under **Copy by hand**. See [Taking work
  in](../use/workspace.md#taking-work-in).

**Knowledge**
: The Memory page's **Sources** tab: topics read once from
  web pages or project files into pages and a guide, for the roles you give them to. See
  [Sources](../knowledge.md).

**Learned**
: A short sentence an agent wrote with its **Remember** tool when it found out something that lasts: "Learned: …" in
  the chat, with **Undo**. The next chats are given it. So are the sentences you write. See [Memory](../memory.md).

**Loop guard**
: KOLONİ's count of calls and messages an agent repeats with nothing moving between. The agent and the one that opened
  it are told; nothing is stopped. See [What stops an
  agent](../agents/step-limits.md#when-an-agent-goes-round-in-circles).

**MCP server**
: A program on your machine that gives agents more tools. You add it on the Tools page, under
  **Servers**. See [MCP servers and trust](../tools/mcp.md).

**Measure command**
: A command, set on the [Project page](../use/project-page.md#tests-and-git), whose last line of output is a score from
  0 to 100. It scores candidates.

**Memory**
: What a project remembers between chats: your preferences, the project's rules and Project notes,
  and what was learned. See [Memory](../memory.md).

**Native**
: A way to run a CLI: with its own tools, on its own check. KOLONİ's judge does not look at those tools. See [How a CLI
  runs](#how-a-cli-runs).

**Notebook**
: On To-do, a story's short notes, for you to read. In a chat, the **Notes** tab: what the agents of one answer wrote
  for each other. See [The story's notebook](../automation/todo.md#the-storys-notebook).

**Orchestrator**
: The agent you talk to in a chat. It plans, asks and checks, does small jobs itself, and hands parts of the work to
  sub-agents. Its role's **Tools** tiles say what it may do: untick its write tiles and it hands every change on.

**Outside content**
: Text that comes from outside your messages: web pages and searches, MCP tools' results, Knowledge
  pages, GitHub issues, a window's words. KOLONİ frames it as data, not instructions, for the agents. See
  [Outside content](../security/model.md#outside-content).

**Page key**
: A secret that the KOLONİ page sends with every request, so that a program on your machine cannot
  approve cards or change settings in your place. It is in the link in KOLONİ's window, which each browser
  needs once. It stays the same until you make a [new link](../settings.md#the-link).

**Part**
: In the project map, a folder with its own project file (such as `pyproject.toml` or
  `package.json`), with its language and test command.

**Permission level**
: What agents may do without asking, per chat: **Full auto**, the default, or **Full access** above it.
  See [Permission levels](../use/permissions.md).

**Plain chat**
: A chat with no folder ("No folder · a plain chat"). It is only talk: no files and no commands.

**Plan first**
: One of the three choices under **Before the work starts**, in the permission level's menu: each new message first
  gets a plan to approve before anything changes. See [Plan first](../use/plan-first.md).

**Project**
: A folder your agents work in. Each project has its own memory, To-do list and Project page; the app's settings are the
  same for every project.

**Project notes**
: Lines you keep about a project, given to the Orchestrator in every answer
  as notes. See [Memory](../memory.md#project-notes).

**Project page**
: A project's own page, opened from the project's tab over the canvas, from the Chats page or with
  Ctrl+K: the secrets its commands may see, its map, tests and git, and **Delete project**. See [The Project
  page](../use/project-page.md).

**Provider**
: Where a model runs: an OpenAI-compatible server, the Anthropic API, or a CLI you are signed in to
  (Claude Code, Codex, GitHub Copilot CLI, agy). You add providers on the Models page.

**Read pages**
: A tool that reads one web page for a question: a CLI reads it and gives back what it made
  of the page for that question. Every role with **Web requests** has it. See
  [Reading a page](../tools/built-in.md#reading-a-page).

**Reads like orders**
: What KOLONİ says of text that may try to steer a model ("ignore previous instructions"). It is a short list
  of phrases. Such text is kept and marked; only where it would reach a judge is it refused. See the
  [security model](../security/model.md#outside-content).

**Ready for you** (before 0.2.3)
: The panel and the tab that listed what waits for your word. It is the first part of [Work](../use/ready.md#the-page) now.

**Recipe, team, team lead** (before 0.2.1)
: Saved orders of roles, named groups of roles, and the lead that ran each. Gone since 0.2.1: say an order of work in
  your message, or keep it in the project's AGENTS.md. See [Which way to
  work](../agents/which-way.md#an-order-of-work-that-sticks) and the [upgrade notes](upgrade-notes.md#021).

**Role**
: What an agent is for: a description, instructions, the tools it may use and, if you like, its own
  model. KOLONİ comes with built-in roles such as Coder, Tester, Reviewer and Researcher, and you can add your own.
  A role you switched off opens in a chat where you name it in a message or in your answer to the Orchestrator's
  question. See [Roles](../agents/roles.md).

**Scout**
: The built-in role that keeps watch on the To-do list: it splits vague tasks, asks what is
  missing, flags duplicates, stale and blocked tasks, and checks finished tasks against what makes
  them done. See [Follow-up tasks](../automation/todo.md#follow-up-tasks).

**Send now**
: The message box's first button (Enter) while an answer runs: your message goes into the answer at work,
  and the Orchestrator reads it while it answers. See [Send now and After this
  answer](../use/talk-while-agents-work.md#send-now-and-after-this-turn).

**Session**
: A way to run a CLI, **One session per agent**: its own tools are off and it works with KOLONİ's, so Full auto's judge
  looks. See [How a CLI runs](#how-a-cli-runs).

**Skill**
: A folder with a `SKILL.md` and its files, in the form Claude Code reads. You add skills on the
  Tools page and give them to roles. See [Skills](../tools/skills.md).

**Spec and plan**
: The third choice under **Before the work starts**: for any job but a small, obvious one the Orchestrator first agrees
  with you on a design. It asks what is open, then the design waits on a card for your word. Approved, it is kept in
  `.koloni/specs/`. See [Spec and plan](../use/plan-first.md#spec-and-plan).

**Spoken**
: The mark on a message you said with **Talk**. See [Voice](../use/voice.md).

**Stop everything**
: **Stop** in the top bar, or in the panel of the state beside it when nothing runs: it stops every answer and agent in
  every chat and holds what starts by itself. While it holds, **Resume** stands in its place. See
  [Chat and canvas](../use/chat-and-canvas.md#stopping).

**Story**
: On To-do, tasks and bugs that go on together. Its state comes from its tasks; it is done
  only when you close it. See [Stories](../automation/todo.md#goals-and-stories).

**Sub-agent**
: An agent that the Orchestrator, or another agent, opens for a part of the work. It works on a git branch of its
  own (see **Branch**). Nothing asks you before one opens: its window's **Details** say its model and who picked it.

**Take in** (`take_in`)
: Bringing an agent's finished work into your project: its branch merged as one commit, or a kept card's files. The
  Orchestrator does it when it judges the work ready, unless you said that you want to look first; KOLONİ takes nothing
  in by itself. A file holding a secret KOLONİ knows, a clash with your own change and most files that steer agents wait
  for your click. To take it back out, say so in the chat. See [Sub-agents](../use/permissions.md#sub-agents).

**Talk**
: The button beside the message box with which you talk to the Orchestrator and its answers are read to you. See
  [Voice](../use/voice.md).

**Thinking**
: How hard a role's model thinks, set on its Overview: **Auto** or **One fixed level**, from Off to Max. See
  [Roles](../agents/roles.md#editing-a-role).

**Tier**
: How strong you say a model is: **fast**, **balanced** or **strongest**. You set it for each model on
  the Models page. A model with no tier is never picked by itself. See [Tiers](../models/tiers.md).

**To-do**
: A project's tasks, in your order, on the Work page: stories hold tasks and bugs. Nothing on it
  starts by itself: you tell the Orchestrator in a chat which tasks to work on. The Orchestrator adds and changes tasks
  itself, on the record. See [To-do](../automation/todo.md).

**Topic**
: The messages of a chat that go on with one piece of work. The Orchestrator is sent its own topic's
  messages, and the chat's other topics by name only. **New topic**, under the message box, starts one. See
  [Topics](../memory.md#topics).

**Turn** (before 0.2.0)
: What older versions called a message and the work it started. See **Answer**.

**Woken answer**
: An answer that starts with no message of yours: an agent's report came ("Coder reported"), or the checks KOLONİ
  watched ended. It goes on with what your message asked for, and its own words never count as yours. See [Agents in the
  background](../use/talk-while-agents-work.md#agents-in-the-background).

**Where the work is**
: **Branches** on [Source control](../use/source-control.md#where-the-work-is)'s full page: your branches, the
  agents' copies in this chat, the remote's branches, and what an agent said that git does not show.

**Work**
: The page on the rail: what stops you, with its count; what was decided for you; who is at work; what finished. Its
  second tab is **To-do**. See [Work and approval cards](../use/ready.md#the-page).

**Working copy**
: Where a sub-agent makes its changes, apart from your folder: a worktree on its branch. See
  [Working copies](../use/workspace.md#working-copies).

**Workspace**
: The tab beside the Canvas with the project's files, all that changed and what waits for you. Each file you open has
  a tab beside it. See [The Workspace](../use/workspace.md#the-workspace).

## Words of older versions

Still met in old chats and in the [upgrade notes](upgrade-notes.md):

| Word | What it was |
|---|---|
| **Always run** | Until 0.2.1, a button on a command's card that kept a rule for that chat. A page's scripts still have an **Always run in this chat** of their own ([Workspace](../use/workspace.md)). |
| **Compare** | Until 0.1.12, one message to two models side by side. Now: [Candidates](../use/candidates.md). |
| **Room** | Until 0.1.10, several agents at work in one working copy. Now: a [discussion](../agents/discussions.md), or sub-agents. |
| `run_checks` | Until 0.2.1, KOLONİ's own run of the tests and an answer's **Checked** section. Now the Orchestrator runs the project's tests and says what ran. |

## How a CLI runs

A CLI provider has a setting **How it runs**:

| On screen | What it means |
|---|---|
| One session per agent, with KOLONİ's tools | One CLI session per agent, using KOLONİ's tools. |
| One run per model step, with KOLONİ's tools | Claude Code only: the CLI runs once for each model step, slower, and the answer arrives all at once. |
| Native: its own tools, in the project | The CLI uses its own tools in your folder, on its own check. A new Claude Code, Codex or Copilot provider starts here; agy can run so too (experimental). |
| Reads with its own tools; started without leave to write or run | agy only, saved so before 0.2.1: it reads with its own tools and cannot change anything. |

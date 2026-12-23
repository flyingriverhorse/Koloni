# Glossary

KOLONİ's own words, as they appear on screen.

**Advisor model**
: A model the Orchestrator may ask for advice on a hard choice (`ask_advisor`; where it is paid per token, at most
  3 times in one answer unless you change **Advisor asks in one answer, where it is paid per token**).
  You choose it in Settings › How agents work, under More. See [Talking while agents
  work](../use/talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work).

**After this answer**
: A button of the message box while an answer runs: your message waits in the queue and gets an answer of
  its own. See **Send now**.

**Agent**
: One worker in a chat: a role running on a model. The canvas draws each agent as a small box: its
  name and model, its state, and what it did. Its tools, commands and files are in the Inspector.

**Agents may use**
: A switch for each model on the Models page. When it is on, agents may pick that model by
  themselves, not only you.

**Always run**
: Until 0.2.1, a button on a command's card that kept a rule for that chat. The button and the rules are gone: a
  command one covered is read like any other. See [Permission levels](../use/permissions.md#what-a-rule-never-covers).
  (A page's scripts' **Always run in this chat** is another thing: see [Workspace](../use/workspace.md).)

**Answer**
: The Orchestrator's reply to your message, or to an agent's report: its steps, the agents it opened and
  their changes. It can end while agents it opened work on; a report wakes a new one. The canvas draws one
  answer at a time, from what really happened; **Stop** ends the answer, not the agents it opened in the
  background. See [Chat and canvas](../use/chat-and-canvas.md) and **Background agent**.

**Background agent**
: An agent the Orchestrator opened in the background: the Orchestrator goes on at once and reads the
  agent's report when it comes. In a chat you write to, the answer may end before it: the agent works on
  after the answer that opened it ended, and its report wakes a new answer of the Orchestrator's (or reaches
  the one at work). Its own **Stop** or **Stop everything** ends it - **Stop** on the answer does not -, and
  so do the token limit for its message, **Stuck after this many minutes with no progress** and, as a last
  resort, **A background agent runs at most (hours)** (Settings › Limits and money; 8 hours unless you
  change it, never while a card of it waits for you). An agy Orchestrator that only reads
  waits for its agents, as every Orchestrator does for an agent that works in the project itself.
  See [Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background).

**Bell**
: The top bar's list of what happened out of sight - something began to wait in another chat, an answer
  ended, a queued message started, the budget reached 80%, a CLI's plan neared its limit -, **Recent
  notifications**, newest first, each with **Open**. Its number counts the notes since you last opened it.
  No note pops up in KOLONİ's page since 0.2.0. See [Chat and canvas](../use/chat-and-canvas.md#writing-a-message).

**Branch (an agent's) and its card**
: The git branch `koloni/<role>-<id>` (`koloni/coder-3f2a91`, or a name the Orchestrator gives it) that
  each agent the Orchestrator opens works on, in a worktree of its own under your project's
  `.koloni/worktrees/`. It starts from your folder as it is, your uncommitted files too. What the agent
  changes is committed there and waits on its card, **Merge koloni/coder-3f2a91 into main?**, with each
  file's diff: **Merge**, **Open pull request** beside it where the project's origin is on GitHub,
  **Keep this branch** after merging, or **Discard**. Stopped, the agent's work stays committed there; told to go on,
  it goes on on the same branch. Where git can hold no branch, the agent works in the project itself.
  See [Working copies](../use/workspace.md#working-copies) and [Branches](../use/workspace.md#branches).

**Candidates**
: `/candidates` or `/evolve` before a message, or **Candidates** / **Evolve** under **More**: the
  Orchestrator picks a role and has 2 to 5 of it try the task, each on a git branch of its own; KOLONİ
  measures each with the project's **Measure command** (it runs none of their tests) and tells its order,
  and the Orchestrator takes in the one it judges best. A number you type is kept. **Evolve** is
  Candidates round after round; with no measure command it is one round. With Plan first on, each
  candidate writes a plan and the Orchestrator proposes one for you to approve. See [Candidates from the
  chat](../use/candidates.md).

**Card**
: A box in the chat that waits for your answer, for example a plan with **Approve** and **Reject**. There
  are cards for plans, secrets, finished work and more - never for a command, a CLI's own tools, opening a sub-agent, a
  web request, an MCP tool, a site's page or a skill an agent adds since 0.2.1
  ([Permission levels](../use/permissions.md#the-cards)).

**Compare**
: Gone since 0.1.12 (one message to two models side by side). Old comparisons still show in their chats;
  use [Candidates](../use/candidates.md) to try a task several ways.

**Core**
: The facts in a project's memory: what you approved or wrote yourself. See [Memory](../memory.md).

**Decided for you**
: Where you see what was decided for you - the decisions the Orchestrator took without asking and noted, "Decided: …" (when you
  did not answer its question in Settings' minutes too: **When you're away**; their
  **Change** takes your own words); an answer's commands that ran where the judge could not look
  ("KOLONİ's judge could not look …"); the reads outside the project it let
  through at Full auto; the Orchestrator's take-ins
  (`take_in`); an earlier version's cards it answered for you; the tasks it added to or changed on
  To-do; and a push that went on your word. The project's whole list is on Work's Ready
  for you tab, with OK and Change; a chat says it in one line: [Decisions](../use/decisions.md).

**Discussion**
: Several agents talking one question through in rounds, with nobody changing anything meanwhile.
  An agent starts one; it has a token budget.

**Expert**
: A role that carries a whole knowledge and can be asked: it uses a [knowledge](../knowledge.md#experts)
  in **Full**, its whole guide at each step. What it may do is on its tiles, as for any role (since 0.2.1);
  it is made with **Ask questions**, **Look up** and **Learn** ticked.

**Fact**
: A short piece of memory that you approved or wrote, usually pointing to lines of a file. It is
  given to an agent whose task names its subject.

**Hive keeper**
: The built-in role that keeps the To-do list: it turns a goal into stories and tasks, each with what
  makes it done, and puts them in order. The rough note's **Split into tasks** on To-do asks the Hive keeper for its
  way of writing a note as stories and their tasks. See [To-do](../automation/todo.md).

**Journal**
: The notes in a project's memory: what agents wrote while they worked. Agents find notes only
  when they look.

**Kept card**
: A card that holds an agent's work kept on disk as files - a copy, or a branch's worktree - rather than as a
  branch to merge: "…'s changes did not reach the project - take in what it had changed?", with **Take in**
  and **Discard**. It comes from before 0.2.0, or is kept where a branch's worktree could not be read, or on an
  error. Only your click takes it in: **Take in** writes every file your project did not change since, and
  lists the rest under **Copy by hand**. See [Taking work in](../use/workspace.md#taking-work-in).

**Knowledge**
: The Memory page's second part, **Sources to look things up in**: expert topics, each read once from
  web pages or project files into pages and a guide. Roles that know a topic use it while they work,
  and an agent's **Recall** looks in its role's where the role has its **Look up** tile. See
  [Sources](../knowledge.md).

**Loop guard**
: KOLONİ's count of every agent's calls and messages that repeat with nothing moving between: the same
  call failing the same way, calls in a row each repeating one, the same message again. From the third
  repeat the agent is told with its results and its box shows a chip; at the fifth (the tenth call in
  a row) the agent is told once more, and the agent that opened it once. Since 0.2.1 it stops nothing
  and asks you nothing: the opener decides when it reads that, at its next step, and **Stop** is yours.
  See [What stops an agent](../agents/step-limits.md#when-an-agent-goes-round-in-circles).

**MCP server**
: A program on your machine that gives agents more tools. You add it on the Tools page, under
  **Servers**. Full auto's judge looks at each tool's call first unless you trust the server and mark the tool
  **Runs without asking** (no card since 0.2.1).

**Measure command**
: A command, set on the [Project page](../use/project-page.md#tests-and-git), whose last line of output is a score from 0 to
  100. It scores candidates. With none, an Evolve runs one round, and the Orchestrator takes in the one it
  judges best.

**Memory**
: What a project remembers between chats: your preferences, the project's rules and Project notes,
  facts and notes. See [Memory](../memory.md).

**Note**
: A piece of memory an agent wrote with its **Remember** tool. See [Memory](../memory.md).

**Notebook**
: A To-do story's short notes, for you to read: the Hive keeper's, from the draft the story came from. Only a chat
  To-do worked in before 0.2.0 is still given its job's. (An answer's shared notebook is the chat's **Notes** tab.) See
  [The job's notebook](../automation/todo.md#the-storys-notebook).

**Orchestrator**
: The agent you talk to in a chat. It plans, asks and checks, and hands parts of the work to
  sub-agents; a small job it does itself, and it decides what to hand on. Its role's Tools tiles say what
  it may do: untick its write tiles and it hands every change on.

**Outside content**
: Text that comes from outside your messages: web pages and searches, MCP tools' results, Knowledge
  pages and GitHub issues. KOLONİ frames it as data, not instructions, for the agents. See
  [Outside content](../security/model.md#outside-content).

**Page key**
: A secret that the KOLONİ page sends with every request, so that a program on your machine cannot
  approve cards or change settings in your place. It changes each time KOLONİ starts. Open KOLONİ
  from the link in its window.

**Part**
: In the project map, a folder with its own project file (such as `pyproject.toml` or
  `package.json`), with its language and test command.

**Permission level**
: What agents may do without asking, per chat: **Full auto**, the default, or **Full access** above it.
  See [Permission levels](../use/permissions.md).

**Full access**
: The level above Full auto (0.2.1), picked per chat: no judge, no card, no push question, KOLONİ's file tools open
  everywhere but KOLONİ's own data and records. It holds for an answer you start; one
  that wakes by itself goes at Full auto. Not offered while KOLONİ runs as
  administrator (root). See [Full access](../use/permissions.md#full-access).

**Plain chat**
: A chat with no folder ("No folder · a plain chat"). It is only talk: no files and no commands.

**Plan first**
: A choice in the permission level's menu under the message box. Each new message first gets a plan
  to approve before anything changes. ([Plan first](../use/plan-first.md))

**Project**
: A folder your agents work in. Each project has its own settings, memory and To-do list.

**Project notes**
: Lines you keep about a project, in their box: part of
  [Memory](../memory.md#project-notes), under the project's rules, given to the Orchestrator in every answer
  as notes.

**Project page**
: A project's own page, in a window over the chat, opened by ⚙ beside the folder button, the Chats page or
  Ctrl+K's **Project**: what truly belongs to that project - the secrets its commands may see, its map, tests and git, what a new
  chat in it starts with, and Delete project. See [The Project page](../use/project-page.md).

**Provider**
: Where a model runs: an OpenAI-compatible server, the Anthropic API, or a CLI you are signed in to
  (Claude Code, Codex, GitHub Copilot CLI, agy). You add providers on the Models page.

**Read pages**
: A tool (`read_page`) that reads one web page for a question: a CLI reads it and gives back what it made
  of the page for that question, framed as data. Every role with **Web requests** has it. See
  [Reading a page](../tools/built-in.md#reading-a-page).

**Reads like orders**
: What KOLONİ's short list of phrases finds in text that may try to steer a model ("ignore previous
  instructions", a turn marker, a mark nobody sees). In front of the judges it refuses: a preference the
  Orchestrator would suggest, a read outside the project whose path or pattern reads so; a command's
  words are told to Full auto's judge as a fact. Elsewhere it
  only marks (since 0.2.1): an agent's note, To-do task or notebook line is kept, says so on its row, and
  is handed to a model after KOLONİ's note to treat it as data. See the
  [security model](../security/model.md#outside-content).

**Ready for you**
: The panel and page that list everything waiting for your word in the open project (every project's in a
  plain chat, or with **All projects** picked on Chats). The panel lists the open chat's in two
  parts, **Needs your answer** and **Ready to take in**, then what waits elsewhere. The page holds
  **Waiting for your word** in one list and **Decided for you** - what was decided for you
  in the project ([Decisions](../use/decisions.md)) - with To-do beside them
  ([Ready and approval cards](../use/ready.md#the-page)).

**Recipe, team, team lead** (before 0.2.1)
: Saved orders of roles (recipes), named groups of roles with stages (teams) and the lead that ran each
  team. Gone since 0.2.1, deleted at the upgrade: the Orchestrator opens the roles it judges fit, and an
  order of work is said in your message or kept in the project's AGENTS.md. See the [upgrade
  notes](upgrade-notes.md#021) and [Which way to work](../agents/which-way.md#an-order-of-work-that-sticks).

**Role**
: What an agent is for: a description, instructions, the tools it may use and, if you like, its own
  model. KOLONİ comes with built-in roles such as Planner, Coder, Tester, Reviewer, Researcher,
  Debugger, Architect and Docs writer. You can add your own. The roles are one flat list, each with an
  on / off switch: an off role opens only when your message names it. See [Roles](../agents/roles.md).

**Room**
: Until 0.1.10, two to six agents working on one goal at the same time, in one working copy. Rooms are
  gone: a [discussion](../agents/discussions.md) lets agents talk a question through, and sub-agents
  work at the same time, each on its own part. An old chat's room
  is one line where it was; what was said in it is kept in KOLONİ's record.

**run_checks**
: Until 0.2.1, the Orchestrator's tool that ran KOLONİ's own checks of the work - the tests and the checks by kind
  of work - and wrote the answer's **Checked** section. Gone with them: the Orchestrator runs the project's tests
  itself and says what ran ([its own tools](../tools/built-in.md#the-orchestrators-own-tools)).

**Scout**
: The built-in role that keeps watch on the To-do list: it splits vague tasks, asks what is
  missing, flags duplicates, stale and blocked tasks, and checks finished tasks against what makes
  them done. (Until 0.2.0 KOLONİ also asked a model in its name for follow-up tasks after each
  message's work; see [Follow-up tasks](../automation/todo.md#follow-up-tasks).)

**Send now**
: The message box's first button (Enter) while an answer runs: your message goes into the answer at work,
  and the Orchestrator reads it while it answers. See [Send now and After this
  answer](../use/talk-while-agents-work.md#send-now-and-after-this-turn).

**Skill**
: A folder with a `SKILL.md` and its files, in the form Claude Code reads. You add skills on the
  Tools page and give them to roles; one an agent adds goes to Full auto's judge first (0.2.1).

**Spec and plan**
: The choice beside Plan first: for any job but a small, obvious one the Orchestrator first agrees with you on a design, written
  in `.koloni/specs/`, then writes the plan and works by it. No card. ([Spec and plan](../use/plan-first.md#spec-and-plan))

**Stop everything**
: The button in the top bar that stops every answer and agent in every chat and holds what starts by
  itself: no report wakes an answer. While it holds, it reads **Held · Resume**. See
  [Chat and canvas](../use/chat-and-canvas.md#writing-a-message).

**Story**
: On To-do (a tab of Work), tasks and bugs that go on together. Its state comes from its tasks; it is done
  only when you close it (**Close story** only closes it: no branch, no merge). It can have a short notebook,
  for you to read. A **bug** is a task about something that works wrong. See
  [Stories](../automation/todo.md#goals-and-stories) and
  [The job's notebook](../automation/todo.md#the-storys-notebook).

**Sub-agent**
: An agent that the Orchestrator (or another agent) opens for a part of the work. One the Orchestrator
  opens in a chat you write to works on a git branch of its own (where git can hold none, in the project
  itself, and is waited for); the Orchestrator's answer can end while it works, and its report wakes the
  next answer. Nothing asks you before one opens (0.2.1): its window's Details say its model and who picked it.

**Take in** (`take_in`)
: Bringing an agent's finished work into your project: its branch merged as one commit (**Merge** on its
  card), or a kept card's files (**Take in**, your click only: every file your project did not change since,
  the rest said, to copy by hand - no side to choose, no file to pick, no commit step after it). The
  Orchestrator does it with `take_in` when it judges
  the work ready, in every answer but a plan's and at every level - KOLONİ takes nothing in by itself -, unless you said you want to look first or that it should not go in yet;
  the card then says **Taken in by the Orchestrator** and the words it quoted as yours. A file holding a secret KOLONİ knows, a clash with your own change
  and a steering file (but an instruction file or one under `.github/`) always wait for your click; a root lockfile goes
  in, its fact told. `take_in` can also send the work as a pull request or discard it (0.2.1: its `way`) - a discard
  keeps the branch in git and removes only its worktree folder. No test of KOLONİ's runs before it: the agent's
  report says which tests it ran, and the Orchestrator runs the project's tests once the work is in. To take it back
  out, say so: the Orchestrator's git tool reverts the commit (`revert`). See
  [Sub-agents](../use/permissions.md#sub-agents).

**Thinking**
: How hard a role's model thinks, set on its Model card: **Auto** (the agent that opens it picks a level
  for each task, up to a most) or **One fixed level**, on a ladder from Off to Max. See
  [Roles](../agents/roles.md#editing-a-role).

**Tier**
: How strong you say a model is: **fast**, **balanced** or **strongest**. You set it for each model on
  the Models page. A model with no tier is never picked by itself.

**To-do**
: A project's tasks, in your order, on the Work page's To-do tab: stories hold tasks and bugs. Nothing on it
  starts by itself: you tell the Orchestrator in a chat which tasks to work on, and it marks the one it
  works on **doing** - a label, which starts and holds nothing. The Orchestrator adds and changes tasks itself, on the record; you delete or reopen what you do not want. See [To-do](../automation/todo.md).

**Topic**
: The messages of a chat that go on with one piece of work. The Orchestrator is sent its own topic's
  messages and answers, and the chat's other topics by name only; an agent of an earlier answer is gone
  on with only inside its topic. **New topic**, under the message box, starts one with your next message. See
  [Topics](../memory.md#topics).

**Turn** (before 0.2.0)
: What older versions called a message and the work it started. See **Answer**.

**Where the work is**
: Three folded sections of the [Source Control](../use/source-control.md#where-the-work-is) bar: the
  agents' copies in this chat, the other branches, and what an agent said that git does not show, each
  saying how the work stands. The git button in the top bar ("⑂ main · 4 changed") opens the branch
  picker. See [Branches](../use/workspace.md#branches).

**Woken answer**
: An answer of the Orchestrator's that an agent's report started, with no message of yours: "after
  Coder's report" stands where your message would. It reads the report and does only what can be undone;
  it is never your word. See [Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background).

**Work**
: A page on the rail (0.1.10; once **Ready**), with the count of what waits for your word: two tabs,
  **Ready for you** and **To-do**. It opens on the tab shown last. See
  [Ready and approval cards](../use/ready.md#the-page).

**Workspace**
: The side window with the project's files, what agents changed, wrote or showed, and what waits
  for you.

**Working copy**
: Where a sub-agent makes its changes, apart from your folder. Every agent the Orchestrator opens works
  on a git branch of its own, in a worktree, and the agents it opens work on that branch - an agent
  that only reads gets one for the agents it opens; where git can hold no branch it works in the project itself; an agent of one part
  works on a branch of the whole project too, its commands in its part's folder. The work comes back to you
  on a card to merge or discard ([Workspace](../use/workspace.md#working-copies)); a **kept card** holds
  work kept on disk, with **Take in** and **Discard**.

## How a CLI runs

A CLI provider has a setting **How it runs**:

| On screen | What it means |
|---|---|
| One session per agent, with KOLONİ's tools | One CLI session per agent, using KOLONİ's tools. |
| One run per model step, with KOLONİ's tools | Claude Code only: the CLI runs once for each model step, slower, and the answer arrives all at once. |
| Native: its own tools, in the project | The CLI uses its own tools in your folder, on its own check: Claude Code, Codex and Copilot (where a new provider starts), and agy, which is experimental. |
| Reads with its own tools; started without leave to write or run | agy only, saved so before 0.2.1: it reads with its own tools and cannot change anything. |

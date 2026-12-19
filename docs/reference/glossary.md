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
: A button on a command's card. It keeps a rule for that chat, so the same kind of command runs
  without a card next time. See [Permission levels](../use/permissions.md).

**Answer**
: The Orchestrator's reply to your message, or to an agent's report: its steps, the agents it opened and
  their changes. It can end while agents it opened work on; a report wakes a new one. The canvas draws one
  answer at a time, from what really happened; **Stop** ends the answer, not the agents it opened in the
  background. See [Chat and canvas](../use/chat-and-canvas.md) and **Background agent**.

**Ask for changes**
: A button on an **Ask me** step's card in a recipe before 0.2.1 (**Go on**, **Ask for changes**, **Stop**): it
  asked what to change, then had the same step again. Since 0.2.1 the step is **Ask the Orchestrator**, with no card:
  its lead asks the Orchestrator. See [The parts of a recipe](../agents/recipes.md#the-parts-of-a-recipe).

**Ask the Orchestrator**
: A recipe step's mark (**Ask me** before 0.2.1): before the next step, its lead asks the Orchestrator whether the
  step's work is approved; the Orchestrator answers from your words and instructions, or asks you. No card of
  KOLONİ's; the strip shows the step "asking the Orchestrator". See
  [Answering for you](../automation/answering-for-you.md#a-recipes-ask-the-orchestrator).

**Background agent**
: An agent the Orchestrator opened in the background: the Orchestrator goes on at once and reads the
  agent's report when it comes. In a chat you write to, the answer may end before it: the agent works on
  after the answer that opened it ended, and its report wakes a new answer of the Orchestrator's (or reaches
  the one at work). Its own **Stop** or **Stop everything** ends it - **Stop** on the answer does not -, and
  so do the token limit for its message, **Stuck after this many minutes with no progress** and, as a last
  resort, **A background agent runs at most (hours)** (Settings › Limits and money; 8 hours unless you
  change it, never while a card of it waits for you). An agy Orchestrator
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
: Attached to a recipe step (**+ Candidates**): the step's job given to 2 to 5 agents of its role at once,
  each in its own working copy. Each one's work is scored from 0 to 100 by the project's **Measure
  command** (KOLONİ runs none of its tests); KOLONİ's gate puts out one that did not finish or changed
  nothing, and KOLONİ picks the best of the rest with no card, at every level: the highest score with no flag,
  else the one the **Judge** scores highest, reading them once ([The pick](../use/candidates.md#the-pick)). **Evolve**
  (**+ Evolve**) is Candidates round after round; with no measure command it is one round
  ([Evolve](../use/candidates.md#evolve)). Drawn left of the step as a comb: one cell a candidate, one
  row a round.

**Card**
: A box in the chat that waits for your answer, for example "Run this command?" with
  **Run once**, **Always run …** and **Reject**. There are cards for file changes, commands, web
  searches, secret files, opening a sub-agent, plans and more.

**Candidates (from the chat)**
: `/candidates` or `/evolve` before a message, or **Candidates** / **Evolve** under **More**: the
  Orchestrator picks a role and has 2 to 5 of it try the task, each on a git branch of its own; KOLONİ
  measures each and tells its order, and the Orchestrator takes in the one it judges best. A number you type is kept. With Plan first on, each writes a plan and
  the Orchestrator proposes one for you to approve. See [Candidates from the chat](../use/candidates.md).

**Checks step**
: Before 0.2.0, the locked last step 🔒 of every recipe: what KOLONİ checked at the recipe's end, and its
  Fix rounds. Gone since 0.2.0: the editor draws none, and a recipe saved with one keeps its `checks` as it
  was, read by nothing ([Formats](formats.md#recipes)). The steps' agents run their tests, and the
  Orchestrator runs the main check, `run_checks`, once it takes the work in.

**Compare**
: Gone since 0.1.12 (one message to two models side by side). Old comparisons still show in their chats;
  use [Candidates](../use/candidates.md) to try a task several ways.

**Coordinator**
: Before 0.2.0, the page's word for a team's lead ("*Team* coordinator"). See **Lead (a team's)**.

**Core**
: The facts in a project's memory: what you approved or wrote yourself. See [Memory](../memory.md).

**Decided for you**
: Where you see what was decided for you - the decisions the Orchestrator took without asking and noted, "Decided: …" (when you
  did not answer its question in Settings' minutes too: **When you're away**; their
  **Change** takes your own words); an answer's [Not done](../use/permissions.md#not-done-this-turn) - the
  commands KOLONİ's judge refused (with **Refuse and go on**) and the reads outside the project that were not read,
  with **Allow and go on** and **Leave**; an answer's commands that ran as with the judge off where every
  judge's provider had no room ("Judge could not be asked …"); the reads outside the project it let
  through at Full auto; the candidates it picked with no card on the Judge's word; the Orchestrator's take-ins
  (`take_in`); an earlier version's cards it answered for you; the tasks it added to or changed on
  To-do; and a push that went on your word. The project's whole list is on Work's Ready
  for you tab, with OK and Change; a chat says it in one line: [Decisions](../use/decisions.md).

**Discussion**
: Several agents talking one question through in rounds, with nobody changing anything meanwhile.
  An agent starts one; it has a token budget.

**Fact**
: A short piece of memory that you approved or wrote, usually pointing to lines of a file. It is
  given to an agent whose task names its subject.

**Fix the findings**
: Before 0.2.0, a button on **Teams' work is ready** that sent a recipe's findings back for a fix round.
  Gone since 0.2.0, with that card: the Orchestrator sends a lead's work back with a message, and the
  lead goes on on the same branch.

**Hive keeper**
: The built-in role that keeps the To-do list: it turns a goal into stories and tasks, each with what
  makes it done, and puts them in order. The rough note's **Split into tasks** on To-do asks the Hive keeper for its
  way of writing a note as stories and their tasks. See [To-do](../automation/todo.md).

**Judge (role)**
: The built-in role that compares a recipe step's **Candidates**' work: where no score tells them apart
  (no measure command, a tie at the top, or the top one flagged), KOLONİ asks it once, at every level,
  with your request and each candidate's change under a letter, for a score from 0 to 100 and a reason
  each - a small model's reading of the diffs, not a test; it has no tools and no agent opens it. It runs on the model you give the role, else Settings'
  **Judge model** (the one Full auto's judge asks about commands and reads outside the project), else
  the Fast tier's first. Switched off, it is never asked. See [Candidates](../use/candidates.md#the-judge)
  and [Roles](../agents/roles.md#the-roles).

**Journal**
: The notes in a project's memory: what agents wrote while they worked. Agents find notes only
  when they look.

**Kept card**
: A card that holds an agent's work kept on disk as files - a copy, or a branch's worktree - rather than as a
  branch to merge: "…'s changes did not reach the project - take in what it had changed?", with **Take in**
  and **Discard**. It comes from before 0.2.0, or is kept where a branch's worktree could not be read or its
  work could not be finished on the branch, as KOLONİ closed while an agent the answer waited for still
  worked, or after a crash. Only your click takes it in: **Take in** writes every file your project did not change since, and
  lists the rest under **Copy by hand**. See [Taking work in](../use/workspace.md#taking-work-in).

**Knowledge**
: The Memory page's second part, **Sources to look things up in**: expert topics, each read once from
  web pages or project files into pages and a guide. Roles that know a topic use it while they work,
  and an agent's **Recall** looks in its role's. See [Sources](../knowledge.md).

**Lead (a team's)**
: A team's own lead, shown as "*Team* lead". It runs its team's stages and reports to the
  Orchestrator. See [Teams](../agents/teams.md#leads).

**Loop guard**
: KOLONİ's watch over every agent's calls and messages, for one that goes round in circles: the same
  call failing the same way 5 times, 10 calls in a row each repeating one, or the same message 5 times
  with nothing moving between. The first time, the agent is told; the second time a sub-agent is
  stopped and its Orchestrator told, and in an answer to your own message, a card asks you about the
  Orchestrator.
  See [What stops an agent](../agents/step-limits.md#when-an-agent-goes-round-in-circles).

**MCP server**
: A program on your machine that gives agents more tools. You add it on the Tools page, under
  **Servers**. Each tool asks before it runs unless you say otherwise.

**Measure command**
: A command, set on the [Project page](../use/project-page.md#tests-and-git), whose last line of output is a score from 0 to
  100. It scores candidates. With none, an Evolve runs one round: in a recipe's step the **Judge** reads its candidates once; in the
  chat the Orchestrator takes in the one it judges best.

**Memory**
: What a project remembers between chats: your preferences, the project's rules and Project notes,
  facts and notes. See [Memory](../memory.md).

**Note**
: A piece of memory an agent wrote with its **Remember** tool. See [Memory](../memory.md).

**Notebook**
: A job's short notebook - a To-do story's, or a task's of no story (a task's chat) -
  given to every answer of the job as data, for as long as the job runs. KOLONİ, the Orchestrator, the agents'
  notes for the whole answer and yours go in. See
  [The job's notebook](../automation/todo.md#the-storys-notebook).

**Orchestrator**
: The agent you talk to in a chat. It plans, asks and checks, and hands parts of the work to
  sub-agents; a small job it does itself, and it decides what to hand on. Its role's Tools tiles say what
  it may do: untick its write tiles and it hands every change on. (Behind the scenes its role is named
  Lead.)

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
  `package.json`), with its language and test command. In a recipe drawing, a step or a group of
  steps.

**Permission level**
: What agents may do without asking: **Full auto**, the one level since 0.2.1.
  See [Permission levels](../use/permissions.md).

**Plain chat**
: A chat with no folder ("No folder · a plain chat"). It is only talk: no files and no commands.

**Plan first**
: A switch in the permission level's menu under the message box. Each new message first gets a plan
  to approve before anything changes.

**Project**
: A folder your agents work in. Each project has its own settings, memory and To-do list.

**Project notes**
: Lines you keep about a project, in their box: part of
  [Memory](../memory.md#project-notes), under the project's rules, given to the Orchestrator in every answer
  as notes.

**Project page**
: A project's own page, in a window over the chat, opened by ⚙ beside the folder button, the Chats page or
  Ctrl+K's **Project**: what truly belongs to that project - where its commands run, its map, tests and git, what a new
  chat in it starts with, and Delete project. See [The Project page](../use/project-page.md).

**Provider**
: Where a model runs: an OpenAI-compatible server, the Anthropic API, or a CLI you are signed in to
  (Claude Code, Codex, GitHub Copilot CLI, agy). You add providers on the Models page.

**Read pages**
: A tool (`read_page`) that reads one web page for a question: a CLI reads it and gives back what it made
  of the page for that question, framed as data. Every role with **Web requests** has it. See
  [Reading a page](../tools/built-in.md#reading-a-page).

**Ready for you**
: The panel and page that list everything waiting for your word. The panel lists the open chat's in two
  parts, **Needs your answer** and **Ready to take in**, then what waits elsewhere. The page holds
  **Waiting for your word** in one list and **Decided for you** - what was decided for you
  in the project ([Decisions](../use/decisions.md)) - with To-do beside them
  ([Ready and approval cards](../use/ready.md#the-page)).

**Recipe**
: The drawn steps of a piece of work: who does each step, what runs at once, where it loops back
  and how it ends. Recipes are on the Agents page. Five ready ones are in the list; the others wait
  under it in **More ready recipes**, each with **Add**. See [Recipes](../agents/recipes.md#making-a-recipe).

**Role**
: What an agent is for: a description, instructions, the tools it may use and, if you like, its own
  model. KOLONİ comes with built-in roles such as Planner, Coder, Tester, Reviewer, Researcher,
  Debugger, Architect and Docs writer. You can add your own.

**Room**
: Until 0.1.10, two to six agents working on one goal at the same time, in one working copy. Rooms are
  gone: a [discussion](../agents/discussions.md) lets agents talk a question through, and sub-agents
  (or a recipe's **All at once** step) work at the same time, each on its own part. An old chat's room
  is one line where it was; what was said in it is kept in KOLONİ's record.

**run_checks**
: The Orchestrator's tool that runs the project's main check - your test command and the checks by kind of
  work that are on - on the work as it is, and answers green, red or not complete. It only measures: it
  holds nothing back, sends nothing back, takes nothing in and opens no Reviewer. The Orchestrator calls it
  once the work is together; its lines are the answer's **Checked** section. See
  [What run_checks runs](../use/checked.md#what-run_checks-runs).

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
  Tools page and give them to roles.

**Stop everything**
: The button in the top bar that stops every answer and agent in every chat and holds what starts by
  itself: no report wakes an answer. While it holds, it reads **Held · Resume**. See
  [Chat and canvas](../use/chat-and-canvas.md#writing-a-message).

**Story**
: On To-do (a tab of Work), tasks and bugs that go on together. Its state comes from its tasks; it is done
  only when you close it (**Close story** only closes it: no branch, no merge). It has a short notebook,
  given to its answers as data. A **bug** is a task about something that works wrong. See
  [Stories](../automation/todo.md#goals-and-stories) and
  [The job's notebook](../automation/todo.md#the-storys-notebook).

**Sub-agent**
: An agent that the Orchestrator (or another agent) opens for a part of the work. One the Orchestrator
  opens in a chat you write to works on a git branch of its own (where git can hold none, in the project
  itself, and is waited for); the Orchestrator's answer can end while it works, and its report wakes the
  next answer.

**Take in** (`take_in`)
: Bringing an agent's finished work into your project: its branch merged as one commit (**Merge** on its
  card), or a kept card's files (**Take in**, your click only: every file your project did not change since,
  the rest said, to copy by hand - no side to choose, no file to pick, no commit step after it). The
  Orchestrator does it with `take_in` when it judges
  the work ready, in every answer but a plan's and at every level - KOLONİ takes nothing in by itself -, unless you said you want to look first or that it should not go in yet;
  the card then says **Taken in by the Orchestrator** and the words it quoted as yours. A secret, a clash with your own change
  and a steering file (but an instruction file or one under `.github/`) always wait for your click; a root lockfile goes
  in, its fact told. `take_in` can also send the work as a pull request or discard it (0.2.1: its `way`) - a discard
  keeps the branch in git and removes only its worktree folder. No test of KOLONİ's runs before it: the agent's
  report says which tests it ran, and the Orchestrator runs `run_checks` once the work is in. To take it back
  out, say so: the Orchestrator's git tool reverts the commit (`revert`). See
  [Sub-agents](../use/permissions.md#sub-agents).

**Team**
: A named group of roles with stages: Plan, Build, Check, and Write & keep up. A chat can work with
  teams, picked under **Teams for this chat**: **Orchestrator decides**, **Manual** or
  **No teams**.

**Teams' work is ready**
: Before 0.2.0, the card where a recipe's work ended, with **Take in**, **Fix the findings** and **Ask for
  changes**. Gone since 0.2.0: a recipe's work is its team lead's git branch and waits on the lead's card,
  which the Orchestrator takes in with `take_in` - or you, with **Merge**. An older chat's card still shows
  and only tells. See [How a recipe runs and ends](../agents/recipes.md#how-a-recipe-runs-and-ends).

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
  works on a branch of the whole project too, its commands in its part's folder. Only a recipe step's
  candidates still get a plain copy of your project, outside your folder (in its `.koloni/copies/` where
  it has no git): the pick brings the winner in, the others are left on disk. The work comes back to you
  on a card to merge or discard ([Workspace](../use/workspace.md#working-copies)); a **kept card** holds
  work kept on disk, with **Take in** and **Discard**.

## How a CLI runs

A CLI provider has a setting **How it runs**:

| On screen | What it means |
|---|---|
| One session per agent, with KOLONİ's tools (recommended) | One CLI session per agent, using KOLONİ's tools. |
| One run per model step, with KOLONİ's tools | Claude Code only: the CLI runs once for each model step, slower, and the answer arrives all at once. |
| Native: its own tools, in the project | The CLI uses its own tools in your folder and asks KOLONİ before each one. Experimental: offered with **Show experimental features** on. |
| Reads with its own tools; started without leave to write or run | agy only: it reads with its own tools and cannot change anything. |

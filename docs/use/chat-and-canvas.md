# Chat and canvas

The chat is where you talk to the Orchestrator. The canvas behind it draws each answer from what was
recorded: the agents, their tools, commands and the files they changed. Nothing on it is simulated.

![The main screen: the chat at the left, and on the canvas the answer drawn as You, the Orchestrator and the Reviewer it opened](../images/main-screen.png)

*An answer on the canvas, with the chat beside it.*

[![The work on a message: your message, an optional plan to approve first, the Orchestrator's answer and the agents it opens, each on a git branch of its own (a recipe on its lead's branch), the answer ending while they work on, a report that wakes a new answer, the finished work waiting on its branch's card, take_in or your Merge into your folder, and run_checks](../diagrams/turn.svg)](../diagrams/turn.svg)

*The work on a message, from your message (and its plan, with [Plan first](plan-first.md)) to the work in your folder: each agent works on a branch of its own, and its finished work waits on its card until the Orchestrator takes it in or you press Merge ([Talking while agents work](talk-while-agents-work.md#agents-in-the-background)).*

## The chat

Open, the chat is a column at the left of the canvas, as tall as it. Drag its right edge to make it
wider or narrower (or focus the edge and use the arrow keys); the width is kept.

The chat panel has three tabs:

- **Chat**: "Your conversation with the Orchestrator".
- **Talk**: "What the agents say to each other, to hand work on or ask one another".
- **Notes**: "A shared notebook: you and the agents leave notes here, kept from message to message and
  given to new agents". In an answer of a To-do story or task, a note for the whole answer
  also goes into that job's [notebook](../automation/todo.md#the-storys-notebook).

Under a sub-agent's report - in **Talk**, and in the chat of a CLI Orchestrator, which gets the report as a
message, folded to one line - KOLONİ says what that agent did, counted from its own record, not the
agent's words: under a small "What it did · from
KOLONİ's record", "read 4 files · wrote 3 · ran 1 command · ✓ tests passed · 0 web" (a failed run "✗
tests failed · exit 1"; work it wrote and that was let go after - a candidate not picked, a copy you turned
down - "wrote 2, none kept"), then, under "files it wrote", the files it wrote, and on a row of its own the test command
it last ran. A long path is cut in its middle; point at it for the whole of it. **✓ tests passed**, with its tick,
is said only of a run KOLONİ could read as the whole suite - a tests folder given to the runner (`pytest tests`,
`unittest discover -s tests`) counts as the whole suite. A run that picked particular tests - by name, by file,
with `-k` - says so: **picked tests passed**, with no tick, "on the tests it picked" beside its command. A test
command it could not read (`coverage run -m pytest`, `echo pytest`, a command with a comment or on several lines)
is said to have passed, muted and with no tick: **a test command passed**. A failed run is always said - also
when a later command it cannot read passed. A key in the command is not shown. It is
KOLONİ's own count, kept with the message apart from the report's words, and shown only where KOLONİ made one: a
line in a report that only reads like it is the agent's words, shown as the rest of its report. In the same way a
message is drawn "from KOLONİ", with its part handed on as data folded under its label, only where KOLONİ wrote
it (a request or an answer between teams that did not reach the one it was for): an agent's message written in
those words is its own. Each **Talk** message is drawn as the chat draws an agent's -
numbered steps, code and fenced blocks -, and a long one shows its first 12 lines, with **Show all** and
**Show less**. A sub-agent's question to the Orchestrator and the Orchestrator's answer are the exception: their words
are shown as they were written, with no markdown, and the question's row says **delivered** once the Orchestrator has
read it, then **answered**, **got no answer** or **told to ask in its reply**
([Answering for you](../automation/answering-for-you.md#your-agents-questions)).

**Hide chat** (or Esc) folds it to one line at the canvas's bottom left that says how many messages are
unread and how many things wait for you.

### Writing a message

- While an answer runs, **Send** becomes **Send now** (Enter): your message goes into that answer and
  the Orchestrator answers it there. **After this answer**, beside it, queues it as before: it waits
  and gets an answer of its own. A queued message can be removed. See
  [Talking while agents work](talk-while-agents-work.md). **Stop**, on the line over the message, stops the work. If KOLONİ restarts before a queued message
  runs, it stays in the chat as "Not sent: KOLONİ restarted", with **Send** to send it now.
- **Stop everything**, in the top bar on every page, stops every answer and agent in every chat and holds what
  starts by itself: no agent's report wakes an answer. It asks first, saying
  what runs and what will be held. Then the button reads **Held · Resume**; its panel lists the chats it
  stopped and what is held, with **Resume**. Your own messages still run while it holds.
- **The bell**, in the top bar, holds what happens out of sight: something begins to wait in another chat
  ("Coder asks you · Shop", "Changes wait for you · Shop"), an answer ends, a queued message starts, the
  monthly budget reaches 80%, or a CLI's plan nears its limit. Nothing pops up inside KOLONİ's page (a desktop
  notification still shows where you switched it on, Settings › Notifications): each note goes on the
  bell's **Recent notifications**, newest first, with **Open** (to its chat, or to Usage), and the bell
  counts the notes that came since you last opened it. It shows once the first note has come; the list
  holds the last 50 and is empty again after a reload. A screen reader hears each note once. Nothing is
  said of the chat you have on screen.
- On **Stop** or **Stop everything**, an agent on a branch of its own keeps its work committed there, on
  its card, and a team's recipe keeps its work on its lead's branch and card. A sub-agent's plain working
  copy with changes is kept on a card for **Take in** or **Discard**. See
  [Branches and Take in](workspace.md#when-an-agent-stops).
- Pasted code becomes a code block by itself, with **Paste as plain text** to undo that.
- **New topic** starts a new topic with the next message: the Orchestrator is then sent that topic's messages
  only, and the earlier topics by name. See [Topics](../memory.md#topics).
- The message box is one box. Its top line says what the chat does now: "Orchestrator is ready" with the
  model (choose the model there - for this chat only; a new chat starts on the model of Settings › How agents work ›
  [A new chat starts with](../settings.md#a-new-chat-starts-with); on GitHub Copilot's `auto` or `fusion` it names the
  model Copilot picked last, "fusion → gpt-6-luna", with Copilot's reason in its tooltip). The model you choose there
  runs the Orchestrator; the agents it opens run on their roles' models, and the window says which for this chat:
  "This model runs the Orchestrator. Agents run on their roles' models: gpt-6-luna: Planner, Coder, Tester, Reviewer
  +2 · gpt-6.1-sol: Debugger · haiku: Researcher" - grouped by model, three groups shown and **+N more** for the
  rest; where every agent is on the chat's model, "Agents run on this model too." Roles on the chat's model (**As the
  chat**, or on its provider with no model of their own) show the model you are choosing, a role that cannot run
  there says why, and an Orchestrator on its role's own model is
  said so ([Which model a chat uses](../models/providers.md#which-model-a-chat-uses)). While an answer runs, the line says what it does now,
  for how long, the tokens written and the tier or model, with **Stop** and how many messages are queued;
  "waits for your answer" while it asks.
  What is not known is left out: a CLI that does not tell its tokens shows none. Where the line is narrow, the
  tier goes first, then the tokens, then the time, then the model's name (down to its icon); what it does is cut last.
- Under the message, one row: **Attach**, the permission level as two comb cells and its name (a click
  opens its menu: the level - Full auto, the one since 0.2.1 - with a line on what it does, Full auto's judge and
  the **Plan first** switch - see [Permission levels](permissions.md) and [Plan first](plan-first.md); while Plan
  first is on, the level reads "Full auto · plan"), **Auto-read**, **Dictate** and **Send**.
- Under the box, quiet words: **Workspace** with its number, **New topic**, **More** (**Candidates** and **Evolve**, which put `/candidates` or `/evolve` in the box) and, at the right,
  how many things wait elsewhere ("2 more wait elsewhere"), which opens Ready for you.
- No settings under the box (0.1.11): each of a chat's own is set where it is used
  ([a chat's own settings](../settings.md#this-chat)) - its teams with
  [Teams for this chat](../agents/teams.md#teams-for-a-chat) over the canvas, its folders with the
  [folder button](#the-folder-button), a page's scripts over the page's preview in the
  [Workspace](workspace.md#page-scripts), what runs without asking on the [Project page](project-page.md) (⚙ beside the
  folder button; in a chat with no folder, its own list there). The rest is [Settings](../settings.md), the same in
  every chat.
- In a narrow chat the model shows as its arrow alone (its tooltip and its window say the whole name); while the
  row under the box has no room for all its words, what waits reads "2 wait"; at the narrowest **New topic** and **More** keep only their icon. The level always shows its name
  ("Full auto").
- Type `/` for slash commands: `/new`, `/stop`, `/model`, `/mode`, `/plan`, `/candidates` and `/evolve`
  ([Candidates from the chat](candidates.md)), a role's name to hand it a task, and your own commands (Settings › How agents work › More).

### What the chat shows

- The chat reads at VS Code's sizes: answers and your messages at 13 px, headings at 16, 14 and 13 px, code at
  11.5 px. Each answer of the Orchestrator's has no card around it: a small head (who answered, with which
  model, when), its steps, its words. Where GitHub Copilot's `auto` or `fusion` picked the model, the head
  says so ("fusion → gpt-6-luna"), and a quiet line under it gives Copilot's own reason (two lines at most,
  the whole of it in its tooltip). The Orchestrator's name in the head opens its window.
- A step is a quiet row with an icon for its kind (a book reads, a pencil edits, a terminal runs), its file
  as a small pill. Two or more tool calls in a row by the same agent are one line, such as "Read 4 files,
  listed 4 folders"; the newest is open while it runs and closes once words come after it. A command opens
  by itself while its output comes or when it failed, its output 6 lines tall, then scrolling.
  A command that is running has **Stop** on its row: it ends that command alone, with what it started - its
  agent is told you stopped it, with what it printed, and goes on (a server's Stop ends the server; a CLI's
  own command's ends that CLI's current answer; one of KOLONİ's own test runs is "Tests not finished: stopped"
  under Checked). **Stop** on the answer ends that answer; agents it opened in the background work on
  ([Stop and Message on one agent](talk-while-agents-work.md#stop-and-message-on-one-agent)).

    ![The chat while the Orchestrator's command python -u slow.py runs at Full auto: its row says working, with Stop at its right, and its output open under it, its ticks so far; the message box below with the command's name, Local and the answer's own stop](../images/command-stop.png)

- Once an answer is over, everything before its last words folds into one line, "Completed 5 steps in 32s",
  which counts what failed or was rejected ("1 failed"); a click opens it. With a step that failed, the first
  one's reason is a line under it ("↳ …"), so why something did not happen is in sight. Sub-agents, discussions,
  a server that still runs and every card that waits for you stay outside it, in sight.
- The Orchestrator's question waits just above the message box: numbered options, your own answer and
  **Submit**; keys 1-9 pick an option and Enter sends it; "‹ 1/2 ›" when it asks two. In its answer one line
  says it asks (a click goes to the card) and, once answered, "Question: … / Answered: …" opens to its
  options with the one given ticked. KOLONİ's own cards stay in the answer; a sub-agent's question goes to
  the Orchestrator, a row between the two ([Answering for you](../automation/answering-for-you.md)).
- **A finished agent's work** waits on its card in the chat, and as a **Ready to take in** row in
  [Ready for you](ready.md): **Merge koloni/coder-3f2a91 into main?** with the files it changed, each with
  its diff, and "Coder made these on branch koloni/coder-3f2a91, in a worktree of its own, where KOLONİ
  committed them." **Merge** brings what the branch holds then into your branch as one commit by KOLONİ
  and deletes the branch (**Keep this branch after merging** keeps it); **Discard** deletes the branch
  and its worktree. The Orchestrator may take it in itself with
  [take_in](../tools/built-in.md#take-in): the card then says **Taken in by the Orchestrator**, on its own
  judgement or with the words of yours it quoted, and which commit it made ("Committed 2 files of
  Coder's as 3f2a91c0d1: …"). Where the folder is no git repository the agent writes in the project
  itself, and no card comes. See
  [A finished branch waits on its card](workspace.md#a-finished-branch-waits-on-its-card).
- Nothing of To-do starts in a chat by itself: tell the Orchestrator which tasks to work on
  ([To-do](../automation/todo.md#working-through-to-do)). A To-do task's work an older version ran still
  shows as its task (**From To-do**, with **Done? - "…"** under it).
- A link in an answer to a file of the project - Created `[sales-review.pptx](reports/sales-review.pptx)`, a
  path from the project's folder or one under it written in full - opens the
  [Workspace](workspace.md#show-in-folder) on that file, where **Show in folder** (and, for a document,
  **Open**) take it further; a click or Enter. One KOLONİ cannot find in the project turns into its plain text.
  A path elsewhere on your machine, or one whose `..` leads out of the project, is plain text and never a
  link; a web address opens in a tab of its own, as before.
- While an answer runs with agents at work, a plan of the Orchestrator's or something that waits for you,
  one line over the chat says so: "3 agents at work · step 3 of 6 · 1 waits for you · ≈ 0.40 USD". It
  stays while agents work on after the answer has ended ("1 agent at work"). A click opens **At work on
  this message** (with no answer running, **At work in this chat**), each agent with **Stop** and
  **Message**. See
  [Talking while agents work](talk-while-agents-work.md#the-line-over-the-chat).
- At the foot of an answer that did something, once it is over, one line sums it up at the right, such as "2
  agents · 3 files changed", with what is left open. **details ▸** shows the files, sub-agents, tokens and
  known cost.
- **Copy** (the answer as written) and **Read aloud** stand at the foot's left: always under the latest
  answer, under older ones when you point at them or tab into them.
- A message's **⋯** menu has **Copy** and **Show its work on the canvas**.
- While a task of a To-do story is marked **doing** in this chat (the Orchestrator marks the task it works
  on), one line over the messages says so: **Story · Login · 2 / 3 · 📓 notes** - the story and that task's
  place among its tasks. **📓 notes**, there once the notebook has a note, opens the
  story's [notebook](../automation/todo.md#the-storys-notebook). In a narrow chat only the story and its place stay.
- A long chat opens on its newest 40 answers, and on every older one that still waits for you (a card to take in, a
  question, a decision to OK). Over them, **Show 40 earlier answers** reads the 40 before, as often as you press it;
  "560 older answers are not shown" says how many are left. The canvas's answers and the Workspace's **Changes**
  reach the answers read so far; search and the decision log read the whole chat.

### Taking work back

KOLONİ has no Undo button of its own for an answer (since 0.2.0 there is no **Undo these changes** and no
**Restore to before this message**). Taking work back is git's, as it is when you work with a coding agent
in a terminal:

- **Work an agent did** reaches the project as one commit, when it is merged (its card's **Merge**, or the
  Orchestrator's take-in; the card names it: "Committed 2 files of Coder's as abc1234…"). Say "take that back" in the chat: the Orchestrator
  reverts that commit with the git tool's `revert`, which makes one new commit that takes its changes out
  (`git revert abc1234`). With Full auto's judge on it goes to the judge, which may let it run, give it a card or refuse it
  ([the Orchestrator's git tool](source-control.md#the-orchestrators-git-tool)). The Orchestrator's
  take-in is told which commit that is and that the git tool's `revert` of it takes the work out; where
  the merge brought nothing new (your branch held all of it already), no commit is made: its card says
  "Nothing new of Coder's: the project held all of it already, so no commit was made.", and the
  Orchestrator is told so - never a commit of yours as the one to revert.
- **What the Orchestrator wrote itself** in the project, and **work taken in but not committed** (an
  agent's copy taken in, or work in a folder with no git): KOLONİ commits neither. Each change has a
  **Revert** on its row in **Changes**, which puts that file back as it was, unless it was edited since.
  Once it is committed (by the Orchestrator's git tool, or by you), ask for that commit to be reverted.
- **Your own last commit**, not pushed yet: **Undo the last commit** in
  [Source Control](source-control.md) takes it back and keeps its changes staged.
- Several answers back: ask for each commit to be reverted, newest first, or use git yourself
  (`git reset`). KOLONİ has no button for it.

Before a revert KOLONİ looks at your own work, just before git runs: the Orchestrator's revert is
refused while something is staged, while a merge or a rebase is under way, where you have uncommitted
changes in a file the commit touches, or where something of yours that git does not track stands where
the revert would write (a file at a path it brings back; a file, a link or a junction where it needs a
folder). If the commit does not revert cleanly, nothing is left half done: the card says "does not revert
cleanly: form.py". The chat stays as it is - no message is deleted. What commands did, and notes put in
memory, are not taken back.

### The context button

The top bar has a **context** button for the answer, such as "context 62%". It opens what each agent of the
answer holds, of its model's window, with **Compact now** for a lead that KOLONİ compacts: its older part is
summarised now, as it would be once past **Summarise a long context at (%)** in Settings.
The button is there for every answer, as "context –" where nothing was measured. Which CLIs KOLONİ compacts
is in [Set up a CLI](../models/setup-cli.md#going-on-from-the-last-turn).

## Tabs above the canvas

Each open folder (project) is a tab; a chat with no folder is under **No folder**. A tab's dot turns orange
while a chat in that folder waits for you. **+** goes to another folder; closing a tab closes no chat.

## The folder button

At the top left. Its panel, **This chat's folders**, shows the main folder ("agents work here, commands
run here") with **Change**, and offers **Open a folder…** and **No folder · a plain chat**. A chat that
has messages keeps its folder; picking another opens a new chat there.

**Also in this chat** lists other folders the chat's agents may use, each **read** or **read & write**
(click to switch). **+ Add a folder** adds one, read only at first. **Keep for this project** and **Save
as this folder's default** keep the list.

**⚙** right beside the folder button opens the main folder's [Project page](project-page.md) in a window over the
chat (its tooltip: "Project page"); in a chat with no folder it opens **Runs without asking in this chat**, that chat's
own list of what runs without asking.

## The canvas

Every agent is a small box of at most three lines: its name and model, its state, and what it did,
counted. The window icon at the right of its name opens its window. An agent on a branch of its own says so
in its box ("works on branch koloni/coder-3f2a91"). An agent at work that an agent opened has
**Stop** (it alone stops, its work kept on its card) and **Message** (its window, at its Tell box) beside it
([Talking while agents work](talk-while-agents-work.md#stop-and-message-on-one-agent)). An agent at work says on its state's line what it does now, how long it has worked, the tokens it wrote
(where its CLI tells them) and its tier or model: "pytest -q · 12s · ↓ 1.2k tokens · Fast". Where the box is
narrow, the tier goes first, then the tokens, then the time; what it does is cut last. Its tools, commands and files are in the Inspector and its window (below). Lines show work
handed to a sub-agent, agents that talked, findings handed on, and an agent waiting for a file another
holds. **Canvas legend** explains every line and sign. A 💬 count sits on its own line, and moves off
another along it where its line has room. Two agents one under the other that talked are joined by a
bracket round their right side, its count in the middle of it - their left sides keep the lines of
whoever opened them. Hover a count (or tab to it) to see whose it is: its line and the two agents stay, the rest fades, and
its name says both ends ("Coder and Reviewer talked: 2 messages").

Click an agent that talked and **What *X* said and was told** opens on the right, under the Teams
button: its messages and findings as a short conversation. Click a line between two agents and the same
box shows what they said to each other, titled "*A* ↔ *B*". Drag it by its title, or move it with the
arrow keys on its grip. This browser keeps one place for it, the same in every chat. A double click on
its title, or Enter on its grip, puts it back.

An answer that writes a plan (see [Plan first](plan-first.md#on-the-canvas)) shows a small **Plan** node
under your message, on a short dashed line down from it. In the answer that does an approved plan's work,
the plan stands over the Orchestrator, on a dashed line down to it.

In an answer with no team, a discussion stands in the column after the agent that opened it, above
its members; several stand in the order they began. The dotted line of each member under it, in a colour
of its own, goes round the right side of that column and comes into the discussion from the
right, with an arrow; an opener that takes part comes in at its left, from the column before. An agent
waiting for a file another agent in its column holds is joined to it the same way. Click a discussion to
light the agents in it.

In an answer with teams, each team has a frame. Under its cards a frame writes one line once it is no
longer at work - done ("done · 1 file · 312 tokens"), stopped, failed or waiting, with why - and
keeps room for it: no card covers it (since 0.2.0 a stopped, failed or waiting frame too).
Discussions between teams stand in a lane of their
own, outside every frame. A member's dotted line
runs from its team's frame to the lane; the legend calls it "A member's line to its discussion:
with no team, from the members under it round the right of their column and in at its side, with an
arrow; between teams, from its frame to the lane".

A step that runs in rounds, such as a review loop or **Evolve**'s tries, folds each earlier round into
one line, such as "Round 2 · 4 reviewed · 2 blocking" or "Round 1 · Coder, Coder 2 · ✓ 2". Click it to
open that round's agents in place. An **Evolve** reads top down, each round with its line - its newest
too, over its cards -: one line from the Orchestrator into the frame (as its recipe's first step); in
each round its candidates side by side, and - where KOLONİ asked the Judge in that round - a line from
each into the Judge under them; one line straight down from each round (its Judge, else the candidate
picked) to the next round's line. A round still at work has no line out of it yet. Where a card is too
narrow for "picked by …", whose word it was is cut short, never the name: "Coder 7 ✓ picked by KOLONİ,
on th…" (a screen reader reads it whole).

In a step of candidates, where KOLONİ asked the **Judge** at the pick, a small **Judge** node stands
under the candidates it read - centred under them where they stand side by side -, a line from each
into it: its model, each one's score and "one reading". The picked candidate's card says whose word it
was ("picked by KOLONİ", or "by KOLONİ, on the Judge's word"). The pick is KOLONİ's, with no card, and
no check: it draws no Checks node of its own - the team's lead is told it. See
[Candidates](candidates.md#in-a-recipes-step).

The controls: **Collapse all** / **Expand all**, **Follow running**, and the **Recent** button, which lists
the last five answers (and older ones that wait for you) to pick which answer is drawn.

Click an agent to open the **Inspector**, a short report card. From the top:

- if it failed, why, in red, with the one thing to do about it;
- a tag where its CLI works its own way: "reads only" (started without leave to write or run) or "works
  with its own tools";
- anything it waits for you on (a command to run, its changes, a question). It is the same card as in the
  chat, and answering in one place answers it everywhere;
- who asked it what, on one line;
- its **Report**, or while it works "No report yet" and what it is on now. A long report is cut at six
  lines, with **Show all**. A sub-agent whose role writes (a Coder, a Debugger) that finished with no file
  changed on KOLONİ's record has **No file changed** over its report, and on its row in the chat; the
  Orchestrator gets the same fact, "KOLONİ: this agent changed no file", before the report's own words,
  so a report that claims a change it never made is not passed on to you. A role that only reads (a
  Reviewer, a Tester) is never marked so;
- **Changes**: the files it changed, each with **View diff**, which opens the file in the Workspace;
- what it did, counted, and its tokens. A number its provider did not report is "–".

Its model, how full its context is, and **Compact now** are in its window's **Details**.

**Open window** opens the agent's whole story; so do the window icon on its box, a double click on its box
and, in the chat, the Orchestrator's name over its answer. No agent's window opens by itself. Read from the top:

- its report;
- **What it did**, told in a few plain steps. Reads in a row are one step ("Looked around — read 6 files,
  searched 1 time"), and so are edits ("Changed a.py +17 −1") and commands ("Ran the tests — passed").
  Each step shows what the agent said before it. Unfold a step to see its files or its
  commands, with **Stop** on one that runs: a server with all it started; since 0.1.11 any command that runs to
  its end too - it ends alone, its agent is told you stopped it and goes on (**Stop** on the answer ends
  that answer); a CLI's own command, which ends that CLI's current answer. While something waits for you, it is the last step, with its
  card;
- its **Changes**, **Earlier work** and **Sub-agents**;
- **Details**, folded: its model and who chose it, its times, how full its context is, **Compact now** and
  its working state, its tools, **Copy raw**, and **Every step as recorded** (the raw list of every call).

While the agent works, its window's head has **Stop** and **Message** (for an agent the Orchestrator or
one of its agents opened), and a Tell box at its foot sends your word into its work. An agy agent's box
says it can't hear messages while it works, and sends your word to the Orchestrator. An Orchestrator
that shows its plan has it under **Plan (its own words)**. See [Talking while agents
work](talk-while-agents-work.md#stop-and-message-on-one-agent).

![The Reviewer's agent window: who asked it what, its report and numbers, what it did in plain steps](../images/agent-window.png)

*An agent's window, opened from the Inspector with **Open window**.*

## Preview

An agent can start a dev server that keeps running, on this machine only, and show its page. At most
three run in a chat. They are listed under **Previews** in the Workspace; a preview has **Reload**,
**Open in browser** and **Stop**.

While one runs, an agent that may run commands can read what it printed since ("the server gives a
500: read its log"), in a later answer of the same topic too, and the last output of one that has ended.
It can stop only a server it started itself, and waits until it has ended (to start it again, say); one
another agent or an earlier answer started is yours to stop here. Neither works for a CLI run
**Native**, which runs its commands with its own tools.
What it reads is hidden as any command's output is (secrets), and text in it that tries to give orders
shows the **Text tried to give orders** card: a server's log holds what any request to it carried.
What a server whose line names a secret file prints (`node --env-file=.env server.js`, asked about on
its card at every level) is not read again later, as with any output read on your word for that once.

See [Branches and Take in](workspace.md).

# Chat and canvas

The chat is where you talk to the Orchestrator. The canvas behind it draws each request from what was recorded: the
agents, their tools, commands and the files they changed. Nothing on it is simulated.

![The main screen: the chat at the left, and on the canvas one request drawn from top to bottom: You, the Orchestrator and the Reviewer it opened](../images/main-screen.png)

*One request on the canvas, with the chat beside it.*

[![The work on a message: your message, an optional plan to approve first, the Orchestrator's answer and the agents it opens, each on a git branch of its own, the answer ending while they work on, a report that wakes a new answer, the finished work waiting on its branch's card, take_in or your click on Put it in bringing it into your folder, and the Orchestrator running the project's tests](../diagrams/turn.svg)](../diagrams/turn.svg)

*From your message to the work in your folder. Each agent works on a branch of its own, and its finished work waits on a card until the Orchestrator takes it in or you press **Put it in** ([Talking while agents work](talk-while-agents-work.md#agents-in-the-background)).*

## The chat

The chat is a column at the left. Drag its right edge to make it wider, or focus the edge and use the arrow keys. **Hide
chat** (or Esc) folds it to one line that says how many messages are unread and how many things wait for you.

It has two tabs:

- **Chat**: your conversation with the Orchestrator.
- **Talk**: what the agents say to each other, and the notes they leave for every agent at work, such as "Coder →
  everyone · note", in the order of time. A task shows the job in a few words and a long report its first sentences;
  where its end tells of open work or a problem, a line under them says so. **Show all** opens the whole in the same
  place, as it was written. What KOLONİ wrote for the agent that reads it stands
  there too, apart, under **KOLONİ added for the Orchestrator**; what it says before a report, such as that the agent
  changed no file, is never folded. Any other long message shows its first 12 lines.

To tell the agents at work something, write it in the chat: it goes into the answer
([Talking while agents work](talk-while-agents-work.md)).

### Writing a message

- **Send** (Enter) starts an answer. While one runs, it is **Send now**: your message goes into that answer. **After this
  answer** queues it instead ([Talking while agents work](talk-while-agents-work.md)).
- **The line on top of the box** says what the chat does now. While an answer runs it has **Stop**.
- **The model's name** in that line opens the model window. The model you choose runs the Orchestrator of this chat only.
  The agents run on their roles' models, and the window lists which
  ([Which model a chat uses](../models/providers.md#which-model-a-chat-uses)).
- **The row under your words**: **Attach** ([Attachments](attachments.md)), the [permission level](permissions.md),
  **Auto-read**, **Talk** and **Dictate** ([Voice](voice.md)), and **Send**.
- **Under the box**: **New topic**, **New chat**, and how many things wait elsewhere in this project, which
  opens [Work](ready.md).
- **New topic** starts a new topic with your next message. The Orchestrator is then sent that topic's messages only, and
  the earlier topics by name ([Topics](../memory.md#topics)).
- **New chat** opens a new chat in this chat's folder. What you have half written stays in this chat's box, and an answer
  at work goes on.
- **Type `/`** for commands: `/new`, `/stop`, `/model`, `/mode`, `/plan`, `/spec`, [`/grill` and `/explain`](plan-first.md#grill-and-explain),
  [`/onboarding`](project-page.md#onboarding), `/best`, a role's name to hand it a task, and [your own commands](../settings.md#how-agents-work-more).
- **Pasted code** becomes a code block. **Paste as plain text** undoes that.
- **Select text** in an answer, a file or a diff and press **Ask about this**: it is quoted in the box, with its file, lines and commit
  where it has them. Write your question under it and send.

**How it talks with you.** The Orchestrator is told to speak in plain sentences, first what it means for you, to ask one thing at a
time with what it recommends, and to leave out file names, code and technical words you did not use yourself. When a job is
done it says what you have now and how to try it, then what still fails or was not checked: ask it for the rest. Want it otherwise? Say
so, or write it under **Your preferences** on the Memory page: your words go first.

A chat's own settings stand where they are used ([a chat's own settings](../settings.md#this-chat)).

??? note "More about the message box"
    - It grows with what you write, up to about two fifths of the window. Then it scrolls.
    - A message that was queued when KOLONİ restarted stays as "Not sent: KOLONİ restarted", with **Send**.
    - On GitHub Copilot's `auto` or `fusion` the line names the model Copilot picked last ("fusion → gpt-6-luna"), with
      its reason in the tooltip.
    - "Orchestrator is ready" means its model is there. Else the line says what is missing, such as "Claude Code is not
      signed in"; press it for the [first steps](../getting-started/quick-start.md#2-add-a-model).
    - While an answer runs, the line shows for how long, the tokens written and the tier or model. What is not known is
      left out: a CLI that does not tell its tokens shows none.
    - In a narrow chat some words are left out or become icons. The permission level always shows its name.

### Stopping { #stopping }

- **Stop** on the answer ends that answer. Agents it opened in the background work on.
- **Stop** on a command's row ends that command alone. Its agent is told and goes on. For a CLI's own command it ends the
  CLI's answer.
- **Stop**, in the top bar on every page while anything runs in any chat, asks first. It stops every answer and agent in
  every chat, and nothing starts by itself until you press **Resume**, which then stands in its place. Your own messages
  still run. When nothing runs, **Stop everything** is in the panel of [the state](#the-top-bar) beside it.

An agent on a branch keeps its work there, on its card ([when an agent stops](workspace.md#when-an-agent-stops)).

![The chat while the Orchestrator's command python -u checkout_test.py runs at Full auto: its row says working, with Stop at its right, and its output open under it, the orders paid so far; the message box below with the command's name, Local and the answer's own stop](../images/command-stop.png)

*A command that runs, with its own Stop.*

### The top bar { #the-top-bar }

A thin bar over every page. From the left:

- **What is left of your plans**, a small jar for each CLI that told it ([Plan meters](../money/usage.md#plan-meters)).
- **The state, in words**: "Coder at work", "Orchestrator waits for you", "Done", "Held", or "Reconnecting…" while KOLONİ
  does not answer. What goes on in the open chat comes first. Else it says what waits or works in another chat, and in
  which: it says "Done" only when nothing runs or waits anywhere. Click it for a panel: **Go to it**, where something waits; where
  several chats wait, work or are queued, how many, and **See them in Chats**, which opens Chats with every project's; under the
  open chat's own state, how many other chats wait for you, with the same button; the
  answer's tokens, how many of them were only the chat read again from the cache, and [how full each agent is](#the-context-button). On another page it begins with the open chat's name.
  "Reading…" means KOLONİ has not yet read what the other chats do. If it stops hearing of them, the panel says that it
  shows what was read last. "Keeping this computer awake" there means that the computer does not fall asleep by itself while the
  work goes on ([the switch](../settings.md#how-agents-work)).
- **Stop**, while anything runs; **Resume**, while everything is held.
- **[The bell](#the-bell)**, from the first note on, and **Help**.

In a narrow window the tokens go first, then the plans' names, then every plan but the one with the least left. The state is
said at every width, and **Stop** or **Resume** keeps its place: at the narrowest Stop is an icon, Resume its word.

### The bell { #the-bell }

The bell in the top bar collects what happens out of sight: something begins to wait in another chat, an answer ends, a
queued message starts, the monthly budget reaches 80%, or a CLI's plan nears its limit. Each note has **Open**. The bell
shows from the first note on, holds the last 50, and is gone again after a reload. Nothing is said of the chat you have
on screen.

Two things are told there, and on [Chats](chats.md#now), though no card waits:

- **A question in a message.** The Orchestrator may ask you something in its message and go on with the rest. The bell says
  "Orchestrator asks you", with the first words. **Open** brings you to that message. Once you have written in that chat
  the note is gone; unanswered, it goes after a week.
- **Work that a plan's limit cut short.** The bell says when [it goes on by itself](talk-while-agents-work.md#when-the-plan-is-back),
  or "Waits for you to go on" where nothing starts by itself. Only the second counts among the chats that wait for you, and
  for a week at most.

Desktop notices are switched on in Settings › When you're asked.

### What the chat shows

- **An answer** has a small head (who answered, with which model, when), its steps and its words. Click the name in the
  head for the Orchestrator's window.
- **How it understood you.** Where your request leaves open what should come out ("clean this up"), the Orchestrator
  is told to begin with a sentence or two on how it took it, and it goes on without waiting for a yes. If it took it
  wrong, put it right with [Send now](talk-while-agents-work.md#send-now-and-after-this-turn) while it works.
- **The answers of one request read as one talk.** Where an agent's report started the next answer, a thin line at the
  left joins the two, with a dot and "Researcher reported · 06:07 PM" in place of the head. If that agent failed, the
  line says "Researcher failed" and the dot is red. The model is named there only where it changed. **Open window** on
  that answer's box on the canvas opens its window. An answer to a message of yours always has its head.
- **Steps**: tool calls in a row are one line, such as "Read 4 files, listed 4 folders". A [skill](../tools/skills.md) is named: "Used the
  skill letters", in an agent's window too. A command opens by itself while
  its output comes, or when it failed. Twenty files or more made at one go are one line too, such as "made 130
  files in check.tmp/prof", which opens to their names. So are those deleted. What an agent says between its steps
  stands where it said it, also with Claude Code or Codex, run Native or as a session.
- **The steps of a job**, for a job of three steps or more ([below](#the-steps-of-a-job)).
- **When the answer is over**, its steps fold into one line: "Completed 5 steps in 32s", with the skills it used. It counts what failed, and gives
  the first reason under it. What waits for you stays outside, in sight. So does the whole answer, also where the
  Orchestrator kept a sentence for later as it wrote it.
- **Before and after.** An answer can show [screenshots](../tools/built-in.md#browser) of the page side by side.
  A new page needs only the finished picture. Press a picture to open it in a wide tab. If code changed in several
  files with nothing to see on screen, the Orchestrator is asked to explain each file in one sentence. Press a file
  path to open it.

  ![An answer about a changed page: what is different, what was looked at, and two small pictures side by side, Before and After](../images/answer-before-after.png)

- **At the foot**, one line sums up what was done, such as "2 agents · 3 files changed". **details ▸** opens a small
  table: time, agents, files, tokens and cost. A file an agent made and deleted again in the same answer, such as a
  trial page, is not counted. **Copy** and **Read aloud** stand at its left.
- **Ask another model** appears under the last finished answer in the topic your next message goes to.
  It adds a request after your words, even while you dictate. It asks the Orchestrator to have a model from
  another company check the files and facts for mistakes and omissions. You can edit the request before you send it.
- **Under the last answer of a request**, where agents' reports started more answers, the line begins "your request:
  3 answers in 12m 04s". Its **details** have a second column for the whole ([usage](../money/usage.md#a-whole-request)).
- **[Cards only you can answer](ready.md#cards-above-the-message-box)** stay above the message box until you decide.
  A question with a countdown stays in the conversation. Pick an option with keys 1–9 or type your answer and press **Submit**.
  Words you send with **Send now**
  [answer it too](talk-while-agents-work.md#a-question-waits-for-you).
- **A finished agent's work** waits on its card: "Put README.md into your folder?" **Look at it** shows its files,
  each with its diff; **Put it in** brings them into your folder; **Throw it away** deletes them
  ([A finished branch waits on its card](workspace.md#a-finished-branch-waits-on-its-card)).
- **Work that came in** is said at the end of the answer that brought it, by the Orchestrator or by you: "README.md went
  into your folder. Coder wrote it: 1 new file, 7 lines.", with **Open** and **Undo**
  ([what Undo does](workspace.md#once-it-is-in)).
- **While agents work**, one line over the chat says so: "3 agents at work · 1 waits for you · ≈ 0.40 USD"
  ([The line over the chat](talk-while-agents-work.md#the-line-over-the-chat)).
- **A link to a file of the project** opens it in a tab of the [Workspace](workspace.md#a-file), at its line where the link names one. A path outside the project
  is plain text. A web address opens in a new tab.
- **A message's ⋯ menu** has **Copy** and **Show its work on the canvas**.
- **A long chat** opens on its newest 40 answers, and on older ones that still wait for you. **Show 40 earlier answers**
  reads the ones before.

??? note "While a To-do story is worked on"
    One line over the messages names the story and the task's place: **Story · Login · 2 / 3**. **📓 notes** opens the
    story's [notebook](../automation/todo.md#the-storys-notebook). Nothing of To-do starts in a chat by itself: tell the
    Orchestrator which tasks to work on ([To-do](../automation/todo.md#working-through-to-do)).

#### The steps of a job { #the-steps-of-a-job }

For a job of three steps or more, the Orchestrator is told to show its steps first, whichever model or CLI runs it. While
the work goes on they are one line right above the message box, in view however far you scroll: "2 of 4 done", the step at
work, and who is at work and since when. Click the line for the whole list. Click again, or press Escape, to close it.

- **The words and the marks are the Orchestrator's own**, not a measurement. A model may skip the list, or mark a step late.
- **After you approve a plan** its steps are the list. KOLONİ writes them there itself, before the Orchestrator
  begins; from then on the Orchestrator marks them. A plan that is not one list of 2 to 30 steps is listed by the Orchestrator,
  as any job is. Steps it lists before you approve the plan are on its card and on the canvas, not here.
- **Left out** stands under a step that is not done any more, struck through, with the reason: "Left out: the file says it
  already". Where the Orchestrator gives no reason it reads "Left out: no reason given". The count goes
  without them: "4 of 4 steps done". A step of your approved plan that it only forgot to list stays as it was.
- **Added on the way** stands under a step your approved plan did not have, with the reason if one was given. In a list of the
  Orchestrator's own it stands under a step that came after work on the list had begun. Where another step went from the list or got
  other words in the same go, or where the steps have no numbers, it does not: the new one may be an old step in other words.
- When a check finds **a fault in a finished step**, the Orchestrator is told to put that step back to work and say why.
- **Who is at work** comes from KOLONİ's record. No name stands beside a step in the list. While nobody is at work, as when a
  question waits for you, the ring stands still.
- **One list a request.** An answer that an agent's report started is given the list and told to bring it up to date. So is the
  answer to what you write [while its agents work](talk-while-agents-work.md#into-the-work). A new list
  takes the older one's place; a list of one step is not shown.
- **In the answer** stands one quiet line you can open: "Steps · 2 of 4 done". It stays when the work is over: "4 of 4 steps
  done". A step the Orchestrator left open reads "not ticked", and the line "4 of 5 steps ticked": it may have
  been done all the same. KOLONİ never ticks one itself. "Stopped" stands before it if the answer failed or you stopped it.
- **On the canvas** the same steps are [a map](#the-map-of-the-steps).
- **Two requests at work**: the line above the message box is the newest one's.

#### What an agent found, and what became of it { #what-an-agent-found }

Under the row of an agent that looked at the work (a Tester, a Reviewer, a Security reviewer) stands a short list of what it
found, a line each. When it looks again, that look has a list of its own under the first. A look with more than five has the
rest behind a button such as **Show 3 more**. Once the answer is over, one line stands there in place of the lists, such as
"Tester: all 8 mended · looked 3 times" or "Tester: 3 findings: 1 mended, 2 left on purpose". Press it to open them. The agent's report, in the Inspector and in its window, says the same.

Once the answer is over, **What was found** lists all of it in one place, a line for each finding and one for what became of it. Press
one to read all of it. First comes what is still open, then what was left on purpose and why, then one line such as "6 mended" that opens. It stands under the answer. If the
[map of the steps](#the-map-of-the-steps) says when the job is done, the list is at the foot of that box instead. There more than four that are open, or left, are one line too,
such as "15 left, with the reason". Press it to read them. If nothing was found, there is no list.

Over the list, beside each finding and on the canvas stands one mark, with the same meaning everywhere:

| Mark | It means | Beside it, for example |
|---|---|---|
| Red, with an exclamation mark | It must change, and nobody is on it or has said a word about it | "3 findings", "3 findings: 1 mended, 2 open" |
| Amber, turning | It is being mended now | "3 findings", then "3 findings: 1 mended, 2 being mended" |
| Green tick | All of it is mended. Or the agent looked and found nothing | "3 findings, all mended", "No findings" |
| Grey, with a minus | Nothing is open, and some of it was left on purpose | "3 findings: 1 mended, 2 left on purpose" |
| Grey ring | Only suggestions are open, which are no fault, or the agent looked again since | "2 suggestions" |

Where there is little room it says "2 left". Point at the count for why they were left.

It changes while the work goes on. KOLONİ turns it amber by itself when the findings went to an agent, when the Orchestrator changed a
file after the report, or while the agent looks again. The green tick needs the Orchestrator's word. It is told to give it as soon as one is
mended; where it keeps them for the end, the mark stays amber until then.

| It says | It means |
|---|---|
| **suggestion** | A fault the work can live with. It opens no new look. This is the finder's word: the Orchestrator judges for itself what is mended |
| "mended by Orchestrator", "mended by Coder" | The Orchestrator says that this one is done, and by whom |
| "left on purpose: …" | The Orchestrator left it as it is, and why: also where it found that it is not so |
| "see its next look" | Nothing was said about it, and the agent looked again since: what is still open, it wrote down again there |
| "being mended" | Somebody is on it now |
| "open" | The answer is over, and the Orchestrator did not say what became of it |

This is the Orchestrator's own word. KOLONİ shows it as it was said, checks none of it and makes no guess. The Orchestrator is told
[to judge each finding itself, what to have mended, and when to look again](../agents/roles.md#the-roles). With each new look it is asked about the earlier findings too, where it has not said what became of them.
An agent sent to look again in a later answer is given what it found before, by number.

#### What an agent did, from KOLONİ's record { #what-an-agent-did }

Under a sub-agent's report KOLONİ counts what the agent did from its own record, not from the agent's words: "read 4 files
· wrote 3 · ran 1 command · ✓ tests passed". Under it stand the files it wrote and the last test command.

| It says | It means |
|---|---|
| **✓ tests passed** | KOLONİ could read the run as the whole test suite |
| **picked tests passed** | The run picked tests, by name, by file or with `-k` |
| **a test command passed** | KOLONİ could not read which tests ran (`coverage run -m pytest`) |
| **✗ tests failed** | A run failed. This is always said, also when a later command that KOLONİ cannot read passed |
| "tests: no verdict, it timed out" | The time limit ended the run before any test had failed |
| "wrote 2, none kept" | Its work was let go afterwards |

A file that only changed in the project itself while a CLI agent worked is not counted, since it may be your own save. A
sentence under the report names it.

### Taking work back

There is no Undo for a whole answer. Taking work back is git's:

- **Work an agent did** is one commit once it is in. Press **Undo** on [its line](workspace.md#once-it-is-in), or say "take
  that back": the Orchestrator reverts that commit with its [git tool](source-control.md#the-orchestrators-git-tool). With the judge on, the judge looks at the revert first.
  Once the answer is over, the line says that the work was taken out, as after **Undo**,
  and its step on the map says **Undone since**. Work you threw away on its card says **Thrown away by you** there.
- **What is in no commit**: what the Orchestrator wrote itself and did not commit, work taken in but not committed, or work in
  a folder with no git. Open the file in
  the [Workspace](workspace.md#a-file): **Put it back as it was**, under **More** (without git, over its lines), does so unless it was
  edited since.
- **Your own last commit**, not pushed yet: **Undo this commit**, under **Take back** in [Source control](source-control.md#take-back), keeps its
  changes, ticked.
- **Several answers back**: ask for each commit to be reverted, newest first, or use git yourself.

The Orchestrator's revert is refused if it could touch your own work: something is staged, a merge or a rebase is under
way, or you have changes or untracked files where it would write. If it does not revert cleanly, nothing is left half
done. The chat stays as it is. What commands did, and notes put in memory, are not taken back.

### How full each agent is { #the-context-button }

**context 62%** in the top bar is how full the Orchestrator's context is, of its model's window. Click it: the panel says it
for each agent. For an Orchestrator on an API model it has **Compact now**, which summarises the older part. A CLI compacts itself, or KOLONİ does it
([which](../models/setup-cli.md#going-on-from-the-last-turn)). It is not there while nothing was measured.

## Tabs above the canvas

Each open project is a tab. One you are not in says **waits** while a chat of it waits for you. **Full access** on the open
tab is the level of the chat you are in. Where only other chats of a project run at it, its tab says how many: **1 chat at
Full access**. The open one also has its chat's name: click the name for the project's latest chats and **New chat**.

- **+** opens another project: one you used before, **Choose a folder on this computer**, or **Chat without a folder**.
  Those already open are not listed.
- Tabs with no room are under **+3**, which says how many of them wait.
- **×** closes a tab: point at one that is not open, or use the list under **+3**. For the open one, **Close this tab** is in
  the project's panel (below). Delete closes the tab you are on with the keyboard. Its chats and their work go on.
- **Close the others**, at the top of the list under **+3**, closes every tab but the one in front, those in the bar too. It
  asks nothing: **+** opens a project again, and its chats and their work go on.
- With the last tab closed only the empty Canvas is left. **Open a project** there does what **+** does, and **Chats** lists
  your chats. It stays so when you reload the page or come back, until you open one.
- **+2** on the open tab counts the other folders its chat may use; the project's panel lists them.

Under the tabs the canvas has a row of its own. It begins with the tabs **Canvas**, **Workspace** and one for each file you
opened ([The Workspace](workspace.md#the-workspace)). Then come **Recent**, the chat's latest messages, and at its right end **Changes**,
which opens [Source control](source-control.md) in a small window. The branch's name stands beside it where there is room.

## The project's panel { #the-folder-button }

Click the open project's name on its tab. The panel shows its folder, where agents work and commands run, with
**New chat**, **Project page** and the **Branch** ([branches](source-control.md#branches)), with how many worktrees there are.

**Change main folder** gives this chat another folder, or none. A chat with messages keeps its folder, so a new chat opens in
the one you pick. Where KOLONİ refuses the change, it says why and offers a new chat there. A chat with no folder is given
one here.

**Other folders this chat may use** lists folders beside the project, each **read** or **read and write** (click to switch):

- **Add a folder** adds one, read only at first. Agents are told to change nothing there, and
  [the judge looks](permissions.md#a-file-step-outside-the-ordinary) if one tries.
- **A folder you name in a message** is opened to read too, marked **named in a message**. Its agents may change something
  there only where you ask for it.
- **Keep for this project** and **Also in new chats** keep the list. A folder that was only named counts as
  read only once you keep it.

**Work in one part only**, for a project whose [map](project-page.md) has parts, has this chat's agents start and run their commands in one of them.

**Project page** opens the project's [own settings](project-page.md). In a chat with no folder, **Runs without asking in this
chat** stands in its place.

### A folder by asking { #a-folder-by-asking }

A chat with no folder talks and looks things up, but changes no files and runs no commands. Ask there for something that
needs files, such as "make a folder on my desktop and build a price list in it", and the Orchestrator opens a folder itself. If
you did not say where, it asks you once.

- **A new folder, or an empty one**, is opened at once. KOLONİ makes only the last folder of the path: the one it goes in
  must be there. "My desktop" is found where it really is, also where OneDrive moved it or Linux names it otherwise.
- **A folder that holds anything** waits for your **Open it** on a card with its full path, at every permission level. Any
  other answer leaves it closed. So does a new or empty one inside a project you opened or a git repository, or where
  programs read or run files by themselves (a folder that starts with a dot, `AppData`, `Library`, PowerShell's). The card says
  why it asks.
- Then the chat moves into the folder and your message goes on there in a new answer, with nothing more to type. The chat
  says "KOLONİ made … and moved this chat there". A folder that is no git repository becomes one, as when you add it yourself.
- Your home folder, a whole drive, a network folder and KOLONİ's own folders are never opened. If something fails, the chat
  stays where it was and a folder KOLONİ just made is removed again. Over your [budget](../money/usage.md) none is opened either.
- **Stop** in that first answer keeps the folder, and nothing goes on in it until you write.

A chat that is in a project stays in it.

## The canvas

Every agent is a small box: its name and model, its state, and its job's short name, where it was given one, with
what it did, counted. While it works, the box says what it does now, for how long, and its tokens where they are known.

**One request is one picture**: your message, the answer to it, the agents it opened, and each answer that an agent's
report started, under that agent - or under all of those that started it. The work goes down: your message on top, the
agents of one answer side by side, as many as can still be read on the canvas, at most five. The rest go in rows under
them, their lines at their sides, down the gap between them: a dashed one from whoever opened them, moving while that
agent works, and a solid one from each whose report started the next answer. Where the answer is over and its agents
still work, the Orchestrator's box says "Answered · 2 agents at work", and the top bar "2 agents at work". An answer that a report
starts does not move the canvas away from what you look at.

- **Click an agent** for the **Inspector**, a short report card: why it failed, what waits for you, who asked it what, its
  **Report**, and its **Changes** with **View diff**.
- **Double-click it**, or press **Open window**, for its whole story.
- **Stop** and **Message** stand beside an agent at work that an agent opened
  ([more](talk-while-agents-work.md#stop-and-message-on-one-agent)).
- **Lines** show work handed on, agents that talked, and an agent that waits for a file another holds. **Canvas legend**
  explains each one. Click a line, or its 💬 count, to read what the two said to each other.
- **What one agent found goes back to the one that mends it**: an amber line with [the same mark](#what-an-agent-found) and how many findings, also where the
  Orchestrator sends an agent that worked before back to work. One line for each two agents, however many rounds; only what must change
  counts, not suggestions. It moves while they are being mended, then stands still, and is gone once that agent has
  looked again, or a new one of its role opened for the same step. On the map of the steps it also goes to the Orchestrator, once
  that changes files after the report and has given what was found to nobody else. It stays amber until the
  Orchestrator has said what became of them or the request is over, also where the step they were found in is ticked already. While the agent that found it looks again, its box
  says so, such as "Looks again at 3 findings". On that map the line stays once it has done its work, thin and grey, and says in a few
  words how all that went that way stands: "39 mended, 15 left". Point at the words, or reach them with Tab, for what each round found:
  "2 findings, then 1". The box of the agent that looked says the same of all its looks, then how often it looked: "39 mended, 15 left · looked 6 times", with
  each look under the pointer. This is what the Orchestrator says [became of them](#what-an-agent-found), suggestions too. Where it said nothing, both
  count what the newest look found: "1 finding", or "1 open" once all is over. What an earlier look found and nothing was said of is not called mended: it stands only among
  the looks.
- **The arrow button** beside **Fit View** draws the work to the right, or down again. This browser keeps your choice. A box you
  dragged stays as far from the Orchestrator's box as you put it, either way.
- **Drag a box** to put it elsewhere. An agent takes its cards along, a message its files. It stays there, as far from the
  Orchestrator's box as you put it, also after a reload; **Undo** at the top right puts it back. A box that would come to stand on it moves aside,
  and so does a group, with what is in it, or a note.
- **A long request** opens at its newest end, at a size you can read. **Fit View** shows all of it. Once you moved or
  zoomed the view, it stays where you put it.
- **Collapse all** / **Expand all** and **Follow running** change the view. **Recent** picks which
  request is drawn, and says how each one stands.
- **Timeline** shows the same request in time: each agent's start, length and waits, also of agents that work on after the
  answer. Its tokens and cost read as in **details**, once nothing of the request is at work.

### What an agent does now { #what-an-agent-does-now }

While an agent works, its box says in plain words what it does: "Reads volunteers.csv", "Runs the tests", "Looks at the page",
"Searches the web: night ferry", "Thinks", "Waits for Coder 2". Under it, smaller, stand the last things it finished:
"before: read notes.md, ran 2 commands". Both come from KOLONİ's record; an agent that has finished nothing says so.
Outside a plan, the name you see there for its job stays, and what it did before is under the pointer.
Between two steps, when its CLI says nothing, the box shows only what it did last. A command "Is about to run" while it is checked or
waits for a place, and "Runs" once it does. What a command leaves in the project's `.koloni/`, such as a browser's profile, is not
counted as files the agent wrote.

A long file takes a model a minute or more to write, and nothing of it is on your disk until it is done. The box says it
meanwhile, where the agent's CLI tells it:

| The agent runs on | While it writes |
|---|---|
| **Claude Code**, Session or Native | The file and its lines so far: "Writes hours.html, 120 lines". The same for a page it writes with a command (`cat > hours.html`). Of any other command its own short description, where it gives one, and its lines |
| **Codex**, Native | The file, once Codex names it; no count |
| **Codex**, Session | Whether it thinks or writes its answer |
| **Copilot**, **agy**, a model of your own or over an API | Only what it does once the call is there |

This is shown and not kept: only the file's name and the count reach the page, never what is written.
"Waiting for the model…" stands until the first word of it comes.

### The steps as a map { #the-map-of-the-steps }

When you approve a plan, or the Orchestrator lists and numbers three steps or more, the canvas draws the steps in place of the agents.
A plan that waits for your yes is drawn too, with dashed boxes ([Plan first](plan-first.md#on-the-canvas)).
Your message is on top; the Orchestrator, beside it or on a narrow canvas under it, says how far it is ("1 of 6 done, 3 at work"), and each step is one box.

![An approved plan on the canvas: the first step is done, three agents work side by side on the three that waited for it, two steps wait, and under them stands when all of it is done](../images/canvas-steps.png)

- **What waits for what** gives each step its place. Steps that wait for nothing stand side by side, three
  to a row on the narrowest canvas (move the view to see them all) and up to five where there is room; one that waits stands under
  those it waits for. The line is solid once the work waited for is done, and dashed until then. A step the Orchestrator said
  no wait of stands under those before it in the list, or beside one whose agent worked at the same time.
- **A step's agents hang under it**, each in a small box of its own: its name, its model where it is known, its time, and what it does now or what came of it.
  At work it has one line more, [what it did before that](#what-an-agent-does-now).
  An agent that one of them opened hangs under that one, a little further in.
  Four at most: those at work, those that mend what another found, and the newest. Press one to open its window; press the step for its panel.
- **"At work" comes from KOLONİ's record.** A step has an agent only where the Orchestrator opened one for it, or opened
  one while that was the only step under way, or the only one left for its role. An agent of no step stands
  beside the Orchestrator, and those it opened under it.
- **When a step's agents are back** and the Orchestrator has not ticked it, the step says where the work is: "Its work is in the
  project", "Back, waits to be taken in", "What it found is being mended", or "The Orchestrator reads it". Once the answer is over
  without a tick, it reads "Not said to be done": it may have been done all the same.
  Of an agent that was stopped or failed it never says that the work is in the project: what went in may be from before it was sent on.
- **An agent sent on with another step** leaves a line in the one it was on: its name, what it found there, and how that stands now;
  or, where it said nothing there, "went on with step 3".
- **Several ways of one job** ([Best way](best-way.md)) stand side by side in a dashed frame, "Best way · round 1", each in a box of its
  own, also where there is no plan. The frame says what was measured of your project before them, such as "Search time: 1.8 s". A way's
  box says what way it is, what was measured of it and how many of the things looked for hold ("3/4"), as the Orchestrator judged when it
  chose. What was mended in the one taken since then is not counted.
  Its files and lines are those of the finished work: one it wrote and deleted on the way is not counted.
  The way that was taken has a green edge and says why. A later round has a frame of its own below.
- **A step done in an earlier message**, after you wrote "go on" say, names who did it: "Done before, by Coder".
- **What a step's agents noted, remembered and made** is in the step's panel, not on the map. Click a file there to open it.
- **A step sent back** says so: "Second round: mends 2 findings". A line goes from the agent that found them to the one
  that mends them, or from step to step where there are several. It runs round the outside, on the side with fewer boxes in its way:
  from the left one of two steps on the left, from the right one on the right. Drag one of the two steps, and it takes its side again.
  Where two such lines leave one step, the words of each stand at the end it goes to. An agent that mended what it found itself has no line.
  A step that was tried several ways says "Taken up again" instead, since the rounds under it are those of its ways.
- **Sent back inside one step**, by an agent of the same step, the line runs beside their boxes, with the number at the one that
  found them.
- **Left out** reads as in [the list](#the-steps-of-a-job). While an agent still works on a step left out, or
  asks you something, the box says that too.
- **Added on the way** stands in a step's box only while the step waits. After that the step's panel says so. The reason is in
  [the list](#the-steps-of-a-job).
- **A tick is the Orchestrator's word.** Where the step's agent failed or was stopped, the box says so beside the tick.
- **It is done when** appears under the last step where the Orchestrator said what would show the job was done.
  A point gets a tick only when it says what showed it. Once the answer is over, [what was found](#what-an-agent-found) stands under the points.

A step's name or line that is cut stands whole under the pointer. In a narrow window the canvas has a tab of its own, beside **Chat**.

Click a box, or the step in **Steps** in the chat. The Canvas comes forward and the step opens beside the map, or below it
when space is short. Press the box again or press **Escape** to close the panel and return to the box.

- Answer a waiting question here just as you would in the chat. See who worked on the step, which model each agent used
  and why, how long it took, what it and the Orchestrator said to each other, what a reviewer sent back and when. Click a file to see its changes in the **Workspace**.
- For several ways, compare the files, the times and what was measured, earlier rounds too. The panel marks the work
  taken in and shows why the Orchestrator chose it, or its words in the chat then, where they are on record.
- While an agent works, **Open** its inspector, **Tell it something** or **Stop** just that agent. When it finishes,
  open its **report**.
- **Change it** and **Leave it out** are for a step that waits, **Do it again** for one that is done, and **Do it after all**
  for one left out. Each adds a request after anything already in the message box. Edit it and send it when ready.
  The list stays as it was until the Orchestrator changes it.

The map holds no agent back. The arrow button, dragging and the **Timeline** work as for any request. A shorter list, one whose steps have no
numbers (a CLI's own plan, a chat from before 0.2.4), and a request with none are drawn as agents.

**No file changed** on an agent's report means that its role writes, but KOLONİ's record has no file from it. The
Orchestrator is told the same, so that a claimed change is not passed on to you.

??? note "More on the canvas"
    - A plan stands beside your message ([Plan first](plan-first.md#on-the-canvas)).
    - Files you attached stand beside your message, one under the other - or under it, where the work goes down and the canvas is
      narrow. Five or more are one box, "5 files".
    - A message you sent into an answer that a report started stands right above that answer, its files under it - where
      the work is drawn to the right, one step before it.
    - What an agent noted, shared or remembered stands on a card right beside its box, joined by a short line. Where the
      work is drawn to the right, it is at the end of its row, or under the box if another box follows in that row. On a narrow canvas it stands under the box, so that more agents
      fit side by side, and shows what was noted when you point at it. No line of the work runs behind it.
    - A discussion stands with the agents its opener opened, before them. Click it to light its agents.
    - The box with what two agents said can be dragged by its title. A double click on the title puts it back.
    - "reads only" marks a CLI agent started without leave to write or run; "works with its own tools" marks one run Native.
    - A chat from before 0.2.1 shows its teams and recipes as plain agents
      ([upgrade notes](../reference/upgrade-notes.md#021)).

### Drawings and notes of your own { #drawings }

"Put the three offers side by side and draw the way of the order": where something is clearer drawn than told, the
Orchestrator may put it on the Canvas. A short answer stays in the chat. You can put things there too. Every
Orchestrator can do it, in Session and Native, also in a chat with no folder and while you plan.

There are four things: a **text** (Markdown as in the chat, so tables, lists and mermaid diagrams too), a
[**chart** of a file](#charts), which only the Orchestrator makes, a **group** with a title around several, and an **arrow** between two. They stand right of the work, in an area of their own (under it, where groups take in all the work), and stay for the
whole chat, whichever request is drawn.

![The Canvas with Drawings pressed: at the left the way of an order as a flow chart, beside it a table of who does what; Undo, Redo, and Show: Everything, Agents at work and Drawings at the top right](../images/canvas-drawings.png)

- **Add a note**, among the canvas's buttons, opens an empty note where you are looking. Click elsewhere or press **Ctrl+Enter** to keep it, **Escape** to
  drop it. An empty one is not kept.
- **Change one**: double-click it, or click it and press **Edit**. **Delete** takes it off, and the arrows at it with it;
  so does emptying a note or a group's title. What was in a group stays where it stood. Drag a thing anywhere; drop it on a group to put it in. Its lower right corner makes it larger or smaller.
- **With the keyboard**: Tab goes to a thing, Enter picks it, the arrow keys move it (with Shift in larger steps), Enter again or F2
  opens its words, Delete takes it off. An arrow is taken off the same way: click it, then press Delete.
- **Show:** **Everything**, **Agents at work** or **Drawings**, at the top right once something was drawn. **Agents at work** leaves
  out what was drawn (where the Canvas is narrow it reads **Agents**), **Drawings** the agents. In a long request the
  view stays at the newest work. A new drawing that is out of sight is said in a line over the page, and **Show me** goes to it;
  **Drawings** shows them all.
- **Undo** and **Redo** beside them go through every change on the Canvas, yours and the Orchestrator's, also after a restart. They
  change no file and no work.

#### Draw it, and have it made { #do-this }

Sketch what you want by hand, then press **Do this**: the Orchestrator makes the real thing from it. What you drew may be the
places of a page, a flow, a table, folders, the outline of a letter or the plan of a day; the Orchestrator judges which, and may
ask first.

- **Add a box**, among the canvas's buttons and in the middle of an empty Canvas, opens a box for a word or two. It comes where you
  are looking, on free space, and your view does not move. It is a note with a size: drag it, and make it larger or smaller at its
  lower right corner.
- **Connect two**: point at a box and drag from one of the dots on its sides onto another box. Or click it, press **Connect**, then
  click the other one.
- **With the keyboard**: with a box picked, **C** begins an arrow, and the next box you pick with Tab and Enter gets it; Escape leaves
  it. **Alt** with an arrow key makes the box larger or smaller.
- **Do this**, at the top right, sends all you drew, and says when boxes of the Orchestrator's stay out. To send those too, or only a part, pick several boxes first (hold **Ctrl**, on a Mac **Cmd**, and click
  them, or hold **Shift** and drag around them) or click a group, which goes with what it holds. You may add a line, such as "as a
  page for the shop"; empty is fine.

It goes as your message in the chat: "Make this from my drawing: 4 boxes, 2 arrows", then your line. While the Orchestrator
works it reaches it at once, as any message does. **From the Canvas** under the message opens what went with it: each box's words,
place and size, and what points to what. No picture is sent.

Only the line you type counts as your word. The words in the boxes say what to make; they never allow a push or a deletion, answer a
question or approve a plan, as an agent may have written them. At most 20,000 characters go at once.

#### Being shown around { #tour }

Say "show me what you did", "open the plan", "show me the Coder" or "open what changed", and the Orchestrator takes your view there: to a
drawing, a chart or a group on the Canvas, to the box of a step or an agent, to a file of the project on its tab, or to **What changed**
in the Workspace. A strip over the page says in one sentence what to see there, and on the Canvas the place has a ring round
it. Where there are several places, **Back** and **Next** walk through them. Ask for one more thing while it still answers, and it goes
there too; what came before is behind **Back**. A file opens to be read, on its **Preview** where it has one; what is new in it is under **Changes**.

![A strip over the page: "1 / 3 The night ferry costs less, and you sleep on board.", with Back, Next and a cross at the right. Under it three drawings on the Canvas; the first, a table of two ferries, has a ring round it](../images/canvas-tour.png)

- **Your hands come first.** If you have moved the view since you asked, read a file you opened yourself, look at an agent, write or have words marked, nothing moves. The strip
  says what there is to see, and **Show me** goes there. On a phone it always waits for that press while you are in the chat.
- **With the keyboard**: F6 goes to the strip, the left and right arrow keys walk, Escape leaves it, and the focus goes back where it was.
- Nothing opens again by itself: after a reload, or in another chat, the strip is gone. Ask to be shown again.
- It goes to places of this chat only: never to an address on the web, a program, a secret, or a file outside the project.

#### Charts that follow a file { #charts }

Ask for numbers you want to watch while work goes on, in your own words:

- "Read these 1,200 customer comments, and show me as you go what they say most."
- "Train a model that tells the leaf diseases apart. Show the error going down while it learns."
- "Measure how long the search takes after each change, and keep the numbers in front of me."

The job's own program writes a line into a file as it goes, and the Orchestrator says once which file, which columns and how to
draw them. From then on KOLONİ reads the file by itself, every two seconds while the Canvas is open, and draws it. No model is asked
again, so a long job costs nothing more for it, and no model writes the numbers.

![Two charts on the Canvas: at the left two lines, the error on the training pictures and on others, with a gap where a number is missing; at the right bars for what the comments say most. Under each stands the file, its columns and when it was last read](../images/canvas-charts.png)

- **Four ways**: **lines** (up to four), **bars** (the last 24 rows), **single numbers** (the newest of each column) and a **table** of
  the last 12 rows. The file is a CSV, a TSV or a JSONL (one JSON object a line), at most 5 MB, in the project.
- **Under the chart** stand the file, the columns, and when the file was last read. So you see it when a wrong column was taken; a column that
  is not in the file is named, with those that are. To have another one drawn, say so in the chat.
- **Read a point**: move the pointer over the lines, or go to the chart with Tab and use the left and right arrow keys.
- **First numbers far from all the rest**, as a training's first errors, run out of the picture, so that you still see the fall after them.
  The chart says how far they go, and each is still read with the pointer or the keys.
- **A missing number is a gap**, never 0. A last line that is only half written waits. A row with more cells than the
  header, such as `0,45` under one column, is left out, and the chart says how many were. Before the file is there, the chart says "Not there yet".
- **A file in an agent's working copy** is found too, and the chart names the agent. The last numbers stay when the work is done and the copy is
  gone, also where git ignores the file.
- Of more than 400 rows, a line draws some at even steps and always the last, and says how many: a short peak between two of them is not seen.

#### The work's own boxes { #arrange-the-work }

Say "On Canvas, group the work by how it stands": the Orchestrator makes groups that fill themselves, such as **Waiting**, **Working** and
**Done**. Each step, or each agent where a request has no list of steps, stands in the group of its state, and moves to the
next by itself as it begins and ends. In **Done** is also what failed or was stopped; the box says so. A step left out stays on the map.

- **Put one in a group**: drag it there, or ask the Orchestrator for it. An agent that works on a step stands in that step's box, so it
  is the step that moves. The Orchestrator's own box is in no group. Dropped on a group that fills itself, a box goes where its
  state puts it.
- **Click a step or an agent** for three buttons over it. **Mark** makes it stand out. **Fold** leaves a step only its name, and puts
  an agent's cards away. **Put back** gives a box you placed its own place again.
- **Fold a group**: click it and press **Fold**; its title says how many it holds. A box at work, or one that waits for you, is
  shown all the same.
- Lines to a box in a group are drawn while you have it picked.

Neither you nor the Orchestrator can change what such a box says: that is KOLONİ's record of the work.

When you and the Orchestrator change things at once, both changes stay. On the same thing the later one counts, but words you
are writing are never taken from you. The Orchestrator can read the Canvas, and is told which things are yours and which you
changed or moved. What looks like a secret in your note is hidden from it; on your screen the note stays as you wrote it. A Canvas holds 200 things, a text 8,000 characters.

### An agent's window { #an-agents-window }

From the top: what it was asked and its report, each in short, with **Show all** for the whole of it as in
[Talk](#the-chat); **What it did**, told in a few plain steps you can unfold; its **Changes**, **Earlier work** and
**Sub-agents**; and **Details**, folded: its model and who chose it, how full its context is, its tools, **Copy raw** and
**Every step as recorded**.

While the agent works, the window has **Stop** and **Message**, and a box at its foot sends your word into its work. An
agy agent that only reads cannot hear messages while it works: its box sends your word to the Orchestrator.

![The Reviewer's agent window: who asked it what, its report and numbers, what it did in plain steps](../images/agent-window.png)

*An agent's window, opened from the Inspector with **Open window**.*

## Preview

An agent can start a dev server that keeps running on this machine, and show its page. At most three of the Orchestrator's
run in a chat, and three of each other agent's, until its work ends. They
are listed under **Previews** in the Workspace, each with **Reload**, **Open in browser** and **Stop**.

An agent that may run commands can read what a server printed, and the last output of one that ended. The
Orchestrator can stop any server of its chat, one from an earlier answer too. Other agents stop only a server they
started themselves.

An agent run **Native** can do all three too: start a server, read it, stop it. KOLONİ runs that server, not the CLI.
So its command is looked at as any command of KOLONİ's at your permission level, and it does not run in Codex's sandbox. A
server the CLI starts with its own shell is no preview. It ends with the answer, or, started apart from the shell, runs on
where neither KOLONİ nor **Stop** reaches it
([Commands in the background](talk-while-agents-work.md#commands-in-the-background)).

Secrets in that output are hidden, and text that tries to give orders shows the **Text tried to give orders** card. The
output of a server whose line names a secret file (`node --env-file=.env server.js`) is not read again later.

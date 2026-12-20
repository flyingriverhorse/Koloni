# Ready and approval cards

Everything that waits for your word is in one place: **Ready for you**. Each item is a card with its
own buttons. You answer it there, or in the chat where it was asked. Since 0.1.10 its page is
**Work** on the rail, with two tabs: **Ready for you** - what waits for your word and what was
decided for you - and your [To-do](../automation/todo.md), your stories and tasks.

Every card has the same shape: a title that says what is asked or told, one sentence on what and why,
the buttons, and a folded **Details** with the longer notes on what the buttons do. A warning about what
something runs, sends or spends is never folded. A card that asks has a honey edge; a card that only
tells you something (such as an answer that failed) has a grey one. The same act has the same word on every card: **Take in** brings a copy's work into the project and **Merge** a branch's, **Approve**
says yes to a proposal, and **Reject** says no. **Discard** deletes kept work and **Not now** puts a
question off.

## Where you see what waits

Since 0.2.1 what waits is shown **by the open project**, as [Chats](chats.md) lists its chats: Work, the
panel, the rail's count and "2 more wait elsewhere" are the open project's - its chats' cards, its To-do
and its memory -, and only its waiting chats are read. In a plain chat (one with no folder), or with no
chat open, they are every project's chats' (To-do and memory are always the open project's). Pick
**All projects** on the Chats page to see every project's chats here too; that one choice holds until KOLONİ is reloaded, which starts on the project again. A plain
chat's cards are not shown in a project's Work: they are under **All projects**, as on Chats.

Something that waits in a project that is not open is not lost: the **bell** says when it begins to
wait while KOLONİ is open ("Orchestrator waits for you · …"), that project's tab over the canvas, where it has one, has an orange dot while one of its chats waits,
and Chats under **All projects** says "Waits for your word" on its row.

- **Work** on the left rail. When something waits, it shows the count. Its page has two tabs:
  **Ready for you** - what waits for your word and **Decided for you**, what was
  decided for you in the project, with **OK** and **Change** (see [Decisions](decisions.md)) - and
  **To-do**. Each tab says its count: "Ready for you · 2", what waits for your word; "To-do · 5", the
  tasks not done yet.
- **In the chat**, where the card was asked. A closed chat's line says how many wait for you, and a
  chat says under its message box when more wait elsewhere ("2 more wait elsewhere"). While an answer
  or its agents work, the line over the chat says how many wait in it ("1 waits for you").
- **In the chat, what was decided for you**: when things were decided for you in the project and wait
  for your OK, the chat says how many beside its **Chat · Talk · Notes** tabs - "5 decided for you",
  the count **Not seen** lists. Click it to open Ready for you with **Decided for you** in view. A
  chat with no folder has no such count: its own are in the panel's **This chat**.

The top bar no longer has a pill for what waits (it said "2 wait" or "5 decided" until 0.1.11): the
count of what waits is on the rail's **Work**, and "5 decided for you" beside the chat's tabs is now
where you see that something was decided for you. The top bar's **bell** lists what began to wait in a
chat you were not looking at, with **Open** ([The bell](chat-and-canvas.md#writing-a-message)).
- Ctrl+K lists **Work › Ready for you** and **Work › To-do** - "work", "ready" or "to-do" finds them -,
  each opening Work on its tab.

### The panel

The **Ready for you** panel opens from the right, over the page you are on. Esc closes it. It opens
from the chat: **Open Ready for you** under the line over a working chat ("1 waits for you"), **details →**
on a card's line, "2 more wait elsewhere" under the message box, and **Open the list →** on the canvas.

- **This chat** lists what waits in the open chat in two parts: **Needs your answer** (questions and
  approvals) and **Ready to take in** (an agent's finished work on its card: a branch to merge, or a
  kept card's copy to take in), then one line on what was decided for you in
  the project and waits for your OK - **Not seen**'s count -, with **Open in Ready for you**.
  What was decided is not counted with what waits.
- **Elsewhere** lists what waits in the project's other chats, its To-do list and memory (every
  project's chats under **All projects**, or in a plain chat).
- **Open all as a page →** opens Work on its **Ready for you** tab.

<video src="../videos/ready.webm" poster="../../videos/ready.jpg" controls muted loop playsinline preload="none" style="width: 100%; height: auto" aria-label="Video: two chats wait; the line under the message box opens Ready for you, the panel answers this chat, the page lists the other, and Open chat answers it there"></video>

*Ready for you: the panel answers this chat, the page goes to another. (Recorded before 0.2.1: the cards it answers are a command's **Run this command?**, which no longer exists - today such a card is a question or a file change.)*

### The page

**Work** is one page of two tabs under its heading: **Ready for you** - what waits for your word and
what was decided for you - and [To-do](../automation/todo.md). The tab shown fills the page and scrolls by itself, its
tabs staying in sight; the arrow keys go from one tab to the other, Home and End to the first and the
last. What you type on one tab, and a story open on To-do, stay as you switch.

Work opens on the tab you showed last while KOLONİ is open (a reload starts on **Ready for you**).
Some ways in open a tab of their own:

- **Ready for you**: **Open in
  Ready for you** (a chat's line, Usage's Today), **Open all as a page →** on the panel, **Go to Ready
  for you** on Chats, and **Open on Ready for you** on Tools.
- **To-do**: Ctrl+K's **Work › To-do**, and **The task** on a decision.

**Ready for you**, from the top:

- **The greeting** and one line: how many things wait for your word. Over the greeting, "Ready for
  you · this project" while it shows the open project's.
- **Waiting for your word**: everything that waits, oldest first, in one list. Each row starts with its cell and says what it is - **Question**, **File change**, **Web request**, **New agent**, **New skill**,
  **Outside the folder**, **Plan**, **Take in**, **Proposed task**, **Done?**, **Proposed change**, **Memory
  proposal** or **Suggestion** (a **Command** row is gone since 0.2.1: a command waits on no card) - and whose: a chat's row names its agent, "Orchestrator asks" for its
  own question ("Coder asks" for a request of an agent's, and on a question an earlier version put to
  you - a sub-agent's question goes to the Orchestrator since 0.2.1), "for Coder" on KOLONİ's own card about it, such as its work waiting for
  **Take in**. Each says how long it has waited, and has **Open chat** to go to its chat.
  The buttons over the list show one kind at a time: **All**, **Chats**, **To-do**, **Memory** and
  **Other folders** (other projects' chats: there are some only under **All projects**). When new To-do tasks are proposed, **Approve all** approves
  them one by one.
- **Decided for you**: the project's decisions, with **OK** and **Change** - see
  [Decisions](decisions.md).

There is no morning report any more (it went in 0.2.0 with ☾ Away): what work you left running did
is in its chat - the Orchestrator's last answer -, what it left for your word is here as cards, and what
was decided for you is under **Decided for you** ([Leaving work running](../automation/overnight.md)).

The **To-do** tab is [To-do](../automation/todo.md): each story a card, a story opened in a panel over
the cards, and the rough note the Hive keeper splits into tasks.

### The cells

A small hexagon - a cell of the hive - says how a thing stands, the same way in
**Waiting for your word**, on To-do and on [Chats](chats.md#how-each-chat-stands). Its colour never says it alone: a word stands beside it, and
the cell's own name (its tooltip, and what a screen reader says) is its state.

| Cell | Means |
|---|---|
| Green, full | done |
| Honey, full | at work (on To-do also a task marked doing, which nothing runs by) |
| Honey rim, lightly filled | waits for your word |
| Red-orange, full | blocked (a chat's cell says stuck): it could not be done |
| Empty | to do: not started, or stopped (a chat's cell says idle) |
| A thin rim | proposed |

To-do lists them under its cards.

What waits:

- **Chat cards** from every chat of the open project; under **All projects**, or in a plain chat, from
  every chat, including chats in other folders.
- **To-do** decisions: a new task (**Add to To-do** / **Edit** / **Not wanted**), a "done?" (**Done** / **Not yet**),
  or a change (**Change** / **Reject**). A task the Orchestrator adds with `add_task` is on To-do at
  once, a row of **Decided for you**; it waits here as a proposal only where its words read like orders
  to an agent ([Follow-up tasks](../automation/todo.md#follow-up-tasks)). A task it added for you at
  Full auto before 0.2.0 is under **Decided for you** (**OK** / **Change → Reject**).
- **Memory** proposals (**Approve**, **Approve as edited**, **Reject**) and suggested preferences
  (**Every project** / **This project** / **Not now** - This project only for your own sentence, the
  Orchestrator's pick first). See [Memory](../memory.md#who-writes-what).
- An older night's jobs (☾ Away, before 0.2.0) have no row of their own: work one left in a copy is a
  card of its chat, under **Chats**. What a night parked is on record only and never runs: run it
  yourself, or ask in its chat.

## The kinds of card

| Card | Buttons | When |
|---|---|---|
| A file change (the file's name and lines changed) | **View diff**, **Approve**, **Reject**; after: **Revert** | An agent wants to write a file that asks: one that steers agents, an existing secret file. A command waits on no card since 0.2.1: Full auto's judge looks at it ([Permission levels](permissions.md#what-asks-at-each-level)). |
| **Make this request?** | **Send once**, **Reject** | A web request that sends data: a body, a header of the agent's own, or a verb other than GET or HEAD. Asked every time. A web search and a plain GET run unasked. |
| **Open this site?** | **This time**, **Allow this site**, **Reject** | An agent's browser would open a site you marked **Ask first**; any other site opens unasked. |
| **Send this form?**, **Click this?**, **Type into this field?**, **Type into a password field?** | **Yes, this once**, **Reject** | A form, sign-in or payment step in an agent's browser. Asked every time. |
| **Read outside the project?** (or **Change …**) | **Allow once**, **Allow reading this folder**, **Allow changes in this folder**, **Reject** | A path outside the project. At Full auto, its judge on, in a chat you watch a read comes on no such card (since 0.1.13): Full auto's judge lets it through, or it is not read and is a line of [Not done](permissions.md#not-done-this-turn) - but for a place asked about at every level ([which](permissions.md#a-read-outside-the-project)). |
| **Read a secret file?** (or **Read this computer's settings?**) | **Allow once**, **Reject** | Reading a `.env` file, a key or a similar file, or a CLI's own settings folder. |
| **Add a folder to this chat?** | **Add to this chat**, **This time**, **Reject** | An agent asks for another folder. |
| **Give a secret to its commands?** | a hidden field, **Give**, **Reject** | An agent asks for a key by name. The value goes only into the environment of the commands of the work on that message; the model, the chat and the record never get it. See [Security model](../security/model.md#secrets). |
| **Open this sub-agent?** | **Open agent**, **Reject** | Before a sub-agent starts, when your settings ask. Also when KOLONİ would move an agent to a provider that is paid per token. And, whatever your settings say, before a role KOLONİ stopped twice in the answer is opened again ([What stops an agent](../agents/step-limits.md#a-role-stopped-twice-in-a-turn)). |
| **Add this skill?** | **Add skill**, **Reject** | An agent proposes a skill. |
| **Approve this plan?** | **Approve**, **Edit**, **Reject** | With Plan first on. See [Plan first](plan-first.md). |
| **Merge koloni/… into main?** | **Merge**, **Open pull request** (where origin is on GitHub), **Discard** | An agent's finished work waits on its git branch. The Orchestrator may take it in with `take_in`. See [A finished branch waits on its card](workspace.md#a-finished-branch-waits-on-its-card). |
| **…'s changes did not reach the project — take in what it had changed?** (a kept card) | **Take in**, **Discard** | Work kept on disk as files, a copy or a branch's worktree (a card from before 0.2.0, or one kept where a branch's worktree could not be read or its work could not be finished on the branch, as KOLONİ closed while an agent the answer waited for still worked, or after a crash): **Take in** writes what your project did not change since, and lists the rest under **Copy by hand**. See [Taking work in](workspace.md#taking-work-in). |
| **Take in …'s work?** | **Take in**, **Discard** | A sub-agent's work waits in a plain copy an older KOLONİ made. |
| An agent's question itself, saying who asks (**Orchestrator asks**; a sub-agent's question goes to the Orchestrator since 0.2.1, so **Coder asks** is a request or an earlier version's card), or a title of KOLONİ's own such as **Allow this?** (**KOLONİ asks**), with its words whole under it | its own options, or **Or answer in your own words…** | An agent, or KOLONİ, asks you a question. KOLONİ's **Deny** is shown as **Reject**. A question KOLONİ did not put to you (your message was waiting, or it offered **Take in**) is a row in the chat, "Wanted to ask: … · not asked"; open it for why. |
| **Suggested by the Orchestrator** ("From your words "…", the Orchestrator heard a wish for this project:" - or for every project - and "Keep this: "…"?") | **This project**, **Every project**, **Not now** (its pick first; **This project** only for your own sentence) | The Orchestrator heard a wish for later work: one for this project always waits here; one for every project where it is not added at once - added at once is only one sentence of yours, word for word ([how](../memory.md#who-writes-what)). Where its line is the Orchestrator's wording, the card says "Worded by the Orchestrator, not a sentence you typed" in place of "From your words", and **This project** writes that line, as shown, for a wish for this project. Nothing is kept until you click. It never holds up the answer. |
| **Decided for you** (on Work's Ready for you tab; a chat with no folder: its own **Decided for you** box) | **OK**; on an earlier version's answer, **Change and redo →** once the agent that asked has finished; on an answer's **Not done: N**, **Allow and go on** and **Leave** on each line (**Allow all N and go on**, **Leave all N** for all of them); on **KOLONİ's judge could not look …**, **The N commands** to unfold and one **OK** | An earlier version's Orchestrator answered for you (see [Answering for you](../automation/answering-for-you.md)) or the Orchestrator noted a decision it took itself, "Decided: …" (its **Change** takes your own words), KOLONİ's judge refused a command or a read outside the project was not read (the answer's [Not done](permissions.md#not-done-this-turn)), or the judge could not look - no judge model, no answer in time or none it can read, every judge's provider out of room - and the commands it would have looked at ran on their agent's own reading ([which](permissions.md#full-autos-judge)). See [Decisions](decisions.md). |

See [Permission levels](permissions.md#the-cards) for when each card is asked. The cards 0.2.1 took away - a
command's card, **Search the web?**, **Create this role?** (a role an agent proposes is made at once), a plain GET's
and an unlisted site's - are listed in the [upgrade notes](../reference/upgrade-notes.md#021).

### Cards that only tell

These have a grey edge. Nothing waits on them.

| Card | Buttons | When |
|---|---|---|
| **Text tried to give orders** | **False alarm** | Text from outside (a web page, an MCP tool's result, a file, another agent's message) looks like it tries to give the agent orders. It names the rule that matched, never the text. The agent was already told to take it as data; nothing was held back. **False alarm** is counted for that rule. See [Outside content](../security/model.md#outside-content). |
| **Not all of …'s work reached the project** | none | Some of an agent's changes did not come in. Each file says why. Not shown once a later card of the same branch was merged, unless you discarded it yourself. |

## When an answer ends, stops, or KOLONİ restarts { #when-a-turn-ends-stops-or-koloni-restarts }

- When an answer ends or you stop it, what it asked and you did not answer is cancelled or rejected. An
  agent that works on after the Orchestrator's answer is not part of that: its cards and
  questions keep waiting for you, and its report wakes a new answer
  ([Agents in the background](talk-while-agents-work.md#agents-in-the-background)). An agent on a branch keeps its work committed there. See
  [When an agent stops](workspace.md#when-an-agent-stops).
- Under an answer of the Orchestrator's that changed files, KOLONİ says where the work is,
  from its own records rather than the model's words: "In the project: server.py (+1 −1).", "Not in
  the project yet: server.py waits in Ready for you - Take in to apply it." (of a branch's card, "…
  waits on its card in Ready for you - Merge puts it in."), or "Nothing reached the project." The line
  is written when the answer ends, from KOLONİ's records at that moment, and again when a kept copy
  of its work is taken in or discarded later - or when an agent it opened in the background ends
  after it, and that agent's work comes to wait on its card: the same line then names it (where the
  answer ended with no line, its agent having written nothing yet, the line is written then, under it).
- When KOLONİ starts again, work that was open is marked interrupted - an agent that worked in the
  background too, its work on its card. Nothing is ever run again by itself: a message that was still
  queued says "Not sent: KOLONİ restarted", and runs only when you press its **Send**; a report that
  waits wakes no answer, and the line over the message box says how many wait for your next message.
- A question that ended without an answer shows in the chat as "not answered".

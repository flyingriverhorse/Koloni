# Work and approval cards

**Work** on the left rail says what your agents did, what was decided for you, and what waits for your word. It shows the open
project.

## The page { #the-page }

**Work** has two tabs: **Agents’ work** and [To-do](../automation/todo.md). It opens on the tab you showed last, and after a reload
on **Agents’ work**.

At the top is one sentence on what happened **since you last looked**: how much work went into the project, how many decisions were
made, how many agents are at work now. Under it are four parts:

- **Waits for you now.** Each card shows a question, a plan or design to approve, a secret an agent needs, or work
  that waits on its branch. Click a small cell at the top to see its card. Work on a branch
  comes here once its chat is at rest: while an answer or an agent works there, the Orchestrator may take it in itself.
- **At work now.** Each agent at work, and [GitHub’s checks](source-control.md#after-a-push) KOLONİ watches. Click one to open it;
  **Stop** is on what can be stopped (an agent a CLI opened by itself has none). GitHub’s checks fill by how many are done. An agent
  says no progress: KOLONİ does not know it. The page shows four, seven or ten by its width, and **Show all** the rest.
- **Finished.** What agents finished in the last 7 days, and what the Orchestrator wrote in the project itself. A row says what the job
  was: the name the Orchestrator gave it, or the first line of its task; for the Orchestrator's own work, what you asked. Work that is still
  on its branch comes first, however old. Click a row for the report, the files, **Open its window** and **Open chat**; it stays in the list while it is open.
- **Decided for you.** What was decided without asking you, the new ones first and marked **new**, with **OK**
  ([Decisions](decisions.md)).

On a wide window they are two columns: what waits and what finished at the left, who is at work and what was decided at the right.
A longer list at the right does not move the card you are answering.

??? note "What the page counts as your last look"

    - A look ends when you leave the page, show its To-do tab, open Settings, or hide the window. The browser keeps that moment for
      each project, so another browser has its own.
    - At your first visit, or with the browser’s storage closed to KOLONİ, there is no sentence.
    - **new** is something else: a decision is new until you press its **OK**.
    - Work an agent or the Orchestrator wrote straight into the project counts too. A pull request does not: it is not in your project yet.

## Answer what waits

1. **See that something waits.** The number on **Work** counts what stops you, and nothing else. In a chat, the line under the
   message box says how many wait in other chats: "2 more wait elsewhere". Click it to go to **Work**.
2. **Read the card.** Over its title it says who asks, since when, and in which chat. One sentence says what and why.
   **Details** holds the longer notes. A warning about what something runs, sends or spends is never folded.
3. **Press its button**, or type your answer. **Open chat** takes you to the chat first, if you want to read more.
   Beside it, **Stop** stops the agent that waits, with no answer from you.
4. **The next card comes**, and a line says what was done with the last one.

What you type stays as the page is read again, as another card comes, when sending it failed, and while you look at another page. It
is there until you reload KOLONİ, as in the message box. Is the card over with your words not sent (the question went on without
you, you answered in the chat, you pressed an option instead)? They are then in its chat's message box, and the page says so. Words
that were sent are not put there. If KOLONİ could not confirm what you pressed before the card went, the page says that too.

!!! note "“The card changed while you were pressing: nothing was done.”"
    A press counts only for the card you saw. If the card changed, or another took its place under your pointer, KOLONİ does
    nothing and says this. Read the card, and press again.

<video src="../videos/ready.webm" poster="../../videos/ready.jpg" controls muted loop playsinline preload="none" style="width: 100%; height: auto" aria-label="Video: two chats wait; the line under the message box leads to them, one is answered from there and the other's card comes, and Open chat answers it in its chat"></video>

The same act has the same word on every card:

| Button | What it does |
|---|---|
| **Look at it** | Shows an agent's files, each with its diff |
| **Put it in** | Brings an agent's work into your folder |
| **Throw it away** | Deletes that work |
| **Approve** / **Reject** | Says yes or no to a proposal |
| **Not now** | Leaves a suggestion out |

In a chat, a card with a honey edge asks you something. A card with a grey edge only tells you something, and nothing waits on it.

## Cards above the message box

In **Chat**, a card stays above the message box when only you can answer it. This includes a plan or design
to approve, a request for a secret, and **Put it in** once the chat and its agents finish work.
An Orchestrator question stays there if you chose to wait without a time limit. A question with a countdown
stays where it was asked.

![A card over the message box: Put README.md into your folder? with the new README's lines, Look at it, Put it in and Throw it away; in the chat above it a line says that it waits for you](../images/first-merge.png)

Press the short line in the conversation to go straight to that card. Once you answer, the result appears
there. If several cards need you, the oldest appears first. Use **Previous card** and **Next card** beside
“1 of 3” to move between them.

Scroll inside a long card to read it. Its buttons stay in view. **Fold the card** leaves one line.
**Show the card** opens it again. A new card also opens the list. You keep what you typed when you fold
a card, change cards or receive a message. The cursor stays where you are typing.

## The kinds of card

| Card | Buttons | When |
|---|---|---|
| **Put README.md into your folder?** | **Look at it**, **Put it in**, **Put in uncommitted** (your uncommitted changes hold it up), **Open pull request** (origin on GitHub), **Throw it away** | An agent's work waits on its git branch, named under **Details**. The Orchestrator may take it in too ([Branches](workspace.md#a-finished-branch-waits-on-its-card)). With steps left, the card says that they [go on after your yes](workspace.md#goes-on-after-your-yes) |
| The same, of a kept card | **Look at it**, **Put it in**, **Throw it away** | Work with no branch: a plain copy, or work from an earlier version ([Kept cards](workspace.md#taking-work-in)) |
| **Orchestrator asks** | its own options, or your own words | The Orchestrator has a question ([A question waits](talk-while-agents-work.md#a-question-waits-for-you)) |
| **Approve this plan?** | **Approve**, **Edit**, **Reject** | **Plan first** is on. Its steps are checkboxes; what else it says stands over them, a long text under **Read the whole plan**, a question in it always open ([Plan first](plan-first.md)) |
| **Give a secret to its commands?** | a hidden field, **Give**, **Reject** | An agent asks for a key by name ([below](#a-secret)) |
| **Suggested by the Orchestrator** | **This project**, **Every project**, **Not now** | The Orchestrator heard a wish for later work ([below](#a-suggestion)) |
| **Decided for you** | **OK**, and **Change** on some | Nothing waits: something was decided for you ([Decisions](decisions.md)) |

To-do and Memory have their own, on their own pages:

- **To-do**, over the list: a proposed task (**Add to To-do**, **Edit**, **Not wanted**) or a proposed change (**Change**, **Reject**).
  A task an agent says is done has **Done** on its own row. A task the Orchestrator adds itself does not wait: it is on To-do at once, and a row of
  [Decided for you](decisions.md). See [Follow-up tasks](../automation/todo.md#follow-up-tasks).
- **Memory**: a suggested preference. What an agent learned waits for nothing ([Memory](../memory.md#who-writes-what)).

Commands, file steps, web requests, MCP tools, steps on a site's page and new skills do **not** wait on a card. Full auto's judge
or a [permission level](permissions.md) decides them, and an agent opens at once.

### A question { #a-question }

You can answer on the card, or type your answer in the chat's message box and press **Send now**. The question closes and the work
goes on. **After this answer** queues your words instead and answers nothing.

A sub-agent's question goes to the Orchestrator, not to you. A question that ended without an answer shows in the chat as "not
answered".

??? note "Questions KOLONİ asks, or did not put to you"

    - A card titled **Allow this?** is KOLONİ's own: it says **KOLONİ asks**. Its **Deny** is shown as **Reject**.
    - "Wanted to ask: … · not asked" in the chat is a question KOLONİ did not put to you, because your message was waiting or the
      question started with "Ready for you", the words of KOLONİ's own card. Open the row for why.

### A secret { #a-secret }

An agent that needs a key asks for it and goes on with the work that does not need it. You can give it, or say no, while the
agent works: it is told at its next step (an Orchestrator that waits for its agents, once that wait ends). With nothing else left
to do, it waits for you.

- A command that was already running when you gave the key does not have it. One started after does.
- If the agent ends first, the card closes and the chat says so. Its report should say what was not done without the key.
- When two agents need the same key, each has a card with its own reason. Giving it once answers both where they work for
  the same answer, a **Reject** only its own.
- If you mistyped a key, the agent can ask for it again on a new card, for instance after a command failed with it. The new
  value takes the old one's place.

What you type goes only into the environment of the commands KOLONİ runs for that message. The model, the chat and the record never
get it from KOLONİ. A command that gets it can still print it in another form, send it or write it to a file.
See [Security model](../security/model.md#secrets).

### A suggestion { #a-suggestion }

The Orchestrator heard a wish for later work, such as "always answer in Turkish", and does not keep it by itself: you chose
**Ask me first**, or the words are not a sentence of yours. The card stands in the chat and on the Memory page. Nothing is kept until
you click, and it never holds up the answer.

- The Orchestrator's own pick comes first.
- **This project** is offered only for a sentence of your own.
- Where the line is the Orchestrator's wording, the card says "Worded by the Orchestrator, not a sentence you typed".
- A sentence of yours that the Orchestrator can keep word for word needs no card, for this project or for every one ([how](../memory.md#who-writes-what)).

### Cards that only tell { #cards-that-only-tell }

| Card | What it means |
|---|---|
| **Text tried to give orders** | Text from outside (a web page, an MCP result, a file, another agent's message) looks like it gives the agent orders. The agent was told to treat it as data. Nothing was held back. The card names the rule that matched, never the text. **False alarm** is counted for that rule. See [Outside content](../security/model.md#outside-content) |
| **Not all of …'s work reached the project** | Some of an agent's changes did not come in. Each file says why |

## Where you see what waits { #where-you-see-what-waits }

Work and its number show **the open project**: its chats' cards. In a chat with no folder, or with no chat open, they show every
project's chats, and **Decided for you** lists what was decided in the chats with no folder. For your agents' work the page asks
you to open a project's chat. To see every project's cards from a project, pick
**All projects** on the [Chats](chats.md) page. That choice holds until you reload KOLONİ. A chat with no folder is in no project:
its cards show only under **All projects**, or in such a chat.

| Where | What it shows |
|---|---|
| **Work** on the left rail | The count of what stops you |
| Under the message box | "2 more wait elsewhere": opens Work |
| The line over a working chat | "1 waits for you": what waits in this chat now. **Open Work** is in it |
| Beside **Chat · Talk** | "5 decided for you": opens [Decided for you](decisions.md). Not in a chat with no folder |
| The top bar's **bell** | What began to wait in a chat you were not looking at, with **Open** |
| The top bar, on every page | "Coder waits for you"; for another chat, which one. Click it for **Go to it**, or a list where several chats wait |
| A project's tab over the canvas | **waits**, while one of its chats does |
| Chats, under **All projects** | The chat's cell in the [comb](chats.md#now), and what it asks |
| Ctrl+K | **Work › Agents’ work** and **Work › To-do** |

What waits on To-do is in the number on its tab. What waits on Memory has a number of its own, on **Memory** on the left rail.

### The cells { #the-cells }

A small hexagon says how a thing stands, on this page, on To-do and on [Chats](chats.md#how-each-chat-stands). A word always stands
beside the colour.

| Cell | Means |
|---|---|
| Green, full | Done |
| Honey, full | At work. On To-do also a task you marked as doing |
| Honey rim, lightly filled | Waits for your word |
| Red-orange, full | Blocked: it could not be done. A chat is stuck |
| Empty | Not started, or stopped. A chat is idle |
| A thin rim | Proposed |

## When an answer ends, stops, or KOLONİ restarts { #when-a-turn-ends-stops-or-koloni-restarts }

- **The answer ends, or you stop it.** What it asked and you did not answer is closed. An agent that works on in the background is
  not part of that: its cards keep waiting, and its report wakes a new answer
  ([Agents in the background](talk-while-agents-work.md#agents-in-the-background)). A finished branch keeps waiting on its card
  ([When an agent stops](workspace.md#when-an-agent-stops)).
- **KOLONİ restarts.** Open work is marked interrupted, and no agent starts again by itself. What an agent had written waits on its
  branch's card, with a note that it may be half done: **Put it in**, **Throw it away**, or tell the Orchestrator to go on:
  the work goes on [at the step where it stopped](talk-while-agents-work.md#go-on).
- **A message was still queued.** It says "Not sent: KOLONİ restarted". It goes only when you press its **Send**.
- **A report was waiting.** It wakes no answer. The line over the message box says how many wait for your next message.
- **GitHub's checks were being watched.** The watch goes on after a restart, and its end can wake a new answer
  ([After a push](source-control.md#after-a-push)).

### Where the work of an answer is { #where-the-work-is }

Under an answer that changed files, KOLONİ says where the work is. The line comes from KOLONİ's records, not from the model:

| The line says | It means |
|---|---|
| "In the project: server.py (+1 −1)." | It is in your project. Work of an agent's that came in has [a line of its own](workspace.md#once-it-is-in) instead |
| "Not in the project yet: server.py waits on its card on Work." | It waits for you, or for the Orchestrator |
| "KOLONİ closed while Coder was at work: what it had written may be half done. Write "go on" to have it finished." | KOLONİ closed or crashed during the answer. What was written waits on its card |
| "Coder went on with this work in a later answer." | What it had left unfinished is part of that answer's work now |
| "Outside the project: C:\work\notes.md (+3 −0)." | A file elsewhere on your computer was written |
| "Changed in the project meanwhile, by whom is not known: my-notes.txt (+8 −0)." | A file changed during the answer and no record says an agent did it. It may be your own save, or a file a command wrote: this answer's own, or one of another chat at work in the same folder. What another chat is on record for is mostly left out, as its own line has it. A file can still be named here if this answer saw it before the other chat's CLI reported it. And a save of yours that the other chat has on record is told as that chat's |
| "Nothing reached the project." | No change came in |

The line is written again when kept work is put in or thrown away later, and when you revert a change. A file you
[attached](attachments.md#put-one-into-the-project) that is in the project now has its own **Revert** under the line.

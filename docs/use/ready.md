# Ready and approval cards

Everything that waits for your word is in one place: **Ready for you**. Each item is a card with its own buttons.

## Answer what waits

1. **See that something waits.** **Work** on the left rail shows the count. In a chat, the line under the message box says how
   many wait in other chats: "2 more wait elsewhere".
2. **Open it.** Click that line for the **Ready for you** panel, or **Work** for the whole page.
3. **Read the card.** Its title says what is asked. One sentence says what and why. **Details** holds the longer notes. A warning
   about what something runs, sends or spends is never folded.
4. **Press its button.** **Open chat** takes you to the chat first, if you want to read more.

<video src="../videos/ready.webm" poster="../../videos/ready.jpg" controls muted loop playsinline preload="none" style="width: 100%; height: auto" aria-label="Video: two chats wait; the line under the message box opens Ready for you, the panel answers this chat, the page lists the other, and Open chat answers it there"></video>

*Ready for you: the panel answers this chat, the page goes to another.*

The same act has the same word on every card:

| Button | What it does |
|---|---|
| **Merge** | Brings a branch's work into the project |
| **Take in** | Brings a kept copy's work into the project |
| **Discard** | Deletes the kept work |
| **Approve** / **Reject** | Says yes or no to a proposal |
| **Not now** | Leaves a suggestion out |

A card with a honey edge asks you something. A card with a grey edge only tells you something, and nothing waits on it.

## The kinds of card

| Card | Buttons | When |
|---|---|---|
| **Merge koloni/… into main?** | **Merge**, **Open pull request** (origin on GitHub), **Discard** | An agent's work waits on its git branch. The Orchestrator may take it in too ([Branches](workspace.md#a-finished-branch-waits-on-its-card)) |
| **Take in …'s work?** and other kept cards | **Take in**, **Discard** | Work with no branch: a plain copy, or work from an earlier version ([Kept cards](workspace.md#taking-work-in)) |
| **Orchestrator asks** | its own options, or your own words | The Orchestrator has a question ([A question waits](talk-while-agents-work.md#a-question-waits-for-you)) |
| **Approve this plan?** | **Approve**, **Edit**, **Reject** | **Plan first** or **Spec and plan** is on ([Plan first](plan-first.md)) |
| **Give a secret to its commands?** | a hidden field, **Give**, **Reject** | An agent asks for a key by name ([below](#a-secret)) |
| **Suggested by the Orchestrator** | **This project**, **Every project**, **Not now** | The Orchestrator heard a wish for later work ([below](#a-suggestion)) |
| A file's name and its changed lines | **View diff**, **Approve**, **Reject**; then **Revert** | A file you attached with **Save these to the project too** has a name that steers agents, such as `AGENTS.md` |
| **Decided for you** | **OK**, and **Change** on some | Nothing waits: something was decided for you ([Decisions](decisions.md)) |

To-do and Memory add their own:

- **To-do**: a proposed task (**Add to To-do**, **Edit**, **Not wanted**), a "done?" (**Done**, **Not yet**) or a proposed change
  (**Change**, **Reject**). A task the Orchestrator adds itself does not wait: it is on To-do at once, and a row of
  [Decided for you](decisions.md). See [Follow-up tasks](../automation/todo.md#follow-up-tasks).
- **Memory**: a proposal (**Approve**, **Approve as edited**, **Reject**) or a suggested preference. See
  [Memory](../memory.md#who-writes-what).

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
      question offered **Take in**. Open the row for why.

### A secret { #a-secret }

What you type goes only into the environment of the commands KOLONİ runs for that message. The model, the chat and the record never
get it from KOLONİ. A command that gets it can still print it in another form, send it or write it to a file.
See [Security model](../security/model.md#secrets).

### A suggestion { #a-suggestion }

The Orchestrator heard a wish for later work, such as "always answer in Turkish". Nothing is kept until you click, and the card
never holds up the answer.

- The Orchestrator's own pick comes first.
- **This project** is offered only for a sentence of your own.
- Where the line is the Orchestrator's wording, the card says "Worded by the Orchestrator, not a sentence you typed".
- One wish needs no card: a sentence of yours for every project, kept word for word ([how](../memory.md#who-writes-what)).

### Cards that only tell { #cards-that-only-tell }

| Card | What it means |
|---|---|
| **Text tried to give orders** | Text from outside (a web page, an MCP result, a file, another agent's message) looks like it gives the agent orders. The agent was told to treat it as data. Nothing was held back. The card names the rule that matched, never the text. **False alarm** is counted for that rule. See [Outside content](../security/model.md#outside-content) |
| **Not all of …'s work reached the project** | Some of an agent's changes did not come in. Each file says why |

## Where you see what waits { #where-you-see-what-waits }

Work, the panel and the counts show **the open project**: its chats' cards, its To-do and its memory. In a chat with no folder, or
with no chat open, they show every project's chats. To see all of them from a project, pick **All projects** on the
[Chats](chats.md) page. That choice holds until you reload KOLONİ. A chat with no folder is in no project: its cards show only under
**All projects**, or in such a chat.

| Where | What it shows |
|---|---|
| **Work** on the left rail | The count of what waits |
| Under the message box | "2 more wait elsewhere": opens the panel |
| The line over a working chat | "1 waits for you": what waits in this chat |
| Beside **Chat · Talk · Notes** | "5 decided for you": opens [Decided for you](decisions.md). Not in a chat with no folder |
| The top bar's **bell** | What began to wait in a chat you were not looking at, with **Open** |
| A project's tab over the canvas | An orange dot, while one of its chats waits |
| Chats, under **All projects** | "Waits for your word" on the chat's row |
| Ctrl+K | **Work › Ready for you** and **Work › To-do** |

### The panel { #the-panel }

The panel opens from the right, over the page you are on. Esc closes it.

- **This chat** lists what waits in the open chat: first **Needs your answer**, then **Ready to take in**. One more line counts what
  was decided for you and still has no **OK**.
- **Elsewhere** lists what waits in the project's other chats, its To-do and its memory.
- **Open all as a page →** opens Work.

### The page { #the-page }

**Work** has two tabs: **Ready for you** and [To-do](../automation/todo.md). It opens on the tab you showed last. After a reload it
opens on **Ready for you**. That tab has two parts:

- **Waiting for your word**: everything that waits, oldest first. Each row says what it is, whose it is and how long it has waited.
  The buttons over the list show one kind: **All**, **Chats**, **To-do**, **Memory** or **Other folders**. When tasks are proposed,
  **Approve all** approves them one by one.
- **Decided for you**: what was decided for you in the project, with **OK** and **Change** ([Decisions](decisions.md)).

### The cells { #the-cells }

A small hexagon says how a thing stands, on this page, on To-do and on [Chats](chats.md#how-each-chat-stands). A word always stands
beside the colour.

| Cell | Means |
|---|---|
| Green, full | Done |
| Honey, full | At work. On To-do also a task you marked as doing |
| Honey rim, lightly filled | Waits for your word |
| Red-orange, full | Blocked: it could not be done. A chat's cell says stuck |
| Empty | Not started, or stopped. A chat's cell says idle |
| A thin rim | Proposed |

## When an answer ends, stops, or KOLONİ restarts { #when-a-turn-ends-stops-or-koloni-restarts }

- **The answer ends, or you stop it.** What it asked and you did not answer is closed. An agent that works on in the background is
  not part of that: its cards keep waiting, and its report wakes a new answer
  ([Agents in the background](talk-while-agents-work.md#agents-in-the-background)). A finished branch keeps waiting on its card
  ([When an agent stops](workspace.md#when-an-agent-stops)).
- **KOLONİ restarts.** Open work is marked interrupted, and no agent starts again by itself. What an agent had written waits on its
  branch's card, with a note that it may be half done: **Merge** it, **Discard** it, or tell the Orchestrator to go on.
- **A message was still queued.** It says "Not sent: KOLONİ restarted". It goes only when you press its **Send**.
- **A report was waiting.** It wakes no answer. The line over the message box says how many wait for your next message.
- **GitHub's checks were being watched.** The watch goes on after a restart, and its end can wake a new answer
  ([After a push](source-control.md#after-a-push)).

### Where the work of an answer is { #where-the-work-is }

Under an answer that changed files, KOLONİ says where the work is. The line comes from KOLONİ's records, not from the model:

| The line says | It means |
|---|---|
| "In the project: server.py (+1 −1)." | It is in your project |
| "Not in the project yet: server.py waits on its card in Ready for you - Merge puts it in." | It waits for you, or for the Orchestrator |
| "Outside the project: C:\work\notes.md (+3 −0)." | A file elsewhere on your computer was written |
| "Changed in the project meanwhile, by whom is not known: my-notes.txt (+8 −0)." | A file changed during the answer and no record says an agent did it. It may be your own save |
| "Nothing reached the project." | No change came in |

The line is written again when kept work is taken in or discarded later.

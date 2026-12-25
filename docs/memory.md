# Memory

Memory is what a project remembers from one chat to the next. Open it with **Memory** on the left rail. Each project has
its own. A number on the button counts what waits for your word there. This page says what is kept, who
may write it, and how you put it right.

The page has two tabs: **What the project knows** (this page) and **Sources to look things up in**
([Knowledge](knowledge.md)).

## The page

![The Memory page: the search and the three ways on top, the two parts' tabs, a fact waiting for your word in the honey box beside the fact it would replace, the core's facts each with its cell and the journal's notes at the left, and your preferences, the project's rules and the Project notes at the right](images/memory.png)

*What waits for your word on top, what agents were told at the left, your own words at the right.*

## The kinds of memory

| Kind | Who writes it | Who gets it |
|---|---|---|
| **Your preferences** | You, and the Orchestrator [from your own words](#your-wishes) | Every agent, in every project |
| **This project's rules** | You alone | Every agent in this project |
| **Project notes** | You | The Orchestrator, in every answer |
| **Facts** (the core) | You, or an agent with your **Approve** | An agent whose task names the fact's subject |
| **Notes** (the journal) | Agents, while they work | An agent that looks for them |

A fact has a subject, such as `test command`, and usually a source: a file and its lines.

**How much fits:** a fact or a note 500 characters, a subject 80, all facts together 4,000, your preferences and the project's rules 1,500 each,
the Project notes 4,000.

## Putting it right

| What you want | What to press |
|---|---|
| Decide what an agent put forward | **Approve**, **Edit and approve** or **Reject**, in the honey box on top |
| Correct a fact | **⋯** › **Correct** |
| Take a fact or a note out | **⋯** › **Remove** |
| Make a note a fact | **Make it a fact** |
| Add a fact yourself | **＋ Add a fact**, then **Add to the core**. It replaces a fact on the same subject |
| Check a fact whose source changed | **Look again** |
| Check every source now | **Look at the sources again**, beside **Facts** |
| Bring back what was removed or replaced | **History** › **Removed / replaced** › **Take back** |
| Take out a preference the Orchestrator added | **Undo** in the chat, or **Remove** under **Your preferences** |
| Confirm such a preference | **Keep as mine** |
| Change your preferences, rules or Project notes | Type in the box under **Your words**, and save |

Removing never deletes a record: it stays in **History**. There is no button that deletes it for good.

## How memory reaches an agent { #the-three-ways-memory-reaches-an-agent }

[![Memory: agents write notes and put facts forward, you approve or write them; a fact's lines are checked at every read; and the ways memory reaches an agent](diagrams/memory.svg)](diagrams/memory.svg)

*From a note to an approved fact, and how agents get it.*

1. **Given at the start.** Your preferences and the project's rules go to every agent, the Project notes to the
   Orchestrator. A fact goes to an agent when every word of its subject is in the agent's task. The agent is also told
   how many other facts there are.
2. **Found when asked.** With **Recall** an agent finds notes, facts, earlier messages and the memory of linked
   projects. Notes reach an agent only this way.
3. **Sources given to a role.** Documents and repositories that only that role looks in ([Knowledge](knowledge.md)).

If a fact changes or is removed while an agent works with it, the agent is told. What an agent got is in its window
under **Details** › **Every step as recorded**: **Given from memory** and **Looked up in memory**.

### The cells

The cell beside a fact says how it stands. It never says that a fact is right.

| Cell | Meaning |
|---|---|
| Green, filled | Given when the work names its subject |
| Red-orange, filled | Given to no agent until you look again: its source changed or moved |
| Empty | Only found by looking it up: it has no subject, or one too general |

## Sources and evidence

KOLONİ keeps a fingerprint of a source's lines and compares it each time the memory is read.

| What you see | Meaning |
|---|---|
| **source unchanged since noted** | The lines read as they did. That does not make the fact right |
| **source moved since noted: check again** | The same lines are elsewhere in the file |
| **source changed since noted: check again** | The lines are different now, or gone |
| **no source** | It points to no file |
| **not checked here: the file is in another project** | It came from a linked project |

A fact whose source moved or changed is given to no agent until you press **Look again**. You see the lines as they are
now and choose **These are the same lines** (when they only moved), **Correct** or **Remove**.

## Who writes what

**Agents write notes** with the **Remember** tool.

- A note about a file names its lines. The note says whether the agent read them, changed them, or whether KOLONİ did not
  see it look.
- A newer note on the same subject replaces the older one.
- A note that reads like orders to an agent is kept, and its row says so. Agents get notes in quotes, as data. No judge
  reads them.

**Agents put facts forward; you decide.** Nothing an agent writes enters the core without your **Approve**. If it would
replace a fact, you see **Would replace** and **Put forward** side by side. You can approve it only while its source is
unchanged, and not if the file was changed in the same answer. Until you decide, no agent gets it.

**You alone write the project's rules.** A line goes in when you type it, or click **This project** on a card. KOLONİ also
writes them to `.koloni/rules.md` in the folder, so they go into git. When that file says something else, for example after
a pull, the page tells you and offers **Use the folder's rules here**. [Full auto's
judge](use/permissions.md#full-autos-judge) goes by the rules saved on this page, not by the file.

### Project notes { #project-notes }

**Project notes** hold what is worth knowing about the project, one line each. The Orchestrator gets them as notes, not as
your instructions. The judge does not read them, and they are not written to the folder.

### Your wishes { #your-wishes }

Say in a chat how you want work done from now on: "from now on, write commits in Turkish". The Orchestrator can keep it. It
judges whether you mean later work too, and whether it is for this project or for all.

| What it heard | What happens |
|---|---|
| Only for this task | Nothing is kept. The chat says so, with **Keep it anyway** |
| For this project | A card always asks: **This project**, **Every project** or **Not now** |
| For every project | Your sentence goes into **Your preferences** at once, and the chat shows it with **Undo** |

To be asked for every project too, set **New preferences from your words** to **Ask me first** (Settings › How agents
work, under More). Then the card shows the line as the Orchestrator worded it.

!!! warning "A preference added by itself does not count for a judge"
    Agents are given it, marked as not yet confirmed by you. Where a preference could let a command run or speak for you,
    only the lines you typed, or kept with a click, count. The page says "added by itself: not counted where KOLONİ decides whether a
    command may run". Press **Keep as mine** to make it count, or **Move to this project** to make it a rule.

![Your preferences on the Memory page: "Answer in short sentences." typed by you and "From now on, answers stay plain." added by the Orchestrator; under the box that line's row says for every project, from the chat, added by itself: not counted where KOLONİ decides whether a command may run, with Keep as mine, Move to this project and Remove](images/memory-kept-by-itself.png)

??? note "Which words are added at once, and which wait on a card"
    - Only one sentence of your own prose, word for word, is added at once. KOLONİ looks for it in your message. It does
      not look in quoted lines, code blocks, or an agent's words.
    - A line the Orchestrator worded itself waits on a card, which says "Worded by the Orchestrator, not a sentence you
      typed". Such a line can become a project rule only if you wished it for this project.
    - A sentence in words you pasted can be added too. The page then says "heard from words pasted, not typed". So it
      does for a piece of a sentence and for words under a heading or in quotes. Such a line never gets **This project**.
    - A sentence over 300 characters is not kept, since its end may matter. Write it in yourself.
    - Secrets are masked. A line that reads like orders to an agent is refused, and so is one that does not fit.
    - Sub-agents cannot keep a wish.

??? note "How often a wish is kept"
    Measured on 11 December 2026 with 39 sentences, half of them Turkish: with Codex gpt-6-luna as the Orchestrator, 77 of 78
    tries; with Claude Code haiku, 107 of 117. In the others the model only answered in words, and nothing was kept. Other models
    are not measured. If your wish is not on the page after the answer, write it there.

## Searching memory

The box on top searches "everything this project remembers".

- **Typing** filters what is on the page. Every word must match.
- **Search deeper**, or Enter, also looks in earlier messages and in linked projects' memory, as an agent's **Recall**
  does. Tool output is not searched.

![The Memory page after Search deeper for courier: two earlier messages found, one by the Orchestrator and one by you](images/memory-search.png)

***Search deeper** finds the word in earlier messages, with who said it and when.*

**Ctrl+K** › **Search in messages** starts the same search.

**Other projects' memory.** Tick them on [the Project page](use/project-page.md#memory), under **Also look in the memory
of**. Their records are found by a search, but never given to an agent at its start.

## Topics

Inside one chat, what an agent remembers of earlier messages is the **topic**: the messages that belong to one piece of
work.

**Press New topic, under the message box, when your next message is about other work.** The Orchestrator then starts with
a short history, which costs less and does not mislead it. Go on in the topic when the message builds on what was just
done.

A line in the chat shows where the topic changes. Rename a topic with the pencil in **Recent** (top bar).

[![Who remembers what: one chat's two topics with the line New topic draws between them, and where earlier messages are kept - an API model sent the topic's history by KOLONİ, which compacts it; every other CLI started anew and sent it again; Copilot, Claude Code and Codex, run Native or as one session per agent, resuming their session from the topic's last answer](diagrams/topics.svg)](diagrams/topics.svg)

*Who remembers what, by topic and by kind of model.*

- **The Orchestrator** gets its own topic's messages. Of the chat's other topics it gets only the names, the last 20.
- **A sub-agent** sees only its own work. The Orchestrator can go on with an agent of an earlier answer, but never with one of
  another topic.
- **Claude Code, Codex and Copilot**, run **Native** or as **One session per agent**, go on in their own session and are
  sent only what is new. Another model, folder, permission level or setup starts a new session.
- **Every other model** is sent the topic's history in each answer. KOLONİ summarises the older part past **Summarise a
  long context at (%)** of the window, 75 by default. This holds for agy, for a CLI run **One run per model step**, and
  for Claude Code or Codex on a model server of your own.

!!! warning "A long session loses details"
    Near the end of its window a CLI replaces earlier messages with a summary of its own. A rule that must last belongs
    in **This project's rules** or in the project's `AGENTS.md`, not in a message.

??? note "Where a CLI's session is kept"
    On your own sign-in, the default, Claude Code's and Codex's sessions lie in your `~/.claude` or `~/.codex`. KOLONİ never
    removes them there; a new topic or a deleted chat only makes KOLONİ forget them
    ([more](models/setup-cli.md#sessions-in-your-own-folder)). Copilot's lie in KOLONİ's runtime folder. They are removed with
    a new session, a change of topic or the chat ([Data and privacy](security/privacy.md#where-your-data-is)). Where Copilot cannot go on in
    its session, it is sent the whole topic once more, and its record says so.

## History and Export

**History**, folded under the notes, holds **Recent decisions** and **Removed / replaced**.

**Export**, beside **Facts**, downloads the facts as `MEMORY.md`, each with its source and who wrote it. Notes are not in
it, and editing the file changes nothing here. For everything KOLONİ keeps, use **Export everything** under Settings ›
Your data ([Settings](settings.md)).

## Questions

**Why didn't an agent use a fact I approved?** Its task must name every word of the fact's subject, and the source must
be unchanged. Look at the fact's cell.

**How do I make agents always follow something?** Write it in **This project's rules** or **Your preferences**. Every
agent is told. A model can still overlook a rule: what must never happen belongs in [Permission
levels](use/permissions.md).

**Does memory leave my computer?** What an agent is given or finds goes to the provider of its model. Your own search
matches words on this computer and sends nothing.

??? note "What an older version left on the page"
    - Notes and suggestions signed "noted by KOLONİ's summariser" (before 0.2.0) are kept. You decide them as any other.
    - "flaky test: …" notes (before 0.2.1) stay. KOLONİ runs no tests now, so it writes none.
    - "said by you at a card, asking for changes" is a fact from your words on an old card.
    - "written with nobody watching" marks work of a trigger. Triggers are gone since 0.1.10. A chat with a trigger's
      answers keeps them as a topic of their own; **Write into … instead** sends your message there.

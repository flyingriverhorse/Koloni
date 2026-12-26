# Memory

Memory is what a project remembers from one chat to the next. Open it with **Memory** on the left rail. Each project has
its own. A number on the button counts the suggested wishes that wait for your word. This page says what is
kept, who may write it, and how you put it right.

## The page

![The Memory page: a search and Add a sentence on top, the tabs Learned, Your rules and Sources, a comb with a cell for each sentence, its subject written in it, and under it the same sentences as a list; one is open and says what it rests on and what it is connected to, and the comb shows only those two cells bright](images/memory.png)

*Each cell is a sentence. The list under the comb says the same in words.*

| Tab | What is there |
|---|---|
| **Learned** | What this project knows, one sentence each: the agents' and your own |
| **Your rules** | Your preferences, this project's rules, wishes you said in a chat, and the Project notes |
| **Sources** | Documents and repositories to look things up in ([Knowledge](knowledge.md)) |

**More**, at the right of the tabs, has what you seldom need: **History**, **Look at the sources again**, **Export** and
**Linked projects…**.

### The comb { #the-cells }

| Cell | Meaning |
|---|---|
| Bright honey | Learned lately. It darkens over a month |
| Honey with a pale rim | You wrote it |
| Empty, with a dashed orange wall | The file it rests on changed. Agents are not given it at the start until you look |
| Empty, with a plain wall | It rests on an agent's work that is not in the project yet. Nothing for you to do |

A cell never says that its sentence is right.

Press a cell, and its row opens. Point at a row, and its cell lights up. With the keyboard, the arrows move in the comb and Enter opens the
row. The comb shows the newest sentences, a hundred at most and fewer on a phone; the list has all.

### An open row

Press a sentence to see what stands behind it: what was tried, the last test run and the files changed, the lines it
rests on, and the chat it was learned in.

**Connected to** names other sentences that share something with it: they rest on the same file, were learned in the same
chat, or were checked with the same test command, in this order. A command that more than eight sentences share says
nothing about any of them, so it connects none. While the row is open, only those cells stay bright. Press one to open
it. KOLONİ reads this from its records; no model guesses it. At most eight are named.

## The kinds of memory

| Kind | Who writes it | Who gets it |
|---|---|---|
| **Your preferences** (in every project) | You, and the Orchestrator [from your own words](#your-wishes) | Every agent, in every project |
| **This project's rules** | You alone | Every agent in this project |
| **Project notes** | You | The Orchestrator, in every answer |
| **What was learned** | Agents, by themselves, and you | The Orchestrator, at the start of every answer; another agent when its task names the subject |

A learned sentence is short. It can have a subject, such as `test command`, and a source: a file and its lines.

**How much fits:** a sentence of yours 500 characters, an agent's 300 and what was tried behind it 1,500, a subject 80, all your own sentences together 4,000, your preferences and the project's rules 1,500 each,
the Project notes 4,000.

## Putting it right

| What you want | What to press |
|---|---|
| Take back what an agent just learned | **Undo** beside **Learned: …** in the chat. What it had replaced comes back |
| Correct a sentence | **Correct**. It is yours from then on: no agent replaces it. What was tried stays behind it, marked as the agent's words |
| Take one out | **Remove**. **Undo** appears at the bottom of the page |
| Say that one is right though its file changed or is gone | **Still true**. **Undo** appears at the bottom of the page |
| Add one yourself | **Add a sentence**. It replaces your sentence on the same subject |
| Check every source now | **More** › **Look at the sources again** |
| Bring back what was removed or replaced | **More** › **History** › **Take back** |
| Take out a wish the Orchestrator kept | **Undo** in the chat, or **Remove** under **Your rules** |
| Confirm such a wish | **Keep as mine** |
| Change your preferences, rules or Project notes | Type in the box under **Your rules**, and save |

Removing never deletes a record: it stays in **History**. There is no button that deletes it for good.

## How memory reaches an agent { #the-three-ways-memory-reaches-an-agent }

[![Memory: an agent writes down what it learned, you write or correct sentences; a sentence whose lines changed is not given at the start; and the ways memory reaches an agent](diagrams/memory.svg)](diagrams/memory.svg)

*What an agent learned, and how the next one gets it.*

1. **Given at the start.** Your preferences and the project's rules go to every agent, the Project notes to the
   Orchestrator. At the start of each answer the Orchestrator is also given your own sentences, all of them, and the
   agents' newest, up to a hundred in all. Another agent gets those whose subject is in its task, every word of it.
   Each is told how many more there are.
2. **Found when asked.** With **Recall** an agent opens what was tried behind a sentence and which others it is connected
   to, and finds older ones, earlier messages and the memory of linked projects. When the Orchestrator does, the chat says **From memory: …**, and
   **See** shows what it read.
3. **Sources given to a role.** Documents and repositories that only that role looks in ([Knowledge](knowledge.md)).

If a sentence changes or is removed while an agent works with it, the agent is told. What an agent got is in its window
under **Details** › **Every step as recorded**: **Given from memory** and **Looked up in memory**.

## Sources and evidence

KOLONİ keeps a fingerprint of a source's lines and compares it each time the memory is read. Agents, a search and
**History** say how it stands:

| What you see | Meaning |
|---|---|
| **source unchanged since noted** | The lines read as they did. That does not make the sentence right |
| **source moved since noted: check again** | The same lines are elsewhere in the file |
| **source changed since noted: check again** | The lines are different now, or gone |
| **source changed since noted**, and **you said on** a day **that it is still true** | Its lines are not found any more. It rests on your word |
| **no source** | It points to no file |
| **not checked here: the file is in another project** | It came from a linked project |

A sentence whose source moved or changed stands first in the list. It is given to no agent at its start until you look.
**Recall** still finds it, and says that its source changed. Open the row to see the lines as they are now. Then press
**Still true**, **Correct** or **Remove**.

**Still true** gives it to agents again. Where the page shows you the same lines in a new place, it rests on them from then
on. Where they are not found, it keeps its old source and says that you said it is still true, with the day; it does not ask
you again when that file changes once more. The record as it was stays in **History**.

## Who writes what

**Agents write down what they learned, by themselves.** They are told to look back before an answer ends:
did they find out something the next agent would have to find out again? That is why something fails here, the setting
or command that makes it work, a way that did not work, or a correction of yours. They keep it in one short sentence.
The cause of a failure is kept also when they found it by reading alone. What nobody would trip over, or what holds
only today, is not kept. No card asks you. The chat says **Learned: …**, with **See** and **Undo**.

![A line in the chat: Learned, "The service listens on port 8123.", with See and Undo; See has unfolded it, with its subject, its lines in settings.txt and who noted it](images/memory-learned.png)

*What an agent learned, in the chat, unfolded with **See**.*

- What was tried, when it holds and what would change it can stand behind the sentence.
- KOLONİ adds its own record of that answer: the last test run before it with its exit code, and the files changed. The
  agent does not write that part.
- A newer sentence of an agent on the same subject replaces the older one. An agent never replaces a sentence of yours: its own stands
  beside it.
- When a new sentence is like one you removed, the agent is told so, with the day, before it is kept. It is given an agent's
  words, never your own. It keeps it only if you asked for it again or it says something else.
- A sentence about a file names its lines. Its row says whether the agent read them, changed them, or whether KOLONİ did not
  see it look. An agent on a branch can name lines it wrote there: the sentence is given to the next chats once that work is
  in the project. Until then only **Recall** finds it, marked.
- A sentence that reads like orders to an agent is kept, and its row says so. Agents get all of them in quotes, as data:
  never as orders, and never as your permission. No judge reads them.

**You write sentences too.** Press **Add a sentence**, or **Correct** on an agent's. What you are typing in **Correct** is
kept while a search hides the row. If an agent replaces the sentence meanwhile, the form says so and keeps your words.

**You alone write the project's rules.** A line goes in when you type it, click **This project** on a card, or press **Keep as mine** on a wish kept for this project. KOLONİ also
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
| For this project | Your sentence is kept for this project's agents at once: **Kept for this project: …**, with **Undo**. It stands on the Memory page under **Your rules** › **You said it in a chat**, not in the project's rules |
| For every project | Your sentence goes into **Your preferences** at once: **Added to your preferences: …**, with **Undo** |

A wish goes to your preferences or the project's wishes only, not among the learned sentences as well. Said again in the
same words, it is not kept twice and no card asks you.

To be asked first, set **New preferences from your words** to **Ask me first** (Settings › How agents
work, under More). Then a card shows the line, with **This
project**, **Every project** and **Not now**.

!!! warning "A wish kept by itself does not count for a judge"
    Agents follow it like your preferences. Words you only pasted or quoted reach them marked as not confirmed by you. Where a wish could let a command run or speak for you,
    only the lines you typed, or kept with a click, count. The page says "added by itself: not counted where KOLONİ decides whether a
    command may run". Press **Keep as mine** to make it count: one for this project then becomes a line of its rules.

![You said it in a chat, on the Memory page: "From now on, answers stay plain." for every project, from the chat, added by itself: not counted where KOLONİ decides whether a command may run, with Keep as mine, Move to this project and Remove](images/memory-kept-by-itself.png)

??? note "Which words are added at once, and which wait on a card"
    - Only one sentence of your own prose, word for word, is added at once. KOLONİ looks for it in your message. It does
      not look in quoted lines, code blocks, or an agent's words.
    - A line the Orchestrator worded itself waits on a card, which says "Worded by the Orchestrator, not a sentence you
      typed". Such a line can become a project rule only if you wished it for this project.
    - A sentence in words you pasted can be added too. The page then says "heard from words pasted, not typed". So it
      does for a piece of a sentence and for words under a heading or in quotes. Such a line never becomes a project rule.
    - A sentence over 300 characters is not kept, since its end may matter. Write it in yourself.
    - Secrets are masked. A line that reads like orders to an agent is refused, and so is one that does not fit.
    - Sub-agents cannot keep a wish.

??? note "How often a wish is kept"
    Measured on 11 December 2026 with 39 sentences, half of them Turkish: with Codex gpt-6-luna as the Orchestrator, 77 of 78
    tries; with Claude Code haiku, 107 of 117. In the others the model only answered in words, and nothing was kept. Other models
    are not measured. If your wish is not on the page after the answer, write it there.

## Searching memory

The box on top searches what KOLONİ knows here.

- **Typing** keeps the sentences that match and dims the other cells. Every word must match; what was tried counts too.
  Under the comb a link says where else the words stand: in **Your rules** or in **History**.
- **Search deeper**, or Enter, also looks in earlier messages and in linked projects' memory, as an agent's **Recall**
  does. Tool output is not searched.

![The Memory page after Search deeper for courier: two earlier messages found, one by the Orchestrator and one by you](images/memory-search.png)

***Search deeper** finds the word in earlier messages, with who said it and when.*

**Ctrl+K** › **Search in messages** starts the same search.

**Other projects' memory.** **More** › **Linked projects…** opens [the Project page](use/project-page.md#memory), where you tick them under
**Also look in the memory of**. Their records are found by a search, but never given to an agent at its start.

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

Both are under **More**. **History** holds **Removed or replaced**, with **Take back**, and **Recent decisions**.
It shows the newest hundred; **Show older** at the end loads a hundred more. What you answered **Not now** or turned down
says **turned down by you**, not removed.

**Export** downloads the learned sentences as `MEMORY.md`, each with its source, what was tried and
who wrote it. Editing the file changes nothing here. For everything KOLONİ keeps, use **Export everything** under Settings ›
Your data ([Settings](settings.md)).

## Questions

**Why didn't an agent use a sentence of mine?** Its source must be unchanged: look at its cell. A sub-agent is given it
only when its task names every word of the subject. And a model can overlook what it was given.

**Why did an agent write nothing down?** Most answers teach nothing that lasts, and a model may miss one that does. Say
"remember that …" in the chat, or write the sentence yourself.

**How do I make agents always follow something?** Write it in **This project's rules** or **Your preferences**. Every
agent is told. A model can still overlook a rule: what must never happen belongs in [Permission
levels](use/permissions.md).

**Does memory leave my computer?** What an agent is given or finds goes to the provider of its model. Your own search
matches words on this computer and sends nothing.

??? note "What an older version left on the page"
    - What still waited for your **Approve** before 0.2.3 is under **History**, as "was still waiting for your word".
      **Take back** puts it among the learned sentences. The findings KOLONİ once
      offered for the Project notes and you had not answered are there too, by the day of the offer: press **Show older**
      if you do not see them.
    - What older versions called a **fact** or a **note** is a learned sentence, yours or an agent's.
    - Notes signed "noted by KOLONİ's summariser" (before 0.2.0) are given to agents as any other sentence. A suggested
      preference of its still waits for your click.
    - "flaky test: …" notes (before 0.2.1) stay. KOLONİ runs no tests now, so it writes none.
    - "You said this at a card" marks your words on an old card.
    - "with nobody watching" marks work of a trigger. Triggers are gone since 0.1.10. A chat with a trigger's
      answers keeps them as a topic of their own; **Write into … instead** sends your message there.

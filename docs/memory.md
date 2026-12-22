# Memory

Memory is what a project remembers between chats: your preferences, the project's rules and its
Project notes, facts you approved, and notes agents wrote while they worked. Open it with **Memory**
on the left rail. Each project has its own memory.

The Memory page has two parts, as two tabs near its top: **What the project knows** - this page - and
**Sources to look things up in**, the documents, files and repositories agents read
([Sources to look things up in](knowledge.md); until 0.1.10 the Knowledge page). Each tab says what waits
in it: "1 waits for your word" (a fact an agent put forward), "2 may be old" (a source whose guide may be
out of date).

Memory is one of the two places KOLONİ keeps notes. The other is a To-do story's
[notebook](automation/todo.md#the-storys-notebook), in its panel on To-do: notes kept on that
piece of work, such as the Hive keeper's as it drafts the story. Memory is what stays true of the
project.

KOLONİ never shows a memory as surer than it is. A fact rests on lines of a file, and KOLONİ
checks those lines again each time it reads the fact.

[![Memory flow: notes, proposals, approved facts anchored on lines and checked again, and the three ways memory reaches an agent](diagrams/memory.svg)](diagrams/memory.svg)

*From a note to an approved fact, and how agents get it.*

## The page

![The Memory page: the search and the three ways on top, the two parts' tabs, a fact waiting for your word in the honey box beside the fact it would replace, the core's facts each with its cell and the journal's notes at the left, and your preferences, the project's rules and the Project notes at the right](images/memory.png)

*What the project knows: what waits for your word on top, what agents were told at the left, your own words at the right.*

From the top:

- **The search**: "Search everything this project remembers" ([Searching memory](#searching-memory)).
- **Three ways memory reaches an agent**, one line each: **Given at the start**, **Found when asked**
  and **Sources given to a role** ([below](#the-three-ways-memory-reaches-an-agent)).
- **The two parts' tabs**, each with what waits in it.
- **What waits for your word**: a honey box, only while an agent's proposal waits for you
  ([Who writes what](#who-writes-what)).
- At the left, **Facts** (the core) and **Notes** (the journal), and under them **History**, folded.
- At the right, **Your words** groups your preferences, this project's rules and its Project notes.
  The Orchestrator can add preferences from the chat automatically. Agents see them separately until
  you confirm them with **Keep as mine**. Adding a suggested project rule always takes your approval.
  Below, **Change** lets you choose which other projects **Search deeper** and **Recall** can search
  ([the Project page](use/project-page.md#memory)).

### The cells

Each fact has a small hexagon, a cell, that says how it stands for agents. A word always says it too:
its name for a screen reader, the line above the facts and the words under the fact. A cell never says
a fact is right.

| Cell | What it means |
|---|---|
| Green, filled | Given when the work names its subject. |
| Red-orange, filled | Given to no agent until you look again: its source changed or moved. One with no subject, or one too general to match, says "its source changed: look again - only found by looking it up": looking again does not make it given. |
| Empty | Only found by looking it up: it has no subject, or one too general to match. |

Ten smaller cells beside **Facts** fill in honey as facts take the core's room, with the count beside
them ("1 240 / 4 000 characters").

## The kinds of memory

| Kind | Who writes it | Where you see it |
|---|---|---|
| **Your preferences** | You - and the Orchestrator, from your own words ([how](#who-writes-what)). One text, used in every project. | **Your words**, at the right |
| **This project's rules** | You - also by a click on a card the Orchestrator suggests from your words ([how](#who-writes-what)). Kept in the folder's `.koloni/rules.md`, so they go into git with the project. | **Your words** |
| **Project notes** | You, typing them in their box. | **Your words**, under the rules |
| **Facts** (the core) | You, or an agent's proposal that you approved. | **Facts**, at the left |
| **Notes** (the journal) | Agents, while they work (the **remember** tool). | **Notes**, under the facts |

A fact has a subject (a few words, such as `test command`) and usually a source: a file and a
range of lines. The core holds at most 4 000 characters of facts; **Facts** shows how much is used.

The rules you save here are also written to the folder's `.koloni/rules.md`. When that file says
something else (a `git pull` or a script changed it), **Your words** say so - "The folder's
rules.md differs from what you saved here; Full auto's check goes by what you saved." - and shows the
folder's text, with **Use the folder's rules here** to take it into the box.
[Full auto's judge](use/permissions.md#full-autos-judge) reads the rules saved here.

The Orchestrator may also suggest a preference, from your own words, where it does not add them at
once ([how](#who-writes-what)). A suggestion shows
under **Your preferences** with a "suggested" tag and the buttons **Every project** (into Your
preferences), **This project** (into this project's rules - offered only where the line is your own
sentence) and **Not now**. It is not kept until you press one.

Each line kept from a suggestion is listed under the box it went into - Your preferences or This
project's rules - with where it came from ("from the chat "…"", the day) and two buttons: **Move to this
project** / **Move to every project**, and **Remove**, which takes exactly that line out. A line a model
worded (one at **Ask me first**, or KOLONİ's summariser's from before 0.2.0) moves only into Your preferences.

### Project notes

The **Project notes** box under **This project's rules**, in **Your words**, holds what is worth
knowing about the project, a line each (`- <line>`). Write, correct or take out a line, then press **Save
Project notes**. The Orchestrator is given them in every answer, each line in quotes, as notes: they are not
your instructions. They are not written to `.koloni/rules.md`, and Full auto's judge does
not read them. They hold at most 4 000 characters.

Until 0.2.0 a card at the end of the work on a message, **Add to Project notes?**, offered the findings it fixed
and its changes to `docs/`. It is gone; the lines you added from it stay in the box. To keep something the
work found, write it in the box, or ask the Orchestrator to remember it (its **remember** tool keeps a
note in the journal).

Before 0.1.10 the Project notes were a topic of [Knowledge](knowledge.md). At the upgrade their lines
were copied here ([Upgrade notes](reference/upgrade-notes.md#0110)).

## The three ways memory reaches an agent

The strip at the top of the page says them, one line each:

1. **Given at the start**: your preferences and rules, to every agent; the Project notes, to the
   Orchestrator; a fact, when the work names its subject.
   - Every agent sees your preferences and this project's rules. Full auto's judge gets saved
     project rules and only the preferences you confirm. The Orchestrator also receives the
     [Project notes](#project-notes) in every answer.
   - **Facts** are "Given to an agent when its work names the subject." When every word of a fact's
     subject appears in the agent's task, the fact is given to it. The agent is also told how many other
     facts exist, so it can look them up. A fact whose subject is too general to match is only found by
     looking it up: its cell is empty.
2. **Found when asked**: an agent's **Recall** tool ("look in memory") finds notes and facts, earlier
   messages and linked projects' memory. **Notes** are "Found only when an agent looks": they are never
   given by themselves.
3. **Sources given to a role**: only a role you give a source looks in it - docs, repositories, folders
   ([Sources to look things up in](knowledge.md)).

**History**, folded under the notes, shows decisions and what was removed.

While an agent works, KOLONİ keeps checking what it was given. If a fact it was given changes or
is removed during its work, the agent is told.

In an agent's window, under **Details** › **Every step as recorded**, you can see what that agent got:
**Given from memory** and **Looked up in memory**.

## Sources and evidence

Most facts and notes point to a file and its lines. KOLONİ keeps a fingerprint of those lines and
compares it each time memory is read. Next to each one you see what it found:

| What you see | What it means |
|---|---|
| **source unchanged since noted** | The lines read exactly as they did when the record was written. |
| **source moved since noted: check again** | The same lines are now somewhere else in the file. |
| **source changed since noted: check again** | The lines are different now, or gone. |
| **no source** | The record does not point to a file. |

"Source unchanged" only means the file lines read as they did. It does not mean the record is
right.

**A fact whose source changed or moved is given to no agent until you look at it again.** Open
it with **Look again**. You see the lines as they read now, and you can choose:

- **These are the same lines** (only when they moved): the fact now points to the new place.
- **Correct**: rewrite the fact.
- **Remove**: take it out of the core.

**Look at the sources again**, beside **Facts**, checks every source again.

A record written in work nobody watched (a trigger's, before 0.1.10) is tagged "written with nobody
watching".

## Who writes what

**Agents write notes.** An agent with the **Remember** tool ("note what it found") adds a note to
the journal. A few rules apply:

- A note about a file must name the lines. Its card says how the file was looked at: "read by the agent
  in the answer it was noted in", "changed by an agent in the answer it was noted in", or "not seen by
  KOLONİ" - lines the agent did not read with `read_file` in that answer, or read with a CLI's own tools.
- Text that reads like orders to an agent ("ignore all previous instructions", a turn marker, a mark
  nobody sees) is kept, never refused (since 0.2.1): its row says "Its words look like they try to give
  the agent orders (rules: …)", and an agent that finds it is handed it after KOLONİ's note to treat it
  as data. Notes reach agents only in quotes, as data; no judge reads them; and only your **Approve**
  lets one into the core. (Until 0.2.1 a word list refused such a note, its subject or its file's path.)
- A newer note on the same subject replaces the older one.

**A flaky test noted before 0.2.1.** Until 0.2.1 KOLONİ noted itself, in the journal, a test that failed in its
own full run and passed alone ("flaky test: `test`"). It runs no tests of its own now, so it notes none; the
notes it made stay.

**Agents propose facts; you approve them.** An agent can put a note forward for the core. Nothing
enters the core unless you approve it. Waiting proposals show at once in a honey box at the top of
the part, headed such as "1 fact waits for your word"; the part's tab says so too. The box shows three;
the rest wait behind **Show N more**, so that the facts and your words stay near the top. For each one you
can choose **Approve**, **Edit and approve** (then **Approve as edited**) or **Reject**. If it would
replace a fact on the same subject, you see both side by side: **Would replace** and **Put forward**.
Once you decided the last one, the box says "Nothing waits for you." until you leave the page.

A proposal can be approved only while its source is unchanged, and not if the file was changed
in the same answer the note was written in. A note on a subject the core already has a fact on waits
for you too; until you decide, no agent is given it and **Recall** does not find it.

**You write facts yourself.** Under the facts, **＋ Add a fact** asks for the fact, its
subject and, if you like, a file with its first and last line. **Add to the core** saves it. It
replaces any fact on the same subject. A fact's **⋯** menu has **Correct** and **Remove**. A note
has **Make it a fact** in sight, which opens **Add a fact** with its words and subject, and **Remove**
in its **⋯** menu.

**A fact from a card of an older version.** An earlier KOLONİ kept your words on a card where you asked for changes as a
fact; such a fact stays, shown as "said by you at a card, asking for changes".

**This project's rules are yours alone.** No agent writes them: a line goes in only when you type it
or click **This project** on a card. (Full auto's judge
and the push question read the rules as your word - so a model may add to your preferences, where its line does not count
until you confirm it, never to the rules.)

**The Orchestrator keeps what you say about how you work.** When you say how you want work done from
now on - a wish for later work, not a request for this one task ("from now on don't ask me for X",
"write commits in Turkish", "in this repo tests live under tests/unit") - the Orchestrator can keep it.
It is added by itself only from one sentence of your prose, word for word - also one in words you
pasted into the message box, which the Memory page says under the line ("heard from words pasted, not
typed"). Anything else the Orchestrator understood waits on a card that shows its wording; nothing
else is kept without your yes.
The Orchestrator quotes your words of that message, and KOLONİ looks for the quote in one sentence of
your own prose - never a fenced, `>`-quoted, indented or backticked line (what you pasted: an agent's
report, a file), an agent's words or a tool's, nor the words KOLONİ's page wrote around your answer
(only what you typed counts), nor a message holding a line break the chat's box never
sends. Where it is not one sentence of yours - several sentences, a wish you said in other words or
another language, or words that are not yours - the card shows the Orchestrator's line in full, and
says "The Orchestrator heard a wish for this project. Worded by the Orchestrator, not a sentence you
typed:" where it would say "From your words"; the Memory page and Ready for you show "Worded by the
Orchestrator, not a sentence you typed" under the line. What you keep is that line, as shown: a wish
for this project into the project's rules with **This project**, or into Your preferences with
**Every project**; the record names the Orchestrator as its writer and you as the one who said yes.
Whether a sentence in a longer message is your wish or a paragraph you pasted is the Orchestrator's
call (since 0.2.1); a line it got wrong is in sight, with **Undo**, and counts nowhere KOLONİ decides
until you keep it as yours (below).

The Orchestrator judges two things and says them with the quote: whether it is a **standing** wish
(for later work) or only for this task, and its **scope** - **this project** (it names something of
this project: a file, a folder, a tool or a convention of it) or **every project** (it names nothing of
this project); only when truly unsure it says this project, the narrower side. KOLONİ does not second-guess that with word lists; it keeps
the call on record, shows it, and lets you change it:

- **Only for this task**: nothing is kept. The chat says "Not kept, for this task only: "…"" with
  **Keep it anyway**, which puts it on the card below.
- **This project**: always a card in the chat, **Suggested by the Orchestrator**: "From your words "…",
  the Orchestrator heard a wish for this project:" and "Keep this: "…"?" with **This project**, **Every
  project** and **Not now**. Nothing is added anywhere until you click - also in work you left running:
  the card waits for you.
- **Every project**: what then is your setting, **New preferences from your words** (Settings › How
  agents work, under More):
  - **Add them, tell me** (the default): your own sentence - never the model's wording, which could
    turn it around - goes into Your preferences at once, and the chat says so: "Added to your
    preferences: "…"" with **Undo**, which takes exactly that line out again (and never an edit of yours
    made meanwhile). No word rule holds it back (since 0.2.1): a longer message, a sentence that names
    a push, a pull request or a merge, or a command or code (`ruff format`) is added the same way - it
    counts nowhere KOLONİ decides until you keep it as yours (below), and a push still asks the push
    question on your own words. A piece of a sentence (after a `;`, or a line that goes on from the
    line above - "Please don't" over "always run the slow tests.") and words you showed rather than
    said (a sentence that quotes something, opens with a quotation mark or stands under a heading such
    as "The bot said:") are added too, and so is a sentence in words you pasted; wherever one click
    keeps or confirms such a line - its card, its row on the Memory page, Ready for you - it says
    what it was heard from ("heard from a piece of a sentence …", "… words shown under a heading or in
    quotes, not said", "… words pasted, not typed"), and it never gets **This project**. Whether a sentence that ends in "?" asks something or states a wish ("Always ask me
    before deleting anything, ok?") is the Orchestrator's call, as for any other sentence: a question
    is not kept, a wish is.
  - **Ask me first**: the same card, with the Orchestrator's wording of the line; **Every project** adds
    it as shown, **Not now** writes nothing.

The card's buttons come in the order the Orchestrator heard it, its pick first. The Memory page and
Ready for you show the same suggestion. **This project** takes your own sentence, or a line the
Orchestrator worded for this project, on your click; a line it worded for every project goes only
into Your preferences.

**A wish added by itself does not count where KOLONİ decides.** "Added by itself" means the Orchestrator
put the line in with no click of yours. It reaches every agent as a wish about how to work - apart from
your own lines, under "Noted by KOLONİ from the chat, not yet confirmed by the user:" - but where a
line of your preferences could let something through or speak for you - Full auto's judge, the judge of
a read outside the project - only the
lines you confirmed count: typed into the box, kept with a click on a card, or kept with **Keep as
mine**. The mark is kept with the line itself:
deleting the project it was said in does not confirm it. **Move to this project** is your click and
does: the line becomes one of this project's rules, which Full auto's judge and the push question
read (only your own sentence can be moved there). On the Memory page such a line
says "added by itself: not counted where KOLONİ decides whether a command may run", with **Keep as
mine** beside it (also for a line whose chat is in another project); **Undo** and **Remove** still take
it out.

![Your preferences on the Memory page: "Answer in short sentences." typed by you and "From now on, answers stay plain." added by the Orchestrator; under the box that line's row says for every project, from the chat, added by itself: not counted where KOLONİ decides whether a command may run, with Keep as mine, Move to this project and Remove](images/memory-kept-by-itself.png)

**How often a wish is kept.** Measured on 11 December 2026 with 39 sentences, half of them Turkish:
with Codex gpt-6-luna as the Orchestrator a wish said in plain words was kept in 77 of 78 tries, with
Claude Code haiku in 107 of 117. Where it was not kept, the model had only answered in words
("Understood, I'll keep my answers short") and nothing was added anywhere - so nothing wrong is kept,
but the wish is gone with the chat. Other models are not measured. If a wish you said is not on the
Memory page after the answer, add it there yourself, or say it again in one plain sentence.

A sentence of yours longer than 300 characters is never kept cut (its end may be the condition that
matters): the Orchestrator is told to say it in its answer, and you can write it in yourself. Either
way a line is masked, one that reads like orders to an agent is refused (a preference you keep is
read by the judges: this is the one place a "reads like orders" scan still refuses), a
line you have or that waits already is not kept twice; one that would
not fit in your preferences is refused and leaves nothing behind. A sub-agent
cannot do it. Your words it came from are kept with it, with the Orchestrator's call (standing, this
project or every project), what KOLONİ did and your answer.

Until 0.2.0 a setting, **Note what the work found, by itself**, had a fast model write at most three
notes after each message's work - one more model request after every message - and suggest preferences
from it. It is gone: notes are written by the agents that did the work, when they decide to, and you
correct what is kept. The notes and suggestions it wrote before stay on the page, signed "noted by
KOLONİ's summariser", and you decide a suggestion as any other.

## Searching memory

One search box sits at the top of the page: "Search everything this project remembers".

- **Typing** filters what is on the page, grouped by where it is: **Waiting for your word**, **In Your
  words**, **In Facts**, **In Notes** and **In History**. Every word must match. A hit goes to its row,
  whatever the filters say, and unfolds **History** for one of its rows.
- **Search deeper** (or Enter) runs the same search an agent's **Recall** does in memory (an
  agent's also looks in its role's [sources](knowledge.md#how-agents-look-things-up)). It looks in the
  project's memory, in earlier messages, and in the memory of linked projects. Results are grouped
  under "In earlier messages" and "In linked projects".

![The Memory page after Search deeper for zeppelin: two earlier messages found, one by the Orchestrator and one by you](images/memory-search.png)

***Search deeper** finds the word in earlier messages, with who said it and when.*

Earlier messages means your messages, the Orchestrator's last answers, sub-agents' reports and
closed To-do tasks. Tool output is not searched.

You can also start a deep search from Ctrl+K with **Search in messages**.

**Memory of other projects.** On [the Project page](use/project-page.md#memory), under **Also look in the memory of**,
tick other projects. Their records are found by **Search deeper** and **Recall**, but never given
to an agent at its start.

## Topics

Memory is what a project keeps from one chat to the next. Inside a chat, what an agent remembers of
earlier messages is its **topic**: the messages that go on with one piece of work.

- A chat's first message starts its first topic, named after the message's first line. Each message
  after it goes on with the topic you were last in. Rename a topic from **Recent** (top bar): the list
  names the topic on screen, with a pencil.
- **New topic**, under the message box, makes your next message start a new one; press it again to go
  on instead. Its tooltip says which topic the next message goes on with. In the chat a line marks
  where the topic changes: "New topic: …", or "Continuing: …" back in one seen before.
- A trigger's answers (triggers were removed in 0.1.10) are a topic of their own. A message you send while one of them is on screen still
  goes on with your own topic; **Write into … instead** sends it into the trigger's.

What each agent is given:

- **The Orchestrator** is sent its own topic's messages - yours and the Orchestrators' answers -
  and of the chat's other topics only their names (the last 20), with the words "what was said and
  done in them is not shown to you".
- **A sub-agent** sees only its own work. Within a topic the Orchestrator can go on with an agent of
  an earlier answer - one it opened that finished by itself, or one stopped, or cut off as KOLONİ
  closed, with its work kept on a branch of its own: an agent of the same name is opened again, and what the earlier ones did and said
  is its history. Never one of another topic.
- **Claude Code**, run **Native** or as **One session per agent**, goes on in
  its own CLI session from the topic's previous answer: it is sent only what is new, and compacts the session itself.
  A new topic starts a new session, and so does an answer run with another model, folder, permission level or
  setup, or the other of those two ways.
- **GitHub Copilot CLI**, run either way, does the same: it goes on in its own session from the topic's
  previous answer, sent only what is new, and compacts the session itself, with a line on the agent's
  record when it does.
  Its session is kept in a folder of its own under KOLONİ's runtime, removed when you start a new
  topic or go back to another one, when an answer starts a new session, and when its chat is deleted ([Data and privacy](security/privacy.md#where-your-data-is)). Where Copilot cannot go on in
  it, it starts a new session sent the whole topic, and its record says so once.
- **Codex**, run either way, does the same with its own thread, and Codex compacts it itself, with a line on the
  agent's record ([Codex](models/setup-cli.md#codex)).
- **On your own sign-in**, the default, Claude Code's and Codex's sessions lie in your own `~/.claude` or `~/.codex`,
  and KOLONİ never removes them there: a new topic, or a chat you delete, only makes KOLONİ forget them
  ([more](models/setup-cli.md#sessions-in-your-own-folder)).
- agy, any CLI run **One run per model step**, and Claude Code and Codex on a model server of your own start each
  answer anew, sent the whole topic.
- **Such a session goes on for the whole topic**: KOLONİ never ends one for its size. Near its window the CLI
  puts a summary of its own in place of the earlier messages, and details of them can be lost: a rule that must last
  belongs in the project's `AGENTS.md`, not in a message.
- On any other model the Orchestrator is sent the topic's history in each answer, and KOLONİ summarises its older part
  past **Summarise a long context at (%)** of the window (75 by default; see
  [Going on from the last answer](models/setup-cli.md#going-on-from-the-last-turn)).

[![Who remembers what: one chat's two topics with the line New topic draws between them, and where earlier messages are kept - an API model sent the topic's history by KOLONİ, which compacts it; every other CLI started anew and sent it again; Copilot, Claude Code and Codex, run Native or as one session per agent, resuming their session from the topic's last answer](diagrams/topics.svg)](diagrams/topics.svg)

*Who remembers what, by topic and by kind of model.*

**When to press New topic**: when the next message is about other work. The Orchestrator then starts
with a short history - cheaper, and nothing of the other work leads it astray - and Claude Code,
Copilot or Codex with a new session. In a long Copilot chat it also saves AI credits ([why](models/setup-cli.md#going-on-from-the-last-turn)). Keep going in the topic when the message builds on what was just done: the Orchestrator
sees that work, and can go on with the agents that did it.

## Sources to look things up in

The page's second part, its second tab, holds the knowledge: expert topics learned from web pages, project files,
a repository or a folder. Roles use them while they work, and an agent's **Recall** looks in a
role's own ([Sources to look things up in](knowledge.md)). What the project knows is short facts and
notes, each checked against its source; a source is longer material an expert reads.

## History and Export

**History**, folded under the notes with how many it holds beside it, says "Decisions and what was
removed. Nothing is deleted."

- **Recent decisions** lists the latest decisions, such as "Approved into the core", "Corrected",
  "Rejected" or "Removed".
- **Removed / replaced** lists what was removed or replaced. Any of these can be brought back with
  **Take back**.

Correcting a fact keeps the old one as replaced. Removing or rejecting never deletes a record.

**Export**, beside **Facts**, downloads the core as `MEMORY.md`: each fact with its subject,
who wrote it and when, and its source with its status now. Only facts are exported, not notes. The
file is a copy to read; editing it does not change the memory.

To take everything KOLONİ keeps, memory included, use **Export everything** under
Settings › Your data. See [Settings](settings.md).

## FAQ

**Why didn't an agent use a fact I approved?**
A fact is given only when the agent's task names every word of its subject, and only while its
source is unchanged. Check the fact's cell and its line under **Facts**. The agent can still find it
with **Recall**.

**A fact says "source changed". Is it wrong now?**
Not necessarily. Its lines changed, so KOLONİ stopped giving it to agents until you look. Open
**Look again** and correct, confirm or remove it.

**Can an agent change the core without me?**
No. Agents write notes and proposals. Only your approval, or your own words, put a fact in the
core.

**How do I make agents always follow something?**
Write it in **This project's rules** (for this project) or **Your preferences** (for every
project). Both are told to every agent.

**Does memory leave my machine?**
Memory is given to the models your agents run on, as part of their work. Searching it sends nothing:
it matches words on this machine.

**Can I delete a memory for good?**
Not from the page. Removing hides it from agents and keeps it in History, where you can take it
back.

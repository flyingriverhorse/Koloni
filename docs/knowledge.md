# Sources to look things up in

Knowledge is "what agents can look things up in": documentation, files or a topic that KOLONİ reads
once and turns into a short guide. A role uses a knowledge only if you give it to the role. Since
0.1.10 it is the second part of the [Memory](memory.md) page: open **Memory** on the left rail and
press its second tab, **Sources to look things up in** (Ctrl+K: **Knowledge**). The tab says how many
sources may be old ("2 may be old"). Its first part, **What the project knows**, is the project's rules,
facts and notes.

## The sources part {#the-knowledge-page}

Each knowledge is a card, the cards side by side in a grid. A card's head has a small hexagon, a cell,
for how it stands, its topic and its first source. Under them it says when it was last read
(**Fresh:**), how much it spent (**Spent:**) and which model it learns with (**Learns with:**); then
**Used by:**, a tick for each role that uses it; then **Try it** and **Learn** (later **Learn more** or
**Learn again**), with what learning may cost beside it.

| Cell | What it means |
|---|---|
| Green, filled | Learned (for this project's code, scanned), and KOLONİ knows of no change since. That is all it says: KOLONİ looks at a project's files again each time, at a site or a topic only once a week and only with **Learn again weekly** on, and at a repository, a folder on this machine or this project's code not at all until you learn or scan again. |
| Honey, filled | Learning (or, for this project's code, scanning). |
| Red-orange, filled | May be old - its sources changed since it learned, a file it read changed or went, or its guide is a week old and **Learn again weekly** is on (**Fresh: old**, the reason on hover) - or its last learning failed. |
| Empty | Not learned yet. |

The cell's word is its name for a screen reader, and **Fresh:** says it too: never its colour alone.

![The Memory page's sources part: the Databricks and MLflow cards side by side, each with its cell, and This project's code and KOLONİ's own guide offered as dashed cards](images/knowledge.png)

*Memory's sources, with this project's code and KOLONİ's own guide offered as cards of their own.*

Click the topic to open the card: it goes across the row. Its tabs are **Guide**, **Pages**, **Not known
yet**, **Settings** and **Copy** (once it has a guide, where you have another project to copy it to; this project's
code has neither Not known yet nor Copy). **Try it** opens across the row too.

**Not known yet** lists what the guide could not answer: as a learning you clicked for ends, KOLONİ
asks it up to five questions made from its own headings. Its model ends each answer with two lines:
`SOURCE:` and the page and line that answer it (`SOURCE: pages/0001.md:12`, or a few lines,
`pages/0001.md:12-14`, at most 20; or `SOURCE: none`), then
`KNOWN: yes` or `KNOWN: no` - the guide's own word, not a reading of its phrases. An answer counts as
known only with `KNOWN: yes` and a `SOURCE` page and line that its kept pages really have (KOLONİ
checks they are there, not that the line holds the answer). `KNOWN: no`, `SOURCE: none`, a page or
line that is not there, or a missing or unclear line ("KNOWN: yes, mostly", "pages/0001.md, line 7")
lists it as not known yet; **Learn more** may cover it. A heading KOLONİ's own search finds nothing
for in its pages is listed too, without asking. The tab says "As its learning ended, KOLONİ found no
page and line of its documents that answers these:" over the list; "It answered every question
KOLONİ asked it, from its pages." where none is left; "Not measured yet." before a learning you
clicked for has ended. Since 0.1.14 a guide learned again may list other headings than before, as
its answers are now read by these two lines.

![A knowledge card opened on its Not known yet · 2 tab: As its learning ended, KOLONİ found no page and line of its documents that answers these:, and two of its guide's lines listed](images/knowledge-not-known.png)

## Adding knowledge

Press **+ Add knowledge**. Pick what it is:

| Kind | What it reads |
|---|---|
| **A docs site** | A web address. Only the pages under the path you give are read. |
| **Files here** | A folder or a file in this project. |
| **A repository** | A public GitHub repository's address: its code and its docs ([below](#a-repository)). |
| **A folder on this machine** | A folder outside this project, by its full path, read as a repository is ([below](#a-folder-on-this-machine)). |
| **Research a topic** | A topic to research on the web. |

Then:

- **Topic**: its name, at most 40 characters. "How agents and the canvas name it."
- The sources, one a line, at most 10.
- **Learn again weekly** (web sources only).
- **Agents may search the web when it has no answer**.
- **At most this much a learning (USD)**: 0.5 unless you change it. It holds only where the model's
  price is known. On a CLI or a plan the price is not known, so the caps below are what bound a
  learning.
- **Learn with**: the model that writes the guide. By default, the model of a role that uses it. If no
  role uses it and you pick no model, learning stops and says to choose one.
- Under **More**: **At most this many pages (a safety cap)**, 500 unless you change it. For a
  repository or a folder on this machine, also **At most this many code files a learning**, 100
  unless you change it; 0 writes no guide to its code.

Press **Add and learn**, or **Add without learning** to learn later.

What a learning spends counts toward KOLONİ's monthly budget (Usage shows it as "KOLONİ itself"). Over that
budget, **Learn** asks first, as a new message does: "Over this month's budget. Learn anyway?" Press **Go on anyway** or
**Cancel**.

## What learning does

KOLONİ reads every page under the sources, up to the page cap, and keeps their text in the project's
`.koloni/knowledge/` folder. A model then writes a guide: what the subject offers, ready functions,
short examples and pitfalls, each marked as official, from a single source, or unsure.

The pages read are other people's documents, so KOLONİ keeps them out of the project's git. The guide
itself is kept in the folder.

Web pages are read only from public addresses, following the site's `robots.txt`, and never from
another site the page redirects to. Reading stops after 10 minutes.

**Learning again** reads only what changed. If nothing changed, no model is asked.

**This project's code** is offered as a dashed card until you add it. "Free: KOLONİ reads the files
here, no model." Press **Scan the code**: it becomes a card like the others.

**Try it** asks a question as an agent would, and shows the answer.

## A repository

A repository is learned from three things:

- **Its docs**: its README and its other Markdown files, read for a guide as any source's pages are.
- **How the code works**: a second part of the guide, written by the model from its code files, the
  most central first: where a program starts (`main`, `cli`, `app`, `index`, `__init__`…), then the
  files most imported by others. Tests, vendored code and examples are left out. It says what the
  project does, its main flow, its modules, its key types and functions, and where to start reading.
- **A code map**, free: KOLONİ scans its Python, JavaScript and TypeScript files with no model, so
  agents can ask where a name is defined and who calls it, as for **This project's code**. The code
  guide is written from these files too.

On **Learn**, KOLONİ clones the repository into a temporary folder outside your project, and
deletes that folder once it has read it. Only its last commit on its default branch is fetched, over
https only, with no tags, submodules or Git LFS files. Nothing of it is run: no hooks, filters or
settings of the repository's, and none of your own git settings or credentials. Its files are
counted before they are written out: a repository of more than 50,000 files or 300 MB is refused,
and so is a clone where less than 2 GB is free (more, for a higher size limit). Both limits are
yours to change for every project, in **Settings › Memory and web** (under **More**): **Knowledge reads at most
(files)**, from 100 to 1,000,000, and **(MB)**, from 1 to 10,240. A learning keeps the limits it
started with. Cloning and reading together stop after 10 minutes.

What stays in your project is text, in the knowledge's folder `.koloni/knowledge/<topic>/`: its
guide, its pages, and its code under `code/`: the code map, and each code file the map read as
`code/files/<path>.md`, line for line. Test runners and builds look for code files, not `.md`
ones, so they do not pick these up unless set to read Markdown. Files under hidden folders (`.github/`, `.claude/` and the like) are not kept. The code map reads at
most 4 MB a file and 64 MB in all. Agents read the code there with `read_file`, at the file and
line **Recall** names; what they read there is marked as data, not instructions.

What the knowledge keeps is kept out of git, **Take in**, search and the list of changes.
A working copy links to it rather than copying it, so an agent there reads it too.

Each **Learn** clones the repository again and reads its docs, the code files already in the guide,
and then the next ones, up to the code-file cap. Learning stops at that cap, the page cap, the
reading time or the money limit, whichever comes first. The card shows **N of M code files in the
guide**, what stopped it, and **Learn more** while some are left. With nothing new and nothing
changed, a Learn asks no model.

Removing a repository's knowledge deletes its code and pages from the folder; its guide stays.
So does making it another kind of source. A knowledge cannot be changed while it learns.

Only GitHub repositories, `https://github.com/<owner>/<name>`, can be added for now.

## A folder on this machine

A folder that is not on GitHub, with git or without, is learned as a repository is: its docs, how
its code works and a free code map, the same caps and **Learn more**. Give its full path, as
`folder: C:\work\mylib`. It is its knowledge's only source.

On **Learn**, KOLONİ first counts the folder where it is, against the same limits as a repository
(50,000 files and 300 MB unless you change them in Settings); over one, the learning stops and keeps
nothing new. The count goes into no link or junction, no hidden folder (`.git`, `.github`,
`.vscode`…) and no dependency, build or cache folder, in any case (`node_modules`, `.venv`, `venv`,
`__pycache__`, `build`, `dist`, `target`, `.next`, `.tox`, `htmlcov` and the test and type-check
caches). Files that are in the cloud alone (OneDrive's, not on this disk) are skipped, not
downloaded. Then only the files it counted are read: one added after the count waits for the next
Learn.

Nothing is copied into your project but the same text a repository leaves, and nothing is ever
written into the folder. Nothing in it is run, not even git: its `.git` folder is not read.

Only you add one, on Memory's sources part: an agent cannot add or change a folder source, and its
expert never learns it by itself. A path is refused if it is not a full path, not a folder, a link
or a junction, a drive's root, your home folder or a folder holding it, a hidden folder of your home
(`.ssh`, `.claude`, `.config`…), its `AppData` (on a Mac, its `Library`), a folder named as secrets are (`.ssh`),
this copy of KOLONİ's folder or its `runtime/`, another KOLONİ's runtime or checkout (one with
`data/koloni.db`), or this project or a folder in it or around it (use **This project's code**, or
**Files here**, for those). It is checked again at each Learn.

## KOLONİ's own guide

**Add KOLONİ's own guide**, on a dashed card of its own until you press it, adds this guide as a
knowledge called **KOLONİ guide**. Its source is
`koloni-guide:`. KOLONİ reads only the Markdown pages of its own `docs/` folder and keeps them in the
project, as for any source. Its code, its `.env` and `runtime/` are never read, and agents read only
the kept pages, never KOLONİ's folder.

Adding it learns nothing, because learning costs model calls. Press **Learn** on its card when you
want it; the cost stands beside the button, as for any knowledge. An expert in it never learns it by
itself. Give it to a role, and a chat can then ask "what does Summarise a long context at do?" and be answered
from the guide.

To remove a knowledge, use the link on its **Settings** tab. "Its guide stays in the folder." A
repository's kept code and pages are deleted.

## Giving knowledge to a role

On the Agents page, open a role and its **Knowledge** tab. Switch a knowledge on, then choose:

- **Map**: "its guide, read when its work touches it". Any role can use Map.
- **Full**: "its whole guide at each step". Only for your own roles that only read. A role is Full in
  one knowledge of a project: choosing Full for another of the same project turns the first one to
  Map. A knowledge of another project, or of every project, stays as it is; where a role is Full in
  both the project's own and one of every project, the project's own is what it is an expert in.
  If the role's description is still the one **Create expert** wrote, it then names the new topic;
  its name stays. Copying a knowledge to a project where the role is already Full gives it Map.

A role with knowledge can look things up in it while it works.

The same is on the knowledge's card, under **Used by:**: untick a role and it no longer uses the
knowledge; choose another role in **+ Role…** and press **Give** to give it the knowledge, as **Map**. A role that is **Full** in it (an expert)
has its tick marked "full" and greyed: change that on the role's **Knowledge** tab. A refusal is said
on the card.

## How agents look things up

An agent has one tool to look things up: **Recall**. It looks in the project's
[memory](memory.md#searching-memory) and earlier messages, and - for a role that uses knowledge here -
in that knowledge's pages too: the parts that hold most of the question's words, each under its
topic, page and line, as data. A role whose agent may not read the memory (KOLONİ's own Reviewer)
looks in its knowledge's pages alone. Until 0.1.10 the pages had a tool of their own, `lookup`: a
role, a prompt or a guide that still names it keeps working for one release, as it did.

## Experts

An expert is a role that knows one topic and only advises. To make one: Agents → **New role** →
**An expert**. Fill in **Knows** (the topic) and its sources, and press **Create expert**. "It reads its
sources once, writes a short guide in the project, and answers from it: it advises and reads only."

The role is named "*topic* expert". An expert changes nothing: it reads, and answers from its guide.
The Orchestrator, or a team's lead, opens it when a job needs it.

**When its guide has no answer**, an expert with **Agents may search the web when it has no answer**
on may search the web. Below Full auto, an expert's search always asks you first. Without that option,
it asks you whether to search. After it finds something on the web, a card asks whether to add it to the
guide (**Add** / **Not now**); it is added the next time the knowledge learns.

## Project notes

Since 0.1.10 the Project notes are part of the project's [Memory](memory.md#project-notes): the lines
you keep from the **Add to Project notes?** card, under the project's rules, given to the Orchestrator
every turn. They are no longer a knowledge, and this page no longer lists them; the folder
`.koloni/knowledge/project-notes/` an earlier version wrote is left as it was.

Knowledge is not the project's [Memory](memory.md).

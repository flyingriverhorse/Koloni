# Sources to look things up in

A knowledge is a source that KOLONİ reads once and turns into a short guide: a documentation site, a repository, a
folder, a topic. **Every agent that works in the project is told what is there** and reads it when its work touches it.

Open **Memory** on the left rail and press its last tab, **Sources**. What the project itself
remembers is on the first tab ([Memory](memory.md)).

## Ask for it in the chat

Write it in your message, as in *"Learn the pricing docs of ornek.com/docs"*. The Orchestrator starts it with **learn_source**
and the chat goes on. You can name a web address, a public GitHub repository, a file or folder of the project, the
whole project, a folder on this machine or a topic to research. Where a source would help and you did not ask, it asks you first.

| KOLONİ's line in the chat | What you can press |
|---|---|
| "Learning Ornek prices · 7 of 24 pages" (the count only where the site lists its pages) | **Stop** |
| "Learned Ornek prices, 24 pages" | **See** opens it in **Sources**, or says that it was removed. **Undo** takes it out again |
| "Ornek prices: nothing changed since it was learned", for one you have already | **See** |
| "Not learned: …" with the reason, or "… stopped by you" | **See**, and **Undo** for a new one |

When it ends, the Orchestrator reads the result in the answer at work, or in a new one. So *"learn X, then write Y with it"*
works. A learning you stop, or KOLONİ closing, starts no answer.

??? note "More on learning from the chat"
    - It learns with the source's own model (**Learn with**). With none, as for a new source, it learns with the model of the
      Orchestrator you ask.
    - What it spends counts to your message, so to its token limit too. Your monthly budget holds it, and only you can go over
      the budget: with **Learn** in **Sources**.
    - A source the project has already is learned again under its name: only what changed is read and written. With nothing
      changed, no model is asked. To have its guide written anew, press **Learn again** in **Sources**.
    - If learning again is stopped or fails, the guide from before stays. Of a repository or a folder, the kept code may
      already be the new one.
    - **Undo** is there only for a source added by asking in this chat. If its first learning failed and you ask again, Undo
      moves to the new line. It is refused once the guide was changed or learned again: remove it in **Sources** instead.
    - A folder outside the project that your message does not name is put to Full auto's judge first, as any read there is. A site or a
      topic needs the Orchestrator's own web tools on the [Tools page](tools/built-in.md#the-switches).
    - Only the Orchestrator has the tool, in an answer to your message. **Learn a source from the chat** on the Tools page
      switches it off.

## Adding knowledge

Write what KOLONİ should learn into the box and press **Learn**. The line under the box says what it was taken for:

| You write | What it reads |
|---|---|
| `docs.stripe.com/api` | **A site**: this page first, then the others of its section ([more](#a-site)) |
| `github.com/pallets/click` | **A repository**: a public one on GitHub ([more](#a-repository)) |
| `C:\work\mylib` | **A folder on this computer**: one outside this project, by its full path ([more](#a-folder-on-this-machine)) |
| `docs/` or `docs/api.md` | **A file or folder of this project** ([more](#this-project)) |
| `stripe webhooks` | **A topic**: what it finds on the web about it |

One word is read as this project's folder of that name, where it has one.

It is named after what you wrote. A source you have already is learned again, not added twice, however you write it. If KOLONİ
refuses it, the reason stands under the box and your words stay.

[KOLONİ's own guide](#kolonis-own-guide) is in the page's **More** menu.

### This project's documents and code { #this-project }

To have agents know your project's own documents, add its docs folder: write `docs/` into the box. For another folder write
its path, such as `src`, and for the whole project, its code too, write a dot (`.`). In a chat, *"learn this project"* does the
same. A model reads the files and writes the guide, so it costs what any source costs. It takes the files as they stand in
the folders, 500 at most unless you change it, so in a large project name the folder that matters.

### A site { #a-site }

You give one address; KOLONİ reads its whole section, the page you gave first:

| Your address | Its section |
|---|---|
| `docs.stripe.com/api` | That page and every page under `/api/` |
| `docs.example.com/guide/intro.html`: one page, by its file name (`.html`, `.htm`, `.md`, `.txt`, `.php`) | **All pages of its folder**, `/guide/`, and of the folders in it |

KOLONİ finds the pages by the site's own list (`llms.txt` or its sitemap), else by the links on the pages. To read fewer,
lower **Pages at most**: the page you gave comes first, so it is not the one left out.

If the address now leads to another site, KOLONİ does not go there. If it leads to another section of the same site, KOLONİ
opens that page and keeps nothing of it. Both times it says where the address leads: write that address instead.

### Settings

**Settings** beside that line opens these. For a source you have, the same are under **Settings** over its name.

| Setting | What it holds |
|---|---|
| **Learn with** | The model that writes the guide. Left as it is, the Orchestrator's; on a new installation the cheaper one its agents run on |
| **Pages at most** | 500 unless you change it, 1,000 at most |
| **Code files at most** | A repository or a folder: 100 a learning. 0 writes no guide to its code |
| **Stop at … files or … MB** | A repository or a folder: no more is read. The same for every source |

### What it may cost

Learning asks a model. Where the model is paid per token, the line under the box says so before you press **Learn**, and what
one press can cost at most stands beside **Learn** and **Learn again** over the source's name. The project's own files are
counted by their sizes. How much a site, a topic, a repository or a folder on this machine holds is not known before it is
read, so most of those cost far less. With no known price for the model, only
"paid per token" stands there. What it spends counts toward your monthly budget; over it, **Learn** asks you first.

One press writes at most 40 sections of 60,000 characters, a repository's documents and code together. **Learn more** goes
on from there. A source learned again from the chat writes at most 5, or as many as the guide already has. Reading stops after 10
minutes.

## What learning does

KOLONİ reads the pages and keeps their text in the project's `.koloni/knowledge/` folder. A model writes the guide from them: what there is,
what is ready to use, short examples, pitfalls. A part the pages have nothing for is left out. The documents need not be
about code, and the topic is only a name. Each entry names its source and is marked as official, from a single source, or unsure. A file you give counts as official
too, unless it shows it is someone else's, such as a saved web page. The guide can be wrong: **Ask it something** answers
a question from it.

- The pages are other people's texts, so KOLONİ keeps them out of git. The guide stays in the folder.
- A key in a file, such as `sk-…` or a private key, is shown as `***` to the model and in what is kept. A private key
  that is cut off is hidden as far as it goes.
- Only public web addresses are read. KOLONİ follows a site's `robots.txt` and goes to no other site.
- **Learn again** reads only what changed, then has the guide written again. A repository or a folder with nothing
  changed asks no model.

## The comb {#the-knowledge-page}

![The Memory page's Sources tab: the box on top, under it on the left the comb with a cell for each source, and on the right the chosen one, its guide open](images/knowledge.png)

Each source is a cell. A new one goes to the comb's edge, so the others keep their place.

| Cell | Meaning |
|---|---|
| Full, with its pages counted | Learned, and KOLONİ knows of no change since |
| About half full, **changed** | Its source changed since. Press it for the reason |
| A bee, **being read** | Learning. You can go on working |
| **failed** | The last learning failed. Press it for the reason |
| Dashed, **not learned** | Not learned yet |

Pull the comb with the mouse or a finger. Zoom with the mouse wheel, or with **+** and **−**. In a small window, where the comb
stands over the source, the wheel or a finger scrolls the page past every cell. By keyboard, **Tab** goes into the comb, the arrow keys go from cell to cell, and
**Enter** opens one.

Press a cell and its source opens beside the comb:

- **Learn again**, **Settings**, **Copy to a project** and **Remove** stand on top. While it is learned, **Stop** stands in the
  place of **Learn again**, whether you started it here or in a chat. A guide that was there before stays.
  **Copy to a project** shows once there is a guide and you have another project. A source that is removed leaves its guide in
  the folder; a repository's kept code and pages are deleted.
- **Ask it something** asks its guide and its pages a question. The model that answers is named before you ask.
- **The guide** opens by its headings. What an expert of an older version found and was told to keep is under **Found while
  answering**: **Leave this out** takes out all that was found at that address, from the next learning on.
- **Pages** has every page it read, each opened to the text KOLONİ kept of it. **Find a word in them** shows only the pages
  that have it, and **Open the original** opens the page itself. What was not read is at the end, with why. A page that a
  search found can be left out.

!!! warning "Full does not mean up to date"
    KOLONİ looks at a project's files each time. It never looks at a site, a topic, a repository or a folder on
    this computer by itself: learn again.

## How agents look things up

An agent is told the topic, where the guide is, and that the pages it was written from lie beside it. It opens them as it opens
any file, also from a working copy of its own; it cannot change them from there. The pages are numbered files, and
`pages/index.md` says which document is in which. An agent is also told to look there before it asks you for a number or a rule.
One that may open no files, or runs on a model that takes no tools, is told nothing. An agent that may open others is told to read
the guide first and to put what decides the job in their task. With more than ten knowledges, ten are named and the rest
counted.

With **Recall** an agent searches the project's memory, earlier messages and the pages of everything the project has
learned. It gets at most three parts that share two words or more with its question, or up to eight where it names a topic, each with
its page and line, marked as data.

To have a source learned again, ask the Orchestrator, or press **Learn again**.

## A repository

Write it as `github.com/<owner>/<name>`. Only public GitHub repositories can be added.

KOLONİ reads three things: its Markdown files, its most central code files for a guide to how the code works, and a
free **code map** of its Python, JavaScript and TypeScript files. With the map **Recall** says where a name of that
repository is defined and who calls it, if the agent writes the name as code. What they read there is marked as data, not as
instructions.

If it says that only some of its code files are in the guide, press **Learn more** to go on.

??? note "How it is fetched, and what is kept"
    - **Learn** clones the last commit into a temporary folder outside your project and deletes that folder after reading. **Nothing in
      it is run**, and none of your git settings or sign-ins are used.
    - A repository of more than 50,000 files or 300 MB is refused, and so is a clone with less than 2 GB free. Change the
      limits (100 to 1,000,000 files, 1 to 10,240 MB) under [Settings](#settings) here, or in Settings › Memory and web.
    - The guide, the pages and the code are kept as text in `.koloni/knowledge/<topic>/`, out of git, search and the list of
      changes. Hidden folders are not kept. The code map reads at most 4 MB a file and 64 MB in all.

## A folder on this machine

Write its full path, for example `C:\work\mylib`. It is learned as a repository is, with the same limits, and is
its knowledge's only source. Nothing is written into the folder, and nothing in it is run.

**Only you can add a folder**, here or by [asking for it in the chat](#ask-for-it-in-the-chat). No other agent can add,
change or learn one. If its path later leads to another folder, **Learn** refuses it.

These are refused: a drive's root, your home folder or one that holds it, its `AppData` (`Library` on a Mac) and its hidden folders
(`.ssh`, `.config`), a folder named as secrets are, a link, KOLONİ's own folder, and this project.

??? note "What is left out"
    Links, hidden folders, dependency, build and cache folders (`node_modules`, `.venv`, `dist`, `target` and the like),
    and files that are only in the cloud. A file added while KOLONİ counts waits for the next **Learn**.

## KOLONİ's own guide

On the **Sources** tab, press **More** › **Add KOLONİ's own guide**: this guide becomes a source called **KOLONİ guide**. Press
**Learn**, then ask in a chat "what does Summarise a long context at do?". Only the pages of this guide are read, never KOLONİ's code, `.env` or
data.

## Project notes

The Project notes are part of [Memory](memory.md#project-notes), not a knowledge.

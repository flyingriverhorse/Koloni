# Sources to look things up in

A knowledge is a source that KOLONİ reads once and turns into a short guide: a documentation site, a repository, a
folder, a topic. **Every agent that works in the project is told what is there** and reads it when its work touches it.
You need not give it to a role.

Open **Memory** on the left rail and press its last tab, **Sources**. What the project itself
remembers is on the first tab ([Memory](memory.md)).

## Ask for it in the chat

Write it in your message, as in *"Learn the pricing docs of ornek.com/docs"*. The Orchestrator starts it with **learn_source**
and the chat goes on. You can name a web address, a public GitHub repository, a file or folder of the project, the project's own
code, a folder on this machine or a topic to research. Where a source would help and you did not ask, it asks you first.

| KOLONİ's line in the chat | What you can press |
|---|---|
| "Learning Ornek prices · 7 of 24 pages" (the count only where the site lists its pages) | **Stop** |
| "Learned Ornek prices, 24 pages" | **See** opens its card. **Undo** takes it out again |
| "Ornek prices: nothing changed since it was learned", for one you have already | **See** |
| "Not learned: …" with the reason, or "… stopped by you" | **See**, and **Undo** for a new one |

When it ends, the Orchestrator reads the result in the answer at work, or in a new one. So *"learn X, then write Y with it"*
works. A learning you stop, or KOLONİ closing, starts no answer.

??? note "More on learning from the chat"
    - It learns with the source's own model or that of a role that uses it. With neither, as for a new source, it learns with
      the model of the Orchestrator you ask.
    - What it spends counts to your message, so to its token limit too. Your monthly budget holds it, and only you can go over
      the budget: with **Learn** on the card.
    - A source the project has already is learned again under its name: only what changed is read and written. With nothing
      changed, no model is asked. To have its guide written anew, press **Learn again** on its card.
    - If learning again is stopped or fails, the guide from before stays. Of a repository or a folder, the kept code may
      already be the new one.
    - **Undo** is there only for a source added by asking in this chat. If its first learning failed and you ask again, Undo
      moves to the new line. It is refused once the guide was changed, learned again or given to a role: remove it on its
      card instead.
    - A folder outside the project that your message does not name is put to Full auto's judge first, as any read there is. A site or a
      topic needs the Orchestrator's own web tools on the [Tools page](tools/built-in.md#the-switches).
    - Only the Orchestrator has the tool, in an answer to your message. **Learn a source from the chat** on the Tools page
      switches it off.

## Adding knowledge

1. Press **+ Add knowledge** and pick what it is.
2. Give it a **Topic**, the name agents see (at most 40 characters), and its sources, one a line, at most 10.
3. Press **Add and learn**, or **Add without learning** to learn later.
4. If you like, give it to a role that works with it often ([below](#giving-knowledge-to-a-role)).

| Kind | What it reads |
|---|---|
| **A docs site** | Only the pages under the web address you give |
| **Files here** | A folder or a file in this project |
| **A repository** | A public GitHub repository ([more](#a-repository)) |
| **A folder on this machine** | A folder outside this project ([more](#a-folder-on-this-machine)) |
| **Research a topic** | What it finds on the web about a topic |

**This project's code** and [KOLONİ's own guide](#kolonis-own-guide) are offered as dashed cards. **Scan the code** is free:
no model reads it.

### What it may cost

Learning asks a model. The cost stands beside the button.

| Setting | What it holds |
|---|---|
| **At most this much a learning (USD)** | 0.5 unless you change it. **Only where the model's price is known**: not on a CLI or a plan |
| **At most this many pages (a safety cap)** | 500 unless you change it (under **More**) |
| **At most this many code files a learning** | 100 for a repository or a folder; 0 writes no guide to its code (under **More**) |
| **Learn with** | The model that writes the guide. At first, the model of a role that uses it. With no such role and no model picked, learning stops and says so |
| **Learn again weekly** | Web sources only |

Reading stops after 10 minutes. What a learning spends counts toward your monthly budget; over it, **Learn** asks you
first.

## What learning does

KOLONİ reads the pages and keeps their text in the project's `.koloni/knowledge/` folder. A model writes the guide from them: what there is,
short examples, pitfalls, each marked as official, from a single source, or unsure. The guide can be wrong: try it with
**Try it**, which asks a question as an agent would.

- The pages are other people's texts, so KOLONİ keeps them out of git. The guide stays in the folder.
- A key in a file, such as `sk-…` or a private key, is shown as `***` to the model and in what is kept. After a private key's
  first line with no last line, the rest of the file is `***` too.
- Only public web addresses are read. KOLONİ follows a site's `robots.txt` and goes to no other site.
- **Learn again** reads only what changed, then has the guide written again. A repository or a folder with nothing
  changed asks no model.

## The sources part {#the-knowledge-page}

![The Memory page's Sources tab: the Databricks and MLflow cards side by side, each with its cell, and This project's code and KOLONİ's own guide offered as dashed cards](images/knowledge.png)

Each knowledge is a card. Its topic opens **Guide**, **Pages**, **Settings** and **Copy** (to another project). The cell says how
it stands:

| Cell | Meaning |
|---|---|
| Green, filled | Learned, and KOLONİ knows of no change since |
| Honey, filled | Learning |
| Red-orange, filled | May be old, or the last learning failed. Hover over **Fresh:** for the reason |
| Empty | Not learned yet |

!!! warning "Green does not mean up to date"
    KOLONİ looks at a project's files each time. It looks at a site or a topic only with **Learn again weekly** on, once a
    week. It never looks at a repository, a folder or this project's code by itself: learn or scan again.

To remove a knowledge, use the link on its **Settings** tab. Its guide stays in the folder. A repository's kept code and
pages are deleted.

## Giving knowledge to a role

On the card, under **Used by:**, choose the role in **+ Role…** and press **Give**: it uses the knowledge as a **Map**. Untick a role there to
take it away. For **Full**, open the role's **Knowledge** tab on the Agents page:

| Choice | What the role gets |
|---|---|
| **Map** | It is told of this guide first, and **Look up** or **Recall** searches its pages for it |
| **Full** | The guide itself at each step, **up to 12,000 characters**. The rest it looks up. Each step costs more |

A role is **Full** in one knowledge of a project; choosing another turns the first to **Map**. Both ticks **Look up** on the
role's **Tools** tab, and **Full** ticks **Learn** too. You can untick them.

## How agents look things up

An agent is told the topic, where the guide is, and that the pages it was written from lie beside it. It opens them as it opens
any file, also from a working copy of its own; it cannot change them from there. An agent that may open others is told to read
the guide first and to put what decides the job in their task. With more than ten knowledges, ten are named and the rest
counted.

With **Recall** an agent searches the project's memory, earlier messages and the pages of its role's knowledge. It gets the parts that
hold most of the question's words, each with its page and line, marked as data. A role with **Look up** and no
**Recall** searches only its knowledge.

## Experts

An expert is a role that carries a whole knowledge and can be asked.

1. **Agents** › **New role** › **An expert**.
2. Fill in **Knows** (the topic) and its sources, and press **Create expert**.

It is named "*topic* expert" and comes with reading, **Ask questions**, **Look up** and **Learn**. The Orchestrator, or another
agent, opens it when a job needs it.

**When its guide has no answer**, it may search the web if **Agents may search the web when it has no answer** is on, whatever
its tiles say. If that is off, it asks the Orchestrator. What it finds is not added to the guide by itself.

An expert can learn again by itself while it answers (never KOLONİ's own guide or a folder on this machine), from web sources only while **Web requests** is on on the [Tools
page](tools/built-in.md). With a model paid per token it learns at most once an answer.

## A repository

Add it as `https://github.com/<owner>/<name>`. Only public GitHub repositories can be added.

KOLONİ reads three things: its Markdown files, its most central code files for a guide to how the code works, and a
free **code map** of its Python, JavaScript and TypeScript files. With the map agents can ask where a name is defined and who calls
it. What they read there is marked as data, not as instructions.

If the card says **N of M code files in the guide**, press **Learn more** to go on.

??? note "How it is fetched, and what is kept"
    - **Learn** clones the last commit into a temporary folder outside your project and deletes that folder after reading. **Nothing in
      it is run**, and none of your git settings or sign-ins are used.
    - A repository of more than 50,000 files or 300 MB is refused, and so is a clone with less than 2 GB free. Change the
      limits in Settings › Memory and web, under **Rarely needed**: **Knowledge reads at most, files** (100 to 1,000,000) and **size** (1 to 10,240 MB).
    - The guide, the pages and the code are kept as text in `.koloni/knowledge/<topic>/`, out of git, search and the list of
      changes. Hidden folders are not kept. The code map reads at most 4 MB a file and 64 MB in all.
    - Changing it to another kind of source deletes the kept code and pages too. A knowledge cannot be changed while it learns.

## A folder on this machine

Give its full path, for example `folder: C:\work\mylib`. It is learned as a repository is, with the same limits, and is
its knowledge's only source. Nothing is written into the folder, and nothing in it is run.

**Only you can add a folder**, here or by [asking for it in the chat](#ask-for-it-in-the-chat). No other agent can add or
change one, and its expert never learns it by itself. If its path later leads to another folder, **Learn** refuses it.

These are refused: a drive's root, your home folder or one that holds it, its `AppData` (`Library` on a Mac) and its hidden folders
(`.ssh`, `.config`), a folder named as secrets are, a link, KOLONİ's own folder, and this project.

??? note "What is left out"
    Links, hidden folders, dependency, build and cache folders (`node_modules`, `.venv`, `dist`, `target` and the like),
    and files that are only in the cloud. A file added while KOLONİ counts waits for the next **Learn**.

## KOLONİ's own guide

**Add KOLONİ's own guide** adds this guide as a knowledge called **KOLONİ guide**. Press **Learn** on its card, give it to a
role, and ask in a chat "what does Summarise a long context at do?". Only the pages of this guide are read, never KOLONİ's code, `.env` or
data.

## Project notes

The Project notes are part of [Memory](memory.md#project-notes), not a knowledge.

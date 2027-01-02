# Upgrade notes

What needs your hands after an update, and what an update changes in your data. Everything else that is new is in the
[Changelog](../changelog.md).

## What happens when you upgrade

1. **Read the section of each version after yours**, below. Some things must be written down before you update.
2. **Stop KOLONİ and run the update script**: `./scripts/update.ps1` (Windows) or `./scripts/update.sh`. It copies the
   database to `runtime/data/backups/` before it pulls the new version ([Backup and
   update](../backup-and-update.md#updating)). Installed [in two
   lines](../getting-started/install.md#in-two-lines), stop KOLONİ and run the second line of the new version instead.
3. **Start KOLONİ again.** If the new version changes the database, KOLONİ first makes one more copy there, then
   upgrades it.
4. **Reload every KOLONİ page left open.** An old page sends what the new version no longer takes, and is refused.

**If you may want to go back**, keep a copy of your own<a id="a-copy-of-your-own"></a>: after the upgrade, copy the newest file
that is not a `daily-…` one from `runtime/data/backups/` to another place. KOLONİ keeps the last five there, the update
script's among them, and the last three `daily-…` ones, so an old one is deleted in time. **Delete old backups** in
Settings deletes all but the newest at once, the ones from before the upgrade too.

To copy `runtime/data/koloni.db` itself, **stop KOLONİ first**. If `koloni.db-wal` and `koloni.db-shm` lie beside it, copy
them with it: `koloni.db-wal` holds what is not yet in the database file. Put the three back together.

**To go back**: stop KOLONİ, return to the older version, and put the copy made before the upgrade in place of
`runtime/data/koloni.db`. If a `koloni.db-wal` or `koloni.db-shm` of the newer version still lies there, move them away first. What you did
since that copy is not in it. A copy is the only full way back: undoing the migrations by hand does not bring back what
they deleted.

## Version by version

Read from your version up. You have 0.1.12, say: read 0.1.13, 0.2.0, 0.2.1, 0.2.2, 0.2.3, 0.2.4 and 0.2.5. What a later version
took back is left out.

| Version | What needs you |
|---|---|
| [0.2.5](#025) | `/candidates` and `/evolve` are `/best` now. Look at your saved commands that use them, and at a **Measure command** you had set: it is deleted. A slash command of your own named `/best`: rename it. Sub-agents have no limit unless you set one: if you want one, look at Settings › **Limits and money**. The scan **This project's code** is gone: to have agents know your project, have a model learn it. Old comparisons, rooms and nights are plain chat now. |
| [0.2.4](#024) | Decide any file changes still waiting for you before you update. The Workspace and Source control now show your secret files. If you kept learning cheap with **At most this much a learning (USD)**: that limit is gone, so look at the cost beside **Learn again** before you press it. 25 ready roles are gone, and a **Worker** is new. To keep one of them, change a word in its instructions before you update. The Orchestrator makes no roles any more: you do. Every agent sees every skill that is switched on: look over **Tools** › **Skills** once. |
| [0.2.3](#023) | What agents learned is given to the next chats with no approval: look over the Memory page once. A slash command of your own named `/grill` or `/explain`: rename it. A `pre-push` hook of your own: look at it. A **Context window** you set on a role is its model's now. |
| [0.2.2](#022) | Revoke the Gemini key you used for reading aloud. Agents can use your computer (Windows; a Mac once you give it permission): switch it off if you do not want it. |
| [0.2.1](#021) | **Before you update**, write down your recipes, teams and Docker projects. Afterwards no command asks you first. |
| [0.2.0](#020) | Each agent works on a git branch of its own; ☾ Away is gone. |
| [0.1.13](#0113) | Look at Your preferences once: some lines are marked as not yours. |
| [0.1.12](#0112) | Two roles with one name are told apart. |
| [0.1.11](#0111) | **Your projects' budgets were added up**: check the sum. |
| [0.1.10](#0110) | **Copy the database yourself first**: triggers and more are deleted. |
| [0.1.8](#018) | Qoder is no longer run. |
| 0.1.1 to 0.1.7, 0.1.9 | Nothing. |

### 0.2.5

**`/candidates` and `/evolve` are gone: use [`/best`](../use/best-way.md).** A message that still begins with one of them is sent as
plain text. Change your own commands that use them. For what `/evolve` did, say how far to go: "until it takes under a second".

**A slash command of your own named `/best`** comes after the built-in one now, and `/best` with words after it is always the
built-in's: rename yours in Settings.

**The project's Measure command is gone**: the update deletes what you had set, so copy it first if you want to keep it. What is
measured is said with each `/best`, and the Orchestrator picks the command. To have it use yours, name it in the message, or put it
into the project's rules. Over the API, a `PATCH` of a project with `measure_command` is refused, and a way's `taken.tried` carries
`values` in place of `score`.

**The command that measures is judged as any command of an agent's is**, at the level of the chat.

**This project's code** is gone from **Memory** › **Sources**, and agents are told nothing of an old scan. Its files stay in
the project's `.koloni/knowledge/code/` folder: you can delete that folder. To have agents know the project's documents or
code, [have a model learn them](../knowledge.md#this-project).

**What was left of Compare, rooms and ☾ Away is deleted.** Their chats still open, as ordinary messages.

- The two sides of an old comparison are two ordinary answers. Which one you chose is no longer kept, so in such a
  chat the model now reads both. A side that never started has **Send**. Work of a side you had not decided stays where it was,
  and waits on that side's own card for your **Put it in** or **Throw it away**.
- What was said in a room only, and the records of old nights, are deleted from the database. What had reached the chat stays.
  The Orchestrator no longer knows what a room came to: if you go on in such a chat, tell it.
- A command a night had parked is shown as rejected, and a question it had parked as not answered. Neither ran.

**No limit on sub-agents unless you set one.** At first **Sub-agents per request** was 6 and **Agents at the same time** 2.
Now both are empty, and the Orchestrator decides how many a job needs.

- If yours was exactly 6 or exactly 2, the update takes that limit off, also where you had chosen that number yourself. Set
  it again in Settings › **Limits and money** if you want it. Any other number stays.
- Each provider's own limit still holds: [At most this many agents at once](../models/providers.md#the-provider-window).
- Nothing else limits what one answer spends at first. **Tokens one message's work may take**, on the same page, does.

**Change and redo** is gone from **Decided for you**. Such an answer has only **OK**: to change it, write what you want in its chat.

**The Notes tab is gone.** Notes, older chats' too, are on **Talk**. To tell the agents something, write it in the chat.

??? note "For scripts that use the API"

    - `/api/compares/…`, `POST /api/decisions/{id}/redo`, `POST /api/projects/{id}/decisions/{id}/redo` and
      `POST /api/runs/{id}/notes` are gone.
    - A run has no `compare_id`, a message no `room_post_id`, a role's record no `compared`, and a decision no `options`.

#### Migrations { #025-migrations }

| Migration | What it does to your data |
|---|---|
| 0267 | Deletes the tables of comparisons, rooms and nights, and what pointed at them. Parked commands become rejected, parked questions not answered, and a night's closing line a line of KOLONİ's. Going back makes the tables again, empty. |
| 0268 | Keeps what KOLONİ wrote around an agent's report apart from the agent's own words. Older reports stay as they were. Going back drops it. |
| 0269 | Takes off **Sub-agents per request** where it is 6 and **Agents at the same time** where it is 2. Going back gives 6 and 2 where there is no limit. |
| 0270 | Takes **This project's code** out of each project's sources. Going back does not bring it back: scan again there. |
| 0271 | Adds a place for what each look of a Tester or Reviewer found. Older reports stay without it. Going back drops it. |
| 0272 | Deletes each project's **Measure command**. Going back brings it back empty. |
| 0273 | Gives the built-in Coder, Tester and Reviewer new wording: the smallest change, and what must change. Keeps any wording you changed. |
| 0274 | Gives the built-in Tester, Reviewer and Security reviewer new wording: as many cases as the work needs, and only the findings that matter. Keeps any wording you changed. |

### 0.2.4

**Before you update, approve any file changes you still want.** At the next start KOLONİ checks each waiting change
against the file on disk and closes its card, even for a finished answer. It writes nothing more.

**Your secret files are visible to you now.** The Workspace and Source control show their names and contents.
Take care when sharing your screen.

**Tools you switched off stay off.** The switches now cover more tools and also limit what a CLI run Native can do
([the switches](../tools/built-in.md#the-switches)).

**A role you made or changed, on a CLI run Native**, no longer uses the CLI's own web tools without the web tiles, nor its
own agents without **Open sub-agents**. Tick them on the role's **Tools** tab if it should
([tiles on a Native CLI](../agents/roles.md#tiles-on-a-native-cli)).

**25 ready roles are gone, and one is new.** KOLONİ comes with the Orchestrator, Coder, Worker, Tester, Reviewer, Security
reviewer and Researcher ([the roles](../agents/roles.md#the-roles)). The others, and the MLflow and Databricks experts, are deleted where
you left them as they came, switched on or off.

- To keep one, change or add a word in its instructions before you update. It then stays as a role of your own.
- Their work goes on. The **Coder** does code, data and CI. The new **Worker** does documents, translations, slide decks and
  visual designs. The Orchestrator or the **Researcher** works out a plan or a technical design. The **Tester** checks
  accessibility and models. The Orchestrator keeps the To-do list.
- A role of your own named Worker stays, and KOLONİ adds none beside it. Give yours another name, and KOLONİ's comes at
  the next start.
- A slash command of your own named `/worker`: rename it, as the box takes `/worker` for the role.
- One you changed (its words, tools, model, limits or category) stays as a role of your own. Delete it on **Agents** if
  you do not need it.
- Old chats keep what those agents did. The Orchestrator cannot go on with such an agent; it opens another.
- What an expert learned stays in the project's `.koloni/knowledge/` folder, but its role and its card under **Memory** ›
  **Sources** go. To use it again, have its site learned there: `mlflow.org/docs/latest` or
  `docs.databricks.com/aws/en`.
- A slash command of your own that opens one of them: give it another role.
- For any other role, press **New role** on **Agents**.

**There are no expert roles any more.** What a project has learned is open to every agent of it, so no role is given it
([how](../knowledge.md#how-agents-look-things-up)).

- A role you made with **An expert** stays, with its name, instructions, model and other tools. Its **Knowledge** tab and the
  tools **Learn** and **Look up** go; **Recall** looks things up now, and a role that had **Look up** has it.
- What was learned stays under **Memory** › **Sources**. A source with no model under **Learn with** gets the one you had
  picked for a role that used it, the first of its **Try first** list if it had one. With none picked there, it learns with the
  Orchestrator's model: look at it before you press **Learn again**.
- **Learn again weekly** and **Agents may search the web when it has no answer** are gone. An expert that had the
  second on can still search: **Search the web** is ticked on it now. To learn a source again, press **Learn again** or ask the
  Orchestrator.

**The Orchestrator no longer makes roles.** You make them, on **Agents** ([a new role](../agents/roles.md#a-new-role)).
Roles an agent made before stay and are your own. The page no longer marks them.

**Skills belong to no role any more.** Every skill that is switched on is seen by the Orchestrator and every agent, and
each reads it when its work is of that kind ([Skills](../tools/skills.md)). Look over **Tools** › **Skills** once:

- A skill that any role had is open to all of them now, unless you had turned it off. Turn off one you do not want
  everywhere.
- A skill that no role had is turned off. Turn it on if you want it used.
- The scripts of a skill set to **Run without asking** now run so for every agent with **Run commands**. Where that is too
  much, choose **A second model looks at each run first** in its panel. That is chosen for you where no role that had the
  skill could run commands.
- Which role had which skill is not kept. Write it down before you update if you want to know it later.

??? note "The roles that are gone"

    Planner, Debugger, Architect, Docs writer, Refactorer, UI designer, Data analyst, DevOps, Spec writer,
    Performance engineer, Database engineer, Dependency keeper, Translator, Summarizer, Hive keeper, Scout, Data
    engineer, ML engineer, Data scientist, Model evaluator, MLOps engineer, Designer, SEO specialist, Copywriter and
    Accessibility reviewer.

??? note "For scripts that use the API"

    **File changes**: `POST /api/file-changes/{change_id}/approve` and `POST /api/file-changes/{change_id}/reject`
    are gone. **Revert** remains.

    **Attachments**: `save_to_project` on a message does nothing now, and an attachment has no `keep_in_project`.

    **Knowledge**: `max_usd`, `weekly` and `search_answering` are neither taken nor given any more: a request that still sends
    one is refused (422). `requests` and `used_by` are not given. `PUT` and `DELETE /api/knowledge/{knowledge_id}/roles/{role_id}` are gone.

    **Roles**: `POST /api/roles/experts`, `GET /api/roles/{role_id}/knowledge` and `POST /api/roles/{role_id}/learn` are gone: use
    `/api/projects/{project_id}/knowledge` and `/api/knowledge/{knowledge_id}`. `knows`, `skills` and `created_by_agent` are gone from the
    answers, and `create_role`, `learn` and `lookup` are no tools to give a role.

    **Skills**: in `GET /api/record`, `skills` has rows only for agents that read the skill, without `used` and `in_brief`.

#### Migrations { #024-migrations }

| Migration | What it does to your data |
|---|---|
| 0255 | Keeps which step each agent works on. Earlier agents have no step on record. |
| 0256 | Keeps which round of candidates each agent belonged to. Earlier rounds are left as they were. |
| 0257 | Tells the built-in Tester to try the app as you would. Keeps any wording you changed and leaves a Tester without its browser alone. |
| 0258 | Prepares something that did not come. 0262 takes it away again. |
| 0259 | Tells the built-in checking roles to look again at what they found, and the Tester to try the app from start to end. Keeps any wording you changed. |
| 0260 | Gives the built-in Orchestrator, Planner, Coder, Reviewer, Security reviewer and Docs writer new wording: how each tries what it says, and what it hands back. Keeps any wording you changed. |
| 0261 | Gives the built-in Coder, Debugger and the other roles that write and run commands the web tiles, as an empty web tile now holds on a CLI run Native too. Keeps the tools of a role you changed. |
| 0262 | Deletes 25 ready roles, and the MLflow and Databricks experts with their knowledge, each only where you left it as it came. One you changed becomes a role of your own. Gives the built-in Coder, Tester and Researcher what those knew, and the Coder the **Show files** tile. Keeps any wording and tools you changed. Takes the tool that made roles from every role. |
| 0263 | Deletes the money limit each knowledge had for a learning. Going back gives every one 0.5 USD. |
| 0264 | Turns off each skill that no role had, and forgets which role had which. The scripts of a skill whose roles could not run commands no longer run without a look. |
| 0265 | Forgets which attachments the box **Save these to the project too** was ticked for: the box is gone. What it saved stays in your project, and **Revert** still takes it back. |
| 0266 | Makes an ordinary role of each expert: takes the tools **Learn** and **Look up** from every role (one left with no tool gets **Recall**) and forgets which role used which knowledge. Words you wrote stay; a description KOLONİ wrote for an expert becomes one that is true. Ticks **Search the web** on an expert whose knowledge searched the web while answering. A knowledge with no model of its own keeps the one picked for a role that used it. Deletes its two switches, learned again weekly and searching while answering. Going back gives no role its knowledge again. |

### 0.2.3

**Look over the Memory page once.** What agents wrote down is now given to the Orchestrator at the start of each
answer, with no **Approve** before it. Your old notes are given too: **Remove** what is wrong
([Memory](../memory.md#who-writes-what)).

**What still waited for your Approve** is not given to anybody. It is under **History**, "was still waiting for your word":
**Take back** puts it among what was learned. The findings KOLONİ offered for the Project notes and you had not answered,
or had turned down, are there too. They keep the day of the offer, so older ones come with **Show older** at the end of the list.

**Of an offer you added in part, the lines you left out are gone.** Which ones you had picked was never recorded, so they
are not in History either. Those you added are in the Project notes as before.

**The Memory page is new.** Facts and notes are one list now, under **Learned**: a light each in a hive of the project’s folders. Your preferences,
the project's rules and the Project notes are under **Your rules**; History and Export under **More**. Nothing was lost on
the way ([Memory](../memory.md#the-page)).

**The Ready for you panel is gone.** What waits for you is the first thing on **Work**, and the line under the message box
leads there ([Work](../use/ready.md)).

**A wish for one project** ("from now on in this project …") is kept at once, with **Undo**, as one for every project is.
To be asked first, choose **Ask me first** under **New preferences from your words** ([Settings](../settings.md)).

**An approved plan leaves a file in your project** now, in `.koloni/plans/`, and an approved design in `.koloni/specs/`. If you do not want
them in git, add those two folders to your `.gitignore` ([the document](../use/plan-first.md#the-document)).

**How much a role reads is its model's number now.** A role had a **Context window** you could set by hand; it has none any
more. Where a role had such a number and one model of its own, the upgrade puts the number on that model, for every role
and chat that runs on it, and it goes on counting before the number the model says itself. You see it on **Agents** ›
the role › **How much it reads** as **set by you**, and **Back to automatic** takes it away. Two roles on one model with different
numbers: the smaller one is kept. The number of any other role is dropped, the Orchestrator's too, as it runs on more
than one model. If you use a model server of your own that does not say its size, look once: **Agents** › the
Orchestrator › **How much it reads** › **not known, set it** ([How much it reads](../agents/roles.md#how-much-it-reads)).

**A slash command of your own named `/plan` or `/spec`** no longer takes words after it: `/plan` and `/spec` with a job after them are the
built-in ones' now.

**A slash command of your own named `/grill` or `/explain`** comes after the built-in one now, and `/grill` with
words after it is always the built-in's: rename yours in Settings
([what the two do](../use/plan-first.md#grill-and-explain)).

**A `pre-push` hook of your own** gets the commit's id as the local name, where it got the branch's. One that looks for a
local branch's name finds none now, and lets the push through: have it look at the remote name
([Fetch, pull and push](../use/source-control.md#fetch-pull-and-push)).

**KOLONİ's link stays the same from now on**, also after a restart. Open it once in each browser you use; then a bookmark of the
plain address works too ([The link](../settings.md#the-link)).

**agy needs 1.6.2 or newer** to go on from its last answer and to read **Send now** while it works. An older one runs as before.

**`KOLONI_HOST=::1`** is refused at the start: use `127.0.0.1` or `localhost`. The page never opened there.

??? note "For scripts that use the API"

    - **Memory**: `POST /api/memory/{id}/approve` is gone, and a memory's `given_unasked` with it. The `proposals` list is
      gone too. `PATCH /api/memory/{id}` corrects an agent's sentence as well and makes it the user's own;
      `POST /api/memory/{id}/confirm` takes one whose source changed, not only one that moved, and answers with a new record
      that replaces it (another `id`); its `source_state` may be `confirmed`. `GET /api/projects/{id}/memory` gives the newest
      hundred of `past`, or as many as `?past=` asks for, and `past_total`.
    - **Commit**: `amend` is the id of the last commit you were shown, no longer `true`. It is refused where a newer one came.
    - **Push**: `head`, the full id of the commit it is of, must be said, with `branch` and `upstream`. Where one of them is
      another by now, the answer is a 409 whose `detail` is the question to ask anew.
    - **Roles**: a role has no `context_window` any more. `GET` and `PUT /api/model-windows` read and set a model's.
    - **Models**: a model row sent to `PATCH /api/providers/{id}` without `note` keeps its note; `null` clears it.

#### Migrations { #023-migrations }

| Migration | What it does to your data |
|---|---|
| 0249 | Adds what was tried, and the kind, to each note. Moves what waited for your Approve to History. |
| 0250 | Moves the findings still offered for the Project notes to History, and drops their table. |
| 0251 | A role keeps when you switched it off. One that is off already has no time. |
| 0252 | An agent keeps the short name of its job. Older agents have none. |
| 0253 | Gives the Researcher, Planner, Docs writer and Accessibility reviewer their new words, adds **Read pages** to the Dependency keeper, and moves the Data analyst to Data and the Performance engineer to Build. What you changed stays: your words, the tools you ticked off, the category you picked. |
| 0254 | Moves a role's **Context window** to its model, or drops it, as said above. |

### 0.2.2

**Revoke your Gemini key, if you had one for reading aloud.** Answers are read by a voice on this computer now, and the
upgrade deletes the **Gemini API key** saved for it, with its model, voice and style. Copies of the database made before
the upgrade, in `runtime/data/backups/`, still hold the key, and so does any copy or export you keep elsewhere. Revoke it
at Google if you use it for nothing else: then no copy of it is worth anything. A Gemini model you added as a provider
stays as it is.

**Download the voice models once**, if you want voice: 129 MB to read aloud, 0.6 GB more to listen. Until then **Read
aloud**, **Auto-read** and **Dictate** open the window that downloads them. The browser's own speech is not used any
more; the dictation language, pitch and the browser voice you had chosen are gone (reading starts with Voice 1), your
other voice settings are kept ([Voice](../use/voice.md)).

**Agents may write in `.koloni/`** as in any folder of the project, but for KOLONİ's own three: `worktrees/`, `copies/`
and `browser/` ([which](../use/permissions.md#the-folders-koloni)).

- An agent can change `.koloni/rules.md`, and the next agents are given what it says as the folder's rules. Your own
  rules, saved on the Memory page, stay as you saved them, and Full auto's judge goes by those alone. The Memory page
  says where the two differ.
- A command that takes the whole folder, such as `rm -rf .koloni`, is decided by Full auto's judge. At Full access, and
  for a CLI on its own check, it is not run.

**A slash command of your own named `/spec`** comes after the built-in one now: rename yours. (**Plan first** has a third
choice, [Spec and plan](../use/plan-first.md#spec-and-plan). Your chats keep what they had.)

**A To-do task a chat worked on before 0.2.0** is no longer moved when an answer ends. If the update cuts such an answer
off, its task stays **doing**: change it on To-do. The notes in its
[notebook](../automation/todo.md#the-storys-notebook) stay to read.

**For scripts:** a chat's `plan_first` and the settings' `new_chat_plan_first` read `"off"`, `"plan"` or `"spec"`; `true`
and `false` are still taken.

#### Agents can use your computer (Windows, Mac) { #022-computer }

The upgrade gives the [computer tools](../tools/computer.md) to every role that has the browser tools, your own roles
too. Such an agent can see and use the programs open on your computer. Full auto's judge is asked about a program of
yours; where it cannot look or is off, and in a chat at Full access, the agent goes on with nobody asked. KOLONİ's own
page, the password managers it knows and Windows' own prompts stay closed. To have none of it, switch **Use this computer** off on the Tools page, or take the tiles of the group **Computer**
off a role. It needs one more Python package on Windows, `comtypes`, which the update script installs.

On a Mac the tools are Experimental and do little until you give the program you start KOLONİ from (Terminal, say) two
permissions of macOS, **Accessibility** and **Screen Recording**: [what a Mac needs](../tools/computer.md#mac). KOLONİ
does not ask macOS for them by itself. The update script installs `pyobjc` there.

#### Migrations { #022-migrations }

| Migration | What it does to your data |
|---|---|
| 0244 | A new table for the GitHub checks KOLONİ watches. |
| 0245 | **Plan first**, on or off, becomes one of three choices. Each chat keeps its own. |
| 0246 | An answer to the Orchestrator's question keeps which characters you pasted. Older answers have none marked. |
| 0247 | Deletes the Gemini key saved for reading, its model, voice and style. |
| 0248 | Gives the computer tools to every role that has the browser tools. |

### 0.2.1

#### Before you upgrade

**Write down the recipes, teams and leads you want to keep.** The upgrade deletes your saved recipes and teams, each
team's lead role with all you changed on it (instructions, tools, model, skills, knowledge), and the built-in Judge role.
The files in a project's `.koloni/recipes/` stay on disk, but are read no more. Your other roles stay. To have work done
in an order, say so in your message, or keep it as a preference or in the project's `AGENTS.md`
([An order of work that sticks](../agents/which-way.md#an-order-of-work-that-sticks)).

**Write down which projects run their commands in Docker.** Afterwards no page of KOLONİ says which they were; only the
copy of the database made before the upgrade still holds it. It is in `runtime/data/backups/`, named by the state your
older version left: `koloni-0226-….db` from 0.2.0, a lower number from before. In 0.2.0 such a
project has a `docker` tag beside the folder button. Do not press **Delete old backups** in Settings before you have
written them down: it deletes that copy too. [What changes for them](#no-docker).

**Keep a copy of the database.** Going back without it does not bring back your recipes, teams and leads, which projects
used Docker, or which chats were at Auto-edit files.

#### Nothing asks before a command any more

**Every chat is at Full auto after the upgrade**, those at Auto-edit files too. No command, file step, web request, MCP
tool, site's page or skill waits on a card: Full auto's judge looks at what is not ordinary. Its **fine** runs it, its
**risky** refuses it, and you can ask again in your own words. If you kept a chat at Auto-edit for its cards, read [the
short version of the security model](../security/model.md#the-short-version) before you work in it again.

- **Choose a judge model.** If none can be asked (no **Judge model**, and none in the Fast tier), what it would look at
  runs unlooked-at. Its row says so.
- **What was sent cannot be taken back.** An **Ask** mark on an MCP tool and an **Ask first** site now mean "the judge
  decides, told I marked it". Where you want none of it, switch the server or the web tools off on the Tools page.
- **Your Always run rules are deleted.** `npm test`, `pytest` and reads still run unasked; `make build` or `uv run
  pytest` goes to the judge each time.
- **A line of yours such as "Never delete ./data" stops no command by itself.** The judge reads it with your words and
  decides.
- **A file you attach with a secret's name, such as `.env`, is sent to the model** as any text file. Only the secrets
  KOLONİ knows are masked ([Attachments](../use/attachments.md)).
- **A push goes on one key: your own words in the chat.** The judge model reads whether you asked for this very push. If
  not, it is refused, with no card. Where the judge cannot look, a plain push of the open branch, or a pull request, goes
  on the Orchestrator's own reading of your words. "Push it when the tests pass" is a yes: the Orchestrator runs the
  tests, KOLONİ does not check that they passed ([One key for a push](../use/permissions.md#two-keys-for-a-push)).
- **No card before a sub-agent opens**, also on a provider paid per token. If you relied on that card, set a **Monthly
  budget** and **Stop the work on a message over this many tokens** (Settings › Limits and money). The budget is
  looked at only before a new message or a woken answer, and counts only models with a price; the token limit stops work
  in its middle, but a CLI run **Native** only before its next answer. An agent that goes round in circles is told so, not
  stopped.
- **A plan that is used up spends its credits**, if it has any, on KOLONİ's own requests too.
- **When you're away**: with minutes set to **0**, the Orchestrator's question to you goes on at once with no answer from
  you. Set more, or choose **Its question waits for you** ([When you are not at the
  screen](../automation/answering-for-you.md#when-you-are-not-at-the-screen)).

#### Commands no longer run in Docker { #no-docker }

A project set to run its commands in a container runs them on this machine after the upgrade, as you: with your files,
your network and your environment, less the secret variables KOLONİ holds back. Nothing asks you about it at the start.
It also lifts what the container held back:

- its agents may search the web and use the browser, also where **Allow network access** was off;
- your MCP servers' tools, skills' scripts and commands that keep running are open to them;
- its secret files are no longer emptied for commands;
- a container the older KOLONİ left running is not stopped: `docker ps` lists it as `koloni-…`.

The sites you allowed, and a skill's leave to run its scripts without asking, come along: look at them before you work in
that project again. KOLONİ is no wall at Full auto. A separate OS account, a virtual machine or KOLONİ's own Docker image
narrows what a command can reach; KOLONİ does not set it up or check it.

#### CLIs run Native use their own check

Claude Code, Codex, GitHub Copilot and agy run **Native** no longer go to KOLONİ's judge, and no card asks you. Each
CLI's own check decides, its own `git push` too. That check is a model's reading, no wall. **To have KOLONİ's judge look,
set How it runs to One session per agent** on the Models page. The providers you have keep the way they run; a new one of
Claude Code, Codex or Copilot starts at **Native** (on a model server of your own, as a session).

- **Codex**: KOLONİ sees its steps only after they ran, so KOLONİ's own limits are told to it, not enforced. On Windows
  its older sandbox does not close the network ([more](../use/permissions.md#codexs-own-check)).
- **Copilot**: KOLONİ gives it no sandbox any more. Its commands can read any file your account can and reach the
  internet, unless its own check refuses ([more](../use/permissions.md#copilots-own-check)).
- **A CLI without such a check stops at Full auto and says so** (too old, or your plan does not have it): update it, or
  run it as a session. A Codex with a sign-in of its own may need a
  Windows 11 update, or the command its message gives, run once as administrator.
- **On your own sign-in, Claude Code's and Codex's sessions now lie in your own `~/.claude` or `~/.codex`**, and KOLONİ
  never removes them there. If you do not want that, set **Sign-in** to **Its own for KOLONİ**
  ([more](../models/setup-cli.md#sessions-in-your-own-folder)).
- **A session goes on for the whole topic.** A long Copilot chat can cost more credits: **New topic** starts fresh.
- **Copilot run Native now counts in your token limits.** Work can stop where it did not before: raise a limit that is
  too low for it.

#### Look at once

- **Your roles' tools.** The Orchestrator may now write small changes and run commands itself, also where you had
  **Orchestrator delegates the work**. To stop that, untick **Write files**, **Edit files** and
  **Diagram pictures** on its Tools tab; while **Run commands** is ticked, a command can still change files. The
  Reviewer and Security reviewer get **Run commands**. What you had switched off on the Orchestrator (commands, web) was
  unticked on every role, so nothing more is open: switch the web on again on the Tools page and per role if you want it.
  **The browser is not carried so**: untick it on each role that should not have it
  ([Roles](../agents/roles.md#a-roles-panel)).
- **Tests.** KOLONİ runs none of its own any more: the agents run them. Set your test command on the Project page; one
  the Orchestrator had named is no longer read. If your machine cannot take two test suites at once, say so in the
  project's `AGENTS.md`.
- **`.koloni/tmp/`** is used no more: delete it. Its `browser/profile-*` folders hold sites' cookies and logins. Until
  then KOLONİ's file tools do not open those.
  A folder's `.koloni/settings.json` is read no more either; you may delete it.
- **Agents' temporary files** may now lie in the project, and `git add -A` takes them. Add a `.gitignore` line if you
  want them out.
- **Pull requests.** A project you had set to them before 0.2.0 is no longer told so: say "open a pull request".
- **Agents that change KOLONİ's own code or call its address** cannot do so any more, at either level ([What never
  runs](../use/permissions.md#what-never-runs)).

??? note "For scripts that use the API"

    Gone: `/api/recipes`, `/api/projects/{id}/recipes`, `/api/teams`, `/api/projects/{id}/shared`, `/api/test-load`,
    `POST /api/runs/{id}/ci/approve`, `/check/stop` and `/check/put-back`, the fields `teams`, `teams_mode`,
    `tests_found`, `test_runs`, `forget_tests_found`, `check_kinds`, `checked`, `passes`, `use_it` and `locked_tools`,
    and the `project.changed` event. A saved Auto-edit files, disposable deletes or Opening a sub-agent is refused by
    name.

#### Migrations { #021-migrations }

| Migration | What it does to your data |
|---|---|
| 0227 | Drops each project's **Run commands on**, Docker image and network access. An old command's row still shows its image. |
| 0228 | Every chat, and Settings' level for a new chat, moves to Full auto. Which were at Auto-edit files is not kept. |
| 0229 | Gives the built-in Reviewer and Security reviewer **Run commands**, unless you gave them a tool that writes a file. |
| 0230 | Rewrites a team lead's description where it was still KOLONİ's. (0233 then deletes the leads.) |
| 0231 | Drops **Who changes the files**. What the Orchestrator lacked of **Run commands**, **Search the web**, **Web requests** and **Read pages** is unticked on every other role; the two web tools are switched off on the Tools page too. |
| 0232 | A decision noted for you can say which earlier one it replaces. |
| 0233 | **Deletes recipes, teams, team leads and the built-in Judge role.** A role of your own named Judge stays. |
| 0234 | Ticks **Look up** and **Learn** on the roles that could already do them, and **Ask questions** on an expert that had it with no tile. |
| 0235 | Drops twelve settings that nothing read any more. |
| 0236 | Drops **Agents may delete what is disposable without asking** and its notes on old commands. |
| 0237 | Takes the `ask_folder` tool off every role: you add a folder with the folder button. |
| 0238 | Drops **Opening a sub-agent**. |
| 0239 | An agent keeps whether it ran on a provider paid per token. |
| 0240 | **Deletes the Always run rules** and the lines marked **Don't ask about this line again here**. |
| 0241 | A chat keeps which folders you only named in a message. Older chats' folders count as ones you listed. |
| 0242 | Drops **Hide secret files from commands**. |
| 0243 | An agent keeps how full its CLI's context was, and what Claude Code said the run is worth. |

### 0.2.0

<a id="0114"></a>

Coming from 0.1.13, keep [a copy of the database](#a-copy-of-your-own) from before the upgrade: going back needs it.

- **Each agent works on a git branch of its own**, `koloni/…`, in a worktree under your project's `.koloni/worktrees/`.
  Its work waits on a card until you or the Orchestrator take it in, also when you stop it. Agents work on while you talk
  ([Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background)).
- **Make your older projects git repositories.** A folder you open now gets `git init` and a first commit by itself; one
  you opened before does not. Until it is one, its agents write in the project folder itself, with no branch and no card.
  Press **Make this a git repository** on its Project page, or make a repository's first commit yourself.
- **KOLONİ's Undo is gone.** Say "take that back": the Orchestrator reverts the commit with git ([Taking work
  back](../use/chat-and-canvas.md#taking-work-back)).
- **☾ Away is gone.** To leave work running, say so in the chat and go ([Leaving work
  running](../automation/overnight.md)). What a night had parked never runs: ask for it again in its chat.
- **To-do starts nothing by itself.** Tell the Orchestrator which tasks to work on. A task left queued or doing just sits
  on the list. Work on a story's branch stays in git: merge it yourself, or ask.
- **Old cards.** A kept card has **Take in** and **Discard**. A file you changed since is listed under **Copy by hand**:
  copy it from the card's folder **before** you press Discard. A commit an old card offered and never made is gone: commit
  those files with git. No kept copy, worktree or branch is deleted by the upgrade. An
  agent's version of a file KOLONİ had put back, kept in `runtime/taken-back/`, is deleted once it is 14 days old.
- **No step limits.** What holds an agent is tokens, money and time. With no token limit and no budget set, only your
  provider's limit stops a chain of answers ([What stops an agent](../agents/step-limits.md)).
- **A web search asks a CLI first**, on your plan. To have KOLONİ's own search first, choose **The built-in search first,
  then a CLI** in Settings › Memory and web. Give your Claude Code or Codex provider a **Fast** model if its default is a
  dear one.
- **Read pages** is added to every role that has **Web requests**. On a Copilot provider each read is one premium request.
  Take it off where you do not want it.
- **Orchestrator model: automatic is gone.** Such a chat runs on its picked model.

??? note "For scripts that use the API"

    A message that does not come from KOLONİ's own page is refused (403), at every level. `choices` or `files` sent to
    `POST /api/merges/{id}/approve`, and `fix_rounds`, `after_change`, `git_commit`, `new_chat_lead_auto` or
    `finish_way` sent to a settings, project or chat PATCH, are refused (422). Gone (404): `/api/steps`,
    `GET /api/projects/{id}/pull-request`, `POST /api/runs/{id}/held/fix`, a merge's `/resolve` and `/commit`.
    `KOLONI_CLOCK` is not read.

#### Migrations { #020-migrations }

??? note "0217 to 0226"

    | Migration | What it does to your data |
    |---|---|
    | 0217 | A card keeps who took its work in, where it was not your click. |
    | 0218 | A project keeps what KOLONİ said when it made its folder a git repository. |
    | 0219 | Rewrites the Hive keeper's and the Scout's instructions, only where they were still KOLONİ's own. |
    | 0220 | A message keeps which of its characters you pasted. One from before counts as pasted, for a push. |
    | 0221 | A project keeps the remotes other than origin you let a push go to. None is filled in. |
    | 0222-0224 | An answer keeps what started it, and whether an agent worked on past it. |
    | 0225 | Moves the search order to a CLI first, also where you had chosen otherwise. Adds **Read pages** to every role that has **Web requests**. |
    | 0226 | A chat at Ask before changes moves to Auto-edit files (then, in 0.2.1, to Full auto). Which chats were at Ask is not kept. |

### 0.1.13

- **Look at Your preferences once** (Memory page). A line the Orchestrator had added by itself is marked **added by
  itself**. Agents read it, but the judges do not count it as your word until you press **Keep as mine**.
- **Full auto's judge is asked also when its plan is full or the month's budget is spent**, so it can spend credits.
  Give the Fast tier a model on a second provider: it is asked where the first has no room.
- **Copilot's `auto` is now `fusion`** ([One routed row](../models/copilot.md#one-routed-row-fusion)). The upgrade
  carries your row and every choice of it over. Where the provider had a `fusion` row already, that one stays and the
  `auto` row is dropped with its settings.

### 0.1.12

- **Two roles whose names read the same are told apart**: one keeps its name, the other gets " (renamed)". Your saved
  commands that named it by its exact name follow. Look at a command that spells it another way: it opens the role that
  kept the name.
- **Compare (`/compare`) is gone.** To try a task several ways, use
  [`/best`](../use/best-way.md).

### 0.1.11

Settings became one set for every project and every chat. Where your projects differed, the upgrade chose, and KOLONİ
does not show you what it chose. **Look at Settings once, at these first:**

- **Monthly budget** and **At most this many agents at work** are the **sum** of what your projects had: 25 and 10 became
  35, and one project may now spend all of it. Projects with no budget before, and chats with no folder, count toward it
  too. Lower it if the sum is more than you want to spend.
- **More than one currency**: the numbers were added as they are, and the budget is held for each currency on its own.
  If any price of yours is not in USD, work at the catalogue's USD price is not held by the budget: give those models a
  price of your own (Usage › **Set prices**).
- **Longest command** has no limit now, also where you had 10 minutes. Set one under Settings › When you're asked ›
  **More** if you want one ([what stops a command that hangs](known-limits.md#a-command-that-hangs)).
- **Show a desktop notification**, on in one project, is on in all. Agents may then show notices too.
- **The other limits** (tokens for a message, a discussion's tokens, the sub-agent limits) are the smallest any project
  had. **Full auto's judge** is on if any project had it on, **Let agy search too** only if every project had. Any other choice is the one you had set, from the
  project you used last.
- **New preferences from your words** starts at **Add them, tell me**: a plain rule you state is kept at once. Choose
  **Ask me first** to have a card.

A model whose name starts with `-` is no longer offered or started: remove it on the Models page and add it under its
right name.

??? note "For scripts that use the API"

    These need the app's own `Origin` header (403 otherwise): `POST /api/providers`, `PATCH /api/providers/{id}`,
    `PATCH /api/roles/{id}`, `POST /api/projects`, `PATCH /api/projects/{id}`, a chat's `provider_id` and `model_id`,
    and a file for a message ([What a request from elsewhere may still
    do](../security/model.md#what-a-request-from-elsewhere-may-still-do)).

### 0.1.10

**Keep a copy of the database yourself before you update**, with KOLONİ stopped: `runtime/data/koloni.db`, and
`koloni.db-wal` and `koloni.db-shm` where they lie beside it ([how](#a-copy-of-your-own)). The upgrade deletes what only
such a copy brings back:

- your **triggers** and their records;
- the **Observer** role and its observations on agents;
- the **notification address** (Slack, Discord). Copies of the database made before the upgrade still hold it: if it is a
  secret, delete them once you no longer need them;
- the vectors of the **search by meaning**, and the model chosen for it.

What else to know:

- **Project notes moved to Memory.** Where the Orchestrator had them on, their newest lines, up to 4,000 characters, are
  in the **Project notes** box. The rest is still in the folder's `.koloni/knowledge/project-notes/pages/`: add what you
  want to the box.
- **Rooms are gone**, and a room left running is ended. What was said in them stays in the database until 0.2.5, not on a page.
- **Goals on To-do are gone.** Their stories stand at the top of the list.
- **Copies and worktrees kept from before** stay where they were made, and are decided there ([where they
  are](../use/workspace.md#where-copies-and-worktrees-are)).

### 0.1.8

- **Qoder is no longer run.** Its provider is kept, switched off. If it was your default (the first on the Models page),
  make another one the default or delete it: until then the chats that run on the default fail. A chat or role set to
  Qoder fails until you pick another model ([Qoder](../models/setup-cli.md#qoder-is-no-longer-supported)).
- **Copilot on your GitHub account**: KOLONİ switches off the models your plan does not list. Look at the provider's
  **Models** tab.
- **Kept working copies** are listed in Settings › [Your data](../settings.md#your-data): discard what you no longer need.

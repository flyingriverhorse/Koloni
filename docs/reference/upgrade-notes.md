# Upgrade notes

## What happens when you upgrade

1. **Back up first.** The update script backs the database up to `runtime/data/backups/` before it pulls
   the new version. For more, use Settings › Your data › **Export everything**.
2. **Update**: stop KOLONİ, then run `./scripts/update.ps1` (Windows) or `./scripts/update.sh`. See
   [Backup and update](../backup-and-update.md).
3. **Start KOLONİ again.** If the new version changes the database, KOLONİ copies it to
   `runtime/data/backups/` and then upgrades it. It keeps the last five copies there, the update
   script's included; the copies it makes at the first start of a day (`daily-…`, the last three)
   are apart from those.

If something goes wrong, the copies in `runtime/data/backups/` are whole databases. Stop KOLONİ before you
put one back in place of `runtime/data/koloni.db`.

## Version by version

Only what needs your attention after an update; everything else is in the [Changelog](../changelog.md).

### 0.2.2

**Gemini's reading is gone, and its key is removed from KOLONİ.** Answers are read by a voice on this computer now, and
what you say is written down on it too; the browser's own speech is not used any more. Migration 0247 deletes the
**Gemini API key** you had saved for reading, with its model, voice and style. The copies of the database made before
the upgrade, in `runtime/data/backups/`, still hold it, as does any copy or export you keep elsewhere: **revoke the key at
Google** if you use it for nothing else - then no copy of it is worth anything. A Gemini model you added as a provider, and
agy, stay as they are.

**Voice needs its models once.** Until you download them (129 MB to read aloud, 0.6 GB more to listen), **Read aloud**,
**Auto-read** and **Dictate** open the window that does. This browser's Auto-read, **What is read**, **Rate** and **How the
Orchestrator speaks** are kept; the voice starts at the first of the ten, and the dictation language and pitch are
gone. Where nothing was chosen before, a summary is read. See [Voice](../use/voice.md).

**Reload a page left open from before the upgrade**: with Auto-read of a summary on, its messages are refused
until you do.

**Agents may write in `.koloni/`.** Before, no agent changed anything there. Now it is as any folder of the project -
`rules.md`, `knowledge/`, the new `specs/` and `plans/` - but for KOLONİ's own three: `worktrees/`, `copies/` and
`browser/`, which stay shut ([which](../use/permissions.md#the-folders-koloni)). What to know:

- An agent can change `.koloni/rules.md`, and the next agents are given what it says, in quotes, as the folder's
  rules - as with a `git pull` that changed it. Your own rules, saved on the Memory page, stay as you saved them, and
  Full auto's judge goes by those alone; the Memory page says where the two differ.
- `rm -rf .koloni`, or any command that takes the whole folder, is no longer refused by code: Full auto's judge decides,
  told what it takes with it. At Full access, where nobody looks, it runs.

**Plan first is one of three choices now**: **Before the work starts** - Off, Plan first or
[Spec and plan](../use/plan-first.md#spec-and-plan). Your chats keep what they had. For the API, a chat's
`plan_first` and the settings' `new_chat_plan_first` read `"off"`, `"plan"` or `"spec"`; `true` and `false` are still
taken. If you made a slash command of your own named `/spec`, the built-in one now comes before it: rename yours.

**Chats To-do worked in before 0.2.0** go on as any other chat: their answers are no longer given the
[job's notebook](../automation/todo.md#the-storys-notebook), nothing said there goes into it, and an answer's end
no longer moves the task. A task of an old night's job whose answer the update cuts off stays **doing**: change it on
To-do. The notes already there stay to read.

#### Agents can use your computer (Windows, Mac) { #022-computer }

Every role with the browser tools is given the [computer tools](../tools/computer.md) by the upgrade: its agents can see
and use the programs open on your computer, a program of yours only as Full auto's judge lets them. To have none of it,
switch **Use this computer** off on the Tools page, or take the tiles of the group **Computer** off a role. It needs one
more Python package on Windows, `comtypes`, which the update script installs.

On a Mac the tools are Experimental and do little until you give the program you start KOLONİ from (Terminal, say) two
permissions of macOS, **Accessibility** and **Screen Recording**: [what a Mac needs](../tools/computer.md#mac). KOLONİ
does not ask macOS for them by itself. The update script installs `pyobjc` there.

#### Migrations { #022-migrations }

| Migration | What it does to your data |
|---|---|
| 0244 | A new table, `ci_watches`: GitHub's checks KOLONİ watches for a chat, and how each watch ended. Nothing you have changes. Going back drops it: nothing is watched any more, and what was is not kept. |
| 0245 | **Plan first** becomes one of three choices, each kept as it was: on is **Plan first**, off is **Off**. Going back, **Spec and plan** is lost: such a chat is at off. |
| 0246 | A question of the Orchestrator's gets `pasted`: which characters of your answer you pasted into the message box. Empty for the answers you gave before. Going back drops it: an answer you pasted since then reads as typed. |
| 0247 | The Gemini API key saved for reading aloud, its model, voice and style are deleted; copies in `runtime/data/backups/` made before it still hold the key. A question keeps whether its answer was said aloud. Going back does not bring the key back. |
| 0248 | Every role that has the browser tools gets the computer tools too, your own roles included. Going back takes them off every role. |

### 0.2.1

#### Before you upgrade

Back up `runtime/data/koloni.db` first, with KOLONİ stopped (the update script does it too): this release
upgrades the database with migrations 0227 to 0243 ([the table](#021-migrations)), and going back to 0.2.0 does not
bring back which projects ran their commands in Docker, nor which chats were at Auto-edit files, nor your recipes,
teams and team leads.

**Write down which of your projects run their commands in Docker.** After the upgrade
nothing in KOLONİ says which they were. In 0.2.0 such a project shows a `docker` tag beside the folder button,
and its Project page › **Commands** › **Run commands on** has **Docker container** chosen.
[What changes for them](#no-docker).

**Recipes, teams and team leads are gone, and the upgrade deletes them.** Your saved recipes and teams, every
team's lead role - the ready teams' and the lead of each team you made, with anything you changed on it (its
instructions, description, tools, model, skills, MCP servers and knowledge links) - and the built-in Judge role are
deleted by migration 0233; a project folder's `.koloni/recipes/*.json` files are yours and stay on disk, read no
more. Write down a recipe, or a lead's instructions, you want to keep before you upgrade. What stays:
your roles, one flat list, each with its on / off switch - the Orchestrator opens the roles that are on as the work
needs them (an off one only where your message names it), each agent on a branch and card of its own; `/candidates`
and `/evolve` in a chat; one shared notebook a turn. To have work done in an order - a spec first, then the build,
then a review - say so in your message, or keep it as a preference or in the project's AGENTS.md. Gone with them:
the Agents page's **Recipes** tab and recipe editor (its ready recipes, **More ready recipes**, **Or write it**, a
folder's recipes), the ready teams (Web app, Docs, Quality) and the Agents page's team board, the chat's **Teams for this
chat** picker and a project's teams for its new chats (Settings' team rows too), a recipe's Candidates / Evolve step
and its Judge, the shared `contracts/` folder and work requests between teams, **Finish now** and a team's **Stop**,
History's teams and recipes boxes, and on the Canvas the team frames, the recipe strip, the Judge node and the Evolve
frame. The agents' tools `pick_teams`, `request_work`, `wait_for_team`, `read_shared` and `write_shared` are gone; for
the API, `/api/recipes`, `/api/projects/{id}/recipes`, `/api/teams`, a team's `/stop` and `/finish`,
`/api/projects/{id}/shared` and the `teams` / `teams_mode` fields (the CHANGELOG lists each). An old chat shows its agents without team frames or a step strip. A page left open from before that
changes a chat's or a project's teams is refused by name: reload it.

**A chat at Auto-edit is at Full auto now: it no longer asks before a command.** Auto-edit files is gone, and
every chat is at Full auto after the upgrade - Settings' level for a new chat too, and a chat
KOLONİ opens itself or one asked for from outside its page. An ordinary command runs without a card; Full auto's
judge looks at the rest ([Permission levels](../use/permissions.md)) - no command waits on a card (below), nor a
web request, an MCP tool, a site's page or a skill an agent adds (below), nor a step of a CLI run **Native** with its own
tools (its own check decides: below). What still asks on a card at Full auto:
Plan first's plan (a sub-agent's opening and a paid model no longer: below). A sub-agent's question
goes to the Orchestrator, which answers it or asks you (below). If you chose "Everything waits for you" (now **Its question
waits for you**) and worked at Auto-edit, this is new for you. In a chat that was at Auto-edit, an agent that
outlives its answer, or an answer KOLONİ wakes while you are not at the page, no longer stops at its first command: a
plain line runs, a harmful one goes to the judge. Cards that lived only at Auto-edit are gone: **Create this role?**
(a role an agent proposes is made at once), **Search the web?**, a plain GET's request card, an unlisted site's card
and the test line's **Use it?**. KOLONİ's own file tools stay in the project folder unless Full auto's judge lets a step
outside through; a command's line is read as text
- no wall against a command written to hide, nor a sandbox: if you kept a chat at Auto-edit for its command cards,
look at the [security model](../security/model.md#the-short-version) before you work in it again.

**Claude Code run Native is checked by its own check now.** An agent on a Claude Code provider run **Native** no longer
asks KOLONİ before its own tools: KOLONİ's judge does not look at them and no card asks you. In a Full auto chat Claude
Code runs in its auto mode - a check by a model of Claude's, no wall -, in a Full access chat with no check. What asked
on a card before (a secret file, a path outside the project, a file that steers agents, its own settings) is its own
check's to decide, and so is its own `git push`, which KOLONİ refused before. KOLONİ still records its tools and refuses
what reaches its own data, what the role may not do, and, by its file tools from a working copy, a read or a write of
the project itself, another agent's copy or a [secret place](../use/workspace.md#working-copies) (a command is its own check's). If you want KOLONİ's judge to look, set **How it runs** to
**One session per agent**. Where auto mode is not on offer (an older Claude Code, your plan, a model server
of your own), a native run stops and says so ([its own check](../use/permissions.md#claude-codes-own-check)).

**agy works as a session too, and run Native is checked by its own check now.** An agy provider you add starts at **One
session per agent**, with KOLONİ's tools and KOLONİ's judge; one on the Models page keeps the way it runs, **Reads with its
own tools** among them. Run **Native** it no longer asks KOLONİ on a card: in a Full auto chat agy runs in its own auto
mode - a check by a model, no wall, its file tools outside its sandbox -, in a Full access chat with no check, and tools of
its own that KOLONİ refused before (its sub-agents, browser and workflows) are its check's to decide. An agy without that mode (1.5.18)
stops at Full auto and says so: update it, run it as a session, or use Full access ([its own
check](../use/permissions.md#agys-own-check)). agy stays experimental, and Google's terms still forbid it.

**Codex run Native is checked by its own sandbox and review now.** An agent on a Codex provider run **Native** no longer
goes to KOLONİ's judge, and no card asks you. In a Full auto chat its commands and patches run in Codex's own sandbox,
and what asks to leave it is decided by Codex's own review (`auto_review`, a check by a model of OpenAI's); **KOLONİ sees
its steps only after they ran**, so KOLONİ's own limits - its data folder, its code, web tools you switched off - are
told to Codex, no longer enforced there. On Windows Codex's older sandbox does not close the network: a command reaches the
internet with no review (measured with Codex 0.179.0); in Windows' own, which a sign-in for KOLONİ alone uses, it does not. In a Full access chat Codex runs with no sandbox and no review, and asks KOLONİ
before its commands and patches, which refuses only its own limits: KOLONİ sees more of it there than at Full auto. Its
`git push`, refused by KOLONİ before, is its own. If you want KOLONİ's judge to look, set **How it runs** to **One
session per agent**. Where Codex does not offer its review (an older Codex, your account, a model server of
your own), a native run stops and says so ([its own check](../use/permissions.md#codexs-own-check)). With **Sign-in: Its
own for KOLONİ** it stops on an older Windows too: update Windows 11, or run the command the message gives, once, as
administrator ([Codex's sandbox](../models/setup-cli.md#codex)).

**GitHub Copilot CLI run Native is checked by its own check now, and a new Copilot provider starts at Native.** One
you already have keeps the way it runs, and on a model server of your own a new one starts as a session. An agent on a
Copilot provider run **Native** no longer goes to KOLONİ's judge, and no card asks you. In a Full auto chat Copilot's
own check - its `assisted` mode, a check by a model, no wall - looks at each step; in a Full access chat it works with
no check. What asked on a card before (a secret file, a path outside the project, a file
that steers agents) is its own check's to decide, and so is its own `git push`, which KOLONİ refused before. KOLONİ
still sees each step before it runs, records it, and refuses what reaches its own data, what the role may not do, and
by its file tools from a working copy, a read or a write of
the project itself, another agent's copy or a [secret place](../use/workspace.md#working-copies) (a command is its own check's); if a step ever runs
past KOLONİ's hook, the run is stopped after it. KOLONİ gives it no sandbox any more, at either
level, as Copilot itself has none unless asked: a write outside the project was refused in it even when you asked for
it, and a program kept outside the project may not run there. So its commands can read any file your account can and reach the internet, unless that check
refuses; and a session kept from before starts anew, once, told the whole chat. Settings' **Hide secret files from
commands**, which covered that sandbox alone, is gone with it (migration 0242). If you want KOLONİ's judge to look,
set **How it runs** to **One session per agent**. A Copilot older than 1.0.114, or one without that mode, is stopped before it acts and says so:
update it, or run it as a session ([its own check](../use/permissions.md#copilots-own-check)).

**A CLI's session goes on for the whole topic, on your own sign-in too.** GitHub Copilot, Claude Code and Codex go on in
their session from one answer of a topic to the next, run **Native** or as **One session per agent** (which started anew
each answer before), and none is started anew once it is large: the CLI compacts it itself. **On your own sign-in**, the
default, Claude Code and Codex started each answer anew and left nothing behind. Now KOLONİ's sessions lie in your own
`~/.claude` or `~/.codex`, `claude --resume` or `codex resume` can list them, and KOLONİ never removes them there. If you
do not want that, set **Sign-in** to **Its own for KOLONİ** ([more](../models/setup-cli.md#sessions-in-your-own-folder)).
A long Copilot chat can cost more credits; **New topic** starts fresh ([Going on from the last
answer](../models/setup-cli.md#going-on-from-the-last-turn)). **Compact now** is gone for an Orchestrator on a CLI: a
line in its place says who compacts it.

**A CLI provider's Setup box takes the place of Log in to … for this provider.** On the Models page it says whether the
CLI is installed and signed in, and gives the command for what is missing ([The Setup
box](../models/setup-cli.md#the-setup-box)).

**No file tool of KOLONİ's waits on a card either**. A secret file read or written with a file
tool, a file that steers agents, a read or a change outside the project (a folder listed to read in only too) and a
file of a CLI's settings for the whole computer go to Full auto's judge, told what KOLONİ found - its fine runs it,
its risky refuses it (ask again in your own words), and where it cannot look, or is switched off, it runs and its
row says so. The 20-reads-an-answer limit is gone, the system's and installed programs' folders and a file right in
your home folder are judged (your key folders, browser profiles, the CLIs' sign-ins - Claude Code's
`~/.claude.json` too - and your OS's key stores stay never opened), a write into any `.koloni/` never runs, a file
you attach with a secret's name is sent to the model (masked), and agents can no longer ask for a folder: add one
yourself with the folder button. What a CLI run **Native** does with its own tools is its own check's (above). See [A file step outside the
ordinary](../use/permissions.md#a-file-step-outside-the-ordinary).

**Breaking: no web request, MCP tool, site's page or skill waits on a card either**. There is no card
now before a web request with a body, a header or another verb is sent (**Make this request?**), before a tool of an
MCP server you have not trusted, or one you marked **Ask**, is called (**Allow this?**) or such a server is started
from files agents can change (**Start it anyway?**), before a site you marked **Ask first** is opened or a form, a
password, a sign-in or a payment on a site's page is done (**Open this site?**, **Send this form?** and the like), and
before a skill an agent adds is added (**Add this skill?**). Each goes to Full auto's judge, told what KOLONİ saw - a
payment is fine only on your own words for that very payment -: its fine runs it, its risky refuses it (ask again in
your own words), and where it cannot look, or is switched off, it runs and its row says so. **A send is not undone**,
nor what an MCP tool did where its server reaches. Your **Ask** marks and **Ask first** sites stay: they now mean "the
judge decides in my place, told I marked it". A skill an agent adds asks for its scripts (each run judged) until you
tick **Run the scripts … without asking** on the Tools page. The Tools page's **Proposed by agents** and the "Allow GET
to a host" boxes are gone (a GET never needed a rule; an old one says it covers nothing now). Where you want none of
it, switch the web tools or the server off on the Tools page. A page left open from before that answers such a card
is told so (410): reload it. See [A web send, an MCP call, a site's page, a
skill](../use/permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill).

**No command waits on a card at Full auto.** The command card is gone - **Run once**, **Always run**, **Reject**,
**Don't ask about this line again here** and **Allow such deletes in every project** with it - and so is Settings ›
When you're asked › More › **When the judge finds a command risky** (**Refuse and go on** / **Ask me**): a "risky" is
always refused now. What the card used to ask about - a path outside the project, a file named like a secret, a line
KOLONİ cannot read, a sub-agent reaching outside its copy, a branch another agent works on, a steering file, git's
config or a patch written by a command, a program stopped by name, a send off the machine - is now a fact KOLONİ tells Full auto's judge. Its **fine** runs the command; its **risky** refuses it - its
row says why, and you ask for it again in your own words; where it **cannot look**
(no judge model, no answer, no room, past the token limit) the command runs on its agent's own reading and its row
and the chat say so; with the judge off, one that harms or that KOLONİ found a fact about says "not judged: Full auto's
judge is off". A skill's script without your leave (its skill changed since it was added, or you unticked its box) no
longer waits on a card either: the judge looks at it, told why. A few things never run, whatever is said, and their row says "Not run: …": the internet
with web access off, a change of `.koloni/`, a path inside KOLONİ's own data, shutting the machine down, a stop that
may stop KOLONİ itself. A delete of the whole folder or of git's ignored files is the judge's, told it takes `.koloni/`
with it
([What never runs](../use/permissions.md#what-never-runs)). If no Judge model can be asked on your machine (none
chosen, none in the Fast tier), every such command now runs unlooked-at - choose one in Settings. A page left open from before that still runs or rejects a command's card is told to
reload. What this costs is said once, plainly, in [The judge is not a wall](../use/permissions.md#the-judge-is-not-a-wall).

- **Breaking: your old Always run rules are gone.** The rules a chat kept with **Always run**, and the lines marked
  **Don't ask about this line again here** on a judge's card, are dropped with the upgrade (migration 0240): those
  commands are read like any other. Ordinary work still runs unasked (`npm test`, `npm run build`, `pytest`, `cargo
  test`, `ruff check .`, a read); a line that is not - `make build`, `uv run pytest`, `python gen.py`, `npx tsc`,
  `dotnet test` - now goes to Full auto's judge each time, where a rule let it by before. The
  Project page's **Runs without asking** lists each chat's requests and the project's sites only. A page left open
  from before that removes a rule is told to reload.
- **Background commands have no count of their own.** **Agents at the same time** no longer also caps how many
  commands an agent runs in the background: each says its id, and **Stop**, its `stop_command` or the answer's end
  stops it.
- **Not done and its Allow and go on are gone.** What Full auto's judge refused, and the reads outside the project
  that were not read, are no longer a "Not done: N" row under **Decided for you** with **Allow and go on** / **Leave**:
  as in a Claude Code session, the refused command's row says why, the agent's answer says what was not done, and you
  ask for it again in your own words - the judge reads your new message when it looks again; a read outside the
  project, naming the file's full path, which opens its folder to read ([A refused command](../use/permissions.md#not-done-this-turn)). An older chat's refused commands no longer wait for
  an **OK**; one that ran on your Allow before still says so on its record. A page left open from before that says
  Allow or Leave is told to reload.
- **Settings › When you're asked › When you're away** stays, with a new meaning: when you do not answer the
  Orchestrator's own question in its minutes (a new KOLONİ: 5), its question comes back to it - it decides what can
  be undone itself, notes it under **Decided for you**, leaves what goes out or cannot be undone (a push, a send, a
  delete, spending) for you and says so in its answer; its card closes as not answered. With **Its question waits
  for you** (before: "A sub-agent to open waits for you") it waits as long as it takes. Your choice and minutes are
  kept. **Minutes set to 0 now mean its question goes on at once**: set more, or choose **Its question waits for
  you**, if you want to answer it. Its minutes open nothing else: KOLONİ's own cards (a secret
  KOLONİ asks you for, finished work) wait for you at either choice
  ([When you are not at the screen](../automation/answering-for-you.md#when-you-are-not-at-the-screen)).
- **No model answers anything "for you" any more**, and the **Change →** button of such an answer under **Decided
  for you** is gone: an earlier version's row keeps **OK**, and **Change and redo →** once its agent has finished.
  An old chat's card that a version before answered for you still shows, as text.
- **A sub-agent's question goes to the Orchestrator, in its own session.** It answers in its own words - never
  taken as yours: no card, no row under **Decided for you** - or asks you itself and passes your answer on. Before,
  a one-off call of its model, with no tools and not this chat's words, answered for you at once. An agent's
  question never makes a card for you any more: where nobody answers it, the agent goes on without an answer
  and the chat says so in a line you can answer in a message. The
  expert's **Add this to the guide?** card is gone: its answer says what to add, and whoever asked it decides or
  asks you ([Answering for you](../automation/answering-for-you.md)). Settings › How agents
  work › **A new chat starts with** has its level row again: Full auto, or Full access (below).
- A page left open from before that sends Auto-edit (its level, a message, a plan approved) is told "Auto-edit is
  gone in 0.2.1 - a chat is at Full auto or Full access now" and does nothing: reload it.
- **New: Full access**, a second level above Full auto, picked per chat: no judge, no card, no push question, and
  KOLONİ's file tools open what Full auto never opens (key folders, CLIs' logins, browser profiles) - but never
  KOLONİ's own data and records. Nothing changes until you pick it: every chat stays at Full auto. A provider may
  start chats on its models at it (Models page). It holds for an answer you start: one an agent's report wakes, or an
  agent that works on after its answer, goes at Full auto. It is not offered while KOLONİ runs as administrator (root), and
  a chat KOLONİ or a request from elsewhere opens starts at Full auto ([Full access](../use/permissions.md#full-access)).
- **No command changes KOLONİ's own code or reaches its skills store or its address, at either level** (its port on
  `127.0.0.1`, `localhost`, this machine's name): the row says "Not run: …". A plain read of the code and the rest of
  the runtime folder (KOLONİ's log, attachments, working copies) are no such thing; that folder itself taken whole
  (`cp -r`, `rm -rf`) is refused at Full access, and the judge's at Full auto. If agents of yours change KOLONİ's
  own checkout or call its API, that ends here ([What never runs](../use/permissions.md#what-never-runs)).

- <a id="no-docker"></a>**Commands no longer run in Docker.** A project set to run its agents' commands in a Docker container runs
  them on this machine after the upgrade, as you: with your files, your network and your environment (less the
  secret variables KOLONİ holds back). Nothing asks you about it at the start. For such a project this also
  lifts what the container held back:
    - with **Allow network access** off, web searches and requests, the agents' browser and a knowledge's
      **Learn** were refused; they are not now;
    - your MCP servers' tools are offered to its agents, a skill's scripts run, and a command may keep running
      (a dev server);
    - at Full auto a push goes on your word, as in any other project ([one key](../use/permissions.md#two-keys-for-a-push));
    - its secret files are no longer emptied for commands (**Hide secret files from commands** is gone);
    - a container a command of the older KOLONİ left running is not stopped at the first start; `docker ps`
      lists it as `koloni-…`.

    What such a project had given its agents comes along to this machine, besides each chat's permission level:
    the sites you allowed, and a skill's leave to run its scripts without
    asking. Look at those in the projects you wrote down before you work in them again. KOLONİ has no wall at
    Full auto: a command reaches whatever the account KOLONİ runs as can reach. A separate OS account, a
    virtual machine or KOLONİ's own Docker image narrows that; KOLONİ does not set it up or check it
    ([Security model](../security/model.md#the-short-version)).

    What is left of it: the commands such a project ran keep their rows, still labelled Docker with their image;
    the copy of the database KOLONİ makes before the upgrade (`runtime/data/backups/koloni-0226-….db`) still
    holds the setting; and a folder's `.koloni/settings.json`, if KOLONİ had written one, stays, read no more.
- **A Reviewer's commands are its Run commands tile.** The built-in Reviewer and Security reviewer come with
  **Run commands** ticked, and the upgrade ticks it on yours (unless you gave the role a tool that writes a
  file); untick it on the role's Tools tab to keep it from running commands. Its commands are no longer held
  to a list of reads: each is judged as any agent's where it works, so a Reviewer's `git stash` in
  another agent's working copy goes to Full auto's judge, told it reaches outside its copy; its git reads
  are any agent's, where git tracks a secret too. What its command writes in another agent's working copy
  stays on that agent's branch, on its card - nothing puts it back. On Claude Code it has its Bash; Write
  and Edit stay withheld; on Codex its shell in the read-only sandbox, where a read that Codex's own
  rules allow runs without KOLONİ being asked, as for an Orchestrator on Codex.
  On agy in either mode it is looked at as any agy agent that may change the project, so a file
  someone else changes in the project while it runs can be put down to it
  ([Roles](../agents/roles.md#a-roles-panel)).
- **KOLONİ runs no test of a candidate's.** `/candidates` and `/evolve` in a chat no longer run the project's
  tests in each candidate's copy: a candidate whose change breaks a test is no longer out of KOLONİ's order for it,
  and "tests passed" no longer ranks one above another. The order goes by the score and the smaller
  change; what each candidate ran is in its report, with KOLONİ's record of its commands under it.
  What a candidate changed in the tests, in what steers them or in what the measure runs is said beside it
  by file name and no longer puts it behind another or holds its score back: `/evolve`'s best is the highest
  score, and the Orchestrator judges whether that score was earned ([KOLONİ's
  evidence](../use/candidates.md#kolonis-evidence)). A score at the target no longer ends an `/evolve`:
  after each round the Orchestrator runs another or ends it, and the chat says which and why
  ([Evolve](../use/candidates.md#evolve)).
- **A wish you say for every project is added without word rules.** At **Add them, tell me** your own sentence
  goes into Your preferences with **Undo** also where it names a push, a pull request or a merge, holds code, stands
  in a longer message, is a piece of a sentence, words you showed or words you pasted - before, each of those
  waited on a card. Such a line still counts nowhere KOLONİ decides (Full auto's judge, the push question) until
  you press **Keep as mine**; a piece of a sentence, words you showed or pasted are said wherever one click keeps
  or confirms the line, and never get **This project**. A wish for this project, and every wish at **Ask me first**, waits on its card as before
  ([Memory](../memory.md#who-writes-what)).
- **What reads like orders is kept and marked, not refused - but for a preference.** An agent's memory note (or
  its subject, or its file's path), To-do task, change of a task, assessment or notebook line whose words read
  like orders to a model is kept: its row says "Its words look like they try to give the agent orders (rules:
  …)", the chat warns you as before for a task, and a model is handed it after KOLONİ's note to treat it as data.
  Before, the note and the change were refused, the task waited as a proposal and the notebook line was left out.
  A task proposed so before the upgrade still waits under Waiting for your word, with **Add to To-do** and **Not
  wanted**. A preference the Orchestrator would suggest is still refused for such words: a confirmed preference
  is read by the judges ([Security model](../security/model.md#outside-content)).
- **The Orchestrator can now do small jobs itself on every install.** Settings › How agents work › **Who changes
  the files** is gone: what the Orchestrator may do is its role's Tools tiles, as for any role. As it comes it has
  every tile, so after the upgrade it writes a small change itself and decides what to hand on - also where you
  had **Orchestrator delegates the work** (the old default, which KOLONİ cannot tell from a choice). To have it hand
  every job to a sub-agent, untick its write tiles (**Write files**, **Edit files**, **Diagram pictures**) on its
  Tools tab (Agents page), or say so in your preferences. Without them it still runs commands where **Run commands** is ticked, reads the web and opens agents;
  a command can change files then, except on Codex, which starts in its read-only sandbox (its commands
  write nothing, test caches included). Write tiles you had
  unticked on it stay unticked, and instructions you wrote for it are not touched
  ([Roles](../agents/roles.md#a-roles-panel)).
- **A sub-agent has its own role's tiles, no longer capped by the Orchestrator's.** What you had switched off on
  the Orchestrator for everyone - commands, web - stays off: KOLONİ unticked it on each role, and switched
  **Search the web** or **Web requests** off on the [Tools page](../tools/built-in.md) where the Orchestrator lacked
  it, so an expert - whose search while answering follows its knowledge, not a tile (its learning is its **Learn**
  tile since migration 0234) - reaches the web no more than before either. Nothing an agent or an expert can reach changes at the
  upgrade. To give web access back: switch it on on the Tools page, then tick it on the roles that should have it.
  Commands come back per role on the Agents page. Browser tiles are not carried so: a browser tile unticked on the
  Orchestrator no longer keeps the browser from roles that hold it - untick it on those roles. A role an agent
  makes gets no tool its maker's role lacks.
- **An expert's tools are its tiles, and the Planner has an off switch.** **Look up** and **Learn** are tiles now
  (Memory group), offered only to a role that uses a knowledge here; migration 0234 ticks them where a role was
  given them before with no tile, so nothing it could do is lost. "An expert reads only" is gone: any role, a
  built-in one too, may use a knowledge in **Full**, and an expert may be given **Write files** or **Run commands**
  as any role. The Planner can be switched off as any role (only the Orchestrator is always on); off, it opens only
  where your message names it - **Plan first** is the Orchestrator's own step and plans without it
  ([Roles](../agents/roles.md#a-roles-panel)).
- **A Claude Code Orchestrator's own tools go at Full auto without a card**, as any agent's (before, an
  Orchestrator that handed code on was asked on a card). So does a tool of your own MCP servers with **Use my
  own Claude Code setup** (a pull request, a chat post), for every agent that may both write and run commands,
  as in a Claude Code session: where an Orchestrator that handed code on used to ask, it now goes unasked, on the
  agent's record. An agent without those tiles is still refused it in words.
- **A push at Full auto goes on one key, with no card.** Until 0.2.0 a push went with no
  card only on two keys - Full auto's judge's **fine** and a sentence you typed asking for it -, and only with a
  judge model measured for that second question (Codex's `gpt-6.2-astra`, Claude Code's `sonnet`); with any other,
  and wherever either key was missing, it waited on its card. Now one question decides it, asked of whichever model
  is your judge: do your own words in this chat ask for this very push? **Whether they do is the judge model's
  reading alone**: KOLONİ shows it the facts (the push's kind, the work in hand, what already went out in the
  answer, who started it, which message each line is of, what you pasted or showed in a fence) and checks
  nothing of its yes but its own fields. Its yes runs the push; its **no refuses it - no card -** and the agent
  is told why and not to try it again another way in that answer; you can ask for it in a new message.
  **Where the judge cannot look** - no judge model, a failed or late request, an empty answer - **an ordinary
  push of the branch, or a pull request, goes on the Orchestrator's own reading of your words**, said plainly
  on its row and in Decided for you (a force push, main, a tag, a delete or another remote is refused); a
  newest message longer than the question reads whole is a no (ask in a short message). A push KOLONİ cannot
  read is refused, saying why (a CLI run Native pushes with its own `git push` as its own check lets it); a
  sub-agent's push from its own branch worktree, and one in an answer KOLONİ started, are asked the same
  question. `take_in`'s pull request and the git tool's go on the same question, of what is really sent, and keep
  their title and body on record as sent. **"Push it when the tests pass" is a plain yes now**: the Orchestrator runs
  the tests first, as its own step - KOLONİ no longer states a tests fact to the question nor holds a push where
  tests went away. Your saved preferences and the project's rules are shown to the question as words that can only
  take an ask back. Full auto's judge's switch does not touch a push: off, the push question is asked all the same
  ([One key for a push](../use/permissions.md#two-keys-for-a-push)).
- **More pushes are asked, fewer refused in code.** A force push of `main` and a push of another branch than the one
  open in the project now go on the same question where your words name them ("force push main to origin"); a push of
  more than 50 commits is asked too, the judge told how many it sends. What stays refused: an agent's push from its
  working copy of any branch but its own, origin's default branch sent to another remote, and - where the judge
  cannot look - a force push, `main`, another branch, a tag, a delete or another remote. An answer you give on the
  Orchestrator's own question card counts as your words for a push; when a push was refused and nothing sent it after,
  the answer ends "Not pushed: …" ([A push of your feature branch](../use/permissions.md#a-push-of-your-feature-branch)).
- **A file named like a secret on an agent's branch no longer waits for you alone.** A sample `.env` an agent
  committed goes on its branch as any file; the Orchestrator is told its name once and may then take the work in. A
  file holding a secret KOLONİ knows is still held back. A lockfile at the project root no longer holds a branch
  either ([A finished branch waits on its card](../use/workspace.md#a-finished-branch-waits-on-its-card)).
- **A used-up plan with credits now spends them on KOLONİ's own asks too**: the advisor, the push question's judge,
  the providers tried for an agent whose model failed, and the answer a report wakes. Before, they stopped at the full
  window ([Plan meters](../models/providers.md#plan-meters)).
- **Fewer of KOLONİ's own counts stop an answer.** A tenth decision noted for you, a tenth task added to To-do, a
  third preference suggested, a second discussion at once, a sub-agent on another provider with no reason given, a
  note about lines not read with `read_file`: each goes through now and shows where it always did. The advisor is
  counted only where it is paid per token: Settings › How agents work › More › **Advisor asks in one answer, where it
  is paid per token** (3) ([What stops an agent](../agents/step-limits.md)).
- **Every role's tiles are yours.** The Coder, Tester, Reviewer, Debugger and Security reviewer have no greyed tiles
  and can be switched off (only the Orchestrator stays on); the roles API no longer serves `locked_tools`.
  A role you switched off opens only where words you typed name it - its name in text you pasted no longer opens it
  ([Roles](../agents/roles.md#a-roles-panel)).
- **The Chats page lists the open project's chats**, with **Now this project** over them; **Projects** › **All
  projects** shows every folder as before ([Chats](../use/chats.md)).
- **A project that chose pull requests before 0.2.0 is told nothing of it.** The Orchestrator was told that choice
  each answer; no screen showed it, so it is read no more: say "open a pull request" in your message.
- **A folder's `.koloni/settings.json` is read no more.** It held only where commands run; the file is left as
  it is, and you may delete it. A page left open from before that saves one of those settings is refused by
  name: reload it.
- **KOLONİ runs no tests of its own any more, and an answer has no Checked section.** The Orchestrator runs the
  project's tests itself where they are worth running - your test command on the Project page where you set one,
  else as the project's own files run them - and says what ran; each command's row shows how it ended. Gone with
  it: `run_checks`, `try_changes_together`, **Check by kind of work**, **KOLONİ's test runs at once** and **Test
  processes per run**, the Canvas's **Checks** box and the Inspector's Checks panel, the command the Orchestrator
  named for a project (the Project page's **Named by the Orchestrator** and its **Use it?** card), **Run these**,
  **Stop this check** and **Put back** -
  and what KOLONİ's own runs measured: the coverage of the changed lines, the reruns that told a flaky or
  already-failing test from a new failure, the count of tests held against the last passing run, and the rows for
  new and removed tests. For the API: `POST /api/runs/{id}/ci/approve`, `/check/stop`, `/check/put-back`, `/api/test-load`, a project's
  `tests_found`, `test_runs` and `forget_tests_found`, the settings' `check_kinds`, a message's `checked` and `passes`, a
  command's `use_it` and the `project.changed` event go too - the settings' `check_kinds` column with migration
  0235, the others with no migration: their columns stay, read by nothing.
  A command the Orchestrator named before is no longer read: set it on the Project page if you want it told. If
  your machine cannot take two whole test suites at once, say so in the project's AGENTS.md. Old chats open as they
  were, their Checked rows kept on record but not shown. A page left open from before that saves **Check by kind
  of work** is refused: reload it.
- **Fewer of KOLONİ's own rules stand between the Orchestrator and its judgement.** Each was a refusal or a line
  of KOLONİ's own that no other agent app has; what they decided is now the model's, on record and in sight. Gone:
  the line "Reviewer was not opened." under an answer; the refusal of an Orchestrator's question whose options
  read like a card's buttons ("Take in", "Discard") while a card waits; the git tool's refusal to stage or commit
  a file named like a secret (it stages and commits it and names it; a push names such files to the judge
  where one looks, and on its record and row in every case; a hard link is still left out); the count of a chat's web searches (10) and requests (30) a minute (desktop
  notifications stay at 6); the refusal of `remember` to an agent answering a message or in a discussion, and of
  `learn` to an expert answering a message; the refusal to open again a To-do task you marked done (the change is
  on its log and under Decided for you); and the refusal to hand on a reviewer's suggestions with `findings_from`
  (now every finding is handed on, a suggestion marked so). Migration 0235 drops twelve settings' columns nothing
  read since 0.2.0 or 0.2.1 (the table below).
- **Agents have no scratch folder of KOLONİ's, and Settings' disposable deletes are gone.** `.koloni/tmp/` is
  `.koloni` as the rest of it: an agent's write, delete or run there is not run, and agents are told nothing about
  temporary files - they put them where they see fit, in the project too: such files now show in git status and on
  an agent's branch card, and an agent's `git add -A` takes them. Add a `.gitignore` line if you want them out. Codex
  runs with the temporary folder it has in your own terminal (KOLONİ no longer points its `TMP` / `TEMP` / `TMPDIR`
  into the project). KOLONİ's own browser profiles and screenshots are in `.koloni/browser/` now, the copies of
  images an agent looked at in `.koloni/images/`; screenshots and images shown under an older answer's steps are not
  shown again. **Your existing `.koloni/tmp/` may be deleted**: KOLONİ writes there no more; its `browser/profile-*`
  held sites' cookies and logins (it stays fenced from agents' tools until you delete it). Settings › When you're
  asked › More › **Agents may delete what is disposable without asking** is gone, with the record of what of a
  command was disposable (migration 0236): every delete goes to Full auto's judge. An old command's row that ran
  as disposable shows no note of it. A page left open from before that saves the switch is refused (422): reload it.
- **Nothing asks you before a sub-agent opens, and Settings' Opening a sub-agent is gone.** No **Open this
  sub-agent?** card: not at **Always ask**, not for a model the Orchestrator picked, and not for one on a provider
  paid per token - KOLONİ's move of an agent there (its first model had no room) or the Orchestrator's pick of one.
  What you lose: you are no longer asked before an agent runs on a provider paid per token; its row is marked
  **paid per token**, its window's **Details** say which ("… is paid per token, … is not"), and the Orchestrator is
  told the same as it starts. Within one answer, what holds it is yours to set: Settings › Limits and money › **Sub-agents per request** (6 at first) and **Sub-agent levels**, **Stop the work on a message over this many tokens** (none at first), a role's **At most this many tokens**, and a provider's day or month limit (no agent opens on a provider past it). **Stop the work on a message over this many tokens** is the one that stops a whole answer in its middle - a CLI run **Native** by its own tokens only before an answer begins - (a role's limit stops that agent alone). The monthly [budget](../money/usage.md) is checked before a new message and before a woken answer, not in the middle of one, and counts only models with a price. With no budget and no token limit set, a chain of answers is held only by each answer's own **Sub-agents per request**, a provider's limit where set, and each agent's time limits (**Stuck after this many minutes with no progress**, **A background agent runs at most (hours)**). Set a budget and a token limit if you relied on the card. Settings › When you're asked › **Opening a sub-agent**
  (`app_settings.spawn_approval`) is dropped by migration 0238; a page left open from before that saves it is
  refused (422), as is the old **Open agent** / **Reject** (410): reload it. A sub-agent Claude Code or Copilot opens
  by itself is never asked about either. An old chat's agent that waited on the card when KOLONİ stopped reads
  "rejected", as before; old answers of the card stay under Decided for you
  ([Sub-agents](../use/permissions.md#sub-agents)).
- **KOLONİ stops no agent for going round in circles or moving nothing, and asks you nothing about it.** An agent
  that repeats itself is told what it repeats, and so is the agent that opened it, which decides when it reads
  that - at its next step, or with the agent's report where it waits for it; a watched
  sub-agent quiet for 10 minutes is told so, and its opener too. No **Go on** / **Stop here** card comes for the
  Orchestrator, and no card before a role stopped twice is opened again. What holds a long or repeating agent is the
  token limit per message and **Stop** (the budget is checked only before the next message or woken answer) - set **Stop the work on a message over this many tokens** if you
  leave work running without one. An agent that works on after its answer is still stopped at **Stuck after**
  minutes. Old chats show their old cards and "stopped going round in circles" lines as they were
  ([What stops an agent](../agents/step-limits.md#when-an-agent-goes-round-in-circles)).

**Show experimental features is gone.** The Models page always offers everything: Claude Code's and Codex's
**Native** as usual choices in **How it runs** (Copilot's too), and agy under **Experimental**
([Experimental CLIs](../models/setup-cli.md#experimental-clis)). **Let agy search too** shows where you have
an agy provider.

**GitHub Copilot CLI's tokens count in your token limits now.** Run **Native**, today's Copilot says them only with its
model calls, and KOLONİ did not read them there: they were "–" and held by no limit. Now they count toward Settings ›
Limits and money › **Stop the work on a message over this many tokens** and a role's **At most this many tokens**, so
work on Copilot can stop where it did not before - before its next answer begins, not in the middle of one: raise a limit you set too low for it
([What each CLI says](../money/usage.md#what-each-cli-says)).

**A new Claude Code or Codex provider starts at Native.** One you add, and one KOLONİ adds at its first start,
runs **Native**; one already on the Models page keeps the way it runs. On a model server of your own a new one
starts at **One session per agent**. To change a provider, set **How it runs** and **Save**. At Full auto a
Native Codex is only told KOLONİ's own limits, and KOLONİ sees its steps after they ran
([Set up a CLI](../models/setup-cli.md#how-it-runs)).

#### Migrations { #021-migrations }

| Migration | What it does to your data |
|---|---|
| 0227 | A project's **Run commands on**, Docker image and network access are dropped: every project runs its commands on this machine. A command's own record keeps where it ran: an old row still shows the Docker image. Going back adds the three again as a new project has them - this machine, no image, no network. |
| 0228 | Every chat's permission level and Settings' level for a new chat that is not Full auto - Auto-edit files, or anything else a row held - becomes Full auto, and Full auto is both columns' default. Going back makes Auto-edit files the default again and leaves the rows at Full auto: which chats were at Auto-edit is not kept. |
| 0229 | A built-in Reviewer and Security reviewer with no tool that writes a file get **Run commands** among their tools, your other choices on them kept. Going back takes it off them. |
| 0230 | A team's lead whose description is still the one KOLONİ gave it ("Runs its team's stages when the team works beside another team.") says instead that it is the one to give its team's work to in a chat that chose the team - it runs the team's recipe, or its stages where there is none; a description you wrote is kept. Going back gives the old words back where the new ones stand. |
| 0231 | Settings' **Who changes the files** (`lead_work`) is dropped. The Orchestrator's row is not changed (it was never taken off by the setting): one as it came has its write tiles on, one whose tiles you unticked keeps them. Each of **Run commands**, **Search the web**, **Web requests** and **Read pages** the Orchestrator's row lacks is taken off every other role (a role left with none keeps **Read notes**, which does no work, so it still cannot be opened): what it lacked was off for every agent, and stays so. Where it lacks **Search the web** or **Web requests**, that tool is switched off on the Tools page too (**Read pages** goes off with **Web requests**), so an expert's own web reads, which are no tiles, stay off as well. Going back adds the setting as a new install had it, **Orchestrator delegates the work**, ticks nothing again and switches nothing on again. |
| 0232 | A decision the Orchestrator noted for you can say which earlier one it replaces (`noted_decisions.replaced_by`); every row there is now stands. Going back drops it: which rows were replaced is not kept. |
| 0233 | Recipes, teams and team leads go (KOLONİ copies the database to `runtime/data/backups/` first, as before every migration; saved recipes and teams are not kept). The roles the teams named as their leads are deleted (by the team, never by a kind a role of yours may also read), then the built-in Judge role (by its built-in flag: a role of yours named Judge stays); the tables `recipes`, `teams`, `team_stages`, `role_teams` and `conversation_teams` are dropped, with the columns that held only teams: a project's and a chat's `teams_mode`, a project's and a run's `teams`, and a note's `team_id`, `team` and `everyone`. An away night's old jobs keep their `team` and `recipe` words. Going back makes the tables and columns again, empty: the recipes, teams, team leads and the Judge do not come back. |
| 0234 | **Look up** and **Learn** become tiles. `lookup` is ticked on every role that uses a knowledge, `learn` on every role that uses one in **Full**, and `ask_user` on an expert that was given it with no tile (no **Ask questions** and no **Search the web**, in a project whose knowledge does not search while answering) - a role's tiles are the same in every project, so such an expert may now be offered `ask_user` in a project or a plain chat where it was not an expert before; the Orchestrator's row gets `learn` and `lookup`, as a new install's has them. An expert's description KOLONİ wrote ("…advises and reads only.") ends "…carries its whole guide and answers from its sources." instead. Going back takes `learn` and `lookup` off every role (one left with none keeps **Read notes**) and gives the old words back; an `ask_user` ticked here stays. |
| 0235 | Twelve settings nothing read since they left the page in 0.2.0 or 0.2.1 are dropped from `app_settings`: the Scout's follow-up tasks and their tier (`suggest_tasks`, `suggest_tier`), Check what I said first (`full_auto_check`, `judge_words`), the judge's "risky" (`judge_risky`), the end check and its ladder (`after_change`, `fix_rounds`, `stronger_model`), Check by kind of work (`check_kinds`), automatic notes (`auto_notes`), the day summary's time (`day_note_at`) and a new chat's automatic Orchestrator model (`new_chat_lead_auto`). Every other setting keeps its value. Going back adds the twelve again with their defaults: what they held is not kept. |
| 0236 | Settings' **Agents may delete what is disposable without asking** (`app_settings.disposable_deletes`) and what of a command was disposable (`commands.disposable`) are dropped: every delete is Full auto's judge's. Going back adds both again, the switch off and no command's note: what they held is not kept. |
| 0237 | The agents' `ask_folder` tool leaves every role's tools, your own roles too (you add a folder with the folder button). Going back gives it again to the built-in Lead and Planner, after `ask_user`; a role of yours that had it does not get it back. |
| 0238 | Settings' **Opening a sub-agent** (`app_settings.spawn_approval`) is dropped: nothing asks before a sub-agent opens. Every other setting keeps its value. Going back adds it again as **Ask when it matters** (`auto`): what it held is not kept. |
| 0239 | An agent gets `paid`: KOLONİ's fact where it runs on a provider paid per token that its role's first model is not on ("Fast is paid per token, Local is not"), kept apart from the opener's own reason. An older agent's row has none. Going back drops it: what it held is not kept. |
| 0240 | The old **Always run** rules (`allowed_commands`) and the lines marked **Don't ask about this line again here** (`judge_allowed`) are dropped with what they held: a command one covered is read like any other. Going back makes both tables again, empty. |
| 0241 | A chat gets `named_in`: which of its folders to read in a message of yours only named, so that its agents are not told they are read only. Nothing on record says that of an older chat's folders: each stays as one you listed (take it off with × and name it again, or switch it to **read & write**). Going back drops it; the folders stay. |
| 0242 | Settings' **Hide secret files from commands** (`app_settings.hide_secrets`) is dropped: only the sandbox KOLONİ gave Copilot run Native read it, and it gives none any more. Every other setting keeps its value. Going back adds it again, on: what it held is not kept. |
| 0243 | An agent gets `cli_context_used`, `cli_context_window` and `list_cost`: how full its CLI said its context was as it ended, of what window, and what Claude Code said the run is worth at list prices. An older agent's are empty. Going back drops them. |

### 0.2.0

<a id="0114"></a>

0.2.0 changes how KOLONİ works with your agents. They work on while you talk, each on a git branch of its
own, and the Orchestrator, not KOLONİ by itself, takes their work in and runs the checks. KOLONİ states what
it measured - tests passed, failed or not run - and the model decides what to do with it. Read this section
top to bottom before you upgrade from 0.1.13.

#### Before you upgrade

Back up `runtime/data/koloni.db` first, with KOLONİ stopped (the update script does it too): this release
upgrades the database with migrations 0217 to 0226 ([the table](#020-migrations)), and going back to 0.1.13
needs that copy - put it back in place of `runtime/data/koloni.db` under the older version.

#### What 0.2.0 breaks

- **☾ Away is gone**, with its nights, parking, the morning report and a night's branch and push.
- **To-do starts nothing by itself**: Do in chat, its queue and a story's own branch are gone; the list stays.
- **KOLONİ's Undo is gone**: the git tool's `revert` takes a commit back; a change's own **Revert** stays.
- **KOLONİ's end check is gone**: no answer runs the tests, a fix round or a Reviewer of KOLONİ's by itself,
  and a chat takes no agent's work in by itself, at any level. **Fix rounds** and **Fix it** are gone with it.
- **A recipe's Ready for you card is gone**: a recipe's work waits on its team lead's branch card.
- **A kept card is Take in and Discard**: no side to choose, no file to pick, no agent to resolve a clash and no
  commit step; a file changed in your project since is copied by hand from the card's folder. Reload a page left
  open from before: its every Take in and Merge is refused.
- **Two permission levels**: Ask before changes is gone. A chat at it, and Settings › How agents work › A new
  chat starts with set to it, are at **Auto-edit files** after the upgrade: a write goes at once and can be
  reverted on its row; a file that steers agents and every command still ask
  ([Choosing a level](../use/permissions.md#choosing-a-level)). A tab left open from before that still sends
  the old level is refused once and keeps your words: reload it.
- **Nothing is put back after a command**: the **Keep it?** / **Take back** card after a command that
  changed a file that steers agents (`AGENTS.md`, `.github/`, `.claude/`, git's hooks…) without naming it is
  gone. Such a change stays, as any file's does; a command that names one still asks first
  ([Files that steer later work](../security/model.md#files-that-steer-later-turns)). A card left open by
  0.1.13 is closed at the first start; the file it took back stays as it is, and the agent's version it kept
  in `runtime/taken-back/` is deleted after 14 days.
- **A message from outside KOLONİ's page is refused**, at every level: "KOLONİ takes a message only from its
  own page: send it from there." A script or an agent's command that posted into a chat at Ask before changes
  gets a 403 now.
- **A recipe step's pick card is gone, and the Reviewer before it**: KOLONİ picks its candidates by itself
  at every level - the highest score with no flag, else the Judge reading them once - and tells the lead.
  An Evolve with no measure command runs one round. A candidate no pick took in keeps its copy on disk,
  with no card ([Candidates](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/candidates.md#in-a-recipes-step)).
- **How a team's finished branch reaches yours is gone** (the Project page's row, and a card's question which
  way): the Orchestrator's `take_in` merges here, on a GitHub project too; a branch card on a project whose origin
  is on GitHub has **Open pull request** beside **Merge**, and only that click pushes. A project you had set to
  **Open a pull request** keeps that choice as a sentence the Orchestrator is told each answer - it leaves the
  work on its card for your **Open pull request** - and a message of yours ("merge it here") overrides it; no
  switch turns the sentence off any more. A card made before the upgrade that asked the way, or went as a pull
  request, shows both buttons. A page left open from before cannot save the gone row (a 422 naming
  `finish_way`): reload it - and reload it before you click a card there that showed only **Open pull
  request**: that click, from an old page, merges here.
- **Smaller checks and settings are gone**: each is under Everything else.
- **Older Away chats and night rows read, but do nothing**; no old card of a removed feature can be answered.
- **Nothing on disk is deleted**: kept copies, worktrees and branches stay.
- **Back up `koloni.db` first** (the update script does): migrations 0217-0226 add columns, rewrite the Hive
  keeper's and the Scout's instructions where still KOLONİ's own, move the search order, add **Read pages** and
  move every chat at Ask before changes to Auto-edit files (going back does not move them back).

#### How you work now

**Agents work on while you talk.** In a chat you write to from the page, the Orchestrator opens each agent in
the background, and its answer ends while the agent works: you go on writing. The line over the message box
says "1 agent at work"; open it for the agent's **Stop** and **Message**. When the agent ends, its report
wakes a new answer of the Orchestrator's, with "after Coder's report" where your message would stand. A woken
answer does only what can be undone and is never your word: a push goes in it only on the words of the
message that started it. **Stop** on the answer stops the answer, not its agents; the agent's own **Stop**
and **Stop everything** stop them. A chain of reports is bounded by the token limit for one message, your
monthly budget and your provider's limit - with no token limit set, only your provider's limit stops it - and
each agent left at work by **Stuck after this many minutes with no progress** and **A background agent runs
at most (hours)** under Settings › Limits and money
([Agents in the background](../use/talk-while-agents-work.md#agents-in-the-background)).

**Each agent works on a git branch of its own**, such as `koloni/coder-3f2a91`, in a worktree under your
project's `.koloni/worktrees/`. What it changes is committed there and waits on a card, **Merge
koloni/coder-3f2a91 into main?**, until you or the Orchestrator take it in. An agent you stop, or one at
work as KOLONİ closes, leaves its work committed there, on that card (after a crash, its worktree is a kept
card of yours instead, **Take in** or **Discard**, until 0.2.1). Such a card is merged whole: to take
one file of it, ask the Orchestrator. Two agents that change one file no longer wait for each other: they
meet at the merge, and a branch that does not merge cleanly goes back to its agent. Where git can hold no
branch - a repository with no commit yet, a subfolder of a repository, a detached HEAD, a path too long for
a worktree - the agent works in the project itself and the Orchestrator waits for it. A recipe's agents
write in their team lead's worktree; an agent of one part of the project works on a branch of the whole
project, its commands in its part's folder (a part's copy an older KOLONİ kept is still taken in or
discarded on its card). Where git can hold no branch - a folder that is not a git repository, a
repository with no commit yet, a project that is a subfolder of a repository, a detached HEAD, a merge or
rebase under way, a path too long for a worktree, or a project over a copy's limits (20,000 files or
500 MB; a part's copy was sized to the part alone, so a big project's part used to fit) - a part's agent
now works in your project folder itself, like every other agent there: each write is a change on record
with its **Revert**, and nothing waits on a card. A candidate's agents still get a copy of their kind
([Working copies](../use/workspace.md#working-copies)).

**A folder you open is made a git repository.** Opening a folder that is in no git repository now runs
`git init` there and makes a first commit by KOLONİ of its files - secrets, links, `.koloni/`, big files
and (with no `.gitignore`) dependency folders left untracked, and said as you open it and on the Project
page. A repository with no commit yet is left as it is: make its first commit yourself. A project you
opened before is left as it is at the upgrade: nothing runs in its folder by itself, and where it is no git
repository its agents work in the project itself, with no branch, until you make it one. Its Project page ›
**Tests and git** offers **Make this a git repository**, which does the same when you press it
([Source Control](../use/source-control.md)).

**The Orchestrator takes the work in.** In a chat you write to, at **Auto-edit files** and **Full auto**
too, an agent's finished work no longer comes into the project by itself. The Orchestrator takes it in with a new tool, `take_in`:
when it judges it ready, at every level. Say "I'll look first" or "not yet" and it waits. The card then says **Taken in by the Orchestrator** and the
words it quoted as yours. No test of KOLONİ's runs before it goes in: the agent's report says which
tests it ran, and the Orchestrator runs `run_checks` once the work is in - and takes it out again with
git's revert where that is red and you asked for green work only. A card from 0.1.13 keeps showing the
check it stored, read-only. A secret, a clash with your own change, a steering file and a lockfile always
wait for your click - but an instruction file (`AGENTS.md`, …) or a file under `.github/`, which it takes in as
any file, its facts naming it ([Sub-agents](../use/permissions.md#sub-agents)).

**No end check.** At the end of the Orchestrator's answer KOLONİ runs nothing by itself:
no tests, no fix round, no stronger model, no Reviewer. Each agent runs the tests of its own change; the
Orchestrator runs your project's main check with `run_checks` once the work is together, and says what ran,
what failed and what was not run. `run_checks` only measures - its green means the tests and the type and
style checks passed - and opens no Reviewer: the Orchestrator opens one for a big or security-touching
change, and you can ask for a review in words. Where no check ran after a change, **Checked** says "Not
checked: no check ran after this answer's change (run_checks was not called)": say "run the tests".
This holds for every answer - a To-do task you ask about, a decision's Change applied later, Not done's
**Allow**, a recipe's work too ([What KOLONİ checked](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md)).

**Plan first's work goes the same way.** The work of a plan you approve, and the answer **Change and redo**
starts, run as a message you write does: agents on branches of their own, in the background where they
may, their work on its card until `take_in`, and no end check by itself. The plan's words are the model's,
even approved: a push or a pull request only the plan asks for waits on its card
([After you approve](../use/plan-first.md#after-you-approve)).

**A recipe runs under its team's lead.** In a chat of one team, the Orchestrator opens the team's
lead with your message, and the lead opens the recipe's steps: the steps sit under it on
the canvas, and each recipe run costs one agent more ([Recipes](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/agents/recipes.md#how-a-recipe-runs-and-ends)).

**A recipe's work is its lead's branch; "Ready for you" no longer asks for recipes.** A recipe's team
now works on its lead's git branch, and at its end the work waits on that lead's card, like any agent's
branch: the Orchestrator takes it in with `take_in`, or you merge it. Most ready recipes end **Ask me,
then in**: for those the Orchestrator is told, in words, to ask you before it takes the work in, at
Auto-edit files (at Full auto it decides), unless your message already asked for it (no lock: its card
waits); a recipe ending **Tell me what was found** has no such line. The
**Teams' work is ready** card, its **Fix the findings** and **Ask for changes**, the "earlier turn's
work" card and KOLONİ's own checks and fix rounds at a recipe's end are gone
([How a recipe runs and ends](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/agents/recipes.md#how-a-recipe-runs-and-ends)).

- A recipe left waiting at **Ready for you** in 0.1.13 still shows, answered or not, but its card only
  tells: its row reads "at its end" and offers nothing. Its work stays where it was kept - a kept copy
  on its own card, under **Ready to take in**, with **Take in** and **Discard** - and nothing of it is
  deleted by itself.
- A recipe's **Checks** step (its graph's `checks`, in KOLONİ and in a folder's `.koloni/recipes/*.json`)
  is no longer drawn in the editor; its `checks` is kept as saved - saving the recipe again leaves it as
  it was - and read by nothing: a recipe set to check less or more than Settings runs no end
  check of its own now. Each step's agents run their tests; the Orchestrator runs `run_checks` once it
  takes the work in.
- `on_branch` is no longer refused in a recipe's work: on the lead, it names the lead's branch.

**Take work back with git.** A message has no **↺** any more, and neither its **⋯** nor the canvas's
**Recent** list has **Restore to before**. Say "take that back" in the chat: the Orchestrator reverts the
merge's commit with its git tool's `revert` - one new commit that takes the changes out, a card first
below Full auto. A change the Orchestrator wrote itself, not committed,
still has **Revert** on its row; your own last commit has Source Control's **Undo the last commit**
([Taking work back](../use/chat-and-canvas.md#taking-work-back)). An older chat's undone answers read as
they are.

**A web search now asks a CLI first.** Settings › Memory and web › **Otherwise search with** becomes
**A CLI first, then the built-in search** - after your own SearXNG, where you set one. KOLONİ cannot tell a
**The built-in search first** you chose from one left as the old default, so every install moves: to have
KOLONİ's own search (DuckDuckGo) first again, choose it there. A search through a CLI is one request on your
plan, on the provider's first **Fast** model where you gave it one, else on its default model - give your
Claude Code or Codex provider a Fast model on the Models page if its default is a dear one.

**Read pages is a new tool.** Every role that has **Web requests**, yours too, gets **Read pages** after it
([Reading a page](../tools/built-in.md#reading-a-page)); take it off a role's **Tools** tab where you do not
want it. It asks as a GET does. A CLI reads the page - Claude Code or Codex, on your plan, then your GitHub
Copilot CLI provider, each of whose reads is one premium request of your Copilot plan.

**A GitHub Copilot CLI agent run Native works on its own branch.** Its work waits on a card like any
agent's, and it may be a recipe's step: a step on a role whose model is a Copilot one now runs on
Copilot - on your Copilot plan - where before the step went to the next provider in the order. It also gets
KOLONİ's **Search the web**, **Read pages** and **Web requests**, where its role has them
([GitHub Copilot CLI](../models/setup-cli.md#github-copilot-cli)).

**A chat's /candidates has no pick card any more.** `/candidates` and `/evolve` in a chat now need the
project to be a git repository: each candidate is an ordinary agent on a branch of its own, KOLONİ tells
the Orchestrator its order of them, and the Orchestrator takes one in with `take_in`; the others wait on
their cards. With Plan first on, the tabbed plan pick is gone too: the candidates write plans, which
needs no repository, and the Orchestrator proposes the one it takes on the ordinary plan card - say
"use the second one" for another. A pick card left waiting in an older chat can no longer be answered
([Candidates from the chat](../use/candidates.md)).

#### Everything else

**Check what I said first is gone.** Its box under Full auto's judge (Settings › When you're asked, **It also
lets a delete or a push run when a line you saved names it**) and its rows under Decided for you are removed. At
Full auto a command is looked at by [Full auto's judge](../use/permissions.md#full-autos-judge) and, for a push,
by the [push question](../use/permissions.md#two-keys-for-a-push); everything else is a card. Where you had the
box ticked and the judge off, such a delete, push or send is a card, as it was. Where the box worked (ticked
before 0.1.9) and a line of yours let one run with no card, a delete in the project, git work thrown away or a
stop by name now goes to the judge, and any other send is a card. A line of yours that forbade a command ("Never delete ./x.") or asked to be asked no longer refuses it or keeps its card by itself: such a plain delete in the project goes to Full auto's judge, which reads your words too. A push, pull request or merge card no
longer quotes your sentence: it is the plain **Run this command?** with **Run once**. A card or a row kept from
before is shown the plain way.

**☾ Away is gone.** No night starts any more: to leave work running, say so in the chat and go
([Leaving work running](../automation/overnight.md)). "I'm going to sleep, finish these tonight" is a
message like any other: nothing offers to go away, and the Orchestrator may do the work at once. To-do's
**☾ Away** button and a story's moon button are gone too; an offer an older version left in a chat is no
longer shown. A night that was running when you upgraded stays
on record as it was - nothing ends it and nothing reads it: it holds no project, chat or delete, and Stop
everything lists none -, and its job at work was stopped as any restart stops an answer; nothing of it runs
again. `KOLONI_CLOCK` is no longer read. What it parked for you stays on record and never runs - run the
command yourself, or ask in its chat; there is no **Run**, **Try again** or **Stop this task** any more, and
no morning report: an older night's report, its strip on Ready for you and its summary in the chat are
gone, its one line in the chat it was gone from reads as written. Its jobs' chats, kept copies and branches
stay: take a kept copy in from its card. A message, or **Change** of a decision noted there, in a job's chat
starts a plain answer in that chat; **Change and redo** of a question there is refused (its work is on its
card). Below Full auto, work you leave running now stops at the first command its level asks about (the
night parked it and went on): choose the level before you go.

**To-do starts nothing.** Tell the Orchestrator in a chat which tasks to work on ("work through the login
story"): it opens agents as for any message and marks the task it works on **doing** - a label, which
starts nothing. A task an older version left queued or doing simply sits on the list. No new chat's answer is given a story's
[notebook](../automation/todo.md#the-storys-notebook): it is there for you to read. **Close story** only
closes the story; work an earlier version left on a story's branch stays in git: merge it with plain git, or
ask the Orchestrator ([Working through To-do](../automation/todo.md#working-through-to-do)).

**The Orchestrator edits To-do itself.** `add_task` puts a task on the list at once and `change_task`
changes it at once - done only with its evidence, shown on the task with **Done** and **Reopen**; a task
that waits for it stays waiting until your **Done**: nothing starts. Each is a row of Decided for you. No new
card opens for them, but for a task whose words read like orders to an agent; cards waiting from before are
still answered as they were ([How tasks get on the list](../automation/todo.md#follow-up-tasks)).

**No follow-up request after each answer.** Settings › How agents work › **Suggest follow-up tasks after each
turn** and **Follow-up tasks from** are gone (a value you set is kept in the database, read by nothing): the
Orchestrator adds what is left with `add_task`, on To-do at once. Proposals the
Scout made before still wait for you; the canvas no longer draws a Scout box under an answer
([Follow-up tasks](../automation/todo.md#follow-up-tasks)).

**A push at Full auto goes only on your word.** A
plain push of your feature branch no longer goes out on Full auto's judge's **fine** alone: it also
needs a sentence you typed asking for this very push - "Push it." in the message whose work pushes, a sentence
naming the branch, or a standing word for it ("Push feature/login whenever its tests pass.") - read by a
question open only with a judge model measured for it - Codex's `gpt-6.2-astra` or Claude Code's
`sonnet`. With any other, a push that went out unasked before - or on the older choice **judge** of
Check what I said first - now waits on its card, the plain **Run this command?**: **Run once** is one
click. A force push, a push to `main`, a delete, a tag or a push
to another remote needs your sentence to ask for that very push - whether it does is the judge model's
reading, in any language, never a word list of KOLONİ's. A push KOLONİ cannot
read as one it knows (`git send-pack`, `git-push`, a `git -c alias.…` line, `git subtree push`, `hub
push`, …) is a card at every level. The git tool's push of `main` is no longer a card at every level by
itself: at Full auto it goes the same two keys, below it (since 0.2.0: Auto-edit files, the one
level left there) it is a card as before ([two keys](../use/permissions.md#two-keys-for-a-push)).

**A version or help probe is judged again** at Full auto: `node --version`, `git --help`, `python -V` go to
Full auto's judge like any other command - one judge request each - where 0.1.13 let them run unasked.
They take whatever any judged line takes: a card where there is no judge model, the work on its message is past its
token limit or the judge gives no verdict, and a refusal without asking past the answer's refusal limit
([Full auto's judge](../use/permissions.md#full-autos-judge)).

**A drop in tests is a fact, never a failure.** A whole suite that passes with fewer tests, or more skipped,
than at the last passing run stays green and says so - "214 → 210: 4 fewer tests ran than at the last passing
run" - in **Checked** and in `run_checks`' answer; a test file the work deleted is said the same way, "Test
file removed: …". In 0.1.13 such a drop failed unless the agent's answer named the tests; now nothing fails
and nothing is sent back - the Orchestrator and you judge it - and that run is the last passing one from then
on. A push that waits for the tests ("push it when the tests pass") waits for your card where tests went away
in what it sends ([The last passing run](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#the-last-passing-run)).

**A knowledge card has no Not known yet tab.** A learning you click no longer ends by asking its guide
questions made from its own headings: it ends with its guide, and spends nothing more. What a guide listed
there before is no longer shown; **Try it** still asks it anything ([Knowledge](../knowledge.md)).

**Four of Checked's own checks are gone** (the owner's rule: a mechanism the main way of working
does not have, and nobody misses there):

- **Slides, Diagrams and Data** in **Check by kind of work** (Settings › How agents work › More since
  0.2.0) and a recipe's Checks step, and the check that a Word file opens: such a file is said
  "not checked: only Markdown and plain text are read" with the documents, never sent back. Have
  your project's own check read them - its test command, or a CI line under **Run these**
  ([Documents, config files and scripts](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#documents-config-files-and-scripts)).
- **Pages' accessibility read** - alt text, names, contrast, aria-hidden: **Pages** still opens a
  changed page at three widths for console errors and sideways scrolling. Ask the **Accessibility
  reviewer** where a page's accessibility matters ([Pages](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#pages)).
- **The live try** - a changed tool's `--help`, the Tester KOLONİ opened by itself on a big change of
  screens, the dev server it started for it. The Orchestrator opens the **Tester** as any sub-agent
  when a change should be tried like a user would.
- **A test for the change** (off unless ticked): no turn is asked for a test at its end. An agent that
  writes and runs code is told to add or update a test for its change, or say why none fits
  ([New and removed tests](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#new-and-removed-tests)).

A setting or a recipe saved with one of these boxes reads as before, the box left out; a turn on
record from before still shows its rows.

**No stronger model takes the fix over.** **Then a stronger model** (Settings › When the work is done) is
gone, and with it the fix ladder: where a recipe's Fix rounds (an approved plan's work's too, before
0.2.0) were spent with a test still failing, KOLONİ handed the fix to the next stronger tier on the
Models page by itself. If you had it
on, nothing runs it any more, and since 0.2.0 no fix round runs at all (below).
The Orchestrator may open a stronger agent itself (`spawn_agent` with `tier: strongest`), and you can ask
it to. Your saved choice stays in the database and is not read; a turn on record from before still shows
its rows, a ladder row as its text ([Checked](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md)).

**KOLONİ's end check, its Fix rounds and Fix it are gone.** Before 0.2.0 some answers - a To-do or story
task's, a decision's Change applied later, Not done's **Allow**, **Fix it** itself, a **Change and redo**
that went on in a kept copy - ended in KOLONİ's own check: it ran the tests, had KOLONİ's Reviewer look at a
big change, sent failing work back to the Orchestrator for **Fix rounds**, held failing work in its copy
("Not taken in" with **Take in anyway** and **Fix it**) and read whether you asked that the tests be left
alone. None of it runs now: each agent runs its own tests, the Orchestrator's `run_checks` measures and
sends nothing back, a Reviewer is one the Orchestrator opens, and you ask for more in your message.
Settings › When the work is done › **Fix rounds** is gone; the value you saved stays in the database and is
not read, and a script that sends `fix_rounds` to `PATCH /api/settings` is refused (422) - so is a
KOLONİ page left open from before the upgrade, which still sends it: reload the page before you change
Settings. `POST
/api/runs/{id}/held/fix` is gone (404). **Change and redo** no longer goes on in a kept copy: it starts a
plain answer, and that work stays on its own card. An older chat opens as before: its Checked rows of the
end check ("Sent back to fix: …", "Still failing after 2 fix rounds …", "Not taken in: …") read as
history with no button, and work held in a copy waits on its own card under **Ready to take in**, with
**Take in** and **Discard** ([Checked](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md)).

**After a change and a chat's Test and review changes are gone.** Settings › When the work is done › **After a
change** (Test and review, Tests only, Nothing), the **Test and review changes** switch in a chat's permission level
menu and the Checks node's **Off for this chat** are removed: whether to call `run_checks`, and whether a change is
worth a review, is the Orchestrator's judgement, as it is a session's in Claude Code. In every answer in a project
the Orchestrator is told it may run the project's tests with `run_checks` - where the change's tests are worth
running, and not where you said not to - and have a big or security-touching change read by a Reviewer of its own,
and each agent that writes code is told to run the tests near its change. Where you had chosen **Nothing** or
**Tests only**, or switched a chat's checks off, that choice stays in the database and is read by nothing:

- The Orchestrator is told the same as in every project, and `run_checks`, when it calls it, runs the tests and the
  checks by kind of work that are on. The checks only measure: nothing lands by itself.
- An answer whose change no check ran after now reads "Not checked: no check ran after this answer's change
  (run_checks was not called)", where it read "Not checked: After a change is set to Nothing" or "off for this chat".
- The Orchestrator may now open a Reviewer for a big or security-touching change: that is more model requests, so
  more spend on your plan or your provider.
- A candidate's test lines (`/candidates`, `/evolve`) now run for you too, where they ran none.

To skip the tests or the review, say so in the chat. A script that sends `after_change` to `PATCH /api/settings`, or
to a project's or a chat's PATCH, is refused (422, naming it). So is a KOLONİ page left open from before the upgrade,
but only where it sends that field - choosing After a change, the level menu's **Test and review changes**, or the
Checks node's **Off for this chat**; its other saves go through. Reload it. **Check by kind of work** moved to
Settings › How agents work › **More**, and **KOLONİ's test runs at once** and **Test processes per run** to Settings ›
Limits and money › **More limits**; what you saved in them is kept ([What run_checks
runs](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#what-run_checks-runs)).

**When the work is done is gone, with Save each sub-agent's work as a git commit.** The section's last row, **Save
each sub-agent's work as a git commit**, and its note on what runs before a sub-agent's work is added are removed, and
the section with them: an agent works on a branch, and taking its work in is a commit, so no commit is offered after
it. An older card whose commit was offered and never made says, in one line, "The commit this card offered is gone
in 0.2.0 - commit it with git.", and a branch held up by such a Take in is told to commit it with git first, then Merge.
A saved choice stays in the database, read by nothing. A script that sends `git_commit` to `PATCH /api/settings`, or to a project's or a
chat's PATCH, is refused (422, naming it); so is a KOLONİ page left open from before the upgrade where it sends that
row: reload it. Ctrl+K no longer lists the section; an old link to it opens Settings at its top.

**Work a crash cut off is the Orchestrator's to take in too.** Where KOLONİ closed or died while an agent
worked, the work is put on the agent's branch at the next start and waits on its card like a stopped agent's:
**Merge** or **Discard** it, or tell the Orchestrator to go on. A kept card a crash of 0.2.0 left becomes such a card
at the first start too - not one you took some files of already, one that holds only files git ignores, nor one whose agent you gave a
secret on a card.
An agent cut off with nothing written leaves no `koloni/` branch any more; one left before the upgrade stays:
delete it with git.

**A kept card is Take in and Discard.** A card's side choice (**Take …'s file** / **Keep the project's file**),
taking in some of its files, **Let an agent resolve the conflicts** and the commit step after a Take in are
gone. A card kept from before the upgrade - and one kept now, where a branch's worktree could not be read, or on an error - offers **Take in** and
**Discard**: Take in writes every file your project did not change since the card was made, and lists the
rest under **Copy by hand**, with the card's folder: copy what you want of them from there before you
**Discard** it. A file such a card had put together line by line before the upgrade is copied by hand too.
A commit the card offered and you never made is gone: commit those files with git. A branch's card keeps
**Merge** (or **Open pull request**) and **Discard**; a branch that does not merge cleanly goes back to its
agent when the Orchestrator sends it on. A KOLONİ page left open from before the upgrade sends `choices` with
every **Take in** and **Merge**, and the server refuses each (`choices` or `files` sent to
`POST /api/merges/{id}/approve` is a 422; `/resolve` and `/commit` are gone): reload it before you click
([Taking work in](../use/workspace.md#taking-work-in)).

**No bug-fix check by your words.** A turn whose request said fix, bug, broken or error no longer runs its
new test alone on the old code: ask for a test that fails first, or use the ready **Bugfix** recipe, whose
**Reproduce it** step checks it ([A bug fix](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#a-bug-fix)).

**No "Add to Project notes?" card at the end of an answer.** The lines you added from it stay in the
Project notes box, and the Orchestrator is given them as before; an offer that still waited when you
upgraded is not shown. Write what you want kept in the box yourself, or ask the Orchestrator to
remember it ([Project notes](../memory.md#project-notes)).

**Automatic notes are gone** (Settings › Memory and web › **Note what the work found, by itself**, off
by default): no fast model is asked after a message's work any more, so a project that had it on
spends one request less per message. Agents still keep notes with **remember**, and the Orchestrator
still suggests preferences from your words. The notes and suggested preferences it wrote stay in
Memory, signed as KOLONİ's summariser's, and a waiting suggestion is decided as before; the setting
you saved is kept in the database but no longer read ([Memory](../memory.md#who-writes-what)).

**No step limits.** No agent stops after a count of steps any more: Settings › Limits and money › More
limits › **Steps an agent may take**, a role's **At most this many steps**, the Project page's **Limits**
(**Continue gives this many more steps**) and the "Go on past its step limit?" card with **Continue (+N
steps)** are gone - a count of steps never held spend (an agent stopped at its role's step limit having done
nothing had still sent 399 thousand tokens). What you set in tokens and money holds as before - the
token limit for a message, a role's **At most this many tokens**, the monthly budget -
and so do the loop guard and the clocks of work that moves nothing. A value you had set stays in the
database, read by nothing; a script that reads or sets `/api/steps` gets a 404 ([What stops an
agent](../agents/step-limits.md)).

**The loop chip cannot be hidden.** Its **Snooze 10 min**, **It's fine** and **Don't show for this agent**
are gone; a chip you hid in this browser shows again ([what stops an agent](../agents/step-limits.md)).

**A silent Orchestrator model is said, not asked about.** After 5 minutes with no word, a line in the
chat says so; the **Keep waiting** / **Stop and pick another model** card is gone. Press **Stop** to end
the answer. A card of that kind still open as you upgrade is closed by the restart
([what stops an agent](../agents/step-limits.md#when-the-orchestrators-model-is-slow-to-answer)).

**No day's summary at a set hour.** Settings › Notifications › **Send the day's summary at** is gone: no
desktop notification of the day comes any more. Read the day on Usage › **Today** instead. A time you set
stays in the database, unread; nothing else changes ([Usage](../money/usage.md#the-usage-page)).

**Orchestrator model: automatic is gone.** A chat that had it on - and Settings' **A new chat starts with**
where it was ticked - now runs its Orchestrator on the chat's picked model (the Orchestrator role's own model
where it has one; with nothing picked, the Models page's first). No "how hard" request is made per message any
more. A script that sends `new_chat_lead_auto` to `PATCH /api/settings` is refused (422); `lead_auto` sent
with a chat is ignored
([the Orchestrator's model](../models/tiers.md#the-orchestrators-model)).

**The screen no longer says "turn".** A message gets an answer of the Orchestrator's, and the agents it
opens may work on after it, so the buttons and lines say so: **After this answer** (was After this turn),
**At work on this message** over the chat, **Show 40 earlier answers** in a long chat, **Answers** on the
Usage page (it counts the Orchestrator's answers, woken ones too), and Settings › Limits and money ›
**A background agent runs at most (hours)** (was An unattended turn runs at most (hours); what you set is
kept). Chats written before keep the lines KOLONİ wrote into them as they were, "turn" and all
([Glossary](glossary.md)).

**A route is gone for scripts.** `GET /api/projects/{id}/pull-request`, which told the Project page whether a
finished branch could go as a pull request, is gone (404): a branch card says it now.

#### Migrations { #020-migrations }

At its first start the database is upgraded by its migrations after KOLONİ copies it to `runtime/data/backups/`.

| Migration | What it does to your data |
|---|---|
| 0217 | A card keeps who took its work in where it was not your click - the Orchestrator's `take_in`, with the words it quoted. Cards from before have none and read as they did. Going back drops the column. |
| 0218 | A project keeps what KOLONİ said when it made its folder a git repository, or why it did not. A project from before has none: nothing is done in its folder at the upgrade. Going back drops the column. |
| 0219 | The Hive keeper's and the Scout's instructions are rewritten to say that what they add or change is on To-do at once - only where they are still word for word as KOLONİ gave them; instructions you changed are left alone. Going back gives the old words, where the new ones are still there. |
| 0220 | A message keeps which of its characters you pasted, dropped or had the page put in, for the push question. A message from before has none and counts as pasted for a push. Going back drops the column. |
| 0221 | A project keeps the remotes other than origin you let a push go to (its name and address, no user or token). None is filled in. Going back drops the column. |
| 0222-0224 | An answer keeps whether an agent's report woke it, which answer's agent did, whether an agent of it worked on past it, and whether your click (an approved plan, Change and redo) started it. Answers from before are none of these. Going back drops the columns. |
| 0225 | **Otherwise search with** moves to **A CLI first, then the built-in search**, and every role that has **Web requests** gets **Read pages** after it, yours too. Going back puts the old default back and leaves your row as it is, and takes **Read pages** off every role. |
| 0226 | A chat at Ask before changes, and **A new chat starts with** set to it, move to **Auto-edit files**. Going back puts the old default back and leaves the rows as they are: which chats were at Ask is not kept. |

### 0.1.13

**A command Full auto's judge finds risky is refused by default** in a new KOLONİ - **Refuse and go on**: it
does not run, its agent is told and goes on, and you see it under Decided for you. An install you upgrade keeps
what it had (since 0.1.11 that is **Ask me**, a card, unless you chose otherwise): to have the new default,
choose **Refuse and go on** in Settings › When you're asked › **More**. With Refuse and go on, after 3
refusals in a row or 20 in a turn the agent is now told to stop trying - no card any more for the rest of
the turn.

**Full auto's judge is always asked**, also when its provider's window reads full or the month's budget is
spent - it spends credits there as your agents do. Only where its provider refuses the judge's own request
for want of room is another Fast-tier model on another provider asked; where every one refuses, the command
runs as with the judge switched off, and Ready for you lists the turn's such commands in one row. Give the
Fast tier a model on a second provider to keep the judge looking
([Full auto's judge](../use/permissions.md#full-autos-judge)).

**A read outside the project at Full auto no longer opens a card** in a chat you watch: a read the judge does
not let through, and a file or folder that was always its card (a line that looks like a login, over 256 KB,
too wide a folder), is not read, and the agent is told why. What the judge refused and the reads not read are
the turn's **Not done this turn** under Ready for you's Decided for you: **Allow and go on** opens one new turn
in which the agent may make each such call once; **Leave** lets it be. A secret's name, KOLONİ's own places, a share,
another's data and any change outside stay cards
([A read outside the project](../use/permissions.md#a-read-outside-the-project)).

**Copilot's `auto` row becomes `fusion`.** A Copilot on your GitHub account offers one routed row, `fusion`:
Fusion Standard is Auto's `balance` (measured on 10 Dec 2026), and Copilot's own picker shows no "auto"
([One routed row](../models/copilot.md#one-routed-row-fusion)). Your `auto` row is carried over (0215, below).
No account that used `auto` loses its row: `fusion` is offered wherever `auto` was, and where your
account's Auto has no Fusion tier, it runs as `auto` did - Standard as Auto's own `balance`, else
Copilot's hidden **Fast**, else plain `auto`. Like `auto`, it runs while chat requests are left with
premium requests used up.

**Codex and Claude Code list their own models.** On the Models page their rows say whether each is usable now,
an alias says the model it runs today (`opus → claude-opus-5-5`), and a row with no note of yours takes its CLI's
own description as its note for agents. Nothing of yours changes; see
[Your providers](../models/providers.md#codex-and-claude-codes-own-lists).

**The ready Bugfix no longer skips Fix it.** A Debugger that showed the bug and fixed it too in **Reproduce
it** goes on to **Fix it**, which is told the fix may be in and checks it. Where no test of its failed on
record - a failing run counts only if the copy's test files are, at the step's end, as they were when it
ended - a card now asks before Fix it: **Go on**,
**Ask for changes** or **Stop** (at Full auto and while you are away the Orchestrator may answer Go on or Ask
for changes; Stop is yours). Before, the recipe stopped at Ready for you there. After Go on, Ready for you
still says no bug was shown, and Full auto does not take the work in by itself
([Recipe cookbook](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/agents/recipe-cookbook.md)). (Since 0.2.0 a recipe has no Ready for you card: its
work waits on its lead's branch card - see [0.2.0](#020).)

**A test run that timed out is not run again while you watch.** Of a turn's wait for its tests, a run now
loses only the time it waited for another of KOLONİ's test runs or for work that holds its copy, so one that
had its whole wait and ran past it is not waited for again in the next turn you watch
([How long it waits](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#how-long-it-waits)).

**A question Codex left open as its turn ended** while a card of its waited is no longer lost: it is asked
once the card is done, and Codex starts again with your answer. A second question behind it is refused on
the record - one question at a time.

**A wish you say in a chat is kept where you meant it.** The Orchestrator says whether it is for this task,
this project or every project. One for this project always waits on a card (**This project**, **Every
project**, **Not now**); one for every project is added by itself only where you typed it alone (one short
paragraph, at most 300 characters, in a chat you watch). A line added by itself reaches agents, but Full auto's
judge, the judge of a read outside the project and the Orchestrator answering for you leave it out until you
press **Keep as mine** on the Memory page. Lines added so before 0.1.13 are marked by the upgrade (0216,
below): look at Your preferences once and keep what is yours ([Memory](../memory.md#who-writes-what)).

**A Reviewer's or Tester's look needs its verdict line.** Its verdict is read from one exact line,
`Verdict: MERGE` or `Verdict: HOLD`; "LGTM", "APPROVE" or a verdict in its prose no longer count. A look with
no such line and no blocking finding is no pass: the change is held for you ("Review gave no verdict line
(…)"); KOLONİ asks the Reviewer and the Tester for the line ([The review](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#the-review)).

At its first start the database is upgraded by its migrations after KOLONİ copies it to `runtime/data/backups/`.

| Migration | What it does to your data |
|---|---|
| 0213 | **When the judge finds a command risky** defaults to **Refuse and go on**: the column's default, and the app's row where the database has no chat yet (a new install - its row cannot otherwise be told from one you upgrade). A KOLONİ with a chat keeps its row as it is. Going back puts the column's default back to Ask me and leaves the row. |
| 0214 | Reads outside the project keep why one was not read at Full auto, and your Leave or Allow on it, for **Not done this turn**. Going back drops both: those reads leave the list. |
| 0215 | On each Copilot provider on your GitHub account (none on a model server of your own), the `auto` row is renamed `fusion` and keeps its place, tier, **Agents may use**, on / off, note, context and tier order. Its routing is mapped: Balance, Efficiency and Intelligence to **Standard** (Fusion has no tier like the other two), Fast to **Fast**, Default stays Default. Standard runs as Auto's own `balance` tier; on an account whose Auto has no `balance` (nor a Fusion Standard), the row runs at Auto's **Fast** where that is on, else as plain `auto` (Copilot picks the tier) where another Auto tier is on, else as `fusion` with no tier - not the tier it ran at before. Where the provider has a `fusion` row already, that row wins and the `auto` row is dropped, with all it held (its tier, Agents may use, on / off, note and routing could differ). The provider's Default, and every chat, discussion member, role (its own model and its **Try first** list), the Judge model, the new chat's model, a knowledge's model and a recipe's candidates' models that named `auto` on it name `fusion`. Past agents, turns and usage keep `auto` as they were written; an agent that ran on `auto` and is continued runs on `fusion`. A recipe in a project's own folder (`.koloni/recipes/`) is a file: one that names `auto` there is refused as it runs, as any model not in the list is, until you pick `fusion` in it. Going back keeps the `fusion` rows, but takes **Fast** off them (the older version refuses it there): they run at Standard. |
| 0216 | Your preferences keep which of their lines were added by themselves (the Orchestrator's, with no click of yours). A line whose kept suggestion says it was added so, and that your preferences still hold, is marked; every other line - typed or clicked - stays yours. A marked line says "added by itself" on the Memory page until **Keep as mine**. Going back drops the mark: every line is read as yours again. |

### 0.1.12

**Compare is gone** from under More and from the `/` menu (`/compare`), and `POST
/api/conversations/{id}/compare` with it. Comparisons made before still show in their chats and an open one
can still be decided. A command of your own may now be named `compare`; `candidates` and `evolve` are the
message box's own. To try a task several ways: [Candidates from the chat](../use/candidates.md).
A side of an old comparison that was cut off, or still waited in its chat's queue, is never run again: it
shows as interrupted, and its comparison can still be chosen or discarded.

A built-in **Judge** role joins the Agents page. Where you already have a role named Judge, yours keeps its
name and the built-in one is listed as "Judge (built-in)" ([Roles](../agents/roles.md#the-roles)). At **Full
auto**, a plain read outside the project in a chat you watch no longer waits on its card: Full auto's judge
decides it ([A read outside the project](../use/permissions.md#a-read-outside-the-project)) - your own
programs' data too, no longer always a card.

An Evolve with no measure command now goes round on the Judge's score - more model requests than its one
round before; set a measure command to keep it to one round (switching the Judge role off does too,
but also ends its tie-breaks at a pick and its reading of plans)
([Evolve](../use/candidates.md#evolve)). A recipe's step of
candidates has KOLONİ's Reviewer look at the one it would pick, before the pick - more model requests -
unless a review step of the recipe's own is on every way after it, the recipe's Checks step has review
off, or **After a change** is **Tests only**
([Recipes](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/agents/recipes.md#candidates)). (Since 0.2.0 a recipe has no Checks step - see [0.2.0](#020).)

At its first start the database is upgraded by its migrations after KOLONİ copies it to `runtime/data/backups/`.

| Migration | What it does to your data |
|---|---|
| 0208 | **Candidates at most** and **Evolve rounds** (Settings › Limits and money › More limits) join `app_settings` at 3 and 4. Going back drops them: what you set there is lost. |
| 0209 | The Recipes list keeps five ready recipes: **Feature**, **Bugfix**, **Quality check**, **Docs** and **Evolve**. Each of the other nine (Review only, Integration, Model change, Pipeline change, Infra change, Research, Spec, Analysis, Upkeep) is taken out where it is still as KOLONİ made it and nothing names it. One stays where it is no longer as KOLONİ made it, a team runs by it by default, a chat picked it or ran by it, a project's new chats start with it, or an away night's job names it. Your own recipes are never touched. To get one back, open **More ready recipes** under the list and press **Add** (or **Add all**). Going back puts nothing back: add them there. |
| 0210 | Two roles whose names read the same - by case alone, or by a look-alike letter ("Docſ writer" beside **Docs writer**, "çevirmen" beside "Çevirmen") - are told apart: one keeps its name (a built-in, else a team's lead, else your own over one an agent made, else the oldest) and each other gets " (renamed)" after its name ("(renamed 2)" where that is taken). Your recipes' steps and saved commands that named a renamed role by its exact name name the new one; past chats keep the names they used. A step or command that spells a renamed role another way ("docſ WRITER") now opens the role that kept the name. A KOLONİ with no such twins is not changed at all, and nothing is renamed where a recipe cannot be read. Going back renames nothing back. |
| 0211 | A new table keeps each read outside the project that Full auto's judge let through, for **Decided for you**. Nothing of yours is changed. Going back drops the table: those rows leave Decided for you. |
| 0212 | Messages get a `typed` field: where KOLONİ wrote a message around your words (Fix it on held work, an approved plan's work), your words alone - what the fix rounds read as your request. Messages from before have none. Going back drops it. |

### 0.1.11

At its first start the database is upgraded by its migrations after KOLONİ copies it to `runtime/data/backups/`.
None deletes your chats, files or work. 0199 keeps what you discard from Source Control; 0200 and 0202 move thirty-two settings from each project to the app, as below (a chat's own copies of a few of them are dropped); 0203
adds what a new chat starts with; 0204 makes a risky command a card; 0205 keeps your word for tonight; 0206 keeps KOLONİ's record apart from a report's text; 0207 takes the commands' time limit away.

| Migration | What it does to your data |
|---|---|
| 0197 | A table for the decisions the Orchestrator notes for you under **Decided for you** (`note_decision`). Going back drops it. |
| 0198 | Each chat keeps when you last looked at it ("Done · not seen"). Every chat there is at the upgrade counts as seen. Going back drops the column. |
| 0199 | A table for the changes you discard from the Source Control bar, kept so **Bring back** can put a file back (the newest 200 of a project, 64 MB together). Going back drops it: what you discarded can no longer be brought back. |
| 0200 | How agents work and When you're asked become the app's: one row, `app_settings`, made from your projects' values (below), and the fourteen columns leave each project; a chat's own copies of Who changes the files, Opening a sub-agent and When you're away (and its minutes) go too - a chat with no folder could hold its own, and those are dropped. Going back puts the columns back: where your projects had differed, each project gets its own value from before the upgrade (a change made since is lost); otherwise, and for a project made since, the app's value then. A chat's four come back at their old defaults: its own values from before the upgrade are not kept. |
| 0201 | KOLONİ no longer guesses a test command: each project's guessed or looked-up test command stays where it was kept, as KOLONİ's own (never yours); a root command you said **Always** to on its card becomes your own on the project map, where you set none there; a command for a part's folder you had said **Always** to stays KOLONİ's own and asks once more on its card, where **Always** makes it yours on the map; an entry with no command in it is left out; the Fast-tier model's look for one is dropped. Going back gives that look back empty and leaves the commands as they are now. |
| 0202 | When the work is done, Limits and money, Memory and web and Notifications become the app's: eighteen more settings (and two notes KOLONİ keeps beside them) join `app_settings`, made from your projects' values (below), and their columns leave each project; a chat's own sub-agent limits and discussion tokens go too (only a chat with no folder could hold its own). Going back puts the columns back: where your projects had differed, each project gets its own value from before the upgrade - its own monthly budget and agent limit, never the sum (a change made since is lost); otherwise, and for a project made since, the app's value then; a chat with no folder gets its own limits back. |
| 0203 | What a new chat starts with (Settings › How agents work › **A new chat starts with**: its permission level, Plan first, model and Orchestrator model: automatic) joins `app_settings`, at today's behaviour - Ask before changes, no Plan first, the Models page's first, not automatic: nothing changes until you set it. No chat's own level, Plan first or model is touched. Going back drops these five columns: what you chose there is lost; every chat keeps its own. |
| 0204 | **When the judge finds a command risky** is **Ask me** by default, and where it said **Refuse and go on** it says Ask me now - KOLONİ cannot tell your choice from the old default. If you had chosen Refuse and go on, choose it again in Settings › When you're asked › **More**. Going back puts the old default back for a new KOLONİ and leaves your value as it is. |
| 0205 | A night gets a place for **Your word for tonight**; a night from before has none. Going back drops it: what you wrote for a night is lost. |
| 0206 | A message keeps KOLONİ's record of what a sub-agent did ("What it did · from KOLONİ's record") apart from the report's text, and a mark on a message KOLONİ wrote in an agent's name (a request or an answer between teams that did not reach the one it was for). A message stored before the upgrade has neither: a report's record line shows as plain text of the report, and such a message as the agent's own words, not "from KOLONİ". Going back drops the columns. |
| 0207 | **Longest command** is **No limit** (0) by default, and where it said 10 minutes it says No limit now - KOLONİ cannot tell your choice from the old default. Any other value of yours stays. Going back puts the 10-minute default back for a new KOLONİ, makes No limit 10 minutes and holds a limit to the old 10 to 60. |

- **Settings is one list.** It has no levels any more - This chat, This project and The app are gone: its sections
  are How agents work, When you're asked, When the work is done, Limits and money, Memory and web, Notifications,
  Voice and Your data, the same in every project and chat. The app's Agents section is gone, none of its settings:
  Answer in is in How agents work, with Summarise a long context at, the Advisor model, New preferences from your
  words and Show experimental features under its **More**; the Judge model under Full auto's judge in When you're
  asked; KOLONİ's test runs under When the work is done › More; the step limit and the two unattended limits under
  Limits and money › More limits; what knowledge reads under Memory and web › More. **Chat settings** under the
  message box is gone: a chat's own choices are where they are used - its permission level, Plan first and model
  under the message box, its teams on Teams for this chat over the canvas, its folders on the folder button, whether
  a page's scripts run without asking over the page's preview, and what runs without asking on the Project page (a
  chat with no folder: **Runs without asking in this chat**, from ⚙ beside the folder button). A project's own things - where its commands run, its
  map, tests and git, what a new chat starts with, Continue's steps - are on its Project page, a window over the chat:
  ⚙ beside the folder button, **Project page** beside a folder's heading or beside each of its chats on the Chats
  page, and Ctrl+K open it. See
  [Settings](../settings.md#one-list).
- **How agents work and When you're asked are the same in every project.** Who changes the files, the
  follow-up tasks, Full auto's judge (and its box for your words, and what it does with a risky command), When
  you're away, Opening a sub-agent, the disposable deletes, Longest command, Hide secret files and the planted
  test key are the app's now: Settings, one set for every project and every chat. Where your projects
  agreed, nothing changes. Where they differed, the upgrade kept:
  - of what protects you, the protective value: Full auto's judge **on** if any project had it on (what that
    changes where a project had it off is below); its box for your words **off** if any had it off (and counted off
    where a project had the judge off); **Agents may delete what is disposable without asking** on only if
    every project had it on; **Hide secret files** and **Planted test key** on if any had them on; **Who
    changes the files**: Orchestrator delegates > decides > does it itself; **Opening a sub-agent**: Always ask >
    Ask when it matters > Never ask; **When you're away**: Everything waits for you if any project waited;
  - of the minutes (When you're away's, Longest command), the largest;
  - of a preference (the follow-up tasks and their tier, When the judge finds a command risky), the value you
    had set over the default - from the project you used last where you had set different ones (then 0204 turns a
    Refuse and go on into Ask me, below).

  KOLONİ shows nothing of this in the app - Settings shows the one set as it is now, not which project had which
  value before - so this page is where it is written. See [Settings](../settings.md#one-set-for-every-project-0111).
- **A command has no time limit by default.** A long test suite, a build and KOLONİ's own test run go on to
  their end; an agent's command that asks for no limit gets none (it was 2 minutes, at most 10, before). The
  upgrade (0207) turns a Longest command of 10 minutes - the old default - into no limit, as it cannot tell a
  choice of yours from it; any other value stays. If you want a limit, set one again in Settings › When you're
  asked › **More** › **Longest command (minutes)**, 1 to 1440. See
  [Known limits](known-limits.md#a-command-that-hangs) for what stops a command that hangs.
- **A command Full auto's judge finds risky asks you.** In a chat you watch at Full auto it waits for you on its card,
  "KOLONİ's judge: …", instead of being refused - the default now, and the upgrade (0204) turns your **Refuse and go
  on** into **Ask me** too, as it cannot tell a choice of yours from the old default. If you want the old way, choose
  **Refuse and go on** again in Settings › When you're asked › **More**. In a job while you're away a risky command is
  parked for the morning, as before; in the chat you went away from it waits for you on its card (refused
  where you chose Refuse and go on).
- **When the work is done, Limits and money, Memory and web and Notifications are the same in every
  project.** After a change, Fix rounds, Then a stronger model, Save each sub-agent's work as a git commit, Check by
  kind of work, the monthly budget, Stop the work on a message over this many tokens, At most this many agents at
  work, Agents at the same time, Sub-agent levels, Sub-agents per request, A discussion's tokens, Note what the work
  found, the search address and Otherwise search with, Let agy search too, desktop notifications and the day's
  summary time are the app's now: Settings, one set for every project and every chat. Where your
  projects agreed, nothing changes. Where they differed, the upgrade kept:
  - **After a change**: Test and review if any project had it, else Tests only if any had that, else Nothing. This
    is not stricter in every way: where a project had **Nothing**, KOLONİ now runs that project's own test commands
    after a turn that changed code there, and may ask a model to review a big or security-touching change - time,
    and for the review money. To go back to Nothing, choose it in Settings › When the work is done (in
    every project), or switch a chat's own **Test and review changes** off.
  - **Check by kind of work**: a kind on in any project is on in every project. Where one project had ticked
    **Pages**, the pages a turn changes are now opened in a browser in every project; where one had ticked **A test
    for the change**, a model is asked to write one in every project - a request that costs. A kind's switch
    counts as KOLONİ read it before: anything but false, 0, null or empty is on. Where the list itself could not be
    read, each kind counts as its default (on, but Pages and A test for the change off).
  - **Let agy search too**: on only if every project had it on.
  - of the limits - Stop the work on a message over this many tokens, A discussion's tokens, Agents at the same
    time, Sub-agent levels, Sub-agents per request -, the smallest any project had set; where none had set one,
    none (the sub-agent limits: 2, 2 and 6). A token limit of 0 counted as none, as it held nothing back. A limit
    the page could not have saved - below 1, or with a fraction, written into the database by hand - holds back as
    much as the app can now say: below 1 it is 1, a fraction is rounded down.
  - **Monthly budget** and **At most this many agents at work** count all of KOLONİ now - every project and every
    chat with no folder together -, so the upgrade **added up** what your projects had set: budgets of 25 and 10
    are 35 for all of KOLONİ (agents: at most 1000). This is not stricter for everyone: one project may now spend
    the whole 35, where before it stopped at its own 10; and a project that had **no** budget or agent limit before,
    and every chat with no folder, now count toward the sum and are held by it. Where no project had set one there
    is none. A budget of 0 counted as none, as it held nothing back (an agent limit of 0 too); the one exception: a hand-set budget of 0 or less used to cap a ☾ Away night's money at nothing, and is no budget now (the page could never save such a value). The desktop's 80%
    notice comes once more this month, of the new sum. If the sum is more than you want KOLONİ to spend, lower it in
    Settings › Limits and money.
  - **Prices in more than one currency.** The budgets were added up as numbers, whatever currency each project's
    prices were in: 25 where you priced in EUR and 10 where you priced in USD are 35. KOLONİ knows no exchange rate,
    so the one budget is held for **each currency on its own**: this month's EUR spend against 35, and its USD spend
    against 35, never added together. Over it in any one currency, a new message asks before its work starts; the
    80% notice, the top bar's pill and Usage go by the currency nearest the budget, and say that each is held on its
    own. Before 0.1.11 a project whose month was spent in more than one currency was not held by its budget at all.
    Where any price of your own is not in USD, work on a model at the catalogue's (USD) price is counted as work with no price, so the budget does not hold it (Usage shows it as "ran on a model with no price"): give those models a price of your own if you want them held. If one number is too much in one of your currencies, lower the budget, or price your models in one currency
    (Usage › Prices).
  - of a preference - Fix rounds, Then a stronger model, Save each sub-agent's work as a git commit, Note what the
    work found, the search address, Otherwise search with, desktop notifications and the day's summary time - the
    value you had set over the default, from the project you used last where you had set different ones. So
    **Note what the work found, by itself**, on in one project, is on in every project now: one more model request
    after every message, in every project - turn it off in Settings › Memory and web if you wanted it in
    one only. A summary time with desktop notifications off everywhere had nowhere to go: it is dropped.
  - **Otherwise search with: A CLI first, then the built-in search**, set in one project, is every project's now,
    and a chat with no folder's: each agent's web search there asks a CLI before the built-in search (after your
    search address, where you set one) - a request on that CLI's plan, each time. Choose **The built-in search
    first, then a CLI** in Settings › Memory and web if you wanted it in one project only.
  - **Show a desktop notification**, on in one project, is on in every project now: agents in every project's chats
    get the `notify` tool and may show notices on your desktop, and KOLONİ's own notices - a chat waiting for you,
    80% of the budget, a sub-agent done while you look elsewhere, the Orchestrator going round in circles - now come
    from every project and from chats with no folder too (a chat with no folder had none; its agents still have no
    `notify` tool). Turn it off in Settings › Notifications if you wanted it in one project only.

  KOLONİ shows nothing of this in the app; this page is where it is written.
- **One time for the day's summary.** The summary is sent at the app's time for each project that had a turn that
  day - its own summary, titled with its name; a project with no turn that day gets none (before, a project with a
  time of its own got "0 turns"), and so no "N waiting for you" that day: a card or a question still waiting in a
  quiet project is not told in the evening. A project that had no summary before does not get one of a day before
  the upgrade.
- **One search for every project, and a chat with no folder uses it.** The search address (SearXNG), Otherwise
  search with and Let agy search too are the app's; a chat with no folder searched with the built-in search only -
  it now asks your address first, and hands a search to agy where the app allows that.
- **A chat with no folder is held by the app's limits.** It counts toward the monthly budget and the agents at
  work and is held by them; Stop the work on a message over this many tokens stops its turn; its sub-agents follow
  the app's Agents at the same time, Sub-agent levels, Sub-agents per request and A discussion's tokens. Its own
  copies of those limits are dropped (going back gives them back).
- **A ☾ Away night's money is capped by what is left of KOLONİ's budget**, not of its project's: what other
  projects and chats with no folder spent this month leaves less for the night (where prices are in more than one
  currency, what is left in the one nearest the budget).
- **What KOLONİ asks a model for itself counts toward the budget**, in a project or none - the day's words, a
  role's guide, a recipe's draft on the Agents page. A recipe's draft is not held back by the budget, only by its
  provider's own limit.
- **A folder's `.koloni/settings.json` no longer says how KOLONİ searches.** Its `search_order` is not read, not
  asked about and not written; a file that holds it is left as it is (the key does nothing). Where commands run is
  still asked about there, on the Project page.
- **Continue gives this many more steps** is still each project's: it is on the Project page now, in **Limits**.
- **The card's Allow such deletes, and the level menu's judge, change every project.** The card of a disposable
  delete says **Allow such deletes in every project**; the judge's switch under the levels says "On or off, in
  every project."
- **A chat with no folder follows the app.** Until now it always waited for you while you were away, and its
  sub-agents used KOLONİ's defaults. Now it follows Settings' When you're away and Opening a sub-agent: with The
  Orchestrator answers what it safely can (a new KOLONİ's), the Orchestrator answers its agents' questions there
  after 5 minutes too (a chat with no folder has no file or command tool), and may open a sub-agent on its role's
  own model in your place - a CLI's plan or a paid API alike.
- **Where a project had the judge off, the judge now decides some lines that had a card there.** In a chat you
  watch at **Full auto**, a delete or emptying inside the project (`rm -rf src`), git's throw-away
  (`git reset --hard`, `git clean -fd`, `git checkout -- .`, `git stash drop`, `git branch -D`), a stop by name
  (`Stop-Process -Name vite`) and a plain push of your feature branch go to the judge: its **fine** runs them with no
  card. Ask, Auto-edit, a To-do task's turn and a job while you're away keep the card; of the other commands that
  ran unasked there at Full auto, those the judge looks at now go to it first. To have those cards back,
  turn **Full auto's judge** off in Settings › When you're asked (in every project).
- **Where a project had the judge off, a night's push may go on your words.** With the judge on in every
  project, a night's job's push no longer always waits for the morning there: once your Judge model's
  measurement for that question has passed, it may go on what you wrote (see [While you're away](../automation/overnight.md)).
- **A project made after the upgrade starts at the app's settings**, not at a new project's old defaults:
  every project you add follows the one set.

- **The Orchestrator adds preferences from your words.** **New preferences from your words** (Settings ›
  How agents work › More) starts at **Add them, tell me**: a plain rule you state ("from now on write commits
  in Turkish") goes into Your preferences at once, and the chat says so with **Undo**. Choose **Ask me
  first** to have each one on a card (see [Who writes what](../memory.md#who-writes-what)).
- **Check what I said first runs fewer commands.** Where its box works, a line of your preferences no
  longer lets a command run - it can only stop one -, and an earlier turn's message no longer runs a
  push, a pull request or a merge: of your messages only this turn's do, **Send now** included (this
  project's rules still can). Such a command waits on its card (see [Check what I said first](../use/permissions.md#check-what-i-said-first)).
- **At Full auto the judge decides a plain push of your feature branch.** In a chat you watch at **Full
  auto** with the judge on, a plain push of the branch you have checked out to its own origin goes to the
  judge instead of a card: **fine** pushes it, **risky** gives its card - never a refusal. A push to
  `main` or any other push keeps its card; a force push of your feature branch goes to the judge only where its
  model was measured for it (below; see [A push of your feature
  branch](../use/permissions.md#a-push-of-your-feature-branch)). The judge reads new words, "D2" (see
  [Full auto's judge](../use/permissions.md#full-autos-judge)).
- **At Full auto the judge decides a force push of your feature branch, with a measured model.** In a chat you
  watch at **Full auto** with the judge on, `git push --force-with-lease origin <branch>` (or `-f`, `--force`) of
  the branch checked out goes to the judge where your Judge model - or, none chosen, the Fast tier's first - is
  **Claude Code haiku** or **Codex gpt-6-luna** run as a session, on its own service. **fine** pushes it; anything
  else is its card as before. With any other model the card says "Full auto's judge does not decide a force push
  with the model it would ask now: …". A send off this machine, a delete out of the project and the list's other
  classes stay cards (see [What the judge decides where its model was
  measured](../use/permissions.md#what-the-judge-decides-where-its-model-was-measured)).
- **A sub-agent that goes round in circles, or moves nothing for 10 minutes (in a job while you're away, Stuck
  after's minutes), is stopped.** It is told once, then stopped (an agent at a recipe's step is only told); its Orchestrator is told and goes on (see [What stops an agent](../agents/step-limits.md#when-an-agent-moves-nothing)).
- **A model name cannot start with `-`.** One already saved stays, but agents are not offered it and nothing starts
  with it: remove it on the Models page and add it under its right name (see
  [Providers](../models/providers.md)).
- **More files ask at every level.** Writing `.devcontainer/` or `.devcontainer.json`, `.gitmodules`,
  `.cargo/`, `.mvn/`, Gradle's wrapper, `.bazelrc` or `.bazelversion` asks at every level, Full auto too,
  and so does a `git remote` that changes `origin` (`add`, `set-url`, `remove`, `rename`, `set-head`,
  `set-branches`). Where an agent did this unasked at Full auto, it now waits on a card (see [Files that
  steer later turns](../security/model.md#files-that-steer-later-turns)).
- **For scripts that send messages through the API:** a message with no `Origin` header is refused (403) by a
  chat at Auto-edit files or Full auto - since 0.2.0 at every level, the level it was taken at, Ask before
  changes, being gone ([0.2.0](#020)) -, and while its turn waits or works the chat's level cannot be raised (409); a file for a message
  (`POST /api/conversations/{id}/attachments`) is refused with no `Origin` at every level (see [HTTP API](openapi.md#where-a-request-comes-from)).
- **For scripts that set KOLONİ up through the API:** these now need the app's own `Origin` header (403
  otherwise): `POST /api/providers` and `PATCH /api/providers/{id}` (every field), `PATCH /api/roles/{id}`,
  `POST /api/projects` and `PATCH /api/projects/{id}`, and a chat's `provider_id`, `model_id` and
  `lead_auto` (`PATCH /api/conversations/{id}`). Make those changes on the page; what a script may still do
  is listed in [What a request from elsewhere may still do](../security/model.md#what-a-request-from-elsewhere-may-still-do).

### 0.1.10

0.1.10 makes KOLONİ smaller: Board, triggers, the Observer, the Office and 3D previews, rooms, the
notification address (Slack, Discord), the search by meaning, Usage's Cards and Codex's One run per model
step are gone, and eight of the eleven ready teams. At its first start the database is upgraded by eight
migrations, 0189 to 0196, after KOLONİ copies it to `runtime/data/backups/`. **Copy
`runtime/data/koloni.db` yourself before you update too** (with KOLONİ stopped): what these migrations
delete - your triggers, the Observer's role and its observations, the notification address, the search by
meaning's vectors, the eight ready teams - comes back only with such a copy, put back in place of
`runtime/data/koloni.db` under 0.1.9.

| Migration | What it does to your data (each is told below) |
|---|---|
| 0189 | Triggers are gone: your triggers and their records are deleted. |
| 0190 | The Observer is gone: its role, its switch and the observations on agents are deleted. |
| 0191 | The notification address is gone: deleted. |
| 0192 | The search by meaning is gone: its vectors and the model chosen for it are deleted. |
| 0193 | Rooms are gone: `open_room` is taken off every role, a recipe's Room step becomes an **All at once** group. |
| 0194 | Three ready teams: the other eight go where they are as they came. |
| 0195 | Feature, Model change and Pipeline change run fewer agents, where they are as KOLONİ made them. |
| 0196 | Project notes are Memory's: their lines are copied into Memory; a To-do task of no story gets a notebook. |

- **New worktrees and copies go into your project's `.koloni/`.** A branch's worktree (a ☾ Away job's,
  a team's on a branch) is made in `.koloni/worktrees/`, and in a project with no git a sub-agent's copy
  in `.koloni/copies/`; in a project in git copies stay outside it, as before. The first worktree adds
  `/.koloni/worktrees/` and `/.koloni/copies/` to the repository's `.git/info/exclude`, so `git status`
  stays clean. Copies and worktrees kept from before stay where they were made and are decided there
  (see [Where copies and worktrees are](../use/workspace.md#where-copies-and-worktrees-are)). Nothing
  in the database changes.
- **`KOLONI_TRIGGER_CLOCK` is now `KOLONI_CLOCK`.** A `.env` that sets the old name keeps working for
  one more release; rename it to `KOLONI_CLOCK` (see [Environment variables](environment.md)).
- **Settings' sections have new names.** This project's eleven sections are seven, by job: **How agents
  work** (what was Agents, New chats start with and Slash commands), **When you're asked** (Asking and away,
  Runs without asking - its rules behind **Show the rules** - and Commands and secrets), **When the work is
  done** (Checks and git), then Limits and money, Memory and web, Notifications and This folder as they were.
  No setting is gone: the ones few change, Docker and the secret variables among them, are under a
  section's **More**. Ctrl+K and the links still find a section by its old name. Nothing in the database
  changes (see [Settings](../settings.md#the-apps-sections-that-were-this-projects)).
- **Full auto's judge with no model to ask makes cards.** At **Full auto**, where no **Judge model** can be
  asked and the Fast tier has none, each command the judge would look at now waits for you on a card - it
  ran unasked before. Fill the Fast tier on the Models page, or turn the judge off for the project to have
  Full auto as it was before the judge (see [Full auto's judge](../use/permissions.md#full-autos-judge)).
- **At Full auto the judge decides a plain delete in the project.** In a chat you watch at **Full auto**
  with the judge on, a delete or an emptying in the project, git work thrown away and a stop by name,
  written as a plain line, go to the judge instead of a card: **fine** runs, **risky** is refused (or its
  card, with **Ask me**). Whatever reaches out of the project, a line that is not plain, and every level
  below Full auto keep their cards; a git remote's branches overwritten or deleted (`git push --force`)
  wait on a card at every level, whatever your words say (see
  [What the judge decides in place of the list](../use/permissions.md#what-the-judge-decides-in-place-of-the-list)).
- **Native is experimental.** Claude Code, Codex and Copilot offer **Native** under **Experimental**
  in **How it runs** only with **Show experimental features** on (Settings › The app › Agents; the switch
  that was **Show experimental CLIs**, kept as you had it). A provider you already run Native keeps working
  as before, its card tagged **Experimental**. Nothing in the database changes.
  (0.2.1 took the switch away: see [0.2.1](#021).)
- **Pages and A test for the change are off unless ticked.** In Settings › This project › When the
  work is done › **More** › **Check by kind of work**, a project that never changed **Pages** has it off from now
  on, and **A test for the change** is a new box, off. A turn that wrote a page says "Not checked:
  pages switched off for this project", and one that changed code and no test says "Not checked: a
  test for the change switched off for this project". Tick them to have them as before (see
  [What KOLONİ checked](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#new-and-removed-tests)). Nothing in the database changes.
- **Project notes are Memory's.** At the first start the database is upgraded (migration 0196), after
  KOLONİ copies it to `runtime/data/backups/`: where the Orchestrator had a project's **Project notes** on
  (Agents › **Lead** › **Knowledge**), their lines, as the folder's
  `.koloni/knowledge/project-notes/learned.json` lists them, are copied into the second box under
  **This project's rules** in Memory's **Your words** - the newest that fit in 4 000 characters. Notes you had
  switched off, or never switched on, are not copied. The folder is only read; the knowledge and its pages
  stay in the database and in the folder, but no role is given it and the Knowledge page no longer lists it.
  Lines not copied are still in the folder's `pages/`: add them in the box if you want them. From now on the
  box is the switch: what is in it, the Orchestrator is given every turn. A To-do task of no story gets a notebook of
  its own (empty). Going back to 0.1.9 drops both, and 0.1.9 has its Project notes knowledge as it was:
  Project notes you keep and tasks' notebooks written after the upgrade go with them (the copy in
  `runtime/data/backups/` is the database as it was before the upgrade, without them).
- **Knowledge is the Memory page's second part.** The rail's **Knowledge** is gone: press **Memory**,
  then its tab **Sources to look things up in** (or Ctrl+K, **Knowledge**). Agents look things up with
  **Recall**, which also reads the pages of a role's knowledge; a role, recipe or prompt of yours that
  names `lookup` keeps working in 0.1.10 - name **recall** instead before the next release. Nothing in
  the database changes.
- **The Board page is gone.** How each chat stands is on the **Chats** list, what waits for you on
  **Ready for you**, and a file two chats want still shows above both of them. Its **Re-run the ones
  that failed** button went with it: ask the chat's Orchestrator to open those sub-agents again. Nothing
  in the database changes.
- **Ready is Work, with To-do in it.** The rail's **Ready** is now **Work**, and its **To-do** is gone:
  Work has two tabs, **Ready for you** and **To-do**, each story on To-do a card that opens in a panel
  (Ctrl+K's **Work › To-do** and a chat's **Open it in To-do** bring you to that tab). What waits for your
  word on To-do is in Ready for you's one list; the rough note's button is **Split into tasks**. Nothing in the database changes (see [To-do](../automation/todo.md)).
- **To-do has no goal level.** Your stories stand at the top of the tree, those a goal held too; a
  story's **⋯** no longer offers **Goal**, and the Hive keeper writes a note as stories and tasks only.
  Your goals are not deleted: they stay in the database, and nothing in it changes.
- **Three ready teams.** At the first start the database is upgraded (migration 0194), after KOLONİ
  copies it to `runtime/data/backups/`: of the ready teams only **Web app**, **Quality** and **Docs**
  stay as they were. Backend / API, Data, DevOps, Research, Product, Maintenance, ML and DataOps go
  where they are as they came, with their stages and coordinators; one you changed or use (picked in a
  chat in **Manual**, kept for a project's new chats, named by a recipe's step) stays as your own team.
  Every role and recipe stays. Fourteen built-in roles are now in no ready team (Architect, Database
  engineer, Performance engineer, Data analyst, Researcher, DevOps, Dependency keeper, Hive keeper,
  Scout, Data scientist, ML engineer, Model evaluator, MLOps engineer and Data engineer). The
  Orchestrator still opens them where the work needs one: with **Orchestrator decides** the teams it
  picks are where it starts, not a fence, and any built-in role opens beside them (not while a recipe's
  step holds it to its roles). In **Manual** it reaches one only when you name it, a recipe's step names
  it, or you put it in one of the chat's teams
  ([Which roles the Orchestrator opens](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/agents/teams.md#which-roles-the-orchestrator-opens)).
  Going back to 0.1.9 does not bring the eight teams back: only that copy
  does - stop KOLONİ, return to 0.1.9 and put the copy back in place of `runtime/data/koloni.db`.
- **The Word, Excel, PowerPoint and 3D model previews are gone.** Such a file is still in the
  Workspace's files and opens there as any other file that is not a page or a picture: its text where
  it is text of 256 KB at most (an OBJ, a text STL, a glTF), else "Not text: there is no code to show."
  or "Too large to show: over 256 KB." - one only in an agent's working copy so far is read there, as
  its preview was. Open it in its own program from the project's folder. A Word, Excel or PowerPoint file an agent made is still listed among its outputs on the
  canvas and still checked; a 3D model is no longer an output, and an agent can no longer `show` one.
  Nothing in the database changes.
- **The Observer is gone.** At the first start the database is upgraded (migration 0190), after KOLONİ
  copies it to `runtime/data/backups/`: the built-in Observer role, the switch **Have a model look over
  each sub-agent's report** and the observations kept on agents are deleted, and an agent's window no
  longer shows one. What the Orchestrator was told then stays in its chat. A role of your own named
  "Observer" stays as it is. What a sub-agent's record shows is in **Checked** and **No file changed**
  (see [What KOLONİ checked](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md)). To go back to 0.1.9, stop KOLONİ, return to 0.1.9 and
  put that copy back in place of `runtime/data/koloni.db`.
- **Triggers are gone.** At the first start the database is upgraded (migration 0189), after KOLONİ
  copies it to `runtime/data/backups/`: your triggers, their runs, their record and the triggers agents
  proposed are deleted, and **Propose triggers** is taken off every role, your own too. The turns triggers
  started stay in their chats as they were. What still starts by itself: ☾ Away's jobs, a chat's queue of
  To-do tasks and the day's summary. To go back to 0.1.9, stop KOLONİ, return to 0.1.9 and put that
  copy back in place of `runtime/data/koloni.db`; your triggers come back with it.
- **Three ready recipes run fewer agents.** The database upgrade (migration 0195) redraws **Feature**,
  **Model change** and **Pipeline change** where they are still as KOLONİ made them, without their Tester
  and general Reviewer steps: KOLONİ's own Checks step at a recipe's end already runs the tests and has a
  big or security-touching change reviewed. Feature is Write the spec → Build it → UI review; Model change
  keeps its plan, its experts' review, the build and Compare the metrics; Pipeline change is Change the
  pipeline → Check the data quality. The three check their tests and a review themselves, even in a project
  at **Nothing**. Your copies keep their steps: copy one again and add a step to have a Tester or a Reviewer
  of the recipe's own (see the [Recipe cookbook](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/agents/recipe-cookbook.md)). Going back to 0.1.9 draws
  them as before. (Since 0.2.0 a recipe has no Checks step and KOLONİ runs no check at its end - see
  [0.2.0](#020).)
- **Codex's One run per model step is gone.** A Codex provider saved so runs as **One session per agent**,
  and its window shows that. On a model server of your own a Codex session is not yet measured: try it
  there knowing that, or set **How it runs** to **Native**. See
  [Set up a CLI](../models/setup-cli.md#how-it-runs).
- **The notification address is gone.** The database upgrade (migration 0191) deletes a project's web hook address and
  the form it was posted in: notifications go to the desktop alone (Settings › This project ›
  Notifications › **Show a desktop notification**, Windows only). A project whose day's summary went
  only to the address has its summary's time emptied: switch the desktop on and set the time again.
  Going back to 0.1.9 brings neither back. The copies in `runtime/data/backups/` made before the
  upgrade and at the first start of a day still hold the address: delete them once you no longer
  need them if it is a secret.
- **The search by meaning is gone.** The database upgrade (migration 0192) deletes the vectors it kept and the provider
  and model a project chose for it. Search deeper and an agent's recall match words, as before. Going
  back to 0.1.9 brings the setting back off.
- **Rooms are gone.** At the first start the database is upgraded (migration 0193), after KOLONİ copies
  it to `runtime/data/backups/`: `open_room` is taken off every role, your own too; what a room may
  spend is taken off every project and chat; each Room step of your saved recipes becomes an **All at
  once** group in its place, a step for each of its roles (its arrows and loops kept); a room left
  running is ended; and each turn that had a room gets one line in its chat, "A room was opened here.
  Rooms were removed in 0.1.10 …". The steps of a converted group are named "<the step's name> ·
  <role>". The rooms themselves and what was said in them stay in the database,
  untouched. A recipe file in a folder's `.koloni/recipes/` is read the same way as it loads, and is
  written in the new form the next time you save it. In a Room step that reviewed, a role that does the
  recipe's work at a step of its own works in the group and the others review - where every role does,
  all of them keep reviewing and the recipe says which "would check its own work": take that role out.
  A Room step that ran only if a problem was found now always runs. A saved recipe that no longer reads
  (a Room step near the 60-step limit, as a group past it) is listed under the recipes that are not
  read, with why. A room between teams no longer leaves its decision on the notebook or in
  `.koloni/shared/decisions/`; the files there stay readable, and teams agree through `contracts/`.
  For agents talking a question through, ask for a [discussion](../agents/discussions.md); for
  work at the same time, sub-agents or a recipe's **All at once** step. To go back to 0.1.9, stop
  KOLONİ, return to 0.1.9 and put that copy back in place of `runtime/data/koloni.db` - a downgrade of
  the database alone gives the room budgets back at their defaults, not the values you had.

### 0.1.8

- **The database** is upgraded at the first start (migrations 0176 to 0182), after KOLONİ copies it to
  `runtime/data/backups/`. Your chats and tasks are kept: To-do tasks become tasks of no story, a task
  left at work goes back to todo, and a Qoder provider is switched off, not removed. Only To-do's six
  Run settings are dropped (below). To go back to 0.1.7, stop KOLONİ and put that copy back in place of
  `runtime/data/koloni.db`.
- **To-do: Run the backlog, Runs by itself and Run settings are gone.** Tick tasks on To-do and press
  **Do in chat**: they wait in that chat's queue and run there one by one, your own messages first. A
  project whose To-do ran by itself stops; the Run settings (level, model, who changes the files) are
  not kept anywhere. See [Doing tasks in a chat](../automation/todo.md).
- **A To-do task's turn is its chat's**: at that chat's permission level and on its model (a CLI with
  tools of its own too), asking on its cards there - no longer under a night's rules. Look at the level
  of a chat before you give it tasks.
- **A story works on its own git branch** (`koloni/…`) in a project in git: nothing of it is in your
  project until **Close the story** checks the branch and merges it or opens a pull request. See
  [A story's branch](../automation/todo.md).
- **☾ Away** runs its jobs at the level of the chat you go away from, no longer the lower of it and the
  To-do page's. See [Work while you're away](../automation/overnight.md).
- **Copilot on your GitHub account**: once the Models page or the chat's model panel opens, KOLONİ asks
  your account what it offers and switches off the models your plan does not list ("not on your Copilot
  plan now"). Look at the Copilot provider's **Models** tab. See
  [Copilot on your GitHub account](../models/copilot.md#models).
- **Copilot run Native**, and **Codex run Native** with **Sign-in: Its own for KOLONİ**, now go on in their
  session from the topic's last turn. Press **New topic** for other work. See
  [Going on from the last turn](../models/setup-cli.md#going-on-from-the-last-turn).
- **Some Always run rules cover less.** A rule no longer covers ruff's or eslint's `--fix` past its words,
  nor another of their options that writes or loads code. A rule for a runner or tsc (`uv run ruff`,
  `pip install -e .`, `npm install`, `npx tsc`) no longer covers its line while an agent's write of a
  `pyproject.toml`, a lock (`uv.lock`, `package-lock.json`, …) or a `tsconfig*.json` in the project still
  stands, until your own edit or install replaces it. Below Full auto such a line asks on its card; in a
  trigger's turn it is not run. See [What a rule never covers](../use/permissions.md#what-a-rule-never-covers).
- **Work in a copy whose check by kind of work still fails** (a page, a document, a config file, a script)
  is no longer taken in, at any level: press **Take in anyway** or **Fix it**. See
  [What KOLONİ checked](https://github.com/flyingriverhorse/Koloni/blob/v0.2.0/docs/use/checked.md#what-each-line-means).
- **Kept working copies** are now listed in Settings › The app › [Your data](../settings.md#your-data). A
  trigger over its budget kept one at each run: discard what you no longer need.
- **Longest command**: every project keeps 10 minutes. Raise it in Settings › The app ›
  [When you're asked](../settings.md#commands-and-secrets) (This project › When you're asked › More in 0.1.10) where your tests or a build take longer.
- **Qoder** is no longer run. A Qoder provider is kept, switched off for good, with its settings; its card
  says "no longer supported". If Qoder was your default provider (the first on the Models page), make
  another provider the default or delete Qoder: until then the chats, triggers and To-do turns that run on
  the default fail with that reason. A chat or a role set to Qoder fails the same way until you pick
  another model. See [Qoder is no longer supported](../models/setup-cli.md#qoder-is-no-longer-supported).
- **agy**, and Codex run **One run per model step**, are offered only with **Show experimental CLIs** on
  (Settings › The app › Agents). A provider already set up so keeps working, tagged Experimental. See
  [Experimental CLIs](../models/setup-cli.md#experimental-clis).

### 0.1.5

- **When you're away**: a new project lets the Orchestrator decide a waiting card after 5 minutes. A
  project from before keeps what it had: turn it on under Settings › This project › When you're asked
  (Asking and away before 0.1.10).
  See [Answering for you](../automation/answering-for-you.md).
- **A harmful-looking command at Full auto** stays **Ask me**, and **Agents may delete what is
  disposable without asking** stays off, in every project, until you turn them on there. See
  [Check what I said first](../use/permissions.md#check-what-i-said-first) and
  [Disposable deletes](../use/permissions.md#disposable-deletes).
- The "While you're away" card is gone: press **☾ Away** on a chat's status line, or **Go away** on
  the Orchestrator's line. See [Work while you're away](../automation/overnight.md).
- **Plan first** is in the permission level's menu (or `/plan`); the button beside the level is gone.
- No agent's window opens by itself any more: open it from the window icon on its box, a double click,
  **Open window** in the Inspector, or the Orchestrator's name over its turn.
- GitHub Copilot CLI: KOLONİ runs the version Copilot itself reports, also after Copilot updated
  itself; from 1.0.114 on it runs **Native** again. See
  [Set up a CLI](../models/setup-cli.md#github-copilot-cli).
- A team's branch now starts from your folder as it is, your uncommitted files too, and its merge waits
  for your commit where the agent changed what you had not committed. Your repository's git hooks do
  not run for the agent's commits on its branch. See [Branches](../use/workspace.md#branches).

### 0.1.2 to 0.1.4

Nothing to do.

### 0.1.1

- A project that already had **Project notes** keeps them off for the Orchestrator: switch them on once
  on the Agents page, the **Lead** role, **Knowledge** tab. See [Project notes](../knowledge.md#project-notes).
- The Orchestrator no longer stops at a fixed count of steps. A limit of your own goes on the **Lead**
  role. See [What stops an agent](../agents/step-limits.md#the-orchestrator-no-step-count).

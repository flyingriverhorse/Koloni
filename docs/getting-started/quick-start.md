# Quick start

From install to your first approved change, in five steps.

## 1. Install and start

Follow [Install](install.md) for your system. When KOLONİ starts, its window prints one line:

```
KOLONİ is open at http://127.0.0.1:8790/#key=…
```

Started from a terminal, KOLONİ also opens this page in your browser. If it does not, open the link
from the window. Keep the window open while you use KOLONİ; Ctrl+C in it stops KOLONİ.

On first open, the canvas shows **First steps**: a provider, a folder, and your first message.
The step you are on has a button that takes you where you do it.

## 2. Add a model

Press **Add a provider** (in First steps, or on the **Models** page). Fill in:

- **Name**: any name you like.
- **Kind**: **OpenAI-compatible server**, **Anthropic API**, or a CLI: **Claude Code (CLI)**,
  **Codex (CLI)** or **GitHub Copilot CLI** (**agy (CLI)** is under [Experimental](../models/setup-cli.md#experimental-clis)).
- For a server: its **Address** (a llama.cpp server is usually `http://127.0.0.1:8080/v1`) and an
  **API key** if it needs one.
- For the Anthropic API: your **API key** and a **Default model**.
- For a CLI: nothing more, as long as the CLI is installed and you signed in to it in your own
  terminal. KOLONİ never signs in for you. Once you add it, its **Setup** box
  shows the command for what is missing.

Press **Save**, then **Test** to check that it answers.

The first provider on the Models page is the default: new chats run on it, unless Settings › How agents work ›
[A new chat starts with](../settings.md#a-new-chat-starts-with) names a model. KOLONİ makes one called
"Local" at the first start, for a model server on this machine. If you do not run one, First steps
says that Local isn't answering. If the Models page holds another provider that is switched on,
First steps offers **Use … for new chats** with its name: press it to make that provider the
default. Or open the provider on the Models page and press **Make default**. KOLONİ never changes
the default by itself, and the step is done once the default answers.

If a CLI was installed when KOLONİ first started, you may find it on the Models page already.

## 3. Choose a folder

Press the folder button at the top left and choose **Open a folder…**. Pick the project your agents
should work in. To only talk, without files or commands, choose **No folder · a plain chat**.

A folder that is not a git repository yet is made one as you open it: KOLONİ runs `git init` and
commits its files as the first commit, by its own name and with no hook - so that each agent can work on
a branch of its own. Secrets (by name, by what KOLONİ knows, or shaped like a key or a token), links,
KOLONİ's own `.koloni/`, files over 50 MB and, with no `.gitignore`, dependency and build folders are left
untracked. A line at the top of the page says what was committed and what was left out - or why nothing
was - and the Project page's **Tests and git** keeps saying it. The commit stays on this machine: nothing
is pushed ([Source Control](../use/source-control.md)).

## 4. Write your first message

Next to the message box is the permission level. A new chat is at **Full auto**: changes and commands run without asking - a small
judge model looks at a command first and refuses one that looks risky -, and each file change can be reverted on its
row. KOLONİ reads a command's line, it does not wall it in:
see [Permission levels](../use/permissions.md) for what that holds, and for
**Full access**, the level with no judge. A Claude Code, Codex or Copilot you added runs **Native**, with its own
tools: [its own check](../models/setup-cli.md#how-it-runs) looks at those, not KOLONİ's judge.

Write what you want done, for example "Add a README that explains how to run this project", and
send it.

The chat shows the Orchestrator's answer and a row for each agent it opened. The canvas draws the
answer: each agent as a box with its tools, commands and files.

## 5. Answer the cards

In a new project the Orchestrator plans, asks and checks, does a small job itself and hands bigger work to
a sub-agent (for code, a Coder); untick its write tiles on the Agents page and it hands every change on. A
sub-agent works on a git branch of its own, not in your folder. The
Orchestrator's answer may end while it works: you can write on, and the sub-agent's report wakes the
Orchestrator's next answer. Nothing asks you before a sub-agent opens (0.2.1): its row in the chat says its role
and its task, and its window's Details the model it runs on - and who picked that model, and why. What asks you does so on a card in the chat.

A command never waits on a card: it runs, or Full auto's judge (a Native CLI's own check) refuses it and the answer says so. Its row says why;
to have it run, ask for it again in your own words ([A refused
command](../use/permissions.md#not-done-this-turn)).

**Merge koloni/coder-… into main?** (with the sub-agent's branch) comes when the sub-agent has
finished. It lists the files it changed; click a file to see its diff. Nothing is in your folder yet.
The Orchestrator takes the work in when it judges it ready, unless you said you want to look first ("I'll
look first"); or press **Merge** to bring the changes into your project, or **Discard** to throw the
branch away. Once the work is in, the Orchestrator runs your tests itself where it judges
them worth running - say "run the tests" to have them run: its answer says what ran, how it ended
and what was not run, and each command's row shows how it ended. See
[Working copies and Take in](../use/workspace.md).

What the Orchestrator writes itself, and an agent's work where git can hold no branch here (a repository with no
commit yet, a very large project), goes into your folder as it is written - with no card; a file that steers agents (`.claude/`, `.github/`, …; not
`AGENTS.md` alone) goes to Full auto's judge first - and **Revert** on its row in **Changes** puts it back. (Settings' **Who changes the files** is gone since 0.2.1: the Orchestrator's own Tools tiles say
whether it writes - [upgrade notes](../reference/upgrade-notes.md#021).)

While something waits for you, the project's tab above the canvas turns orange, and **Work** on the
rail counts it, so you can do something else meanwhile.

## Next

- [Permission levels](../use/permissions.md): what runs, what Full auto's judge looks at and what still
  waits on a card.
- [Memory](../memory.md): what KOLONİ remembers between chats.
- [Settings](../settings.md): one list, the same in every project and chat; a project's own things are on its
  [Project page](../use/project-page.md).

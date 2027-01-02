# Quick start

From nothing to a first finished piece of work, in five steps.

## 1. Install and start { #1-install-and-start }

You need [Git](https://git-scm.com/downloads). Open a terminal and run these two lines; they bring all the rest:

=== "Windows (PowerShell)"

    ```powershell
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    & "$HOME/.local/bin/uv" tool install --managed-python --python 3.12 https://github.com/flyingriverhorse/Koloni/releases/download/v0.2.5/koloni_agent-0.2.5-py3-none-any.whl
    ```

=== "macOS and Linux"

    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ~/.local/bin/uv tool install --managed-python --python 3.12 https://github.com/flyingriverhorse/Koloni/releases/download/v0.2.5/koloni_agent-0.2.5-py3-none-any.whl
    ```

Then open a new terminal and type `koloni`. Where your data goes and how to update: [Install](install.md#in-two-lines).

### Or from the source folder { #from-the-source-folder }

This way lets you change KOLONİ's code. It also needs [uv](https://docs.astral.sh/uv/), Python 3.12, 3.13 or 3.14, and
[Node.js](https://nodejs.org/en/download) 24. Open a terminal where KOLONİ's folder should go, and run:

=== "Windows (PowerShell)"

    ```powershell
    git clone https://github.com/flyingriverhorse/Koloni.git
    cd Koloni
    uv venv .venv --python 3.12
    uv pip install --python .venv/Scripts/python.exe -r requirements-dev.lock
    uv pip install --python .venv/Scripts/python.exe --no-deps -e .
    npm --prefix frontend ci
    npm --prefix frontend run build
    .venv/Scripts/python.exe -m app.main
    ```

=== "macOS and Linux"

    ```bash
    git clone https://github.com/flyingriverhorse/Koloni.git
    cd Koloni
    uv venv .venv --python 3.12
    uv pip install --python .venv/bin/python -r requirements-dev.lock
    uv pip install --python .venv/bin/python --no-deps -e .
    npm --prefix frontend ci
    npm --prefix frontend run build
    .venv/bin/python -m app.main
    ```

"Running scripts is disabled on this system"? See [When Windows refuses
npm](install.md#windows-refuses-npm).

The last line starts KOLONİ.

### The first start

Either way, KOLONİ prints a link and opens it in your browser:

```
KOLONİ is open at http://127.0.0.1:8790/#key=…
```

Keep that window open while you use KOLONİ; Ctrl+C in it stops KOLONİ. If no page opened, open the link yourself.
You need the link once in each browser; after that `http://127.0.0.1:8790` is enough, also after a restart.
For Docker, another port, or where your data goes, see [Install](install.md).

The page now shows **First steps**: a model, a folder, a first job. Only the step you are on is open. (**Help** › **Show the
first steps** brings them back once hidden.)

## 2. An AI model { #2-add-a-model }

KOLONİ is free; the AI model behind it comes from you. KOLONİ looks by itself for what is on this computer, and the first
step says what it found:

- **"Claude Code is ready. New chats run on claude-opus-5-5, with your own plan."** Nothing to do. The same goes for Codex and
  GitHub Copilot; the model named is the one that runs there. **Change** opens the place over the message box where the chat's model is
  picked. **Use something else** asks what else you have: another plan, a key, a model on this computer.
- **"Claude Code is installed, but not signed in."** Press **Open a terminal to sign in**. A window opens with Claude Code's
  own sign-in already typed in (Codex works the same). You sign in there yourself; KOLONİ never does it for you. Come back
  to the page, and the step is done. Where no window can be opened, the command stands there with **Copy**.
- **"agy is installed. Whether it is signed in could not be checked."** KOLONİ cannot tell agy's sign-in. To use it all the
  same, press **Open its settings**, then **Make default**.
- **"What do you already have?"** Nothing was found. Pick one:
    - **A subscription** (Claude, ChatGPT, GitHub Copilot or Google): pick your plan's program and press **Add provider**.
      Its **Setup** box shows the command for what is missing.
    - **An API key**: pick **Anthropic** or **Another service**, give the key and a **Default model** (and the
      **Address** of another service), and press **Add provider**.
    - **Neither**: run a model on this computer. It needs a strong graphics card;
      [a model server](../models/setup-local.md) says how.

    Once it is ready, a button at the top of the **Models** page leads on: **Now choose a folder**.

![First steps on the canvas: Claude Code is ready, new chats run on claude-opus-5-5 with your own plan, with Change beside it and Use something else; under it Where should the work happen?, with Choose a folder and Make me an empty one](../images/first-steps.png)

*First steps, where Claude Code is ready.*

On a fresh install KOLONİ makes the first CLI that is ready the one new chats run on, once. After that only you change it:
in First steps, or with **Make default** in a provider's **Settings** on the **Models** page.

That model is the **Orchestrator**: it plans, hands work out and checks it, so a strong one is worth it. It also uses a small
plan up faster; see [which model a chat uses](../models/providers.md#which-model-a-chat-uses). What an agent does counts
against your plan or key.

## 3. Choose a folder { #3-choose-a-folder }

**Where should the work happen?**

- **Choose a folder**: pick a project your agents may work in. For a first try, take a small one.
- **Make me an empty one**: give it a name. The page shows where it is made before you press **Make it**. A folder that is
  there already is never touched.

Your files stay where they are. KOLONİ keeps a history of the folder with git, so that changes can be taken back, and saves
your files into that history first.

Later, **+** over the canvas opens another folder. Or press **Chat without a folder** there and say what you want
and where: "make a folder called shop on my desktop and build a small page in it". The Orchestrator
[makes the folder and goes on in it](../use/chat-and-canvas.md#a-folder-by-asking).

??? note "If the folder is not a git repository yet"

    KOLONİ makes it one, so that each agent can work on a branch of its own: it runs `git init` and commits your files
    as the first commit, under KOLONİ's name. It puts the line `.koloni/`, its own folder, into your `.gitignore`. Left out are secrets (by name, by what KOLONİ knows, or shaped like a key),
    links, `.koloni/`, files over 50 MB and, where there is no `.gitignore`, dependency and build folders. A line at the
    top of the page says what was committed and what was not, or why nothing was; the Project page's **Tests and git**
    keeps saying it. Nothing is pushed.

    A repository that has no commit yet is left to you: make its first commit yourself.

## 4. Ask for something { #4-write-your-first-message }

**What would you like done?** shows three small jobs. Press one and it is put in the message box; nothing starts before you
press **Send**. Or write your own. This one shows how a team works:

> Have a Coder add a README that explains how to run this project. I'll look first.

"I'll look first" keeps the result out of your folder until you say so. Without it, the Orchestrator takes finished work
in when it judges it ready.

The chat shows a row for the Coder, and the canvas a box for each agent with its tools, commands and files. The
Orchestrator's answer may end while the Coder works. You can go on writing; the Coder's report wakes the next answer.

!!! warning "What runs without asking you"

    A new chat is at **Full auto**, named beside the message box; until your first answer a line over the box says what
    that means. Agents change files and run commands without asking. A
    second model, Full auto's judge, looks first at what leaves the ordinary, and refuses what it finds risky. A Claude
    Code, Codex or Copilot you added runs **Native**, on [its own check](../models/setup-cli.md#how-it-runs) instead.
    Neither is a wall: see [Permission levels](../use/permissions.md).

## 5. Look at the work and put it in { #5-answer-the-cards }

When the Coder is done, a card comes in the chat: **Put README.md into your folder?** Press **Look at it** to see what is in it.

![The chat after the first piece of work: the card Put README.md into your folder? with the file's lines open, and Look at it, Put it in and Throw it away](../images/first-merge.png)

*The Coder's work on its card, the README's diff open.*

- **Put it in** brings the work into your folder, as one git commit. Nothing is pushed.
- **Throw it away** deletes it.
- Or write what should be different, and the Orchestrator sends the Coder on.

Your first piece of work is done. The answer ends with what came of it: "README.md went into your folder. Coder wrote it: 1
new file, 7 lines.", with **Open**. Changed your mind? **Undo** takes it out of your folder again.

??? note "If no such card comes"

    - The Orchestrator did the job itself. Then the change is in your folder already. Open the file in the
      **Workspace** tab: **Put it back as it was**, under **More**, takes it back.
    - Git can hold no branch here (no commit yet, or a very large project). Then agents write in your folder too.
    - Something was refused. Its row says why; to have it done, [ask again in your own
      words](../use/permissions.md#not-done-this-turn).
    - The answer failed. The error says what to do next, and with no model leads back to the first step; see [Troubleshooting](../troubleshooting.md#when-a-turn-fails).

What waits for you is counted at **Work** on the left rail, also while you do something else.

## Next

- [Say it aloud](../use/voice.md): **Talk**, beside the message box.
- [Agree on a plan first](../use/plan-first.md), for a bigger job.
- [Have the tests run](../tools/built-in.md#the-orchestrators-own-tools): say "run the tests".
- [KOLONİ's words](concepts.md), each in two or three sentences.

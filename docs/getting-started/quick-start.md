# Quick start

From nothing to a first finished piece of work, in five steps.

## 1. Install and start { #1-install-and-start }

You need [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/), Python 3.12, 3.13 or 3.14, and Node.js 24.
Open a terminal where KOLONİ's folder should go, and run:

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

The last line starts KOLONİ. It prints a link and opens it in your browser:

```
KOLONİ is open at http://127.0.0.1:8790/#key=…
```

Keep that window open while you use KOLONİ; Ctrl+C in it stops KOLONİ. If no page opened, open the link yourself.
You need the link once in each browser; after that `http://127.0.0.1:8790` is enough, also after a restart.
For Docker, another port, or where your data goes, see [Install](install.md).

The canvas now shows **First steps**: a provider, a folder, a message. The step you are on has a button.

## 2. Add a model { #2-add-a-model }

A **provider** is where a model runs. KOLONİ starts with one called **Local**: a model server on this computer, at
`http://127.0.0.1:8080/v1`. If yours answers there, this step is done already. If not, take the way that fits you:

- **Claude Code or Codex, installed before KOLONİ's first start:** it is on the list already. Go on below.
- **Another CLI, or one installed later:** press **Add a provider**, pick it and press **Add provider**. Its **Setup** box shows the command for what is missing.
- **An API key or another model server:** press **Add a provider** and pick **Anthropic** (your key and a **Default
  model**), **Another service** or **Your own model server** (its **Address**, and a key if it needs one). Press **Add
  provider**.

**Then make it the one new chats run on.** First steps says that Local isn't answering and offers another provider: press
**Use … for new chats**. Or open the **Settings** of yours on the **Models** page and press **Make default** on its
**Connection** tab. **Test** beside it checks it.

![First steps on the canvas: Local isn't answering, and new chats run on it; Claude Code is set up too, with the button Use Claude Code for new chats](../images/first-steps.png)

*First steps, where Local does not answer.*

Sign in to a CLI in your own terminal; KOLONİ never signs in for you. What it uses counts against your plan.

## 3. Choose a folder { #3-choose-a-folder }

Press **+** over the canvas, then **Choose a folder on this computer**, and pick a project your agents may work in. For a first
try, take a small one.

No folder yet? Press **Chat without a folder** and say what you want and where: "make a folder called shop on my desktop and
build a small page in it". The Orchestrator [makes the folder and goes on in it](../use/chat-and-canvas.md#a-folder-by-asking).

??? note "If the folder is not a git repository yet"

    KOLONİ makes it one, so that each agent can work on a branch of its own: it runs `git init` and commits your files
    as the first commit, under KOLONİ's name. Left out are secrets (by name, by what KOLONİ knows, or shaped like a key),
    links, `.koloni/`, files over 50 MB and, where there is no `.gitignore`, dependency and build folders. A line at the
    top of the page says what was committed and what was not, or why nothing was; the Project page's **Tests and git**
    keeps saying it. Nothing is pushed.

    A repository that has no commit yet is left to you: make its first commit yourself.

## 4. Ask for something { #4-write-your-first-message }

Write this in the message box and press **Send**:

> Have a Coder add a README that explains how to run this project. I'll look first.

"I'll look first" keeps the result out of your folder until you say so. Without it, the Orchestrator takes finished work
in when it judges it ready.

The chat shows a row for the Coder, and the canvas a box for each agent with its tools, commands and files. The
Orchestrator's answer may end while the Coder works. You can go on writing; the Coder's report wakes the next answer.

!!! warning "What runs without asking you"

    A new chat is at **Full auto**, named beside the message box. Agents change files and run commands without asking. A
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
    - The answer failed. The error says what to do next; see [Troubleshooting](../troubleshooting.md#when-a-turn-fails).

What waits for you is counted at **Work** on the left rail, also while you do something else.

## Next

- [Say it aloud](../use/voice.md): **Talk**, beside the message box.
- [Agree on a plan first](../use/plan-first.md), for a bigger job.
- [Have the tests run](../tools/built-in.md#the-orchestrators-own-tools): say "run the tests".
- [KOLONİ's words](concepts.md), each in two or three sentences.

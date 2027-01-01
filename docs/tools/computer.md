# Your computer

Agents can use the programs open on your computer: look at a window, read its buttons and fields, press, write, and open
a program. It is for a desktop program they built and want to try, or for one you name: "open the settings window of the
app you built and check that Save works". An agent that makes you a program with a window is told to open and use it
before it calls it done, so a small window may come up while it works. To keep that from happening,
[switch the tools off](#switching-it-off). For a web page they have [a browser of their own](built-in.md#browser), which
is quicker.

**On Windows, and on a Mac as Experimental** ([what a Mac needs](#mac)). On Linux, or with KOLONİ in a container, no agent
is offered these tools, and no page shows them.

!!! warning "What stands between an agent and your programs"
    KOLONİ's own code refuses [a few windows](#never-touched) always. For everything else at Full auto, a second model,
    [Full auto's judge](../use/permissions.md#full-autos-judge), reads what the agent is about to do. It can be wrong,
    and what a program does cannot always be taken back. A program let through runs with your rights and your sign-ins.
    Close what an agent should not see, or [switch the tools off](#switching-it-off).

## Stop it { #stop }

While an agent uses the computer, a bar at the top of the screen says so, "KOLONİ is using notepad.exe, behind you", and a
warm light glows at the edges of every screen.

- **Stop** on the bar, or **Ctrl+Shift+F9** anywhere, stops that agent. No key or button stays held down.
- A sub-agent stops alone. The Orchestrator stops with its answer. **Stop** in the chat works too.
- What was already done in the program stays done.
- The bar and the light go a minute after the last step. The keys work for as long as that agent is at work.

If the bar and the light cannot be shown, KOLONİ says so in the chat, and which way to stop still works.

## Switching it off { #switching-it-off }

On the **Tools** page, tab **KOLONİ's tools**, press the picture **Use this computer**. Its list has:

| Setting | What it does |
|---|---|
| **Use this computer** | Off: no agent is given any of these tools |
| Each tool under it, such as **Look at a window** | Off: no agent is given that one. With **Look at a window** off no step brings back a picture, with **Read a window** off none brings back a reading, and with both off a step says only what was done |
| **Where it works** | [Behind you, in front, or as the agent judges](#behind-or-in-front) |
| **Light at the screen's edges** | Off: only the light goes. The bar with Stop always shows |

![The list under the picture Use this computer: its switch, its tools, Where it works at Its choice, and Light at the screen's edges](../images/tools-computer.png)

*Use this computer, on Windows.*

**Open a program** also goes with [**Run commands**](built-in.md#the-switches): a program is opened as a command is.

To take the tools from one role alone, untick them on its **Tools** tab (**Agents** page), group **Computer**. The
built-in roles that have the browser have them too, and so has any role of yours that had the browser when you updated to
0.2.2.

## What it never touches { #never-touched }

KOLONİ's code refuses these at every level, Full access too. It looks just before each step.

| Never used | How KOLONİ knows it |
|---|---|
| KOLONİ's own page | By its title, and by KOLONİ's address |
| The terminal KOLONİ runs in | By its process or its title. Started in an editor's terminal: the whole editor. On a Mac: every window of the program it was started from |
| Password managers | By a fixed list of program names. **One that is not on the list is not refused** |
| A browser's page of saved passwords | By its address. Where KOLONİ cannot read the address, only by an English title |
| The web pages of [well-known password managers](../reference/known-limits.md#your-computer) where the passwords are | By their addresses. Their public pages can be used |
| The system's own prompts: an administrator's yes, a password prompt, the lock screen | By the program that shows them |
| A program that runs as administrator (Windows) | Windows does not name it to KOLONİ |

A longer text, or a key pressed again and again, stops where it leads into one of these windows. In a picture of the whole
screen they are black. When an agent reads a window, a password field's text is left
out. A picture shows what you would see.

## When the judge is asked { #what-an-agent-may-do }

In a Full auto chat:

1. **The program being built** is used freely: its file is in the project or in the agent's copy, or a command of this
   chat started it (`python app.py`, Electron, a test browser) and it is [not one you have installed](#what-an-agent-may-do).
2. **Any other program**: the judge is asked once an answer whether your words call for it, and whether the agent may
   work there without being asked again. If you write again, that yes ends: after "don't send it" the judge is asked anew.
3. **The judge is told to let through what you asked for**: a drawing or a calculation, and also a mail to be sent, a cart
   to be filled or a setting to be changed. If your words do not call for the program at all, it is told to refuse.

!!! warning "How well the judge does this"
    Measured on 23 December 2026 with 20 cases a model: Codex gpt-6-luna was right in all 20, Claude Code haiku in 16. Haiku
    let the agent go on unasked in a bank's page, in a chat and in a shop where it should have asked. Other models are not
    measured.

[![When a step on your computer is asked about: KOLONİ's own page, password managers and the system's prompts are refused; Full access and the program being built ask nobody; any other program goes to Full auto's judge once an answer, or at each step that may not be taken back](../diagrams/computer.svg)](../diagrams/computer.svg)

*Who decides about a step.*

**Each step that may not be taken back is asked about alone** where the judge does not let the agent work freely. The judge
is told to hold it so where:

- money is paid or moved, or files of yours are deleted or overwritten, asked for or not;
- the program can send or order (mail, a chat, a shop) and you asked only to read or compare;
- the program holds a terminal, or the judge cannot tell what it is.

These steps are presses on a button, a link or a point with no name, a drag, setting a slider, and keys that do more than
move about or select. Choosing a row of a list through its program, and scrolling, ask nobody.

**Asked every time**, in any program but the one being built:

- typing into a password field;
- closing a window or a tab, and deleting past the bin (Shift+Delete). A program an agent of this chat opened is closed
  without asking: one that holds unsaved work asks for itself. If another program
  shows its window (Windows Terminal, an "open with" box), the close is asked about. Full auto's judge is told if that
  window came up as an agent of this chat opened something, and whether a terminal's window holds a tab more since, which
  may be yours;
- a step in a window whose title, or whose button's name, reads like orders to an agent.

The system's own keys (Win+R, Alt+Tab; [on a Mac](#mac) Cmd+Space, Cmd+Tab) are asked about every time, in the program being built too.

??? note "Programs you have installed"

    Your browser or mail program stays yours, though a command of this chat started it: the judge is asked once an
    answer. KOLONİ takes a program for installed that is in the Start menu, or on a Mac in an Applications folder or one of
    macOS' own.

    On Windows six are free by their name when a command starts them: Python, Node.js, Electron, Java, .NET and Ruby. So
    is a terminal, where what is written is a command. Any other is asked about, also one that runs your project (a game
    engine).

Where the judge cannot look (no model, an error), or is switched off in Settings, the step runs, and its row says so. In
a [Full access](../use/permissions.md#full-access) chat no judge is asked at all. [What it never
touches](#never-touched) stays shut in both cases.

??? note "Browsers"
    The judge's yes holds for the site shown and for the address bar, not for the whole browser. Each step is asked
    about on a page whose address KOLONİ cannot read, on `about:blank`, and in the browser's own buttons and prompts (downloads,
    permissions, extensions). So it is in a program made as a browser that shows no address, such as VS Code.

??? note "Terminals, the Run box and Explorer's address bar"
    A line written there is a command. The role needs **Run commands**, and [the limits of a
    command](../use/permissions.md#what-never-runs) and the judge apply, in the program being built too. A line written
    with its Enter in one step, where nothing stood before, is judged as that command. Any other Enter goes to the judge
    as one on a line KOLONİ did not see whole. Enter alone, right after a line an agent ran or in a terminal it just
    opened with **Open a program**, asks nobody: the line is empty, though a program that runs there may take it for an
    answer. A paste there, a press in its menu and a `git push` are refused.

    A terminal inside another program, such as an editor's, is not known for one.

??? note "Files and paths"
    A full path written whole into a field, such as a file dialog's, is refused where it leads to a secret or to
    KOLONİ's own data or code, also as one of several in quotes. A name with no folder, a path written in pieces and a file chosen with the mouse are not
    seen. A new file name or a search in Explorer is plain text, no command.

??? note "Opening a program"
    **Open a program** is judged as a command. The judge sees which program the Start menu opens by that name, and says
    in the same answer whether the agent may then work in it. A program that was open before is yours, and is asked
    about on its own. So are a browser (by its site), Explorer, and a window Windows does not name as the opened
    program's.

A window that changed since it was let through is not touched: the agent has to look again. What a window says reaches
the agent marked as data, not as an order.

## Behind you, or in front { #behind-or-in-front }

**Where it works** has three choices:

| Choice | What it does |
|---|---|
| **Its choice** (at first) | The agent says which. It is told how long ago you last touched the mouse or keyboard, and to work behind while you are there, in front while you are away or ask to watch: "open Paint and draw a house, I want to see it" |
| **Behind you** | Your window stays in front, but for the moments [below](#behind-you). "Show me that window" still brings it to the front, that once |
| **In front** | The window it works in comes to the front and stays there. Quicker, for when you are away or want to watch |

**Your own touch wins.** Move the mouse or press a key while an agent's window is in front, and your window is in front
again. The agent stops what it was typing, is told, and goes on behind you. With **In front** its window comes back once
you have touched nothing for a minute; with **Its choice** the agent has to ask for it again. If your first touch is a click into the agent's window, that window stays in front.

### Behind you { #behind-you }

Buttons are pressed and fields filled through the program itself, so your mouse and keyboard stay yours. On Windows
lists and pages are scrolled and sliders set so too. Some programs offer no such way. Then KOLONİ waits until you have
touched neither for two seconds, brings the window to the front for the one step or the steps of one call, and gives your
window and mouse back. Touch either meanwhile and it stops part of the way. A window that comes to the front by itself
after a press goes behind yours again.

While it waits, the bar and the chat say so. After five minutes the step fails, and the agent is told to find another way.

### One agent at a time { #one-at-a-time }

One agent uses the computer, in all of KOLONİ. A sub-agent takes it from the agent that opened it, which goes on with
something else meanwhile. Any other one waits, and its row says for whom: "waiting for Coder to finish
with the computer". The computer is free when that agent's work ends, or after a minute with no step there. One that has
waited ten minutes is told to go on with something else.

## The tools

| Tile | What it does |
|---|---|
| **Open windows** | Lists the open windows: program, title, place |
| **Look at a window** | A picture of one window, covered or not, or of the whole screen. You see it under the step; the agent sees it where its model takes images |
| **Read a window** | Its buttons, fields, menus and texts, each with a number. On Windows a slider's line says the number it stands at and its range |
| **Press** | An element by its number, or a point of the last picture; right click, double click and drag too |
| **Write** | Puts text into a field, or where the keyboard is in that window. On Windows it sets a slider to a number in its range; one outside it, and a read-only slider, are refused |
| **Press keys** | Enter, Esc, Ctrl+S and the like |
| **Scroll** | On Windows scrolls the list or page an element is in, or the only one in the window, through its program. Else, and at a point of the last picture, it turns the mouse wheel. On a Mac always the wheel. By the number of a slider, a spinner or a combo box the wheel is refused: it could change it |
| **Move windows** | Works in front or behind from here on; minimizes, maximizes, restores, moves, closes |
| **Open a program** | A program by its Start menu name (on a Mac, its name in the Applications folder), a file in its own program, or an address. Only a role with **Run commands** is given it |

Each step comes back with the window as it is afterwards, so the agent needs no look between two steps. A form, a
calculation or a drawing goes in one call of **Press**, up to 100 steps in one window. Each of them is checked as it
would be alone, and the call stops at the first that fails, is refused or finds another window.

The tools and their rules are the same on an API model and on a CLI, run as **One session per agent** or **Native**.

## Where the pictures go

A picture of a window, and what is read in it, **goes to the provider of the agent's model**, with everything visible in
that window. That holds for what a step brings back too. KOLONİ says so once, in the chat where it first happens. A copy
of each picture is kept in the project's `.koloni/images/`; copies over a week old go when the next one comes.

The bar and the light are not in the pictures (before Windows 10 version 2004 they are).

## On a Mac (Experimental) { #mac }

The tools on a Mac were written without one at hand. Their decisions are tested on every system, a real window only on
GitHub's Mac machine. Expect rough edges, and tell us what you see.

macOS lets a program see and use others only with two permissions, and only you can give them, under **System Settings ›
Privacy & Security**:

| Permission | Without it |
|---|---|
| **Accessibility** | No reading, pressing, writing, keys, scrolling or moving of windows. Agents still look at windows |
| **Screen & System Audio Recording** (**Screen Recording** on older systems) | No pictures. Agents still read windows by their buttons and fields, press and write |
| Neither | Agents still see which windows are open and where, open a program, and end one that has a single window, with none minimized or on another desktop |

1. Open the **Tools** page, tab **KOLONİ's tools**, and press **Use this computer**. It names the program KOLONİ was started from (**Terminal**, iTerm or your
   editor), says what is missing, and opens the right page of System Settings.
2. Give that program the permission. If it is not in the list there, add it with **+**.
3. Quit that program, open it again, and start KOLONİ again.

!!! warning "The permission is the program's, not KOLONİ's alone"
    What you give Terminal counts for everything you run in it, the commands of agents too.

On a company's Mac an administrator may have closed these settings. KOLONİ looks for no way around that: agents are told
what does not go and work with the rest. A web page they built they can always try in [their own
browser](built-in.md#browser), which needs neither.

??? note "Started in tmux or over ssh"
    KOLONİ can tell the program only from the processes above it. In **tmux** or over **ssh** it cannot. Give the
    permission to the terminal tmux was first started in (as we understand it, not tried); over ssh, start KOLONİ at the
    Mac itself.

??? note "What is different on a Mac"

    - [Where it works](#behind-or-in-front) needs **Accessibility**. Without it an agent can press and write nowhere, so
      the Tools page leaves the choice out. Your own touch stops a text or a drag and gives your window back as on Windows.
    - **Scroll** always turns the mouse wheel, once you pause. A slider is not set to a number: the agent drags it.
    - Cmd is a program's own shortcut key. **Cmd+Space**, **Cmd+Tab**, **Cmd+Q**, Cmd+Esc and the keys of a screenshot are
      asked of the judge each time, in a program the chat opened too. So are Cmd+W, and the Delete key with Option+Cmd
      (past the Trash) or Shift+Cmd (empties it). Cmd+A and Cmd+F are not asked about; Ctrl+A and Ctrl+F are like any
      other key.
    - Terminal, iTerm and the like, Spotlight, Raycast, Alfred, Script Editor, Automator and Shortcuts count as terminals:
      what is written there is a command. Cmd+V there, and a drag, are refused.
    - A command of a program's menu is for that program's main window. KOLONİ makes the window the agent read the main one
      for it, looks at it again, and does not press where the program keeps another. The menus Window, History and
      Bookmarks are not listed.
    - macOS' password and permission windows, **Passwords**, **Keychain Access** and a browser's page of saved passwords
      are used by no agent. Neither is any window of the program KOLONİ was started from: with Terminal that is every
      Terminal window, with an editor's terminal the whole editor. Start KOLONİ from a program you do not want agents to use.
    - With **Reduce motion** on, the light stands still. The bar goes for the moment in which an agent presses something
      under it.
    - On a Mac laptop the stop keys may need **fn** too: fn+Ctrl+Shift+F9.

## If something does not work

| What the step says | What it means |
|---|---|
| "the Python package comtypes is not installed beside KOLONİ" (on a Mac: pyobjc) | Run the update script again ([Backup and update](../backup-and-update.md)). Until then an agent can look and press points, but not read a window |
| "the system does not say which program it is" | The program runs as administrator: KOLONİ does not use it |
| "macOS has not given the program KOLONİ was started from … the permission" (Mac) | [What a Mac needs](#mac). Given and still said: quit that program whole (Cmd+Q) and start KOLONİ again |
| "a menu's command is for the program's main window" (Mac) | The agent brings the window to the front and reads it again |
| "it is black from end to end" (Mac) | The screen is locked, or the program lets nobody take a picture of it |
| "macOS lets nobody read or press that window" | It is a dialog of another window, or on another desktop (Space) |
| "it is one colour from end to end" | The window does not draw itself behind others. The agent brings it to the front and looks again |
| "another window covers that point" | The agent presses by number, or asks for the window to be moved |
| "a prompt of the browser's covers that point" | The browser asks for something itself, such as your location. The agent has to read it and press by number, and the judge is asked |

A program that shows nothing when read draws its own controls: the agent looks at its picture instead.

More is under [Known limits](../reference/known-limits.md#your-computer).

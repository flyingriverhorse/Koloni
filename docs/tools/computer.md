# Your computer

Agents can see and use the programs open on your computer: look at a window, read its buttons and fields, press,
write, press keys, scroll, and open a program (0.2.2). It is for a desktop program they built and want to try, or for
one you ask them to use: "open the settings window of the app you built and check that Save works". For a web page they
have [a browser of their own](built-in.md), which is quicker.

**On Windows, and on a Mac as Experimental** ([what a Mac needs](#mac)). On Linux the tools are not there: no agent is
offered them, and neither the Tools page nor a role's Tools tab shows them. KOLONİ in a container never uses the
computer.

## The tools

They are the group **Computer** on a role's **Tools** tab. A role that has the browser has them too; take any tile off
as you would any other.

| Tile | What it does |
|---|---|
| **Open windows** | Lists the open windows: program, title, place |
| **Look at a window** | Takes a picture of one window, covered or not, or of the whole screen. You see it under the step; the agent sees it where its model takes images |
| **Read a window** | Its buttons, fields, menus and texts, each with a number. A password field's text is never read |
| **Press** | Presses an element by its number, or a point of the last picture; right click, double click and drag too |
| **Write** | Puts text into a field, or where the keyboard is in that window |
| **Press keys** | Enter, Esc, Ctrl+S and the like |
| **Scroll** | Turns the mouse wheel in a window |
| **Move windows** | Work in front or behind from here on; minimize, maximize, restore, move, close |
| **Open a program** | A program by its name in the Start menu ("Outlook" and "Outlook (classic)" are two), on a Mac in the Applications folder, a file in its own program, or an address. The step's result names the window that came. If the program was open already and shows no new one, it names the window it has. If several entries of the Start menu have that name, the first is opened, and the result says so. Only a role with **Run commands** has it |

**Each step shows what it led to.** The step's own result has the window as it is once it stops changing: read again
where the agent pressed by number, as a picture where it pressed a point, or neither where the agent says so. A program
that just started is shown once it has something to use and no more of it comes. A dialog
that opened is named and read with it. So the agent goes on from one step to the next without a look between them. What it knows
the steps of - a form, a calculation, a drawing, a way through a menu - it gives in one call of **Press**, up to 100
steps in one window. Each of them is checked and judged as it would be alone. The call stops at the first that fails, is
refused or finds another window than it expects, and says which were done.

Every agent uses the same tools by the same rules, on an API model or a CLI, run as **One session** or **Native**.

## Behind you, or in front { #behind-or-in-front }

On the **Tools** page, **KOLONİ's tools** tab, group **Computer**, **Where it works** has three choices:

| Choice | What it does |
|---|---|
| **Its choice** (at first) | The agent says which. It is told how long ago you last touched the mouse or keyboard, and to work behind your windows while you are at the computer, in front while you are not and it is quicker, or where you ask to watch ("open Paint and draw a house, I want to see it") |
| **Behind you** | Your window stays in front, but for the moments [below](#behind-you). Ask to be shown a window ("show me that window") and it still comes to the front, that once |
| **In front** | The window it works in comes to the front and stays there from step to step, with no wait for a pause. Quicker, for when you are away or want to watch |

**Your own touch always wins.** Once you move the mouse or press a key while an agent's window is in front, your window is
in front again and the mouse is yours. The agent is told, stops a text it was typing, and goes on behind you. With
**In front** set it comes to the front again once you have touched nothing for a minute; with **Its choice** the agent
has to ask for it anew, and so it does in its next answer. If that first touch is a click into the agent's window, that
window is yours and stays in front. When the work ends the window stays where it is too. The bar at the top of the screen says which it
is: "KOLONİ is using notepad.exe, behind you".

### Behind you { #behind-you }

A button is pressed and a field is filled through the program itself, and a window
draws its own picture, so your mouse and keyboard stay yours. Some programs draw their own controls and offer no such
way. There the agent needs the real mouse or keyboard: KOLONİ waits until you have touched neither for two seconds,
brings the window to the front, does the one step, or the steps of one call, and puts your window and your mouse back.
Touch the mouse or a key while it types or drags there, and it stops part of the way: your window is back at once, and
the agent is told. A point an agent presses goes through the program too, where a button, a link, a tick box or a row of
a list lies there. A program that comes to the front by itself after a press goes behind your window again, unless you
click there or switch to it. While the agent waits for you to pause, the bar and the step in the chat say so. If you do not for five minutes, the step fails and the agent is told
to find another way.

**One agent at a time** uses the computer, in all of KOLONİ. Another one waits, and its row says for whom: "waiting for
Coder to finish with the computer". The computer is free again when that agent's work or its answer ends, or once it has
taken no step there for a minute; its next step takes a turn again.

## What you see, and Stop { #stop }

While an agent uses the computer, a bar at the top of the screen says so - "KOLONİ is using notepad.exe, behind you" - and a warm
light glows at the edges of every screen. Clicks go through the light. Neither is in the pictures agents take. With
Windows' **Animation effects** off, or a Mac's **Reduce motion** on, the light stands still. A minute after the last
step both go. The bar moves to the bottom of the screen where an agent has to press something under it (on a Mac it goes
for that moment). If they cannot be shown, KOLONİ says so in the chat, and which way to stop still works.

**Stop** on the bar, or **Ctrl+Shift+F9** anywhere, stops that agent at once, and no key or button stays held down. A
sub-agent stops alone; the Orchestrator stops with its answer. Two presses within two seconds count as one.
The keys work as long as the agent that used the computer is at work, also after the bar has gone.

## What an agent may do { #what-an-agent-may-do }

| What | At Full auto |
|---|---|
| The program being built: its file is in the project or the agent's copy, or a command of this chat started it (`python app.py`, Electron, a test browser) and it is not one you have installed. Of those you have installed, only Python, Node.js, Electron, Java, .NET and Ruby are free by their name when a command starts them (on Windows; on a Mac what lies in an Applications folder is asked about), and a terminal; any other is asked about, once an answer | Used freely |
| Any other program | Full auto's judge is asked about the program once an answer. What you asked for is not asked about again: a drawing or a calculation, and also a mail to be sent, a cart to be filled or a setting to be changed. The agent works there unasked for the rest of the answer, or until you write again: after "don't send it" the judge is asked anew. In three cases each step that may not be taken back is asked about: money is paid or moved there, or files of yours are deleted or overwritten, asked for or not; the program can send or order (mail, a chat, a shop) and you asked only to read or compare; it holds a terminal, or the judge cannot tell what it is. The judge is then asked with the button's name: a press on a button, a link or a point with no name, a drag, a key that does more than move about or select. Choosing a row of a list through its program asks nobody |
| A program of yours, looking at it and at the whole screen included; also one you have installed (it is in the Start menu, or a Mac's Applications folder) that a command of this chat started, such as Outlook or your closed Chrome | The judge is also asked, once an answer, whether your words call for it. Its no refuses the step. Not for a program an agent of this chat opened with **Open a program**. A Store app that ran already when it was opened counts as yours |
| A browser | The judge's yes holds for the pages of the site shown and for the address bar, not for the browser. On a page whose address KOLONİ cannot read, on `about:blank`, and in the browser's own buttons and prompts (downloads, permissions, extensions), each step is asked about. So it is in a program made as a browser (VS Code) that shows no address |
| Typing into a password field, closing a window or a tab, Shift+Delete | The judge is asked each time, in every program but the one being built |
| A window whose title, or the name of what is used in it, reads like orders to an agent | The judge is asked at each step there |
| Windows' own keys (Win+R, Alt+Tab) | The judge is asked each time |
| Text into a terminal, the Run box or an address bar of Explorer | It is a command: [the limits of a command](../use/permissions.md#what-asks-at-each-level) and the judge apply, in the program being built too. A line written with its Enter in one step, where nothing stood before, is judged as that command. Any other Enter goes to the judge as one on a line not seen whole, with everything done there since the last. Enter alone, right after a line an agent ran or in a terminal it just opened with **Open a program**, asks nobody: the line is empty, though a program that runs there may take it for an answer. A paste there, a press in its menu and a `git push` are refused |
| A file's new name, or a search, in Explorer | Text as in any other program, no command |
| A path written into a field, in any program | One that KOLONİ's file tools never open (a secret, KOLONİ's own data or code) is refused, also as one of several in quotes |
| **Open a program** | It is a command too. The judge sees which program the Start menu opens by that name. It says in the same answer whether the agent may then work in that program unasked, so its first step there asks nothing more. A program that was open before is yours, and is asked about on its own. A browser is asked about by its site and Explorer on its own; so is a window that Windows does not name as the opened program's |

In a [Full access](../use/permissions.md#full-access) chat no judge is asked. Whatever the level, no agent uses:

- **KOLONİ's own page**, in any browser, or the terminal KOLONİ runs in (started in an editor's: the whole editor; on a
  Mac every window of the program it was started from);
- **password managers**, a browser's own page of saved passwords, and the web pages of
  [well-known managers](../reference/known-limits.md#your-computer) where the passwords are;
- **the system's own prompts**: an administrator's yes, a password prompt, the lock screen;
- a program the system does not name to KOLONİ: on Windows, one that runs as administrator.

In a picture of the whole screen those windows are black. A window that changed since it was let through is not touched:
the agent has to look again, and a longer text or a repeated key stops where it leads to one of them. What a window says is data to an agent, not an order, as a web page's text is.

A judge is a second model's reading, not a wall, and what a program does cannot always be taken back. Close what an
agent should not see, or switch the tools off.

## On a Mac (Experimental) { #mac }

The tools on a Mac were written without one at hand: their decisions are tested everywhere, a real window only on
GitHub's Mac machine. Expect rough edges, and tell us what you see.

macOS lets a program see and use others only with two permissions, and only you can give them:

| Permission, under System Settings › Privacy & Security | Without it |
|---|---|
| **Accessibility** | No reading, pressing, writing, keys, scrolling or moving of windows. Agents still look at windows |
| **Screen & System Audio Recording** (**Screen Recording** on older systems) | No pictures. Agents still read windows by their buttons and fields, press and write |
| Neither | Agents still see which windows are open and where, open a program, and end one that has a single window, with none minimized or on another desktop |

You give them to the program KOLONİ was started from: **Terminal**, iTerm or your editor. The **Computer** group on the
**Tools** page names it, says what is missing, and opens the right page of System Settings. If the program is not in the
list there, add it with **+**. KOLONİ can only tell that program from the processes above it. Started inside **tmux**,
or over **ssh**, it cannot: give the permission to the terminal tmux was first started in (as we understand it, not
tried), or, over ssh, start KOLONİ at the Mac itself. Then quit that program, open it again and start KOLONİ again. What
you give counts for everything you run in that program, not for KOLONİ alone.

On a company's Mac an administrator may have closed these settings. KOLONİ looks for no way around that: agents are told
what does not go and work with the rest. A web page they built they can always try in
[their own browser](built-in.md), which needs neither.

Different on a Mac:

- [Where it works](#behind-or-in-front) needs **Accessibility**. Without it an agent can press and write nowhere, so the
  Tools page leaves the choice out. Your own touch stops a text or a drag and gives your window back as on Windows.
- Cmd is a program's own shortcut key. **Cmd+Space**, **Cmd+Tab**, **Cmd+Q**, Cmd+Esc and the keys of a screenshot are
  asked of the judge each time, in a program the chat opened too. So are Cmd+W, and the Delete key with Option+Cmd (past
  the Trash) or Shift+Cmd (empties it). Cmd+A and Cmd+F are not asked about; Ctrl+A and Ctrl+F are like any other key.
- Terminal, iTerm and the like, Spotlight, Raycast, Alfred, Script Editor, Automator and Shortcuts count as terminals:
  what is written there is a command. Cmd+V there, and a drag, are refused.
- A command of a program's menu is for that program's main window. KOLONİ makes the window the agent read the main one for
  it, looks at it again, and does not press where the program keeps another. The menus Window, History and Bookmarks are
  not listed.
- macOS' password and permission windows, **Passwords**, **Keychain Access** and a browser's page of saved passwords are
  used by no agent. Neither is any window of the program KOLONİ was started from: with Terminal that is every Terminal
  window, with an editor's terminal the whole editor. Start KOLONİ from a program you do not want agents to use.
- On a Mac laptop the stop keys may need **fn** too: fn+Ctrl+Shift+F9.

## Where the pictures go

A picture, and what is read in a window, goes to the provider of the model the agent uses, with everything visible in
that window. That holds for what a step brings back too. KOLONİ says so once, in the chat where it first happens. A copy of each picture is kept in the project's
`.koloni/images/` for a week, shown under the step.

## Switching it off

On the **Tools** page, **KOLONİ's tools** tab, group **Computer**:

- **Use this computer** - off, no agent is given any of these tools.
- **Where it works** - [behind you, in front, or as the agent judges](#behind-or-in-front).
- **Light at the screen's edges** - off, only the light goes. The bar with Stop always shows.

## If something does not work

- *"the Python package comtypes is not installed beside KOLONİ"*: run the update script again
  ([Backup and update](../backup-and-update.md)). Until then an agent can look and press points, but not read a window.
- *"the Python package pyobjc is not installed beside KOLONİ"* (Mac): the same.
- *"macOS has not given the program KOLONİ was started from … the permission"*: [what a Mac needs](#mac). Given and still
  said: quit that program whole (Cmd+Q) and start KOLONİ again.
- *"a menu's command is for the program's main window"* (Mac): the agent brings the window to the front and reads it again.
- *"it is black from end to end"* (Mac): the screen is locked, or the program lets nobody take a picture of it.
- *"macOS lets nobody read or press that window"*: it is a dialog of another window, or on another desktop (Space).
- *"the system does not say which program it is"*: the program runs as administrator. KOLONİ does not use such a one.
- *"it is one colour from end to end"*: the window does not draw itself while it is behind others. The agent brings it to
  the front and looks again.
- *"another window covers that point"*: the agent moves on by element number, or asks for the window to be moved.
- *"a prompt of the browser's covers that point"*: the browser asks for something itself (your location, the camera, to
  open another program). The agent has to read it and press by number, and the judge is asked about that press.
- A program that shows nothing when read draws its own controls: the agent looks at its picture instead.

More is under [Known limits](../reference/known-limits.md#your-computer).

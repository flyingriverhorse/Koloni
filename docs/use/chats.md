# Chats

**Chats** on the left rail opens the list of the open project's chats: on top **Now**, what is at work and what
waits for your word there, and under it each chat with how it stands. **All projects** lists every folder's.

Reloading the page reopens the chat you were viewing. If it was archived or deleted, or you open the app
in a new tab, you start on the newest chat outside the archive, if any.

![The Chats page: the heading Chats with one row of tools beside it - Search by name, All states, Last activity, New chat, From a GitHub issue…; under it the Now strip across the page with its cells, "Nothing at work; 1 thing waits for your word. Today 9 done. 1 chat ended where you have not looked since. What waits is on Ready for you.", Go to Ready for you, and what the cells mean; under it the project folder, with Project page beside its heading, and its chats, each with Project page and Archive at its right - "Change the agents file" with a honey-rimmed cell and "Waits for your word · File change", "Say hello" with a green cell and "Done · not seen · 1 agent · Local · fake-qwen · 138 tokens", "Review the greeting" with a green cell and "Done · 2 agents · Local · fake-qwen · 312 tokens", "Ideas for the logo" with an empty cell and "No answer yet"](../images/chats.png)

*The Chats page (the picture is from before 0.2.1: **Now** shows the open project's chats by default, "Now this project", and a chat no longer waits on a **Command**).*

## The list

**Projects**, beside **Show**, chooses what the page lists:

- **This project**, where it starts: the open chat's project's chats alone, under its folder.
- **All projects**: every folder's chats, as below.

In a plain chat (one with no folder), or with no chat open, the page lists every folder and **This project** is not
offered. A plain chat is never listed under a project: it is under **All projects**' **No folder**. The choice holds
while you go to other pages and back; reloading the page starts on the project again.

Under **All projects**, chats are grouped by folder, the open chat's folder first and open, the others folded; chats
with no folder are under **No folder**. Each folder says how many chats it holds; click its name to fold it.
**Project page** beside a folder's name opens that folder's [Project page](project-page.md) in a window over the list - for another folder than the open
chat's, it opens that folder's last chat first. Each chat of a folder has its own **Project page** beside **Archive**:
it opens that chat, then the page. Inside a folder, chats sit under **Today**, **Last 7 days** and **Older**, or are listed
by name. A chat that waits for your word comes first in its group. Archived chats are listed last, under
**Archived**.

- **Search by name** finds chats by their title, among those listed.
- **Show** keeps **All states**, **Failed or stopped**, or **Done**.
- **Sort by**: **Last activity** or **Name**.
- A chat that came from the To-do list has a mark, and its task's state beside it when the chat's
  own line does not say it already; one with kept work says "changes kept".

**Refresh conversations** (the round arrow beside the heading) reads the list again. The list also refreshes by itself
when you come back to the page or the window, and every 30 seconds while the page is in view.

## How each chat stands

Each row starts with a [cell](ready.md#the-cells) - the same hexagon as on Ready for you, with the
same meanings - and has one line under the chat's name:

| Cell | The line says |
|---|---|
| Honey rim, lightly filled | **Waits for your word**, and what: a question, a file change, a web request, a plan… |
| Honey, full | who is at work and how ("Orchestrator working, Coder waiting for a file"), and the branch they work on |
| Red-orange, full | **Stuck**: its last answer failed or was interrupted, or its To-do task is blocked |
| Green, full | **Done**, and what its last answer ran with: its agents, model and tokens |
| Empty | **Stopped**, or **No answer yet** |

A chat whose last answer ended - done, stuck or stopped - while you were not looking at it says so after
how it ended: "Done · not seen", "Stuck: its last answer failed · not seen", "Stopped · not seen". It is seen
once you open it, or once an answer of it ends while it is on screen in front of you (herdr's "done, not seen");
a desktop notice about it does not count as seeing it. Every chat there was when you upgraded to 0.1.11
counts as seen.

What waits for your word in a chat is what [Ready for you](ready.md) lists for it, and **Show** goes by
the same. A chat Ready for you has not read yet - or could not read - says what KOLONİ's list of the project's
chats says, **Waits for your word** with nothing after it, until it is read or that chat's state changes. A chat whose
state is not read at all has no cell and no line: the page says nothing it does not know.

## Now

**Now** is the strip across the top of the page, over the chats listed - "Now this project" for the open project's,
"Now every folder" under **All projects** - and it stays in sight while you scroll the list:

- a cell for each thing that waits for your word, each chat whose last answer ended where you have not
  looked since ("done · not seen", whatever the day), each chat at work (one that waits for your word too,
  while another of its agents works), and each chat whose last answer ended today stuck or done - in that
  order, what needs you most first (herdr's order); hover a cell, or let a screen reader say it, for its
  chat and its state;
- one sentence that counts them - "2 chats at work; 2 things wait for your word. Today 1 stuck. 1 chat
  ended where you have not looked since." What waits is counted for the chats listed, with the open project's To-do
  and Memory items;
- **Go to Ready for you**, Work's tab where what waits is answered;
- what the cells mean.

On a narrow window (980 px or less) Now wraps onto a few lines; it is still on top of the list but
scrolls away with it, so the list keeps the screen.

## Starting a chat

- **New chat** starts a chat in the open chat's folder.
- **From a GitHub issue…** starts a chat from an issue, with the issue attached. See
  [Starting from a GitHub issue](workspace.md#starting-from-a-github-issue).

## Archiving and deleting

**Archive** puts a chat away; **Unarchive** brings it back. Tick chats, or **Select all**, then
**Archive selected**. Only archived chats can be deleted: **Delete selected** asks first, and "This
cannot be undone in KOLONİ."

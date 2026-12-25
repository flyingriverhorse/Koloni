# Chats

**Chats** on the left rail lists your chats and says how each one stands. On top is **Now**: what is at work, and what
waits for your word.

![The Chats page: the heading Chats with one row of tools beside it - Search by name, This project, All states, Last activity, New chat, From a GitHub issue…; under it the Now strip across the page with its cells, "Nothing at work; 1 thing waits for your word. Today 1 done. 1 chat ended where you have not looked since.", a button to what waits, and what the cells mean; under it the project folder, with Project page beside its heading, and its chats, each with Project page and Archive at its right - "Change the agents file" with a honey-rimmed cell and "Waits for your word · Question", "Say hello to new customers" with a green cell and "Done · not seen · 1 agent · Local · qwen3-coder · 138 tokens", "Check the cart's total" with a green cell and "Done · 2 agents · Local · qwen3-coder · 330 tokens", "Ideas for the logo" with an empty cell and "No answer yet"](../images/chats.png)

*The Chats page.*

Reloading the page opens the chat you were in. If that chat is gone, or you open KOLONİ in a new tab, you start on the
newest chat outside the archive.

## The list

**Projects**, beside **Show**, chooses what you see:

- **This project**: the chats of the open chat's project. The page starts here after each reload.
- **All projects**: every folder's chats, the open one first and the others folded. Chats with no folder are under **No
  folder**.

In a chat with no folder, or with no chat open, every folder is listed and **This project** is not offered.

You can narrow the list down:

- **Search by name** looks at the titles of the chats listed.
- **Show**: **All states**, **Failed or stopped**, or **Done**.
- **Sort by**: **Last activity** or **Name**.

A chat that waits for your word comes first in its group. **Project page**, beside a folder or a chat, opens that folder's
[Project page](project-page.md) over the list; for another folder it opens one of its chats first.

A row may also carry a mark: its To-do task's state, **changes kept**, **1 report waits** (an agent's report reaches the
next answer once you write there), or **Full access** ([the level](permissions.md#full-access)).

The list refreshes when you come back to the page, and every 30 seconds while you look at it. **Refresh conversations**
(the round arrow) does it at once.

## How each chat stands

Each row starts with a [cell](ready.md#the-cells) and has one line under the chat's name:

| Cell | The line says |
|---|---|
| Honey rim, lightly filled | **Waits for your word**, and what: a question, a file change, a plan, a finished agent’s work once the chat is at rest… |
| Honey, full | who is at work and how ("Orchestrator working, Coder waiting for a file"), and the branch they work on |
| Red-orange, full | **Stuck**: its last answer failed or was interrupted, or its To-do task is blocked |
| Green, full | **Done**, and what its last answer ran with: its agents, model and tokens |
| Empty | **Stopped**, or **No answer yet** |

**Not seen** means that the chat's last answer ended while you were not looking at it: "Done · not seen". It is seen once
you open the chat.

A chat whose state KOLONİ has not read has no cell and no line.

## Now

**Now** stays on top while you scroll. It counts what is on the list under it ("Now this project", or "Now every folder"
under **All projects**):

- one cell for each thing that waits for your word, each chat that ended unseen, each chat at work, and each chat that
  ended today, stuck or done, in that order. Point at a cell for its chat and its state;
- one sentence with the numbers: "2 chats at work; 2 things wait for your word. Today 1 stuck. …";
- **Go to Work**, where you answer what waits ([Work](ready.md)).

On a narrow window (980 px or less) it scrolls away with the list.

## Starting a chat

- **New chat** starts a chat in the open chat's folder.
- **From a GitHub issue…** starts a chat with the issue attached
  ([Starting from a GitHub issue](workspace.md#starting-from-a-github-issue)).

## Archiving and deleting

**Archive** puts a chat away, and **Unarchive** brings it back. To archive several, tick them, or **Select all**, and press
**Archive selected**. Archived chats stand last in the list, under **Archived**.

Only archived chats can be deleted. **Delete selected** asks first: "This cannot be undone in KOLONİ."

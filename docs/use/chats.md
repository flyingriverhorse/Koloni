# Chats

**Chats** on the left rail is where you find a chat and go into it. On top is a comb of what matters now; under it is a list
of every other chat. A click on a cell or a row opens the chat. What a chat asks you is answered in the chat, or on
[Work](ready.md).

![The Chats page of the project shop: the heading Chats with Search by name, This project, From a GitHub issue… and New chat beside it; under it the comb, headed "1 chat waits for you. 1 finished while you were away." with Go to Work at its right, and in it a honey-rimmed cell "Change the agents file, Question", a green-rimmed cell "Say hello to new customers, Done, not seen, open now" and a dashed cell "New chat"; under the comb the filter All, 1 waits for you, 2 done, 1 idle, then Last activity, Project page and Select; under Today the rows "Check the cart's total" with a green cell and "Done · 2 agents · Local · qwen3-coder · 330 tokens" and "Ideas for the logo" with an empty cell and "No answer yet", each with its date](../images/chats.png)

*The Chats page: what matters now in the comb, every other chat in the list.*

Reloading the page opens the chat you were in. If that chat is gone, or you open KOLONİ in a new tab, you start on the
newest chat outside the archive. If you had closed the last [project tab](chat-and-canvas.md#tabs-above-the-canvas), the Canvas
stays empty until you open a chat.

## Now: the comb { #now }

A chat has a cell while it needs you or you have not seen how it ended. What needs you most is at the left:

| Cell | The chat | Its cell goes when |
|---|---|---|
| Honey rim | waits for you: a question, on a card or in a message, a plan, finished work, work at its plan's limit that only you can start again… | you answer |
| Honey, full | is at work, with who works | its answer ends |
| Red-orange rim | is stuck, and its last answer ended since you last opened it: the answer failed or was interrupted, or the chat's To-do task is blocked | you open it |
| Green rim | finished and you have not opened it since | you open it |

Its row is then in the list, also when it is still stuck: the row says so. A chat stands in one place only, never in both.
A To-do task that is marked blocked while no new answer ended shows on the chat's row, not in the comb.

While the mouse or the keyboard is in the comb, no cell moves: what a chat does shows in its cell, and new chats and the
order come when you leave it.

- The sentence over the comb counts it: "2 chats wait for you. 1 is at work." With nothing in it, it says "All quiet."
- **Go to Work** is there while a card of a chat waits for you. A question in a message is answered in its chat: a click on the cell
  opens the chat at it.
- Point at a cell for the chat's whole name and state. **open now** marks the chat you are in.
- With more chats than the comb has room for, a cell says how many more there are. They are in the list, those that wait for
  you first, under **Waiting for you**. Click the cell to go there; it also clears the search and the filter.
- The dashed cell **New chat** starts a chat in the open chat's folder.

## The list

**Projects**, beside the search, chooses what you see, in the comb and in the list:

- **This project**: the chats of the open chat's project. The page starts here after each reload.
- **All projects**: every folder's chats, the open one first and the others folded. Chats with no folder are under **No
  folder**. A cell says its folder too.

In a chat with no folder, or with no chat open, every folder is listed and **This project** is not offered.

To find a chat:

- **Search by name** looks at the names of the chats. Rows that do not match go; cells that do not match fade and stay where
  they are.
- **The filter** under the comb counts the chats by how they stand: "1 waits for you", "2 stuck", "12 done". Click one to see
  only those, and again, or **All**, to see every chat. The numbers go with the search. Archived chats are not counted, but
  the filter finds them too.
- **Last activity** or **Name** sorts the list. By last activity it is under **Today**, **Last 7 days** and **Older**. In a
  wide window the rows stand two side by side, the first at the left.

**Project page** opens the [Project page](project-page.md) over the list. Under **All projects** it is at each folder's
heading; for another folder it opens one of its chats first. A folder keeps its heading when all its chats are in the comb or
archived.

A row may also carry a mark: its To-do task's state, **changes kept**, **1 report waits** (an agent's report reaches the
next answer once you write there), or **Full access** ([the level](permissions.md#full-access)). A chat in the comb has them
in what its cell says when you point at it.

The page refreshes when you come back to it, and every 30 seconds while you look at it. **Refresh conversations** (the round
arrow) does it at once.

With the keyboard, Tab goes to the comb once and the arrow keys go from cell to cell; in the list, the arrow keys go
from row to row. Enter opens the chat.

## How each chat stands

Each row starts with a [cell](ready.md#the-cells) and has one line under the chat's name:

| Cell | The line says |
|---|---|
| Red-orange, full | **Stuck**: its last answer failed or was interrupted, or its To-do task is blocked |
| Green, full | **Done**, and what its last answer ran with: its agents, model and tokens |
| Empty | **Stopped**, or **No answer yet** |

A chat that has no room in the comb has a honey cell here: **Waits for your word** and what, or who is at work ("Coder
working"), the branch they work on and the model.

**Not seen** means that the chat's last answer ended while you were not looking at it: "Done, not seen" on its cell. It is
seen once you open the chat. A chat you stopped is not in the comb; its row says "Stopped · not seen".

A chat whose state KOLONİ has not read has no cell and no line.

## Starting a chat

- **New chat** starts a chat in the open chat's folder. On a phone it is the dashed cell of the comb.
- **From a GitHub issue…** starts a chat with the issue attached
  ([Starting from a GitHub issue](workspace.md#starting-from-a-github-issue)).

## Archiving and deleting

**Archive** puts a chat away, and **Unarchive** brings it back. The button is at the end of a chat's row when you point at the
row; on a touch screen it is always there. To archive several, press **Select**, tick them, or **Select all**, and press
**Archive selected** or **Unarchive selected**. While you select, the chats of the comb have a row too, so you can tick them.
**Cancel** ends it. Archived chats stand last in the list, folded under **Archived**. An archived chat that waits for you or
is at work still has its cell; use **Select** to bring it back.

Only archived chats can be deleted. **Delete selected** asks first: "This cannot be undone in KOLONİ." When no chat
is left, you see the empty Canvas, with **Open a project** and **Chats**.

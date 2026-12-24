# To-do

To-do holds a project's tasks, in your order. **Nothing on it starts by itself**: you tell the Orchestrator which tasks to
work on, and you decide when each is done. Open **Work** on the left rail, then its tab **To-do**.

![Work on its To-do tab - "To-do · 3" beside Ready for you under the heading: a story that is done, a story at work - its first task's cell honey, the second's empty - and the tasks without a story](../images/ready-todo.png)

*Each story is a card with its tasks. The meaning of the cells is under the cards.*

## Working through To-do

1. Say it in a chat: "work through the login story", or "do the two bugs on To-do".
2. The Orchestrator reads the list and opens agents as for any message. They go on in the background after its answer,
   and their report wakes the next one ([Agents in the
   background](../use/talk-while-agents-work.md#agents-in-the-background)).
3. It marks a task **doing** while it works on it. That is a label with a link to the chat; it starts nothing.
4. It marks the task done with its evidence: a commit, a test run, or one sentence why.
5. You press **Done** to agree, or **Reopen**.

!!! warning "An agent's done is a record, not a check"
    KOLONİ does not check the evidence. A task that waits for this one still waits until you press **Done**. If the work
    itself is not in the project yet, the row says so beside **Done**.

**Stop everything** stops this work as any other. To have it done while you are away, see [Leaving work
running](overnight.md).

## Adding tasks

- **One task**: type in **Add a task — title, then Enter**. You can also set its **Priority**, a **Detail**, **Done when
  (optional)**, its **Story** and its **Type** (task or bug).
- **From a rough note**: write it in **Your rough note** and press **Split into tasks**. A model, in the role of the **Hive
  keeper**, drafts stories and tasks: at most 4 stories and 12 tasks. Change the draft, then press **Add** on a story,
  **✕** on a task, or **Add all**. Nothing is saved until you add it.
- **From a talk**: **Plan it in a chat** opens a Full auto chat with the Hive keeper. It reads the project and adds tasks
  at once.

The line under the buttons says which model is asked first and whether it costs money. If that one does not answer, the
next is asked in the same press.

![Work's To-do tab: a rough note in its box, and under it the first of the drafts the model wrote from it: its story, title, priority, detail and Done when, a cross to drop it, and Add](../images/todo-draft.png)

*A rough note split into two stories and three tasks.*

## Follow-up tasks

When work is left over at the end of an answer, the Orchestrator adds it to To-do. The Hive keeper and the Scout can add
and change tasks too. None of them asks you first, and none of it starts work.

- Each task added and each change is a row of [Decided for you](../use/decisions.md), with **The task** to find it here. A
  changed title's row says what it was.
- Delete what you do not want. KOLONİ does not remember a deleted task: the same work can be added again.
- An agent can open again a task you marked done. It cannot decide a **done?** card: that one is yours.
- A task whose words read like orders to an agent is added all the same. Its row and the chat say so, and agents get it
  marked as data. Tasks never reach Full auto's judge or the push question.

??? note "Cards from an older version"
    Under **Waiting for your word** on **Ready for you** there may still be a proposed task (**Add to To-do**, **Edit**,
    **Not wanted**), a proposed change (**Change**, **Reject**) or a **done?** (**Done**, **Not yet**). **Approve all** adds all new
    tasks. What the Orchestrator rejected at Full auto is folded under **Rejected by the Orchestrator**, with **Add**.

## Stories { #goals-and-stories }

A **story** is tasks and bugs that go on together. Tasks of no story are on the card **Without a story**. Click a card to
open the story's panel: its state, its chat, its [notebook](#the-storys-notebook) and its tasks.

| State | When |
|---|---|
| **○ todo** | No task has started |
| **● running** | The work of a task is running (a task only marked **doing** does not count) |
| **⚠ stuck** | A task is stuck |
| **done?** | Every task is done, or waits for your word |
| **✓ done** | You pressed **Close story** |

**Close story** changes the state and nothing else: no check, no merge. **Open it again** undoes it. Under the panel's **⋯** are
**Rename** and **Delete**; deleting a story keeps its tasks.

In the panel, drag a task to change its order. Its **⋯** has **Edit** (its story and type too), move up and down,
**Waits for** (which tasks to finish first; the Orchestrator reads it) and **Delete**. The filters **All**, **Todo**,
**Running** and **Done** are on the page's bar.

![A story opened over To-do's cards, from the right: its state, its notebook with who wrote each note and when, and its two tasks](../images/todo-tree.png)

*A story's panel.*

??? note "Names of stories"
    A name is used once in a project, since agents name a story by it. Upper and lower case, the Turkish İ and ı, double spaces
    and characters nobody sees make no difference. A closed story's name counts too. Two older stories whose names are
    now the same both stay; an agent is asked for the exact one.

### The job's notebook {#the-storys-notebook}

A story drafted by **Split into tasks** can have a short notebook with the Hive keeper's decisions. It is in the story's
panel, and behind **notes** on the [strip over a chat](../use/chat-and-canvas.md#what-the-chat-shows) that works on it.

**It is for you to read. Agents are not given it.** What they must know belongs in a task's detail, its "done when", or your
message.

![A chat working on a story: the Orchestrator read To-do and marked its first task doing ("Read the To-do list 1 time, changed 1 task"); the strip over the chat reads "Story · Two-step sign-in · 1 / 3 · notes", and its notebook is open - the Hive keeper's decision](../images/story-notebook.png)

*The strip over a chat, and the notebook opened from it.*

??? note "What a note may hold"
    One line of at most 200 characters; the newest 20 are kept. Secrets KOLONİ knows and the project's variables are masked.
    A word next to an invisible character is hidden whole. A secret split by a space or a line's end, or written with look-alike
    letters, is **not** found. A note that reads like orders to an agent is kept and marked.

??? note "What an older version left"
    Until 0.2.0 To-do ran its tasks itself. Its notes stay to read, and a task left queued or doing sits on the list. A
    story's branch (`koloni/<its name>-…`) stays in git: merge it with git, or ask the Orchestrator to.

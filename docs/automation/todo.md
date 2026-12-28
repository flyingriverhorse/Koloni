# To-do

To-do holds a project's tasks, in your order. **Nothing on it starts by itself**: you tell the Orchestrator which tasks to
work on, and you decide when each is done. Open **Work** on the left rail, then its tab **To-do**.

![Work on its To-do tab: a sentence on what waits, the filters Open, Done and All, New story; each story a card with its tasks as a plain list, and Add to To-do at the right](../images/ready-todo.png)

*Each story is a card with its tasks. What you open, or add, is at the right.*

## The list

The sentence at the top says what waits for you here, what is blocked and what is being worked on. **Open**, **Done** and **All**
choose which tasks you see; a task an agent calls done is still under **Open** until you agree.

A row has the task's name, **High**, **Low** or **Bug** where it is one, and one word only when there is something to say: **doing**,
**blocked** (with why) or **done**. Click a row to read the task at the right:

- who added it, and who says it is done, with the evidence;
- its detail, **Done when**, and what it **waits for**;
- **Work on it in a chat**: opens a new chat with the words written in its message box. Nothing is sent until you press
  **Send**;
- its status, **Edit**, **Move up**, **Move down** and **Delete**.

Drag a row to change its order, or onto another story to move it there; a line over the list says that it moved.
Without a mouse, open the task: **Move up** and **Move down** do the first, **Edit** the second. High ones stay on top,
then normal, then low.

## Working through To-do

1. Say it in a chat: "work through the login story", or "do the two bugs on To-do". Or open the story or the task on
   To-do and press **Work through it in a chat** or **Work on it in a chat**: the words are written, and you press
   **Send**.
2. The Orchestrator reads the list and opens agents as for any message. They go on in the background after its answer,
   and their report wakes the next one ([Agents in the
   background](../use/talk-while-agents-work.md#agents-in-the-background)).
3. It marks a task **doing** while it works on it. That is a label with a link to the chat; it starts nothing.
4. It marks the task done with its evidence: a commit, a test run, or one sentence why.
5. The task's row says "An agent says it is done". Press **Done** there to agree, or open it for the evidence and
   **Reopen**.

!!! warning "An agent's done is a record, not a check"
    KOLONİ does not check the evidence. A task that waits for this one still waits until you press **Done**. If the work
    itself is not in the project yet, the row says so.

**Stop everything** stops this work as any other. To have it done while you are away, see [Leaving work
running](overnight.md).

## Adding tasks

**Add to To-do**, at the right, has two ways:

- **One task**: type **What needs doing?**, then Enter. Pick its **Story**, **Priority** and **Type** (task or bug) if you like;
  **Add detail** and **Say when it is done** open two more boxes. The story stays picked for the next one, and the **+** on a
  story's card picks it for you. Paste several lines and they go to the rough note.
- **A rough note**: write what you have in mind, then press one of the two:
    - **Split into tasks**: a model, in the role of the **Hive keeper**, drafts stories and tasks, at most 4 stories and 12
      tasks. The draft takes the note's place. Change it, then press **Add** on a story, **✕** on a task, or **Add all**.
      **Drop the draft** brings your note back. Nothing is saved until you add it.
    - **Plan it in a chat**: starts a Full auto chat with your note, sent at once. The Hive keeper reads the project and adds
      tasks at once.

Each button says what it uses before you press it. Split names the model it asks first and whether that costs money; if that
one does not answer, the next is asked in the same press.

![The draft of a rough note at the right of To-do: a story, its tasks each with a title and Done when, a cross to drop one, and Add](../images/todo-draft.png)

*A rough note split into stories and tasks.*

## Follow-up tasks

When work is left over at the end of an answer, the Orchestrator adds it to To-do. The Hive keeper and the Scout can add
and change tasks too. None of them asks you first, and none of it starts work.

A fault that turns up beside the job is not lost: an agent names it in its report and leaves it. The Orchestrator is told to
mend a small one near the work, to put any it leaves on To-do, and to tell you which it did.

- Each task added and each change is a row of [Decided for you](../use/decisions.md), with **The task** to find it here. A
  changed title's row says what it was.
- Delete what you do not want. KOLONİ does not remember a deleted task: the same work can be added again.
- An agent can open again a task you marked done. It cannot decide a **done?**: that one is yours.
- A task whose words read like orders to an agent is added all the same. Its row and the chat say so, and agents get it
  marked as data. Tasks never reach Full auto's judge or the push question.

??? note "Cards from an older version"
    Over the list, under **Waiting for your word**, there may still be a proposed task (**Add to To-do**, **Edit**,
    **Not wanted**) or a proposed change (**Change**, **Reject**). **Approve all** adds all new
    tasks. A task at **done?** has its **Done** on its own row. What the Orchestrator rejected at Full auto is folded under **Rejected by the Orchestrator**, with **Add**.

## Stories { #goals-and-stories }

A **story** is tasks and bugs that go on together. Tasks of no story are on the card **Without a story**. **New story**
makes one. Click a story's name to read it at the right: its state, its chat, its tasks and its
[notebook](#the-storys-notebook).

| State | When |
|---|---|
| **to do** | No task has started |
| **running** | The work of a task is running (a task only marked **doing** does not count) |
| **stuck** | A task is stuck |
| **done?** | Every task is done, or waits for your word |
| **done** | You pressed **Close story** |

When every task of a story is done, its card says **All done** and has **Close story**. Closing changes the state and
nothing else: no check, no merge. A closed story is under **All** and **Done**; **Open it again**, once you open it, undoes it. **Rename** and
**Delete** are at the foot of what you read at the right; deleting a story keeps its tasks.

![A story opened at the right of the list: its state, Work through it in a chat, its two tasks, and its notebook with who wrote each note and when](../images/todo-tree.png)

*A story, opened beside the list.*

??? note "Names of stories"
    A name is used once in a project, since agents name a story by it. Upper and lower case, the Turkish İ and ı, double spaces
    and characters nobody sees make no difference. A closed story's name counts too. Two older stories whose names are
    now the same both stay; an agent is asked for the exact one.

### The job's notebook {#the-storys-notebook}

A story drafted by **Split into tasks** can have a short notebook with the Hive keeper's decisions. It is shown where you read the story, and behind **notes** on the [strip over a chat](../use/chat-and-canvas.md#what-the-chat-shows) that works on it.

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

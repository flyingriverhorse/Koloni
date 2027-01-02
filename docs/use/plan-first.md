# Plan first, and Spec and plan

You can agree on a job before it is done. The permission level's menu under the message box has **Before the work starts**, with three
choices:

| Choice | What a new message gets | The level's button says |
|---|---|---|
| **Off** | The work starts at once | "Full auto" |
| **Plan first** (`/plan`) | A plan on a card. Nothing changes before you approve it, there or in words | "Full auto · plan" |
| **Spec and plan** (`/spec`) | Questions until nothing is open, then a design on the same card | "Full auto · spec" |

**Which one?**

| | Plan first | Spec and plan |
|---|---|---|
| Choose it when | you know what you want, and want to see the steps before they are done | you are not sure yet what you want, or there is more than one way |
| Before the card | a question only where it cannot plan without you | one question at a time, each with what it recommends; for a big job also the two or three ways there are |
| The card | **Approve this plan?** | **Approve this design?**: the steps too, and under **Details** why, what is left out, the ways weighed, the decisions and **Done when** |
| Which jobs | every message, but what you write [into approved work that goes on](#after-you-approve) | any but a question or a job with one obvious result |
| Kept in the project | `.koloni/plans/` | `.koloni/specs/` |

`/plan` and `/spec` alone turn their choice on, and off again. **With a job after it**, the message is sent at once: `/plan add a CSV
export` gets a plan for that job alone, and the chat's choice stays as it was. `/spec add a CSV export` turns **Spec and plan** on, as
that takes more than one message; turn it off in the menu when you are done. Each chat keeps its own choice. A new chat can start with one: Settings › How
agents work › [A new chat starts with](../settings.md#a-new-chat-starts-with) › **Before the work starts**. A chat with no folder
keeps the choice, but goes by it only once it is moved into a folder.

**Or say it in the chat**, with the choice on Off, in any language. See [Say it in words](#in-words).

To talk only, before a job or after it, write [`/grill` or `/explain`](#grill-and-explain).

**What KOLONİ holds:** with Plan first nothing can change before you approve, from your message on. With Spec and plan that is
so once the design is on its card. To ask first, and to put it there, is what the Orchestrator is told.
A message into approved work that [goes on](talk-while-agents-work.md#into-the-work), or that was [cut short](talk-while-agents-work.md#go-on), is answered
as part of that work, with no new plan.

**Open wide** on a plan or design card opens a tab beside the chat. Uncheck a step to hide it and its explanation.
Clear an edit and both the card and the tab stay empty until you type again. You cannot approve an empty edit.
On a phone, press **Chat** to return to the card. Approve, edit or reject there. While a later message is being
answered you cannot approve: [the plan waits](#while-the-card-waits). Opening the tab writes no file. Once you decide, the tab shows
your decision and the text on record.

## Plan first { #plan-first }

1. **Send your message.** The Orchestrator writes a plan for you to decide on, not for a programmer: one sentence on what you
   will have, then a few short steps, and a question only where your choice changes the result. At any permission level it can
   only list, read and search files, look at pictures, read notes, memory and the project's To-do, and ask you questions.
   Your **Strongest** model writes the plan ([Tiers](../models/tiers.md)). Where the chat's own model has that tier, it writes the plan itself, wherever it stands in the tier's order, and also where agents may not use it or its plan is past the share from which picks step down. If your account does not have it, or
   [its plan is used up](../models/limits.md#a-plan-that-is-used-up), the next strongest does, and the chat's own model
   last. The card says who planned, and the Orchestrator's **Details** why it was not the first.
2. **Read the plan** on the card **Approve this plan?** What the one who does the work needs (files, roles, checks, risks) is folded
   under **Details**. You need not open it.
3. **Choose the steps**, where the plan is one numbered list, or one list of headings "Step 1: …". Each step is a checkbox, and the plan's text above
   leaves them to the card until you decide. Uncheck one to leave it out. **Add something
   to do or to look at…**, then **Add** (or Enter), puts a line of yours under them. A plan written another way has no
   checkboxes and is approved as a whole. On **Work** the card has the steps, and over them
   what else the plan says: open where it is short, else under **Read the whole plan**. A long plan scrolls inside the card, and its
   buttons stay in sight.

    Does the plan ask you something? A paragraph with a question in it always stands open, here and in the chat, also where the text
    around it or **Details** is folded. Answer it in **Add something to do or to look at…** (a plan with checkboxes has it), in the text
    with **Edit**, or with **Reject** and your words.
4. **Decide.** **Approve** starts the work at once; with steps left out the button says "Approve 3 of 4 steps". The
   Orchestrator gets the whole plan with its details, the steps it must not do, and your lines in your own words. **Edit** lets you change
   the plan's text, then **Approve edited plan**. **Reject**, then **Reject plan**, takes a reason if you want to give one. The chat's next
   answer is told both: write "show me the plan again with that fixed". An older plan you reject beside a newer one is told of only
   once you reject the newer one too. Or [say it in the chat](#approve-in-words).

KOLONİ does not check that a step you left out was not done: look at what changed, as after any work.

<a id="while-the-card-waits"></a>
You can still write while the card waits. A yes [starts the work](#approve-in-words). An answer that brings no new plan and changes nothing leaves it as it is: the card moves
under that answer, and you approve it there. A new plan takes its place: the old card says so, and asks
nothing more. After work done since, it says "This plan was not decided", and can only be rejected. What you had typed on it is in the message box. Over the monthly budget, approving asks "Start the work anyway?", with **Go on anyway** and **Cancel**.

An answer is a plan only with a title first, numbered steps or a **Details** part. One with none of them, such as a question back, gets no card and
no document, also where no plan waits.

### Approve in your own words { #approve-in-words }

With **Plan first** on, write your yes instead of pressing **Approve**:

| You write | What happens |
|---|---|
| "Go ahead" | The work starts, as with **Approve** |
| "Yes, but leave the last step out. Then go ahead" | The Orchestrator changes the plan, and the work starts from the changed one, as with **Approve edited plan**. The card shows it as it was changed |
| "Leave the last step out" | No yes in it: the changed plan comes on the card |
| A question | An answer. The plan waits on |

Whether your message is a yes is the Orchestrator's reading. If it was one, the chat says so over the work, with your words, and that stays in sight once the work is done: "The
Orchestrator took your message "go ahead" as your yes to the plan". Where it asked you something first, your answer stands there too. If it misread you, press **Stop**. Before the work has begun, it does not begin, and the plan waits on
its card again, as it was before your message: a new yes or **Approve** starts it. A restart of KOLONİ does the same. Once it has begun, it ends there, and what was done by then you find in **Workspace** and in git.

KOLONİ holds the rest. Only a message of yours can do it, only for a plan that was on its card before you wrote, and only once. Over the
monthly budget or a provider's limit it takes the card, which asks you first. If you decide on the card meanwhile, that counts. With agy before 1.4.9, press **Approve**.

Which changes the Orchestrator makes itself, and which go to a sub-agent, is set by its own
[Tools tiles](../agents/roles.md#a-roles-panel).

### After you approve { #after-you-approve }

Your message in the chat says "Approved the plan", or "Approved the plan: 3 of 4 steps", with the plan folded in it. The work
runs as it does for any message:

- KOLONİ keeps what you approved as [a document in your project](#the-document).
- **With 2 to 30 steps left in one numbered list**, KOLONİ puts them over the message box as soon as you approve.
  It includes your added lines. Otherwise, and with agy before 1.4.9, the Orchestrator [lists the work itself](chat-and-canvas.md#the-steps-of-a-job).
- **No approved step gets lost while that work goes on**, in its answer, in those its agents' reports start and in those to what you write
  into it. One the Orchestrator says is not needed stays in the list, struck through: "Left out: the file says it already", or "Left out: no reason given". One
  it only forgot to list stays as it was. One your plan did not have says "Added on the way". Steps it sends in other words and
  without their numbers are not taken: KOLONİ shows it the numbered list and asks again. If the work is cut short, by a **Stop** or because KOLONİ
  closed, write "go on": the same list goes on, with no new plan ([more](talk-while-agents-work.md#go-on)).
- Each agent works on a git branch of its own, and its finished work waits on a card
  ([From an agent's branch to GitHub](workspace.md#the-way-of-the-work)). In a folder with no git, agents write in the project itself.
- The Orchestrator takes the work in when it judges it ready. If you want to look first, say so in the chat.
- **To add, change or drop something on the way, write it.** It goes into the work, with no new plan and no second approval:
  with **Send now** while an answer runs, and with **Send** while only agents are at work
  ([more](talk-while-agents-work.md#into-the-work)). For a job of its own write `/plan` and the job.
- No test runs by itself at the end. Say "run the tests" if you want to be sure of it.

**A push needs your own words.** "Add a CSV export and push it to origin" lets the push go. The plan's text does not count, even
once you approve it, and neither does what you add with **Edit** or as a line under its steps. The same goes for a pull request, a role the plan names and a line
to keep as a preference. A push nobody typed for is refused, also in an answer that an agent's report started. Say it in the chat
instead, also while the work goes on: with **Send now** your message goes
[into it](talk-while-agents-work.md#send-now-and-after-this-turn), and counts as your own words ([one key for a push](permissions.md#two-keys-for-a-push)).

### The document { #the-document }

When you approve, KOLONİ itself writes the plan to `.koloni/plans/YYYY-MM-DD-<name>.md`, or the design to `.koloni/specs/`, and the chat says
where. Nothing is written before that, and nothing if you reject it. The name is the plan's own title or first heading. A plan with
neither is named by the first words of your request.

- It holds the text you approved, word for word, with your edits.
- Each step is a checkbox. KOLONİ ticks it when the Orchestrator marks the step done in
  [your list](#after-you-approve), and clears it when the step goes back to work. A line you reworded in the file is left alone.
- While that work goes on the boxes follow the list, so a tick you set by hand is cleared too. Once a new list took its place nobody ticks.
- Where there is no such list (a plan with no numbered steps, say), the Orchestrator is told to mark the document itself. In a
  design it always marks **Done when** itself.
- An agent the Orchestrator opens gets the path to read, not to mark.
- A step you left out is struck through, and your own lines stand under "The user added, in their own words".
- A secret KOLONİ knows, or knows by its shape, is written as `***`.
- No file is written over: a second one of the same name gets a number.

It is a new file of your project: it shows in **Workspace**, and in git unless your `.gitignore` leaves `.koloni/` out, and you may edit, commit or delete it. Edit it once the work
is over: a save at the very moment KOLONİ ticks a box can be lost. It is not counted as an agent's
change. If it cannot be written, because `.koloni` is a link, say, the chat says why and the work goes on without it.

### On the canvas { #on-the-canvas }

A small **Plan** node beside your message says how the plan stands: "being written", "proposed", "approved" or "rejected". Click it to
read the plan in the Inspector.

While a plan of several steps waits for your yes, its steps stand there as a map instead, in dashed boxes: what goes side by side, what
waits for what, and who is meant for each. The Orchestrator sends that map with its plan. Where it sent none, or one that
does not fit the card's steps, you see the **Plan** node. A step you uncheck on the card stays on the map until you approve.

Once you approve, the [map](chat-and-canvas.md#the-map-of-the-steps) shows what waits for what, who works on each step
and what was left out or added. Where the Orchestrator said what would show the job was done, that stands under the last step.
A step that a review sent back has a line to it:

![The same plan later: one step left out, with why, one more step in it that is done, and a line from the Reviewer to the agent that mends its two findings](../images/canvas-steps-back.png)

A plan with no list of steps has a **Plan** node beside the Orchestrator instead.

### Several plans to choose from { #several-plans }

With Plan first on, `/best` has several agents write a plan each. See
[Best way](best-way.md#with-plan-first-on-the-ways-are-plans).

## Say it in words { #in-words }

You do not need the menu. The Orchestrator reads what you ask for, and decides; KOLONİ looks for no fixed words.

| You write, for example | What happens |
|---|---|
| "Add a dark mode, but show me a plan first" | Its plan waits on the card **Approve this plan?**, as with [Plan first](#plan-first). For this one job: the menu stays as it was |
| "Let's design this together first" | [Spec and plan](#spec-and-plan) turns on in this chat, and its design waits on the card **Approve this design?**. The level's button shows it, and you turn it off there |
| "Just do it, don't ask", a question, a bug to mend, a small clear job | Neither. The work starts |

For a big job whose result is not clear, the Orchestrator is told to ask you once whether to talk it over first. It is told
never to put a plan or a document in your way unasked.

**Once a plan waits on its card**, the answer that wrote it can only read: KOLONİ refuses its own tools that write, run or open an
agent. It may still read what a running command printed, git's status, a web page or the page open in the browser. The card's
buttons come when the answer ends.

A change asked for in the same step as the plan waits too. With an Orchestrator that runs in a CLI (Claude Code, Codex, GitHub
Copilot, agy) this holds only for what it asks for after the plan: what it sent before is made.

**While a plan waits, no answer starts by itself**, with Plan first too. An agent's report, the end of GitHub's checks or of a long
command is kept, and the chat says "Reports wait: a plan waits for your word."

- **Approve** the plan, and they go into its work.
- **Reject** it, and an answer reads them at once.
- **Write a new message instead**, and they go into its answer. With Plan first on, they wait for
  your word on the plan.

A round of `/best` that ends meanwhile waits the same way, and goes on, or ends, in the answer that reads its reports. Agents
opened before the plan work on; one that asks the Orchestrator something meanwhile is told to go on without an answer.

**What KOLONİ cannot hold here:**

- A model may misread you: start at once, or plan where you wanted none. Say so in the chat. Before the plan is on its
  card, nothing stops it from changing a file. To be sure that nothing changes, use **Plan first** in the menu.
- **Codex run Native at Full auto asks KOLONİ nothing before it writes or runs a command.** After it put its plan on the card,
  only its instructions hold it. KOLONİ does refuse such a step of the other CLIs.
- **"Just do it" does not lift Plan first.** With Plan first on in the menu, a new job gets a plan whatever you write; your yes counts
  [once the plan is on its card](#approve-in-words). Spec and plan does go by it.

Only an answer to a message of yours does this. An answer an agent's report started, a sub-agent and a To-do task's work do
not turn planning on.

## Talk it over: /grill and /explain { #grill-and-explain }

Two commands for a talk with the Orchestrator. Each puts its name in the message box; write what it is about after it and send. Or ask
for the same in your own words: "question me about this before we start", "explain what you did here".

**`/grill a dark mode for the shop`, before the work.** The Orchestrator questions you until nothing that matters is open:

- A few numbered questions at a time, each with the answer it recommends and why. Reply in one message: "1 yes, 2 the other one, 3 you
  decide".
- What your project already answers it looks up, and does not ask.
- At the end: a short list of what was decided, and whether to start, make a plan or write a spec.
- Enough? Say "that will do, start" at any time.

**`/explain`, after the work.** It tells you in plain words what was done in this chat: what changed, why so, where to look and what
could go wrong. It is told to read the real changes and files for it. Name a thing to hear about that alone: `/explain the login
change`. Then it offers a few questions, one at a time, to check that you followed. You need not take them.

The Orchestrator is told to change no file in either; KOLONİ does not enforce that. With **Plan first** on, every message gets
a plan, so both are off until you switch it off.

## Spec and plan { #spec-and-plan }

For a job you want to think through together. The Orchestrator is told to work like this:

1. It reads the project, then asks what is still open, one question at a time, each with what it recommends. For a big job it also shows the
   two or three ways there are, and which one it would take.
2. When nothing is open, the **design** comes on the card **Approve this design?**: what you will have in a sentence or two, and the steps
   as checkboxes, with a line for your own. Folded under **Details**: why, what is left out, the ways it weighed, the decisions, and **Done when**, a
   numbered list of what can be shown at the end.
3. You [approve, edit or reject it](#plan-first), as you do a plan. Once it is approved, KOLONİ writes it to
   `.koloni/specs/YYYY-MM-DD-<name>.md` ([the document](#the-document)), and the work starts.
4. For a small job that one short document is all. For a big one the Orchestrator first writes a plan of its own to `.koloni/plans/`: the
   files, and who does each step. It does not ask about that again.
5. At the end it goes through **Done when** in the document and marks each point with how it was shown. In the chat it says what you have
   now, how to try it and what is missing: of Done when only a point that is not met, or one for you to look at.

A question, or a job with one obvious result such as a rename, goes with no card and no document.

- **You want something else while the card waits**: write it, "also add a sound". The design is made anew, and the card comes again.
  The older one can then only be rejected. The same goes for a change of mind later.
- **"Don't ask me"**: no question and no card. The Orchestrator decides itself, writes the document itself with what it decided, and goes on.
- **You change the choice** in the middle of a chat: the next step goes by it.

!!! note "What KOLONİ checks, and what it does not"

    Once the design is on its card, nothing changes before your click, [as with a plan asked for in words](#in-words). Before that, only the
    Orchestrator's instructions hold it: a model may skip the questions, or start at once. Say so, and it goes back. KOLONİ does not check
    that a step was marked, or that a **Done when** is true. Where nothing may change from your first word on, use **Plan first**.

??? note "What an agent on a branch may do with the plan"

    It is given the document's full path and may read it in the project. It is told to work in its own copy. A file tool's write to
    the project's plan is refused. A command that would change it there goes to Full auto's judge. At Full access, or in a CLI that goes by
    its own check, KOLONİ does not stop it.

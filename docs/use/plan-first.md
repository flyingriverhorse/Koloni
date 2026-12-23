# Plan first

The permission level's menu under the message box has **Before the work starts**, with three choices a chat keeps
for itself:

| Choice | What a new message gets | The level's button says |
|---|---|---|
| **Off** | The work starts at once. | "Full auto" |
| **Plan first** (`/plan`) | A plan to approve on a card, before anything changes. | "Full auto · plan" |
| **Spec and plan** (`/spec`) | The Orchestrator first agrees with you on what is wanted, as a design and a plan in files of the project. No card. [More](#spec-and-plan). | "Full auto · spec" |

`/plan` and `/spec` turn their choice on, and off again. A new chat can start with either: Settings › How agents
work › [A new chat starts with](../settings.md#a-new-chat-starts-with) › **Before the work starts**. A chat with no
folder keeps the choice, but goes by it only once it is moved into a folder.

The rest of this page is Plan first, then [Spec and plan](#spec-and-plan).

## While it plans

"Writing a plan: this message's work only reads, and nothing changes before you approve it." An answer that writes a plan
can only list, read and search files, look at images, ask you questions, read notes and recall memory, at
any permission level.

The plan says which role should do which part. Whether the Orchestrator makes a change itself in the work turn is
its own [Tools tiles](../agents/roles.md#a-roles-panel) (since 0.2.1): with its write tiles unticked, every change goes to a
sub-agent.

## The plan card

**Approve this plan?**

- **Approve** starts the work at once, following the plan.
- **Edit** lets you change the plan, then **Approve edited plan**.
- **Reject**, then **Reject plan**, with "Why not, in a sentence (optional)".

"Approve here — a new message plans again." If a later message started meanwhile, the card says "This
plan was not decided": reject it, or ask again.

If KOLONİ is over its monthly budget, approving asks "Start the work anyway?" with **Go on anyway**
and **Cancel**.

## After you approve

Your click starts the work, and it runs as a message you write does (0.2.0):

- Each agent the Orchestrator opens works on a git branch of its own (`koloni/coder-3f2a91`), in the
  background where it may; the Orchestrator's answer can end while it works, and its report wakes a
  new answer ([Leaving work running](../automation/overnight.md)). In a folder that is no git
  repository there is no branch: the agents write in the project itself, and there is no card.
- An agent's finished work waits on its card. The Orchestrator takes it in with `take_in` when it
  judges it ready, unless it reads that you want to look first or that it should not go in yet:
  it reads the chat - your request, and the plan you approved as the work's message - and
  KOLONİ does not check which. It runs the project's tests itself once the work is
  together. Or use the card's buttons ([Sub-agents](permissions.md#sub-agents)).
- Nothing runs by itself at the end of an answer: no end check, no fix rounds, no stronger model
  taking over (before 0.2.0 the plan's work was checked at its end and failing work sent back in
  rounds). Say "run the tests" and it does. See [The Orchestrator's own tools](../tools/built-in.md#the-orchestrators-own-tools).
- Whose words count: the request you typed - the message the plan answers - is your word in the
  work, as a message is in a plain chat: "Add a CSV export and push it to origin." lets the push go
  as it would there (at Full auto by [one key](permissions.md#two-keys-for-a-push), the push question). The plan's words
  are the model's, even once you approve them, and so is an edit you make to the plan before
  approving it: a push, a pull request, a role the plan names or a line it says to keep as a
  preference rests on nothing the plan says - say it in the chat instead. A push nobody typed for
  is refused, the Orchestrator told why - in an answer an agent's report woke too.

## On the canvas

An answer that writes a plan shows a small **Plan** node under your message, on a short dashed line
down from it. It says how the plan stands: "being written", "proposed" or "approved" (or "rejected").
In the answer that does an approved plan's work, a small **Plan** node stands over the Orchestrator, on a dashed line down to it.
The legend calls both lines "From your message down to its plan, and from an approved plan down to the
Orchestrator that carries it out". Click a Plan node to read the plan in the Inspector.

## With /candidates

With Plan first on, a `/candidates` message's answer writes a plan too: the Orchestrator opens N agents that
only read, each answering with a plan of its own, and waits for them. It tells you the plans and ends
with the one it takes, saying whose and why - that is the answer's plan, on the same card as above, and
it waits for your **Approve**. Want another of them? Say so in the chat ("use the second one"), and the
next plan is that one. `/evolve` is not planned this way. See
[Candidates: with Plan first on](candidates.md#with-plan-first-on-the-candidates-write-plans).

## When there is no plan

Plan first applies to your own messages in a chat with a folder. A plain chat (no folder) never plans
first.

## Spec and plan { #spec-and-plan }

For a job you want to agree on before it is done. With **Spec and plan** on, the Orchestrator is told, at every step of an answer, to work
like this:

1. It reads the project, then asks you only what would change the result, one question at a time.
2. It writes the **design** to `.koloni/specs/YYYY-MM-DD-<name>.md`: what is wanted and why, what is left out, the
   ways it weighed and the one it chose, the decisions, and **Done when** - a numbered list of what can be shown at
   the end.
3. It tells you the design in a few sentences and asks whether to go ahead. You answer in the chat, in your own words.
4. It writes the **plan** to `.koloni/plans/`, under the same file name: the steps, the files, who does each step.
   It does not ask about the plan again, and marks each step as it is done.
5. At the end it says one line for each **Done when**: done and how that was shown, not done and why, or for you to
   look at.

Only a question and a job with one obvious result - a rename, a typo, a line changed as you said - go without a
document. Any other job is agreed on first, one that is quickly done too: wherever the Orchestrator would choose
something you will see or live with. Say "don't ask me" and it decides itself, writes down what it
decided, and goes on. Change your mind and it updates the design and asks again.

**It is the Orchestrator's to keep, not KOLONİ's.** There is no card and no stage, and your message is not a turn of
its own: the answer can ask, write the design and do the work. KOLONİ does not check that a design was written, that
you said yes, or that a **Done when** is true: a model may skip a step - say so, and it goes back. Where nothing may
change before your click, use Plan first.

The two documents are files of your project: they show in **Workspace** and **Changes**, and in git as any new file
(commit them or not). A sub-agent on a branch is given the plan's full path and may read it in the project, with its
file tools or a command. It is told to work in its own copy: a file tool's write to the project's plan is refused, and
a command that would change it there goes to Full auto's judge - at Full access, or in a CLI on its own check, KOLONİ
does not stop it. The choice holds whatever runs the Orchestrator - an API model, a CLI as a session or run Native - and
can be changed in the middle of a chat: the next step goes by it.

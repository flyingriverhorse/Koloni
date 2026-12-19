# Plan first

With **Plan first** on (the switch in the permission level's menu under the message box, or `/plan`), each
new message first gets a plan to approve, before anything changes. While it is on, the level's button says so:
"Full auto · plan". A new chat can start with it on: Settings › How agents work ›
[A new chat starts with](../settings.md#a-new-chat-starts-with) › **Plan first**. A chat with no folder keeps the
switch, but plans only once it is moved into a folder.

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
  at Full auto as it would there (Full auto's judge and the push question, both). The plan's words
  are the model's, even once you approve them, and so is an edit you make to the plan before
  approving it: a push, a pull request, a role the plan names or a line it says to keep as a
  preference rests on nothing the plan says - say it in the chat instead. A push nobody typed for
  waits on its card for your click - in an answer an agent's report woke too, which waits on it.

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
next plan is that one. `/evolve` and a recipe's Candidates step are not planned this way. See
[Candidates: with Plan first on](candidates.md#with-plan-first-on-the-candidates-write-plans).

## When there is no plan

Plan first applies to your own messages in a chat with a folder. A plain chat (no folder) never plans
first.

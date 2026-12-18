# Discussions

A discussion is several agents talking one question through in rounds, while nobody changes anything.

## Who starts one

An agent starts a discussion when it has the `discuss` tool. You cannot start one yourself, but you
can join it.

An agent invites 1 to 5 agents or roles, for 1 to 20 rounds (3 unless it says otherwise). In a chat
with teams they may come from any of its teams: the `discuss` tile decides who may open one, not
whether the agent leads a team (since 0.2.1). The agent
that opened it speaks last in each round. An agent of the turn joins only once it has finished its work
or is waiting: it cannot speak while it works.

Several discussions may go on at once - two agents at work side by side may each open one. An agent in
two of them speaks in one at a time.

A speech is at most 1500 characters, and each speaker is told so when its turn comes. A longer one is
cut there and ends with "[the rest was cut]"; the rest is not kept.

## When it ends

A discussion ends when nobody has anything to add, at its round limit, when it reaches its token
budget, or when you end it. It also ends at the message's token limit and KOLONİ's monthly budget. One that broke
off with an error shows **Failed**; one its Orchestrator stopped waiting for shows **Stopped**.

On the canvas, while it runs, the agent that opened it says "Waiting for the discussion" and a member
opened for it "Waiting for its turn to speak".

Each step of a speech sends the speaker's whole work so far again, so the token count grows faster
than the talk does. The budget is set under Settings › Limits and money › More limits › **A discussion's tokens, at
most**. Its speakers count toward the job's budget (**Stop the work on a message over this many tokens**) too: above
that, the job stops first. Empty means
no limit. It applies to discussions opened after you save it, in every project and in chats with no
folder (0.1.11: before, a chat with no folder had no token limit for its discussions).

## The Discussion window

The **Discussion** window shows its state ("Round 2 of 3", or why it ended), and each round with what
each agent said, or that it has nothing to add.

- **Say something to everyone**, then **Say**, adds your words.
- **End discussion** ends it.

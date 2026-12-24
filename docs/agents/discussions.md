# Discussions

In a discussion several agents talk one question through in rounds, and nobody changes anything.

## Who starts one

You cannot start one yourself. Ask the Orchestrator: "have the Architect and the Database engineer discuss it". Any agent
whose role has the **Discussions** tile can open one.

- It invites 1 to 5 agents or roles, for 1 to 20 rounds (3 unless it says otherwise), and speaks last in each round.
- An agent that is at work joins once it has finished or is waiting.
- A speech has at most 1,500 characters. A longer one is cut, and the rest is not kept.

## The Discussion window

It shows the round ("Round 2 of 3") and what each agent said.

- **Say something to everyone**, then **Say**, adds your words.
- **End discussion** ends it.

## When it ends

It ends when nobody has anything to add, at its last round, at a token limit, or when you end it. **Failed** means it
broke off with an error; **Stopped** means its Orchestrator stopped waiting for it.

!!! warning "Set a token limit"
    Each step sends the speaker's whole work so far again, so the tokens grow faster than the talk. The limit is Settings › Limits and
    money › More limits › **A discussion's tokens, at most**. Empty means no limit. It holds for discussions opened after
    you save it. The limit for the whole message counts the speakers too.

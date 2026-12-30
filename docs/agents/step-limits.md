# What stops an agent

KOLONİ sets no limit on how many steps an agent takes. What holds an agent is what can be measured: the tokens and the
money you set, a clock for work that goes on after the answer, and **Stop**. An agent that repeats itself is not stopped
for it. KOLONİ counts the repeats and tells the agent, whoever opened it, and you.

A step is one request to the agent's model, with the tools it calls. A CLI run **Native** takes steps KOLONİ does not
see: what it spent counts only when it ends.

## What holds an agent

| Where you set it | What it does |
|---|---|
| Settings › Limits and money › **Tokens one message's work may take** | Stops every agent of the work on one message: the answer, its agents, and the answers their reports wake. The work is kept |
| Settings › Limits and money › **Monthly budget** | Past it a new message asks you first ([Usage](../money/usage.md#the-monthly-budget)) |
| Settings › Limits and money › **Stuck after** | An agent that works on after the answer: told once, then stopped (30 minutes at first) |
| Settings › Limits and money › **A background agent runs at most** | The same agents: 8 hours at first ([Leaving work running](../automation/overnight.md#what-stops-it)) |
| Agents › a role › **Safety stop** › **At most this many tokens** | One agent of that role. It is told to finish at 90 %, and stopped past the limit |

!!! warning "Without a token limit, only you stop a long answer"
    An answer of the Orchestrator's has no clock, and no card asks whether it should go on. The monthly budget is looked at
    before a new message and before an answer that a report wakes, not in the middle of one.

An advisor paid per token is asked at most three times an answer, unless you change **Advisor asks in one answer**.

### The Orchestrator: no step count

An answer of the Orchestrator's ends when its work is done, when a token limit you set is reached (for the message, or
for the role), or when you press **Stop**. The two clocks above do not hold it, nor an agent it waits for.

### When an agent goes round in circles

<!-- (where older Changelog entries point: the stops, card and last step they name went in 0.2.1) -->
<a id="what-its-orchestrator-is-told"></a><a id="its-last-step"></a><a id="a-role-stopped-twice-in-a-turn"></a><a id="when-the-orchestrator-goes-round-in-circles"></a>

KOLONİ counts:

- the same call failing in the same way;
- calls in a row that each repeat an earlier call with the same result;
- the same message written again.

A count starts again when something moves: a file changes, an agent it opened finishes its work, or a new message goes to another agent.

| Who is told | When | What |
|---|---|---|
| You | From the third repeat | A chip on the agent's box: "3× same result", "3× same error" or "3× same message". Click it to see what was counted |
| The agent | From the third repeat of a call, and once more later | "KOLONİ counted of your work: read_file failed 5 times … Try another way, or write what you did and end." |
| Who opened it | At the fifth same failure or message, or the tenth call in a row with nothing new | The same count. It decides: let it go on, write to it, or stop it |

**Nothing is stopped for it.** To end it, press **Stop** on the agent's box, or on the answer.

??? note "What is not seen"
    - A model that goes round with small differences, such as another file each time, brings something new at every call.
      Nothing is counted.
    - A message of yours or a report that starts another answer starts the Orchestrator's counts again.
    - A CLI run **Native** is counted only by its calls that KOLONİ has on record. It is told only with the answer of a KOLONİ
      tool.
    - An opener that waits for the agent's report reads the note only with that report.

#### What the Orchestrator sees at any time { #what-the-orchestrator-sees-before-that }

With `agents_at_work` the Orchestrator sees which agent repeats what, and for how long nothing of an agent's work has
moved: "; nothing moved for 6 min". It can then write to the agent, or stop it.

### When an agent moves nothing

Each sub-agent has a clock.

- **While the answer that opened it runs**: after 10 minutes with nothing moved, the agent and its opener are told once.
  Nothing is stopped.
- **After that answer is over**: the minutes in Settings hold. It is told once. If nothing moves for as long again, KOLONİ
  stops it: "stopped: nothing of its work moved for 30 minutes".

A changed file, a command that now passes, a new agent or a call that brings something new counts as a move. The clock
does not run out while a command runs, the model writes, the agent waits for an answer or an agent it opened works.
A secret card alone does not stop it.

!!! warning "A CLI run Native has no such clock"
    KOLONİ does not see a long think of its own. Its tokens, the hours in Settings and **Stop** hold it.

A CLI run as **One session per agent** shows no thinking either: with no word and no call for the minutes, it counts as
one that moves nothing.

### When the Orchestrator's model is slow to answer

After 5 minutes without a word or a call, the chat says once: "No answer from Codex · gpt-6-astra for 5 minutes - Stop
ends the answer." Nothing is stopped, and the answer goes on when the model speaks again. To change the model, press
**Stop**, pick another in the chat's model picker, and send your message again. A sub-agent has no such line:
when its provider fails before its first word, it moves to the next model of its tier, unless you named its model or
provider in the chat.

## A sub-agent that stops unfinished

If it changed something on its branch, that work is kept on a card in the chat: "*Coder* did not finish its work: this is
what it had changed". Its opener is told why it stopped and goes on. After the answer, ask the Orchestrator to go on with
it.

??? note "Chats from an older version"
    A chat from before 0.2.0 may show step-limit cards, and one from before 0.2.1 a loop card ("Go on" / "Stop here").
    They cannot be answered: send a message to go on.

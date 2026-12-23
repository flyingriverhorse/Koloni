# Leaving a long job running

Two To-do tasks, done while you do something else, each by an agent on a git branch of its own. Nothing
reaches the project until it is taken in, and what the Orchestrator took in is one commit: say "take that
back" and its git tool reverts it.

## Before you go

1. Open a chat with the project's folder. It is at **Full auto**, the default level: the agents run what
   Full auto's judge finds fine - a CLI run **Native** what [its own check](../models/setup-cli.md#how-it-runs) lets
   through -, and what is refused the answer says - no command stops an agent on a card. If the Orchestrator may ask you something, Settings › When you're asked ›
   **When you're away** says whether its question waits for you or it decides what can be undone after
   its minutes.
2. Write what to do, and say you are going:

    > Do the two search tasks on To-do and take each in when its tests pass. I'm going out.

3. The Orchestrator opens an agent for each task in the background, marks the tasks **doing** and
   ends its answer, saying who is at work. Leave KOLONİ running: closing it stops the agents.

Each agent's report wakes a new answer of the Orchestrator's in the chat - "after Coder's report"
over it, no message of yours. It takes the work in when it judges it ready, unless you said you want to look first (`take_in`), runs
the project's tests once the work is together and marks the task done; what it decided by itself is noted under **Decided
for you**. What stops the work: the token limit for one message, your provider's
limit, and each agent's minutes and hours under Settings › Limits and money. Your monthly budget stops nothing in
the middle: past it, a report wakes no next answer.

## When you are back

1. Read the chat's last answer: what was done, what waits.
2. **Work › Ready for you** lists every card that waits - a question, a file change -
   and **Decided for you** what was decided while you were gone: **OK** or **Change**.
3. Answer a card and its agent goes on. Work that waits on its card, **Merge koloni/… into main?**:
   **Merge** or **Discard**.

See [Leaving work running](../automation/overnight.md).

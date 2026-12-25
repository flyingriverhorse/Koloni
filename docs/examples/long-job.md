# Leaving a long job running

Two To-do tasks, done while you are away, each by an agent on a git branch of its own.

## Before you go

1. Open a chat in the project's folder. It is at **Full auto**, so no command waits for you on a card.
2. Look at Settings › When you're asked › **When you're away**. It says whether a question of the Orchestrator's waits for
   you, or it decides what can be undone after some minutes.
3. Write what to do, and say you are going:

    > Do the two search tasks on To-do and take each in when its tests pass. I'm going out.

4. The Orchestrator opens an agent for each task and ends its answer, saying who is at work. **Leave KOLONİ running:**
   closing it stops the agents.

Each agent's report wakes a new answer in the chat, under "Coder reported". The Orchestrator takes the work in when it
judges it ready, as one commit, runs the project's tests and marks the task done. What it decided by itself is under
**Decided for you**.

**What can stop the work:** the token limit for one message, your provider's limit, and each agent's minutes and hours
(Settings › Limits and money). Your monthly budget stops nothing in the middle; once it is used up, a report wakes no next
answer.

## When you are back

1. Read the chat's last answer: what was done, what was refused, what waits.
2. Open **Work** › **Ready for you**. Answer what waits, and look at **Decided for you**: **OK** or **Change**.
3. Work on a card, **Merge koloni/… into main?**: **Merge** or **Discard**. Something taken in that you do not want? Say
   "take that back".

See [Leaving work running](../automation/overnight.md).

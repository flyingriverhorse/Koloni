# Candidates from the chat

Ask the Orchestrator to try your message several ways and keep the best: write `/candidates` or `/evolve`
before the task, or open **More** under the message box and press **Candidates** or **Evolve** (each puts
the command in the box for you).

```text
/candidates fix the login form
/candidates 3 fix the login form
/evolve make the search faster
```

There is no dialog: the message is sent as you typed it, and it reads so in the chat.

## What happens

1. **The Orchestrator decides.** It picks the role the task needs, how many try it and their models. It
   may look around first. How many is 2 up to **Candidates at most** in Settings › Limits and money ›
   **More limits** (3 unless you change it). A number right after the command is how many
   (`/candidates 3 fix it` asks for 3, so `/candidates 3 buttons overlap` does too): it is kept as it
   is, whatever the Orchestrator would have chosen.
2. **Each candidate works in a copy of its own.** KOLONİ opens the others beside the Orchestrator's own,
   each with the whole task. The line over the message box says what runs - "Candidates · 3 × Coder" - and
   the Canvas draws them in one frame, with its **Stop**. A candidate has no Stop of its own: the frame's
   Stop stops them all.
3. **Each one that finishes is measured** with the project's measure command ([The Project
   page](project-page.md#tests-and-git) › **Measure command**), in its own copy.
4. **The pick.** A card lists the scores and asks which candidate's work goes on. At Full auto the best
   score goes on by itself; with no score at all, the card asks at every level.
5. **Teams' work is ready.** **Take in** puts the picked work into the project. Or let the turn end and
   decide later: the work waits for **Take in** or **Discard**. **Ask for changes** (with your words)
   sends the step back: the candidates are opened again with what you wrote - each answer so is another
   round of agent runs. KOLONİ's own end check does the same where it fails and a fix round is left: the
   candidates run again with no word of yours, as a recipe's step of candidates does.

## Evolve

`/evolve` does the same round after round: each new round starts from the best work so far, and it stops
once one scores 80 or after **Evolve rounds** rounds in all (Settings › Limits and money › **More limits**,
4 unless you change it). A later round's work replaces the kept one only where it scores higher.

With no measure command there is no score to compare: Evolve runs one round only, and the pick card says
why. Set a measure command first if you want the rounds.

## It never starts by itself

Only your `/candidates`, `/evolve` or More's **Candidates** and **Evolve** start it. Text that merely says
"candidates", an agent's message, a To-do task or a job while you are away never does. The Orchestrator
opens them once in that turn; a helper of the same role it opens before or after them is an ordinary
helper, not a candidate.

## Where it is refused, and why

The message is not sent, and the box says why:

| Refused | Why |
|---|---|
| in a chat with no project folder | each candidate works in a copy of the folder |
| a number other than 2 to 5, or above **Candidates at most** | "You asked for 4: Settings › Limits and money allows 3 - change it there" |
| where the chat's Orchestrator opens no agents | its role has no `spawn_agent` |
| in a chat whose teams are run by their leads (two teams or more, their leads on) | where the role is in a team run by its lead, the lead opens the candidates - that comes next; until then send it as a plain message, or turn the leads off |
| `/candidates` with no task after it (and no file added) | "Write the task after /candidates" |

If you lower **Candidates at most** while the message waits in the queue, the lower number holds when it
runs, and the Orchestrator is told so. Candidates start a turn of their own: sent while a turn is at work,
the message waits for it - though the button still reads **Send now**, it goes after this turn.

## And the rest of the chat

- **Not planned first**, even with [Plan first](plan-first.md) on.
- The chat's own teams sit out that one turn (none of them is run by a lead: that is refused) and work
  again at your next message. Candidates are of a role this chat's teams hold (in a chat with no teams:
  any role that is on) - the Planner and KOLONİ's other built-in roles too: only where a team of the
  chat holds them. A role your message names that no team holds is not one of them - it is opened as an
  ordinary helper, as in any turn. A role that is off is never one: turn it on on the Agents page.
- If the chat's teams come to be run by their leads while the message waits, it runs as a plain one, and
  the chat says so.
- The turn follows the chat's **After a change** switch, as a turn without a team does.
- A CLI Orchestrator (Claude Code, Codex, Copilot, agy) gets the same: it opens them with its
  `spawn_agent` call. (Qoder is not run since 0.1.8.)

## Compare is gone

**Compare…** (one message to two models side by side) is no longer under More, and `/compare` is gone.
Comparisons you made before still show in their chats, and an open one can still be decided there. To try
a task several ways, use Candidates. For a second model's answer to a question, choose the other model in
the chat's model picker and ask again.

See [Recipes and candidates](../agents/recipes.md) for Candidates and Evolve attached to a step of a recipe.

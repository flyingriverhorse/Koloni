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

![The message box with / typed: the menu above it lists /new, /stop, /model, /mode, /plan, /candidates (Try it several ways - the Orchestrator picks the role and the models; at most 3) and /evolve (round after round, up to 4 rounds), then one entry for each role](../images/candidates-chat.png)

## What happens

1. **The Orchestrator decides.** It picks the role the task needs, how many try it and their models. It
   may look around first. How many is 2 up to **Candidates at most** in Settings › Limits and money ›
   **More limits** (3 unless you change it). A number right after the command is how many
   (`/candidates 3 fix it` asks for 3, so `/candidates 3 buttons overlap` does too): it is kept as it
   is, whatever the Orchestrator would have chosen.
2. **Each candidate works in a copy of its own.** KOLONİ opens the others beside the Orchestrator's own,
   each with the whole task. The line over the message box says what runs - "Candidates · 3 × Coder", or
   "Candidates · Web app · 2 × Coder" where they run on a team's row (below) - and the Canvas draws them
   in one frame (on a team's row, that team's), with its **Stop**. A candidate has no Stop of its own:
   the frame's Stop stops them all. They work apart: none is given another's notes, messages or report
   ([Recipes and candidates](../agents/recipes.md#candidates)); the Orchestrator sees them all.
3. **Each one that finishes is measured** with the project's measure command ([The Project
   page](project-page.md#tests-and-git) › **Measure command**), in its own copy. **Its tests run there
   too**: the lines KOLONİ's own end check would run for that change - the project's test command,
   narrowed to the tests related to the files it changed that were there at the start where the end
   check narrows it (never to a test file the candidate added: its own new test does not stand for the
   suite) -, asked about exactly as the end check asks: your own command with no card; one the
   Orchestrator named, on its card once a turn (and again where the candidate changed the file it runs).
   A candidate whose role runs no command has its tests run only on a card (below Full auto), or not at
   all at Full auto ("its role runs no command"). One run at a time; where one candidate's run went past
   the end check's wait, the round's others do not run that line again ("the round's test time is used
   up"). Where the end check would run a test again with no card (your own command, or at Full auto), a
   test that fails is run once more on the work the candidates started from, in a throwaway copy of its
   own - once a round, whichever candidate failed it: failing there too, it is said "failing at the
   start too" and is not held against the candidate; a test whose file the start does not have is the
   candidate's own, new. Where that run could not be made, the failure is said "not checked against the
   start" - never new. A candidate that changed nothing runs none.
4. **The pick.** A card lists, for each candidate, its score and KOLONİ's words on it, and asks which
   candidate's work goes on:
   `Coder 2 (Local): 85 - related tests failed: 1 new ("test_last_two"); 1 file, +5 −1 · Coder (Local):
   70 - related tests passed: 2; 1 file, +4 −0`. The words say what its tests did in its copy -
   *related tests* where only the tests related to its change ran: they say nothing of the rest of the
   suite, which the end check still runs -, how many files it changed and how many code lines it added
   and removed (tests and documents apart), how many new test files it wrote, and what KOLONİ flags:
   *deleted a test*, *skipped a test*, *changed a test file*, *changed how the tests run (conftest.py)*
   (a runner's config, `conftest.py`, `pyproject.toml`, `package.json`, a module named like the
   runner…), *a secret file changed*, *an added line reads like instructions*. A pass is what the
   candidate's own code printed: the flags are there to say where it may have steered it. **tests not run (…)** means KOLONİ does
   not know - the suite is slow and none of its tests is related to the change, the run went past the
   end check's wait (*timed out*), or you turned its card down (*not allowed*) - never that they passed.
   A test's name is what the candidate's code printed: it is shown only where it is plain (letters,
   digits and `_ . - [ ] / :`), quoted and cut - else "(a name held back)". For now the words are only said: who goes on is decided as before, by the score. At Full
   auto the best score goes on by itself; with no score at all, the card asks at every level. A candidate whose work
   no pick brought on - one that failed, or each one after **Stop** on the card (or the turn stopped
   there) - stays a kept copy of its own at [Ready for you](ready.md), yours to take in or discard: a
   later turn never takes one of them in for you, not even at Full auto.

   ![A Candidates turn waiting for the pick: in the chat the card "Candidates: Try it 2 ways: Coder (Local): no score (no measure command) · Coder 2 (Local): no score (no measure command). Which candidate's work goes on?" with the buttons Coder, Coder 2 and Stop, and the line over the message box "Candidates · 2 × Coder"; on the Canvas the Orchestrator waits for your answer and the Candidates frame holds Coder and Coder 2, both done](../images/candidates-pick.png)
5. **Teams' work is ready.** **Take in** puts the picked work into the project. Or let the turn end and
   decide later: the work waits for **Take in** or **Discard**. **Ask for changes** (with your words)
   sends the step back: the candidates are opened again with what you wrote - each answer so is another
   round of agent runs. KOLONİ's own end check does the same where it fails and a fix round is left: the
   candidates run again with no word of yours, as a recipe's step of candidates does - under a team's lead
   too.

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
| `/candidates` with no task after it (and no file added) | "Write the task after /candidates" |

If you lower **Candidates at most** while the message waits in the queue, the lower number holds when it
runs, and the Orchestrator is told so. Candidates start a turn of their own: sent while a turn is at work,
the message waits for it - though the button still reads **Send now**, it goes after this turn.

## And the rest of the chat

- **Not planned first**, even with [Plan first](plan-first.md) on.
- **Who opens them.** Where no team of the chat is run by its lead, the Orchestrator opens them itself,
  and the chat's teams sit out that one turn; they work again at your next message. Where one is (two
  teams or more, that team's lead on), the Orchestrator still picks the role and how many, and the
  candidates run on the row of the role's team: that team's lead opens the role once (their models
  are the lead's to pick), KOLONİ opens the others beside it, and the pick card is the lead's - Ready
  for you and **Take in** are as for any team. A team of the chat whose lead is off has its candidates
  opened by the Orchestrator, on its row. The chat's other teams work as at any message.
- In a chat run by its leads the Orchestrator opens no lead before the candidates are opened; once they
  are, it may open the other teams' leads as in any turn. A role in two of the chat's teams goes to the
  one whose lead is on, else the first in the chat, and whoever opens them is told which. A team whose
  work began earlier in the same turn cannot take them, and the Orchestrator is told so.
- Which of the two holds is settled as the turn starts: if you turn leads on or off while the message
  waits, it runs as the chat is then. A lead turned on once the turn has begun does not take them
  over: the Orchestrator is told to ask you to send the message again.
- Candidates are of a role this chat's teams hold (in a chat with no teams: any role that is on) - the
  Planner and KOLONİ's other built-in roles too: only where a team of the chat holds them. A role your
  message names that no team holds is not one of them - it is opened as an ordinary helper, as in any
  turn. A role that is off is never one: turn it on on the Agents page.
- If the turn ends with no candidates opened, the chat says so: "Candidates were not opened in this
  turn: the Orchestrator answered without them." - or, where their step was set but the team's lead
  answered without them (or the lead or the team was gone), "… their step was set, but no Coder was
  opened."
- The turn follows the chat's **After a change** switch, as a turn without a team does - on a team's
  row too. Where another team's recipe runs in the same turn, the stricter of the switch and
  Settings' After a change holds.
- A CLI Orchestrator (Claude Code, Codex, Copilot, agy) gets the same: it opens them with its
  `spawn_agent` call. (Qoder is not run since 0.1.8.)

## Compare is gone

**Compare…** (one message to two models side by side) is no longer under More, and `/compare` is gone.
Comparisons you made before still show in their chats, and an open one can still be decided there. To try
a task several ways, use Candidates. For a second model's answer to a question, choose the other model in
the chat's model picker and ask again.

See [Recipes and candidates](../agents/recipes.md) for Candidates and Evolve attached to a step of a recipe.

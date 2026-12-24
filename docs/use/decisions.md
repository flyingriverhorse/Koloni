# Decisions

Some things are decided for you while you are away from the screen or work at **Full auto**. **Decided for you** lists them for
the project: who decided what, why, and what you can still do about it.

KOLONİ builds the list from its own records when you open it. It asks no model. An agent cannot change a row or take one out.
Nothing is written into your project.

## Look through them

1. Open **Work › Ready for you** and go to **Decided for you**. In a chat, "3 decided for you" beside the **Chat · Talk · Notes** tabs
   opens it too, at what you have not seen.
2. Choose what to list: **Today** (since midnight), **Week** (since Monday) or **Not seen** (everything without your OK, however
   old).
3. Read the row: when, who, which chat, what was decided, and the reason in quotes. A row without your OK says **new**.
4. Press **OK** if it is fine, or **Change** if it is not.

![Work, Ready for you: Decided for you 1, 1 not seen, with Today, Week and Not seen; one row - Orchestrator, the chat Keep the cart between visits, Decided: "Use SQLite for the cart", the reason "One user and no server to run: a file is enough.", The chat, OK and Change, marked new](../images/ready-decided.png)

**The question**, **The command**, **The agent** and **The chat** open the chat it happened in. **The task** opens the task on
[To-do](../automation/todo.md).

**Usage**, with **This project**, counts them for the period you chose. A chat with no folder has no list: its decisions
stay in its own **Decided for you** box ([Answering for you](../automation/answering-for-you.md#decided-for-you)).

## Who decided

| Who | What it decided |
|---|---|
| **Orchestrator** | A decision it noted itself ("Decided: …"). Work it took in. A To-do task it added, changed or marked done |
| **KOLONİ's judge** | A step outside the ordinary that it let through at Full auto, or a time when it could not look |
| **Sub-agent** | A file step of a sub-agent that ran where the judge could not look: the agent's own reading decided it |
| **Your words** | A push or a pull request that went because your own words asked for it |

### Pushes and pull requests { #pushes-and-pull-requests }

A push is a row such as: "Pushed feature/x to origin - on KOLONİ's judge's reading - it quoted: 'Push it.'" It has no **OK** and
cannot be undone here. The row also says where:

- it was forced, and which commits of the remote it dropped;
- the branch was rewritten in the answer, or the push sent other branches' work as well;
- the remote held that commit already: "Nothing to push: origin already had feature/x";
- the judge could not look, so the push went on the Orchestrator's own reading of your words;
- the command failed.

See [one key for a push](permissions.md#two-keys-for-a-push).

### What the judge let through { #what-the-judge-let-through }

At Full auto the judge lets some steps through without asking you: a file read or written outside the project, a secret file, a
web request that sent data, an MCP tool, a site marked **Ask first**, a new skill. Each one that was done is a row, with the path
or site and the judge's reason ([Permission levels](permissions.md#a-file-step-outside-the-ordinary)). Such a row has no **OK** and
cannot be undone here ("can't be undone: it was read"). Only a file written outside the project can be taken back, with **Revert** on its
change, unless the file changed since.

- **A plain command it found fine** is only counted: "The judge let 12 commands run."
- **A command it refused** is not here. It shows in the chat, and you can ask for it again in your own words
  ([A refused command](permissions.md#not-done-this-turn)).
- **Where it could not look**, one row says when and why, and how many commands ran on the agent's own reading. **The 3 commands**
  unfolds them, and one **OK** covers them all. It could not look where no judge model is set, its answer did not come in time or
  could not be read, or its providers had no room.
- **In a Full access chat** no judge looks. Such file steps say "not judged: Full access".

## OK and Change { #ok-and-change }

| Button | On | What happens |
|---|---|---|
| **OK** | a row you have not seen | It stays in the list, as seen. Nothing else changes |
| **Change** | a decision the Orchestrator noted | You write what you decide instead, and **Send** |
| **Change → …** | a proposed To-do task it took or turned down | The task is added or taken off, until it has started |
| **Change and redo → …** | an answer an earlier version gave for you | Your answer replaces it, and a new answer starts |

**A To-do task the Orchestrator added, changed or marked done** has no button here. Use the task's own **Edit**, **Delete** or
**Reopen** on [To-do](../automation/todo.md#follow-up-tasks).

**When you Change a noted decision**, your words go into the answer it was noted in, if that is still at work. If it is over, a new
answer starts in its chat and tells the Orchestrator what you changed. Work that follows waits on its card as ever: KOLONİ takes
nothing in by itself. A new answer is not started over the month's budget. Only a click on KOLONİ's own page can change a decision.

**When nothing can be changed**, the row says why: "can't be undone: it ran", "its work was taken in", "its work was discarded",
"its agent went on with its work later" (the work is on a later card, and may be in the project already), "its work waits for your Take
in in its chat", "the next step ran".

??? note "Change and redo, on an earlier version's answer"

    - It is offered once the agent that asked has finished. The button says it "starts a new answer".
    - The new answer starts on KOLONİ's own message, which quotes the question and both answers, masked as the list shows them.
    - The work of the agent that asked stays on its own card. The new answer does not go on in it.
    - It can be done once for a decision, not while an answer in its chat is at work, and not over the month's budget. An archived chat comes
      back.
    - In the chat of a ☾ Away job from before 0.2.0 it is refused, and the row says so.
    - Only answers shown as they are written are offered: one with masked words in it is not.

If a task moved on after you opened the list, your change is refused ("it changed since you looked") and the list is read again.

## The list { #the-list }

- It shows five rows, newest first, then **Show all**. It holds the newest 500 decisions of the period.
- **Copy as Markdown** copies the period's whole list, for example into a pull request. An agent's words go in as code, so a link
  or `@mention` in them stays plain text.
- **Secrets** KOLONİ knows, and keys known by their shape, show as `***`, on the screen and in the copy. Characters nobody sees are
  taken out. The **Decided for you** box of a chat with no folder masks only the secrets KOLONİ knows.
- **An agent's or a model's words** are shown as quotes, cut at 300 characters. A reason that reads like orders to an agent is
  marked.
- **A row leaves the list** when its record changes: an answer you changed is yours, and a task you turned down is gone.
- **Your own answers** on cards are not listed.

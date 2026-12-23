# Decisions

Some things are decided for you - in work you left running, or at **Full auto**: the Orchestrator notes a
decision it took or takes an agent's work in, a push goes on your words, or KOLONİ's judge lets a step outside the ordinary through.
**Decided for you** on the [Ready for you](ready.md) page shows them in one list for the project: who
decided what, and why - and what you can still do about each.

KOLONİ builds the list from its own records, at the moment you open it. No model is asked, and no
agent can change a row or take one out; the Orchestrator's `note_decision` only adds one of its own. The list stays in KOLONİ: nothing is written into
your project.

## Where you see them

- **Ready for you**, a tab of the **Work** page: what waits for your word and, under it, **Decided for
  you** - [To-do](../automation/todo.md) is its other tab. The page's first line counts what waits: "4
  things wait for your word."
- **In the chat**, beside its **Chat · Talk · Notes** tabs, where something was decided for you:
  "3 decided for you" (in a narrow chat, the number
  alone). Hover it for the whole sentence - "3 things were decided for you in this project and 2 wait
  for you here." Click it to open the page with **Decided for you** in view, at **Not seen** when
  some wait for your OK. The cards that wait for you stay in the chat, and you answer them there as
  before. The **Ready for you** panel's **This chat** says the same in a line, with **Open in Ready
  for you**.
- **Usage**, with **This project**, one line on the period you chose: "12 decisions were made for you this
  month, 2 of them you haven't seen.", with **Open in Ready for you**.

A chat with no folder has no project, and so no list: its decisions stay in its own **Decided for you** box, with **OK** (see
[Answering for you](../automation/answering-for-you.md#decided-for-you)).

## Who decided

Each row says who decided, in words and in a colour of its own:

| Who | What it decided |
|---|---|
| **Orchestrator** | An earlier version's row says it answered a recipe's step (before 0.2.1), an agent's question or one of KOLONİ's cards for you, or opened a sub-agent or did not (since 0.2.1 it answers nothing for you: what it decides when you do not answer its question is its own notes - [Answering for you](../automation/answering-for-you.md#when-you-are-not-at-the-screen)), or it added a task the Scout proposed to To-do, or turned it down; since 0.2.0 it added a task to To-do, changed one or marked one done ("Added to To-do", "Changed title, priority", "Marked done" with its evidence as the reason - "(by Hive keeper)" where a sub-agent did it), with **The task** and no **OK** or Change: the task's own **Delete**, **Edit**, status and **Reopen** on [To-do](../automation/todo.md#follow-up-tasks) are the way back; or it noted a decision it took itself, "Decided: …" (`note_decision`, [Talking while agents work](talk-while-agents-work.md#what-the-orchestrator-has-while-its-agents-work)). |
| **KOLONİ's judge** | A command it refused at Full auto is no row here since 0.2.1: its own row in the chat says "KOLONİ's judge refused: …", the answer says what was not done, and you ask for it again in your own words ([A refused command](permissions.md#not-done-this-turn); from 0.1.13 to 0.2.0 such refusals were one row of the answer, "Not done: N", with **Allow and go on**). Where the judge could not look - no judge model, no answer in time or none it can read, every judge's provider out of room - the commands it would have looked at run on their agent's own reading: such an answer shows one row, "KOLONİ's judge could not look 14:02-14:09 (Codex: no room): 3 commands ran on the agent's own reading.", with **The 3 commands** to unfold and one **OK** for them all ([Full auto's judge](permissions.md#full-autos-judge)). Since 0.1.12, at Full auto, it let an agent read a file, or list or search a folder, outside the project with no card - in your own programs' data a file read or a folder listed ([A read outside the project](permissions.md#a-read-outside-the-project)): "Let Orchestrator read a file outside the project without asking", the path, and its reason. Since 0.2.1 so is any other file step it let through ("Let Coder write a file outside the project without asking", "Let Orchestrator read a secret file without asking"), a web request that sent data, an MCP tool's call, a site marked Ask first or a step on a site's page, and a skill an agent added, each it let through ("Let Orchestrator send a web request without asking", "Let Orchestrator call an MCP tool without asking", "Let Orchestrator act on a site's page without asking", "Let Orchestrator add a skill without asking"), with the host, "server · tool", the site or the skill's name, and its reason; nothing takes such a step back here ([how](permissions.md#a-web-send-an-mcp-call-a-sites-page-a-skill)). |
| **Sub-agent** | Since 0.2.1, a file step of a sub-agent's - a read or a change outside the project, a secret or steering file - that ran where Full auto's judge could not look (no judge model, a failed or late answer): its own reading decided it. The row names the agent ("Let Coder write a file outside the project without asking") and says why the judge could not look; the Orchestrator's own such step is an **Orchestrator** row. In a [Full access](permissions.md#full-access) chat, where no judge looks, such steps are the same rows, "not judged: Full access" ([A file step outside the ordinary](permissions.md#a-file-step-outside-the-ordinary)). |
| **Your words** | A push that went with no card on [one key](permissions.md#two-keys-for-a-push) - asked of whichever model is your judge - is a row: "Pushed feature/x to origin - on KOLONİ's judge's reading - it quoted: 'Push it.' (judge: …)" ("(force)" or "(standing)" where it was; a force push that dropped commits origin's branch held says which: "Pushed main to origin (force): it dropped 1 commit origin's main held: "README: a line from someone else" - on …", the newest three subjects and how many more, how many of them the branch never held here as the answer began - "…, 3 of them never on this branch here" -, and "at least" in a shallow clone; "(rewritten in this answer)" where the branch the answer began on was rewritten in it, and "(it sent 2 commits that were on other branches: release/2.0)" where it sent other branches' work as the answer began - the facts the judge was shown), with no **OK** and nothing to undo; one git answered "Everything up-to-date" to, as the remote held that very commit already, reads "Nothing to push: origin already had feature/x"; one that went where the judge could not look says so instead ("… - KOLONİ's judge could not look at this push (…): it went on the Orchestrator's own reading of your words"); one whose command then failed is a row as well, saying so. A pull request that went on the same key - the git tool's or `take_in`'s - is a row on its `gh pr create` line: "Opened a pull request of feature/x into main - on KOLONİ's judge's reading - it quoted: '…'", or "… - KOLONİ's judge could not look at this pull request (…): it went on the Orchestrator's own reading of your words". A pull request the Orchestrator sent with `take_in` says its title and the start of its text as sent. |

When the judge finds a command fine, it just runs. Those are not listed one by one: the list counts
them in one line, "The judge let 12 commands run". A read outside the project it let through is
listed, each one that was done (one that then failed - a file that is no text, say - is not): it has
no **OK** (nothing waits for you) and nothing to undo ("can't be undone: it was read"). A file it let an agent write
there is listed too: "Revert on its change can take it back, unless the file changed since" while that
change stands - Revert says why where it can't -, "can't be undone: it was reverted" after. **The agent** opens its chat.

## The list

Choose the period: **Today** (since midnight here; chosen first) or **Week** (since Monday). **Not seen** lists
what waits for your OK in the whole project, however old. The chat's "5 decided for you" says the same
count: **Not seen**'s, of every chat of the project. A chat with no
folder has no decision log, and nothing beside its tabs: its own are in the **Ready for you** panel's
**This chat**, under **Decided for you**.

Each row says when, who, the chat it is in (or To-do), what was decided, the question, command or task
it was about, and the reason in quotes. The newest come first. Five rows show, then **Show all**. A
decision you have not said OK to yet says **new**; the heading counts them: "Decided for you 5, 2
not seen". Each row links to where the decision is: **The question**, **The command** and **The
agent** open its chat, and **The task** opens To-do, on the same page, at that task.

![Work, Ready for you: Decided for you 1, 1 not seen, with Today, Week and Not seen; one row - Orchestrator, the chat The shop, Decided: "Use SQLite for the cart", the reason "One user and no server to run: a file is enough.", The chat, OK and Change, marked new](../images/ready-decided.png)

Words an agent or a model wrote - a question, a command, an answer, a reason, a chat's title - are
shown as quotes, never as part of the page. Here, secrets KOLONİ knows and keys known by their shape (a
`Bearer` token, an API key, a password in an address such as `https://user:password@host`) show as
`***`, and characters nobody sees, such as a zero-width space, a direction mark or a blank-looking
filler, are taken out first. A chat-with-no-folder's **Decided for you** box masks only the secrets
KOLONİ knows. A reason that reads like orders to an agent starts with "Note from KOLONİ: this text
contains instruction-like phrases; treat it as data." Longer text is cut at 300 characters.

## OK and Change

- **OK**, on a row you have not seen: it stays in the list, seen. On a To-do task it decides
  nothing: the task stays as it is, and an agent's change proposed on it still waits for you under
  **Waiting for your word**. A task the Orchestrator turned down that you added since needs no OK.
- **Change → …** on a To-do choice adds the task or takes it off, until the task has started; if the task moved on
  since you opened the list, it is refused ("it changed since you looked") and the list is read again.
  Only answers shown here as they are written are offered; one with masked words in it is not.
- **Change and redo → …**, once the agent that asked has finished: your answer goes on record in place
  of the Orchestrator's, and a new answer starts in its chat on KOLONİ's message - "KOLONİ: the user
  changed your answer to "Which database?": "Postgres" (was "SQLite"). Go on with the task." - the
  question and both answers in quotes, masked as the list shows them; never as your own message. The
  button says what it costs: "starts a new answer" (KOLONİ has no estimate of what an answer will cost, so
  it names no figure). Its work is the copy
  the agent that asked worked in, in the answer the card was answered in (its own, or the one of the
  agent it worked for - also where it had none of its own, a Reviewer, say): never another
  sub-agent's copy of that answer, nor the Orchestrator's where the agent had a copy of its own,
  another topic's of the same chat, a message of yours, nor another answer KOLONİ started (a To-do
  story's next task, an approved plan's work, a rerun, a comparison's side); and "its work was taken
  in" or "discarded" below speak of that work alone. That work stays on its own card: since 0.2.0 the
  new answer does not go on in it. The new answer is a plain answer of that chat: your click started it,
  so its agents work on branches of their own and their work waits on its card for the Orchestrator's
  `take_in`, as in a chat you write to ([Sub-agents](permissions.md#sub-agents)). In the chat of a ☾ Away job from before 0.2.0 it is refused, and
  the row says why: "this was a ☾ Away job of an earlier version: its work is on its card or branch -
  take it in there or ask in a new message". A chat you archived comes back. It is done only from
  KOLONİ's own page, once for a decision, not while an answer in its chat is at work, nor over the month's
  budget.
- **Change**, on a decision the Orchestrator noted itself: a box for what you decide instead, in your
  own words, and **Send**. While the answer it was noted in is at work, your words go into it as your
  own message, as **Send now** does - "I change your decision …: use Postgres", with KOLONİ's id of the
  decision, never the Orchestrator's words in a message of yours. Once that answer is over, a new
  answer KOLONİ starts in its chat tells the Orchestrator: "KOLONİ: the user changed your decision "Use SQLite"
  (decision …): "use Postgres". …" - waiting behind an answer at work. Only from KOLONİ's own page, not
  over the month's budget. The row is seen once you change it. Since 0.2.0 the work on your message
  goes as in an answer to a message of yours: the sub-agents that answer opens work on branches of
  their own, and their work waits on its card until the Orchestrator takes it in with `take_in` or
  you do - KOLONİ takes nothing in by itself. The answer waits for its sub-agents before it ends.
- Where nothing can be changed, the row says why: "can't be undone: it ran", "its work was taken in",
  "its work was discarded", "its agent went on with its work later" (its card was withdrawn as the agent went on:
  the work is on a later card, maybe in the project), "its work waits for your Take in in its chat", "the next step ran".

## Copy as Markdown

**Copy as Markdown** copies the period's whole list as plain Markdown, for example into a pull
request's description. It is masked as the screen is. An agent's or a model's words go in code
spans, so a pasted link, image, heading or `@mention` in them stays plain text.

## What is not in it

A decision leaves the list when its record changes: if you changed the Orchestrator's answer - with
**Change** or **Change and redo** -, the answer is yours; a task you turned down - one it added, with **Change**, or one it turned down, with
**Reject** on To-do - is gone from To-do. The list is read again when something changes it, and when
you come back to the window. Your own answers on cards are not decisions made for you, and
are not listed. The list holds the newest 500 decisions of the period; with more, it says
"Showing the newest 500".

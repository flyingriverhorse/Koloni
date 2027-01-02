# Talking while agents work

You need not wait for agents to finish. The Orchestrator opens agents, says what it started and ends its answer. The
agents work on, and each one's report wakes the Orchestrator's next answer. While an answer runs, you can write into it:
ask how things stand, add a wish, or have an agent stopped.

![The chat while its Coder works in the background: the line "1 agent at work" over the chat, opened to At work in this chat with the Coder, since when, and its Stop and Message; the Orchestrator's answer to "How far is it?" while the Coder works on after its answer ended; and the message box with your next words](../images/talk-while-agents-work.png)

*A word sent while the Coder works on, answered at once: the line over the chat, opened.*

## Send now and After this answer { #send-now-and-after-this-turn }

While an answer runs, the message box has two ways to send:

- **Send now** (Enter): your message goes into the answer at work. The Orchestrator reads it at its next step, or at once if it
  is only waiting for its agents. The answer does not end before it has read it.
- **After this answer**: your message waits in the queue and gets an answer of its own.

With no answer running there is only **Send**, also while agents work on in the background.

### What you write goes into the work going on { #into-the-work }

While agents of an earlier answer still work, your message goes into that work, whichever way you send it. It gets an answer
of its own, but the same [list of steps](chat-and-canvas.md#the-steps-of-a-job) and the same map on the canvas go on:

- What you add becomes a step of it, most often marked "Added on the way" ([when](chat-and-canvas.md#the-steps-of-a-job)).
- What you drop stays in the list, struck through: "Left out", with why. The Orchestrator is told to stop the agent at work on it.
- With [Plan first](plan-first.md) on, work you approved gets no new plan and asks for no second approval.
- It counts toward the same [token limit](#what-a-wake-costs) as that work.

??? note "What stays a job of its own"
    - `/plan` or `/spec` with a job after it, and `/best`.
    - A message in a new or another topic.
    - A message while a plan is being written or waits for your word: it is about that plan.
    - With Plan first or Spec and plan on, a message you wrote while no approved work was going on. It is planned first, as any.
    - A message sent once the work has ended and was not [cut short](#go-on).
    - A message sent once that work is over its token limit, or one that still waits its turn when it gets there. It starts from zero.

The work of a plan you approved takes your message too: "that is wrong, fix it" is read while the plan is carried out, not after it.

What you write is your own word, as in any message. The Orchestrator decides what to do with it: answer you, hand the
change to an agent, or do it itself. It is told to answer you before its next step, all you asked
in one message, each answer under a quote of your words, so that you see which is which. Your message stands in the chat
where you said it, and the answer under it. If it waits for an
agent whose result it needs now, it reads your message once that agent is back.

If you press **Stop**, or the answer fails, before the Orchestrator read your message, the message goes on in an answer
of its own. It is not lost. One already written into a CLI is [a case of its own](#what-came-of-a-word-sent-into-a-clis-turn).

??? note "When Send now queues your message instead"
    The box then says **Queued:** and why.

    | Why | When |
    |---|---|
    | the answer was ending | the Orchestrator had finished answering |
    | this answer takes no message now (it writes a plan) | the answer writes a plan ([Plan first](plan-first.md)) |
    | this answer takes no message now (not one you started) | the answer was not started from your own page |
    | it is for another topic | you wrote into another topic, or started a new one |

### Work that was cut short: write "go on" { #go-on }

Your next message goes into the work in the same way when the newest answer did not come to its end: KOLONİ closed, the model's
plan reached its limit, the answer failed, or you pressed **Stop** on it. It also does when KOLONİ closed, or a plan's limit came,
after the answer had ended and while an agent of it was at work. So does a "Not sent" message, once you press **Send**.

- Write "go on". The Orchestrator is told why the work stopped and how its steps stood. It looks at what is already there, goes on
  at the step where it stopped, and can open agents again. Nothing starts before you write, but work that [a plan's limit](#when-the-plan-is-back) cut short.
- With Plan first on, work you approved gets no new plan. If you ask for **something else**, the Orchestrator is told that your yes does not
  cover it and that it should say first what it would do. That is its judgement, not a lock: for a plan on a card write `/plan` and the job.
- You can ask "where were we?" first and then write "go on": an answer that shows no steps of its own leaves the work as it was.
- It ends once an answer that showed steps of its own ends well, or all the steps are done or left out. Your next message is
  a job of its own then.
- **Back to a plan you put aside for something else?** Write "go on with the handbook". Where its steps still stood open, the work goes on
  at once. Where the Orchestrator had left them out, or had listed other steps since, and Plan first is on, it is told to write
  that plan again, less what is done, and you approve it once more.
- It holds for work with a list of steps, or of a plan you approved. Where an approved plan had no list, one answer that ends well ends it.

### When the Orchestrator's plan is used up { #when-the-plan-is-back }

If the limit of the Orchestrator's own plan stops an answer, and its reset is known and at most 24 hours away, the work goes on by itself. The chat says
when: "Claude Code's limit is reached. It goes on at 14:01.", with **Cancel** beside it.

- That is a minute after the plan's own reset. In the minute that follows KOLONİ asks the plan again. With room, one answer goes on with the same work and the same steps, and over it stands
  "Claude Code's plan is back". If the plan is still full, the line shows the new time. If the plan does not say, KOLONİ tries once.
- **Go on with astra** goes on at once with another model: the first of your **Strongest** with room, or, where you ranked none, the default of a CLI on a plan. **More models** has the
  others: three of each provider, by your ranking or else the strongest first, the rest behind "13 more of GitHub Copilot's". It becomes the chat's
  model. A model you pay for by use, one whose plan only runs on credits, and a second account of the same CLI are never offered.
- **Go on** stands there when nothing waits, for example after **Cancel** or a restart. If the plan is still full, it waits again.
- These are presses, not words of yours: they give no leave for a push or a deletion.
- The wait ends when you write, press **Cancel** or **Stop everything**, archive the chat or choose another model. Closing KOLONİ ends it too: nothing
  starts by itself after a restart.
- It starts nothing past your budget or the [token limit](#what-a-wake-costs). If an answer that started so meets the limit again before it did anything, the next one is yours to start.
- KOLONİ [keeps the computer awake](../settings.md#how-agents-work) meanwhile. Put to sleep all the same, it goes on with the work once it is awake.

With no time known, or one further away, the chat names the day if it is known and shows the buttons.

Reports that cannot wake an answer because that plan is full wait for the same time: "The reports that wait are read at 14:01.", with **Cancel**.

### With a CLI as the Orchestrator

| CLI | When it reads Send now |
|---|---|
| Claude Code, Codex, Copilot run **Native** | At once, in its current answer (measured 27 November 2026) |
| agy (from 1.6.2) run **Native** | In its current answer, the next time it asks its model: after the step it is at |
| Any CLI run **One session per agent** | With the next result of a KOLONİ tool it calls. If it calls none, when that run ends, in one more run of the same answer |

### A question waits for you

Where only part of the work hangs on your answer, the Orchestrator writes its question in the chat and goes on with the rest.
Answer it with **Send now**, as any message. What hangs on it, goes out or cannot be undone is to wait for you.

Once nothing can go on without your answer, the question is a card, and the work waits with it. The agent that asked only
reads until you answer.

**You can answer in the message box**: what you type and send with **Send now** answers the question. The Orchestrator
reads your words as your answer, also if they say something else ("forget it, do X instead"). If it asked several
questions, you answer the first. **After this answer** answers nothing.

**A card of the work it asks about ends the question too.** Press **Put it in** or **Throw it away**, and the Orchestrator
is told what you did. It is not read as words of yours: it allows no push.

How long the question waits is set in [When you're
away](../automation/answering-for-you.md#when-you-are-not-at-the-screen); after that the Orchestrator goes on without your
answer. The card for a secret waits until you answer it or its agent's work ends;
the agent goes on meanwhile with [what does not need it](ready.md#a-secret). A question that closed unanswered is never read as your yes, and the chat says so.

A sub-agent's question goes to the Orchestrator, not to you
([Answering for you](../automation/answering-for-you.md#your-agents-questions)).

??? note "What does not answer a question"
    - These stay messages of their own, and the question stays open: a message with files, with a role picked for it, with
      `/best`, for a new or another topic, sent on over the budget, or longer than 4,000 characters.
    - Pasted text answers too, but is marked as pasted. A line with any pasted text in it never counts as your word for a
      push: type that on a line of its own.
    - A role you switched off is not opened because its name stands in a paste. Its name typed by you counts.

### When an answer at work reads a report { #when-an-answer-at-work-reads-a-report }

A report, or an agent's message, may come while the Orchestrator is answering:

| The Orchestrator runs on | It reads the report |
|---|---|
| an API model, or Claude Code step by step | at its next step |
| Claude Code (from 2.1.332), Codex, Copilot run **Native** | at once |
| agy (from 1.6.2) run **Native** | after the step it is at |
| an older Claude Code or agy, and any CLI run **One session per agent** | with the next result of a KOLONİ tool it calls; else in the answer the report wakes |

It is handed over as that agent's words, in quotes, never as yours. If the CLI did not take it, it stays unread and wakes the
next answer.

Copilot run **Native** moves a command it is running to the background when something comes in. The command's row says so.
It ends with its exit code once Copilot reads that command to its end; if Copilot never does, the row says that is not known.

### What came of a word sent to a CLI at work { #what-came-of-a-word-sent-into-a-clis-turn }

A word written into a CLI while it works comes to one of three ends:

| End | What you see |
|---|---|
| **Taken** | Nothing more: it reads your word as it works |
| **Not sent**: it had finished, or the word could not be written | With Send now the Orchestrator reads it at its next step, or in one more run. An agent's box says *Coder is finishing; try again once it has finished* |
| **Not known**: it was written, but the CLI showed no sign that it took it | *Orchestrator may not have read your word before it finished: "use blue" - it is not sent again; say it once more if it still matters* |

A word whose end is not known is never sent again, since the CLI may have read it. A **Change** of a decision or an
answer is different: the agent is given it again. An agent that messages a CLI agent is told the same three ends.

## Agents in the background

In a chat you write to from the page, every agent the Orchestrator opens starts **in the background**. So do the agents of a
plan you approved.

- **The answer does not wait for them.** It ends once the Orchestrator has said its piece. The line over the chat then
  says "1 agent at work", with the agent's **Stop** and **Message**.
- **The Orchestrator waits only when it needs the result** to finish its answer: "which tests fail? have the Tester run
  them".
- **Agents it sends back to work go side by side.** With a CLI as the Orchestrator, two messages in one reply (two
  Coders, each with something to mend) start both agents at once. The Orchestrator does not wait for either: it reads your
  word meanwhile, and each reply comes to it as a report does, while the others work on. A check sent off beside a mend
  reads the files as they were before it, so the Orchestrator is told to send it once the mend is in. In a folder where [git
  can hold no branch](workspace.md#no-git-branch-here), CLIs run **Native** that write files still take turns.
- **What a CLI Orchestrator writes to an agent still at work is not lost.** The agent reads it at its next step. If its
  work ends first, it goes on with the message then, and the Orchestrator hears its reply.
- **When an agent ends, its report wakes a new answer.** The chat says "Coder reported" over it. Reports
  that come together wake one answer. If you write first, your message goes first and reads the report. The
  [canvas](chat-and-canvas.md#the-canvas) draws them all as one request.
- **Your Put it in starts one too**, where steps of the Orchestrator's list wait for that work
  ([how](workspace.md#goes-on-after-your-yes)).
- **A woken answer does what can be undone**: take the work in (unless you said you want to look first), send the agent
  on, open the next one, run the tests, and tell you what came back.
- **A woken answer is not your word.** It cannot keep a preference or raise the permission level, and in a
  [Full access](permissions.md#full-access) chat it goes at Full auto. A push needs your word in the message that started
  the work ("…and push it when the tests pass") or in your answer to the Orchestrator's question in that work, and you must
  not have taken it back later
  ([pushes](permissions.md#two-keys-for-a-push)).
- **Its cards wait for you** as in any answer, however long.

### What stops an agent in the background { #what-stops-a-background-agent }

- **Stop** on the answer stops the answer only. The answer says so: *"Coder still works - its report will start a new answer;
  Stop everything ends that."* A [long command](#commands-in-the-background) KOLONİ runs for Codex or agy goes on too, and the
  same line names it.
- **Stop starts nothing by itself.** A report, or the end of GitHub's checks, that came while the stopped answer worked wakes
  no answer. The chat says *"Reports wait: you stopped this answer. They come to the answer to your next message."* One that
  comes after the Stop wakes an answer as ever.
- The agent's own **Stop**, **Stop everything**, the token limit of the message, and the Orchestrator of a later answer
  ("stop the Coder") stop the agent.
- A restart of KOLONİ ends it as interrupted. Its work so far waits on its branch's card. Say "go on" to have it sent on.
  A card that a woken answer was waiting on is closed: ask for it again.

While an agent works, moving, archiving or deleting its chat says who to stop first: "Coder is still at work: stop it
first".

### What a wake costs { #what-a-wake-costs }

Each report wakes one full run on your plan or your bill, and so does a message an agent sends to the Orchestrator.
Nothing counts them. What stops a chain is measured:

- the token limit for one message (Settings › Limits and money), which counts every answer its agents woke
  and [what you wrote into that work](#into-the-work),
- the month's budget,
- your provider's own limit.

!!! warning
    With no limit set, nothing but your provider's own limit stops a chain of woken answers.

Past a limit nothing wakes. The chat says "Reports wait: over …", and the report reaches the next answer you start. Where only a plan
is full and its time is known, the chat names [the time the reports are read](#when-the-plan-is-back) instead. Nothing wakes either while
[a plan waits for your word](plan-first.md#in-words), while **Stop everything** holds, in an archived chat, or after a restart, except for the end of
[GitHub's checks](../tools/built-in.md#waiting-for-githubs-checks) or of a [command](#commands-in-the-background) that came
just before KOLONİ closed.

??? note "When an answer still waits for its agents"
    - an answer that writes a plan (its agents, with `/best`),
    - an agent that works in the project itself: git can hold no branch for it, or it is a Reviewer that looks at the
      work there,
    - an agy Orchestrator that only reads.

    If an agent's branch could not be made once the answer was over, the agent is stopped before its first write, and its
    row says why.

<a id="a-cli-as-the-orchestrator"></a>

??? note "A CLI as the Orchestrator"
    With Claude Code, Codex, Copilot or agy as the Orchestrator, in any mode, the answer
    ends too and a report wakes the next one.

    - Run **Native** or as **One session per agent**, the woken answer goes on in the same session of the CLI
      ([where it is kept](../models/setup-cli.md#sessions-in-your-own-folder)). Run step by step, or on a model server of
      your own, it starts anew and is sent the chat.
    - Its own tools, those of your own MCP servers too, go on [its own check](permissions.md#claude-codes-own-check), as in
      an answer you typed for. Codex runs what your own `~/.codex` rules allow without asking.
    - The CLI's plan limit is only as fresh as KOLONİ's last look at it. A Copilot session, and a CLI on a server of
      your own, report none. Where your account has credits, a woken answer runs on them as your messages do.

### Commands in the background { #commands-in-the-background }

The Orchestrator can start a long command (a whole test suite, a build) in the background and go on. It reads the output,
stops the command, and is told when it ends. Several can run at once. The answer's end, **Stop** and a **Longest command**
you set end them.

A command has no time limit unless you set one ([Settings](../settings.md#commands-and-secrets)). The Orchestrator can ask
to be told if a command prints nothing for some minutes. If it did not ask, nobody watches for a silence
([Known limits](../reference/known-limits.md#a-command-that-hangs)).

Claude Code run **Native** runs such commands with its own tool. Its answer stays open until they end, also where Claude
Code itself moved a command there because it ran past its time limit. The command's row
says how each ended, and Claude Code goes on with that in the same answer. You can write to it meanwhile with **Send now**,
or press **Stop**. The open answer keeps its place among the agents at work.

KOLONİ ends the answer and the command after 15 minutes in which nothing was printed and next to no processor time was
used here: in no minute a tenth of one processor core, by Claude Code and all it started. So a training that writes only
to a file goes on, and a server nobody calls is ended. So is a command that only waits, or whose work is done
elsewhere, such as in a container. The chat says so in one line, and the command's row says that KOLONİ ended it. A
command that goes on printing or working keeps the answer open until you press **Stop**. For a server that is to stay on,
ask for just that: the Orchestrator then has KOLONİ start it ([Preview](chat-and-canvas.md#preview)).

What a **Native** Orchestrator does with a long command, by its CLI:

| CLI | A long command | When it ends |
|---|---|---|
| Claude Code | Its own tool runs it in the background, and the answer stays open | Claude Code goes on in the same answer |
| GitHub Copilot | Its own tool runs it in the background, and the answer stays open | Copilot goes on in the same answer |
| Codex, agy | It waits for it, or has KOLONİ run it (**start_command**) and ends its answer | A new answer brings the exit code and the end of the output |

A command Codex or agy starts in its own shell ends with its answer. One that KOLONİ runs for it goes on. It counts among the three
that may keep running in a chat, and is listed under **Previews** too, with **Stop**. If an answer is at work when the
command ends, that answer reads the result, and no new one starts. A command that you, the Orchestrator, **Stop everything**
or the end of KOLONİ stopped starts no answer. At its next start KOLONİ says in the chat which command its end cut off, and the next answer is told so too. If KOLONİ itself stops the answer (its token limit, say), it stops the
command too, and its watch of GitHub's checks.

### Messages between agents: reply, leave, now { #messages-between-agents-reply-leave-now }

An Orchestrator on an API model says how a message to one of its agents goes:

| How | The agent is not at work | The agent is at work |
|---|---|---|
| **reply** | It works on it while the Orchestrator waits | It gets it at its next step, at once in Claude Code, Codex or Copilot, or after its present step in agy |
| **leave** | It takes it up now; the Orchestrator goes on, and the reply comes as a note | It gets it at its next step, or takes it up as new work once it has finished |
| **now** | As **leave** | Into its running work at once where its CLI takes it; else as **leave** |

Every other agent, and a CLI Orchestrator, sends a message as **reply**. The sender is told if the message was not taken up,
and it is not sent again. An agent that works on after its answer ended is reached from your next message's answer the same way,
in Native too. Where both answers have an agent of the same name, the name means the new answer's. A question of the older
one comes with its id, such as `Coder #3f2a91`, and is answered by it. If a CLI turns the message down after the answer that
sent it ended, the chat says so. An agent that waits for its own sub-agents is at work too. A finished agent answers a question from another
agent in one answer that changes no file; it may keep a note in the project's memory.

## Stop and Message on one agent

An agent at work has **Stop** and **Message** on the canvas, in its window and in the line over the chat.

- **Stop** stops that agent alone, and the chat says what it left: *"You stopped Coder. Its work so far is committed on its
  branch koloni/coder-3f2a91 and waits on its card; nothing of it is in the project."* One that worked in the project itself
  leaves there what it wrote. The Orchestrator is told not to open it again unless you ask.
- **Message** opens its window at the box where you write to it.

An agy agent that only reads cannot hear messages while it works. Its box says so and sends your words to the Orchestrator.

## When an agent ends and nobody is looking

KOLONİ can show a desktop notice: "Reviewer finished: 2 findings", "Coder stopped", "Coder asks you a question". Switch it
on in Settings › When you're asked, **Show a desktop notification**. It holds the agent's name and how it ended, never its
words.

It comes only while nobody looks at that chat: its tab is hidden, another window is in front, or another page of KOLONİ's is
open.

## The line over the chat

While agents work, or something waits for you, one line stands over the chat:

> 3 agents at work · 1 waits for you · ≈ 0.40 USD

- **agents at work**: those working, or waiting for an agent, a place or a file.
- **waits for you**: the cards of this chat that wait for your word. A finished agent's work is counted once the chat is at rest:
  until then the Orchestrator may take it in itself.
- **the cost** of this answer so far at your prices. "≥" means that a part of it has no price. With no price at all it is
  left out.

Click it for **At work on this message**: each agent with **Stop** and **Message**, what it waits for, and
**Open Work**. With no answer running it is **At work in this chat**.

## What the Orchestrator has while its agents work

The Orchestrator has these tools beside its agents. What agents, models and other people wrote reaches it in quotes, as
data, with secrets masked.

| Tool | What it does |
|---|---|
| **agents_at_work** | Who is at work in this chat, since when, what each waits for and its last words. What an agent waits for comes from KOLONİ's records; where they say nothing it is "unknown". It also says what an agent repeats and how long nothing moved ([more](../agents/step-limits.md#what-the-orchestrator-sees-before-that)) |
| **update_plan** | Shows you its [steps](chat-and-canvas.md#the-steps-of-a-job) above the message box and in the answer |
| **mark_findings** | Says what became of what an agent found: mended, or left and why ([more](chat-and-canvas.md#what-an-agent-found)) |
| **agree_first** | Puts its plan or design on a card, or turns Spec and plan on, where [you asked for it](plan-first.md#in-words) |
| **start_plan** | Starts the work of a plan that waits, where [your message approves it](plan-first.md#approve-in-words) |
| **try_ways** | Starts a Best way, where [you asked for it](best-way.md#in-words) |
| **close_role** | Closes a role you switched off, and named here, again in this chat ([Roles](../agents/roles.md#the-roles)) |
| **ask_advisor** | Asks a second model for advice on a hard choice (below) |
| **note_decision** | Puts a decision it took for you under **Decided for you**, with its reason. You press **OK** or **Change** ([Decisions](decisions.md#ok-and-change)) |
| **tell_user** | Writes to you while it works on, word for word: one answer to all you asked meanwhile, or a question, which [the bell](chat-and-canvas.md#the-bell) tells you of in another chat |
| **canvas** | Draws on your Canvas, and reads what you put there ([Drawings and notes](chat-and-canvas.md#drawings)) |
| **git** | The project's repository, one action a call ([its git tool](source-control.md#the-orchestrators-git-tool)). **pr_comments** reads a pull request's reviews, comments and failed checks with your own `gh`. It cannot reply |
| **suggest_preference** | Keeps a sentence of yours on how you want work done, for this project or for every project ([Memory](../memory.md#who-writes-what)) |
| **note_model** | Writes what you say of a model into its note on the Models page, with **Undo** ([Tiers](../models/tiers.md#how-the-orchestrator-chooses)) |
| **watch_ci** | Watches GitHub's checks after a push. When they end, the result wakes an answer. The line "Watching GitHub's checks of #12 · 8 of 49 done" has a **Stop** ([more](../tools/built-in.md#waiting-for-githubs-checks)) |
| **learn_source** | Has a source you name learned while the chat goes on. When it ends, the result wakes an answer ([more](../knowledge.md#ask-for-it-in-the-chat)) |

??? note "The advisor"
    - It is your **Advisor model** (Settings › How agents work, under Rarely needed). With none chosen, it is a model on another provider
      than the Orchestrator's, the strongest first.
    - It is sent the Orchestrator's question and summary, its last 12 steps and who is at work, masked, and no tools. Its
      answer is data.
    - Where it is paid per token it is asked at most 3 times in one answer, or as many as **Advisor asks in one
      answer** says. On a subscription its asks are not counted, also not where the plan's limit is
      reached and it runs on your credits.
    - Its requests count in the answer's cost and on [Usage](../money/usage.md).

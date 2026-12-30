---
name: verify
description: Use when you changed what KOLONİ does or shows and want to see it work before calling it done. Starts a throwaway KOLONİ, sends it a real job as a user would, reads what the agents did, and looks at the result.
---

# Try KOLONİ as its user would

A passing test says the code does what you wrote. This says the user gets what they asked for. Do it for a change in what
agents are told, in a tool, in a run, or on the page. A typo or a comment needs none of it.

A real model answers here, on the user's sign-in or key: it costs quota. Take a cheap model for the agents and one or two
jobs, not twenty. Which strong model leads, or a longer series, is the user's to say.

## 1. Start a KOLONİ of your own

Never the user's (port 8790, the checkout's `runtime/`): yours has its own port, folder and made-up key. After a change in
`frontend/`, build first: `npm --prefix frontend run build`.

```bash
export KOLONI_PORT=8890 KOLONI_PAGE_KEY=try-me KOLONI_OPEN_BROWSER=0
export KOLONI_RUNTIME_ROOT="<an empty folder outside the checkout>"
.venv/bin/python -m app.main       # Windows: .venv/Scripts/python
```

Run it in the background and keep its process id. The page is `http://127.0.0.1:8890/#key=try-me`. One folder follows a
branch forward only: a newer branch's migration is not undone, so an older branch gets a new folder.

## 2. Ask as a user would

```bash
T=.claude/skills/verify/try_koloni.py    # reads KOLONI_PORT and KOLONI_PAGE_KEY
python $T providers
python $T ask --folder <project> --provider "Claude Code" --model haiku --title "Flour offers" "Which offer is cheapest?"
python $T wait <chat id>
```

- **Plain words, no tool named.** "Have someone else check it" tests whether the Orchestrator opens a checker;
  "use spawn_agent" tests nothing.
- **Something hard enough to fail**: a catch in the small print, a rule the maker was not told, two parts that must agree.
  Work out the right answer yourself, before the run.
- **A scratch project** of your own, a git repository. Made-up secrets only, addresses under `.invalid`, no real remote.
- **The same words on the code before your change** when you say it got better.
- **Session and Native** where a CLI runs it (the provider's mode): they are told things in different ways.

## 3. Read what happened, then open the result

`wait` and `read` print the runs, the agents, their tool steps, what was refused, and the answer. The answer is a claim. Look
at the thing itself, by its kind:

| The job made | Look at |
|---|---|
| A page or an app | Open it, use every control, 375 and 1280 px wide, light and dark, its console |
| A file, a table, a letter | Open it, and count the numbers again from the source |
| Code | Run its tests, then one input its author did not think of |
| A change in KOLONİ's page | A picture of it: `node .claude/skills/verify/look.mjs <address> <picture.png> [width] ["<chat title>"]` |

`look.mjs` takes a `file://` address too, and prints the page's errors. It needs `npx playwright install chromium` once.

A run that ended because a plan's limit was reached is no result. One good run is one good run: say how many there were.

## 4. End it and say it

Stop your own KOLONİ by its process id, never by name: the user's runs under the same one. Delete the folders you made.
Say what you asked, with which model and mode, what came out, what was wrong, and what you did not try.

## Not without the user

Their mouse and keyboard, a program coming up on their screen, signing in, a push, a message to somebody, anything that
costs more than a short trial. One heavy thing at a time: a build, a test run or a second KOLONİ.

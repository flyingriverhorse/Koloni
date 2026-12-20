# Picking the best of several candidates

Give one job to several agents, score each result, and keep the best.

## For one message: `/candidates` or `/evolve`

1. **Set a measure command** (optional). [The Project page](../use/project-page.md#tests-and-git) › **Measure command**: a command
   whose last line of output is a number from 0 to 100, for example `python measure.py`. Higher is
   better. With none, KOLONİ orders the candidates by the size of their changes alone, and
   `/evolve` in the chat is one round.
2. **Write the message**, in a project under git: `/candidates 3 make the search faster`.
3. **Watch them work.** The Orchestrator opens three agents of the role it picks, each on a git
   branch of its own; its answer ends, and you may go on writing.
4. **Read KOLONİ's lines.** As each ends, the chat says what KOLONİ measured on its branch
   ("KOLONİ measured Coder 2's work on its branch: score 72; 2 files, +18 −3"), and what
   it changed that may touch the score ("it changed a test file: tests/test_search.py"); with
   the last, KOLONİ's order of them all, by score.
5. **The Orchestrator takes one in** and says why - it, not KOLONİ, judges whether a high score
   was earned or came from a change to the tests. The others wait on their cards: take one in or
   **Discard** it yourself ([Candidates from the chat](../use/candidates.md#what-happens)).

`/evolve make the search faster` goes on round after round: after each, KOLONİ says the best score,
whether it is at the target (80) and what the best changed, and the Orchestrator decides - take the
best in and open the next round from there, or end the evolve - until the rounds run out. A score
at the target ends nothing by itself: a candidate can make the measure print 99.

With [Plan first](../use/plan-first.md) on, `/candidates` works differently: each candidate writes a
plan, changing nothing; the Orchestrator tells you the plans and ends with the one it takes, which you
approve as any plan - or say "use the second one"
([Candidates from the chat](../use/candidates.md#with-plan-first-on-the-candidates-write-plans)).

See [Candidates from the chat](../use/candidates.md) for KOLONİ's evidence, its order, and where it is
refused.

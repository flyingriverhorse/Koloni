# Picking the best of several candidates

Give one job to several agents, score each result, and keep the best.

## For one message: `/candidates` or `/evolve`

1. **Set a measure command** (optional). [The Project page](../use/project-page.md#tests-and-git) › **Measure command**: a command
   whose last line of output is a number from 0 to 100, for example `python measure.py`. Higher is
   better. With none, the candidates are told apart by their changes alone (the flags, the smaller
   change), and `/evolve` in the chat is one round.
2. **Write the message**, in a project under git: `/candidates 3 make the search faster`.
3. **Watch them work.** The Orchestrator opens three agents of the role it picks, each on a git
   branch of its own; its answer ends, and you may go on writing.
4. **Read KOLONİ's lines.** As each ends, the chat says what KOLONİ measured on its branch
   ("KOLONİ measured Coder 2's work on its branch: score 72; 2 files, +18 −3"); with the
   last, KOLONİ's order of them all.
5. **The Orchestrator takes one in** and says why. The others wait on their cards: take one in or
   **Discard** it yourself ([Candidates from the chat](../use/candidates.md#what-happens)).

`/evolve make the search faster` goes on round after round: after each, the Orchestrator takes the
best in and opens the next round from there, until one scores 80 or the rounds run out.

With [Plan first](../use/plan-first.md) on, `/candidates` works differently: each candidate writes a
plan, changing nothing; the Orchestrator tells you the plans and ends with the one it takes, which you
approve as any plan - or say "use the second one"
([Candidates from the chat](../use/candidates.md#with-plan-first-on-the-candidates-write-plans)).

## In a recipe: the Evolve recipe

The ready recipe **Evolve** does this inside a team's recipe, with three Coders.

1. **Make the recipe.** Agents → **Recipes**: pick **Evolve** and press **Copy it**, or choose a step of
   your own and press **+ Candidates** (one round) or **+ Evolve** (round after round). Click its comb, left
   of the step, and choose how many (2 to 5), their models (**Auto, the Orchestrator picks**, **Same
   model** or **I pick each**); for Evolve its **Rounds** and a **Target** score. With no measure
   command, Evolve runs one round.
2. **Use it.** On the canvas, **Teams for this chat** → **Manual**, pick a team and this recipe. Then
   write your message.
3. **KOLONİ picks the winner** - no card. Each candidate works in its own copy and is scored; one that
   did not finish or changed nothing is out. The highest score with no flag goes on; with no score, a tie or
   a flagged top score, the Judge reads them once and the one it scores highest goes on. The team's
   lead is told the scores and KOLONİ's pick and why ([The pick](../use/candidates.md#the-pick)).
   The others' copies stay on disk; nothing takes them in.
4. **The lead's branch waits** at the recipe's end: the Orchestrator reads its report and takes it in
   or sends it back.

A new round's result replaces the kept one only if it scores higher.

See [Recipes and candidates](../agents/recipes.md).

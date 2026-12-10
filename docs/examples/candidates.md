# Picking the best of several candidates

Give one job to several agents, score each result, and keep the best. The ready recipe **Evolve** does
this with three Coders. For one message, write `/candidates` or `/evolve` before it: the Orchestrator picks
the role and how many ([Candidates from the chat](../use/candidates.md)).

1. **Set a measure command** (optional). [The Project page](../use/project-page.md#tests-and-git) › **Measure command**: a command
   whose last line of output is a number from 0 to 100, for example `python measure.py`. Higher is
   better. With none, the built-in Judge scores each round of an Evolve - a small model's reading of
   the changes, not a test ([the Judge's score](../use/candidates.md#with-no-measure-command-the-judges-score)).
2. **Make the recipe.** Agents → **Recipes**: pick **Evolve** and press **Copy it**, or choose a step of
   your own and press **+ Candidates** (one round) or **+ Evolve** (round after round). Click its comb, left
   of the step, and choose how many (2 to 5), their models (**Auto, the Orchestrator picks**, **Same
   model** or **I pick each**); for Evolve its **Rounds** and a **Target** score. Evolve tries again while
   the best score is below the target - with no measure command, the Judge's score (a small model's
   reading, not a test).
3. **Use it.** On the canvas, **Teams for this chat** → **Manual**, pick a team and this recipe. Then
   write your message.
4. **Pick the winner.** Each candidate works in its own copy and is scored. A card lists the scores and
   asks which candidate's work goes on, with KOLONİ's pick and why; one with new failures or no change
   is out. At Full auto KOLONİ's pick goes on by itself only where a score - or the Judge's two
   readings - picks one with no flag and, in a recipe's step, KOLONİ's Reviewer said MERGE before the
   pick (or no look was due) ([KOLONİ's gate](../use/candidates.md#what-happens)).
5. **Take it in** on the **Teams' work is ready** card.

A new round's result replaces the kept one only if it scores higher.

See [Recipes and candidates](../agents/recipes.md).

# Picking the best of several candidates

Have several agents try the same job, each on a branch of its own, and keep the best.

1. **Set a measure command** (optional): [the Project page](../use/project-page.md#tests-and-git) › **Measure command**. It
   is a command whose last line of output is a number from 0 to 100, such as `python measure.py`. Higher is better. With
   none, KOLONİ orders the candidates by the size of their changes alone.
2. **Write the message**, in a project under git:

    > `/candidates 3 make the search faster`

3. **Go on.** The Orchestrator opens three agents of the role it picks, and its answer ends. You can write on.
4. **Read KOLONİ's lines.** As each candidate ends, the chat says its score, and what it changed that may touch the score:
   "it changed a test file: tests/test_search.py". After the last one comes KOLONİ's order of them all.
5. **The Orchestrator takes one in** and says why. It judges whether a high score was earned or came from a change to the
   tests. The others wait on their cards: put one in, or **Throw it away**.

**Round after round:** `/evolve make the search faster` does the same again from the best result so far, until the
Orchestrator ends it or the rounds run out. A score at the target (80) ends nothing by itself: a candidate can make the
measure print 99. With no measure command it is one round.

**With [Plan first](../use/plan-first.md) on**, each candidate writes a plan and changes nothing. The Orchestrator proposes
one, and you approve it, or say "use the second one".

See [Candidates from the chat](../use/candidates.md) for the order, the evidence, and where candidates are refused.

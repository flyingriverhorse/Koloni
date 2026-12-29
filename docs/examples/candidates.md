# Picking the best of several candidates

Have several agents try the same job, each on a branch of its own, and keep the best.

1. **Set a measure command** (optional): [the Project page](../use/project-page.md#tests-and-git) › **Measure command**. It
   is a command whose last line of output is a number from 0 to 100, such as `python measure.py`. Higher is better. With
   none, KOLONİ orders the candidates by the size of their changes alone.
2. **Write the message**, in a project under git:

    > `/candidates 3 make the search faster`

3. **Read what it looks for.** The Orchestrator writes two to four things it will judge the tries by, such as "a search takes under
   a second" and "it finds the same as before". To add one, write it in the chat.
4. **Go on.** The Orchestrator opens three agents of the role it picks, and its answer ends. You can write on.
5. **Read KOLONİ's lines.** As each candidate ends, the chat says its score, and what it changed that may touch the score:
   "it changed a test file: tests/test_search.py". After the last one comes KOLONİ's order of them all, with
   the score your project had before them.
6. **The Orchestrator takes one in** and says why, with a small table of what it looked for. It judges whether a high score was earned or came from a change to the
   tests. The others wait on their cards: merge one, or **Discard** it.

**Round after round:** `/evolve make the search faster` does the same again from your project as it is then, with the best
result in it if the Orchestrator took it, until the Orchestrator judges that what it looks for holds, or the rounds run out. No score ends it by itself: a candidate can make the
measure print 99. It works without a measure command too.

**With [Plan first](../use/plan-first.md) on**, each candidate writes a plan and changes nothing. The Orchestrator proposes
one, and you approve it, or say "use the second one".

See [Candidates from the chat](../use/candidates.md) for the order, the evidence, and where candidates are refused.

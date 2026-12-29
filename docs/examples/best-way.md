# Picking the best of several ways

Have several agents do the same job, each its own way on a branch of its own, and keep the best.

1. **Write the message**, in a project under git:

    > `/best 3 make the search faster`

2. **Read what it looks for.** The Orchestrator writes two to four things it will judge them by, such as "a search takes under
   a second" and "it finds the same as before", and what KOLONİ measures: "Search time" by `python bench.py`. To add or change one,
   write it in the chat.
3. **Go on.** The Orchestrator opens three agents of the role it picks, and its answer ends. You can write on.
4. **Read KOLONİ's lines.** As each one ends, the chat says what was measured of it, and what it changed that may touch that:
   "it changed a test file: tests/test_search.py". After the last one they stand side by side: "Best way: round 1, three ways
   tried. Search time: 1.8 s before; Coder 0.9 s, Coder 2 0.2 s, Coder 3 1.1 s."
5. **The Orchestrator takes one in**, or none, and says why, with a small table of what it looked for. The fastest need not be the
   best: one may be fast because it finds less. The others wait on their cards: merge one, or **Discard** it.

**Nothing to measure?** `/best 2 write the welcome text` works too. KOLONİ says what each one changed, and what the Orchestrator looks
for decides.

**Another round:** where it would make the result clearly better, the Orchestrator asks you. Say yes, and it starts again from your
project as it is then. To have it go on without asking, say how far in your message: `/best make the search faster, until it takes under a
second`.

**With [Plan first](../use/plan-first.md) on**, each agent writes a plan and changes nothing. The Orchestrator proposes
one, and you approve it, or say "use the second one".

See [Best way](../use/best-way.md) for what is measured, the evidence, and where it does not start.

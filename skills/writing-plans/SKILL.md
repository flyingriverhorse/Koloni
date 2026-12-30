---
name: writing-plans
description: Use when a plan is about to be written for a job of several parts, or a design was approved and other agents will do its parts, before the first agent is opened. Not for a job of one or two steps.
license: MIT
---

# A plan that others can work from

An agent sees its task and the plan, not your talk with the user. It can write good code without you. It cannot know what you
decided: which names, which values, which result is right. Write those down, and nothing it would do well anyway.

Two people read a plan. The user reads the card: a few plain steps, as your instructions say. Those who do the work read the
part folded under it, or the plan you write yourself to `.koloni/plans/` for an approved design. This skill is about that
second part.

## What it holds, in this order

1. **Today.** What is there and how its tests run, as you saw it.
2. **For every part.** What holds everywhere: versions, limits, the user's own numbers and words, copied exactly.
3. **What the parts share.** Each name that one part makes and another uses, with its parameters, what it gives back and its
   errors; each file format, with a line of it. You settle these here, not the agent that comes first.
4. **The parts.** For each:
   - the role that does it, and its files. Two parts at work at the same time share no file.
   - what it must do, with the exact values
   - its cases, each with what goes in and what comes out, and the command that runs them
   - which part it waits for. Make the one that others wait for as small as it can be, so that the rest go side by side.
5. **What will happen though nobody said it.** Up to five things that a person using it will meet: an empty list, a name with
   an accent, the same thing twice. For each what should happen, and the part that tests it.
6. **Who looks at the whole**, and at what.

One part, so written:

```markdown
### Part 1: fines (Coder) · `fines.py`, `tests/test_fines.py` · waits for nothing
`fine(days_late: int, kind: str) -> int`: whole cents. A book costs 20 a day, a film 100 a day, at most 1000.
An unknown kind: `ValueError` that names it.
Cases (`python -m pytest tests/test_fines.py`):
(0, "book") → 0 · (3, "book") → 60 · (11, "film") → 1000 · (1, "map") → ValueError "map"
```

Write a function's inside only where the name and the cases leave two ways open that differ in the result. KOLONİ commits
each agent's work on a branch of its own: no step for that.

## Look over it before anybody else does

- Each thing the user asked for: which part does it? None: add it.
- Each result in a case: work it out yourself. A wrong one is built faithfully.
- A name in one part: is it written the same in the others?
- "Handle errors", "validate the input", "as needed": say which and how, or take it out.
- Longer than the code will be? Then it holds the code: cut it down to names, values and cases.

## Then

Go on as your instructions say; do not ask how to carry it out. Open no other skill for that, such as `executing-plans` or
`subagent-driven-development`: they keep branches and notes of their own beside KOLONİ's. In each agent's task: the path of the plan, the number of its
part, and only what the plan does not say.

---

Adapted for KOLONİ from `writing-plans` in [superpowers](https://github.com/obra/superpowers) by Jesse Vincent, MIT.

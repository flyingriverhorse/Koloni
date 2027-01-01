"""What KOLONİ tells its agents: every standing instruction, in one place.

Here is a text that is the same each time and tells a model how to work. An agent reads them in this
order, and each file here has its texts in that order too:

1. `clis` - only to an agent that runs in a CLI (Claude Code, Codex, agy, Copilot): the rules above
   all the rest, by how the CLI runs (Native, Session, step by step);
2. `everyone` - who it is, where it works, what it may do, how it hands work on, git;
3. `orchestrator` - to the one the user talks with: how to talk, plan, open agents, test, review;
   `sub_agents` - to one opened for a part: its task, its report, its findings, its working copy;
4. `roles` - each built-in role's own words, inside 3;
5. `memory` - what stands above what the project remembers and learned;
6. `best_way` - with the user's message, where they asked for several ways (/best).
`asked` - not to agents at work: a model asked one thing (a summary, a guide, a web search).

Which of them an agent is told is decided where its instructions are put together:
`ContextMixin._history_system`, `_history_lead`, `_history_sub`, and `LeadToolsMixin._spec_told`; a
CLI's rules by its client (`app/llm/model_*.py`).

Not here: a tool's description stands with its parameters (`app/toolbox/`), the judge's texts in
`app/judge/`, and what answers one event - a refusal, an error, a note, a card - by the code that
says it.

The modules here import nothing of `app` but each other, so any module may read them.
"""

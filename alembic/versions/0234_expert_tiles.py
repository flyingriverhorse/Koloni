"""learn and lookup are tiles; an expert's tools are its tiles alone (0.2.1, k-uzman-kutucuk)

Before, a role that used a knowledge was offered `lookup`, and an expert (a role that uses one in
full) `learn` - and `ask_user` where it had neither it nor `web_search` and its knowledge did not
search while answering - though no tile of its gave them; and an expert could hold no tile beyond
reading, asking and talking. Now every tool is a tile. So that nothing a user has today is lost,
`lookup` is ticked for every role that uses a knowledge, `learn` for every role that uses one in
full, and `ask_user` where it was given so in any project (a role's tiles are the same in every
project: it may now be offered it where it was not before); the Orchestrator's own row, which holds
every tool (a new install's has the two), gets them too. An expert's description KOLONİ wrote ("advises and reads only") says what it is now.

Going back takes `learn` and `lookup` off every role (a role left with none keeps `IDLE`, a tool
that does no work, as 0231 did) and gives the descriptions their old words; an `ask_user` ticked
here stays - which were the user's is not known then.

Revision ID: 0234
Revises: 0233
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0234"
# (Written on the k-uzman-kutucuk branch: re-chain after main's newest at its merge.)
down_revision = "0233"
branch_labels = None
depends_on = None

# As they were when this was written: a migration does not follow later code.
LEAD = "Lead"
LEARN, LOOKUP = "learn", "lookup"
FULL = "full"
IDLE = "read_notes"
WAS = ": answers from its sources, advises and reads only."
NOW = ": carries its whole guide and answers from its sources."


def _list(held) -> list:
    value = json.loads(held) if isinstance(held, str) and held else held
    return value if isinstance(value, list) else []


def _searching() -> set[str]:
    """The ids of the knowledge that searches the web while answering."""
    return {
        kid
        for (kid,) in op.get_bind().execute(sa.text("SELECT id FROM knowledge WHERE search_web"))
    }


def _ticked(name: str, builtin, tools: list, knows: list, searching: set[str]) -> list:
    """The tiles `tools` gains: what the role was given with no tile, before."""
    used = [one for one in knows if isinstance(one, dict)]
    full = [one.get("knowledge_id") for one in used if one.get("mode") == FULL]
    more = []
    if used or (name == LEAD and builtin):
        more.append(LOOKUP)
    if full or (name == LEAD and builtin):
        more.append(LEARN)
    # (an expert in a knowledge that does not search, in any project: it was asked there)
    if set(full) - searching and not {"ask_user", "web_search"} & set(tools):
        more.append("ask_user")
    return [one for one in more if one not in tools]


def upgrade() -> None:
    bind = op.get_bind()
    searching = _searching()
    for role_id, name, builtin, tools, knows, description in bind.execute(
        sa.text("SELECT id, name, builtin, tools, knows, description FROM roles")
    ).all():
        had = _list(tools)
        more = _ticked(name, builtin, had, _list(knows), searching)
        if more:
            bind.execute(
                sa.text("UPDATE roles SET tools = :t WHERE id = :i"),
                {"t": json.dumps([*had, *more]), "i": role_id},
            )
        if isinstance(description, str) and description.endswith(WAS):
            bind.execute(
                sa.text("UPDATE roles SET description = :d WHERE id = :i"),
                {"d": description.removesuffix(WAS) + NOW, "i": role_id},
            )


def downgrade() -> None:
    bind = op.get_bind()
    for role_id, tools, description in bind.execute(
        sa.text("SELECT id, tools, description FROM roles")
    ).all():
        had = _list(tools)
        kept = [one for one in had if one not in (LEARN, LOOKUP)] or [IDLE]
        if had and kept != had:
            bind.execute(
                sa.text("UPDATE roles SET tools = :t WHERE id = :i"),
                {"t": json.dumps(kept), "i": role_id},
            )
        if isinstance(description, str) and description.endswith(NOW):
            bind.execute(
                sa.text("UPDATE roles SET description = :d WHERE id = :i"),
                {"d": description.removesuffix(NOW) + WAS, "i": role_id},
            )

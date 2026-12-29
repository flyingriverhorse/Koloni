"""No expert roles: what a project learned is every agent's (0.2.4)

A role uses no knowledge of its own any more: every agent is told where each guide is, and `recall`
searches the pages. `roles.knows` goes, and `lookup` and `learn` go from every role's tools: one that
looked up has `recall`, which does that now, and so has one left with none. One that used in full a
knowledge that searched the web while answering was given that search with no tile: it is ticked. A
role KOLONİ described as an expert is an ordinary role with a description that is true; one the user
worded keeps theirs. Knowledge with no model of its own to learn with learned on that of a role that
used it: where one was chosen for that role (the first it tries, else its own), it is the
knowledge's own now, so that no learning moves to a dearer one unseen. The two switches no page has
any more, learned again weekly and searching while answering, go from `knowledge`.

Going back gives the columns empty, and `lookup` and `learn` to the built-in Orchestrator alone,
which holds every tool. Which role used what is not known then: no role does. The descriptions, the
models to learn with and the web search ticked stay.

Revision ID: 0266
Revises: 0265
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0266"
down_revision = "0265"
branch_labels = None
depends_on = None

# As they were and are when this was written: a migration does not follow later code.
LEAD = "Lead"
GONE = ("lookup", "learn")
IDLE = "recall"
SEARCH = "web_search"
WAS = "Knows "
ENDS = (
    ": carries its guide and answers from its sources.",
    ": carries its whole guide and answers from its sources.",
)
NOW = "Answers questions about {topic} from what the project has learned."


def _list(held) -> list:
    value = json.loads(held) if isinstance(held, str) and held else held
    return value if isinstance(value, list) else []


def _runs(one, providers: dict) -> dict | None:
    """A role's model as its source learns with it: its provider's default where it names none;
    None for one that could not run (deleted or switched off since: it was passed over)."""
    if not isinstance(one, dict) or one.get("provider_id") not in providers:
        return None
    enabled, default, models = providers[one["provider_id"]]
    model = one.get("model_id") or default
    off = {row.get("name") for row in _list(models) if not row.get("enabled", True)}
    return {**one, "model_id": model} if enabled and model and model not in off else None


def _said(description) -> str | None:
    """The new description of one KOLONİ wrote for an expert; None for any other."""
    for end in ENDS:
        if description.startswith(WAS) and description.endswith(end):
            return NOW.format(topic=description[len(WAS) : -len(end)])
    return None


def upgrade() -> None:
    bind = op.get_bind()
    learns_with: dict[str, tuple[int, dict]] = {}
    providers = {
        row[0]: row[1:]
        for row in bind.execute(
            sa.text("SELECT id, enabled, default_model, models FROM providers")
        ).all()
    }
    searching = set(bind.execute(sa.text("SELECT id FROM knowledge WHERE search_web")).scalars())
    for role_id, tools, knows, description, models, provider_id, model_id in bind.execute(
        sa.text(
            "SELECT id, tools, knows, description, models, provider_id, model_id "
            "FROM roles ORDER BY name"
        )
    ).all():
        had = _list(tools)
        kept = [one for one in had if one not in GONE]
        if kept != had and IDLE not in kept and (not kept or "lookup" in had):
            kept.append(IDLE)
        full = {one["knowledge_id"] for one in _list(knows) if one.get("mode") == "full"}
        if full & searching and SEARCH not in kept:
            kept.append(SEARCH)
        if kept != had:
            bind.execute(
                sa.text("UPDATE roles SET tools = :t WHERE id = :i"),
                {"t": json.dumps(kept), "i": role_id},
            )
        if said := _said(description):
            bind.execute(
                sa.text("UPDATE roles SET description = :d WHERE id = :i"),
                {"d": said, "i": role_id},
            )
        own = {"provider_id": provider_id, "model_id": model_id}
        # (Its list is tried first.)
        picks = [ran for one in [*_list(models), own] if (ran := _runs(one, providers))]
        for one in _list(knows):
            # (An expert's before one's that used it as a map, then by name: as it was chosen.)
            rank = one.get("mode") != "full"
            if picks and rank < learns_with.get(one["knowledge_id"], (2,))[0]:
                learns_with[one["knowledge_id"]] = (rank, picks[0])
    for knowledge_id, (_rank, model) in learns_with.items():
        bind.execute(
            sa.text(
                "UPDATE knowledge SET learn_with = :m "
                "WHERE id = :i AND (learn_with IS NULL OR learn_with = 'null')"
            ),
            {"m": json.dumps(model), "i": knowledge_id},
        )
    op.drop_column("roles", "knows")
    op.drop_column("knowledge", "weekly")
    op.drop_column("knowledge", "search_web")


def downgrade() -> None:
    op.add_column("roles", sa.Column("knows", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column(
        "knowledge", sa.Column("weekly", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("knowledge", sa.Column("search_web", sa.Boolean(), nullable=True))
    bind = op.get_bind()
    for role_id, tools in bind.execute(
        sa.text("SELECT id, tools FROM roles WHERE name = :n AND builtin"), {"n": LEAD}
    ).all():
        bind.execute(
            sa.text("UPDATE roles SET tools = :t WHERE id = :i"),
            {"t": json.dumps([*_list(tools), *GONE]), "i": role_id},
        )

"""Five ready recipes by default: Feature, Quality check, Docs, Bugfix and Evolve (R2, 0.1.12)

The other nine ready recipes go where they are untouched and nothing names them: still ready, the
graph still as KOLONİ drew it (compared as data), and no team's default, no chat's team row or a
turn's record of one (`conversation_teams`, `runs.teams`: by id or by the recipe's name in its
run), no project's teams for new chats (`projects.teams`) and no away night's job
(`away_runs.jobs`, by name) naming it. One the user changed, or that anything names, stays. A
fresh install runs this too: it ends with the five. Recipes › More ready recipes adds any of the
nine again, drawn as today.

Going back undoes nothing: More ready recipes puts them back.

Revision ID: 0209
Revises: 0208
"""

import hashlib
import json

import sqlalchemy as sa
from alembic import op

revision = "0209"
down_revision = "0208"
branch_labels = None
depends_on = None

# The nine as KOLONİ drew them at 0208 (0074, 0090, 0103, 0170, 0172, 0174, 0195): the sha256 of
# each graph as sorted, compact JSON. A migration does not follow later code.
AS_DRAWN = {
    "Review only": "e69e4ec715bed3e314eb8175e88cf09089dac3113e66e49c04dba5505ff12648",
    "Integration": "6c2f9d9dcc9f72a7009b3f0126b858423ec4b2612b59396214797054892ef111",
    "Model change": "8e414846b5324c16bc14ac99a6ff3a33b6b1377c2a843268096348ecf3b9a195",
    "Pipeline change": "c832c458d0ad431375da4fc524b7c43768724d9d87fdd9dccb1a90045a9fcf1f",
    "Infra change": "ef0d75e3318d81c05fc368391f1a6a89882e6230ba9ac0e36b6e9da3b1bdc2ec",
    "Research": "4d6a3ab577f4c002c8eafd3cb4635b266fa181fb1c65781270ea6b1311071d1e",
    "Spec": "5dc3d5e1936eecdf002a5fdfc7b4bf91fbae081418a2202030096fc79c811c8f",
    "Analysis": "cf55afe982f1868fd1f2feff5eedd416f55ceffb689ab4a53acda3f6fc5bb82a",
    "Upkeep": "c27ea832cc63b2e0bee347f88fdc42395ce66fc5b97640a49bbd39d01673d2fc",
}


def digest(graph) -> str:
    """The sha256 `AS_DRAWN` holds for a graph: the same drawing whatever its JSON's spacing."""
    text = json.dumps(graph, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _data(value):
    return json.loads(value) if isinstance(value, str) else value


def _rows(bind, sql: str) -> list[dict]:
    """The dicts of each JSON list the query reads (a value of another shape names nothing)."""
    found = []
    for (value,) in bind.execute(sa.text(sql)):
        rows = _data(value)
        found += [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
    return found


def _named(bind) -> tuple[set, set]:
    """The recipe ids and the names (in lower case) that anything here names."""
    ids = {one for (one,) in bind.execute(sa.text("SELECT default_recipe_id FROM teams"))}
    rows = _rows(bind, "SELECT teams FROM projects") + _rows(
        bind, "SELECT teams FROM runs WHERE teams IS NOT NULL"
    )
    for recipe_id, state in bind.execute(
        sa.text("SELECT recipe_id, state FROM conversation_teams")
    ):
        rows.append({"recipe_id": recipe_id, "state": _data(state)})
    ids |= {row.get("recipe_id") for row in rows}
    names = [row["state"].get("recipe") for row in rows if isinstance(row.get("state"), dict)]
    names += [job.get("recipe") for job in _rows(bind, "SELECT jobs FROM away_runs")]
    return ids, {name.lower() for name in names if isinstance(name, str)}


def upgrade() -> None:
    bind = op.get_bind()
    ids, names = _named(bind)
    for id_, name, graph in bind.execute(
        sa.text("SELECT id, name, graph FROM recipes WHERE ready = 1")
    ).fetchall():
        untouched = name in AS_DRAWN and digest(_data(graph)) == AS_DRAWN[name]
        if untouched and id_ not in ids and name.lower() not in names:
            bind.execute(sa.text("DELETE FROM recipes WHERE id = :id"), {"id": id_})


def downgrade() -> None:
    pass

"""Roles whose names read the same are told apart (0.1.12)

From 0.1.12 a role's name is taken where another role's reads the same: the same casefold, or the
same once its spacing, full-width and decomposed letters, "ſ", "ß", ligatures and the Turkish i's
are read alike (`roles.name_key`). A database may hold such twins from before - an agent's
"Docſ writer" beside the built-in "Docs writer", the user's "Çevirmen" and "çevirmen". In each
group one keeps its name: a built-in, else a team's lead (named after its team), else one the user
made (not an agent), else the oldest. Each other takes "<name> (renamed)" ("(renamed 2)" … where
that reads as a name taken; cut to fit 60 characters), and what names it by its exact name names
the new one: each recipe's steps (`graph.steps[].who.role` / `.candidates`) and each saved slash
command (`own_commands.role`). Past turns - their agents' role names, a row's or a turn's run
state, the chat's messages - are history: not rewritten. Teams hold their roles by id. A database
with no twins is not written at all.

Where any value read to decide (a recipe's graph, its steps, a step's `who`, a role it names)
cannot be read as the shape expected, nothing is renamed: a doubt never renames, and never stops
the upgrade.
shortcut: a recipe file of a folder's own (`.koloni/recipes`) is no row - one naming a renamed twin
by its old spelling opens the role kept where it reads as it by casefold, else none; rename it there.

Going back renames nothing back.

Revision ID: 0210
Revises: 0209
"""

import json
import unicodedata

import sqlalchemy as sa
from alembic import op

revision = "0210"
# (Written on the k-cand-sohbet branch: re-chained after main's newest at its merge.)
down_revision = "0209"
branch_labels = None
depends_on = None

MAX_NAME = 60


def name_key(name: str) -> str:
    """`app.teams.roles.name_key` as it is at 0.1.12 - a migration does not follow later code."""
    folded = unicodedata.normalize("NFKC", " ".join(name.split()))
    folded = unicodedata.normalize("NFKC", folded.casefold())
    return folded.replace("̇", "").replace("ı", "i")


class Unreadable(Exception):
    """A value read to decide is not the shape expected: `upgrade` then renames nothing."""


def _shaped(value, *shapes: type):
    """`value` if it is one of `shapes`, else `Unreadable`."""
    if not isinstance(value, shapes):
        raise Unreadable
    return value


def _cell(value, *shapes: type):
    """A JSON cell read (the driver may give it as text or already read), one of `shapes`."""
    try:
        return _shaped(json.loads(value) if isinstance(value, str) else value, *shapes)
    except (ValueError, RecursionError) as exc:
        raise Unreadable from exc


def _alike(one: str, other: str) -> bool:
    return one.casefold() == other.casefold() or name_key(one) == name_key(other)


def _groups(roles: list) -> list[list]:
    """The roles in groups whose names read alike (each to each, through any of the group)."""
    groups: list[list] = []
    for role in roles:
        near = [group for group in groups if any(_alike(role.name, one.name) for one in group)]
        for group in near:
            groups.remove(group)
        groups.append([one for group in near for one in group] + [role])
    return [group for group in groups if len(group) > 1]


def _free(name: str, folds: set[str], keys: set[str]) -> str:
    """`name` with the first "(renamed)", "(renamed 2)" … that reads as no name in `folds` /
    `keys`, within `MAX_NAME` characters."""
    for n in range(1, 1000):
        suffix = " (renamed)" if n == 1 else f" (renamed {n})"
        to = name[: MAX_NAME - len(suffix)].rstrip() + suffix
        if to.casefold() not in folds and name_key(to) not in keys:
            return to
    raise RuntimeError(f"no free name for the role {name}")


def _renames(bind) -> dict[str, str]:
    """Each twin's exact name -> its new one."""
    leads = {one for (one,) in bind.execute(sa.text("SELECT lead_role_id FROM teams"))}
    roles = bind.execute(
        sa.text("SELECT id, name, builtin, created_by_agent, created_at, rowid FROM roles")
    ).all()
    folds = {role.name.casefold() for role in roles}
    keys = {name_key(role.name) for role in roles}
    renames = {}
    for group in _groups(roles):
        kept, *others = sorted(
            group,
            key=lambda r: (
                not r.builtin,
                r.id not in leads,
                bool(r.created_by_agent),
                str(r.created_at or ""),
                r.rowid,
            ),
        )
        for role in others:
            to = _free(role.name, folds, keys)
            folds.add(to.casefold())
            keys.add(name_key(to))
            renames[role.name] = to
    return renames


def _who(who, renames: dict[str, str]):
    """A step's `who` with the twins it names by their new names; `who` itself where none."""
    if who is None:
        return who
    _shaped(who, dict)
    now = dict(who)
    for key in ("role", "candidates"):
        if key in who and _shaped(who[key], str) in renames:
            now[key] = renames[who[key]]
    return now if now != who else who


def _graphs(bind, renames: dict[str, str]) -> dict[str, dict]:
    """Each recipe whose steps name a twin -> its graph naming the new one."""
    changed = {}
    for id_, graph in bind.execute(sa.text("SELECT id, graph FROM recipes")).all():
        drawn = _cell(graph, dict)
        steps, now = _shaped(drawn.get("steps"), list), []
        for step in steps:
            who = _shaped(step, dict).get("who")
            to = _who(who, renames)
            now.append(step if to is who else {**step, "who": to})
        if now != steps:
            changed[id_] = {**drawn, "steps": now}
    return changed


def upgrade() -> None:
    bind = op.get_bind()
    renames = _renames(bind)
    if not renames:
        return
    try:
        graphs = _graphs(bind, renames)
    except Unreadable:
        return  # (a doubt never renames: what names a twin would name none)
    for old, new in renames.items():
        bind.execute(
            sa.text("UPDATE roles SET name = :new WHERE name = :old"), {"new": new, "old": old}
        )
        bind.execute(
            sa.text("UPDATE own_commands SET role = :new WHERE role = :old"),
            {"new": new, "old": old},
        )
    for id_, graph in graphs.items():
        bind.execute(
            sa.text("UPDATE recipes SET graph = :graph WHERE id = :id"),
            {"graph": json.dumps(graph), "id": id_},
        )


def downgrade() -> None:
    pass

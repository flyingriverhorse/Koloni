"""KOLONİ no longer guesses a project's test command (0.1.11, slice 3b): it runs the CI lines you
approved, your own command on the project map, or the one the Orchestrator named.

`projects.tests_look` - the Fast-tier model's one look for a test command - is dropped. Each
`projects.tests_found` entry becomes what it now is:
- the root's (".") that you said Always to on its own card (`"always": true` - written only after
  that answer, `FoundMixin._always_kept`) becomes your own command on the project map
  (`test_commands["./"]`), where you set none there ("" - your "no test" - is one);
- every other entry, a sub-folder's with Always too, stays as it was but for `always`: it keeps
  its `from` ("guess", "agent", "look" - KOLONİ's own, which run unasked at night as before - or
  "orchestrator"; none where it had none) and is never your own. No project folder is read here,
  and a key does not keep the spelling the map's part has. Saying Always on its card makes it
  yours on the map. An entry with no command in it is left out.

Going back gives `tests_look` back empty and leaves the entries, and a command moved to the map,
as they are now.

Revision ID: 0201
Revises: 0200
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0201"
# (Written on the k-merdiven branch: re-chained after main's newest at its merge.)
down_revision = "0200"
branch_labels = None
depends_on = None


def _read(text: str | None) -> dict:
    try:
        found = json.loads(text or "{}")
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def now_named(found: dict, yours: dict) -> tuple[dict, dict]:
    """The entries with no `always`, and the map with the root's Always entry moved onto it."""
    named, yours = {}, dict(yours)
    for key, one in found.items():
        command = one.get("command") if isinstance(one, dict) else None
        if not isinstance(command, str):
            continue
        root = key.replace("\\", "/").strip().strip("/") in ("", ".")
        if root and one.get("always") is True and command.strip() and "./" not in yours:
            yours["./"] = command
            continue
        named[key] = {name: value for name, value in one.items() if name != "always"}
    return named, yours


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, tests_found, test_commands FROM projects")).all()
    for pid, found, yours in rows:
        was = _read(yours)
        named, mine = now_named(_read(found), was)
        bind.execute(
            sa.text("UPDATE projects SET tests_found = :found WHERE id = :id"),
            {"found": json.dumps(named), "id": pid},
        )
        if mine != was:  # (the map is written only where a command moved onto it)
            bind.execute(
                sa.text("UPDATE projects SET test_commands = :mine WHERE id = :id"),
                {"mine": json.dumps(mine), "id": pid},
            )
    with op.batch_alter_table("projects") as batch:
        batch.drop_column("tests_look")


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("tests_look", sa.JSON(), nullable=True))

"""Migration 0230 (0.2.1, k-tarif-2): a team's lead whose description is still 0103's words
("Runs its team's stages when the team works beside another team.") gets the one that says it is
who the team's work goes to; one the user wrote keeps theirs. Going back gives the old words back
where the new ones stand. A fresh install's built-in leads come through the chain: they end with
the new words."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

OLD = "Runs its team's stages when the team works beside another team."
# The words 0230 wrote (written out: the code that held them went in 0.2.1).
NEW = (
    "The one to give its team's work to in a chat that chose the team: it runs the team's "
    "recipe, or its stages where there is none."
)
MINE = "Mine: runs the web work, asks me before the UI review."


def _said(db):
    with sqlite3.connect(db) as conn:
        return dict(conn.execute("SELECT name, description FROM roles WHERE kind = 'lead'"))


def test_the_leads_with_0103s_words_get_the_new_ones_and_the_users_keep_theirs(tmp_path):
    db = tmp_path / "l.db"
    cfg = _config(db)
    command.upgrade(cfg, "0229")
    was = _said(db)
    assert was and set(was.values()) == {OLD}, was  # (the built-in teams' leads, as 0103 made them)
    mine = sorted(was)[0]
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE roles SET description = ? WHERE name = ?", (MINE, mine))
    command.upgrade(cfg, "0230")
    now = _said(db)
    assert now == {**dict.fromkeys(was, NEW), mine: MINE}
    command.downgrade(cfg, "0229")
    assert _said(db) == {**was, mine: MINE}

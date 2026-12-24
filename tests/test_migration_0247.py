"""Migration 0247 (0.2.2, k-yerel-ses): Gemini's voice key and settings are deleted, the key from
the file's bytes too; every other flag stays."""

import sqlite3
from contextlib import closing

from alembic import command

from tests.test_migration_0002 import _config

KEY = "gemini-key-that-must-not-stay-behind"


def test_the_gemini_voice_key_and_settings_go(tmp_path):
    db = tmp_path / "koloni.db"
    cfg = _config(db)
    command.upgrade(cfg, "0246")
    with closing(sqlite3.connect(db)) as conn:
        conn.executemany(
            "INSERT INTO flags (name, value) VALUES (?, ?)",
            [
                ("gemini_key", KEY),
                ("gemini_model", "m"),
                ("gemini_voice", "v"),
                ("gemini_style", "s"),
                ("claude_session_key", "stays"),
            ],
        )
        conn.commit()
    assert KEY.encode() in db.read_bytes()

    command.upgrade(cfg, "0247")
    with closing(sqlite3.connect(db)) as conn:
        left = conn.execute("SELECT name, value FROM flags ORDER BY name").fetchall()
    assert ("claude_session_key", "stays") in left
    assert not [name for name, _ in left if name.startswith("gemini")]
    assert not [
        at
        for at in tmp_path.rglob("koloni.db*")
        if at.is_file() and KEY.encode() in at.read_bytes()
    ]

    with closing(sqlite3.connect(db)) as conn:
        assert "by_voice" in [one[1] for one in conn.execute("PRAGMA table_info(questions)")]
    command.downgrade(cfg, "0246")
    with closing(sqlite3.connect(db)) as conn:
        assert "by_voice" not in [one[1] for one in conn.execute("PRAGMA table_info(questions)")]

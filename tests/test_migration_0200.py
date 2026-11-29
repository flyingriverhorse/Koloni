"""Migration 0200 (Settings in one place, slice 2): the settings of How agents work and When
you're asked are the app's - one row, made from the projects' values. Where projects differed,
the protective value wins, minutes the largest, a preference the one the user set - the project
used last where they set different ones; each is written into `merged` with every project's value
before.

The judge on where one project had it off is not stricter there for every line: its watched Full
auto turns put to the judge the lines the list carded (a delete in the project, git's throw-away, a
stop by name, a plain push of the feature branch), whose "fine" runs them with no card -
`tests/test_full_auto_judge_list.py::test_fine_runs_it_unasked` and
`tests/test_push_judge.py::test_a_plain_push_of_the_feature_branch_is_not_refused` pin that; the
say-once box says so (`MergedNote.test.tsx`). On wins all the same: the user's decision."""

import json
import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config

AT = "2026-11-06 10:00:00"
DEFAULTS = {
    "lead_work": "delegates",
    "suggest_tasks": 1,
    "suggest_tier": "fast",
    "full_auto_check": "ask",
    "full_auto_judge": 1,
    "judge_words": 0,
    "judge_risky": "refuse",
    "when_away": "lead",
    "away_minutes": 5,
    "spawn_approval": "auto",
    "disposable_deletes": 0,
    "longest_command": 10,
    "hide_secrets": 1,
    "canary": 1,
}


def _project(conn, pid: str, created_at: str = AT, **values) -> None:
    names = ["id", "name", "root_path", "created_at", *values]
    conn.execute(
        f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
        (pid, pid, f"C:/{pid}", created_at, *values.values()),
    )


def _chat(conn, cid: str, pid: str | None, updated_at: str, archived: bool = False) -> None:
    conn.execute(
        "INSERT INTO conversations (id, project_id, title, created_at, updated_at, archived_at) "
        "VALUES (?, ?, 'c', ?, ?, ?)",
        (cid, pid, AT, updated_at, updated_at if archived else None),
    )


def _upgraded(tmp_path, fill) -> tuple[dict, dict]:
    """The app's row after 0200 over projects `fill(conn)` made at 0199: its values, and
    `merged`."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        fill(conn)
    command.upgrade(cfg, "0200")
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        row = dict(conn.execute("SELECT * FROM app_settings").fetchone())
        assert conn.execute("SELECT count(*) FROM app_settings").fetchone()[0] == 1
    assert row.pop("id") == 1
    assert row.pop("merged_seen_at") is None
    return row, json.loads(row.pop("merged"))


def test_no_project_gives_the_defaults_and_says_nothing(tmp_path):
    assert _upgraded(tmp_path, lambda conn: None) == (DEFAULTS, {})


def test_projects_all_the_same_keep_that_value_and_say_nothing(tmp_path):
    own = {
        "lead_work": "itself",
        "suggest_tasks": 0,
        "suggest_tier": "balanced",
        "full_auto_check": "judge",
        "full_auto_judge": 0,
        "judge_words": 1,
        "judge_risky": "ask",
        "when_away": "waits",
        "away_minutes": 30,
        "spawn_approval": "never",
        "disposable_deletes": 1,
        "longest_command": 45,
        "hide_secrets": 0,
        "canary": 0,
    }

    def fill(conn):
        _project(conn, "a", **own)
        _project(conn, "b", **own)

    assert _upgraded(tmp_path, fill) == (own, {})


@pytest.mark.parametrize(
    ("name", "loose", "strict"),
    [
        ("lead_work", "itself", "delegates"),
        ("lead_work", "decides", "delegates"),
        ("lead_work", "itself", "decides"),
        ("spawn_approval", "never", "always"),
        ("spawn_approval", "auto", "always"),
        ("spawn_approval", "never", "auto"),
        ("when_away", "lead", "waits"),
        ("full_auto_judge", 0, 1),
        ("judge_words", 1, 0),
        ("full_auto_check", "judge", "ask"),
        ("disposable_deletes", 1, 0),
        ("hide_secrets", 0, 1),
        ("canary", 0, 1),
        # (a value not known counts as the strictest)
        ("lead_work", "itself", "x"),
        ("spawn_approval", "never", "maybe"),
        ("when_away", "lead", "nobody"),
        ("full_auto_check", "judge", "?"),
    ],
)
def test_the_protective_value_wins(tmp_path, name, loose, strict):
    def fill(conn):
        _project(conn, "a", **{name: loose})
        _project(conn, "b", **{name: strict})

    values, merged = _upgraded(tmp_path, fill)
    kept = {"x": "delegates", "maybe": "always", "nobody": "waits", "?": "ask"}.get(strict, strict)
    assert values == {**DEFAULTS, name: kept}
    as_json = {0: False, 1: True}
    assert merged == {
        name: {
            "kept": as_json.get(kept, kept) if isinstance(kept, int) else kept,
            "why": "safer",
            "projects": {"a": as_json.get(loose, loose), "b": as_json.get(strict, strict)},
        }
    }


def test_a_box_for_your_words_under_a_judge_that_was_off_counts_as_off(tmp_path):
    """The judge goes on where one project had it off: that project's box did nothing, so the
    words box cannot spread on to it - it is kept off (its delete or push asked before)."""

    def fill(conn):
        _project(conn, "a", full_auto_judge=0, judge_words=1)
        _project(conn, "b", full_auto_judge=1, judge_words=1)

    values, merged = _upgraded(tmp_path, fill)
    assert (values["full_auto_judge"], values["judge_words"]) == (1, 0)
    assert merged == {
        "full_auto_judge": {"kept": True, "why": "safer", "projects": {"a": False, "b": True}},
        "judge_words": {"kept": False, "why": "safer", "projects": {"a": True, "b": True}},
    }


def test_the_largest_minutes_win(tmp_path):
    def fill(conn):
        _project(conn, "a", away_minutes=5, longest_command=45)
        _project(conn, "b", away_minutes=30, longest_command=10)
        # (not a whole number: left out)
        _project(conn, "c", away_minutes="soon", longest_command=10)

    values, merged = _upgraded(tmp_path, fill)
    assert (values["away_minutes"], values["longest_command"]) == (30, 45)
    assert merged == {
        "away_minutes": {"kept": 30, "why": "largest", "projects": {"a": 5, "b": 30, "c": "soon"}},
        "longest_command": {"kept": 45, "why": "largest", "projects": {"a": 45, "b": 10, "c": 10}},
    }


def test_a_set_value_beats_the_default(tmp_path):
    def fill(conn):
        # (b is used last, but keeps the defaults: a's set values win all the same)
        _project(conn, "a", suggest_tasks=0, suggest_tier="balanced", judge_risky="ask")
        _project(conn, "b")
        _chat(conn, "cb", "b", "2026-11-20 10:00:00")
        # (a value not known is the default)
        _project(conn, "c", suggest_tier="cheapest")

    values, merged = _upgraded(tmp_path, fill)
    assert values == {
        **DEFAULTS,
        "suggest_tasks": 0,
        "suggest_tier": "balanced",
        "judge_risky": "ask",
    }
    assert merged == {
        "suggest_tasks": {
            "kept": False,
            "why": "set",
            "projects": {"a": False, "b": True, "c": True},
        },
        "suggest_tier": {
            "kept": "balanced",
            "why": "set",
            "projects": {"a": "balanced", "b": "fast", "c": "cheapest"},
        },
        "judge_risky": {
            "kept": "ask",
            "why": "set",
            "projects": {"a": "ask", "b": "refuse", "c": "refuse"},
        },
    }


def test_the_last_used_project_wins_among_set_values(tmp_path):
    def fill(conn):
        # a: its newest chat is archived - it counts; b: no chat, made after a's last chat;
        # c: the default, used last of all - not a value set
        _project(conn, "a", suggest_tier="strongest")
        _chat(conn, "a1", "a", "2026-11-10 10:00:00")
        _chat(conn, "a2", "a", "2026-11-12 10:00:00", archived=True)
        _project(conn, "b", created_at="2026-11-11 10:00:00", suggest_tier="balanced")
        _project(conn, "c")
        _chat(conn, "c1", "c", "2026-11-28 10:00:00")
        _chat(conn, "plain", None, "2026-11-29 10:00:00")

    values, merged = _upgraded(tmp_path, fill)
    assert values["suggest_tier"] == "strongest"
    assert merged["suggest_tier"] == {
        "kept": "strongest",
        "why": "last used",
        "projects": {"a": "strongest", "b": "balanced", "c": "fast"},
    }


def test_a_tie_in_last_use_goes_to_the_greater_id(tmp_path):
    def fill(conn):
        _project(conn, "a", judge_risky="ask", suggest_tier="balanced")
        _project(conn, "b", judge_risky="ask", suggest_tier="strongest")

    values, merged = _upgraded(tmp_path, fill)
    assert values["suggest_tier"] == "strongest"
    assert merged["suggest_tier"]["why"] == "last used"
    assert "judge_risky" not in merged


def test_the_moved_columns_are_gone(tmp_path):
    _upgraded(tmp_path, lambda conn: _project(conn, "a"))
    with sqlite3.connect(tmp_path / "old.db") as conn:
        projects = {row[1] for row in conn.execute("PRAGMA table_info(projects)")}
        chats = {row[1] for row in conn.execute("PRAGMA table_info(conversations)")}
    assert not projects & set(DEFAULTS)
    assert not chats & {"spawn_approval", "lead_work", "when_away", "away_minutes"}
    # (a chat's sub-agent limits stay until slice 3)
    limits = {"spawn_max_depth", "spawn_max_agents", "spawn_max_parallel", "discussion_budget"}
    assert limits <= chats and limits <= projects


def test_going_back_gives_each_project_its_value_from_before(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        _project(conn, "a", full_auto_judge=0, lead_work="itself", longest_command=45)
        _project(conn, "b", full_auto_judge=1, lead_work="delegates", longest_command=10)
        _chat(conn, "ca", "a", AT)
        _chat(conn, "plain", None, AT)
    command.upgrade(cfg, "0200")
    with sqlite3.connect(db) as conn:
        # Changed since: one setting the projects differed in, one they did not; a project made
        # since; and a key a later migration would add to `merged` - not this one's to undo.
        merged = json.loads(conn.execute("SELECT merged FROM app_settings").fetchone()[0])
        merged["after_change"] = {"kept": "check", "why": "safer", "projects": {"a": "nothing"}}
        conn.execute(
            "UPDATE app_settings SET full_auto_judge = 0, canary = 0, merged = ?",
            (json.dumps(merged),),
        )
        _project(conn, "c")
    command.downgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT id, full_auto_judge, lead_work, longest_command, canary, after_change "
            "FROM projects ORDER BY id"
        ).fetchall() == [
            ("a", 0, "itself", 45, 0, "check"),
            ("b", 1, "delegates", 10, 0, "check"),
            ("c", 0, "delegates", 45, 0, "check"),
        ]
        assert conn.execute(
            "SELECT id, spawn_approval, lead_work, when_away, away_minutes FROM conversations "
            "ORDER BY id"
        ).fetchall() == [("ca", "auto", "delegates", "waits", 10)] + [
            ("plain", "auto", "delegates", "waits", 10)
        ]
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
        assert "app_settings" not in tables
    # ... and up again: the projects' values as they are now, merged once more.
    command.upgrade(cfg, "0200")
    with sqlite3.connect(db) as conn:
        row = conn.execute("SELECT full_auto_judge, lead_work, merged FROM app_settings").fetchone()
    assert row[:2] == (1, "delegates")
    assert json.loads(row[2])["full_auto_judge"]["projects"] == {"a": False, "b": True, "c": False}


def test_a_value_that_reads_the_same_merged_but_differs_as_kept_is_recorded_and_given_back(
    tmp_path,
):
    """A box under a judge that was off reads as off: beside a project whose box is off, both
    merge to off - but A's own tick is still recorded, so going back gives it back; a value not
    known beside a known one, the same."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        _project(conn, "a", full_auto_judge=0, judge_words=1, lead_work="x")
        _project(conn, "b", full_auto_judge=1, judge_words=0, lead_work="delegates")
    command.upgrade(cfg, "0200")
    with sqlite3.connect(db) as conn:
        row = conn.execute("SELECT judge_words, lead_work, merged FROM app_settings").fetchone()
    merged = json.loads(row[2])
    assert row[:2] == (0, "delegates")
    assert merged["judge_words"] == {
        "kept": False,
        "why": "safer",
        "projects": {"a": True, "b": False},
    }
    assert merged["lead_work"] == {
        "kept": "delegates",
        "why": "safer",
        "projects": {"a": "x", "b": "delegates"},
    }
    command.downgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT id, full_auto_judge, judge_words, lead_work FROM projects ORDER BY id"
        ).fetchall() == [("a", 0, 1, "x"), ("b", 1, 0, "delegates")]

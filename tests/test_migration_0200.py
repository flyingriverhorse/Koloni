"""Migration 0200 (Settings in one place, slice 2): the settings of How agents work and When
you're asked are the app's - one row, made from the projects' values. Where projects differed,
the protective value wins, minutes the largest, a preference the one the user set - the project
used last where they set different ones; each is written into `merged` with every project's value
before.

The judge on where one project had it off is not stricter there for every line: its watched Full
auto turns put to the judge the lines the list carded (a delete in the project, git's throw-away, a
stop by name, a plain push of the feature branch), whose "fine" runs them with no card -
`tests/test_full_auto_judge_list.py::test_fine_runs_it_unasked` and
`tests/test_push_judge.py::test_fine_pushes_the_feature_branch_unasked` pin that; the upgrade
notes say so (`docs/reference/upgrade-notes.md`). On wins all the same: the user's decision."""

import json
import shutil
import sqlite3
import sys
import traceback
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.settings_models import app_settings
from app.shapes.schemas_settings import AppSettingsOut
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


_AT_0199: dict[str, Path] = {}  # (`_built`'s)


@pytest.fixture(autouse=True, scope="module")
def _built(tmp_path_factory):
    """One database at 0199 for the module, copied for each test: 199 migrations in each of 65
    tests ran a Windows CI part past its 45 minutes (a fresh migration takes ~60 s there)."""
    db = tmp_path_factory.mktemp("at_0199") / "old.db"
    command.upgrade(_config(db), "0199")
    _AT_0199["db"] = db


def _upgraded(tmp_path, fill) -> tuple[dict, dict]:
    """The app's row after 0200 over projects `fill(conn)` made at 0199: its values, and
    `merged`."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    shutil.copyfile(_AT_0199["db"], db)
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
    shutil.copyfile(_AT_0199["db"], db)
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
    shutil.copyfile(_AT_0199["db"], db)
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


# --- what the reviews found (security and correctness, 29 Nov) ---------------------------------

STRICTEST = {"full_auto_judge": 1, "judge_words": 0, "disposable_deletes": 0, "hide_secrets": 1}


@pytest.mark.parametrize("name", STRICTEST)
@pytest.mark.parametrize("garbage", [2, 2.5, b"\x00\x01"], ids=["2", "real", "blob"])
def test_garbage_in_a_protective_switch_counts_as_the_strictest(tmp_path, name, garbage):
    """2, a real or a BLOB in a boolean column is no value known: the strictest - beside a project
    with the loose one too. The BLOB, which `merged` cannot keep, is not recorded (going back
    gives that project the app's value); never a failed upgrade."""
    loose = 1 - STRICTEST[name]

    def fill(conn):
        _project(conn, "a", **{name: garbage})
        _project(conn, "b", **{name: loose})

    values, merged = _upgraded(tmp_path, fill)
    assert values == {**DEFAULTS, name: STRICTEST[name]}
    recorded = {"b": bool(loose)} | ({} if isinstance(garbage, bytes) else {"a": garbage})
    assert merged[name] == {"kept": bool(STRICTEST[name]), "why": "safer", "projects": recorded}


@pytest.mark.parametrize(
    ("name", "three", "kept"),
    [
        ("lead_work", ("decides", "itself", "decides"), "decides"),
        ("lead_work", ("itself", "delegates", "decides"), "delegates"),
        ("spawn_approval", ("auto", "never", "auto"), "auto"),
        ("spawn_approval", ("never", "always", "auto"), "always"),
        ("when_away", ("lead", "waits", "lead"), "waits"),
        ("full_auto_check", ("judge", "ask", "judge"), "ask"),
        ("full_auto_judge", (0, 1, 0), 1),
        ("judge_words", (1, 0, 1), 0),
        ("disposable_deletes", (1, 1, 0), 0),
        ("hide_secrets", (0, 1, 0), 1),
        ("canary", (0, 0, 1), 1),
    ],
)
def test_of_three_projects_the_protective_value_wins_wherever_it_is(tmp_path, name, three, kept):
    """Not the first, the last nor the one used last: the strictest of all of them."""

    def fill(conn):
        for pid, value in zip("abc", three, strict=True):
            _project(conn, pid, **{name: value})
        # (the loosest used last: it makes no difference to a protective setting)
        _chat(conn, "ca", "a", "2026-11-28 10:00:00")

    values, merged = _upgraded(tmp_path, fill)
    assert values == {**DEFAULTS, name: kept}
    as_json = {0: False, 1: True} if name in STRICTEST or name == "canary" else {}
    assert merged[name] == {
        "kept": as_json.get(kept, kept),
        "why": "safer",
        "projects": {
            pid: as_json.get(value, value) for pid, value in zip("abc", three, strict=True)
        },
    }


def test_a_box_on_under_a_judge_on_beside_a_box_off_under_a_judge_off_is_off(tmp_path):
    """The judge goes on everywhere; the box for your words was off in B: off for all (B's delete
    or push asked before), and each gets its own back on the way down."""

    def fill(conn):
        _project(conn, "a", full_auto_judge=1, judge_words=1)
        _project(conn, "b", full_auto_judge=0, judge_words=0)
        _project(conn, "c", full_auto_judge=1, judge_words=1)

    values, merged = _upgraded(tmp_path, fill)
    assert (values["full_auto_judge"], values["judge_words"]) == (1, 0)
    assert merged["judge_words"] == {
        "kept": False,
        "why": "safer",
        "projects": {"a": True, "b": False, "c": True},
    }
    command.downgrade(_config(tmp_path / "old.db"), "0199")
    with sqlite3.connect(tmp_path / "old.db") as conn:
        assert conn.execute(
            "SELECT id, full_auto_judge, judge_words FROM projects ORDER BY id"
        ).fetchall() == [("a", 1, 1), ("b", 0, 0), ("c", 1, 1)]


def test_minutes_outside_the_apis_range_are_clamped_before_the_largest_is_taken(tmp_path):
    """10**18 minutes would be every project's: the API's most (a day; an hour) is; a value under
    its least is its least. Each project's own is recorded for going back."""

    def fill(conn):
        _project(conn, "a", away_minutes=10**18, longest_command=-3)
        _project(conn, "b", away_minutes=-3, longest_command=10**18)

    values, merged = _upgraded(tmp_path, fill)
    assert (values["away_minutes"], values["longest_command"]) == (1440, 60)
    assert merged["away_minutes"]["projects"] == {"a": 10**18, "b": -3}
    alone = tmp_path / "alone"
    alone.mkdir()
    values, _merged = _upgraded(alone, lambda conn: _project(conn, "a", away_minutes=-3))
    assert values["away_minutes"] == 0


def test_a_project_deleted_between_the_upgrade_and_going_back_is_passed_over(tmp_path):
    db = tmp_path / "old.db"
    _upgraded(
        tmp_path,
        lambda conn: (_project(conn, "a", lead_work="itself"), _project(conn, "b")),
    )
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM projects WHERE id = 'b'")
    command.downgrade(_config(db), "0199")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id, lead_work FROM projects").fetchall() == [("a", "itself")]


def in_0200(real):
    """`real` failing where 0200 calls it - an older migration calls it too, as it is loaded."""

    def boom(*args, **kwargs):
        if sys._getframe(1).f_code.co_filename.endswith("0200_app_settings.py"):
            raise RuntimeError("half way")
        return real(*args, **kwargs)

    return boom


def test_a_failure_while_merging_changes_nothing_and_the_upgrade_runs_again(tmp_path, monkeypatch):
    """Everything is read and merged before the first change: SQLite's CREATE TABLE is not undone
    when what follows it fails, and a retry would find app_settings there."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    shutil.copyfile(_AT_0199["db"], db)
    with sqlite3.connect(db) as conn:
        _project(conn, "a", lead_work="itself")
        _project(conn, "b")

    with monkeypatch.context() as patched:
        patched.setattr(json, "dumps", in_0200(json.dumps))
        with pytest.raises(RuntimeError, match="half way") as failed:
            command.upgrade(cfg, "0200")
    assert "0200_app_settings" in "".join(traceback.format_tb(failed.tb))
    with sqlite3.connect(db) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
        assert "app_settings" not in tables
        assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [("0199",)]
    command.upgrade(cfg, "0200")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT lead_work FROM app_settings").fetchall() == [("delegates",)]


GARBLED = {
    "not json": ("merged", "{not json"),
    "null": ("merged", "null"),
    "a list": ("merged", "[1, 2]"),
    "an entry a string": ("merged", '{"lead_work": "itself"}'),
    "projects a list": ("merged", '{"lead_work": {"projects": ["a"]}}'),
    "a null value": ("merged", '{"lead_work": {"projects": {"a": null}}}'),
    "a list value": ("merged", '{"lead_work": {"projects": {"a": ["itself"]}}}'),
    "two rows": ("row", None),
}


@pytest.mark.parametrize("garbled", GARBLED)
def test_going_back_passes_over_what_is_not_as_written_and_runs_again(tmp_path, garbled):
    """Read before the columns come back: what of `merged` is not as 0200 wrote it is passed over
    (that project gets the app's value now), a second row is not the app's - never a raise after
    the chat's columns are back, which a retry would find there ("duplicate column name")."""
    db = tmp_path / "old.db"
    _upgraded(
        tmp_path,
        lambda conn: (_project(conn, "a", lead_work="itself"), _project(conn, "b")),
    )
    what, merged = GARBLED[garbled]
    with sqlite3.connect(db) as conn:
        if what == "merged":
            conn.execute("UPDATE app_settings SET merged = ?", (merged,))
        else:
            conn.execute("INSERT INTO app_settings (id, lead_work) VALUES (2, 'itself')")
    cfg = _config(db)
    command.downgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        own = "itself" if what == "row" else "delegates"
        assert conn.execute("SELECT id, lead_work FROM projects ORDER BY id").fetchall() == [
            ("a", own),
            ("b", "delegates"),
        ]
    command.upgrade(cfg, "0200")
    command.downgrade(cfg, "0199")


def test_a_failure_reading_merged_changes_nothing_and_going_back_runs_again(tmp_path, monkeypatch):
    db = tmp_path / "old.db"
    _upgraded(tmp_path, lambda conn: _project(conn, "a", lead_work="itself"))

    cfg = _config(db)
    with monkeypatch.context() as patched:
        patched.setattr(json, "loads", in_0200(json.loads))
        with pytest.raises(RuntimeError, match="half way"):
            command.downgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        chats = {row[1] for row in conn.execute("PRAGMA table_info(conversations)")}
        assert not chats & {"spawn_approval", "lead_work", "when_away", "away_minutes"}
    command.downgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT lead_work FROM projects").fetchall() == [("itself",)]


def test_a_chat_with_no_folders_own_values_are_dropped_and_come_back_at_the_defaults(tmp_path):
    """At 0199 a chat with no folder could hold its own four through the API (`settings_of` read
    them): they leave with the columns - the app's row is the projects' alone - and going back
    gives the old defaults, not what it held."""
    db = tmp_path / "old.db"

    def fill(conn):
        _project(conn, "a")
        _chat(conn, "plain", None, AT)
        conn.execute(
            "UPDATE conversations SET spawn_approval = 'never', lead_work = 'itself', "
            "when_away = 'lead', away_minutes = 0 WHERE id = 'plain'"
        )

    values, merged = _upgraded(tmp_path, fill)
    assert (values, merged) == (DEFAULTS, {})
    command.downgrade(_config(db), "0199")
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT spawn_approval, lead_work, when_away, away_minutes FROM conversations"
        ).fetchall() == [("auto", "delegates", "waits", 10)]


def test_the_apps_answer_is_made_over_a_row_of_odd_values(tmp_path):
    """`GET /api/settings`'s answer (`AppSettingsOut`, as the route makes it) over what 0200
    recorded of odd values: a real, a word in a switch, minutes past the API's range."""

    def fill(conn):
        _project(conn, "a", full_auto_judge=2.5, hide_secrets="yes", away_minutes=10**18)
        _project(conn, "b", full_auto_judge=0, hide_secrets=0, away_minutes=5)

    _, merged = _upgraded(tmp_path, fill)
    # (read at head: the model has the columns of the migrations after 0200 too)
    command.upgrade(_config(tmp_path / "old.db"), "head")
    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    try:
        with Session(engine) as session:
            out = AppSettingsOut.model_validate(app_settings(session)).model_dump(mode="json")
    finally:
        engine.dispose()
    # (hide_secrets went with 0242)
    assert (out["full_auto_judge"], out["away_minutes"]) == (True, 1440)
    # (what 0200 recorded of them, as read: the column, for going back)
    assert merged["full_auto_judge"]["projects"] == {"a": 2.5, "b": False}
    assert merged["hide_secrets"]["projects"] == {"a": "yes", "b": False}
    assert merged["away_minutes"]["projects"] == {"a": 10**18, "b": 5}

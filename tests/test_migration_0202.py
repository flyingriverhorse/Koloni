"""Migration 0202 (Settings in one place, slice 3): When the work is done, Limits and money, Memory
and web and Notifications are the app's - merged from the projects' values into the one row. A
protective setting takes the protective value, a limit the smallest set, the monthly budget and the
agents at work the projects' set values added up (they count all of KOLONİ now), a preference the
one the user set - the project used last where they set different ones. What differed is written
into `merged` for going back, which gives each project its own value from before."""

import json
import math
import shutil
import sqlite3
import sys
import traceback
from pathlib import Path

import pytest
from alembic import command

from tests.test_migration_0002 import _config

AT = "2026-11-06 10:00:00"
# The app's 20 as 0202 writes them where there is no project (SQLite's 0 / 1 for a switch).
DEFAULTS = {
    "after_change": "check",
    "fix_rounds": None,
    "stronger_model": 1,
    "git_commit": 0,
    "check_kinds": {},
    "monthly_budget": None,
    "turn_token_limit": None,
    "max_agents": None,
    "spawn_max_parallel": 2,
    "spawn_max_depth": 2,
    "spawn_max_agents": 6,
    "discussion_budget": None,
    "auto_notes": 0,
    "search_url": None,
    "search_order": "builtin",
    "search_agy": 0,
    "notify_desktop": 0,
    "day_note_at": None,
    "finish_tests": None,
    "budget_told": None,
}


def _project(conn, pid: str, created_at: str = AT, **values) -> None:
    names = ["id", "name", "root_path", "created_at", *values]
    conn.execute(
        f"INSERT INTO projects ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
        (pid, pid, f"C:/{pid}", created_at, *values.values()),
    )


def _chat(conn, cid: str, pid: str | None, updated_at: str) -> None:
    conn.execute(
        "INSERT INTO conversations (id, project_id, title, created_at, updated_at) "
        "VALUES (?, ?, 'c', ?, ?)",
        (cid, pid, AT, updated_at),
    )


def _app(db) -> tuple[dict, dict]:
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        row = dict(conn.execute("SELECT * FROM app_settings").fetchone())
    row["check_kinds"] = json.loads(row["check_kinds"])
    merged = json.loads(row.pop("merged"))
    return {name: row[name] for name in DEFAULTS}, merged


_AT_0201: dict[str, Path] = {}  # (`_built`'s)


@pytest.fixture(autouse=True, scope="module")
def _built(tmp_path_factory):
    """One database at 0201 for the module, copied for each test (`_upgraded`): 201 migrations in
    each of 97 tests ran a Windows CI part past its 45 minutes (a fresh migration takes ~60 s there)."""
    db = tmp_path_factory.mktemp("at_0201") / "old.db"
    command.upgrade(_config(db), "0201")
    _AT_0201["db"] = db


def _upgraded(tmp_path, fill, merged_before: str | None = None) -> tuple[dict, dict]:
    """The app's 20 after 0202 over projects `fill(conn)` made at 0201, and `merged` less 0200's
    entries (none where the projects agreed in 0200's settings)."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    shutil.copyfile(_AT_0201["db"], db)
    with sqlite3.connect(db) as conn:
        fill(conn)
        if merged_before is not None:
            conn.execute("UPDATE app_settings SET merged = ?", (merged_before,))
    command.upgrade(cfg, "0202")
    return _app(db)


def _two(name: str, a, b, **more):
    def fill(conn):
        _project(conn, "a", **{name: a}, **more)
        _project(conn, "b", **{name: b}, **more)

    return fill


def test_no_project_keeps_the_defaults_and_records_nothing(tmp_path):
    assert _upgraded(tmp_path, lambda conn: None) == (DEFAULTS, {})


def test_projects_all_the_same_keep_that_value(tmp_path):
    """Recorded only for the two sums: going back must give each project its own, not the sum."""
    own = {
        "after_change": "tests",
        "fix_rounds": 3,
        "stronger_model": 0,
        "git_commit": 1,
        "check_kinds": {"docs": False, "ui": True},
        "monthly_budget": 7.5,
        "turn_token_limit": 5000,
        "max_agents": 3,
        "spawn_max_parallel": 4,
        "spawn_max_depth": 3,
        "spawn_max_agents": 10,
        "discussion_budget": 9000,
        "auto_notes": 1,
        "search_url": "http://127.0.0.1:8888/search",
        "search_order": "cli",
        "search_agy": 1,
        "notify_desktop": 1,
        "day_note_at": "18:30",
        "finish_tests": 0,
    }

    def fill(conn):
        for pid in "ab":
            _project(conn, pid, **{**own, "check_kinds": json.dumps(own["check_kinds"])})

    values, merged = _upgraded(tmp_path, fill)
    assert values == {**DEFAULTS, **own, "monthly_budget": 15.0, "max_agents": 6}
    assert merged == {
        "monthly_budget": {"kept": 15.0, "why": "added up", "projects": {"a": 7.5, "b": 7.5}},
        "max_agents": {"kept": 6, "why": "added up", "projects": {"a": 3, "b": 3}},
    }


@pytest.mark.parametrize(
    ("three", "kept"),
    [
        (("check", "tests", "nothing"), "check"),
        (("nothing", "tests", "nothing"), "tests"),
        (("nothing", "nothing", "x"), "check"),  # (a value not known: the strictest)
    ],
)
def test_test_and_review_wins(tmp_path, three, kept):
    def fill(conn):
        for pid, value in zip("abc", three, strict=True):
            _project(conn, pid, after_change=value)
        _chat(conn, "c1", "c", "2026-11-28 10:00:00")  # (used last: no matter here)

    values, merged = _upgraded(tmp_path, fill)
    assert values == {**DEFAULTS, "after_change": kept}
    assert merged["after_change"] == {
        "kept": kept,
        "why": "safer",
        "projects": dict(zip("abc", three, strict=True)),
    }


@pytest.mark.parametrize(
    ("both", "kept"), [((1, 1), 1), ((1, 0), 0), ((0, 0), 0), ((1, "yes"), 0), ((1, 2), 0)]
)
def test_agy_search_is_on_only_where_every_project_had_it(tmp_path, both, kept):
    values, _merged = _upgraded(tmp_path, _two("search_agy", *both))
    assert values["search_agy"] == kept


def test_a_kind_on_in_any_project_is_on(tmp_path):
    """Pages ticked in one project is on; a kind off in one project but on (by default) in another
    is on; a switch that is not true or false is read as the old reader read it, by its truth (1
    and "yes" on: A test for the change is on); text that is not JSON, or a list, reads as each
    kind's default."""

    def fill(conn):
        _project(conn, "a", check_kinds=json.dumps({"ui": True, "docs": False, "slides": False}))
        _project(conn, "b", check_kinds=json.dumps({"docs": True, "slides": False, "test": 1}))
        _project(conn, "c", check_kinds="{not json")
        _project(conn, "d", check_kinds="[1]")
        _project(conn, "e", check_kinds=json.dumps({"slides": False, "test": "yes"}))

    values, merged = _upgraded(tmp_path, fill)
    # (slides: c and d read as its default - on)
    assert values["check_kinds"] == {"ui": True, "test": True}
    assert merged["check_kinds"]["kept"] == {"ui": True, "test": True}
    # (each switch kept as what it meant; what could not be read is not recorded: going back
    # gives those the app's value)
    assert merged["check_kinds"]["projects"] == {
        "a": {"ui": True, "docs": False, "slides": False},
        "b": {"docs": True, "slides": False, "test": True},
        "e": {"slides": False, "test": True},
    }


@pytest.mark.parametrize(("switch", "on"), [(1, True), ("yes", True), (0, False), (None, False)])
def test_a_switch_is_read_by_its_truth_and_goes_back_as_it_meant(tmp_path, switch, on):
    """`{"ui": 1}` checked pages for the old reader (`kinds.get(kind, default)`, by its truth);
    `{"docs": null}` did not check docs: kept so, and so again in that project going back."""
    db = tmp_path / "old.db"
    stored = json.dumps({"ui": switch, "docs": switch})
    values, merged = _upgraded(tmp_path, _two("check_kinds", stored, json.dumps({})))
    assert values["check_kinds"] == ({"ui": True} if on else {})
    assert merged["check_kinds"]["projects"]["a"] == {"ui": on, "docs": on}
    command.downgrade(_config(db), "0201")
    with sqlite3.connect(db) as conn:
        back = conn.execute("SELECT check_kinds FROM projects WHERE id = 'a'").fetchone()[0]
    assert json.loads(back) == {"ui": on, "docs": on}


def test_a_kind_off_in_every_project_stays_off(tmp_path):
    def fill(conn):
        _project(conn, "a", check_kinds=json.dumps({"slides": False, "test": True}))
        _project(conn, "b", check_kinds=json.dumps({"slides": False, "test": True}))

    values, merged = _upgraded(tmp_path, fill)
    assert values["check_kinds"] == {"slides": False, "test": True}
    assert merged == {}


def test_the_smallest_set_limit_wins(tmp_path):
    def fill(conn):
        _project(conn, "a", turn_token_limit=5000, discussion_budget=None, spawn_max_parallel=2)
        _project(conn, "b", turn_token_limit=None, discussion_budget=9000, spawn_max_depth=3)
        _project(conn, "c", turn_token_limit=8000, discussion_budget=12000, spawn_max_agents=4)
        _chat(conn, "c1", "c", "2026-11-28 10:00:00")  # (used last: no matter here)

    values, merged = _upgraded(tmp_path, fill)
    assert {name: values[name] for name in ("turn_token_limit", "discussion_budget")} == {
        "turn_token_limit": 5000,
        "discussion_budget": 9000,
    }
    assert (values["spawn_max_parallel"], values["spawn_max_depth"]) == (2, 2)
    assert values["spawn_max_agents"] == 4
    assert merged["turn_token_limit"] == {
        "kept": 5000,
        "why": "smallest",
        "projects": {"a": 5000, "b": None, "c": 8000},
    }
    assert merged["spawn_max_agents"]["projects"] == {"a": 6, "b": 6, "c": 4}
    assert "spawn_max_parallel" not in merged


def test_no_limit_set_anywhere_is_no_limit(tmp_path):
    values, merged = _upgraded(tmp_path, _two("turn_token_limit", None, None))
    assert (values, merged) == (DEFAULTS, {})


def test_budgets_and_agent_limits_are_added_up(tmp_path):
    def fill(conn):
        _project(conn, "a", monthly_budget=25.0, max_agents=3)
        _project(conn, "b", monthly_budget=10.0, max_agents=5)
        _project(conn, "c")

    values, merged = _upgraded(tmp_path, fill)
    assert (values["monthly_budget"], values["max_agents"]) == (35.0, 8)
    assert merged["monthly_budget"] == {
        "kept": 35.0,
        "why": "added up",
        "projects": {"a": 25.0, "b": 10.0, "c": None},
    }
    assert merged["max_agents"] == {
        "kept": 8,
        "why": "added up",
        "projects": {"a": 3, "b": 5, "c": None},
    }


def test_the_sum_is_rounded_as_spend_is(tmp_path):
    values, _merged = _upgraded(tmp_path, _two("monthly_budget", 0.1, 0.2))
    assert values["monthly_budget"] == 0.3
    # A sum that rounds to 0 is kept as it is: 0 would be no budget at all.
    tiny = tmp_path / "tiny"
    tiny.mkdir()
    values, _merged = _upgraded(tiny, _two("monthly_budget", 1e-7, 2e-7))
    assert values["monthly_budget"] == pytest.approx(3e-7)


@pytest.mark.parametrize("garbage", [0, -1, 0.0, "x", b"\x00\x01", math.nan, math.inf])
def test_a_budget_of_zero_or_garbage_is_left_out(tmp_path, garbage):
    """A stored 0 never held anything back (its share was None); a word, a BLOB, a real that is not
    finite are no budget - beside 10 the sum is 10, alone there is none. Never a failed upgrade."""
    values, merged = _upgraded(tmp_path, _two("monthly_budget", garbage, 10.0))
    assert values["monthly_budget"] == 10.0
    recorded = merged["monthly_budget"]["projects"]
    assert recorded["b"] == 10.0
    alone = tmp_path / "alone"
    alone.mkdir()
    values, _merged = _upgraded(alone, lambda conn: _project(conn, "a", monthly_budget=garbage))
    assert values["monthly_budget"] is None


@pytest.mark.parametrize(("stored", "total"), [(0, 4), ("x", 4), (-3, 5), (0.5, 5), (2.5, 6)])
def test_an_agent_limit_of_zero_or_garbage_is_left_out_one_below_the_range_is_one(
    tmp_path, stored, total
):
    """0 let anyone in (`not here`), a word was no limit; -3 let nobody in and 0.5 one at most - the
    least the app can say is 1; 2.5 let 3 in - floored, 2. Beside 4: added up."""
    values, _merged = _upgraded(tmp_path, _two("max_agents", stored, 4))
    assert values["max_agents"] == total


@pytest.mark.parametrize(
    ("name", "stored", "kept"),
    [
        # (0 was no limit: `if limit and used > limit`; a negative one stopped every turn.)
        ("turn_token_limit", 0, None),
        ("turn_token_limit", -5, 1),
        ("turn_token_limit", 0.5, 1),
        ("turn_token_limit", 2500.7, 2500),
        ("turn_token_limit", math.inf, 2**53),
        ("turn_token_limit", -math.inf, 1),
        # (0 stopped a discussion at once, opened no sub-agent, let none work at once.)
        ("discussion_budget", -1, 1),
        ("discussion_budget", 99.9, 99),
        ("spawn_max_parallel", 0, 1),
        ("spawn_max_parallel", 2.5, 2),
        ("spawn_max_depth", 1.5, 1),
        ("spawn_max_agents", 3.9, 3),
        ("max_agents", 0, None),
        ("max_agents", -3, 1),
    ],
)
def test_a_limit_below_the_range_is_its_least_and_a_fraction_is_floored(
    tmp_path, name, stored, kept
):
    """What the old readers held back is held back at least as much: below the API's range, its
    low end; a fraction, floored; only a 0 that held nothing back is no limit."""
    values, _merged = _upgraded(tmp_path, lambda conn: _project(conn, "a", **{name: stored}))
    assert values[name] == (DEFAULTS[name] if kept is None else kept)


def test_the_agent_sum_is_clamped_to_1000(tmp_path):
    values, merged = _upgraded(tmp_path, _two("max_agents", 900, 10**9))
    assert values["max_agents"] == 1000
    assert merged["max_agents"]["projects"] == {"a": 900, "b": 10**9}


def test_a_budget_past_the_apis_most_is_clamped(tmp_path):
    values, _merged = _upgraded(tmp_path, _two("monthly_budget", 1e300, 1e300))
    assert values["monthly_budget"] == 2.0**53


def test_equal_budgets_are_recorded(tmp_path):
    """10 and 10 is 20 for all of KOLONİ - and going back gives 10 and 10, not 20 and 20."""
    db = tmp_path / "old.db"
    values, merged = _upgraded(tmp_path, _two("monthly_budget", 10.0, 10.0))
    assert values["monthly_budget"] == 20.0
    assert merged["monthly_budget"]["projects"] == {"a": 10.0, "b": 10.0}
    command.downgrade(_config(db), "0201")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id, monthly_budget FROM projects ORDER BY id").fetchall() == [
            ("a", 10.0),
            ("b", 10.0),
        ]


def test_one_project_with_a_budget_is_recorded(tmp_path):
    """Its meaning changed (chats with no folder count now): recorded although nothing differed."""
    values, merged = _upgraded(tmp_path, lambda conn: _project(conn, "a", monthly_budget=10.0))
    assert values["monthly_budget"] == 10.0
    assert merged == {
        "monthly_budget": {"kept": 10.0, "why": "added up", "projects": {"a": 10.0}},
    }


PREFERRED = {
    "fix_rounds": 3,
    "stronger_model": 0,
    "git_commit": 1,
    "auto_notes": 1,
    "search_url": "http://127.0.0.1:8888/search",
    "search_order": "cli",
    "notify_desktop": 1,
}


@pytest.mark.parametrize(("name", "value"), PREFERRED.items())
def test_a_set_preference_beats_the_default(tmp_path, name, value):
    def fill(conn):
        _project(conn, "a", **{name: value})
        _project(conn, "b")
        _chat(conn, "cb", "b", "2026-11-20 10:00:00")  # (b used last, but keeps the default)

    values, merged = _upgraded(tmp_path, fill)
    assert values == {**DEFAULTS, name: value}
    assert merged[name]["why"] == "set"
    assert merged[name]["kept"] == ({0: False, 1: True}.get(value, value))


@pytest.mark.parametrize(
    ("name", "a", "b"),
    [
        ("fix_rounds", 3, 7),
        ("search_url", "http://127.0.0.1:1/s", "http://127.0.0.1:2/s"),
        ("day_note_at", "08:00", "19:30"),
    ],
)
def test_the_last_used_project_wins(tmp_path, name, a, b):
    def fill(conn):
        _project(conn, "a", notify_desktop=1, **{name: a})
        _project(conn, "b", created_at="2026-11-11 10:00:00", notify_desktop=1, **{name: b})
        _chat(conn, "ca", "a", "2026-11-12 10:00:00")
        _chat(conn, "plain", None, "2026-11-29 10:00:00")  # (a plain chat is no project's)

    values, merged = _upgraded(tmp_path, fill)
    assert values[name] == a
    assert merged[name] == {"kept": a, "why": "last used", "projects": {"a": a, "b": b}}


@pytest.mark.parametrize(
    ("name", "garbage", "other"),
    [
        ("search_url", "ftp://x/", None),
        ("search_url", "http://user:pw@h/", None),
        ("search_url", " ", None),
        ("day_note_at", "25:00", None),
        ("fix_rounds", "x", None),
        ("search_order", "google", "builtin"),
        ("auto_notes", 2, 0),
    ],
)
def test_a_preference_not_known_is_the_default(tmp_path, name, garbage, other):
    values, merged = _upgraded(tmp_path, _two(name, garbage, other))
    assert values[name] == DEFAULTS[name]
    assert merged[name]["projects"]["a"] == garbage


def test_a_day_summary_with_nowhere_to_send_is_dropped(tmp_path):
    """A set time beats none; but with the desktop off everywhere there is nowhere to send it: the
    API's own 422 rule holds the app's row too. Recorded, so each gets its own back."""
    values, merged = _upgraded(tmp_path, _two("day_note_at", "18:00", None))
    assert (values["day_note_at"], values["notify_desktop"]) == (None, 0)
    assert merged["day_note_at"]["projects"] == {"a": "18:00", "b": None}


def test_a_project_with_no_summary_forgets_the_day_it_last_sent_one(tmp_path):
    """b had none: the day it last sent one (months ago, when it had a time) would make the clock
    send it an old day once."""

    def fill(conn):
        _project(conn, "a", notify_desktop=1, day_note_at="18:00", day_note_sent="2026-11-05")
        _project(conn, "b", day_note_sent="2026-06-01")

    values, _merged = _upgraded(tmp_path, fill)
    assert (values["day_note_at"], values["notify_desktop"]) == ("18:00", 1)
    with sqlite3.connect(tmp_path / "old.db") as conn:
        assert conn.execute("SELECT id, day_note_sent FROM projects ORDER BY id").fetchall() == [
            ("a", "2026-11-05"),
            ("b", None),
        ]


def test_finish_tests_and_budget_told(tmp_path):
    def fill(conn):
        _project(conn, "a", finish_tests=0, after_change="nothing", budget_told="2026-11")
        _project(conn, "b", finish_tests=0, after_change="nothing", budget_told="2026-11")

    values, merged = _upgraded(tmp_path, fill)
    # (False where every project had it False; the month told forgotten: told once more of the sum)
    assert (values["finish_tests"], values["budget_told"]) == (0, None)
    assert merged["budget_told"]["projects"] == {"a": "2026-11", "b": "2026-11"}
    other = tmp_path / "other"
    other.mkdir()
    values, _merged = _upgraded(other, _two("finish_tests", 0, None))
    assert values["finish_tests"] is None


def test_numbers_are_clamped_to_the_apis_ranges(tmp_path):
    def fill(conn):
        _project(
            conn,
            "a",
            spawn_max_parallel=99,
            spawn_max_depth=0,
            spawn_max_agents=-5,
            discussion_budget=0,
            turn_token_limit=10**18,
            fix_rounds=50,
        )

    values, merged = _upgraded(tmp_path, fill)
    assert {
        name: values[name]
        for name in (
            "spawn_max_parallel",
            "spawn_max_depth",
            "spawn_max_agents",
            "discussion_budget",
            "turn_token_limit",
            "fix_rounds",
        )
    } == {
        "spawn_max_parallel": 32,
        "spawn_max_depth": 1,
        "spawn_max_agents": 1,
        "discussion_budget": 1,
        "turn_token_limit": 2**53,
        "fix_rounds": 10,
    }
    assert merged["turn_token_limit"]["projects"] == {"a": 10**18}


def test_merged_keeps_0200s_entries_and_adds_its_own(tmp_path):
    earlier = {"lead_work": {"kept": "delegates", "why": "safer", "projects": {"a": "itself"}}}
    values, merged = _upgraded(
        tmp_path, _two("git_commit", 1, 0), merged_before=json.dumps(earlier)
    )
    assert merged == {
        **earlier,
        "git_commit": {"kept": True, "why": "set", "projects": {"a": True, "b": False}},
    }


def test_a_stale_entry_under_its_names_is_dropped_and_never_goes_back(tmp_path):
    """An entry of `merged` under one of 0202's names before it ran (by hand, or a try that went
    back): 0202 records nothing for it here, so it is dropped - going back gives project a no
    budget and chat c1 the default, not what the stale entry said."""
    db = tmp_path / "old.db"
    earlier = {"lead_work": {"kept": "delegates", "why": "safer", "projects": {"a": "itself"}}}
    stale = {
        "monthly_budget": {"kept": None, "why": "added up", "projects": {"a": 5e9}},
        "conversations.spawn_max_agents": {"kept": None, "why": "dropped", "chats": {"c1": 1}},
    }

    def fill(conn):
        _project(conn, "a")
        _chat(conn, "c1", "a", AT)

    _values, merged = _upgraded(tmp_path, fill, merged_before=json.dumps({**earlier, **stale}))
    assert merged == earlier
    command.downgrade(_config(db), "0201")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT monthly_budget FROM projects").fetchall() == [(None,)]
        assert conn.execute("SELECT spawn_max_agents FROM conversations").fetchall() == [(6,)]


def test_merged_seen_at_is_gone(tmp_path):
    _upgraded(tmp_path, lambda conn: None)
    with sqlite3.connect(tmp_path / "old.db") as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(app_settings)")}
    assert "merged_seen_at" not in columns and set(DEFAULTS) <= columns


def test_going_back_gives_each_project_its_value_from_before(tmp_path):
    """After a recorded setting, an unrecorded one and the budget were changed, and a project was
    added: a recorded one gives each project its own (the change since is lost), an unrecorded
    one the app's now, the new project the app's now."""
    db = tmp_path / "old.db"

    def fill(conn):
        _project(conn, "a", after_change="nothing", monthly_budget=25.0, git_commit=1)
        _project(conn, "b", after_change="check", monthly_budget=10.0, git_commit=1)

    _upgraded(tmp_path, fill)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE app_settings SET after_change = 'tests', git_commit = 0, monthly_budget = 99"
        )
        _project(conn, "c")
    command.downgrade(_config(db), "0201")
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT id, after_change, git_commit, monthly_budget FROM projects ORDER BY id"
        ).fetchall() == [
            ("a", "nothing", 0, 25.0),
            ("b", "check", 0, 10.0),
            ("c", "tests", 0, 99.0),
        ]
        columns = {row[1] for row in conn.execute("PRAGMA table_info(app_settings)")}
    assert "merged_seen_at" in columns and not set(DEFAULTS) & columns
    # ... and up again: the projects' values as they are now, merged once more.
    command.upgrade(_config(db), "0202")
    values, merged = _app(db)
    assert values["monthly_budget"] == 134.0
    assert merged["after_change"]["projects"] == {"a": "nothing", "b": "check", "c": "tests"}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("monthly_budget", 10.0),
        ("max_agents", 4),
        ("turn_token_limit", 5000),
        ("discussion_budget", 9000),
        ("fix_rounds", 3),
        ("search_url", "http://127.0.0.1:8888/s"),
    ],
)
def test_going_back_with_none_beside_a_value(tmp_path, name, value):
    """A project that had none gets none back - not the app's value; one made since gets the app's
    value now (bounded, not unlimited)."""
    db = tmp_path / "old.db"
    _upgraded(tmp_path, _two(name, value, None))
    with sqlite3.connect(db) as conn:
        _project(conn, "c")
    command.downgrade(_config(db), "0201")
    with sqlite3.connect(db) as conn:
        got = conn.execute(f"SELECT id, {name} FROM projects ORDER BY id").fetchall()
    assert got == [("a", value), ("b", None), ("c", value)]


def test_going_back_with_check_kinds(tmp_path):
    db = tmp_path / "old.db"
    _upgraded(tmp_path, _two("check_kinds", json.dumps({"ui": True}), json.dumps({"docs": False})))
    command.downgrade(_config(db), "0201")
    with sqlite3.connect(db) as conn:
        got = conn.execute("SELECT id, check_kinds FROM projects ORDER BY id").fetchall()
    assert [(pid, json.loads(kinds)) for pid, kinds in got] == [
        ("a", {"ui": True}),
        ("b", {"docs": False}),
    ]


def test_going_back_removes_only_its_own_keys_and_0200_still_goes_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        _project(conn, "a", lead_work="itself", monthly_budget=5.0)
        _project(conn, "b", lead_work="delegates", monthly_budget=6.0)
    command.upgrade(cfg, "0202")
    _values, merged = _app(db)
    assert {"lead_work", "monthly_budget"} <= set(merged)
    command.downgrade(cfg, "0201")
    with sqlite3.connect(db) as conn:
        assert set(json.loads(conn.execute("SELECT merged FROM app_settings").fetchone()[0])) == {
            "lead_work"
        }
    command.downgrade(cfg, "0199")
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT id, lead_work, monthly_budget FROM projects ORDER BY id"
        ).fetchall() == [("a", "itself", 5.0), ("b", "delegates", 6.0)]


def test_no_row_fails_before_anything_changes(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    shutil.copyfile(_AT_0201["db"], db)
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM app_settings")
    with pytest.raises(RuntimeError, match="no row 1"):
        command.upgrade(cfg, "0202")
    with sqlite3.connect(db) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(app_settings)")}
        assert "merged_seen_at" in columns and "after_change" not in columns
        assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [("0201",)]


def in_0202(real):
    """`real` failing where 0202 calls it - an older migration calls it too, as it is loaded."""

    def boom(*args, **kwargs):
        if sys._getframe(1).f_code.co_filename.endswith("0202_app_settings_two.py"):
            raise RuntimeError("half way")
        return real(*args, **kwargs)

    return boom


def test_a_failure_while_merging_changes_nothing_and_the_upgrade_runs_again(tmp_path, monkeypatch):
    """Everything is read and merged before the first change: SQLite's ALTER is not undone when
    what follows it fails, and a retry would find the columns there."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    shutil.copyfile(_AT_0201["db"], db)
    with sqlite3.connect(db) as conn:
        _project(conn, "a", monthly_budget=5.0)
    with monkeypatch.context() as patched:
        patched.setattr(json, "dumps", in_0202(json.dumps))
        with pytest.raises(RuntimeError, match="half way") as failed:
            command.upgrade(cfg, "0202")
    assert "0202_app_settings_two" in "".join(traceback.format_tb(failed.tb))
    with sqlite3.connect(db) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(app_settings)")}
        assert "monthly_budget" not in columns and "merged_seen_at" in columns
        assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [("0201",)]
    command.upgrade(cfg, "0202")
    assert _app(db)[0]["monthly_budget"] == 5.0


def test_a_failure_reading_merged_changes_nothing_going_back(tmp_path, monkeypatch):
    db = tmp_path / "old.db"
    _upgraded(tmp_path, _two("monthly_budget", 5.0, 6.0))
    cfg = _config(db)
    with monkeypatch.context() as patched:
        patched.setattr(json, "loads", in_0202(json.loads))
        with pytest.raises(RuntimeError, match="half way"):
            command.downgrade(cfg, "0201")
    with sqlite3.connect(db) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(app_settings)")}
        assert "monthly_budget" in columns
    command.downgrade(cfg, "0201")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id, monthly_budget FROM projects ORDER BY id").fetchall() == [
            ("a", 5.0),
            ("b", 6.0),
        ]


GARBLED = {
    "not json": "{not json",
    "null": "null",
    "a list": "[1, 2]",
    "an entry a string": '{"monthly_budget": "5"}',
    "projects a list": '{"monthly_budget": {"projects": ["a"]}}',
    "a list value": '{"monthly_budget": {"projects": {"a": [5]}}}',
    "kinds not a dict": '{"check_kinds": {"projects": {"a": "x"}}}',
    "kinds not switches": '{"check_kinds": {"projects": {"a": {"ui": 1}}}}',
}


@pytest.mark.parametrize("garbled", GARBLED)
def test_going_back_passes_over_what_is_not_as_written(tmp_path, garbled):
    """Read before anything changes: what of `merged` is not as 0202 wrote it is passed over - that
    project gets the app's value now - never a raise half way; and it runs up and down again."""
    db = tmp_path / "old.db"
    _upgraded(tmp_path, _two("monthly_budget", 5.0, 6.0))
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET merged = ?", (GARBLED[garbled],))
    cfg = _config(db)
    command.downgrade(cfg, "0201")
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT id, monthly_budget, check_kinds FROM projects ORDER BY id"
        ).fetchall() == [("a", 11.0, "{}"), ("b", 11.0, "{}")]
    command.upgrade(cfg, "0202")
    command.downgrade(cfg, "0201")


def test_the_moved_columns_are_gone(tmp_path):
    _upgraded(tmp_path, lambda conn: _project(conn, "a"))
    with sqlite3.connect(tmp_path / "old.db") as conn:
        projects = {row[1] for row in conn.execute("PRAGMA table_info(projects)")}
        chats = {row[1] for row in conn.execute("PRAGMA table_info(conversations)")}
    assert not projects & set(DEFAULTS)
    assert not chats & {"spawn_max_depth", "spawn_max_agents", "spawn_max_parallel"}
    assert "discussion_budget" not in chats
    # (what stays each project's: Continue's steps, the day it last sent a summary)
    assert {"continue_steps", "day_note_sent"} <= projects


def test_a_chats_own_limits_come_back(tmp_path):
    """Only a chat with no folder could hold its own (`settings_of`); 0147 gave some 200000
    tokens. They are recorded and come back on going back; a chat at the defaults is not
    recorded."""
    db = tmp_path / "old.db"

    def fill(conn):
        _project(conn, "a")
        _chat(conn, "plain", None, AT)
        _chat(conn, "usual", None, AT)
        _chat(conn, "in-a", "a", AT)
        conn.execute(
            "UPDATE conversations SET spawn_max_depth = 1, spawn_max_agents = 3, "
            "spawn_max_parallel = 4, discussion_budget = 200000 WHERE id = 'plain'"
        )

    values, merged = _upgraded(tmp_path, fill)
    assert values == DEFAULTS  # (the app's row is the projects' alone)
    assert merged == {
        "conversations.spawn_max_depth": {"kept": None, "why": "dropped", "chats": {"plain": 1}},
        "conversations.spawn_max_agents": {"kept": None, "why": "dropped", "chats": {"plain": 3}},
        "conversations.spawn_max_parallel": {
            "kept": None,
            "why": "dropped",
            "chats": {"plain": 4},
        },
        "conversations.discussion_budget": {
            "kept": None,
            "why": "dropped",
            "chats": {"plain": 200000},
        },
    }
    command.downgrade(_config(db), "0201")
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT id, spawn_max_depth, spawn_max_agents, spawn_max_parallel, discussion_budget "
            "FROM conversations ORDER BY id"
        ).fetchall() == [
            ("in-a", 2, 6, 2, None),
            ("plain", 1, 3, 4, 200000),
            ("usual", 2, 6, 2, None),
        ]
        merged = json.loads(conn.execute("SELECT merged FROM app_settings").fetchone()[0])
    assert merged == {}
    # ... and up again, as it was.
    command.upgrade(_config(db), "0202")
    assert _app(db)[1]["conversations.discussion_budget"]["chats"] == {"plain": 200000}


def test_going_back_passes_over_a_chats_limit_not_as_written(tmp_path):
    db = tmp_path / "old.db"

    def fill(conn):
        _chat(conn, "plain", None, AT)
        conn.execute("UPDATE conversations SET spawn_max_depth = 1 WHERE id = 'plain'")

    _upgraded(tmp_path, fill)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE app_settings SET merged = ?",
            ('{"conversations.spawn_max_depth": {"chats": {"plain": null, "gone": 3}}}',),
        )
    command.downgrade(_config(db), "0201")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id, spawn_max_depth FROM conversations").fetchall() == [
            ("plain", 2)
        ]

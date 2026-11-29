"""The settings every project shares are the app's (Settings in one place, slice 2: How agents
work and When you're asked)

`app_settings`: one row (id 1) with the 14 columns that were each project's - lead_work,
suggest_tasks, suggest_tier, full_auto_check, full_auto_judge, judge_words, judge_risky, when_away,
away_minutes, spawn_approval, disposable_deletes, longest_command, hide_secrets, canary - and
`merged`, `merged_seen_at`.

Its values come from the projects (plain SQL, `_merge`): no project, the defaults; one project, or
all the same, that value, nothing said. Where they differ:
- a protective setting takes the protective value (`safer`): Full auto's judge on if any project
  had it on - not stricter for every line: where a project had it off, its watched Full auto turns
  now put to the judge the lines the list carded there (a delete or emptying in the project, git's
  throw-away, a stop by name, a plain push of the feature branch), and its "fine" runs them with
  no card (`tests/test_full_auto_judge_list.py::test_fine_runs_it_unasked`); every other line there
  is judged now; its box for your words (judge_words) off if any
  had it off - and, where some projects had the judge off and some on, counted on only where the
  judge was on too (a box under a judge that was off did nothing there); the old carrier
  full_auto_check "judge" only if every project had it; disposable_deletes on only if every
  project had it on; hide_secrets and canary on if any had them on; lead_work delegates > decides
  > itself; spawn_approval always > auto > never; when_away waits > lead. A value not known counts
  as the strictest (as 0147).
- away_minutes and longest_command: the largest (`largest`), each clamped to the range the API
  takes (`RANGES`); a value that is not a whole number is left out.
- a preference (suggest_tasks, suggest_tier, judge_risky): a value unlike the default is the
  user's and beats the default; where such values differ, the project used last wins - its newest
  chat's updated_at (archived chats too), else its created_at, ties by the greater id (`set` where
  they agree, `last used` where not). A value not known is the default.
Each such setting - or one the projects' rows differ in as read (a box under a judge that was off, a
value not known) - goes into `merged`: {"kept", "why", "projects": {id: its value before}} -
Settings says it once (`merged_seen_at`); it stays after, for going back. A value `merged` could
not keep (a BLOB, a real that is not finite) is not recorded. Everything is read and merged before
the first change: a failure leaves 0199 as it was.

The 14 columns leave `projects`; a chat's own copies of four of them leave `conversations`
(spawn_approval, lead_work, when_away, away_minutes - a plain chat follows the app now; its
sub-agent limits stay until slice 3).

Going back puts the columns back: each project gets, of a setting the projects differed in, its
own value from before the upgrade (`merged`; a change made since is lost), else the app's value
now - a project made since too. A chat's four come back at their old defaults: its own copies
are dropped on the way up (the page never set them, but at 0199 a chat with no folder could hold
its own through the API - `settings_of` read them) and are not given back. What of `merged` is not
as this migration wrote it is passed over, read before the columns come back (`_going_back`).

Revision ID: 0200
Revises: 0199
"""

import json
import math

import sqlalchemy as sa
from alembic import op

revision = "0200"
# (Written on the k-ayar2 branch: re-chained after main's newest at its merge.)
down_revision = "0199"
branch_labels = None
depends_on = None

# Each column as it was on `projects`: its type and server default (today's project default).
COLUMNS = (
    ("lead_work", sa.String(9), "delegates"),
    ("suggest_tasks", sa.Boolean(), sa.true()),
    ("suggest_tier", sa.String(10), "fast"),
    ("full_auto_check", sa.String(5), "ask"),
    ("full_auto_judge", sa.Boolean(), sa.true()),
    ("judge_words", sa.Boolean(), sa.false()),
    ("judge_risky", sa.String(6), "refuse"),
    ("when_away", sa.String(5), "lead"),
    ("away_minutes", sa.Integer(), "5"),
    ("spawn_approval", sa.String(8), "auto"),
    ("disposable_deletes", sa.Boolean(), sa.false()),
    ("longest_command", sa.Integer(), "10"),
    ("hide_secrets", sa.Boolean(), sa.true()),
    ("canary", sa.Boolean(), sa.true()),
)
NAMES = tuple(name for name, _kind, _default in COLUMNS)
# A chat's own copies of four of them, with the defaults they had (a plain chat's).
CHAT = (
    ("spawn_approval", sa.String(8), "auto"),
    ("lead_work", sa.String(9), "delegates"),
    ("when_away", sa.String(5), "waits"),
    ("away_minutes", sa.Integer(), "10"),
)
# The protective settings: their values from the loosest to the strictest.
PROTECTIVE = {
    "lead_work": ("itself", "decides", "delegates"),
    "spawn_approval": ("never", "auto", "always"),
    "when_away": ("lead", "waits"),
    "full_auto_check": ("judge", "ask"),
    "full_auto_judge": (False, True),
    "judge_words": (True, False),
    "disposable_deletes": (True, False),
    "hide_secrets": (False, True),
    "canary": (False, True),
}
LARGEST = ("away_minutes", "longest_command")
# The minutes' ranges `AppSettingsPatch` takes at 0200 - copied, not imported: a migration stays as
# it was when the app's code moves on.
RANGES = {"away_minutes": (0, 1440), "longest_command": (10, 60)}
# The preferences: their values, the default first.
PREFERENCES = {
    "suggest_tasks": (True, False),
    "suggest_tier": ("fast", "balanced", "strongest"),
    "judge_risky": ("refuse", "ask"),
}
BOOLEANS = {name for name, kind, _default in COLUMNS if isinstance(kind, sa.Boolean)}
# Each one's value where there is no project: a project's default.
DEFAULTS = {
    "lead_work": "delegates",
    "suggest_tasks": True,
    "suggest_tier": "fast",
    "full_auto_check": "ask",
    "full_auto_judge": True,
    "judge_words": False,
    "judge_risky": "refuse",
    "when_away": "lead",
    "away_minutes": 5,
    "spawn_approval": "auto",
    "disposable_deletes": False,
    "longest_command": 10,
    "hide_secrets": True,
    "canary": True,
}


def upgrade() -> None:
    bind = op.get_bind()
    # (Read and merged before anything changes: SQLite's DDL is not undone by a failure after it.)
    row = _row(bind)
    op.create_table(
        "app_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        *(
            sa.Column(name, kind, nullable=False, server_default=default)
            for name, kind, default in COLUMNS
        ),
        sa.Column("merged", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("merged_seen_at", sa.DateTime(), nullable=True),
    )
    bind.execute(
        sa.text(
            f"INSERT INTO app_settings (id, {', '.join(NAMES)}, merged, merged_seen_at) "
            f"VALUES (1, {', '.join(':' + name for name in NAMES)}, :merged, NULL)"
        ),
        row,
    )
    with op.batch_alter_table("projects") as batch:
        for name in NAMES:
            batch.drop_column(name)
    with op.batch_alter_table("conversations") as batch:
        for name, _kind, _default in CHAT:
            batch.drop_column(name)


def _plain(name: str, value):
    """A value as read, a boolean column's 0 / 1 as False / True (SQLite keeps them so)."""
    return bool(value) if name in BOOLEANS and value in (0, 1) else value


def _readable(value) -> bool:
    """Whether `merged` can keep a value and going back write it again: not a BLOB, a null, a
    list or a real that is not finite."""
    return type(value) in (bool, int, str) or type(value) is float and math.isfinite(value)


def _known(name: str, value):
    """A value as the merge reads it: one not known is the strictest of a protective setting,
    the default of a preference; minutes clamped to the API's range, None where they are not a
    whole number (left out)."""
    if name in LARGEST:
        low, high = RANGES[name]
        return min(max(value, low), high) if type(value) is int else None
    allowed = PROTECTIVE.get(name) or PREFERENCES[name]
    plain = _plain(name, value)
    if type(plain) is not type(allowed[0]) or plain not in allowed:
        return allowed[-1] if name in PROTECTIVE else allowed[0]
    return plain


def _merge(projects: list[dict], used: dict[str, str]) -> tuple[dict, dict]:
    """The app's value of each setting from the projects' rows (the docstring), and what of them
    differed: (values, merged). `used`: each project's newest chat's updated_at."""
    known = {name: {p["id"]: _known(name, p[name]) for p in projects} for name in NAMES}
    if len(set(known["full_auto_judge"].values())) > 1:  # (a box under a judge that was off)
        known["judge_words"] = {
            pid: words and known["full_auto_judge"][pid]
            for pid, words in known["judge_words"].items()
        }
    last = sorted(projects, key=lambda p: (str(used.get(p["id"]) or p["created_at"]), p["id"]))
    values, merged = {}, {}
    for name in NAMES:
        values[name], why = _kept(name, known[name], [p["id"] for p in last])
        before = {p["id"]: _plain(name, p[name]) for p in projects}
        # (One that cannot be kept is not recorded: going back gives that project the app's.)
        before = {pid: value for pid, value in before.items() if _readable(value)}
        # (as read too: a box under a judge that was off, a value not known - each gets its own back)
        if (
            len({v for v in known[name].values() if v is not None}) > 1
            or len({repr(v) for v in before.values()}) > 1
        ):
            merged[name] = {"kept": values[name], "why": why, "projects": before}
    return values, merged


def _kept(name: str, known: dict, last: list[str]):
    """One setting's value, and why (`merged`'s word): `last` the projects, used last at the end."""
    values = [value for value in known.values() if value is not None]
    if name in PROTECTIVE:
        return max(values, key=PROTECTIVE[name].index, default=DEFAULTS[name]), "safer"
    if name in LARGEST:
        return max(values, default=DEFAULTS[name]), "largest"
    users = [known[pid] for pid in last if known[pid] != DEFAULTS[name]]
    if not users:
        return DEFAULTS[name], "set"
    return users[-1], "set" if len(set(users)) == 1 else "last used"


def _row(bind) -> dict:
    """The app's row, as `app_settings` takes it, from the projects' values."""
    rows = bind.execute(sa.text(f"SELECT id, created_at, {', '.join(NAMES)} FROM projects"))
    projects = [dict(row) for row in rows.mappings()]
    # (Archived chats too: one is a chat the user had.)
    used = dict(
        bind.execute(
            sa.text(
                "SELECT project_id, MAX(updated_at) FROM conversations "
                "WHERE project_id IS NOT NULL GROUP BY project_id"
            )
        ).all()
    )
    values, merged = _merge(projects, used)
    return {**values, "merged": json.dumps(merged, allow_nan=False)}


def downgrade() -> None:
    bind = op.get_bind()
    # (Read before the columns come back: nothing of it can fail half way.)
    now, back = _going_back(bind)
    with op.batch_alter_table("conversations") as batch:
        for name, kind, default in CHAT:
            batch.add_column(sa.Column(name, kind, nullable=False, server_default=default))
    with op.batch_alter_table("projects") as batch:
        for name, kind, default in COLUMNS:
            batch.add_column(sa.Column(name, kind, nullable=False, server_default=default))
    bind.execute(
        sa.text(f"UPDATE projects SET {', '.join(f'{name} = :{name}' for name in NAMES)}"), now
    )
    for name, pid, value in back:
        bind.execute(
            sa.text(f"UPDATE projects SET {name} = :value WHERE id = :pid"),
            {"value": value, "pid": pid},
        )
    op.drop_table("app_settings")


def _going_back(bind) -> tuple[dict, list[tuple[str, str, object]]]:
    """The app's values now (its row 1; none, the defaults), and each project's own value from
    before, as `merged` keeps it: (setting, project, value). What is not as this migration wrote
    it - `merged` not JSON or not an object, an entry or its projects not one, a value
    `_readable` refuses - is passed over: that project gets the app's value."""
    row = bind.execute(
        sa.text(f"SELECT {', '.join(NAMES)}, merged FROM app_settings WHERE id = 1")
    ).mappings()
    now = dict(row.first() or {**DEFAULTS, "merged": "{}"})
    try:
        merged = json.loads(now.pop("merged") or "{}")
    except (TypeError, ValueError, RecursionError):
        merged = {}
    back = []
    # (This migration's own columns only: a later one's keys in `merged` are its own to undo.)
    for name in NAMES:
        line = merged.get(name) if isinstance(merged, dict) else None
        projects = line.get("projects") if isinstance(line, dict) else None
        if isinstance(projects, dict):
            back += [(name, pid, value) for pid, value in projects.items() if _readable(value)]
    return now, back

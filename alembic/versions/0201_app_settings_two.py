"""The rest of the settings every project shares are the app's (Settings in one place, slice 3:
When the work is done, Limits and money, Memory and web, Notifications)

`app_settings` gains the 20 columns that were each project's - after_change, fix_rounds,
stronger_model, git_commit, check_kinds, monthly_budget, turn_token_limit, max_agents,
spawn_max_parallel, spawn_max_depth, spawn_max_agents, discussion_budget, auto_notes, search_url,
search_order, search_agy, notify_desktop, day_note_at and two carriers, finish_tests and
budget_told - and loses `merged_seen_at` (nothing read it).

Their values come from the projects (plain SQL, `_merge`): no project, the defaults; one project,
or all the same, that value. Where they differ:
- a protective setting takes the protective value (`safer`): After a change Test and review >
  Tests only > Nothing; Let agy search too on only if every project had it on; Check by kind of
  work per kind - on if any project had it on (a switch read by its truth, as the old reader did:
  1 is on, null off), kept as the kinds unlike their default only. A value not known is the
  strictest - but in check_kinds (text that is not an object, a kind not in it) that kind's default
  (the strictest would switch on Pages, a browser, and A test for the change, a model request). finish_tests (0162's carrier)
  False only if every project had False.
- the money and load limits: the smallest set (`smallest`) - turn_token_limit, discussion_budget,
  spawn_max_*; none set, no limit (the spawn limits: their defaults). The monthly budget and the
  most agents at work count all of KOLONİ now: the projects' set values added up (`added up`; the
  budget rounded as spend is, at most 2**53; the agents at most 1000); none set, none.
- each number read as the old readers held it, then clamped to the range the API takes (`RANGES`)
  before it is merged: one that is not a number is left out, and so is one that never held anything
  back - a budget of 0 or less, a token limit or an agent count of 0 (each read 0 as no limit). Any
  other value below the range is its low end, the strictest the app can say (a negative token limit
  stopped every turn, a negative agent count let nobody in, a depth of 0 opened no sub-agent); a
  fraction is floored.
- a preference (fix_rounds, stronger_model, git_commit, auto_notes, search_url, search_order,
  notify_desktop, day_note_at): a value unlike the default is the user's and beats the default;
  where such values differ, the project used last wins - its newest chat's updated_at (archived
  chats too), else its created_at, ties by the greater id (`set` / `last used`). A value not known
  is the default. A summary's time with no desktop notification to send it is dropped (the API's
  own rule).
- budget_told (the month the desktop was told of 80%): none - told once more this month, of the
  new sum.
Each setting a project's value as read differs from what is kept in - and the two sums once any
project had a value, so going back never doubles equal budgets - goes into `merged`: {"kept",
"why", "projects": {id: its value before}}; 0200's entries stay, one under this migration's own
keys is dropped (stale). Nothing in the app shows it: it is for going back. A project whose own
summary time was none while the app's is set forgets the day it last sent one (no late note of a
day it was off). Everything is read and merged before the first change: a failure leaves 0200 as
it was.

The 20 columns leave `projects`; a chat's own sub-agent limits and discussion tokens leave
`conversations` (spawn_max_depth, spawn_max_agents, spawn_max_parallel, discussion_budget - only a
chat with no folder could hold its own, `settings_of`): a chat whose values were not the defaults
(2, 6, 2, none) is recorded as `merged["conversations.<column>"]`, {"kept": None, "why":
"dropped", "chats": {id: its value}}, and gets it back on going back.

Going back gives each project, of a setting `merged` recorded, its own value from before the
upgrade (a change made since is lost; a project that had no budget has none again), else the app's
value now - a project made since too. What of `merged` is not as this migration wrote it is passed
over, read before anything changes (`_going_back`); its own keys leave `merged`, 0200's stay.

Revision ID: 0201
Revises: 0200
"""

import json
import math
import re
from urllib.parse import urlsplit

import sqlalchemy as sa
from alembic import op

revision = "0201"
# (Written on the k-ayar3 branch: re-chained after main's newest at its merge.)
down_revision = "0200"
branch_labels = None
depends_on = None

# Each column as it is on `projects`: its type, whether it may be null, its server default.
COLUMNS = (
    ("after_change", sa.String(7), False, "check"),
    ("fix_rounds", sa.Integer(), True, None),
    ("stronger_model", sa.Boolean(), False, sa.true()),
    ("git_commit", sa.Boolean(), False, sa.false()),
    ("check_kinds", sa.JSON(), False, "{}"),
    ("monthly_budget", sa.Float(), True, None),
    ("turn_token_limit", sa.Integer(), True, None),
    ("max_agents", sa.Integer(), True, None),
    ("spawn_max_parallel", sa.Integer(), False, "2"),
    ("spawn_max_depth", sa.Integer(), False, "2"),
    ("spawn_max_agents", sa.Integer(), False, "6"),
    ("discussion_budget", sa.Integer(), True, None),
    ("auto_notes", sa.Boolean(), False, sa.false()),
    ("search_url", sa.Text(), True, None),
    ("search_order", sa.String(8), False, "builtin"),
    ("search_agy", sa.Boolean(), False, sa.false()),
    ("notify_desktop", sa.Boolean(), False, sa.false()),
    ("day_note_at", sa.String(5), True, None),
    ("finish_tests", sa.Boolean(), True, None),
    ("budget_told", sa.String(7), True, None),
)
NAMES = tuple(name for name, *_rest in COLUMNS)
BOOLEANS = {name for name, kind, *_rest in COLUMNS if isinstance(kind, sa.Boolean)}
# Each one's value where there is no project: a project's default.
DEFAULTS = {
    "after_change": "check",
    "fix_rounds": None,
    "stronger_model": True,
    "git_commit": False,
    "check_kinds": {},
    "monthly_budget": None,
    "turn_token_limit": None,
    "max_agents": None,
    "spawn_max_parallel": 2,
    "spawn_max_depth": 2,
    "spawn_max_agents": 6,
    "discussion_budget": None,
    "auto_notes": False,
    "search_url": None,
    "search_order": "builtin",
    "search_agy": False,
    "notify_desktop": False,
    "day_note_at": None,
    "finish_tests": None,
    "budget_told": None,
}
# The protective settings: their values from the loosest to the strictest.
PROTECTIVE = {"after_change": ("nothing", "tests", "check"), "search_agy": (True, False)}
SMALLEST = (
    "turn_token_limit",
    "discussion_budget",
    "spawn_max_parallel",
    "spawn_max_depth",
    "spawn_max_agents",
)
ADDED_UP = ("monthly_budget", "max_agents")
# The ranges `AppSettingsPatch` takes at 0201 - copied, not imported: a migration stays as it was
# when the app's code moves on.
RANGES = {
    "fix_rounds": (1, 10),
    "monthly_budget": (0, 2**53),
    "turn_token_limit": (1, 2**53),
    "max_agents": (1, 1000),
    "spawn_max_parallel": (1, 32),
    "spawn_max_depth": (1, 4),
    "spawn_max_agents": (1, 20),
    "discussion_budget": (1, 2**53),
}
# A 0 in these never held anything back (each read 0 as no limit): left out - the budget at 0 or less.
NONE_AT_ZERO = ("monthly_budget", "turn_token_limit", "max_agents")
# The preferences with a few values: the default first.
PREFERENCES = {
    "stronger_model": (True, False),
    "git_commit": (False, True),
    "auto_notes": (False, True),
    "search_order": ("builtin", "cli"),
    "notify_desktop": (False, True),
}
# A chat's own copies, with the defaults they had (`Conversation` at 0200).
CHAT = (
    ("spawn_max_depth", sa.Integer(), False, "2"),
    ("spawn_max_agents", sa.Integer(), False, "6"),
    ("spawn_max_parallel", sa.Integer(), False, "2"),
    ("discussion_budget", sa.Integer(), True, None),
)
CHAT_DEFAULTS = {"spawn_max_depth": 2, "spawn_max_agents": 6, "spawn_max_parallel": 2}
# Check by kind of work (`proof_kinds.KINDS`, "ui", "test"): each on unless one of these.
KINDS = ("docs", "slides", "diagram", "data", "config", "scripts", "style", "ui", "test")
OFF_UNLESS_TICKED = ("ui", "test")
DAY_NOTE = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


def upgrade() -> None:
    bind = op.get_bind()
    # (Read and merged before anything changes: SQLite's DDL is not undone by a failure after it.)
    row, quiet = _row(bind)
    with op.batch_alter_table("app_settings") as batch:
        for name, kind, nullable, default in COLUMNS:
            batch.add_column(sa.Column(name, kind, nullable=nullable, server_default=default))
        batch.drop_column("merged_seen_at")
    bind.execute(
        sa.text(
            f"UPDATE app_settings SET {', '.join(f'{name} = :{name}' for name in NAMES)}, "
            "merged = :merged WHERE id = 1"
        ),
        row,
    )
    for pid in quiet:
        bind.execute(
            sa.text("UPDATE projects SET day_note_sent = NULL WHERE id = :pid"), {"pid": pid}
        )
    with op.batch_alter_table("projects") as batch:
        for name in NAMES:
            batch.drop_column(name)
    with op.batch_alter_table("conversations") as batch:
        for name, *_rest in CHAT:
            batch.drop_column(name)


def _plain(name: str, value):
    """A value as read, a boolean column's 0 / 1 as False / True (SQLite keeps them so)."""
    return bool(value) if name in BOOLEANS and value in (0, 1) else value


def _readable(name: str, value) -> bool:
    """Whether `merged` can keep a value and going back write it again: a null (no limit, no
    address), a bool, a whole number, a string, a finite real - Check by kind of work's a dict of
    its kinds' switches; not a BLOB."""
    if name == "check_kinds":
        return isinstance(value, dict) and all(
            isinstance(kind, str) and type(on) is bool for kind, on in value.items()
        )
    return (
        value is None
        or type(value) in (bool, int, str)
        or (type(value) is float and math.isfinite(value))
    )


def _settable(url: object) -> bool:
    """`web.settable` at 0201, copied: http or https, a host, no user name or password, at most
    500 characters."""
    if not isinstance(url, str) or not url or len(url) > 500:
        return False
    if any(ch <= " " or ch == "\\" or not ch.isprintable() for ch in url):
        return False
    try:
        parts = urlsplit(url)
        _port = parts.port  # (one that is not a number raises)
    except ValueError:
        return False
    return (
        parts.scheme in ("http", "https")
        and "@" not in parts.netloc
        and bool((parts.hostname or "").rstrip("."))
    )


def _kinds(raw) -> dict:
    """Check by kind of work as read (JSON text): each kind's switch by its truth, as the old reader
    took it (`kinds.get(kind, default)`) - one not there, or text that is not an object of them,
    that kind's default."""
    try:
        found = json.loads(raw) if isinstance(raw, str) else None
    except (ValueError, RecursionError):
        found = None
    found = found if isinstance(found, dict) else {}
    return {
        kind: bool(found[kind]) if kind in found else kind not in OFF_UNLESS_TICKED
        for kind in KINDS
    }


def _before(name: str, value):
    """A project's own value as `merged` keeps it: Check by kind of work's text read as the
    object it is (where it is one), each switch as what it meant - true or false, by its truth."""
    if name != "check_kinds":
        return _plain(name, value)
    try:
        found = json.loads(value) if isinstance(value, str) else value
    except (ValueError, RecursionError):
        return value
    return {kind: bool(on) for kind, on in found.items()} if isinstance(found, dict) else found


def _number(name: str, value):
    """A limit as the merge reads it, holding back at least what the old reader did: None where it
    is not a number (left out) or held nothing back (`NONE_AT_ZERO`); below the API's range its low
    end, a fraction floored, clamped to the range."""
    low, high = RANGES[name]
    if type(value) not in (int, float) or math.isnan(value):
        return None
    if name == "monthly_budget":
        return min(float(value), high) if math.isfinite(value) and value > 0 else None
    if name in NONE_AT_ZERO and value == 0:
        return None
    return low if value < low else min(math.floor(value) if math.isfinite(value) else high, high)


def _known(name: str, value):
    """A value as the merge reads it: one not known is the strictest of a protective setting,
    the default of a preference, left out of a number (None)."""
    plain = _plain(name, value)
    if name in PROTECTIVE or name in PREFERENCES:
        allowed = PROTECTIVE.get(name) or PREFERENCES[name]
        if type(plain) is not type(allowed[0]) or plain not in allowed:
            return allowed[-1] if name in PROTECTIVE else allowed[0]
        return plain
    if name in RANGES:
        return _number(name, plain)
    if name == "check_kinds":
        return _kinds(plain)
    if name == "search_url":
        address = plain.strip() if isinstance(plain, str) else None
        return address if _settable(address) else None
    if name == "day_note_at":
        return plain if isinstance(plain, str) and DAY_NOTE.fullmatch(plain) else None
    if name == "finish_tests":
        return plain if plain is False else None
    return None  # budget_told: told again this month, of the new sum


def _merge(projects: list[dict], used: dict[str, str]) -> tuple[dict, dict, list[str]]:
    """The app's value of each setting from the projects' rows (the docstring); what of them
    differed (`merged`'s entries); and the projects whose own summary time was none. `used`:
    each project's newest chat's updated_at."""
    known = {name: {p["id"]: _known(name, p[name]) for p in projects} for name in NAMES}
    last = sorted(projects, key=lambda p: (str(used.get(p["id"]) or p["created_at"]), p["id"]))
    values, why = {}, {}
    for name in NAMES:
        values[name], why[name] = _kept(name, known[name], [p["id"] for p in last])
    if values["day_note_at"] and not values["notify_desktop"]:
        values["day_note_at"] = None  # (a time with nowhere to send it: the API refuses one)
    merged = {}
    for name in NAMES:
        before = {p["id"]: _before(name, p[name]) for p in projects}
        # (One that cannot be kept is not recorded: going back gives that project the app's.)
        before = {pid: value for pid, value in before.items() if _readable(name, value)}
        kept = _shown(values[name])
        if (name in ADDED_UP and any(p[name] is not None for p in projects)) or any(
            _shown(value) != kept for value in before.values()
        ):
            merged[name] = {"kept": values[name], "why": why[name], "projects": before}
    quiet = [pid for pid, at in known["day_note_at"].items() if at is None]
    return values, merged, quiet if values["day_note_at"] else []


def _shown(value) -> str:
    """A value as compared with the kept one: a dict of switches whatever its keys' order."""
    return repr(sorted(value.items()) if isinstance(value, dict) else value)


def _kept(name: str, known: dict, last: list[str]):
    """One setting's value, and why (`merged`'s word): `last` the projects, used last at the end."""
    values = [value for value in known.values() if value is not None]
    if name in PROTECTIVE:
        return max(values, key=PROTECTIVE[name].index, default=DEFAULTS[name]), "safer"
    if name == "check_kinds":
        on = {kind: any(one[kind] for one in values) for kind in KINDS} if values else {}
        return {
            kind: state for kind, state in on.items() if state != (kind not in OFF_UNLESS_TICKED)
        }, "safer"
    if name == "finish_tests":
        return (False if known and len(values) == len(known) else None), "safer"
    if name == "budget_told":
        return None, "reset"
    if name in SMALLEST:
        return min(values, default=DEFAULTS[name]), "smallest"
    if name in ADDED_UP:
        if not values:
            return None, "added up"
        low, high = RANGES[name]
        total = min(sum(values), high)
        # (A sum that rounds to 0 is kept as it is: 0 is no budget.)
        return (round(total, 6) or total if name == "monthly_budget" else total), "added up"
    users = [known[pid] for pid in last if known[pid] != DEFAULTS[name]]
    if not users:
        return DEFAULTS[name], "set"
    return users[-1], "set" if len(set(users)) == 1 else "last used"


def _row(bind) -> tuple[dict, list[str]]:
    """The app's row, as `app_settings` takes it, from the projects' values - `merged` with 0200's
    entries kept - and the projects that forget the day they last sent a summary."""
    found = bind.execute(sa.text("SELECT merged FROM app_settings WHERE id = 1")).first()
    if found is None:
        raise RuntimeError("app_settings has no row 1: the database is broken (0200 made it)")
    try:
        earlier = json.loads(found[0]) if isinstance(found[0], str) else None
    except (ValueError, RecursionError):
        earlier = None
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
    values, merged, quiet = _merge(projects, used)
    # (An entry under one of this migration's own keys before it ran is not this run's - stale: by
    # hand, say. Dropped, or going back would give a project or a chat what it says.)
    ours = {*NAMES, *(f"conversations.{name}" for name, *_rest in CHAT)}
    earlier = (
        {k: v for k, v in earlier.items() if k not in ours} if isinstance(earlier, dict) else {}
    )
    merged = {**earlier, **merged, **_chats(bind)}
    values["check_kinds"] = json.dumps(values["check_kinds"])
    return {**values, "merged": json.dumps(merged, allow_nan=False)}, quiet


def _chats(bind) -> dict:
    """A chat's own limits that were not the defaults, by column: `merged`'s entries for going
    back. A value going back could not write again (a BLOB, a real that is not finite) is not
    kept."""
    names = [name for name, *_rest in CHAT]
    rows = bind.execute(sa.text(f"SELECT id, {', '.join(names)} FROM conversations")).mappings()
    found: dict[str, dict] = {name: {} for name in names}
    for row in rows:
        for name in names:
            value = row[name]
            if value != CHAT_DEFAULTS.get(name) and _readable(name, value):
                found[name][row["id"]] = value
    return {
        f"conversations.{name}": {"kept": None, "why": "dropped", "chats": chats}
        for name, chats in found.items()
        if chats
    }


def downgrade() -> None:
    bind = op.get_bind()
    # (Read before anything changes: nothing of it can fail half way.)
    now, back, rest = _going_back(bind)
    chats = _chats_back(rest)
    with op.batch_alter_table("conversations") as batch:
        for name, kind, nullable, default in CHAT:
            batch.add_column(sa.Column(name, kind, nullable=nullable, server_default=default))
    for name, cid, value in chats:
        bind.execute(
            sa.text(f"UPDATE conversations SET {name} = :value WHERE id = :cid"),
            {"value": value, "cid": cid},
        )
    with op.batch_alter_table("projects") as batch:
        for name, kind, nullable, default in COLUMNS:
            batch.add_column(sa.Column(name, kind, nullable=nullable, server_default=default))
    bind.execute(
        sa.text(f"UPDATE projects SET {', '.join(f'{name} = :{name}' for name in NAMES)}"), now
    )
    for name, pid, value in back:
        bind.execute(
            sa.text(f"UPDATE projects SET {name} = :value WHERE id = :pid"),
            {"value": json.dumps(value) if name == "check_kinds" else value, "pid": pid},
        )
    bind.execute(sa.text("UPDATE app_settings SET merged = :merged"), {"merged": json.dumps(rest)})
    with op.batch_alter_table("app_settings") as batch:
        for name in NAMES:
            batch.drop_column(name)
        batch.add_column(sa.Column("merged_seen_at", sa.DateTime(), nullable=True))


def _chats_back(rest: dict) -> list[tuple[str, str, object]]:
    """Each chat's own limit from before, as `merged` keeps it - (column, chat, value) - taken out
    of `rest`. What is not as this migration wrote it is passed over: that chat gets the
    default."""
    back = []
    for name, *_rest in CHAT:
        line = rest.pop(f"conversations.{name}", None)
        chats = line.get("chats") if isinstance(line, dict) else None
        if isinstance(chats, dict):
            back += [
                (name, cid, value)
                for cid, value in chats.items()
                if _readable(name, value) and (value is not None or name == "discussion_budget")
            ]
    return back


def _going_back(bind) -> tuple[dict, list[tuple[str, str, object]], dict]:
    """The app's values now (its row 1); each project's own value from before, as `merged` keeps
    it: (setting, project, value); and `merged` less this migration's keys, for 0200's going back.
    What is not as this migration wrote it - `merged` not JSON or not an object, an entry or its
    projects not one, a value `_readable` refuses - is passed over: that project gets the app's
    value."""
    row = bind.execute(
        sa.text(f"SELECT {', '.join(NAMES)}, merged FROM app_settings WHERE id = 1")
    ).mappings()
    now = dict(row.first() or {**DEFAULTS, "check_kinds": "{}", "merged": "{}"})
    try:
        merged = json.loads(now.pop("merged") or "{}")
    except (TypeError, ValueError, RecursionError):
        merged = {}
    merged = merged if isinstance(merged, dict) else {}
    back = []
    for name in NAMES:
        line = merged.pop(name, None)
        projects = line.get("projects") if isinstance(line, dict) else None
        if isinstance(projects, dict):
            back += [
                (name, pid, value) for pid, value in projects.items() if _readable(name, value)
            ]
    return now, back, merged

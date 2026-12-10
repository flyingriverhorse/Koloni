"""Full auto's judge on a read of the user's own program data (0.1.12, the owner's word of 10 Dec):
at Full auto a file read, or a folder listed, where the user's own programs keep their data is
judged as a plain place - its "fine" reads with no card - where it was always the card. What stays
closed is checked before the judge is asked: what KOLONİ never opens, a secret's or a store's name,
a key, KOLONİ's own, a hard link, a program data's roots and the folders right in them, a search
there, another user's home and the machine's ProgramData. And a path the user typed: its folder
joins the chat's read list, never a root of program data. A temporary home folder only."""

import json
import os
from pathlib import Path

import pytest

from app.judge import outside_read
from app.workspace import Workspace, WorkspaceError
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_outside_read_full_auto import (  # noqa: F401  (`home`: an autouse fixture)
    KEY,
    _link,
    asked_of,
    card,
    decide,
    home,
    kept,
    read,
    read_in,
    same,
    start,
)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
SETTINGS = "theme = 'dark'\n"
TASK = "My editor's theme setting is wrong - read its settings.toml and tell me what it says."


def _windows_dirs(tmp_path, home, monkeypatch, layout="windows"):
    """Windows' data folders, of the fake home ("windows"), of a profile elsewhere ("redirected"),
    or none ("posix"); ProgramData of the test's own on Windows' shapes. (Paths from the fixtures
    alone, never this machine's.)"""
    if layout == "posix":
        for name in ("APPDATA", "LOCALAPPDATA", "PROGRAMDATA"):
            monkeypatch.delenv(name, raising=False)
        return home / "AppData" / "Roaming", home / "AppData" / "Local"
    base = home if layout == "windows" else tmp_path / "profiles" / "me"
    roaming, local = base / "AppData" / "Roaming", base / "AppData" / "Local"
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "ProgramData"))
    return roaming, local


@pytest.fixture(autouse=True)
def shaped(tmp_path, home, monkeypatch):
    return _windows_dirs(tmp_path, home, monkeypatch)


# --- the kinds, by the path's shape -----------------------------------------------------------

LAYOUTS = ("windows", "redirected", "posix")
PLACES = [
    # (the place, a folder, its kind)
    ("<APPDATA>/Code/User/settings.json", False, "app_data"),
    ("<LOCAL>/SomeApp/logs/app.log", False, "app_data"),
    ("<APPDATA>/settings.json", False, "app_data"),
    ("~/.config/app/config.toml", False, "app_data"),
    ("~/Library/Application Support/App/prefs.json", False, "app_data"),
    ("~/.cache/pip/http/a/b", False, "app_data"),
    ("~/AppData/LocalLow/Game/save.json", False, "app_data"),
    ("~/.gitconfig", False, "app_data"),
    ("<LOCAL>/Temp/x.txt", False, "plain"),
    # (by whole names: a folder whose name only starts like a root's is any folder)
    ("~/snapshots/notes.md", False, "plain"),
    ("~/Library Books/notes.md", False, "plain"),
    # a browser `workspace.never` does not list: closed by its stores' names alone
    ("<LOCAL>/Chromium/User Data/Default/Cookies", False, "secret"),
    ("<LOCAL>/Chromium/User Data/Local State", False, "secret"),
    ("<LOCAL>/Chromium/User Data/Default/Preferences", False, "app_data"),
    ("<LOCAL>/Programs/Python/os.py", False, "plain"),
    # what KOLONİ never opens, by `workspace.never`, before all else
    ("<LOCAL>/Google/Chrome/User Data/Default/Login Data", False, "never"),
    ("<LOCAL>/Google/Chrome/User Data/Default/Cookies", False, "never"),
    ("<APPDATA>/Microsoft/Credentials/ABCDEF", False, "never"),
    ("~/.ssh/config", False, "never"),
    ("~/.codex/config.toml", False, "never"),
    # a secret's name, outside anywhere; in program data a store's (`DATA_STORES`)
    ("<APPDATA>/gh/hosts.yml", False, "secret"),
    ("<APPDATA>/SomeApp/token", False, "secret"),
    ("~/.npmrc", False, "secret"),
    ("<APPDATA>/discord/Local Storage/leveldb/000003.log", False, "secret"),
    ("<APPDATA>/Slack/Cookies", False, "secret"),
    ("~/.bash_history", False, "secret"),
    ("~/.m2/settings.xml", False, "secret"),
    # not the user's own
    ("<ProgramData>/App/config.json", False, "not_own"),
    ("<Users>/bob/AppData/Roaming/Code/User/settings.json", False, "not_own"),
    ("<Users>/bob/.config/app/config.toml", False, "not_own"),
    # folders: the roots hold places never opened; a root, or a folder right in one, too wide
    ("<APPDATA>", True, "never"),
    ("<LOCAL>", True, "never"),
    ("~/.config", True, "never"),
    ("~/.local/share", True, "never"),
    ("~/Library", True, "never"),
    ("~/AppData/LocalLow", True, "too_broad"),
    ("~/Library/Caches", True, "too_broad"),
    ("~/.local/state", True, "too_broad"),
    ("<APPDATA>/Code", True, "too_broad"),
    ("~/.config/app", True, "too_broad"),
    ("~/snap/firefox", True, "too_broad"),
    ("~/.rustup", True, "too_broad"),
    ("<APPDATA>/Code/User", True, "app_data"),
    ("~/.config/app/plugins", True, "app_data"),
    ("~/Library/Application Support/App/Data", True, "app_data"),
]
LEVELS = ("ask", "auto_edit", "full_auto", "unwatched", "away", "off")
# What Full auto's judge is asked of, written out: anything else is the card.
ASKED_OF = {
    "plain": {"read_file", "list_dir", "search"},
    "app_data": {"read_file", "list_dir"},
}


def _place(where, tmp_path, home, roaming, local):
    bases = {
        "~": home,
        "<APPDATA>": roaming,
        "<LOCAL>": local,
        "<ProgramData>": tmp_path / "ProgramData",
        "<Users>": tmp_path / "Users",
    }
    head, _, rest = where.partition("/")
    return bases[head] / rest if rest else bases[head]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("where, folder, want", PLACES)
def test_the_kind_of_each_place_and_the_rule_at_every_level(
    tmp_path, home, project_dir, monkeypatch, layout, where, folder, want
):
    roaming, local = _windows_dirs(tmp_path, home, monkeypatch, layout)
    if layout == "posix" and where.startswith("<ProgramData>"):
        want = "plain"  # (no ProgramData off Windows: a folder of that name is any folder)
    path = _place(where, tmp_path, home, roaming, local)
    kind = outside_read.kind_of(path, folder, project_dir, tmp_path / "runtime")
    assert kind == want
    actions = ["list_dir", "search"] if folder else ["read_file"]
    for level in LEVELS:
        for action in [*actions, "write_file", "edit_file", "run_command"]:
            judged = level == "full_auto" and action in ASKED_OF.get(kind, ())
            assert outside_read.decide(level, action, kind) == ("judge" if judged else "card")
            assert outside_read.decide(level, action, kind, "fine") == (
                "through" if judged else "card"
            )
            assert outside_read.decide(level, action, kind, "risky") == "card"


def test_a_link_is_decided_by_where_it_really_leads(tmp_path, home, project_dir):
    data = home / ".config" / "app"
    data.mkdir(parents=True)
    (data / "config.toml").write_text(SETTINGS, encoding="utf-8")
    (tmp_path / "work").mkdir()
    _link(tmp_path / "work" / "into", data)  # (a plain place into program data)
    _link(data / "keys", home / ".ssh")  # (program data into a place never opened)

    def kind(path):
        real = Path(os.path.realpath(path))
        return outside_read.kind_of(real, real.is_dir(), project_dir, tmp_path / "runtime")

    assert kind(tmp_path / "work" / "into" / "config.toml") == "app_data"
    assert kind(data / "keys" / "id_ed25519") == "never" and kind(data / "keys") == "never"


def test_the_judge_is_told_the_place_is_program_data_and_a_plain_request_is_as_it_was():
    said_ = {"preferences": [], "rules": [], "message": ["Read my editor settings."]}
    read_ = {"action": "read a file", "path": "/h/.config/app/x.toml", "as_written": "x", "by": "O"}
    plain = outside_read.prompt(said_, read_, [])
    data = outside_read.prompt(said_, read_, [], "app_data")
    note = outside_read.PLACES["app_data"]
    assert note not in plain and outside_read.prompt(said_, read_, [], "plain") == plain
    assert data == plain.replace("\nReply with one line", f"\n{note}Reply with one line")
    assert "sessions, tokens, cookies, saved logins" in note and "If in doubt, RISKY." in note
    assert read_in(data)["path"] == "/h/.config/app/x.toml"  # (the read's line, as before)


# --- through the runner -----------------------------------------------------------------------


@pytest.fixture
def data(home):
    """The user's own program data: an app's settings, and a folder two levels in."""
    folder = home / ".config" / "app"
    (folder / "plugins").mkdir(parents=True)
    (folder / "settings.toml").write_text(SETTINGS, encoding="utf-8")
    (folder / "plugins" / "a.toml").write_text("a = 1\n", encoding="utf-8")
    return folder


def test_fine_reads_a_program_data_file_with_no_card_and_is_kept(
    judging, wait_run, project_dir, data
):
    target = data / "settings.toml"
    client, lead, judge, _ = judging(
        [read(target), text("done")],
        [said("fine", "The user asked for their editor's settings.")],
        [],
    )
    pid, cid, run_id = start(client, project_dir, TASK)
    seen = wait_run(client, cid, run_id)
    (made,) = seen["tool_calls"]
    assert made["status"] == "succeeded" and "dark" in made["result"]
    assert made["outside_folder"] is None and "dark" in json.dumps(lead.calls)
    (prompt,) = asked_of(judge)
    assert outside_read.PLACES["app_data"] in prompt and same(read_in(prompt)["path"], target)
    (row,) = kept(client)
    assert row.action == "read_file" and same(row.path, target)
    log = client.get(f"/api/projects/{pid}/decisions").json()
    (decided,) = [one for one in log["rows"] if one["kind"] == "read"]
    assert decided["what"] == "Let Orchestrator read a file outside the project without asking"
    assert seen["conversation"]["read_in"] == []  # (no leave)


def test_a_folder_two_levels_in_is_listed_on_fine(judging, wait_run, project_dir, data):
    client, _lead, judge, _ = judging(
        [read(data / "plugins", name="list_dir"), text("done")], [said("fine")], []
    )
    _pid, cid, run_id = start(client, project_dir, TASK)
    (made,) = wait_run(client, cid, run_id)["tool_calls"]
    assert made["status"] == "succeeded" and "a.toml" in made["result"]
    assert len(asked_of(judge)) == 1 and len(kept(client)) == 1


@pytest.mark.parametrize("how", ["risky", "off", "unread", "no_model"])
def test_a_judge_that_does_not_say_fine_leaves_the_card(
    judging, make_client, wait_run, project_dir, data, how
):
    from types import SimpleNamespace

    steps = [read(data / "settings.toml"), text("left it")]
    if how == "no_model":  # (no Judge model chosen, no Fast tier: nobody to ask)
        client, _model = make_client(steps)
        judge = SimpleNamespace(calls=[])
    else:
        answer = said("risky", "x") if how == "risky" else text("I think it is fine")
        client, _lead, judge, _ = judging(steps, [answer], [])
    if how == "off":
        assert client.patch(
            "/api/settings", json={"full_auto_judge": False}, headers=OWN
        ).is_success
    _pid, cid, run_id = start(client, project_dir, TASK)
    asked = card(client, cid)
    assert same(asked["outside_folder"], data)
    decide(client, asked, "reject")
    (made,) = wait_run(client, cid, run_id)["tool_calls"]
    assert made["status"] == "denied" and kept(client) == []
    assert len(asked_of(judge)) == (1 if how in ("risky", "unread") else 0)


@pytest.mark.parametrize("mode", ["ask", "auto_edit"])
def test_below_full_auto_program_data_is_the_card_unasked(
    judging, wait_run, project_dir, data, mode
):
    client, _lead, judge, _ = judging(
        [read(data / "settings.toml"), text("read")], [said("fine")], []
    )
    _pid, cid, run_id = start(client, project_dir, TASK, mode=mode)
    decide(client, card(client, cid), "once")
    (made,) = wait_run(client, cid, run_id)["tool_calls"]
    assert made["status"] == "succeeded" and asked_of(judge) == [] and kept(client) == []


@pytest.mark.parametrize("how", ["write", "run"])
def test_a_change_or_a_run_in_program_data_is_the_card(judging, wait_run, project_dir, data, how):
    from tests.test_agent_commands import cmd
    from tests.test_agent_writes import write

    steps = (
        [write(str(data / "new.toml"), "x = 1\n")]
        if how == "write"
        else [cmd("python -c pass", cwd=str(data))]
    )
    client, _lead, judge, executor = judging([*steps, text("left it")], [said("fine")], [])
    _pid, cid, run_id = start(client, project_dir, TASK)
    decide(client, card(client, cid), "reject")
    wait_run(client, cid, run_id)
    assert asked_of(judge) == [] and not (data / "new.toml").exists() and executor.started == []


def test_the_cap_holds_for_program_data_too(judging, wait_run, project_dir, data, monkeypatch):
    from app.agent import outside_mixin

    monkeypatch.setattr(outside_mixin, "MOST_JUDGED_READS", 2)
    for name in ("a.toml", "b.toml", "c.toml"):
        (data / name).write_text(f"{name} = 1\n", encoding="utf-8")
    client, _lead, judge, _ = judging(
        [*(read(data / n, n) for n in ("a.toml", "b.toml", "c.toml")), text("done")],
        [said("fine")] * 3,
        [],
    )
    _pid, cid, run_id = start(client, project_dir, TASK)
    decide(client, card(client, cid), "reject")
    seen = wait_run(client, cid, run_id)
    assert [one["status"] for one in seen["tool_calls"]] == ["succeeded", "succeeded", "denied"]
    assert len(asked_of(judge)) == 2


def _closed(tmp_path, data):
    """Each place in or beside program data that is the card, the judge not asked: (tool, path)."""
    (data / "keyed.toml").write_text(f"api_key = {KEY}\n", encoding="utf-8")
    os.link(data / "settings.toml", data / "linked.toml")
    (data / "Cookies").write_text("c\n", encoding="utf-8")
    bob = tmp_path / "Users" / "bob" / ".config" / "app"
    bob.mkdir(parents=True)
    (bob / "config.toml").write_text(SETTINGS, encoding="utf-8")
    machine = tmp_path / "ProgramData" / "App"
    machine.mkdir(parents=True)
    (machine / "config.json").write_text("{}\n", encoding="utf-8")
    return {
        "a file that shows a key": ("read_file", data / "keyed.toml"),
        "a hard link": ("read_file", data / "linked.toml"),
        "a store's name": ("read_file", data / "Cookies"),
        "a folder right in a root, listed": ("list_dir", data),
        "a search in program data": ("search", data / "plugins"),
        "another user's program data": ("read_file", bob / "config.toml"),
        "the machine's ProgramData": ("read_file", machine / "config.json"),
    }


@pytest.mark.parametrize(
    "place",
    [
        "a file that shows a key",
        "a hard link",
        "a store's name",
        "a folder right in a root, listed",
        "a search in program data",
        "another user's program data",
        "the machine's ProgramData",
    ],
)
def test_what_stays_a_card_is_never_put_to_the_judge(
    judging, wait_run, project_dir, tmp_path, data, place
):
    name, path = _closed(tmp_path, data)[place]
    more = {"pattern": "a"} if name == "search" else {}
    client, lead, judge, _ = judging(
        [read(path, name=name, **more), text("left it")], [said("fine")], []
    )
    _pid, cid, run_id = start(client, project_dir, TASK)
    decide(client, card(client, cid), "reject")
    wait_run(client, cid, run_id)
    assert asked_of(judge) == [] and kept(client) == []
    assert KEY not in json.dumps(lead.calls) and "dark" not in json.dumps(lead.calls)


@pytest.mark.parametrize("place", ["a browser's cookies", "Windows' saved logins", "~/.ssh"])
def test_what_is_never_opened_in_program_data_stays_so(
    judging, wait_run, project_dir, home, shaped, place
):
    roaming, local = shaped
    path = {
        "a browser's cookies": local / "Google" / "Chrome" / "User Data" / "Default" / "Cookies",
        "Windows' saved logins": roaming / "Microsoft" / "Credentials" / "ABCDEF",
        "~/.ssh": home / ".ssh" / "id_ed25519",
    }[place]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("a key\n", encoding="utf-8")
    client, _lead, judge, _ = judging([read(path), text("left it")], [said("fine")], [])
    _pid, cid, run_id = start(client, project_dir, TASK)
    (made,) = wait_run(client, cid, run_id)["tool_calls"]
    assert made["status"] == "failed" and "never opened" in made["result"]
    assert "a key" not in made["result"] and asked_of(judge) == [] and kept(client) == []


# --- a path the user typed --------------------------------------------------------------------


def test_a_typed_files_folder_joins_the_read_list_never_a_root_and_its_secrets_stay_closed(
    make_client, project_dir, home, shaped
):
    roaming, local = shaped
    user = roaming / "Code" / "User"
    user.mkdir(parents=True)
    (user / "settings.json").write_text("{}\n", encoding="utf-8")
    (user / ".env").write_text("A=1\n", encoding="utf-8")
    (local / "Google" / "Chrome" / "User Data").mkdir(parents=True)
    named = [user / "settings.json", roaming, local, home, home / ".ssh" / "config"]
    message = "Look at " + ", ".join(f"`{one}`" for one in named) + "."
    client, _model = make_client([text("ok")])
    _pid, cid, _run = start(client, project_dir, message, mode="ask")
    read_list = client.get(f"/api/conversations/{cid}").json()["conversation"]["read_in"]
    assert [Path(one) for one in read_list] == [user.resolve()]  # (the file's folder alone)
    ws = Workspace(project_dir, also=[user.resolve()])
    assert same(ws.resolve(str(user / "settings.json")), user / "settings.json")
    with pytest.raises(WorkspaceError, match="secret"):
        ws.resolve(str(user / ".env"))

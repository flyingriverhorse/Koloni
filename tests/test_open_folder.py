"""K308: from a chat with no folder, "make a folder on my desktop and build X in it" makes the
folder, moves the chat there and goes on with the same message - `app.agent.open_folder`."""

import asyncio
import json
import os
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agent import open_folder
from app.agent.ctx import Ctx
from app.agent.open_folder import (
    APPS_OWN,
    ASKED,
    BY_ITSELF,
    HELD,
    HOLDS,
    IN_GIT,
    IN_PROJECT,
    NO,
    OPENED,
    YES,
)
from app.api import conversations, projects
from app.db.models import Attachment, Event, Message, Project, Run
from app.toolbox.tools import ToolError
from app.toolbox.tools_at_work import OPEN_FOLDER_PROMPT, PICK_A_FOLDER, SAID_AGAIN
from app.workspace import desktop
from tests.conftest import Gate
from tests.fakes import ScriptedModel
from tests.test_agent_writes import wait_status
from tests.test_attachments import attach
from tests.test_chat_flow import text, until
from tests.test_first_commit import hostile, linked, sha  # noqa: F401  (a fixture)
from tests.test_plain_chat_scenarios import OWN, folder, plain, say
from tests.test_questions import answer_next
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, call, names, spawn, step
from tests.test_spec_and_plan import WAYS

ASK = "make a folder on my desktop and build a repair shop page in it"
WRITE = step(call("write_file", {"path": "index.html", "content": "<h1>Hi</h1>\n"}, "w"))


@pytest.fixture(autouse=True)
def the_tests_folder_is_no_apps(monkeypatch):
    """Windows' temporary folder, where the tests' are, is in AppData."""
    monkeypatch.setattr(open_folder, "APPS_OWN", APPS_OWN - {"appdata"})


@pytest.fixture
def desk(tmp_path):
    """The user's Desktop, as it really is (macOS: /var is a link)."""
    (tmp_path / "desk").mkdir()
    return Path(os.path.realpath(tmp_path / "desk"))


def opens(path, id="o"):
    return step(call("open_folder", {"path": str(path)}, id))


def said_by(snap, name="open_folder"):
    return [(one["status"], one["result"]) for one in snap["tool_calls"] if one["name"] == name]


def snap_of(client, cid):
    return client.get(f"/api/conversations/{cid}").json()


def all_over(client, cid, runs=2):
    """The chat once that many turns are over."""

    def over():
        snap = snap_of(client, cid)
        ended = [one for one in snap["runs"] if one["status"] in ("completed", "failed")]
        return snap if len(ended) >= runs else None

    return until(over, 30)


def root_of(client, cid):
    pid = snap_of(client, cid)["conversation"]["project_id"]
    found = [one for one in client.get("/api/projects").json() if one["id"] == pid]
    return found[0]["root_path"] if found else None


@pytest.mark.parametrize("level", ["full_auto", "full_access"])
def test_a_new_folder_is_made_and_the_work_goes_on_in_it(make_client, desk, level):
    client, model = make_client(
        [opens(desk / "shop"), text("It goes on in there."), WRITE, text("Built.")]
    )
    cid = plain(client, permission_mode=level)
    first = say(client, cid, ASK)
    snap = all_over(client, cid)

    assert said_by(snap) == [("succeeded", OPENED.format(path=desk / "shop"))]
    assert (desk / "shop" / "index.html").read_text() == "<h1>Hi</h1>\n"
    assert root_of(client, cid) == str(desk / "shop")
    assert snap["questions"] == []
    assert [run["status"] for run in snap["runs"]] == ["completed", "completed"]
    assert snap["conversation"]["permission_mode"] == level
    # The page is told of the project with the chat's move: its tab has the name at once.
    with client.app.state.session_factory() as session:
        moves = session.scalars(select(Event).where(Event.type == "conversation.updated"))
        (project,) = [one.payload["project"] for one in moves if "project" in one.payload]
    assert (project["id"], project["name"]) == (snap["conversation"]["project_id"], "shop")
    # The user's message once more, marked as the first (the page shows it once).
    one, again = [m for m in snap["messages"] if m["role"] == "user"]
    assert (one["run_id"], one["again"]) == (first, None)
    assert (again["content"], again["again"]) == (ASK, one["id"])
    lines = [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    assert f"KOLONİ made {desk / 'shop'} and moved this chat there." in lines
    # The first answer had no tool for files, the second has all a project's has.
    before, after = names(model.tool_args[0]), names(model.tool_args[-1])
    assert "open_folder" in before and "write_file" not in before
    assert "open_folder" not in after and {"write_file", "run_command", "spawn_agent"} <= set(after)
    # Its model reads that this is no new message, and works by the project's instructions.
    assert OPEN_FOLDER_PROMPT in str(model.calls[0][0]["content"])
    system, *told = [str(m["content"]) for m in model.calls[-1]]
    assert OPEN_FOLDER_PROMPT not in system and str(desk / "shop") in system
    assert [ASK in one for one in told].count(True) == 2
    assert [SAID_AGAIN in one for one in told].count(True) == 1
    with client.app.state.session_factory() as session:
        run = session.scalars(select(Run).where(Run.id != first)).one()
        assert run.by_user and not run.woken


def test_an_empty_folder_is_opened_unasked_and_its_project_is_not_made_twice(make_client, desk):
    client, _model = make_client([opens(desk / "shop"), text("x"), text("y")])
    (desk / "shop").mkdir()
    pid = folder(client, desk / "shop")
    cid = plain(client)
    say(client, cid, ASK)
    snap = all_over(client, cid)
    assert snap["conversation"]["project_id"] == pid and snap["questions"] == []
    assert f"KOLONİ opened {desk / 'shop'} and moved this chat there." in [
        m["content"] for m in snap["messages"]
    ]


@pytest.mark.parametrize("level", ["full_auto", "full_access"])
def test_a_folder_that_holds_files_waits_for_the_users_yes(make_client, desk, level):
    client, _model = make_client([opens(desk / "shop"), text("x"), text("y")])
    (desk / "shop").mkdir()
    (desk / "shop" / ".hidden").write_text("mine")
    cid = plain(client, permission_mode=level)
    say(client, cid, ASK)
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    assert question["question"] == ASKED.format(path=desk / "shop", why=HOLDS)
    assert question["options"] == [YES, NO]
    assert root_of(client, cid) is None
    assert answer_next(client, cid, YES).status_code == 200
    snap = all_over(client, cid)
    assert root_of(client, cid) == str(desk / "shop")
    assert snap["runs"][-1]["status"] == "completed"


@pytest.mark.parametrize("word", [NO, "Open it, but only to look", "open it"])
def test_any_other_answer_leaves_everything_as_it_was(make_client, wait_run, desk, word):
    client, _model = make_client([opens(desk / "shop"), text("As you say.")])
    (desk / "shop").mkdir()
    (desk / "shop" / "a.txt").write_text("mine")
    cid = plain(client)
    run_id = say(client, cid, ASK)
    wait_status(client, cid, "waiting_approval")
    answer_next(client, cid, word)
    snap = wait_run(client, cid, run_id)
    ((status, result),) = said_by(snap)
    assert status != "succeeded" and word in result and "Do not open it another way" in result
    assert root_of(client, cid) is None and len(snap["runs"]) == 1
    assert os.listdir(desk / "shop") == ["a.txt"]
    assert client.get("/api/projects").json() == []


def test_a_folder_that_fills_after_the_look_is_asked_about_too(make_client, desk, monkeypatch):
    """The look says empty (or not there); before it is opened, something is in it."""
    client, _model = make_client([opens(desk / "shop"), text("x"), text("y")])
    looks, stays = [], open_folder._stays

    def filled(*args):
        looks.append(1)
        if len(looks) == 1:  # (between the look and the opening)
            (desk / "shop").mkdir()
            (desk / "shop" / "a.txt").write_text("mine")
        return stays(*args)

    monkeypatch.setattr(open_folder, "_stays", filled)
    cid = plain(client)
    say(client, cid, ASK)
    wait_status(client, cid, "waiting_approval")
    assert root_of(client, cid) is None
    answer_next(client, cid, YES)
    all_over(client, cid)
    assert root_of(client, cid) == str(desk / "shop")


def test_a_yes_is_for_the_folder_on_the_card_alone(make_client, wait_run, desk):
    """The path led to one folder on the card, and to another by the time of the yes."""
    for one in ("one", "two"):
        (desk / one).mkdir()
        (desk / one / "a.txt").write_text(one)
    link = desk / "link"
    linked(link, desk / "one")
    client, _model = make_client([opens(link), text("x")])
    cid = plain(client)
    run_id = say(client, cid, ASK)
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    assert question["question"] == ASKED.format(
        path=desk / "one", why=HOLDS
    )  # (where it really leads)
    os.rmdir(link) if sys.platform == "win32" else link.unlink()
    linked(link, desk / "two")
    answer_next(client, cid, YES)

    def second():
        asked = snap_of(client, cid)["questions"]
        return asked[1:] and asked[1]

    assert until(second)["question"] == ASKED.format(path=desk / "two", why=HOLDS)
    answer_next(client, cid, NO)
    wait_run(client, cid, run_id)
    assert root_of(client, cid) is None


@pytest.fixture
def moved_desktop(monkeypatch, tmp_path):
    """A home folder with no Desktop in it: the real one is elsewhere (OneDrive)."""
    home = Path(os.path.realpath(tmp_path)) / "me"
    real = home / "OneDrive" / "Masaüstü"
    real.mkdir(parents=True)
    for name in ("USERPROFILE", "HOME"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setattr(desktop, "desktop", lambda: real)
    return home, real


def test_the_desktop_is_the_real_one_wherever_it_is(make_client, moved_desktop):
    home, real = moved_desktop
    client, model = make_client([opens("~/Desktop/shop"), text("x"), text("y")])
    cid = plain(client)
    say(client, cid, ASK)
    all_over(client, cid)
    assert root_of(client, cid) == str(real / "shop") and (real / "shop").is_dir()
    assert not (home / "Desktop").exists()
    # The model is told where it is, with no user's name in it.
    told = str(model.calls[0][0]["content"])
    assert f"Their Desktop is ~{os.sep}OneDrive{os.sep}Masaüstü." in told and str(home) not in told


def test_what_is_read_as_the_real_desktop(moved_desktop, monkeypatch):
    home, real = moved_desktop
    usual = home / "Desktop"
    assert desktop.on_desktop(str(usual / "shop")) == str(real / "shop")
    assert desktop.on_desktop(str(usual)) == str(real)
    if sys.platform == "win32":
        assert desktop.on_desktop(str(home / "DESKTOP" / "shop")) == str(real / "shop")
        slashes = str(usual / "shop").replace("\\", "/")
        assert desktop.on_desktop(slashes) == str(real / "shop")
    for other in (home / "Desktop2" / "shop", home / "shop", usual / ".." / "shop", "shop"):
        assert desktop.on_desktop(str(other)) == str(other)
    usual.mkdir()  # (one is there: the path means that)
    assert desktop.on_desktop(str(usual / "shop")) == str(usual / "shop")
    usual.rmdir()
    monkeypatch.setattr(desktop, "desktop", lambda: None)
    assert desktop.on_desktop(str(usual / "shop")) == str(usual / "shop")
    assert desktop.desktop_told() is None


@pytest.fixture
def looked_up(monkeypatch, tmp_path):
    """`desktop`, asked anew with what the system holds put in: a home folder, and its record."""
    home = tmp_path / "me"
    home.mkdir()
    monkeypatch.setattr(desktop, "_home", lambda: home)
    return home, lambda found: (
        monkeypatch.setattr(desktop, "_recorded", lambda _home: found),
        desktop.desktop.__wrapped__(),
    )[1]


def test_where_the_desktop_is(looked_up, tmp_path):
    home, asked = looked_up
    assert asked(None) is None  # (a server: no such folder)
    assert asked(tmp_path / "gone") is None
    assert asked(home) is None  # (Linux: "no Desktop" is the home folder)
    assert asked(Path("//server/me/Desktop")) is None  # (a share: never looked at)
    (home / "Desktop").mkdir()
    assert asked(None) == home / "Desktop"
    (tmp_path / "D").mkdir()
    assert asked(tmp_path / "D") == tmp_path / "D"


def test_a_desktop_outside_the_home_folder_is_told_whole(looked_up, monkeypatch, tmp_path):
    monkeypatch.setattr(desktop, "desktop", lambda: tmp_path / "D")
    assert desktop.desktop_told() == str(tmp_path / "D")


@pytest.mark.parametrize(
    ("line", "found"),
    [
        ('XDG_DESKTOP_DIR="$HOME/Masaüstü"', "/home/me/Masaüstü"),
        ('# a\nXDG_MUSIC_DIR="$HOME/M"\nXDG_DESKTOP_DIR="/data/My Desk"\n', "/data/My Desk"),
        ('XDG_DESKTOP_DIR="$HOME/a\\"b"', '/home/me/a"b'),
        ('XDG_DESKTOP_DIR="$HOME/"', "/home/me"),
        ('#XDG_DESKTOP_DIR="$HOME/Desktop"', None),
        ('XDG_DESKTOP_DIR="Desktop"', None),
        ("", None),
    ],
)
def test_the_desktop_of_a_linux_record(line, found):
    assert desktop.xdg_desktop(line, Path("/home/me")) == (found and Path(found))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own record")
def test_windows_says_where_it_is():
    known = desktop._known_folder()  # (only read: nothing is made there)
    assert known is None or Path(known).is_absolute()


def spelled(desk):
    (desk / "Shop").mkdir()
    (desk / "Shop" / "a.txt").write_text("mine")
    yield str(desk / "x" / ".." / "Shop")
    yield str(desk / "Shop") + os.sep
    yield str(desk / "." / "Shop")
    if os.path.exists(desk / "SHOP"):  # (a file system that does not tell them apart)
        yield str(desk / "SHOP")
    if sys.platform == "win32":
        yield str(desk / "Shop").replace("\\", "/")


def test_no_other_spelling_gets_a_folder_with_files_past_its_card(make_client, desk):
    runner = make_client([])[0].app.state.runner
    (desk / "x").mkdir()
    for path in spelled(desk):
        root, there, why = open_folder._found(runner, path)
        assert root.samefile(desk / "Shop") and (there, why) == (True, HOLDS), path
        if sys.platform != "darwin":  # (macOS keeps the letters as they were written)
            assert root == desk / "Shop", path


@pytest.mark.parametrize(
    ("path", "its"),
    [
        ("C:/Users/me/Desktop/shop", False),
        ("C:/Users/me/shop", False),
        ("D:/work/shop", False),
        ("/home/me/shop", False),
        ("C:/Users/me/Documents/PowerShell", True),
        ("C:/Users/me/OneDrive/Belgeler/WindowsPowerShell/Modules/x", True),
        ("C:/Users/me/appdata/Roaming/Microsoft/Windows/Start Menu/Programs/Startup", True),
        ("C:/ProgramData/x", True),
        ("C:/Users/me/.kube", True),
        ("C:/Users/me/.vscode/extensions/x", True),
        ("/home/me/.config/autostart", True),
        ("/home/me/.config/git", True),
        ("/Users/me/Library/LaunchAgents", True),
        ("/Users/me/LIBRARY/LaunchAgents", True),
    ],
)
def test_where_programs_run_files_by_themselves(monkeypatch, path, its):
    monkeypatch.setattr(open_folder, "APPS_OWN", APPS_OWN)
    kind = PureWindowsPath if ":" in path else PurePosixPath
    assert open_folder._by_itself(kind(path).parts) is its


def asked_in(place, why):
    """`place`, under the Desktop, and why a folder there is asked about."""
    return pytest.param(place, why, id=place)


@pytest.mark.parametrize("there", [False, True])
@pytest.mark.parametrize(
    ("place", "why"),
    [
        asked_in("repo/newsub", IN_GIT),
        asked_in("repo/.github", f"{IN_GIT} {BY_ITSELF}"),
        asked_in("repo/.git/hooks", f"{IN_GIT} {BY_ITSELF}"),
        asked_in("worktree/deep/x", IN_GIT),
        asked_in("open/newsub", IN_PROJECT.format(name="open")),
        asked_in("open/.husky", f"{IN_PROJECT.format(name='open')} {BY_ITSELF}"),
        asked_in("Library/LaunchAgents", BY_ITSELF),
        asked_in("PowerShell", BY_ITSELF),
    ],
)
def test_a_new_or_empty_folder_in_such_a_place_waits_for_a_yes(
    make_client, wait_run, desk, place, why, there
):
    client, _model = make_client([opens(desk / place), text("As you say.")])
    (desk / "repo" / ".git").mkdir(parents=True)
    (desk / "worktree" / "deep").mkdir(parents=True)
    (desk / "worktree" / ".git").write_text("gitdir: elsewhere")  # (a file, in a worktree)
    (desk / "open").mkdir()
    folder(client, desk / "open")
    (desk / place).parent.mkdir(exist_ok=True)
    if there:
        (desk / place).mkdir()
    cid = plain(client, permission_mode="full_access")
    run_id = say(client, cid, ASK)
    (question,) = wait_status(client, cid, "waiting_approval")["questions"]
    assert question["question"] == ASKED.format(path=desk / place, why=why)
    answer_next(client, cid, NO)
    wait_run(client, cid, run_id)
    assert (desk / place).exists() is there and root_of(client, cid) is None


def test_a_yes_makes_a_new_folder_in_a_project_too(make_client, desk):
    client, _model = make_client([opens(desk / "repo" / "sub"), text("x"), text("y")])
    (desk / "repo" / ".git").mkdir(parents=True)
    cid = plain(client)
    say(client, cid, ASK)
    wait_status(client, cid, "waiting_approval")
    assert not (desk / "repo" / "sub").exists()
    answer_next(client, cid, YES)
    all_over(client, cid)
    assert root_of(client, cid) == str(desk / "repo" / "sub")


def test_a_yes_is_for_what_the_card_said_of_it(make_client, wait_run, desk):
    """Empty in a repository on the card, and by the time of the yes it holds files."""
    client, _model = make_client([opens(desk / "repo" / "sub"), text("x")])
    (desk / "repo" / ".git").mkdir(parents=True)
    (desk / "repo" / "sub").mkdir()
    cid = plain(client)
    run_id = say(client, cid, ASK)
    wait_status(client, cid, "waiting_approval")
    (desk / "repo" / "sub" / "a.txt").write_text("mine")
    answer_next(client, cid, YES)
    second = until(lambda: snap_of(client, cid)["questions"][1:])[0]
    assert f"{HOLDS} {IN_GIT}" in second["question"]
    answer_next(client, cid, NO)
    wait_run(client, cid, run_id)
    assert root_of(client, cid) is None


def test_over_the_budget_nothing_is_opened(make_client, wait_run, desk, monkeypatch):
    """As since the message was sent: its own check (`conversations.over_budget`) let it through."""
    client, _model = make_client([opens(desk / "shop"), text("You are over it.")])
    cid = plain(client)
    monkeypatch.setattr("app.api.usage.over_budget", lambda *_a: "over its budget")
    run_id = say(client, cid, ASK)
    ((status, result),) = said_by(wait_run(client, cid, run_id))
    assert status == "failed" and "KOLONİ is over its budget" in result
    assert not (desk / "shop").exists() and root_of(client, cid) is None


@pytest.mark.parametrize("how", ["stopped", "ended"])
def test_an_answer_that_is_over_opens_nothing(make_client, wait_run, desk, how):
    """A CLI's call is a request of its own: it may come through after its answer was stopped."""
    client, _model = make_client([text("Hi.")])
    cid = plain(client)
    run_id = say(client, cid, ASK)
    wait_run(client, cid, run_id)
    runner = client.app.state.runner
    until(lambda: run_id not in runner._tasks)
    if how == "stopped":  # (its task is ending still)
        runner._tasks[run_id] = SimpleNamespace(done=lambda: False, cancelling=lambda: 1)
    ctx = Ctx(run_id, cid, None, "lead", "Lead", (), 0, name="Lead")
    with pytest.raises(ToolError, match="this answer is over"):
        open_folder._opened(runner, ctx, str(desk / "shop"), None)
    runner._tasks.pop(run_id, None)
    assert not (desk / "shop").exists() and root_of(client, cid) is None


def test_what_fails_after_the_move_leaves_the_folder(make_client, wait_run, desk, monkeypatch):
    client, _model = make_client([opens(desk / "shop"), text("x"), text("y")])
    monkeypatch.setattr(open_folder, "run_out", broken)
    cid = plain(client)
    say(client, cid, ASK)
    all_over(client, cid)
    assert (desk / "shop").is_dir() and root_of(client, cid) == str(desk / "shop")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows drops them")
@pytest.mark.parametrize("ending", [".", " .", "::$DATA", ":x", "\\con"])
def test_a_name_windows_would_write_as_another_is_refused(desk, ending):
    (desk / "shop").mkdir()
    with pytest.raises(ValueError, match="is not opened"):
        open_folder._found(None, str(desk / "shop") + ending)


def refused(desk, home):
    home.mkdir(exist_ok=True)
    (desk / "file.txt").write_text("x")
    linked(desk / "to-home", home)
    return {
        "~": "cannot be opened",
        Path(desk.anchor): "cannot be opened",
        "//server/share/shop": "is not the full path",
        "shop": "is not the full path",
        "": "give the folder's full path",
        desk / "gone" / "shop": "KOLONİ makes only the last folder",
        desk / "file.txt": "is not an existing folder",
        desk / "file.txt" / "shop": "KOLONİ makes only the last folder",
        desk / "to-home": "cannot be opened",
        desk / "a\u202eb": "cannot be seen",
        desk / "a\nIt is empty": "cannot be seen",
        desk / "a\rb": "cannot be seen",
        f"{desk / 'a'}\0b": "is not the full path",
    }


def test_what_is_never_opened_is_refused_and_the_chat_stays(make_client, wait_run, desk):
    never = refused(desk, Path.home())
    held = sorted(os.listdir(desk))
    steps = [opens(path, f"o{at}") for at, path in enumerate(never)]
    client, _model = make_client([*steps, text("None of them.")])
    cid = plain(client, permission_mode="full_access")
    snap = wait_run(client, cid, say(client, cid, ASK))
    for (path, why), (status, result) in zip(never.items(), said_by(snap), strict=True):
        assert status == "failed" and why in result, (path, result)
    assert root_of(client, cid) is None and len(snap["runs"]) == 1
    assert sorted(os.listdir(desk)) == held
    assert client.get("/api/projects").json() == []


def broken(*_args):
    raise OSError("the disk is full")


@pytest.mark.parametrize("there", [False, True])
def test_a_failure_takes_back_the_folder_koloni_made_and_no_other(
    make_client, wait_run, desk, monkeypatch, there
):
    if there:
        (desk / "shop").mkdir()
    monkeypatch.setattr(conversations, "said_again", broken)
    client, _model = make_client([opens(desk / "shop"), text("It did not work.")])
    cid = plain(client)
    snap = wait_run(client, cid, say(client, cid, ASK))
    ((status, result),) = said_by(snap)
    assert status == "failed" and "the disk is full" in result
    assert (desk / "shop").exists() is there
    assert root_of(client, cid) is None and len(snap["runs"]) == 1
    assert client.get("/api/projects").json() == []


def test_the_answer_that_opened_it_does_nothing_more(make_client, desk):
    client, _model = make_client(
        [
            step(
                call("open_folder", {"path": str(desk / "shop")}, "o"),
                call("spawn_agent", {"role": "Coder", "task": "build it"}, "s"),
                call("open_folder", {"path": str(desk / "other")}, "o2"),
            ),
            text("x"),
            text("y"),
        ]
    )
    cid = plain(client)
    say(client, cid, ASK)
    snap = all_over(client, cid)
    first, second = said_by(snap)
    assert first[0] == "succeeded" and second[0] != "succeeded" and HELD in second[1]
    ((status, result),) = said_by(snap, "spawn_agent")
    assert status != "succeeded" and HELD in result
    assert not (desk / "other").exists()
    assert len(snap["agents"]) == 2  # (an Orchestrator each)


def test_a_stop_after_it_leaves_the_folder_and_starts_nothing(make_client, wait_run, desk):
    gate = Gate()
    client, model = make_client([opens(desk / "shop"), gate.step(text("x"))])
    cid = plain(client)
    run_id = say(client, cid, ASK)
    until(lambda: root_of(client, cid))
    client.post(f"/api/runs/{run_id}/cancel", headers=OWN)
    snap = until(
        lambda: (
            (snap := snap_of(client, cid))
            and [run["status"] for run in snap["runs"]] == ["cancelled"] * 2
            and snap
        )
    )
    assert (desk / "shop").is_dir() and len(model.calls) == 2
    assert snap["runs"][-1]["started_at"] is None


def test_what_the_user_queued_meanwhile_comes_after(make_client, desk):
    gate = Gate()
    client, _model = make_client(
        [gate.step(opens(desk / "shop")), text("x"), text("built"), text("and blue")]
    )
    cid = plain(client)
    say(client, cid, ASK)
    client.post(f"/api/conversations/{cid}/messages", json={"content": "in blue"}, headers=OWN)
    gate.release()
    snap = all_over(client, cid, 3)
    with client.app.state.session_factory() as session:
        query = select(Message.content).join(Run).where(Message.role == "user")
        assert session.scalars(query.order_by(Run.started_at)).all() == [ASK, ASK, "in blue"]
    assert root_of(client, cid) == str(desk / "shop")
    assert [run["status"] for run in snap["runs"]] == ["completed"] * 3


def test_a_file_sent_with_it_is_told_of_in_the_folder_too(make_client, desk):
    client, model = make_client([opens(desk / "shop"), text("x"), text("y")])
    cid = plain(client)
    sent = attach(client, cid, "prices.txt", b"a bike: 30\n").json()
    body = {"content": ASK, "attachments": [sent["id"]]}
    posted = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)
    assert posted.status_code == 201, posted.text
    all_over(client, cid)
    assert "prices.txt" in str(model.calls[-1])
    with client.app.state.session_factory() as session:
        assert session.scalars(select(Attachment)).one().conversation_id == cid


def test_a_sub_agent_at_work_keeps_the_chat_where_it_is(make_client, wait_run, desk):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [
                step(
                    call(
                        "spawn_agent",
                        {"role": "Researcher", "task": "look", "background": True},
                        "s",
                    )
                ),
                opens(desk / "shop"),
                text("x"),
                text("y"),
            ],
            "Researcher": [gate.step(text("Looked."))],
        }
    )
    cid = plain(client)
    say(client, cid, ASK)
    ((status, result),) = until(lambda: [one for one in said_by(snap_of(client, cid)) if one[1]])
    gate.release()
    assert status == "failed" and "Researcher is still at work" in result
    assert not (desk / "shop").exists()


def test_who_has_it_not(make_client, wait_run, project_dir, desk):
    """Not a chat with a folder, nor a sub-agent."""
    call_it = opens(desk / "shop")
    client, model = make_client(
        {
            "Lead": [
                *(call_it, text("no")),  # in a project
                *(spawn("Coder", "build it"), text("done")),  # by its sub-agent
            ],
            "Coder": [call_it, text("no")],
        }
    )
    cid, run_id = begin(client, project_dir)
    ((status, _said),) = said_by(wait_run(client, cid, run_id))
    assert status != "succeeded" and "open_folder" not in names(model.tool_args[0])

    cid = plain(client)
    ((status, _said),) = said_by(wait_run(client, cid, say(client, cid, ASK)))
    assert status != "succeeded"
    coders = [
        (names(tools), str(sent[0]["content"]))
        for sent, tools in zip(model.calls, model.tool_args, strict=True)
        if "You are the Coder" in str(sent[0]["content"])
    ]
    assert len(coders) == 2 and all("open_folder" not in has for has, _told in coders)
    assert all(PICK_A_FOLDER in told for _has, told in coders)
    assert not (desk / "shop").exists()


@pytest.mark.parametrize(
    ("turn", "its"),
    [
        ({"by_user": True}, True),
        ({"by_user": False}, False),
        ({"by_user": True, "woken": True}, False),
        ({"by_user": True, "task_id": "t"}, False),
        ({"by_user": True, "users_click": True}, False),
        ({"by_user": True, "plan_turn": True}, False),
    ],
    ids=lambda one: " ".join(one) if isinstance(one, dict) else "",
)
def test_no_answer_but_the_messages_own_has_it(make_client, turn, its):
    client, _model = make_client([])
    cid = plain(client)
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed", **turn)
        session.add(run)
        session.commit()
        ctx = Ctx(run.id, cid, None, "lead", "Lead", (), 0, name="Lead")
    runner = client.app.state.runner
    assert open_folder.offered(runner, ctx) is its
    if not its:  # (nor may it call it unasked)
        with pytest.raises(ToolError, match="is not for this answer"):
            asyncio.run(open_folder.open_folder(runner, ctx, "o", {"path": "~/shop"}))


def test_a_new_project_gets_its_first_commit(make_client, desk, monkeypatch, hostile):  # noqa: F811
    monkeypatch.setattr(projects, "FIRST_ON_ADD", True)
    client, _model = make_client([opens(desk / "shop"), text("x"), text("y")])
    cid = plain(client)
    say(client, cid, ASK)
    all_over(client, cid)
    with client.app.state.session_factory() as session:
        project = session.scalars(select(Project)).one()
        assert (desk / "shop" / ".git").is_dir(), project.git_start
        assert sha(desk / "shop"), project.git_start


@WAYS
def test_every_cli_has_it_and_goes_on_in_the_folder(chat, kind, native, desk):  # noqa: F811
    """A native CLI speaks in a chat with no folder as its talker, and works natively in the one
    opened."""
    chat.client.headers["Origin"] = OWN["Origin"]
    if native and kind != "copilot":  # (its talker is the client it runs with too)
        talker = ScriptedModel([opens(desk / "shop"), text("In there.")])
        chat.cli.talker = lambda: talker
        chat.stand.plan([{"say": "Built."}])
    else:
        way = "koloni" if kind == "codex" else "call"
        args = {"path": str(desk / "shop")}
        chat.stand.plan([{way: "open_folder", "args": args}, {"say": "In there."}])
    cid = plain(chat.client, provider_id=chat.provider)
    say(chat.client, cid, ASK)
    snap = all_over(chat.client, cid)
    assert said_by(snap)[0] == ("succeeded", OPENED.format(path=desk / "shop"))
    assert root_of(chat.client, cid) == str(desk / "shop")
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    # Its turn there is a new session's, told once more what the user wrote, and that it is no new word.
    told = json.dumps(SAID_AGAIN)[1:-1]
    assert told in chat.stand.record()["stdin"] or SAID_AGAIN in chat.stand.record()["stdin"]

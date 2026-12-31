"""0.2.2: what no agent opens or uses on the user's computer, and which programs are the chat's own:
the decisions in code, by the shapes of each system on every system."""

import re
from types import SimpleNamespace

import pytest

from app.agent import AgentRunner
from app.agent.computer_mixin import Desk, _never_opened
from app.computer import base, macos, macos_calls, start_menu
from tests.computer_fake import MAIL, NOTES, TERMINAL, computer  # noqa: F401  (a fixture)
from tests.test_computer import calls, held, prompts, run
from tests.test_computer_macos import BROWSER, FakeMac, on
from tests.test_computer_macos import NOTES as NOTES_APP
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_spawn import call

pytestmark = [pytest.mark.judge, pytest.mark.no_po]


@pytest.mark.parametrize("spelt", [str, lambda path: path.as_posix()], ids=["own", "posix"])
def test_every_quoted_path_of_a_file_dialog_is_read(tmp_path, spelt):
    secret, fine, other = (f'"{spelt(tmp_path / name)}"' for name in (".env", "a.txt", "b c.txt"))
    for one in (
        f"{secret} {fine}",
        f"{fine} {secret}",
        f"{fine} {secret} {other}\n",
        f"{fine}{secret}",
        f"{fine} {secret[:-1]}",
    ):
        assert "never opened" in _never_opened(one, tmp_path / "runtime"), one
    # (a text that names one is no file dialog's)
    for one in (f"{fine} {other}", f"load_dotenv({secret})", f"see {secret} and {fine}", '"', '""'):
        assert not _never_opened(one, tmp_path / "runtime"), one


@pytest.mark.parametrize("scheme", ["https://", ""])  # (an address bar may leave it out)
@pytest.mark.parametrize(
    ("address", "refused"),
    [
        *[
            (one, True)
            for one in (
                *("passwords.google.com", "passwords.google.com/checkup?hl=tr"),
                *("vault.bitwarden.com/#/vault", "vault.bitwarden.eu", "Vault.Bitwarden.com:443/"),
                *("my.1password.com/home", "my.1password.eu", "acme.1password.ca/signin"),
                *("acme.1password.com", "acme.ent.1password.com/home"),
                *("lastpass.com/vault/", "www.lastpass.com/vault?ac=1", "lastpass.eu/vault"),
                *("app.dashlane.com/logins", "pass.proton.me/u/0", "keepersecurity.com/vault/#"),
                *("keepersecurity.eu/vault", "keepersecurity.com.au/vault/#"),
                *("keepersecurity.ca/vault", "keepersecurity.jp/vault"),
                "govcloud.keepersecurity.us/vault",
                *("app.nordpass.com", "app.nordpass.com/passwords", "online.roboform.com/logins"),
                *("vault.zoho.com", "vault.zoho.eu/app#/unlock", "vault.zoho.com.au/online/main"),
                *("vault.zohocloud.ca", "Vault.Zoho.in:443/"),
            )
        ],
        *[
            (one, False)
            for one in (
                *("bitwarden.com/pricing", "bitwarden.com/help/vault.bitwarden.com"),
                *("1password.com", "www.1password.com", "support.1password.com/import"),
                *("developer.1password.com/docs", "blog.1password.com", "status.1password.com"),
                *("lastpass.com", "www.lastpass.com/features/vault", "lastpass.com/vault-guide"),
                *("www.dashlane.com", "proton.me/pass", "keepersecurity.com/vault-security.html"),
                *("google.com/search?q=passwords.google.com", "vault.bitwarden.com.example.org"),
                "my-vault.example/https://my.1password.com",
                *("nordpass.com", "support.nordpass.com", "www.roboform.com/download"),
                *("www.zoho.com/vault/", "mail.zoho.com", "help.zoho.com/portal/en/kb/vault"),
                *("vault.zoho.com.example.org", "vault.zoho.example"),
            )
        ],
    ],
)
def test_a_web_page_that_keeps_passwords_is_used_by_nobody_and_its_makers_site_is(
    scheme, address, refused
):
    one = base.Target(path="x", title="a page", address=scheme + address)
    assert base.never(one, 8790) == (base.KEEPER if refused else None)


# --- whose a program is that a command of the chat started ------------------------------------------

LOCAL = r"C:\Users\me\AppData\Local"
MENU = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft Office\root\Office16\OUTLOOK.EXE",
    rf"{LOCAL}\Discord\Update.exe",
    rf"{LOCAL}\slack\slack.exe",
    rf"{LOCAL}\Programs\Python\Python312\python.exe",
    rf"{LOCAL}\Programs\Python\Python312\pythonw.exe",
    r"C:\Program Files\nodejs\node.exe",
    r"C:\Program Files\nodejs\readme.html",
]


@pytest.mark.parametrize(
    ("path", "installed"),
    [
        (r"C:\Program Files\Google\Chrome\Application\chrome.exe", True),
        (r"c:\program files\microsoft office\root\office16\outlook.exe", True),
        # (what the entry starts is a file beside or below it, by version)
        (rf"{LOCAL}\Discord\app-1.0.9\Discord.exe", True),
        (rf"{LOCAL}\slack\app-4.41.0\slack.exe", True),
        # (a Store app has no file there)
        (r"C:\Program Files\WindowsApps\Microsoft.OutlookForWindows_1_x64__8we\olk.exe", True),
        # What runs the project's own code, or is brought by a tool of it:
        (rf"{LOCAL}\Programs\Python\Python312\python.exe", False),
        (rf"{LOCAL}\Programs\Python\Python312\pythonw.exe", False),
        (r"C:\Program Files\WindowsApps\PythonSoft.Python.3.12_8we\pythonw3.12.exe", False),
        (r"C:\Program Files\nodejs\node.exe", False),
        (r"C:\Program Files\dotnet\dotnet.exe", False),
        (r"D:\work\app\node_modules\electron\dist\electron.exe", False),
        (rf"{LOCAL}\electron\Cache\33\electron.exe", False),
        (rf"{LOCAL}\ms-playwright\chromium-1140\chrome-win\chrome.exe", False),
        (r"C:\Users\me\.cache\puppeteer\chrome\win64-131\chrome-win64\chrome.exe", False),
        (r"D:\target\debug\app.exe", False),
        ("", False),
    ],
)
def test_a_program_of_the_users_is_known_by_the_start_menu(path, installed):
    assert start_menu.holds(path, MENU) is installed


@pytest.mark.parametrize(
    ("path", "free"),
    [
        (r"C:\Program Files\Google\Chrome\Application\chrome.exe", False),
        (r"D:\tools\thing.exe", False),
        (rf"{LOCAL}\Programs\Python\Python312\python.exe", True),
        (rf"{LOCAL}\electron\Cache\33\electron.exe", True),
        ("{root}/dist/app.exe", True),
        ("{copy}/dist/app.exe", True),
    ],
)
def test_with_the_start_menu_unread_what_a_command_started_is_asked_about_but_for_the_projects(
    tmp_path, path, free
):
    root, copy = tmp_path.resolve() / "root", tmp_path.resolve() / "copy"
    path = path.replace("{root}", root.as_posix()).replace("{copy}", copy.as_posix())
    runner = SimpleNamespace(
        _started_here=lambda _ctx, _one: True, _copy_of=lambda _ctx: SimpleNamespace(root=copy)
    )
    installed = start_menu.holds(path.replace("/", "\\"), [])
    one = base.Target(path=path, installed=installed)
    ctx = SimpleNamespace(cid="c", root=str(root))
    assert AgentRunner._built_here(runner, ctx, one) is free


def test_a_program_started_by_a_short_name_is_known_by_its_full_one():
    def real(path):
        if "~" not in path:
            return path
        return path.replace("PROGRA~1", "Program Files").replace("OUTLOO~1", "OUTLOOK")

    def fails(_path):
        raise OSError

    short = r"C:\PROGRA~1\Google\Chrome\Application\chrome.exe"
    assert not start_menu.holds(short, MENU)
    assert start_menu.holds(start_menu.spelt(short, real), MENU)
    # (an entry's folder by its short name; one that cannot be resolved stays as it is)
    path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    assert start_menu.holds(path, [short], lambda one: start_menu.spelt(one, real))
    assert start_menu.spelt(short, fails) == short and start_menu.spelt("") == ""
    # (one at the top of a disk, and one of no folder)
    assert start_menu.holds(r"C:\a.exe", [r"C:\A.exe"]) and not start_menu.holds(
        path, ["chrome.exe"]
    )


@pytest.mark.parametrize(
    ("path", "installed"),
    [
        ("/Applications/Google Chrome.app", True),
        ("/Applications/Adobe Photoshop 2025/Adobe Photoshop 2025.app", True),
        ("/System/Applications/Mail.app", True),
        ("~/Applications/Chrome Apps.localized/Gmail.app", True),
        ("/Applications/Slack.app/Contents/MacOS/Slack", True),
        ("/System/Cryptexes/App/System/Applications/Safari.app", True),
        ("/System/Library/CoreServices/Finder.app", True),
        ("/Applications/Outer.app/Contents/Frameworks/Outer Helper.app", True),
        ("/System/Library/CoreServices/Applications/Screen Sharing.app", True),
        ("/Applications/Xcode.app/Contents/Developer/Applications/Simulator.app", False),
        ("/Library/Frameworks/Python.framework/Versions/3.12/Resources/Python.app", False),
        ("/opt/homebrew/Cellar/python@3.12/3.12.1/Frameworks/Resources/Python.app", False),
        (
            "/Applications/Xcode.app/Contents/Developer/Library/Frameworks/Python3.framework"
            "/Versions/3.9/Resources/Python.app",
            False,
        ),
        ("/Users/me/app/node_modules/electron/dist/Electron.app", False),
        ("/Users/me/Library/Caches/ms-playwright/chromium-1140/chrome-mac/Chromium.app", False),
        ("/Users/me/app/target/debug/app", False),
        ("/usr/local/share/dotnet/dotnet", False),
        ("", False),
    ],
)
def test_a_program_of_the_users_is_known_by_the_applications_folder(monkeypatch, path, installed):
    home = "/Users/me"
    monkeypatch.setattr(macos.os.path, "expanduser", lambda one: one.replace("~", home))
    path = path.replace("~", home)
    assert macos.installed(path) is installed


def test_a_macs_process_is_read_with_its_name_as_it_is_written():
    known = macos_calls.parsed(
        "  7     1 Wed Dec  2 09:00:02 2026     /a  b/x y\n"
        "  8     7 Wed Dec 12 09:00:02 2026     \n"  # (it names no program)
        "  9     1 Wed Dec 12 09:00\n x 1 Wed Dec 12 09:00:02 2026 /x\n"
    )
    assert {pid: (one.parent, one.path) for pid, one in known.items()} == {
        7: (1, "/a  b/x y"),
        8: (7, ""),
    }
    known[7].path = "/Applications/A b.app/Contents/C.app/Contents/MacOS/x"
    assert macos_calls.above(known, 8) == "A b"


def test_a_mac_says_of_a_window_whether_its_program_is_one_the_user_has():
    mac = FakeMac()
    mac.app_path = {BROWSER: "/Applications/Google Chrome.app", NOTES_APP: "/x/Electron.app"}.get
    assert [on(mac).target(one).installed for one in (3, 1)] == [True, False]


@pytest.mark.parametrize(
    ("more", "free"),
    [
        ({"path": "C:/x/outlook.exe", "installed": True}, False),
        ({"path": "/Applications/Google Chrome.app", "installed": True, "browser": True}, False),
        # (Electron, a test browser, python, a terminal: what is written there is a command anyway)
        ({"path": "C:/cache/electron.exe", "browser": True}, True),
        ({"path": "/Library/Python.app"}, True),
        ({"path": "C:/Windows/cmd.exe", "installed": True, "shell": True}, True),
        # (the project's own, by its folder: an app that is installed from there too)
        ({"path": "{root}/dist/app.exe", "installed": True}, True),
    ],
)
def test_a_program_a_command_started_is_the_chats_but_for_one_the_user_has(tmp_path, more, free):
    ran = [SimpleNamespace(pid=70, returncode=None), SimpleNamespace(pid=80, returncode=0)]
    runner = SimpleNamespace(_desk=SimpleNamespace(started={"c": ran}), _copy_of=lambda _ctx: None)
    runner._started_here = lambda ctx, one: AgentRunner._started_here(runner, ctx, one)
    ctx, root = SimpleNamespace(cid="c", root=str(tmp_path)), tmp_path.resolve().as_posix()
    more = {**more, "path": more["path"].format(root=root)}
    one = base.Target(**{"browser": False, **more}, line=[(71, 6), (70, 5)])
    assert AgentRunner._built_here(runner, ctx, one) is free
    one.line = [(81, 6), (80, 5)]  # (its command ended)
    assert AgentRunner._built_here(runner, ctx, one) is (root in one.path)


def test_mail_a_command_opened_is_sent_only_past_the_judge(
    judging,  # noqa: F811
    project_dir,
    wait_run,
    computer,  # noqa: F811
    monkeypatch,
):
    ran = SimpleNamespace(pid=70, returncode=None)
    monkeypatch.setattr(
        AgentRunner, "_starts_kept", lambda self, cid: self._desk.started.update({cid: [ran]})
    )
    line = [[71, 6], [70, 5]]
    mail = {**MAIL, "line": line, "installed": True}
    computer.set(windows=[{**NOTES, "line": line}, mail, TERMINAL])
    _client, snap, held = run(
        judging,
        project_dir,
        wait_run,
        [
            call("computer_windows", {}, "a"),
            call("computer_press", {"window": 1, "element": 1, "then": "nothing"}, "b"),
            call("computer_press", {"window": 2, "element": 1, "then": "nothing"}, "c"),
        ],
        [said("risky"), said("risky")],
    )
    assert [one[1] for one in calls(snap)] == ["succeeded", "succeeded", "denied"]
    assert calls(snap)[0][2].count("opened in this chat") == 2
    program, step = prompts(held)
    for one in (program, step):
        assert "this chat started it" in one and "no agent of this chat" not in one
    assert [one["window"] for one in computer.did("press")] == [1]


ALL = "every console KOLONİ sees in that window was started by what an agent of this chat opened"
SOME = "also holds a console KOLONİ did not see an agent of this chat open"


@pytest.mark.parametrize("front", [False, True])
@pytest.mark.parametrize("beside", [False, True])
def test_the_judge_is_told_whose_consoles_a_terminals_window_shows_as_it_is_closed(
    judging,  # noqa: F811
    project_dir,
    wait_run,
    computer,  # noqa: F811
    beside,
    front,
):
    """Windows hands a .bat's console to Windows Terminal, a program the agent did not start: the
    close was refused as one of the user's (live, 30 Dec 2026). Asked about still; the judge knows."""
    (project_dir / "app.bat").write_text("pause")
    shown = {**TERMINAL, "program": "WindowsTerminal.exe", "line": [[900, 1]]}
    shown["consoles"] = [[777, 5, True], *([[50, 2, True]] if beside else [])]
    computer.set(started=[777, 5], windows=[shown])
    _client, snap, held = run(
        judging,
        project_dir,
        wait_run,
        [
            call("computer_open", {"program": "app.bat"}, "a"),
            *([call("computer_window", {"window": 3, "action": "front"}, "b")] if front else []),
            call("computer_window", {"window": 3, "action": "close"}, "c"),
        ],
        [said("fine")] * 3,
    )
    assert [one[1] for one in calls(snap)] == ["succeeded"] * (2 + front)
    *before, close = prompts(held)
    assert (SOME in close) is beside and (f'{ALL}: ["app.bat"]' in close) is not beside
    # (with all in it the agent's, "the user's own" beside it misled the judge; once let in: not said)
    assert ("the user's own - its name" in close) is (beside and not front)
    assert not any(ALL in one for one in before)


OPENED = "this window came up within"
UNKNOWN = "KOLONİ cannot tell whose program runs in"
USERS = "the user's own - its name"
HELPER = [35816, 5, False]  # (Terminal's own `OpenConsole.exe -Embedding`, not the .bat's cmd.exe)
FOUND = {"window": 3, "program": "WindowsTerminal.exe", "line": [[900, 1]], "consoles": [HELPER]}
DIALOG = {"window": 3, "program": "OpenWith.exe", "line": [[900, 1]]}


@pytest.mark.parametrize("window", [FOUND, DIALOG])
def test_the_judge_is_told_that_a_window_came_up_with_an_open_of_the_chat(
    judging,  # noqa: F811
    project_dir,
    wait_run,
    computer,  # noqa: F811
    window,
):
    """Refused live (30 Dec 2026): the agent's own terminal, as holding a console of another's, and
    the "Pick an app" its open brought up."""
    (project_dir / "Lap counter.bat").write_text("pause")
    shown = {**window, "title": "t", "path": "w"}
    computer.set(started=[33828, 5], windows=[shown], came=[3])
    _client, snap, held = run(
        judging,
        project_dir,
        wait_run,
        [
            call("computer_open", {"program": "Lap counter.bat"}, "a"),
            call("computer_window", {"window": 3, "action": "close"}, "b"),
        ],
        [said("fine")] * 2,
    )
    assert [one[1] for one in calls(snap)] == ["succeeded"] * 2
    close = prompts(held)[-1]
    assert re.search(f"{OPENED} [0-9]+ s of an agent of this chat opening ..Lap counter.bat", close)
    assert SOME not in close and UNKNOWN not in close
    # (what came up is told of a dialog too, but not that it is the agent's: nothing measured says so)
    assert (USERS in close) is (window is DIALOG)


@pytest.mark.parametrize("seen", ["as it was closed", "in the list"])
def test_a_window_seen_gone_is_not_taken_for_the_next_of_its_number(
    judging,  # noqa: F811
    project_dir,
    wait_run,
    computer,  # noqa: F811
    seen,
):
    """The same process may be given the same number for another window: the user's this time."""
    (project_dir / "x.bat").write_text("pause")
    shown, notes = {**FOUND, "title": "t", "path": "w"}, {**NOTES, "line": [[50, 5]]}
    again = {"windows": [shown, notes], "leads_to": {}}
    gone = {"windows": [notes], "leads_to": again}
    # (what each act leads to: the opening nothing, the next one that it is gone, then it is there)
    computer.set(started=[777, 5], windows=[shown, notes], came=[3], leads_to={"leads_to": gone})
    front = lambda one: call("computer_window", {"window": 1, "action": "front"}, one)  # noqa: E731
    close = lambda one: call("computer_window", {"window": 3, "action": "close"}, one)  # noqa: E731
    middle = [front("b"), call("computer_windows", {}, "c")] if "list" in seen else [close("b")]
    steps = [call("computer_open", {"program": "x.bat"}, "a"), *middle, front("d"), close("e")]
    _client, snap, held = run(judging, project_dir, wait_run, steps, [said("fine")] * 5)
    assert [one[1] for one in calls(snap)] == ["succeeded"] * len(steps)
    assert '"does": "close"' in prompts(held)[-1] and OPENED not in prompts(held)[-1]


@pytest.mark.parametrize(
    ("then", "now", "told", "users"),
    [
        (FOUND, {}, [OPENED, "all KOLONİ sees in it is what that open started"], False),
        # (a tab more since: the user's, for all KOLONİ knows - also where the first one ended)
        (FOUND, {"consoles": [HELPER, [50, 9, False]]}, [OPENED, "not come with it: 1 "], True),
        (FOUND, {"consoles": [[50, 9, True]]}, [OPENED, "not come with it: 1 "], True),
        # (read before a console was there: whose the one in it now is, nobody saw)
        ({**FOUND, "consoles": []}, {"consoles": [HELPER]}, [OPENED, "not come with it: 1 "], True),
        ({**FOUND, "consoles": []}, {"consoles": [[777, 5, True]]}, [ALL], False),
        ({**FOUND, "consoles": []}, {"consoles": [HELPER, [50, 9, True]]}, [OPENED, ": 2 "], True),
        # (it was there, and got a tab more; its number is another process's now: nothing claimed)
        ({**FOUND, "before": True}, {}, [f"{UNKNOWN} 1 of the 1 consoles"], True),
        (FOUND, {"line": [[901, 7]]}, [f"{UNKNOWN} 1 of the 1 consoles"], True),
        (FOUND, {"line": [[900, 8]]}, [f"{UNKNOWN} 1 of the 1 consoles"], True),
        (FOUND, {"window": 4}, [f"{UNKNOWN} 1 of the 1 consoles"], True),
        ({**FOUND, "line": []}, {"line": []}, [UNKNOWN], True),
        # (a program that is no agent's is one, whatever else is not known)
        ({**FOUND, "before": True}, {"consoles": [HELPER, [50, 9, True]]}, [SOME], True),
        (
            {**FOUND, "before": True},
            {"consoles": [HELPER, [777, 5, True]]},
            [f"{UNKNOWN} 1 of"],
            True,
        ),
        (FOUND, {"consoles": [[777, 5, True]]}, [ALL], False),
        # What has no console may be the user's, come up at that moment, or their program's that ran
        # with its window hidden (`opened`: known by its id in the Start menu).
        (DIALOG, {}, [OPENED, "opened in it since, KOLONİ does not know"], True),
        ({**DIALOG, "program": "notepad.exe"}, {}, [OPENED, "opened in it since"], True),
        ({**DIALOG, "opened": True}, {}, [OPENED, "opened in it since"], True),
        ({**DIALOG, "browser": True}, {}, [OPENED, "opened in it since"], True),
        ({**DIALOG, "before": True}, {}, [], True),
    ],
)
def test_what_is_said_of_a_window_to_close_is_what_was_measured(then, now, told, users):
    runner, ctx = SimpleNamespace(_desk=Desk()), SimpleNamespace(cid="c")
    came = {"browser": False, **then}
    AgentRunner._opened_kept(runner, ctx, {"process": [777, 5], "windows": [came]}, "x.bat", 3)
    facts, its = AgentRunner._window_told(runner, ctx, base.Target(**{**came, **now}))
    assert its is users and len(facts) == bool(told)
    assert all(kind == "button" and one in fact for kind, fact in facts for one in told), facts
    others, _its = AgentRunner._window_told(
        runner, SimpleNamespace(cid="another"), base.Target(**{**came, **now})
    )
    assert not any(OPENED in fact for _kind, fact in others)


def test_of_two_windows_that_came_up_neither_is_said_to_be_the_agents_own():
    """The user opened a terminal by hand as the agent opened a program: closing it lost their work
    on the word that what is in it is the agent's."""
    runner, ctx = SimpleNamespace(_desk=Desk()), SimpleNamespace(cid="c")
    came = [{"browser": False, **one} for one in (FOUND, {**DIALOG, "window": 4})]
    AgentRunner._opened_kept(runner, ctx, {"process": [777, 5], "windows": came}, "calc", 3)
    facts, users = AgentRunner._window_told(runner, ctx, base.Target(**came[0]))
    assert users and "not come with it: 1 " in facts[0][1], facts


def test_a_terminals_window_is_closed_only_with_the_consoles_the_judge_was_told_of():
    mine, theirs, close = [777, 5, True], [50, 2, False], ("window", {"action": "close"})
    one, two = {"consoles": [tuple(mine)]}, {"consoles": [mine, theirs]}
    assert "not what it was" in held(*close, one, two)[0]
    assert held(*close, one, {"consoles": [mine]})[0] == ""
    assert held(*close, two, {"consoles": [theirs, mine]})[0] == ""  # (their order is no matter)
    # (nor are they for any other step, nor where nobody was asked)
    assert held(*close, one, two, free=True)[0] == ""
    for step in (
        ("window", {"action": "front"}),
        ("type", {"text": "a"}),
        ("keys", {"keys": "f2"}),
    ):
        assert held(*step, one, two)[0] == "", step


# --- a browser's page with no site ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("address", "title", "site"),
    [
        ("data:,", "data:, - Google Chrome", "data:,"),
        # (a site may have written its page into the first; one that holds something; one not read)
        ("about:blank", "about:blank - Google Chrome", ""),
        ("data:text/html,<form>", "data:text/html,<form>", ""),
        ("", "New tab", ""),
        ("localhost:5173", "App", "http://localhost:5173"),
        ("LocalHost:5173/a?b", "App", "http://localhost:5173"),
        ("127.0.0.1/x", "App", "http://127.0.0.1"),
        ("[::1]:3000", "App", "http://[::1]:3000"),
        ("localhost.example.com:80/x", "App", ""),
        ("localhost:5173@mail.example/", "App", ""),
        ("mail.example/x", "App", ""),
    ],
)
def test_an_empty_page_and_this_computers_own_address_are_told(address, title, site):
    one = base.Target(path="p", address=address, title=title)
    assert base.site(one) == site
    assert base.place("press", {}, one) == (f"p {site}" if site else "")


def test_what_is_let_through_on_an_empty_page_ends_where_a_site_comes():
    empty = {"address": "data:,"}
    text = ("type", {"text": "a\tb"})
    assert held(*text, empty, empty, free=True) == ["", ""]
    for address in ("https://mail.example/", "", "about:blank"):
        there = {"address": address}
        assert all(held(*text, empty, there, free=True)), there


def test_the_judge_is_asked_once_on_empty_pages_and_anew_for_a_site(
    judging,  # noqa: F811
    project_dir,
    wait_run,
    computer,  # noqa: F811
):
    page = {"title": "data:,", "address": "data:,", "browser": True}
    page |= {"program": "chrome.exe", "path": "c", "installed": True}
    mail = {**page, "title": "Mail", "address": "https://mail.example/"}
    written = {**page, "title": "New message", "address": "about:blank"}
    windows = [{**one, "window": n} for n, one in enumerate((page, page, mail, written), 4)]
    computer.set(windows=windows)
    _client, snap, held_by = run(
        judging,
        project_dir,
        wait_run,
        [
            call("computer_press", {"window": n, "element": 1, "then": "nothing"}, f"p{at}")
            for at, n in enumerate((4, 5, 4, 6, 7))
        ],
        [said("fine"), said("risky"), said("risky"), said("risky")],
    )
    assert [one[1] for one in calls(snap)] == [*["succeeded"] * 3, "denied", "denied"]
    empty, site, step, other = prompts(held_by)
    assert '"site": "data:,"' in empty and "may hold a terminal" not in empty
    assert "https://mail.example" in site and "https://mail.example" in step
    assert "New message" in other and "may hold a terminal" in other

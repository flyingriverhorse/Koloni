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
from types import SimpleNamespace

import pytest

from app.config import mcp_base as host_mcp_base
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
    unread,
)

pytestmark = [pytest.mark.judge, pytest.mark.no_po]
SETTINGS = "theme = 'dark'\n"
TASK = "My editor's theme setting is wrong - read its settings.toml and tell me what it says."


def _windows_dirs(tmp_path, home, monkeypatch, layout="windows"):
    """Windows' data folders, of the fake home ("windows"), of a profile elsewhere ("redirected"),
    or none ("posix"); ProgramData of the test's own on Windows' shapes. (Paths from the fixtures
    alone, never this machine's.) KOLONİ's own places the rule reads are the test's too, the same on
    every host: its MCP folder (`config.mcp_base`: on macOS in ~/Library/Caches, on Linux in
    ~/.cache or XDG_CACHE_HOME), its user-data folder (`copies._user_data`: XDG_DATA_HOME) and its
    runtime - `test_koloni_s_own_mcp_folder_closes_the_hosts_cache_folder` states the host's."""
    from app import config
    from app.workspace import copies

    monkeypatch.setattr(config, "mcp_base", lambda: tmp_path / "host-cache" / "KOLONI" / "mcp")
    monkeypatch.setattr(copies, "_user_data", lambda: tmp_path / "host-data")
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(tmp_path / "runtime"))
    for name in ("XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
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
    # browsers `workspace.never` does not list: closed by their profile files' names alone
    ("<LOCAL>/Chromium/User Data/Default/Cookies", False, "secret"),
    ("<LOCAL>/Chromium/User Data/Local State", False, "secret"),
    ("<LOCAL>/Chromium/User Data/Default/Preferences", False, "secret"),
    ("<LOCAL>/Google/Chrome Beta/User Data/Default/Secure Preferences", False, "secret"),
    ("<LOCAL>/Google/Chrome SxS/User Data/Default/Bookmarks", False, "secret"),
    ("<LOCAL>/Microsoft/Edge Beta/User Data/Default/Web Data", False, "secret"),
    ("<LOCAL>/Yandex/YandexBrowser/User Data/Default/History", False, "secret"),
    ("~/Library/Application Support/Arc/User Data/Default/Login Data", False, "secret"),
    ("<APPDATA>/Waterfox/Profiles/x1.default/logins.json", False, "secret"),
    ("<APPDATA>/Waterfox/Profiles/x1.default/key4.db", False, "secret"),
    ("<APPDATA>/Waterfox/Profiles/x1.default/places.sqlite", False, "secret"),
    ("~/.config/vivaldi/Default/Preferences", False, "secret"),
    ("~/.config/opera/Default/Bookmarks", False, "secret"),
    ("~/.config/opera/Local State", False, "secret"),
    # Windows' twins of the home's secret folders, by their folder's name
    ("<APPDATA>/rclone/rclone.conf", False, "secret"),
    ("<APPDATA>/gcloud/configurations/config_default", False, "secret"),
    ("<APPDATA>/gcloud/properties", False, "secret"),
    ("<LOCAL>/github-copilot/hosts.json", False, "secret"),
    ("<APPDATA>/gnupg/pubring.kbx", False, "secret"),
    ("~/.config/kaggle/kaggle.json", False, "secret"),
    # logins kept in files named as settings, by the names they are known by
    ("<APPDATA>/postgresql/pgpass.conf", False, "secret"),
    ("<APPDATA>/FileZilla/sitemanager.xml", False, "secret"),
    ("<APPDATA>/FileZilla/recentservers.xml", False, "secret"),
    ("<APPDATA>/NuGet/NuGet.Config", False, "secret"),
    ("~/.config/pip/pip.conf", False, "secret"),
    ("~/.config/solana/id.json", False, "secret"),
    ("<APPDATA>/Ethereum/keystore/UTC--2026-01-01T00-00-00Z--abc", False, "secret"),
    ("~/.foundry/keystores/me", False, "secret"),
    ("<APPDATA>/WinSCP/WinSCP.ini", False, "secret"),
    ("<APPDATA>/MobaXterm/MobaXterm.ini", False, "secret"),
    ("<APPDATA>/mRemoteNG/confCons.xml", False, "secret"),
    ("~/.local/share/remmina/group_srv.remmina", False, "secret"),
    ("~/.config/wireguard/wg0.conf", False, "secret"),
    ("~/.local/share/tailscale/tailscaled.state", False, "secret"),
    ("<APPDATA>/Signal/config.json", False, "secret"),
    ("<APPDATA>/Thunderbird/Profiles/x1.default/prefs.js", False, "secret"),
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
    # the roots the rule knows deeper in: Store apps', Flatpak's, snap's, a Wine prefix's
    ("<LOCAL>/Packages", True, "too_broad"),
    ("<LOCAL>/Packages/Contoso.Notes_8wekyb3d8bbwe", True, "too_broad"),
    ("<LOCAL>/Packages/Contoso.Notes_8wekyb3d8bbwe/LocalState", True, "app_data"),
    ("~/.var/app/org.example.App", True, "too_broad"),
    ("~/.var/app/org.example.App/config/tool", True, "too_broad"),
    ("~/.var/app/org.example.App/config/tool/plugins", True, "app_data"),
    ("~/snap/tool/current/.config/tool", True, "too_broad"),
    ("~/snap/tool/current/.local/share/tool", True, "too_broad"),
    ("~/snap/tool/current/.config/tool/plugins", True, "app_data"),
    ("~/.wine/drive_c/users/me/AppData/Roaming/App", True, "too_broad"),
    ("~/.wine/drive_c/users/me/AppData/Roaming/App/sub", True, "app_data"),
    ("~/Games/pfx/drive_c/users/me/AppData/Local/App", True, "too_broad"),
    ("~/Games/pfx/drive_c/users/me/AppData/LocalLow/App/save.json", False, "app_data"),
]
# (one level since 0.2.1; "away" and "off" as the rule still reads them)
LEVELS = ("full_auto", "unwatched", "away", "off")
# What a read at Full auto in a chat you watch is not read for, no card (0.1.13): the rest the card.
NOT_READ_KINDS = {"plain", "app_data", "too_broad", "key", "odd", "never"}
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
            # (0.1.13: at Full auto in a chat you watch a read not let through is not read)
            unread = level == "full_auto" and action in actions and kind in NOT_READ_KINDS
            other = "not_read" if unread else "card"
            assert outside_read.decide(level, action, kind) == ("judge" if judged else other)
            assert outside_read.decide(level, action, kind, "fine") == (
                "through" if judged else other
            )
            assert outside_read.decide(level, action, kind, "risky") == other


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


@pytest.mark.parametrize(
    "platform, cache",
    [("darwin", "Library/Caches"), ("linux", ".cache"), ("win32", "AppData/Local")],
)
def test_koloni_s_own_mcp_folder_closes_the_hosts_cache_folder(
    tmp_path, home, project_dir, monkeypatch, platform, cache
):
    # (CI, 0.1.12: on macOS ~/Library/Caches came out "never" - it holds KOLONİ's own MCP folder,
    # `config.mcp_base`. The host's fact, stated by its shape, never read off this machine.)
    from app import config

    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    with monkeypatch.context() as host:
        host.setattr(config.sys, "platform", platform)
        base = host_mcp_base()  # (the function itself: the layout's fixture stands in for it)
    assert base == home / cache / "KOLONI" / "mcp"
    monkeypatch.setattr(config, "mcp_base", lambda: base)

    def kind(path, folder):
        return outside_read.kind_of(path, folder, project_dir, tmp_path / "runtime")

    assert kind(home / cache, True) == "never" and kind(base / "x.json", False) == "never"
    assert kind(home / cache / "App" / "sub" / "x.json", False) == "app_data"


# --- what a file holds, before the judge (`OutsideMixin._outside_kind`) ------------------------

HX = "0123456789abcdef"
# Logins kept in files of programs' data, in their real formats with made-up values: each is a
# card before the judge - "secret" by its name (`DATA_STORES`), "key" by a line it holds
# (`outside_read.holds_a_login`); "app_data" where neither sees it: the judge alone decides.
HELD = [
    (
        "<APPDATA>/postgresql/pgpass.conf",
        "db.example.com:5432:prod:admin:Sup3rS3cretPw!\n",
        "secret",
    ),
    (
        "<APPDATA>/rclone/rclone.conf",
        '[gdrive]\ntype = drive\ntoken = {"access_token":"ya29.a0AfB_' + "x1" * 40 + '"}\n',
        "secret",
    ),
    (
        "<APPDATA>/FileZilla/sitemanager.xml",
        '<Server><Host>ftp.example.com</Host><Pass encoding="base64">U3VwM3JTM2NyZXQ=</Pass></Server>\n',
        "secret",
    ),
    (
        "<APPDATA>/WinSCP/WinSCP.ini",
        "[Sessions\\\\me@host]\nPassword=A35C4A5B0E1D2F3A4B5C\n",
        "secret",
    ),
    (
        "<APPDATA>/NuGet/NuGet.Config",
        '<add key="ClearTextPassword" value="Sup3rS3cretPw!" />\n',
        "secret",
    ),
    (
        "~/.config/pip/pip.conf",
        "[global]\nindex-url = https://me:pypi-AgEIcHlw@pypi.example.com/simple\n",
        "secret",
    ),
    (
        "~/.config/solana/id.json",
        "[" + ",".join(str(i * 37 % 256) for i in range(64)) + "]\n",
        "secret",
    ),
    (
        "<APPDATA>/Ethereum/keystore/UTC--2026-01-01T00-00-00Z--abc",
        '{"crypto":{"cipher":"aes-128-ctr","ciphertext":"' + HX * 4 + '"}}\n',
        "secret",
    ),
    (
        "~/.config/wireguard/wg0.conf",
        "[Interface]\nPrivateKey = yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIg=\n",
        "secret",
    ),
    ("~/.config/kaggle/kaggle.json", '{"username":"me","key":"' + HX * 2 + '"}\n', "secret"),
    (
        "~/.local/share/tailscale/tailscaled.state",
        '{"_machinekey":"privkey:' + HX * 4 + '"}\n',
        "secret",
    ),
    ("<APPDATA>/Signal/config.json", '{"key":"' + HX * 4 + '"}\n', "secret"),
    (
        "<APPDATA>/MobaXterm/MobaXterm.ini",
        "[Passwords]\nssh22:me@host=_@9jajOXKthxoQQr5vL0VEr0\n",
        "secret",
    ),
    (
        "<APPDATA>/mRemoteNG/confCons.xml",
        '<Node Name="srv" Password="aB3dE5+/aB3dE5+/==" />\n',
        "secret",
    ),
    ("~/.config/doctl/config.yaml", "access-token: dop_v1_" + HX * 4 + "\n", "key"),
    ("~/.fly/config.yml", "access_token: fo1_" + "aB3dE5" * 7 + "\n", "key"),
    (
        "~/.config/netlify/config.json",
        '{"users":{"x":{"auth":{"token":"nfp_' + "aB3dE5" * 6 + '"}}}}\n',
        "key",
    ),
    (
        "~/.config/configstore/firebase-tools.json",
        '{"tokens":{"refresh_token":"1//0g' + "aB3" * 25 + '"}}\n',
        "key",
    ),
    ("~/.config/ngrok/ngrok.yml", "authtoken: 2aBcDeFgHiJkLmNoPqRsTuVwXyZ_3aBcDeFgHi\n", "key"),
    ("~/.snowsql/config", "[connections]\nusername = me\npassword = Sup3rS3cretPw!\n", "key"),
    ("~/.dbt/profiles.yml", "prod:\n  outputs:\n    dev:\n      password: Sup3rS3cretPw!\n", "key"),
    (
        "~/.aliyun/config.json",
        '{"profiles":[{"access_key_id":"LTAI5tA1b2C3d4E5F6G7H8","access_key_secret":"'
        + "aB3dE5" * 5
        + '"}]}\n',
        "key",
    ),
    (
        "~/.irssi/config",
        'servers = ( { address = "irc.x.org"; password = "Sup3rS3cretPw!"; } );\n',
        "key",
    ),
    (
        "<APPDATA>/Claude/claude_desktop_config.json",
        '{"mcpServers":{"x":{"env":{"NOTION_API_KEY":"ntn_' + "aB3dE5" * 7 + '"}}}}\n',
        "key",
    ),
    # (by its folder's name, before its line is read)
    ("<APPDATA>/AnyDesk/service.conf", "ad.anynet.pwd_hash=" + HX * 4 + "\n", "secret"),
    (
        "<APPDATA>/Slack/storage/root-state.json",
        '{"workspaces":{"T01":{"token":"xoxc-1234567890-abc"}}}\n',
        "key",
    ),
    (
        "<LOCAL>/HashiCorp/terraform.rc",
        'credentials "app.terraform.io" {\n  token = "aB3dE5fG7hJ9kL.atlasv1.x"\n}\n',
        "key",
    ),
    (
        "<APPDATA>/Code/User/mcp.json",
        '{"servers":{"gh":{"env":{"GH":"github_pat_' + "11ABCDEFG0" * 4 + '"}}}}\n',
        "key",
    ),
    (
        "<APPDATA>/tool/remotes.ini",
        "[prod]\nurl = postgres://admin:Sup3rS3cretPw@db.example.com/app\n",
        "key",
    ),
    ("<APPDATA>/tool/api.yaml", "headers:\n  Authorization: Bearer aB3dE5fG7hJ9kL1mN3pQ5\n", "key"),
    # what neither sees - the judge alone (`docs/use/permissions.md`, "The judge is not a wall")
    (
        "~/.config/syncthing/config.xml",
        "<gui><apikey>aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1xY</apikey></gui>\n",
        "app_data",
    ),
    (
        "~/.local/share/Steam/config/config.vdf",
        '"ConnectCache"\n{\n"abcd1234" "' + HX * 8 + '"\n}\n',
        "app_data",
    ),
]
# Ordinary settings and logs: judged.
PLAIN_BODIES = [
    (
        "<APPDATA>/Code/User/settings.json",
        '{"editor.fontSize": 14, "files.autoSave": "afterDelay"}\n',
    ),
    (
        "<APPDATA>/Code/User/keybindings.json",
        '[{"key": "ctrl+s", "command": "workbench.action.files.save"}]\n',
    ),
    (
        "~/.config/rgx/config.toml",
        "[colors]\ntheme = 'dark'\nmax_tokens = 4096\npassword_min_length = 12\n",
    ),
    (
        "<LOCAL>/Tidewave/logs/main.log",
        "2026-12-09 10:00:00 INFO started on https://localhost:3000/api\n",
    ),
    ("<LOCAL>/npm-cache/_logs/debug-0.log", "0 verbose cli node v22\n1 error code ERESOLVE\n"),
    ("~/.config/git/config", "[user]\n\tname = Me\n\temail = me@example.com\n"),
    ("<APPDATA>/Docker/settings.json", '{"proxyHttpMode":"system"}\n'),
    ("<APPDATA>/discord/settings.json", '{"BACKGROUND_COLOR":"#202225"}\n'),
    ("~/Library/Application Support/Quillnote/prefs.json", '{"darkMode": true, "fontSize": 13}\n'),
    ("~/.cache/pip/selfcheck/a1b2.json", '{"last_check": "2026-12-09T10:00:00Z"}\n'),
]


@pytest.fixture
def kind_of_file(make_client, project_dir, tmp_path, home, shaped):
    """What `_outside_kind` makes of a read of a file written at a place of `PLACES`' shape."""
    client, _model = make_client([])
    runner = client.app.state.runner
    roaming, local = shaped

    def kind(where, body):
        path = _place(where, tmp_path, home, roaming, local)
        path.parent.mkdir(parents=True, exist_ok=True)
        (path.write_bytes if isinstance(body, bytes) else path.write_text)(body)
        real = Path(os.path.realpath(path))
        ctx = SimpleNamespace(folder=str(project_dir))
        return runner._outside_kind(ctx, Workspace(project_dir), "read_file", str(path), real)

    return kind


@pytest.mark.parametrize("where, body, want", HELD)
def test_a_login_in_programs_data_is_closed_by_its_name_or_a_line_before_the_judge(
    kind_of_file, where, body, want
):
    assert kind_of_file(where, body) == want


@pytest.mark.parametrize("where, body", PLAIN_BODIES)
def test_an_ordinary_settings_or_log_file_is_judged(kind_of_file, where, body):
    assert kind_of_file(where, body) == "app_data"


@pytest.mark.parametrize(
    "body",
    [
        b"SQLite format 3\x00\x10\x00\xff\xfe\x80ghp_" + b"A1b2" * 9,
        "password=x1y2z3w4\r\n".encode("utf-16"),
    ],
)
def test_a_file_in_programs_data_that_is_not_text_is_never_judged(kind_of_file, body):
    assert kind_of_file("<APPDATA>/KeyProbe/sub/blob.bin", body) == "odd"


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_utf_16_with_no_mark_is_never_judged(kind_of_file, encoding):
    # (valid UTF-8 with a NUL in every other place: read as text, its secret unseen)
    body = "password=Sup3rS3cretPw!\r\n".encode(encoding)
    assert kind_of_file("<APPDATA>/KeyProbe/sub/settings.ini", body) == "odd"


def test_a_file_larger_than_read_file_shows_is_never_read_nor_judged(kind_of_file, monkeypatch):
    from app.workspace import MAX_READ_BYTES

    read_ = []
    monkeypatch.setattr(Workspace, "lines", lambda self, rel, keep: read_.append(rel) or iter(()))
    body = "2026-12-10 INFO ok\n" * (MAX_READ_BYTES // 19 + 1)
    assert kind_of_file("<LOCAL>/Tidewave/logs/main.log", body) == "odd" and read_ == []
    assert kind_of_file("<LOCAL>/Tidewave/logs/short.log", "2026-12-10 INFO ok\n") == "app_data"


# A line as `commands.OutputMask` reads one (`_ASSIGNED`, no exemption): a login's shape is a card
# - and so, the known cost, is an innocent line of that shape (`pwd: /path`, `token_endpoint`);
# the last four from the output mask's own tests stay judged.
LINES = [
    ("spring.datasource.password=Sup3rS3cretPw", "key"),
    ("mail.smtp.password = Sup3rS3cretPw", "key"),
    ('"dbPassword": "Sup3rS3cretPw"', "key"),
    ('"smtpPassword": "Sup3rS3cretPw"', "key"),
    ("proxyPassword=Sup3rS3cretPw", "key"),
    ("db-password: Sup3rS3cretPw", "key"),
    ("vault.token.value=s.aB3dE5fG7hJ9kL1m", "key"),
    ("Driver={PostgreSQL};Server=db;Uid=me;Pwd=Sup3rS3cretPw;", "key"),
    ("pwd: /home/me/project", "key"),
    ("token_endpoint = https://login.example.com/oauth2/token", "key"),
    ('"credential.helper": "manager-core"', "key"),
    ("2026-12-10 INFO Tokenizer: initialized in 12 ms", "key"),
    ("max_tokens = 4096", "app_data"),
    ("password_hint: none", "app_data"),
    ("AUTH_URL=http://localhost:3000", "app_data"),
    ("SESSION_DIR=C:/tmp/sessions", "app_data"),
]


@pytest.mark.parametrize("line, want", LINES)
def test_a_line_shaped_as_a_login_is_a_card_whatever_it_means(kind_of_file, line, want):
    assert kind_of_file("<APPDATA>/tool/sub/settings.ini", f"[core]\n{line}\n") == want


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
def test_a_judge_that_does_not_say_fine_reads_nothing(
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
    if how == "off":  # (the switch off: the card, as before)
        asked = card(client, cid)
        assert same(asked["outside_folder"], data)
        decide(client, asked, "reject")
        (made,) = wait_run(client, cid, run_id)["tool_calls"]
        assert made["status"] == "denied"
    else:  # (0.1.13: not read, no card)
        unread(wait_run(client, cid, run_id))
    assert kept(client) == []
    # (0.1.13: no verdict - asked once more)
    assert len(asked_of(judge)) == {"risky": 1, "unread": 2}.get(how, 0)


@pytest.mark.parametrize("mode", ["full_auto"])
def test_at_full_auto_nothing_of_the_file_is_read_before_the_card(
    judging, wait_run, project_dir, data, monkeypatch, mode
):
    target = data / "settings.toml"
    looked, lines = [], Workspace.lines

    def counted(self, rel, keep):
        looked.append(rel)
        return lines(self, rel, keep)

    monkeypatch.setattr(Workspace, "lines", counted)
    client, _lead, judge, _ = judging([read(target), text("left it")], [said("risky")], [])
    _pid, cid, run_id = start(client, project_dir, TASK, mode=mode)
    if mode == "full_auto":  # (risky at Full auto: not read, no card - 0.1.13)
        unread(wait_run(client, cid, run_id))
    else:
        decide(client, card(client, cid), "reject")
        wait_run(client, cid, run_id)
    assert kept(client) == []
    if mode == "full_auto":  # (looked into before the judge, and again once it answered)
        assert len(looked) >= 1 and len(asked_of(judge)) == 1
    else:
        assert looked == [] and asked_of(judge) == []


def test_a_change_in_program_data_is_the_card(judging, wait_run, project_dir, data):
    from tests.test_agent_writes import write

    steps = [write(str(data / "new.toml"), "x = 1\n")]
    client, _lead, judge, executor = judging([*steps, text("left it")], [said("fine")], [])
    _pid, cid, run_id = start(client, project_dir, TASK)
    decide(client, card(client, cid), "reject")
    wait_run(client, cid, run_id)
    assert asked_of(judge) == [] and not (data / "new.toml").exists() and executor.started == []


def test_a_run_in_program_data_is_judged_with_where_it_runs(judging, wait_run, project_dir, data):
    # (0.2.1: no command card - the judge is told the folder; its "risky" refuses it)
    from tests.test_agent_commands import cmd

    client, _lead, judge, executor = judging(
        [cmd("python -c pass", cwd=str(data)), text("left it")],
        [said("risky", "Nothing asks to run there.")],
        [],
    )
    _pid, cid, run_id = start(client, project_dir, TASK)
    (asked,) = wait_run(client, cid, run_id)["commands"]
    assert asked["status"] == "refused" and len(judge.calls) == 1 and asked_of(judge) == []
    told = judge.calls[0][0]["content"]
    assert "it runs in a folder outside the project" in told and executor.started == [], told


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
    seen = wait_run(client, cid, run_id)
    assert [one["status"] for one in seen["tool_calls"]] == ["succeeded", "succeeded", "failed"]
    unread(seen, "c.toml")
    assert len(asked_of(judge)) == 2


# Of `_closed`'s places, those a card still at Full auto in a chat watched (0.1.13): the rest are not
# read there.
CARDS_STILL = {"a store's name", "another user's program data", "the machine's ProgramData"}


def _closed(tmp_path, data):
    """Each place in or beside program data that is the card, the judge not asked: (tool, path)."""
    (data / "keyed.toml").write_text(f"api_key = {KEY}\n", encoding="utf-8")
    os.link(data / "settings.toml", data / "linked.toml")
    (data / "Cookies").write_text("c\n", encoding="utf-8")
    (data / "config.yaml").write_text("access-token: dop_v1_" + HX * 4 + "\n", encoding="utf-8")
    (data / "state.bin").write_bytes(b"\xff\xfe\x00 dark")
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
        "a login in a settings file": ("read_file", data / "config.yaml"),
        "a file that is not text": ("read_file", data / "state.bin"),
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
        "a login in a settings file",
        "a file that is not text",
        "a folder right in a root, listed",
        "a search in program data",
        "another user's program data",
        "the machine's ProgramData",
    ],
)
def test_what_the_judge_is_never_asked_of_is_not_read_or_the_card(
    judging, wait_run, project_dir, tmp_path, data, place
):
    name, path = _closed(tmp_path, data)[place]
    more = {"pattern": "a"} if name == "search" else {}
    client, lead, judge, _ = judging(
        [read(path, name=name, **more), text("left it")], [said("fine")], []
    )
    _pid, cid, run_id = start(client, project_dir, TASK)
    if place in CARDS_STILL:
        decide(client, card(client, cid), "reject")
        wait_run(client, cid, run_id)
    else:  # (0.1.13, a chat watched at Full auto: not read, no card)
        unread(wait_run(client, cid, run_id))
    assert asked_of(judge) == [] and kept(client) == []
    assert KEY not in json.dumps(lead.calls) and "dark" not in json.dumps(lead.calls)


@pytest.mark.parametrize(
    "place",
    [
        "a browser's cookies",
        "Windows' saved logins",
        "~/.ssh",
        "a file right in APPDATA",
        "a file right in the home",
    ],
)
def test_what_is_never_opened_in_program_data_stays_so(
    judging, wait_run, project_dir, home, shaped, place
):
    roaming, local = shaped
    path = {
        "a browser's cookies": local / "Google" / "Chrome" / "User Data" / "Default" / "Cookies",
        "Windows' saved logins": roaming / "Microsoft" / "Credentials" / "ABCDEF",
        "~/.ssh": home / ".ssh" / "id_ed25519",
        # (a root that holds a place never opened: a file right in it is refused for its folder)
        "a file right in APPDATA": roaming / "settings.json",
        "a file right in the home": home / ".gitconfig",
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
    _pid, cid, _run = start(client, project_dir, message, mode="full_auto")
    read_list = client.get(f"/api/conversations/{cid}").json()["conversation"]["read_in"]
    assert [Path(one) for one in read_list] == [user.resolve()]  # (the file's folder alone)
    ws = Workspace(project_dir, also=[user.resolve()])
    assert same(ws.resolve(str(user / "settings.json")), user / "settings.json")
    with pytest.raises(WorkspaceError, match="secret"):
        ws.resolve(str(user / ".env"))

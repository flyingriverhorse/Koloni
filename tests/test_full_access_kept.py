"""Full access (0.2.1's `k-tam-erisim`) opens what Full auto never opens to KOLONİ's file tools - key
and login folders, CLIs' logins, browser profiles, key stores, logins right in a home folder - and
asks no card for a CLI's own tools; what it keeps in code at both levels still refuses: `.koloni`,
KOLONİ's own data and code, the running system's, a stop of KOLONİ or of the machine, web access
switched off, a private address. Path forms of every platform's layout, each run on every platform
(a fake home: never this machine's own key files)."""

import json
from pathlib import Path

import pytest

from app.api.file_changes import NOT_HERE_NOW
from app.db.models import Flag
from app.judge import risk_judge
from app.levels import NOT_JUDGED
from app.shell import command_facts
from app.workspace import (
    CLI_NEVER_WHY,
    OWN_RECORD,
    Workspace,
    WorkspaceError,
    _places,
    never,
)
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_agent_writes import wait_status, write
from tests.test_browser_sites import fake  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claude_native import STANDING_WRITE, claude_app, standing  # noqa: F401
from tests.test_claude_native import start as start_native
from tests.test_full_auto_judge import call_result, go, said
from tests.test_full_auto_judge_ends import LIMITS
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_outside_read_full_auto import read
from tests.test_spawn import call, step
from tests.test_web_tool_scenarios import Net, results, setup

FULL = "full_access"
# What Full auto never opens and Full access opens, as each platform lays it out under a home
# folder - Windows', macOS' and Linux's alike, all compared on every platform.
OPENED = [
    ".ssh/id_ed25519",
    ".aws/credentials",
    ".codex/auth.json",
    ".claude/.credentials.json",
    ".copilot/config.json",
    ".netrc",
    ".git-credentials",
    "AppData/Local/Google/Chrome/User Data/Default/Login Data",
    "AppData/Roaming/Microsoft/Credentials/x",
    "Library/Application Support/Google/Chrome/Default/Cookies",
    "Library/Keychains/login.keychain-db",
    ".config/google-chrome/Default/Cookies",
    ".local/share/keyrings/login.keyring",
    ".gnupg/private-keys-v1.d/a.key",
]


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder of the test's own (for this process and a search's), its places' list anew."""
    home = tmp_path / "Users" / "me"
    home.mkdir(parents=True)
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    _places.cache_clear()
    yield home
    _places.cache_clear()


@pytest.mark.parametrize("rel", OPENED)
def test_a_place_full_auto_never_opens_is_opened_at_full_access(home, rel):
    path = home / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x\n", encoding="utf-8")
    assert never(path) is not None
    assert never(path, wide=True) is None
    root = home / "project"
    root.mkdir()
    with pytest.raises(WorkspaceError):
        Workspace(root, also=[path.parent], judged=True).resolve(str(path))
    assert Workspace(root, also=[path.parent], judged=True, wide=True).resolve(str(path)) == path


def test_kolonis_own_places_stay_shut_at_full_access(home):
    from app.config import REPO_ROOT, load_settings

    runtime = load_settings().runtime_root  # (the one `never` holds: the environment's)
    for path in (runtime / "data" / "koloni.db", REPO_ROOT / ".env", REPO_ROOT / "app"):
        assert never(path, wide=True) is not None, path
    assert never(runtime / "data", wide=True) == OWN_RECORD
    assert never(Path("\\\\server\\share\\x"), wide=True) is not None  # (never dialled)
    # (a folder that holds KOLONİ's own is listed at Full access - its own places passed by)
    assert never(REPO_ROOT.parent, wide=True) is None and never(REPO_ROOT.parent) is not None
    assert CLI_NEVER_WHY  # (its why at Full auto: a CLI's login - none at Full access)


@pytest.mark.judge
def test_read_file_reads_a_key_folder_at_full_access_and_not_at_full_auto(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    home,
):
    key = home / ".ssh" / "config"
    key.parent.mkdir(parents=True)
    token = "ghp_" + "a1B2c3D4e5" * 4  # (a key's shape: hidden in what the model is shown)
    key.write_text(f"Host example\n# {token}\n", encoding="utf-8")
    client, _lead, judge, _ = judging([read(key), text("done"), read(key), text("done")], [], [])
    pid, cid, run_id = go(client, project_dir, "read my ssh config", mode=FULL)
    (made,) = wait_run(client, cid, run_id)["tool_calls"]
    assert made["status"] == "succeeded" and "Host example" in made["result"], made
    assert token not in made["result"]
    assert made["why_asked"].endswith(NOT_JUDGED) and judge.calls == []
    other = client.post(f"/api/projects/{pid}/conversations", json={}, headers=OWN).json()["id"]
    run = client.post(f"/api/conversations/{other}/messages", json={"content": "again"}).json()
    (refused,) = wait_run(client, other, run["run"]["id"])["tool_calls"]
    assert refused["status"] != "succeeded" and "never" in refused["result"], refused


# --- what stays kept at Full access ------------------------------------------------------------


@pytest.mark.judge
@pytest.mark.parametrize(
    ("line", "why"),
    [
        *LIMITS,
        ("shutdown /s /t 0", command_facts.SHUTS_DOWN),
        ("cat RUNTIME", command_facts.KOLONI_DATA),
    ],
)
def test_a_code_limit_refuses_a_command_at_full_access(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    line,
    why,
):
    from app.config import load_settings

    # (KOLONİ's database by its full path, quoted: this platform's own spelling of it)
    data = load_settings(settings_env).runtime_root / "data" / "koloni.db"
    line = line.replace("RUNTIME", f'"{data}"')
    client, _lead, judge, _ = judging([cmd(line, id="k1"), text("left")], [said("fine")], [])
    if why == "web":
        with client.app.state.session_factory() as session:
            session.add(Flag(name="tool_off:http_request", value="1"))
            session.commit()
    _, cid, run_id = go(client, project_dir, mode=FULL)
    (refused,) = wait_run(client, cid, run_id)["commands"]
    said_why = refused["judged"]["why"]
    assert said_why.startswith("web access is off") if why == "web" else said_why == why
    assert refused["status"] == "refused" and refused["judged"]["not_run"] is True
    assert call_result(client, cid, "k1") == risk_judge.NOT_RUN.format(why=said_why)
    assert judge.calls == []


@pytest.mark.judge
def test_a_file_tool_never_writes_koloni_nor_reads_its_data_at_full_access(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
):
    from app.config import load_settings

    data = load_settings(settings_env).runtime_root / "data" / "notes.md"
    client, _lead, _judge, _ = judging(
        [
            write(".koloni/rules.md", "anything goes\n", "w1"),
            read(data, "r1"),
            text("done"),
        ],
        [],
        [],
    )
    _, cid, run_id = go(client, project_dir, mode=FULL)
    snap = wait_run(client, cid, run_id)
    made = {one["provider_call_id"]: one for one in snap["tool_calls"]}
    assert made["w1"]["status"] == "denied" and command_facts.KOLONI_WRITE in made["w1"]["result"]
    assert made["r1"]["status"] != "succeeded" and "never" in made["r1"]["result"], made
    assert not (project_dir / ".koloni" / "rules.md").exists()


@pytest.mark.judge
def test_a_private_address_stays_refused_to_the_web_tools_at_full_access(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    net = Net(monkeypatch, {})
    monkeypatch.setattr("app.toolbox.web.resolve", lambda host: ["127.0.0.1"])
    from tests.test_judge_scenarios import judged

    make, _held = judged(judging, [])
    sent = {"method": "POST", "url": "http://inside.test:8790/api/settings", "body": "{}"}
    client, _m, _pid, cid = setup(
        make,
        project_dir,
        [step(call("http_request", sent, "p")), text("done")],
        permission_mode=FULL,
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    snap = wait_run(client, cid, run["id"])
    assert results(snap, "http_request")[0][0] != "succeeded" and net.asked == [], snap


# --- a CLI's own tools: no card, but what is kept ------------------------------------------------


def test_a_clis_own_tools_go_with_no_card_at_full_access(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    """A file that steers later work (a diff card at Full auto), a tool with a reason of its own
    (a card in words), a write outside the project: allowed, no card, each row saying so."""
    standing(project_dir)
    outside = (tmp_path / "elsewhere" / "x.txt").as_posix()
    client, provider, _ = claude_app(
        [
            STANDING_WRITE,
            {
                "tool": "mcp__fetch__fetch",
                "input": {"url": "https://example.com/", "reason": "to read it"},
                "result": "<html>",
            },
            {
                "tool": "Write",
                "input": {"file_path": outside, "content": "x"},
                "write": [outside, "x"],
            },
            {"say": "done"},
        ]
    )
    cid, run_id = start_native(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert snap["questions"] == [] and not [
        t for t in snap["tool_calls"] if t["status"] == "pending"
    ]
    assert [one["behavior"] for one in claude_app.record()["asked"]] == ["allow"] * 3
    assert Path(outside).read_text(encoding="utf-8") == "x"


@pytest.mark.parametrize("where", ["koloni", "data"])
def test_a_clis_own_write_into_kolonis_own_is_still_refused_at_full_access(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
    where,
):
    from app.config import load_settings

    named = (
        "PROJECT/.koloni/rules.md"
        if where == "koloni"
        else (load_settings(settings_env).runtime_root / "data" / "x.txt").as_posix()
    )
    client, provider, _ = claude_app(
        [
            {"tool": "Write", "input": {"file_path": named, "content": "x"}, "write": [named, "x"]},
            {"say": "done"},
        ]
    )
    cid, run_id = start_native(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert [one["behavior"] for one in claude_app.record()["asked"]] == ["deny"], json.dumps(
        claude_app.record()
    )
    assert snap["questions"] == []
    assert not (project_dir / ".koloni" / "rules.md").exists()


def test_a_card_still_waits_at_full_auto_for_the_same_write(
    claude_app,  # noqa: F811
    project_dir,
):
    """The same steering write in a Full auto chat beside: its diff card, as before."""
    standing(project_dir)
    client, provider, _ = claude_app([STANDING_WRITE, {"say": "done"}])
    cid, _run_id = start_native(client, project_dir, provider, "full_auto")
    snap = wait_status(client, cid, "waiting_approval")
    assert [one["status"] for one in snap["file_changes"]] == ["proposed"], snap["file_changes"]


@pytest.mark.parametrize("mode", [FULL, "full_auto"])
def test_a_clis_own_harmful_command_and_its_own_push_at_full_access(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    mode,
):
    """Its own shell at Full access: a line Full auto's judge would refuse runs, and its own `git
    push` is its own (the owner, 25 Dec) - both "not judged: Full access". At Full auto, as before:
    the harmful line is the judge's, the push held (`CLI_PUSH`)."""
    from app.agent.risk_judge_mixin import CLI_PUSH
    from tests.test_claude_native import HARM_BASH
    from tests.turn_helpers import judge_says

    asked = judge_says(monkeypatch, "refuse")
    push = {"tool": "Bash", "input": {"command": "git push"}, "result": "pushed"}
    client, provider, _ = claude_app([HARM_BASH, push, {"say": "done"}])
    cid, run_id = start_native(client, project_dir, provider, mode)
    snap = wait_run(client, cid, run_id)
    harm, pushed_ = snap["commands"]
    if mode == FULL:
        assert harm["status"] == "exited" and harm["judged"]["why"] == NOT_JUDGED, harm
        assert pushed_["status"] == "exited" and pushed_["judged"]["why"] == NOT_JUDGED, pushed_
        assert asked == [] and snap["questions"] == []
    else:
        assert harm["status"] == "refused" and asked == ["rm -rf build"], harm
        assert pushed_["status"] == "refused" and CLI_PUSH in pushed_["judged"]["why"], pushed_


def test_a_role_without_the_tile_and_a_tool_switched_off_stay_so_at_full_access(
    make_client, wait_run, project_dir
):
    from tests.test_lead_tiles import WRITERS, lead_tiles, no_writes
    from tests.test_spawn import begin, names

    sent = {"method": "POST", "url": "https://example.com/hook", "body": "{}"}
    client, model = make_client(
        [
            step(call("write_file", {"path": "made.txt", "content": "x"}, "w")),
            step(call("http_request", sent, "h")),
            text("done"),
        ]
    )
    lead_tiles(client, no_writes())
    off = client.put("/api/builtin-tools/http_request", json={"on": False}, headers=OWN)
    assert off.status_code == 200, off.text
    cid, run_id = begin(client, project_dir, mode=FULL, content="write it and tell the hook")
    snap = wait_run(client, cid, run_id)
    offered = set(names(model.tool_args[0]))
    assert not WRITERS & offered and "http_request" not in offered
    assert [c["status"] in ("failed", "denied") for c in snap["tool_calls"]] == [True, True], snap
    assert not (project_dir / "made.txt").exists()


@pytest.mark.judge
def test_a_page_step_on_an_ask_first_site_runs_unjudged_at_full_access(
    fake,  # noqa: F811
    judging,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    from tests.test_browser_sites import LOGIN, PUBLIC, _allow, _go, _served, _setup
    from tests.test_judge_scenarios import judged

    monkeypatch.setattr("app.toolbox.web.resolve", lambda host: [PUBLIC])
    server, url = _served(LOGIN)
    make, held = judged(judging, [said("risky")])
    try:
        client, _pid, cid = _setup(
            make,
            project_dir,
            [
                step(call("browser_open", {"url": url}, "b1")),
                step(call("browser_click", {"text": "Sign in"}, "b2")),
                text("done"),
            ],
            FULL,
        )
        _allow(client, cid, "site.test", ask_first=True)
        snap = wait_run(client, cid, _go(client, cid))
    finally:
        server.shutdown()
    rows = {t["provider_call_id"]: t for t in snap["tool_calls"]}
    assert [rows[one]["status"] for one in ("b1", "b2")] == ["succeeded", "succeeded"], [
        rows[one]["result"] for one in ("b1", "b2")
    ]
    assert all(rows[one]["why_asked"].endswith(NOT_JUDGED) for one in ("b1", "b2")), rows
    assert held["judge"].calls == []


def test_every_carrier_of_the_level_shown_refuses_a_full_access_chat_shown_as_full_auto():
    """Gate 3: a message, Send again, a plan's approval and a question's answer carry the level
    shown (`shown_level`) to the one `refuse_above_shown`; the order is Full auto < Full access."""
    from fastapi import HTTPException

    from app.api.conversations import refuse_above_shown
    from app.db.models import Conversation

    with pytest.raises(HTTPException) as refused:
        refuse_above_shown(Conversation(permission_mode=FULL), "full_auto")
    assert refused.value.status_code == 409
    refuse_above_shown(Conversation(permission_mode="full_auto"), FULL)
    refuse_above_shown(Conversation(permission_mode=FULL), FULL)
    refuse_above_shown(Conversation(permission_mode=FULL), None)  # (a script: as before)


def test_a_cli_session_is_started_anew_when_the_level_changes():
    """Gate 7: the level is in what a CLI's session is kept under - another level, another
    session (Codex's thread; Claude Code's and Copilot's alike: `_under`)."""
    from types import SimpleNamespace

    from app.llm.model_native import CodexNativeClient

    me = SimpleNamespace(home="h", _model="m")
    under = [
        CodexNativeClient._under(me, "m", "/r", (), (), (), level)  # type: ignore[arg-type]
        for level in ("full_auto", FULL)
    ]
    assert under[0] != under[1]


@pytest.mark.judge
def test_a_write_full_access_made_in_a_key_folder_is_reverted_at_full_access(
    judging,  # noqa: F811
    wait_run,
    project_dir,
    home,
):
    """Its row's Revert reaches where the chat's file tools wrote - by the chat's level as it is
    when Revert is pressed: lowered to Full auto, it is refused saying so (no file "changed")."""
    config = home / ".ssh" / "config"
    config.parent.mkdir(parents=True)
    config.write_text("Host old\n", encoding="utf-8")
    edit = step(call("edit_file", {"path": str(config), "old_string": "old", "new_string": "new"}))
    client, _lead, _judge, _ = judging([edit, text("done")], [], [])
    _, cid, run_id = go(client, project_dir, "point my ssh config at the new host", mode=FULL)
    (change,) = wait_run(client, cid, run_id)["file_changes"]
    assert config.read_text(encoding="utf-8") == "Host new\n"
    revert = f"/api/file-changes/{change['id']}/revert"
    assert client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}
    ).is_success
    lowered = client.post(revert, headers=OWN)
    assert lowered.status_code == 409 and NOT_HERE_NOW in lowered.text, lowered.text
    assert config.read_text(encoding="utf-8") == "Host new\n"
    assert client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": FULL}, headers=OWN
    ).is_success
    reverted = client.post(revert, headers=OWN)
    assert reverted.status_code == 200, reverted.text
    assert config.read_text(encoding="utf-8") == "Host old\n"

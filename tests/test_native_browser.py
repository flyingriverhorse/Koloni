"""A CLI run Native (Claude Code, Codex, Copilot, agy) is given KOLONİ's browser tools, `show` and
`diagram_image` over the bridge, as it has them in a session: only where its role has the tile, by
KOLONİ's own rules and judge, one record of what they write. Whole turns, with the stand-ins."""

import base64
import json

import pytest

from app.agent import AgentRunner
from app.agent.browser_mixin import ASK_FIRST
from app.db.models import AllowedWeb
from app.levels import NOT_JUDGED
from app.teams.roles import BROWSER, COMPUTER, DIAGRAM
from tests.computer_fake import PNG, computer  # noqa: F401  (a fixture)
from tests.kept_helpers import patch_role
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_browser import FAKE as FAKE_BROWSER
from tests.test_browser_sites import names, site  # noqa: F401  (fixtures)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import git_project
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_diagram import FLOW
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_spawn import call, reads_only, spawn, step

ORIGIN = {"Origin": "http://127.0.0.1:8790"}
GIVEN = {*BROWSER, *DIAGRAM, "show"}
CLIS = ("claude", "codex", "copilot", "agy")
PAGE = "<!doctype html><title>Tiny</title><h1>Hello</h1>"


@pytest.fixture(autouse=True)
def fake_browser(monkeypatch):
    monkeypatch.setenv("KOLONI_BROWSER_FAKE", FAKE_BROWSER)


@pytest.fixture
def native(request):
    """`native(cli, script, **more)`: an app with that CLI run Native - (client, provider,
    what its stand-in recorded)."""

    def make(cli, script, **more):
        name = {"claude": "claude_app", "codex": "native_app", "copilot": "copilot_native"}
        app = request.getfixturevalue(name.get(cli, "agy_app"))
        more |= {"mode": "native"} if cli == "agy" else {}
        client, provider, *_ = app([*script, {"say": "ok"}], **more)
        client.headers.update(ORIGIN)
        return client, provider, app.record

    return make


def go(client, project_dir, lead, mode="full_auto", **message):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    chat = {"permission_mode": mode, "provider_id": lead and lead["id"]}
    assert client.patch(f"/api/conversations/{cid}", json=chat).status_code == 200
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go", **message})
    assert sent.status_code in (200, 201, 202), sent.text
    return cid, sent.json()["run"]["id"]


def ended(wait_run, client, cid, run_id):
    # (a copy made, a CLI and five calls: 37-42 s in all on a machine at 100 %)
    snap = wait_run(client, cid, run_id, timeout=90)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return snap


def use(name, **args):
    return {"koloni": name, "args": args}


def let_by(cli, seen):
    """KOLONİ's tools its command line or session lets through without a check of the CLI's own."""
    if cli == "claude":
        rules = seen["argv"][seen["argv"].index("--allowedTools") + 1].split(",")
        return {rule.removeprefix("mcp__koloni__") for rule in rules}
    if cli == "copilot":
        return {one.removeprefix("koloni-") for one in seen["create"]["tools"]["availableTools"]}
    if cli == "agy":
        return {one.removeprefix("mcp(koloni/").removesuffix(")") for one in seen["allowed"]}
    # Codex: the whole server, once (its own review is not asked of one).
    assert "mcp_servers.koloni.default_tools_approval_mode='approve'" in seen["argv"]
    return set(seen["tools"])


def pages(project_dir):
    (project_dir / "docs").mkdir(exist_ok=True)
    (project_dir / "docs" / "flow.drawio").write_text(FLOW.format(more=""), encoding="utf-8")
    (project_dir / "index.html").write_text(PAGE, encoding="utf-8")


def rows(snap):
    return {t["name"]: t for t in snap["tool_calls"] if t["origin"] == "koloni"}


def views(client, cid):
    return sorted(v["path"] for v in client.get(f"/api/conversations/{cid}/views").json())


@pytest.mark.parametrize("cli", CLIS)
def test_it_looks_at_the_page_it_built_and_is_handed_the_picture_and_each_file_is_on_record_once(
    native, wait_run, project_dir, cli
):
    pages(project_dir)
    client, provider, record = native(
        cli,
        [
            use("browser_open", url="index.html"),
            use("browser_screenshot", path="docs/page.png"),
            use("diagram_image", path="docs/flow.drawio"),
            use("diagram_image", path="docs/flow.drawio", format="svg"),
            use("show", path="index.html"),
        ],
    )
    cid, run_id = go(client, project_dir, provider)
    snap = ended(wait_run, client, cid, run_id)
    assert set(record()["tools"]) >= GIVEN and let_by(cli, record()) >= GIVEN
    ran = sorted((t["name"], t["status"], t["origin"]) for t in snap["tool_calls"])
    named = ["browser_open", "browser_screenshot", "diagram_image", "diagram_image", "show"]
    assert ran == [(name, "succeeded", "koloni") for name in named], snap["tool_calls"]
    # Its own loop has no next step of KOLONİ's: the picture is in the result itself.
    said, picture = record()["results"][1]["content"]
    assert "it is shown to you with this result" in said["text"]
    kept = (project_dir / "docs" / "page.png").read_bytes()
    assert picture["mimeType"] == "image/png" and base64.b64decode(picture["data"]) == kept
    assert all(len(one["content"]) == 1 for i, one in enumerate(record()["results"]) if i != 1)
    # One record of each, KOLONİ's: no row "changed by the CLI", no second output.
    assert snap["file_changes"] == [] and snap["commands"] == []
    shot = rows(snap)["browser_screenshot"]["result"].split("saved: ")[1].split()[0]
    assert views(client, cid) == sorted(
        [shot, "docs/page.png", "docs/flow.png", "docs/flow.svg", "index.html"]
    )


@pytest.mark.parametrize("cli", CLIS)
def test_it_uses_the_computer_and_is_handed_the_picture(
    native, wait_run, project_dir, computer, monkeypatch, cli
):
    client, provider, record = native(
        cli,
        [
            use("computer_look", window=1),
            use("computer_type", window=1, element=2, text="hi"),
        ],
    )
    # (a program of this chat's own: nothing is judged)
    monkeypatch.setattr(AgentRunner, "_opened_here", lambda _self, _ctx, _target: True)
    cid, run_id = go(client, project_dir, provider)
    snap = ended(wait_run, client, cid, run_id)
    assert set(record()["tools"]) >= {*COMPUTER} and let_by(cli, record()) >= {*COMPUTER}
    ran = sorted((t["name"], t["status"], t["origin"]) for t in snap["tool_calls"])
    assert ran == [(name, "succeeded", "koloni") for name in ("computer_look", "computer_type")]
    said, picture = record()["results"][0]["content"]
    assert said["type"] == "text" and base64.b64decode(picture["data"]) == PNG
    assert [one["text"] for one in computer.did("type")] == ["hi"]


def test_a_role_without_the_tiles_is_given_show_alone(native, wait_run, project_dir):
    client, provider, record = native(
        "claude", [use("read_notes")], default_steps=[spawn("Coder", "Look"), text("done")]
    )
    tools = next(r["tools"] for r in client.get("/api/roles").json() if r["name"] == "Coder")
    kept = [tool for tool in tools if tool not in GIVEN]
    assert patch_role(client, "Coder", provider_id=provider["id"], tools=kept).status_code == 200
    ended(wait_run, client, *go(client, project_dir, None))
    assert set(record()["tools"]) & GIVEN == {"show"}  # (every agent's, whatever its role)


@pytest.mark.parametrize("cli", CLIS)
def test_a_role_that_only_reads_has_its_browser_and_saves_no_picture_in_the_project(
    native, wait_run, project_dir, cli
):
    pages(project_dir)
    client, provider, record = native(
        cli,
        [use("browser_open", url="index.html"), use("browser_screenshot", path="page.png")],
        default_steps=[spawn("Reviewer", "Look"), text("done")],
    )
    tools = [*reads_only(client), "browser_open", "browser_screenshot"]
    tools = [one for one in dict.fromkeys(tools) if one not in ("write_file", "edit_file")]
    assert patch_role(client, "Reviewer", provider_id=provider["id"], tools=tools).is_success
    snap = ended(wait_run, client, *go(client, project_dir, None))
    assert "diagram_image" not in record()["tools"]
    shot = rows(snap)["browser_screenshot"]
    assert shot["status"] == "succeeded" and "this role cannot write files" in shot["result"]
    assert not (project_dir / "page.png").exists()


def test_diagram_pictures_switched_off_on_the_tools_page_are_not_given(
    native, wait_run, project_dir
):
    client, provider, record = native("codex", [use("read_notes")])
    assert client.put("/api/builtin-tools/diagram_image", json={"on": False}).status_code == 200
    ended(wait_run, client, *go(client, project_dir, provider))
    assert set(record()["tools"]) & GIVEN == {*BROWSER, "show"}


@pytest.mark.parametrize("cli", CLIS)
def test_a_sub_agent_shows_and_draws_what_its_cli_wrote_in_its_copy(
    native, wait_run, project_dir, monkeypatch, cli
):
    git_project(project_dir, monkeypatch)
    flow = FLOW.format(more="")
    write = {
        "claude": {
            "tool": "Write",
            "result": "File updated",
            "input": {"file_path": "CWD/new.drawio", "content": flow},
            "write": ["new.drawio", flow],
        },
        "agy": {
            "tool": "write_to_file",
            "asks": True,
            "parameters": {"TargetFile": "new.drawio"},
            "touches": {"new.drawio": flow},
            "output": "written",
        },
    }.get(cli, {"write": "new.drawio", "content": flow})
    client, provider, _record = native(
        cli,
        [
            write,
            use("show", path="new.drawio"),
            use("diagram_image", path="new.drawio", format="svg"),
            use("browser_open", url="hello.py"),
            use("browser_screenshot", path="page.png"),
        ],
        default_steps=[spawn("Coder", "Draw"), text("done")],
    )
    assert patch_role(client, "Coder", provider_id=provider["id"]).status_code == 200
    cid, run_id = go(client, project_dir, None)
    snap = ended(wait_run, client, cid, run_id)
    made = rows(snap)
    for name in ("show", "diagram_image", "browser_screenshot"):
        assert made[name]["status"] == "succeeded", made[name]["result"]
    assert "also saved at page.png" in made["browser_screenshot"]["result"]
    assert [c["path"] for c in snap["file_changes"]] == ["new.drawio"]  # (the CLI's own write)
    assert [views(client, cid).count(one) for one in ("new.drawio", "new.svg", "page.png")] == [
        1,
        1,
        1,
    ]
    # (in its branch's worktree: the project has none of it before a take_in)
    assert not any((project_dir / one).exists() for one in ("new.drawio", "new.svg", "page.png"))


@pytest.mark.parametrize(
    ("cli", "mode"), [*((cli, "full_auto") for cli in CLIS), ("codex", "full_access")]
)
def test_a_site_marked_ask_first_goes_to_kolonis_judge_at_full_auto_and_to_none_at_full_access(
    native,
    site,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    cli,
    mode,
):
    port, _paths = site
    asked = []

    async def judge(self, ctx, shown, facts, kind, given):
        asked.append((shown["site"], [said for _kind, said in facts]))
        return {"verdict": "risky", "why": "Nobody asked for it.", "model": "Fast · quick"}, ""

    monkeypatch.setattr(AgentRunner, "_file_asked", judge)
    closed = use("browser_open", url="http://127.0.0.1:8790/")  # (KOLONİ's own: at no level)
    client, provider, record = native(
        cli, [closed, use("browser_open", url=f"http://site.test:{port}/")]
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        session.add(AllowedWeb(project_id=pid, host="site.test", kind="page", ask_first=True))
        session.commit()
    cid, run_id = go(client, project_dir, provider, mode)
    calls = ended(wait_run, client, cid, run_id)["tool_calls"]
    (opened,) = (t for t in calls if "site.test" in json.dumps(t["arguments"]))
    if mode == "full_auto":
        assert asked == [("site.test", [ASK_FIRST.format(host='"site.test"')])]
        assert opened["status"] == "denied" and "Nobody asked for it." in opened["why_asked"]
    else:
        assert asked == [] and opened["status"] == "succeeded"
        assert NOT_JUDGED in opened["why_asked"]
    assert "KOLONİ's own" in record()["results"][0]["content"][0]["text"]
    assert "own check" not in json.dumps(opened) and "left to" not in json.dumps(opened)


@pytest.mark.parametrize("cli", ["claude", "agy"])
def test_a_file_it_names_by_its_whole_path_is_found(native, wait_run, project_dir, cli):
    # (a native CLI names files so with its own tools)
    pages(project_dir)
    whole = lambda name: str(project_dir / name)  # noqa: E731
    client, provider, _record = native(
        cli,
        [
            use("browser_open", url=whole("index.html")),
            use("browser_screenshot", path=whole("page.png")),
            use("diagram_image", path=whole("docs/flow.drawio")),
            use("show", path=whole("index.html")),
        ],
    )
    cid, run_id = go(client, project_dir, provider)
    made = rows(ended(wait_run, client, cid, run_id))
    assert {name: t["status"] for name, t in made.items()} == dict.fromkeys(made, "succeeded"), {
        name: t["result"] for name, t in made.items()
    }
    assert "also saved at page.png" in made["browser_screenshot"]["result"]
    assert "drew docs/flow.drawio as docs/flow.png" in made["diagram_image"]["result"]


# (Codex plans as its talker, a session: `app.agent`'s `talker`.)
@pytest.mark.parametrize("cli", ["claude", "copilot", "agy"])
def test_a_turn_that_plans_first_is_given_show_alone(native, wait_run, project_dir, cli):
    client, provider, record = native(cli, [use("read_notes")])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    chat = {"plan_first": True, "provider_id": provider["id"]}
    assert client.patch(f"/api/conversations/{cid}", json=chat).status_code == 200
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    ended(wait_run, client, cid, sent.json()["run"]["id"])
    assert set(record()["tools"]) & GIVEN == {"show"}


def test_a_picture_drawn_for_another_agent_is_not_put_down_to_a_cli_at_work_beside_it(
    native, wait_run, project_dir, tmp_path
):
    pages(project_dir)
    held = tmp_path / "go"
    client, provider, _record = native(
        "codex",
        [use("read_notes"), {"wait_for": str(held)}],
        default_steps=[
            step(call("diagram_image", {"path": "docs/flow.drawio", "format": "svg"}, "d1")),
            text("done"),
        ],
    )
    beside, run_id = go(client, project_dir, provider)
    until(client, beside, lambda s: any(t["status"] == "succeeded" for t in s["tool_calls"]))
    ended(wait_run, client, *go(client, project_dir, None))
    held.touch()
    snap = ended(wait_run, client, beside, run_id)
    assert snap["file_changes"] == [] and views(client, beside) == []
    assert [t["name"] for t in snap["tool_calls"]] == ["read_notes"]

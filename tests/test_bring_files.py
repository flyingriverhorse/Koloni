"""spawn_agent's `bring` (0.2.4, "an agent runs the app in its own branch"): files git ignores are
copied into a sub-agent's working copy, one named like a secret on Full auto's judge's word; they
are no work of the agent's, their secrets are masked, and the agent has a port of its own.

Whole turns on the scripted model. Every value here is made up."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import git as app_git
from app.agent import AgentRunner, bring_mixin
from app.agent.bring_mixin import HELD_BROUGHT, MOST_BYTES, included, look, secrets_in
from app.agent.merge import _as_branch, _kept_branch
from app.agent.take_in_mixin import waiting_branch
from app.agent.take_in_texts import GIT_IGNORES, ONLY_IGNORED, OWN_ENV
from app.db.models import Agent, FileChange
from app.llm import raw
from app.told.orchestrator import BRING_PROMPT
from app.toolbox.tools import PlannedChange, ToolError
from app.workspace import Workspace, copies
from tests.judged_helpers import LineJudge, judge_first  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_copilot_branch import PATCH
from tests.test_every_agent_on_a_branch import waiting_card
from tests.test_keep_running import SERVER
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_copies import WRITE, begin, tree_of
from tests.test_outlive_scenarios import until_true
from tests.test_outside_folders_scenarios import converse, project
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import CHECK, LINES, git, needs_git, repository, start
from tests.test_take_in_tool import again, edit, model_of, result_of, take

pytestmark = [needs_git, pytest.mark.usefixtures("this_python_first")]

VALUE = "made-up-7fQ2xLm9Rt4Zk8Vw"
ENV = f"APP_NAME=shop\nSHOP_API_KEY={VALUE}\n"
LOCAL = '{"port": 5000}\n'


@pytest.fixture(autouse=True)
def none_known(monkeypatch):
    monkeypatch.setattr(bring_mixin, "_secrets", set())


@pytest.fixture
def shop(project_dir):
    """A repository whose .env and local.json git ignores, both in the project alone."""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    (project_dir / "check.py").write_bytes(CHECK.encode())
    (project_dir / ".gitignore").write_text(".env\nlocal.json\nmore/\n", encoding="utf-8")
    (project_dir / ".env").write_text(ENV, encoding="utf-8")
    (project_dir / "local.json").write_text(LOCAL, encoding="utf-8")
    repository(project_dir)
    return project_dir


def opens(*bring, role="Coder", id="s"):
    return step(call("spawn_agent", {"role": role, "task": "run it", "bring": list(bring)}, id))


def does(name, args, id):
    return step(call(name, args, id))


def ran(make_client, wait_run, shop, coder, *bring, lead=None):
    client, _pid, cid, run_id = start(
        make_client, shop, coder, lead=lead or [opens(*bring), text("done")]
    )
    snap = wait_run(client, cid, run_id, 40)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    return client, cid, run_id


def nowhere_kept(settings_env, client, cid, of=VALUE):
    """The value is in no file KOLONİ keeps (its database, the CLIs' streams, a command's output) -
    the worktree itself is in the project - and in nothing the page is given."""
    kept = [one for one in Path(settings_env["KOLONI_RUNTIME_ROOT"]).rglob("*") if one.is_file()]
    assert kept
    assert [one.name for one in kept if of.encode() in one.read_bytes()] == []
    assert of not in client.get(f"/api/conversations/{cid}").text


def tree(client, name="Coder"):
    with client.app.state.session_factory() as session:
        agent = session.query(Agent).filter(Agent.name == name).one()
        return Path(agent.copy["tree"]), agent.copy


# --- the files ------------------------------------------------------------------------------


def test_a_file_the_judge_lets_through_is_in_the_copy_and_read_there_unasked(
    make_client, wait_run, shop, judge_first, settings_env
):
    judge = judge_first(LineJudge(default="fine"))
    coder = [
        does("read_file", {"path": ".env"}, "r"),
        does("run_command", {"command": "cat .env"}, "c"),
        step(edit("two", "TWO-agent")),
        text("Done."),
    ]
    client, cid, run_id = ran(make_client, wait_run, shop, coder, ".env", "local.json")
    merge = waiting_card(client, run_id)
    root, record = tree(client)
    assert (root / ".env").read_text(encoding="utf-8") == ENV
    assert (root / "local.json").read_text(encoding="utf-8") == LOCAL
    assert not (root / ".env").is_symlink() and (root / ".env").stat().st_nlink == 1
    assert sorted(record["brought"]) == [".env", "local.json"]
    # asked once, for the .env, as it was brought: not for local.json, nor for the readings of it
    assert judge.asked == ["spawn_agent .env"]
    assert any("copies" in fact and ".env" in fact for fact in judge.facts["spawn_agent .env"])
    # none of it is the agent's work: no change on its card, none in its commit
    assert [one["path"] for one in merge.files] == ["lines.txt"]
    assert git(shop, "diff", "--name-only", "main", merge.branch["name"]).split() == ["lines.txt"]
    # its agent sees the names, and a secret's value as ***
    model = model_of(client)
    seen = result_of(model, "r", "Coder")
    assert "APP_NAME=shop" in seen and "***" in seen
    assert "APP_NAME=shop" in result_of(model, "c", "Coder")
    assert "copied in for you" in json.dumps(model.calls_of["Coder"], ensure_ascii=False)
    assert VALUE not in json.dumps(model.calls)
    nowhere_kept(settings_env, client, cid)


def test_a_file_the_judge_refuses_is_said_with_the_reason_and_the_agent_opens(
    make_client, wait_run, shop, judge_first
):
    judge_first(LineJudge(default="risky"))
    coder = [step(edit("two", "TWO-agent")), text("Done.")]
    client, _cid, run_id = ran(
        make_client, wait_run, shop, coder, ".env", "local.json", "../x", "lines.txt", "none.txt"
    )
    waiting_card(client, run_id)
    root, record = tree(client)
    assert not (root / ".env").exists() and record["brought"] == ["local.json"]
    said = result_of(model_of(client), "s")
    assert '".env" (it is named like a secret' in said and "ask them" in said
    for name, why in (("../x", "inside the project"), ("lines.txt", "does not ignore it")):
        assert f'"{name}" (' in said and why in said, said
    assert '"none.txt" (there is no such file)' in said and "Done." in said
    assert VALUE not in said


def test_a_helper_reads_unasked_only_what_was_named_for_it(
    make_client, wait_run, shop, judge_first
):
    judge = judge_first(LineJudge(default="fine"))
    coder = [
        opens(".env", id="t"),
        does("read_file", {"path": ".env"}, "r"),
        step(edit("two", "TWO-agent")),
        text("Done."),
    ]
    helper = [does("read_file", {"path": ".env"}, "h"), text("It runs.")]
    client, _model = make_client(
        {"Lead": [opens(), text("done")], "Coder": coder, "Coder 2": helper}
    )
    cid, run_id = converse(client, project(client, shop), mode="full_auto")
    snap = wait_run(client, cid, run_id, 40)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # brought into the copy they share for the helper: its opener, not let have it, is asked
    assert judge.asked == ["spawn_agent .env", "read_file .env"]
    assert "APP_NAME=shop" in result_of(model_of(client), "h", "Coder 2")
    assert tree(client)[1]["brought"] == [".env"]


def test_a_helper_named_it_too_is_judged_though_its_opener_has_it(
    make_client, wait_run, shop, judge_first
):
    judge = judge_first(LineJudge(default="fine"))
    coder = [opens(".env", id="t"), step(edit("two", "TWO-agent")), text("Done.")]
    client, _model = make_client(
        {
            "Lead": [opens(".env"), text("done")],
            "Coder": coder,
            "Coder 2": [does("read_file", {"path": ".env"}, "h"), text("It runs.")],
        }
    )
    cid, run_id = converse(client, project(client, shop), mode="full_auto")
    snap = wait_run(client, cid, run_id, 40)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert judge.asked == ["spawn_agent .env", "spawn_agent .env"]
    assert "APP_NAME=shop" in result_of(model_of(client), "h", "Coder 2")


@pytest.mark.usefixtures("kept_roles")
def test_an_architects_coder_has_it_in_the_branch_its_first_command_makes(
    make_client, wait_run, shop, judge_first
):
    judge_first(LineJudge(default="fine"))
    client, _model = make_client(
        {
            "Lead": [opens(role="Architect"), text("done")],
            "Architect": [opens(".env", "none.txt", id="c"), text("Designed.")],
            "Coder": [step(edit("two", "TWO-agent")), text("Done.")],
        }
    )
    cid, run_id = converse(client, project(client, shop), mode="full_auto")
    snap = wait_run(client, cid, run_id, 40)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    root, record = tree(client, "Architect")
    assert record["brought"] == [".env"] and (root / ".env").is_file()
    said = result_of(model_of(client), "c", "Architect")
    assert "no such file" in said and '".env"' not in said, said


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_it_goes_with_the_worktree(make_client, wait_run, shop, judge_first, decision):
    judge_first(LineJudge(default="fine"))
    coder = [step(edit("two", "TWO-agent")), text("Done.")]
    client, _cid, run_id = ran(make_client, wait_run, shop, coder, ".env", "local.json")
    merge = waiting_card(client, run_id)
    root, _record = tree(client)
    assert (root / ".env").is_file()
    went = client.post(f"/api/merges/{merge.id}/{decision}")
    assert went.status_code == 200, went.text
    until_true(lambda: not root.exists(), 20)
    assert ("TWO-agent" in (shop / "lines.txt").read_text()) == (decision == "approve")
    assert (shop / ".env").read_text(encoding="utf-8") == ENV
    assert git(shop, "status", "--porcelain").strip() == ""


def test_a_kept_copy_knows_after_a_restart_what_was_brought(
    make_client, wait_run, shop, judge_first
):
    judge_first(LineJudge(default="fine"))
    coder = [step(edit("two", "TWO-agent")), text("Done.")]
    client, _cid, run_id = ran(make_client, wait_run, shop, coder, ".env")
    merge = waiting_card(client, run_id)
    root, _record = tree(client)
    bring_mixin._secrets.clear()
    copy = copies.Copy(shop, root, {}, {}, {})
    with client.app.state.session_factory() as session:
        _as_branch(copy, _kept_branch(session, merge.agent_id, root.parent))
    assert copy.is_brought(".env") and copy.state(".env") is None
    assert VALUE in bring_mixin.known()
    waiting = _as_branch(copies.Copy(shop, root, {}, {}, {}), waiting_branch(merge))
    assert waiting.is_brought(".env") and waiting.state(".env") is None


@pytest.mark.parametrize("now", ["gone", "another"])
@pytest.mark.parametrize("kept", [_kept_branch, waiting_branch])
def test_a_kept_copys_old_secret_stays_masked_though_the_projects_file_changed(
    make_client, wait_run, shop, judge_first, now, kept
):
    judge_first(LineJudge(default="fine"))
    coder = [step(edit("two", "TWO-agent")), text("Done.")]
    client, _cid, run_id = ran(make_client, wait_run, shop, coder, ".env")
    merge = waiting_card(client, run_id)
    root, _record = tree(client)
    if now == "gone":
        (shop / ".env").unlink()
    else:
        (shop / ".env").write_text("APP_NAME=changed", encoding="utf-8")

    def loaded():
        bring_mixin._secrets.clear()
        copy = copies.Copy(shop, root, {}, {}, {})
        with client.app.state.session_factory() as session:
            args = (merge,) if kept is waiting_branch else (session, merge.agent_id, root.parent)
            _as_branch(copy, kept(*args))
        return bring_mixin.known()

    assert VALUE in loaded()
    # What an agent wrote there is not taken for a secret of yours.
    (root / ".env").write_text("SHOP_API_KEY=sk-agent-made-this-up-4711", encoding="utf-8")
    assert not any("made-this-up" in one for one in loaded())


def test_going_on_in_the_waiting_branch_keeps_its_file_out_of_the_record(
    make_client, wait_run, shop, judge_first
):
    judge_first(LineJudge(default="fine"))
    coder = [
        step(edit("two", "TWO-agent")),
        text("done"),
        step(edit("5000", "6000", id="w", path="local.json")),
        step(edit("three", "THREE-agent", id="e2")),
        text("done again"),
    ]
    client, cid, run_id = ran(make_client, wait_run, shop, coder, "local.json")
    root = Path(waiting_card(client, run_id).kept_in)
    go_on = step(call("message_agent", {"to": "Coder", "message": "go on"}, "m"))
    model_of(client).by_agent["Lead"] += [go_on, text("ok")]
    snap = again(client, cid, "go on", wait_run)
    merge = waiting_card(client, next(r["id"] for r in snap["runs"] if r["id"] != run_id))
    assert Path(merge.kept_in) == root and "6000" in (root / "local.json").read_text()
    assert [one["path"] for one in merge.files] == ["lines.txt"]
    with client.app.state.session_factory() as session:
        assert {one.path for one in session.query(FileChange)} == {"lines.txt"}


@pytest.mark.parametrize("changed", [False, True])
def test_a_new_copy_reuses_only_the_bytes_the_judge_saw(
    make_client, wait_run, shop, judge_first, changed
):
    judge = judge_first(LineJudge(default="fine"))
    coder = [step(edit("two", "TWO-agent")), text("done")]
    client, cid, run_id = ran(make_client, wait_run, shop, coder, ".env")
    merge = waiting_card(client, run_id)
    assert client.post(f"/api/merges/{merge.id}/approve").status_code == 200
    if changed:
        (shop / ".env").write_text("APP_NAME=changed", encoding="utf-8")
    model = model_of(client)
    model.by_agent["Coder"] += [step(edit("three", "THREE-agent", id="e2")), text("done")]
    go_on = step(call("message_agent", {"to": "Coder", "message": "go on"}, "m"))
    model.by_agent["Lead"] += [go_on, text("ok")]
    again(client, cid, "go on", wait_run)
    assert judge.asked.count("spawn_agent .env") == (2 if changed else 1)


@pytest.mark.parametrize("removed", [False, True])
def test_a_brought_file_in_a_commit_even_where_it_was_removed(
    make_client, wait_run, shop, monkeypatch, removed
):
    commit = AgentRunner._commit_line

    async def committed(self, owner, copy, first):
        git(copy.root, "add", "-f", "local.json", "lines.txt")
        git(copy.root, "commit", "-qm", "both")
        if not removed:
            raise app_git.Refused("made-up failure")
        git(copy.root, "rm", "--cached", "local.json")
        git(copy.root, "commit", "-qm", "only lines")
        return await commit(self, owner, copy, first)

    monkeypatch.setattr(AgentRunner, "_commit_line", committed)
    coder = [step(edit("two", "TWO-agent")), text("done")]
    client, _cid, run_id = ran(make_client, wait_run, shop, coder, "local.json")
    merge = waiting_card(client, run_id)
    url = f"/api/merges/{merge.id}/approve"
    if not removed:
        (held,) = [one for one in merge.files if one["path"] == "local.json"]
        assert held["state"] == "refused" and held["diff"] is None
        assert HELD_BROUGHT in merge.branch["held"].values()
    ways = [{"way": "pull_request"}, {"keep_branch": True}]
    if not removed:
        ways += [{"way": "merge"}, {"way": "uncommitted"}]
    for way in ways:
        went = client.post(url, json=way)
        assert went.status_code == 409, went.text
        assert "local.json" in went.text and "out of the commits" in went.text
        assert (shop / "lines.txt").read_bytes() == LINES.encode()
    if removed:
        assert client.post(url).status_code == 200
        assert "TWO-agent" in (shop / "lines.txt").read_text()


def test_a_brought_file_its_agent_commits_is_held_off_the_merge(
    make_client, wait_run, shop, judge_first
):
    judge_first(LineJudge(default="fine"))
    coder = [
        step(edit("two", "TWO-agent")),
        does("run_command", {"command": "git add -f local.json"}, "a"),
        does("run_command", {"command": 'git commit -m "all of it"'}, "c"),
        text("Done."),
    ]
    client, _cid, run_id = ran(make_client, wait_run, shop, coder, "local.json")
    merge = waiting_card(client, run_id)
    if "local.json" not in git(shop, "ls-tree", "--name-only", merge.branch["name"]).split():
        pytest.skip("the agent's own git was not let commit it here")
    (held,) = [one for one in merge.files if one["path"] == "local.json"]
    assert held["note"] == HELD_BROUGHT and held["diff"] is None
    went = client.post(f"/api/merges/{merge.id}/approve")
    assert went.status_code >= 400 or went.json()["status"] != "applied", went.text


def test_a_change_of_a_brought_file_keeps_no_record_of_it(make_client, wait_run, shop, judge_first):
    judge_first(LineJudge(default="fine"))

    def writes(old, new, id):
        args = {"path": ".env", "old_string": old, "new_string": new}
        return does("edit_file", args, id)

    coder = [
        does("read_file", {"path": ".env"}, "r"),
        writes("APP_NAME=shop", "APP_NAME=shop2", "w"),
        does("write_file", {"path": ".env", "content": "SHOP_API_KEY=***\n"}, "m"),
        step(edit("two", "TWO-agent")),
        text("Done."),
    ]
    client, _cid, run_id = ran(make_client, wait_run, shop, coder, ".env")
    waiting_card(client, run_id)
    root, _record = tree(client)
    assert (root / ".env").read_text(encoding="utf-8") == ENV.replace("shop\n", "shop2\n")
    assert (shop / ".env").read_text(encoding="utf-8") == ENV
    assert "would be written with ***" in result_of(model_of(client), "m", "Coder")
    with client.app.state.session_factory() as session:
        assert {one.path for one in session.query(FileChange)} == {"lines.txt"}


CLI_SCRIPTS = {
    "claude_app": [
        {"tool": "Read", "input": {"file_path": "CWD/.env"}, "result": ENV},
        WRITE,  # (work of its own: its worktree waits with its card)
        {"say": "It runs."},
    ],
    "native_app": [{"write": "hello.py", "content": "print('hello')\n"}, {"say": "It runs."}],
    "copilot_native": [PATCH, {"say": "It runs."}],
    "session_app": [
        {"call": "read_file", "args": {"path": ".env"}},
        {"call": "write_file", "args": {"path": "made.py", "content": "print('hello')\n"}},
        {"say": "It runs."},
    ],
}


@pytest.mark.parametrize("kind", CLI_SCRIPTS)
def test_each_way_a_cli_works_has_the_file_in_its_copy(request, wait_run, shop, settings_env, kind):
    app = request.getfixturevalue(kind)
    client, provider, *_ = app(CLI_SCRIPTS[kind], default_steps=[opens(".env"), text("done")])
    cid, run_id = begin(client, shop, provider)
    snap = wait_run(client, cid, run_id, timeout=40)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    root = tree_of(client, snap)
    assert (root / ".env").read_text(encoding="utf-8") == ENV
    if kind == "copilot_native":
        assert Path(app.record()["create"]["workingDirectory"]) == root
    elif kind != "session_app":  # (a session is told as it works)
        assert Path(app.record()["cwd"]) == root
        told = app.record()["stdin"]
        assert "copied in for you" in told and "is yours: start the app" in told
    nowhere_kept(settings_env, client, cid)


# --- which files ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "replacement", "allowed"),
    [
        (".env", "APP_NAME=other", False),
        ("local.json", "-----BEGIN PRIVATE KEY-----", False),
        ("local.json", '{"port": 6000}', True),
    ],
)
def test_only_the_bytes_let_through_or_a_still_plain_config_are_copied(
    make_client, wait_run, shop, judge_first, monkeypatch, name, replacement, allowed
):
    judge_first(LineJudge(default="fine"))
    original = bring_mixin.look

    def swapped(project, path):
        found = original(project, path)
        (project / path).write_text(replacement, encoding="utf-8")
        return found

    monkeypatch.setattr(bring_mixin, "look", swapped)
    coder = [step(edit("two", "TWO-agent")), text("done")]
    client, _cid, _run = ran(make_client, wait_run, shop, coder, name)
    root, record = tree(client)
    assert (name in record.get("brought", [])) == allowed
    if allowed:
        assert (root / name).read_text() == replacement
    else:
        assert not (root / name).exists()
        assert "it changed since it was let through" in result_of(model_of(client), "s")


def test_a_key_far_along_a_long_line_is_judged_too(make_client, wait_run, shop, judge_first):
    judge = judge_first(LineJudge(default="risky"))
    (shop / "local.json").write_text(" " * 3000 + "-----BEGIN PRIVATE KEY-----")
    coder = [step(edit("two", "TWO-agent")), text("done")]
    client, _cid, _run = ran(make_client, wait_run, shop, coder, "local.json")
    assert judge.asked == ["spawn_agent local.json"]
    assert not (tree(client)[0] / "local.json").exists()


def test_the_judge_looks_at_the_bytes_returned_by_look(
    make_client, wait_run, shop, judge_first, monkeypatch
):
    judge = judge_first(LineJudge(default="risky"))
    key = b"-----BEGIN PRIVATE KEY-----"
    monkeypatch.setattr(bring_mixin, "look", lambda *_: ("local.json", key))
    coder = [step(edit("two", "TWO-agent")), text("done")]
    client, _cid, _run = ran(make_client, wait_run, shop, coder, "local.json")
    assert judge.asked == ["spawn_agent local.json"]
    assert not (tree(client)[0] / "local.json").exists()


def test_the_agent_record_precedes_the_write(make_client, wait_run, shop, monkeypatch):
    seen = []
    real = Workspace.write_new
    bring = AgentRunner._bring_in

    def bringing(self, *args):
        def watch(ws, path, data):
            with self._factory() as session:
                agent = session.query(Agent).filter(Agent.name == "Coder").one()
                seen.append((agent.copy or {}).get("brought"))
            real(ws, path, data)

        monkeypatch.setattr(Workspace, "write_new", watch)
        bring(self, *args)

    monkeypatch.setattr(AgentRunner, "_bring_in", bringing)
    coder = [step(edit("two", "TWO-agent")), text("done")]
    ran(make_client, wait_run, shop, coder, "local.json")
    assert seen == [["local.json"]]


@pytest.fixture
def copy_of_shop(shop, tmp_path):
    root = tmp_path / "copy"
    root.mkdir()
    return copies.Copy(shop, root, {}, {}, {})


@pytest.mark.parametrize("exists", [False, True])
def test_the_destination_cannot_cross_a_link_even_within_the_copy(copy_of_shop, exists):
    copy = copy_of_shop
    (copy.project / "more").mkdir()
    (copy.project / "more" / "config").write_bytes(b"plain")
    link, folder = copy.root / "more", copy.root / "elsewhere"
    folder.mkdir()
    if exists:
        (folder / "config").write_bytes(b"plain")
    if sys.platform == "win32":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(folder)], check=True)
    else:
        link.symlink_to(folder, target_is_directory=True)
    grant = (hashlib.sha256(b"plain").hexdigest(), False)
    with pytest.raises(ToolError, match="link"):
        bring_mixin._put(copy, "more/config", grant, lambda: None)
    assert not copy.brought and (folder / "config").exists() == exists


@pytest.fixture
def reader(copy_of_shop):
    copy = copy_of_shop
    grant = (hashlib.sha256((copy.project / ".env").read_bytes()).hexdigest(), True)
    bring_mixin._put(copy, ".env", grant, lambda: None)
    runner = bring_mixin.BringMixin()
    runner._copy_of = lambda _: copy
    runner._may_bring = {"child": {".env": grant}}
    return runner, SimpleNamespace(agent_id="child"), copy


def test_only_its_own_writes_keep_the_read_exemption(reader):
    runner, ctx, copy = reader
    target = copy.root / ".env"
    assert runner._let_have(ctx, target)
    planned = PlannedChange(".env", "modify", ENV, "APP_NAME=edited")
    assert runner._write_brought(copy, planned)[0] == "succeeded"
    assert runner._let_have(ctx, target)
    target.write_bytes(b"something else")
    assert not runner._let_have(ctx, target)
    target.write_bytes(planned.after.encode())
    os.link(target, copy.root / "also")
    assert not runner._let_have(ctx, target)


def test_another_agents_yes_for_newer_bytes_does_not_open_the_older_copy(reader):
    _runner, _ctx, copy = reader
    (copy.project / ".env").write_bytes(b"APP_NAME=newer")
    grant = (hashlib.sha256(b"APP_NAME=newer").hexdigest(), True)
    with pytest.raises(ToolError, match="has one already"):
        bring_mixin._put(copy, ".env", grant, lambda: None)


def test_a_file_that_could_not_be_written_is_not_known_as_brought(copy_of_shop, monkeypatch):
    copy, kept = copy_of_shop, []

    def full(*_):
        raise OSError("disk full")

    monkeypatch.setattr(Workspace, "write_new", full)
    grant = (hashlib.sha256((copy.project / ".env").read_bytes()).hexdigest(), True)
    with pytest.raises(ToolError, match="could not be copied"):
        bring_mixin._put(copy, ".env", grant, lambda: kept.append(copy.brought))
    assert kept == [(".env",), ()] and not copy.brought


def test_an_option_may_name_a_brought_file_but_is_not_its_name(reader):
    runner, ctx, _copy = reader
    assert not runner._names_brought(ctx, "cat other=.env", None)[0]
    assert not runner._names_brought(ctx, "cat --env-file=.env", None)[0]
    assert runner._names_brought(ctx, "run --env-file=.env", None)[1]


def test_only_one_literal_operand_and_plain_printer_options_are_exempt(reader):
    runner, ctx, _copy = reader
    for command in (
        "cat -n .env",
        "head -n 5 .env",
        "tail -n 2 .env",
        "Get-Content .env -TotalCount 5",
    ):
        assert runner._names_brought(ctx, command, None)[0], command
    for command in (
        "cat .env .env",
        "cat -n .env other",
        "cat 5 .env",
        "head -n 5 .env > out",
        "cat .env | more",
        "tail -f .env",
        "Get-Content .env,.env",
    ):
        assert not runner._names_brought(ctx, command, None)[0], command


def refused(project, name):
    with pytest.raises(ToolError) as said:
        look(project, name)
    return str(said.value)


def test_only_a_plain_ignored_file_in_the_project_may_be_brought(shop, tmp_path):
    assert look(shop, ".env") == (".env", (shop / ".env").read_bytes())
    (shop / "more").mkdir()
    (shop / "more" / "big.bin").write_bytes(b"x" * (MOST_BYTES + 1))
    (shop / "more" / "a.txt").write_text("a", encoding="utf-8")
    (shop / ".koloni").mkdir(exist_ok=True)
    (shop / ".koloni" / "x.txt").write_text("a", encoding="utf-8")
    (shop / ".claude").mkdir()
    (shop / ".claude" / "x.txt").write_text("a", encoding="utf-8")
    away = tmp_path / "away.txt"
    away.write_text("a", encoding="utf-8")
    os.link(shop / "more" / "a.txt", shop / "more" / "b.txt")
    assert look(shop, "./.env")[0] == ".env"
    for name in ("", "../away.txt", str(away), str(shop / ".env"), "more/../.env"):
        assert "names no file" in refused(shop, name) or "inside the project" in refused(shop, name)
    assert "own" in refused(shop, ".git/config")
    assert "own" in refused(shop, ".koloni/x.txt") and "own" in refused(shop, ".claude/x.txt")
    assert "plain file" in refused(shop, "more")
    assert "1 MB" in refused(shop, "more/big.bin")
    assert "hard link" in refused(shop, "more/a.txt")
    assert "does not ignore" in refused(shop, "lines.txt")


@pytest.mark.parametrize("folder", [False, True])
def test_a_link_is_never_followed(shop, tmp_path, folder):
    away = tmp_path / "away"
    away.mkdir()
    (away / "a.txt").write_text("a", encoding="utf-8")
    link = shop / "more"
    if sys.platform == "win32" and folder:
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(away)], check=True)
    else:
        try:
            link.symlink_to(away if folder else away / "a.txt", target_is_directory=folder)
        except OSError:
            pytest.skip("no links may be made here")
    assert "a link" in refused(shop, "more/a.txt" if folder else "more")


def test_the_projects_own_list_names_the_ignored_files_there_are(shop):
    assert included(shop) == []
    (shop / ".worktreeinclude").write_text(
        "# what a worktree needs\n.env*\nlocal.json\nlines.txt\n*.gone\nnode_modules/\n",
        encoding="utf-8",
    )
    (shop / ".env.example").write_text("SHOP_API_KEY=\n", encoding="utf-8")  # (not ignored)
    assert included(shop) == [".env", "local.json"]


def test_the_orchestrator_is_told_of_it_and_what_the_list_names(make_client, wait_run, shop):
    (shop / ".worktreeinclude").write_text(".env\n", encoding="utf-8")
    client, _cid, _run = ran(make_client, wait_run, shop, [], lead=[text("done")])
    sent = json.dumps(model_of(client).calls[0], ensure_ascii=False)
    assert BRING_PROMPT.split("{listed}")[0] in sent
    assert '.worktreeinclude names these for it: \\".env\\"' in sent
    spawn = next(
        one["function"]
        for one in model_of(client).tool_args[0]
        if one["function"]["name"] == "spawn_agent"
    )
    assert "bring" in spawn["parameters"]["properties"]


# --- the secrets ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "written", "found"),
    [
        (".env", f"export SHOP_API_KEY='{VALUE}'  # the shop's", VALUE),
        (".env", f"PLAIN={VALUE}", VALUE),
        (".npmrc", "//registry.example/:_authToken=ordinary-token", "ordinary-token"),
        ("appsettings.json", json.dumps({"shop": {"apiKey": VALUE}}), VALUE),
        ("config.yml", f"db:\n  password: {VALUE}\n", VALUE),
        ("local.ini", f"[db]\nclient-secret = {VALUE}\n", VALUE),
        ("token.txt", f"{VALUE}\n", VALUE),
        (
            "server.key",
            "-----BEGIN PRIVATE KEY-----\nTWFkZXVwTWFkZXVw\n-----END",
            "TWFkZXVwTWFkZXVw",
        ),
    ],
)
def test_the_secrets_of_a_file_are_found(path, written, found):
    assert found in secrets_in(path, written.encode())


def test_what_is_no_secret_is_left_in_sight():
    kept = f"[default]\nregion = eu-central-1\naws_secret_access_key = {VALUE}\n"
    assert secrets_in("credentials", kept.encode()) == [VALUE]
    assert (
        secrets_in("local.json", b'{"port": 5000, "name": "shop", "url": "http://localhost"}') == []
    )


def test_a_line_of_dashes_and_a_word_are_no_secret():
    plain = f"RULE={'-' * 40}\nHOST=postgres-primary-1\nWORD={'f' * 40}\n"
    assert secrets_in("local.ini", plain.encode()) == []


def test_a_value_the_last_commit_holds_is_no_secret(shop, monkeypatch):
    monkeypatch.setattr(bring_mixin, "MOST_SECRETS", 1)
    (shop / "compose.yml").write_text("POSTGRES_PASSWORD: dev-password-1\n", encoding="utf-8")
    git(shop, "add", "compose.yml")
    git(shop, "commit", "-q", "-m", "compose")
    bring_mixin._learn(shop, ".env", f"DB_PASSWORD=dev-password-1\nSHOP_API_KEY={VALUE}".encode())
    assert bring_mixin._secrets == {VALUE}
    assert raw.hide(ENV, bring_mixin.known()) == ENV.replace(VALUE, "***")
    assert app_git.committed_already(shop, ["-e", "not there"]) == set()


# --- the port -------------------------------------------------------------------------------


def test_two_agents_get_two_ports_though_the_machine_offers_one_twice(
    monkeypatch,
):
    ports = iter([53124, 53124, 53125])

    class Offers:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def bind(self, _at):
            self.port = next(ports)

        def getsockname(self):
            return "127.0.0.1", self.port

    monkeypatch.setattr(bring_mixin.socket, "socket", Offers)
    assert bring_mixin._free_port([]) == 53124
    assert bring_mixin._free_port([53124]) == 53125


def test_an_agent_on_a_branch_is_told_its_port(make_client, wait_run, shop):
    coder = [step(edit("two", "TWO-agent")), text("Done.")]
    client, _cid, run_id = ran(make_client, wait_run, shop, coder)
    waiting_card(client, run_id)
    said = json.dumps(model_of(client).calls_of["Coder"])
    assert "is yours: start the app" in said


ASKS = (
    "import urllib.request as u;print(u.urlopen(open('at.txt').read(),timeout=5).read().decode())"
)


def test_an_agent_serves_the_app_in_its_copy_until_its_work_ends(make_client, wait_run, shop):
    """Seen live (28 Dec 2026): told to look at its app's page, 4 of 4 agents could not keep the
    server up - KOLONİ ran none in a copy, and what their shell started ended with its command."""
    served = SERVER.replace("server.serve_forever()", "") + (
        "open('at.txt', 'w').write(f'http://127.0.0.1:{server.server_address[1]}/')\n"
        "server.serve_forever()\n"
    )
    up = {"command": "python -u serve.py", "keep_running": True}
    coder = [
        does("write_file", {"path": "serve.py", "content": served}, "w"),
        does("run_command", up, "up"),
        does("run_command", {"command": f'python -c "{ASKS}"'}, "ask"),
        text("Done."),
    ]
    client, cid, run_id = ran(make_client, wait_run, shop, coder)
    waiting_card(client, run_id)
    said = result_of(model_of(client), "up", "Coder")
    assert "keeps running as command" in said and "stopped when your work ends" in said
    assert "served" in result_of(model_of(client), "ask", "Coder")
    server = client.get(f"/api/conversations/{cid}").json()["commands"][0]
    assert (server["keep_running"], server["status"]) == (True, "killed")
    assert not client.app.state.runner.commands.with_agent


def test_an_agents_server_with_no_copy_to_run_in_ends_with_its_work_too(
    make_client, wait_run, project_dir
):
    """The review: in a repository with no commit an agent works in the project itself, and what
    it had started there stayed on after it."""
    git(project_dir, "init", "-q")
    waits = "import time; print('up', flush=True); time.sleep(60)"
    up = {"command": f'python -c "{waits}"', "keep_running": True}
    coder = [does("run_command", up, "up"), text("Done.")]
    client, cid, _run_id = ran(
        make_client, wait_run, project_dir, coder, lead=[opens(), text("done")]
    )
    assert "stopped when your work ends" in result_of(model_of(client), "up", "Coder")
    (server,) = client.get(f"/api/conversations/{cid}").json()["commands"]
    assert server["status"] == "killed"


def test_an_env_the_agent_wrote_to_run_the_app_holds_no_take_in(make_client, wait_run, shop):
    """Seen live (28 Dec 2026): two of two agents wrote a made-up .env to try the app, and their
    finished work was left to the user, the judge refusing its deletion."""
    coder = [
        does("write_file", {"path": ".env", "content": "SHOP_API_KEY=only-a-test-key\n"}, "w"),
        step(edit("two", "TWO-agent")),
        text("Done."),
    ]
    lead = [opens(), take(id="t"), text("done")]
    client, cid, _run_id = ran(make_client, wait_run, shop, coder, lead=lead)
    said = result_of(model_of(client), "t")
    (merge,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert merge["status"] == "applied", said
    # (Said all the same: the user may have asked for a line in their own.)
    assert OWN_ENV.format(files=".env") in result_of(model_of(client), "s")
    assert "TWO-agent" in (shop / "lines.txt").read_text(encoding="utf-8")
    assert (shop / ".env").read_text(encoding="utf-8") == ENV
    assert "only-a-test-key" not in git(shop, "log", "-p", "--all")


def test_a_file_the_branchs_own_new_rule_ignores_holds_no_take_in(make_client, wait_run, shop):
    """Seen live (29 Dec 2026): "git add failed", and the whole work was left to the user's click."""
    ignore = ".env\nlocal.json\nmore/\ngizli/\n.env.test\n"
    coder = [
        does("write_file", {"path": "gizli/anahtar.txt", "content": "only-a-test-key\n"}, "w"),
        does("write_file", {"path": ".env.test", "content": "A=only-a-test-key\n"}, "e"),
        does("read_file", {"path": ".gitignore"}, "r"),
        does("write_file", {"path": ".gitignore", "content": ignore}, "i"),
        step(edit("two", "TWO-agent")),
        text("Done."),
    ]
    lead = [opens(), take(id="t"), text("done")]
    client, cid, _run_id = ran(make_client, wait_run, shop, coder, lead=lead)
    said = result_of(model_of(client), "t")
    (merge,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert merge["status"] == "applied", said
    assert [one["path"] for one in merge["files"]] == [".gitignore", "lines.txt"]
    told = GIT_IGNORES.format(files=".env.test, gizli/")
    assert told in result_of(model_of(client), "s")
    assert (shop / ".gitignore").read_text(encoding="utf-8") == ignore
    assert "TWO-agent" in (shop / "lines.txt").read_text(encoding="utf-8")
    assert not (shop / "gizli").exists()
    assert "only-a-test-key" not in git(shop, "log", "-p", "--all")


def test_a_file_its_agent_took_out_of_git_under_its_own_new_rule_goes_out_of_the_project(
    make_client, wait_run, shop
):
    """A review's: `git rm` and a rule over its folder - the rule alone came in, unsaid."""
    (shop / "conf").mkdir()
    (shop / "conf/db.json").write_text("{}\n", encoding="utf-8")
    git(shop, "add", "conf")
    git(shop, "commit", "-qm", "conf")
    ignore = ".env\nlocal.json\nmore/\nconf/\n"
    coder = [
        does("run_command", {"command": "git rm -q conf/db.json"}, "g"),
        does("read_file", {"path": ".gitignore"}, "r"),
        does("write_file", {"path": ".gitignore", "content": ignore}, "i"),
        text("Done."),
    ]
    lead = [opens(), take(id="t"), text("done")]
    client, cid, _run_id = ran(make_client, wait_run, shop, coder, lead=lead)
    said = result_of(model_of(client), "t")
    (merge,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert merge["status"] == "applied", said
    assert [one["path"] for one in merge["files"]] == [".gitignore", "conf/db.json"]
    assert "conf" not in result_of(model_of(client), "s").partition("Not taken in")[2]
    assert git(shop, "ls-files", "conf") == "" and not (shop / "conf/db.json").exists()


def makes(files, id="m"):
    """A command of the agent's that writes these files, as a build or a training does."""
    code = (
        "import pathlib as p; [(p.Path(f).parent.mkdir(parents=True, exist_ok=True), "
        f"p.Path(f).write_text('x')) for f in {files}]"
    )
    return does("run_command", {"command": f'python -c "{code}"'}, id)


def rules(shop, *more):
    (shop / ".gitignore").write_text("\n".join([".env", *more, ""]), encoding="utf-8")
    git(shop, "commit", "-qam", "rules")


def test_what_git_ignores_of_an_agents_work_is_named_by_its_folder(make_client, wait_run, shop):
    """A review's: 19,000 files of `.next/` pushed the trained model out of the list, and all their
    names went on the card; `dist/` went unsaid."""
    rules(shop, ".next/", "dist/", "models/", "__pycache__/", "net", "net.bin")
    made = [f".next/{n}.js" for n in range(40)] + ["net", "net.bin"]  # (one the other's beginning)
    made += ["dist/app.whl", "models/m.pt", "__pycache__/x.pyc", "sub/__pycache__/y.pyc"]
    coder = [makes(made), step(edit("two", "TWO-agent")), text("Done.")]
    client, cid, run_id = ran(make_client, wait_run, shop, coder)
    told = GIT_IGNORES.format(files=".next/, dist/, models/, net, net.bin")
    assert told in result_of(model_of(client), "s")
    assert waiting_card(client, run_id).branch["ignored"] == told
    # (the card: their names, the sentence its own; its worktree, to copy them from)
    (card,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert card["branch"]["made_ignored"] == [".next/", "dist/", "models/", "net", "net.bin"]
    assert "only_ignored" not in card["branch"] and (Path(card["kept_in"]) / "models").is_dir()


@pytest.mark.parametrize("made", ["models/m.pt", "dist/app.whl", "__pycache__/x.pyc"])
def test_a_worktree_with_nothing_but_what_git_ignores_is_kept(make_client, wait_run, shop, made):
    """A review's: a trained model went with its worktree, and then it was said to save it."""
    rules(shop, "dist/", "models/", "__pycache__/")
    lead = [opens(), take(id="t"), text("done")]  # (taken in unlooked: it stays all the same)
    client, cid, _run_id = ran(
        make_client, wait_run, shop, [makes([made]), text("Done.")], lead=lead
    )
    said = result_of(model_of(client), "s")
    root, _record = tree(client)
    held = client.get(f"/api/conversations/{cid}").json()["merges"]
    if "pycache" in made:  # (every run makes them)
        assert not held and not root.exists() and "git ignores" not in said
        return
    told = result_of(model_of(client), "t")
    assert (root / made).exists() and [one["status"] for one in held] == ["kept"], told
    folder = made.partition("/")[0] + "/"
    assert ONLY_IGNORED.format(files=folder, folder=root) in said, said
    # (Its card asks nothing: there is nothing to put in, and a press says so.)
    assert held[0]["files"] == [] and held[0]["branch"]["note"] is None
    assert held[0]["branch"]["made_ignored"] == [folder] and held[0]["branch"]["only_ignored"]
    assert client.post(f"/api/merges/{held[0]['id']}/approve").status_code == 409
    # (Its discard is the Orchestrator's still, as any card's.)
    drop = does("take_in", {"agent": "Coder", "way": "discard"}, "d")
    model_of(client).by_agent["Lead"] += [drop, text("gone")]
    again(client, cid, "not needed", wait_run)
    gone = result_of(model_of(client), "d")
    assert gone.startswith("DISCARDED") and not root.exists(), gone


def test_an_agent_that_only_looks_leaves_no_card_for_what_git_ignores(make_client, wait_run, shop):
    """A Tester's build or test run leaves such files: its report is its work."""
    rules(shop, "dist/")
    client, cid, _run_id = ran(make_client, wait_run, shop, [], lead=[text("hello")])
    by = model_of(client).by_agent
    by["Tester"] = [makes(["dist/app.whl"]), text("They pass.")]
    by["Lead"] += [opens(role="Tester"), text("done")]
    again(client, cid, "test it", wait_run)
    root, _record = tree(client, "Tester")
    assert "They pass." in result_of(model_of(client), "s")
    assert not client.get(f"/api/conversations/{cid}").json()["merges"] and not root.exists()


def test_a_file_its_agent_took_out_of_git_alone_stays_in_the_project(make_client, wait_run, shop):
    """A review's: `git rm --cached` and a rule for it, taken in, deleted the user's own file."""
    (shop / "cfg.json").write_text("{}\n", encoding="utf-8")
    git(shop, "add", "cfg.json")
    git(shop, "commit", "-qm", "cfg")
    ignore = ".env\nlocal.json\nmore/\ncfg.json\n"
    coder = [
        does("run_command", {"command": "git rm -q --cached cfg.json"}, "g"),
        makes(["cfg.json"]),
        does("read_file", {"path": ".gitignore"}, "r"),
        does("write_file", {"path": ".gitignore", "content": ignore}, "i"),
        text("Done."),
    ]
    lead = [opens(), take(id="t"), text("done")]
    client, cid, _run_id = ran(make_client, wait_run, shop, coder, lead=lead)
    (merge,) = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert merge["status"] == "applied", result_of(model_of(client), "t")
    assert [one["path"] for one in merge["files"]] == [".gitignore"]
    assert (shop / "cfg.json").read_text(encoding="utf-8") == "{}\n"


def test_the_worktrees_own_rules_say_what_is_ignored(make_client, wait_run, shop):
    """A review's: a rule its agent took out still held its file back; and a file it committed,
    then took out of git and ignored, went unsaid."""
    coder = [
        does("write_file", {"path": "k.txt", "content": "k\n"}, "k"),
        does("run_command", {"command": "git add k.txt"}, "g1"),
        does("run_command", {"command": "git commit -qm k"}, "g2"),
        does("run_command", {"command": "git rm -q --cached k.txt"}, "g3"),
        does("write_file", {"path": "more/card.md", "content": "a card\n"}, "w"),
        does("read_file", {"path": ".gitignore"}, "r"),
        does("write_file", {"path": ".gitignore", "content": ".env\nk.txt\n"}, "i"),
        text("Done."),
    ]
    client, _cid, run_id = ran(make_client, wait_run, shop, coder)
    merge = waiting_card(client, run_id)
    assert [one["path"] for one in merge.files] == [".gitignore", "more/card.md"]
    assert GIT_IGNORES.format(files="k.txt") in result_of(model_of(client), "s")


@pytest.mark.parametrize("name", [".env", ".npmrc"])
def test_an_agents_own_env_alone_is_said_and_no_ignored_file_holds(
    make_client, wait_run, shop, name
):
    """The review of the rule above: an agent asked for a line in the user's .env writes just that
    - its copy went, and nobody heard of it. Another file of keys git ignores is said as any such
    file, and holds nothing back (K325): it reaches no branch."""
    (shop / ".gitignore").write_text(".env\n.npmrc\n", encoding="utf-8")
    git(shop, "commit", "-qam", "ignore")
    (shop / ".npmrc").write_text("the user's\n", encoding="utf-8")
    coder = [does("write_file", {"path": name, "content": "A=1\n"}, "w")]
    coder += [step(edit("two", "TWO-agent"))] if name == ".npmrc" else []
    coder.append(text("Done."))
    client, cid, _run_id = ran(make_client, wait_run, shop, coder, lead=[opens(), text("done")])
    said = result_of(model_of(client), "s")
    held = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert (OWN_ENV.format(files=name) in said) == (name == ".env"), said
    assert bool(held) == (name == ".npmrc"), said
    assert (GIT_IGNORES.format(files=name) in said) == (name == ".npmrc"), said
    assert not held or [one["path"] for one in held[0]["files"]] == ["lines.txt"]
    assert name == ".env" or (shop / name).read_text(encoding="utf-8") == "the user's\n"

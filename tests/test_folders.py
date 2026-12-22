"""Slice 75 beyond its acceptance set: how the lists add up, a command in a folder to read in
only, and what the native CLIs are given. (The agent's ask_folder went in 0.2.1's k-yol-kartsiz.)"""

import json
import os
from pathlib import Path

import pytest

from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_agy_hook_scenarios import hooked_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claude_native import (
    claude_app,  # noqa: F401  (a fixture)
    hooked,
)
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_outside_folders_scenarios import conversation, project, read
from tests.test_spawn import call, step

ORIGIN = {"Origin": "http://127.0.0.1:8790"}


@pytest.fixture
def shelf(tmp_path):
    folder = tmp_path / "shelf"
    (folder / "inner").mkdir(parents=True)
    (folder / "notes.md").write_text("shelf notes\n", encoding="utf-8")
    return folder


def start(client, pid, mode="full_auto"):
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": mode},
        headers=ORIGIN,
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
    return cid, run["run"]["id"]


# --- the lists ---------------------------------------------------------------------------------


def lists(client, project_dir, **patch):
    """A project's folder lists set as given: the answer, refused or not."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    return client.patch(f"/api/projects/{pid}", headers=ORIGIN, json=patch)


def test_a_network_path_is_refused_in_the_lists(client, project_dir):
    network = "\\\\server\\share" if os.name == "nt" else "//server/share"
    refused = lists(client, project_dir, read_in=[network])
    assert refused.status_code == 422 and "network" in refused.text


def test_a_write_folder_inside_a_read_folder_is_written_in(
    make_client, wait_run, project_dir, shelf
):
    client, _model = make_client([write(str(shelf / "inner" / "out.md"), "x\n"), text("ok")])
    pid = project(client, project_dir, read_in=[str(shelf)], also_in=[str(shelf / "inner")])
    cid, run_id = start(client, pid)
    snap = wait_run(client, cid, run_id)
    assert snap["tool_calls"][0]["status"] == "succeeded"
    assert (shelf / "inner" / "out.md").read_text(encoding="utf-8") == "x\n"


@pytest.mark.judge
def test_a_command_run_in_a_folder_to_read_in_is_judged_at_full_auto(
    make_client, wait_run, project_dir, shelf
):
    from tests.judged_helpers import LineJudge, judge_on

    client, _model = make_client([cmd("echo hi", cwd=str(shelf)), text("ok")])
    judge = judge_on(client, LineJudge(default="risky"))
    pid = project(client, project_dir, read_in=[str(shelf)])
    cid, run_id = start(client, pid)
    snap = wait_run(client, cid, run_id)
    (tool,) = snap["tool_calls"]
    assert tool["name"] == "run_command" and tool["status"] == "denied"
    assert judge.asked == ["echo hi"] and judge.facts["echo hi"], judge.facts


def test_an_agent_is_told_the_folders_to_read_in(make_client, wait_run, project_dir, shelf):
    client, model = make_client([text("ok")])
    pid = project(client, project_dir, read_in=[str(shelf)])
    cid, run_id = start(client, pid)
    wait_run(client, cid, run_id)
    assert (
        f"You may also read in these folders outside the project: {shelf}"
        in (model.calls[0][0]["content"])
    )


def test_no_role_asks_for_a_folder_any_more(client):
    # (0.2.1's k-yol-kartsiz, Q6: the agent's ask_folder went with its card - each step outside is
    # judged; the user adds folders from the folder button)
    roles = {role["name"]: role["tools"] for role in client.get("/api/roles").json()}
    assert not [name for name, tools in roles.items() if "ask_folder" in tools]


def test_a_conversations_folder_to_read_in_is_changed_from_the_apps_own_page_only(
    make_client, wait_run, project_dir, shelf
):
    client, _model = make_client([text("ok")])
    pid = project(client, project_dir)
    cid, run_id = start(client, pid)
    wait_run(client, cid, run_id)
    client.patch(f"/api/conversations/{cid}", json={"read_in": [str(shelf)]}, headers=ORIGIN)
    refused = client.patch(f"/api/conversations/{cid}", json={"read_in": [str(shelf), "C:\\other"]})
    assert refused.status_code == 403
    assert conversation(client, cid)["read_in"] == [str(shelf)]
    assert client.patch(f"/api/conversations/{cid}", json={"read_in": []}).status_code == 403
    client.patch(f"/api/conversations/{cid}", json={"read_in": []}, headers=ORIGIN)
    assert conversation(client, cid)["read_in"] == []


# --- the native CLIs ---------------------------------------------------------------------------


def native(client, provider, project_dir, mode, **patch):
    pid = project(client, project_dir, **patch)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": mode, "provider_id": provider["id"]},
        headers=ORIGIN,
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
    return cid, run["run"]["id"]


def added(argv):
    return [argv[i + 1] for i, word in enumerate(argv) if word == "--add-dir"]


def test_claude_code_is_handed_only_the_folder_to_write_in(
    claude_app,
    wait_run,
    project_dir,
    shelf,
    tmp_path,  # noqa: F811
):
    other = tmp_path / "other"
    other.mkdir()
    client, provider, _ = claude_app(
        [
            {"tool": "Read", "input": {"file_path": str(shelf / "notes.md")}},
            {"tool": "Write", "input": {"file_path": str(shelf / "out.md"), "content": "x"}},
            {"say": "done"},
        ]
    )
    cid, run_id = native(
        client, provider, project_dir, "full_auto", read_in=[str(shelf)], also_in=[str(other)]
    )
    wait_run(client, cid, run_id)
    # (its own check decides on both; told in its instructions to change nothing there)
    assert hooked(claude_app) == [None, None]
    # Only the folder to write in is handed over.
    assert added(claude_app.record()["argv"]) == [str(other)]


@pytest.mark.parametrize("level", ["full_auto", "full_access"])
def test_agys_sandbox_is_given_only_the_folder_to_write_in(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
    shelf,
    tmp_path,
    level,
):
    other = tmp_path / "other"
    other.mkdir()
    client, provider = hooked_app([{"say": "Looked."}])
    cid, run_id = native(
        client, provider, project_dir, level, read_in=[str(shelf)], also_in=[str(other)]
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (at Full access no sandbox holds it)
    assert added(hooked_app.record()["argv"]) == ([str(other)] if level == "full_auto" else [])


def test_codex_is_given_only_the_folder_to_write_in_and_told_of_the_one_to_read_in(
    native_app,
    wait_run,
    project_dir,
    shelf,
    tmp_path,  # noqa: F811
):
    other = tmp_path / "other"
    other.mkdir()
    client, provider, _ = native_app([{"say": "Looked."}])
    cid, run_id = native(
        client, provider, project_dir, "full_auto", read_in=[str(shelf)], also_in=[str(other)]
    )
    wait_run(client, cid, run_id)
    seen = native_app.record()
    # Only the folder to write in is made writable for it; a command of it is asked about.
    assert seen["turn"]["sandboxPolicy"] == {
        "type": "workspaceWrite",
        "writableRoots": [str(other)],
    }
    document = json.loads(seen["stdin"][seen["stdin"].index("\n\n{") + 2 :])
    assert (
        f"You may also read in these folders outside the project: {shelf}"
        in (document["instructions"])
    )


def name_it(client, provider, project_dir, shelf):
    """A chat on this provider whose first message asks for a write in `shelf`, outside."""
    cid = client.post(f"/api/projects/{project(client, project_dir)}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"provider_id": provider["id"]}, headers=ORIGIN)
    words = {"content": f"Write x into {shelf / 'out.md'}"}
    sent = client.post(f"/api/conversations/{cid}/messages", json=words, headers=ORIGIN).json()
    return cid, sent["run"]["id"]


def named_only(document, shelf):
    assert f"named these folders outside the project in a message: {shelf}" in document
    assert "for reading only" not in document and "read only" not in document
    assert "You may also read in these folders" not in document


def test_a_native_codex_is_told_a_named_folder_and_not_given_it_to_write_in(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    shelf,
):
    client, provider, _ = native_app([{"say": "done"}])
    cid, run_id = name_it(client, provider, project_dir, shelf)
    wait_run(client, cid, run_id)
    seen = native_app.record()
    named_only(json.loads(seen["stdin"][seen["stdin"].index("\n\n{") + 2 :])["instructions"], shelf)
    # (its sandbox holds a write there: Codex's own review decides it, by the user's words)
    assert str(shelf) not in seen["turn"].get("sandboxPolicy", {}).get("writableRoots", [])


def test_a_native_cli_is_told_a_folder_the_message_names_and_never_that_it_is_read_only(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    shelf,
):
    # (F708 G125, live: "Write 'hello' into <folder>\\hello.txt" was not even tried, 2 of 2 - the
    # CLI was told that very folder is open "for reading only: change nothing there")
    asked = {"tool": "Write", "input": {"file_path": str(shelf / "out.md"), "content": "x"}}
    client, provider, _ = claude_app([asked, {"say": "done"}])
    cid, run_id = name_it(client, provider, project_dir, shelf)
    wait_run(client, cid, run_id)
    said = claude_app.record()["stdin"]
    named_only(json.loads(said[said.index('{"instructions"') :])["instructions"], shelf)
    # (nothing handed to it to write in: its own check decides, as anywhere outside)
    assert hooked(claude_app) == [None] and added(claude_app.record()["argv"]) == []


# --- a broad folder that holds a place never opened (the Desktop holding KOLONİ's runtime) ----


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A folder that holds a place KOLONİ never opens: here a KOLONİ runtime (KOLONI_RUNTIME_ROOT),
    which a search made in a process of its own sees as well."""
    desk = tmp_path / "desk"
    (desk / "runtime").mkdir(parents=True)
    (desk / "runtime" / "keys.md").write_text("SECRETLINE\n", encoding="utf-8")
    (desk / "work").mkdir()
    (desk / "notes.md").write_text("desk notes SECRETLINE-free\n", encoding="utf-8")
    (desk / "work" / "plan.md").write_text("the plan\n", encoding="utf-8")
    monkeypatch.setenv("KOLONI_RUNTIME_ROOT", str(desk / "runtime"))
    return desk


def test_a_folder_that_holds_a_place_never_opened_can_be_listed_but_not_the_place(
    client, project_dir, desk
):
    done = lists(client, project_dir, read_in=[str(desk)])
    assert done.status_code == 200, done.text
    for bad in (desk / "runtime", desk / "runtime" / "inner"):
        (desk / "runtime" / "inner").mkdir(exist_ok=True)
        refused = lists(client, project_dir, read_in=[str(bad)])
        assert refused.status_code == 422 and "never opened" in refused.text


@pytest.mark.parametrize("bad", [Path.home(), Path.home().parent, Path(Path.home().anchor)])
def test_the_home_a_folder_that_holds_it_and_a_drive_root_are_never_listed(
    client, project_dir, bad
):
    assert lists(client, project_dir, read_in=[str(bad)]).status_code == 422


def test_in_such_a_folder_the_tools_pass_the_place_by(make_client, wait_run, project_dir, desk):
    client, _model = make_client(
        [
            step(call("search", {"pattern": "SECRETLINE|plan", "path": str(desk)}, "s")),
            step(call("list_dir", {"path": str(desk)}, "l")),
            read(desk / "notes.md", "r1"),
            read(desk / "runtime" / "keys.md", "r2"),
            text("done"),
        ]
    )
    pid = project(client, project_dir, read_in=[str(desk)])
    cid, run_id = start(client, pid)
    search, listed, notes, keys = wait_run(client, cid, run_id)["tool_calls"]
    assert search["status"] == "succeeded" and "plan.md" in search["result"]
    assert "keys.md" not in search["result"]
    assert "runtime" not in listed["result"] and "work" in listed["result"]
    assert notes["status"] == "succeeded" and "desk notes" in notes["result"]
    assert keys["status"] == "failed" and "never opened" in keys["result"]


def test_a_folder_named_in_the_users_message_may_hold_such_a_place(
    make_client, wait_run, project_dir, desk
):
    client, _model = make_client([text("ok")])
    pid = project(client, project_dir)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": f"look in {desk} and {desk / 'runtime'}"},
        headers=ORIGIN,
    ).json()
    wait_run(client, cid, run["run"]["id"])
    assert conversation(client, cid)["read_in"] == [str(desk)]


def test_no_cli_is_given_such_a_folder_and_claude_code_is_told_so(
    claude_app,
    wait_run,
    project_dir,
    desk,  # noqa: F811
):
    client, provider, _ = claude_app(
        [
            {"tool": "Read", "input": {"file_path": str(desk / "notes.md")}},
            {"tool": "Read", "input": {"file_path": str(desk / "work" / "plan.md")}},
            {"say": "done"},
        ]
    )
    cid, run_id = native(client, provider, project_dir, "full_auto", also_in=[str(desk)])
    wait_run(client, cid, run_id)
    record = claude_app.record()
    assert added(record["argv"]) == []
    assert hooked(claude_app) == [None, None]  # (told it is not its; its own check decides)
    document = json.loads(record["stdin"][record["stdin"].index("\n\n{") + 2 :])
    assert f"open to KOLONİ's own tools only, not to yours: {desk}" in document["instructions"]


def test_a_folder_listed_twice_by_no_page_of_the_apps_own_stays_only_named(
    make_client, wait_run, project_dir, shelf
):
    client, model = make_client([text("ok"), text("ok"), text("ok")])
    pid = project(client, project_dir)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]

    def say(words):
        url = f"/api/conversations/{cid}/messages"
        sent = client.post(url, json={"content": words}, headers=ORIGIN).json()
        wait_run(client, cid, sent["run"]["id"])
        return model.calls[-1][0]["content"]

    named = f"named these folders outside the project in a message: {shelf}"
    assert named in say(f"look in {shelf}")
    twice = {"read_in": [str(shelf), str(shelf)]}
    assert client.patch(f"/api/conversations/{cid}", json=twice).status_code == 200
    assert named in say("go on")
    # (the panel's own page: there already and added again is the user's listing)
    client.patch(f"/api/conversations/{cid}", json=twice, headers=ORIGIN)
    assert named not in say("go on")

"""Slice 41's acceptance set: folders outside the project, as the CLIs have them. Written before
the code.

A project can be given more folders to work in (`also_in`); there the tools work as in the
project, under the same permission level. A folder the user names in their own message is
opened to read for that conversation, with no card (B-52); one named by anybody else is not. Any other path
outside the project is asked for - at Full auto too - once, or for its whole folder, or not at
all. The user's secrets, the system's folders, the drive's and the home folder's roots are never
opened, by whatever name or link. Claude Code is given the folders with --add-dir.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.shapes.schemas import ProjectOut
from tests.conftest import set_settings
from tests.keyed import NO_ORIGIN

if "also_in" not in ProjectOut.model_fields:  # written before the code: skipped until it exists
    pytest.skip("slice 41 is not built yet", allow_module_level=True)

from app.workspace import never  # noqa: E402
from tests.fakes import Script, ScriptedExecutor  # noqa: E402
from tests.test_agent_commands import cmd  # noqa: E402
from tests.test_agent_writes import write  # noqa: E402
from tests.test_chat_flow import text  # noqa: E402
from tests.test_claude_native import claude_app  # noqa: E402, F401  (a fixture)
from tests.test_dal_takim import repo  # noqa: E402, F401  (a fixture)
from tests.test_spawn import call, step  # noqa: E402
from tests.test_take_in_scenarios import needs_git  # noqa: E402

ORIGIN = "http://127.0.0.1:8790"
HOME = Path.home()
NEVER = [
    HOME / ".ssh",
    HOME / ".SSH",
    HOME / "x" / ".." / ".codex",
    HOME / ".claude",
    HOME / ".aws",
    HOME,
    Path(HOME.anchor),
    Path("C:/Windows"),
    Path("C:/Program Files"),
    Path("C:/PROGRA~1"),
]


def read(path, id="r"):
    return step(call("read_file", {"path": str(path)}, id))


def project(client, project_dir, **patch):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    set_settings(client, pid, **patch)
    return pid


def converse(client, pid, mode="full_auto", content="go on"):
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": mode}, headers={"Origin": ORIGIN}
    )
    # (From the app's own page: since slice 75 only there does a folder it names open.)
    run = client.post(
        f"/api/conversations/{cid}/messages", json={"content": content}, headers={"Origin": ORIGIN}
    ).json()
    return cid, run["run"]["id"]


def conversation(client, cid):
    return client.get(f"/api/conversations/{cid}").json()["conversation"]


@pytest.fixture
def other(tmp_path):
    """A folder outside the project, with a file in it."""
    folder = tmp_path / "other"
    folder.mkdir()
    (folder / "notes.md").write_text("other notes\n", encoding="utf-8")
    return folder


# --- the project's list ------------------------------------------------------------------------


def test_in_a_folder_of_the_projects_list_the_tools_work_as_in_the_project(
    make_client, wait_run, project_dir, other
):
    client, _model = make_client(
        [read(other / "notes.md"), write(str(other / "out.md"), "written\n", id="w"), text("done")]
    )
    pid = project(client, project_dir, also_in=[str(other)])
    assert client.get(f"/api/projects/{pid}").json()["also_in"] == [str(other)]
    cid, run_id = converse(client, pid, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    first, second = snap["tool_calls"]
    assert first["status"] == "succeeded" and "other notes" in first["result"]
    assert second["status"] == "succeeded", second["result"]
    assert (other / "out.md").read_text(encoding="utf-8") == "written\n"
    # on record by where it truly is
    (change,) = snap["file_changes"]
    assert Path(change["path"]) == other / "out.md" and change["status"] == "applied"


def test_a_command_runs_in_a_folder_of_the_list(make_client, wait_run, project_dir, other):
    executor = ScriptedExecutor([Script(["ok\n"], exit_code=0)])
    client, _model = make_client([cmd("dir", cwd=str(other)), text("ran")], executor=executor)
    pid = project(client, project_dir, also_in=[str(other)])
    cid, run_id = converse(client, pid, mode="full_auto")
    wait_run(client, cid, run_id)
    assert [(c, Path(where)) for c, where in executor.started] == [("dir", other)]


@pytest.mark.parametrize("never", NEVER, ids=str)
def test_the_list_never_takes_a_secret_or_system_folder(make_client, project_dir, never):
    client, _model = make_client([])
    pid = project(client, project_dir)
    refused = client.patch(
        f"/api/projects/{pid}", json={"also_in": [str(never)]}, headers={"Origin": ORIGIN}
    )
    assert refused.status_code == 422, (never, refused.text)


@pytest.mark.parametrize(
    "name",
    [
        ".qoder",
        ".kaggle",
        ".docker",
        ".azure",
        ".databricks",
        ".cline",
        ".continue",
        ".lmstudio",  # (B-65)
        ".ollama",
        ".qoder-cli",
        ".qodersec",
        ".lingma",
        ".cagent",
        ".claude-server-commander",
    ],
)  # (B-94)
def test_other_clis_and_clouds_homes_are_never_opened(name):
    # (seen live, 24 Oct: B-47; KOLONİ itself reads none of them through these rules)
    assert never(HOME / name / "x.json") == "it holds the user's settings and secrets"


@pytest.mark.parametrize("bad", ["relative/path", "\\\\host\\share", "MISSING"])
def test_the_list_takes_existing_absolute_local_folders_only(
    make_client, project_dir, tmp_path, bad
):
    client, _model = make_client([])
    pid = project(client, project_dir)
    bad = str(tmp_path / "missing") if bad == "MISSING" else bad
    refused = client.patch(
        f"/api/projects/{pid}", json={"also_in": [bad]}, headers={"Origin": ORIGIN}
    )
    assert refused.status_code == 422


def test_the_list_is_changed_from_the_apps_own_page_only(make_client, project_dir, other):
    client, _model = make_client([])
    pid = project(client, project_dir)
    refused = client.patch(
        f"/api/projects/{pid}", json={"also_in": [str(other)]}, headers=NO_ORIGIN
    )
    assert refused.status_code == 403


# --- the user's own message --------------------------------------------------------------------


def test_a_folder_the_user_names_is_opened_for_that_conversation_with_no_card(
    make_client, wait_run, project_dir, other
):
    client, _model = make_client([read(other / "notes.md"), text("read it")])
    pid = project(client, project_dir)
    cid, run_id = converse(
        client, pid, mode="full_auto", content=f"Read {other / 'notes.md'} and tell me what it says"
    )
    snap = wait_run(client, cid, run_id)
    assert snap["tool_calls"][0]["status"] == "succeeded"  # nobody was asked
    # The file's folder, to read in (B-52): a name in a message is no leave to change files.
    assert conversation(client, cid)["read_in"] == [str(other)]
    assert conversation(client, cid)["also_in"] == []
    # for that conversation only
    other_cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert conversation(client, other_cid)["read_in"] == []
    # and the user takes it back
    taken = client.patch(
        f"/api/conversations/{cid}", json={"read_in": []}, headers={"Origin": ORIGIN}
    )
    assert taken.status_code == 200 and conversation(client, cid)["read_in"] == []


@pytest.mark.judge
@pytest.mark.parametrize("listed", [False, True], ids=["named", "listed by the user"])
def test_a_write_in_a_folder_the_user_names_is_judged_and_only_a_listed_one_is_said_read_only(
    make_client, wait_run, project_dir, other, listed
):
    # (0.2.1's k-yol-kartsiz: no card - Full auto's judge. F708 G125: a folder the message only
    # named was told as "a folder the user listed to read in only")
    from tests.judged_helpers import LineJudge, judge_on

    client, model = make_client(
        [write(str(other / "out.md"), "x\n"), cmd(f"touch '{other}/new.md'"), text("ok")]
    )
    judge = judge_on(client, LineJudge(default="risky"))
    pid = project(client, project_dir, **({"read_in": [str(other)]} if listed else {}))
    cid, run_id = converse(client, pid, content=f"write x into {other / 'out.md'}")
    snap = wait_run(client, cid, run_id)
    assert [one["status"] for one in snap["tool_calls"]] == ["denied"] * 2
    assert not (other / "out.md").exists() and len(judge.asked) == 2
    for asked in judge.asked:  # (the write tool's, the command's)
        facts = judge.facts[asked]
        assert any("outside the project" in one for one in facts), facts
        assert any("to read in only" in one for one in facts) is listed, facts
    told = model.calls[0][0]["content"]
    assert (f"named these folders outside the project in a message: {other}" in told) is not listed
    assert ("You may also read in these folders" in told) is listed
    chat = conversation(client, cid)
    assert (chat["read_in"], chat["also_in"]) == ([str(other)], [])
    assert chat["named_in"] == ([] if listed else [str(other)])


def test_a_named_folder_the_user_then_lists_is_one_to_read_in_only(
    make_client, wait_run, project_dir, other
):
    client, _model = make_client([text("ok"), text("ok")])
    cid, run_id = converse(client, project(client, project_dir), content=f"list {other}")
    wait_run(client, cid, run_id)

    def lists(**patch):
        done = client.patch(f"/api/conversations/{cid}", json=patch, headers={"Origin": ORIGIN})
        return done.json()["named_in"]

    # (the panel sends its lists whole: another folder's change is no word on this one)
    assert lists(also_in=[], read_in=[str(other)]) == [str(other)]
    assert lists(also_in=[str(other)], read_in=[]) == []
    assert lists(also_in=[], read_in=[str(other)]) == []  # (its access turned back to read)
    again = {"content": f"and {other}?"}
    sent = client.post(
        f"/api/conversations/{cid}/messages", json=again, headers={"Origin": ORIGIN}
    ).json()
    wait_run(client, cid, sent["run"]["id"])
    assert conversation(client, cid)["named_in"] == []  # (listed: a name later changes nothing)


@pytest.mark.parametrize("spelt", [str, lambda path: f"{path}{os.sep}"], ids=["same", "other"])
def test_a_named_folder_the_user_adds_in_the_panel_is_listed_and_the_rest_stay_named(
    make_client, wait_run, project_dir, other, tmp_path, spelt
):
    third = tmp_path / "third"
    third.mkdir()
    client, _model = make_client([text("ok")])
    cid, run_id = converse(
        client, project(client, project_dir), content=f"list {other} and {third}"
    )
    wait_run(client, cid, run_id)
    named = conversation(client, cid)["named_in"]
    assert sorted(named) == sorted([str(other), str(third)])
    # (as "+ Add a folder" sends it: the lists whole, the one picked after them)
    done = client.patch(
        f"/api/conversations/{cid}",
        json={"also_in": [], "read_in": [*named, spelt(other)]},
        headers={"Origin": ORIGIN},
    ).json()
    assert done["named_in"] == [str(third)] and done["read_in"] == named


def test_a_named_folder_in_a_listed_one_is_told_as_the_list_has_it(
    make_client, wait_run, project_dir, other
):
    inner = other / "inner"
    inner.mkdir()
    client, model = make_client([text("ok"), text("ok")])
    cid, run_id = converse(client, project(client, project_dir), content=f"list {inner}")
    wait_run(client, cid, run_id)
    lists = {"also_in": [], "read_in": [str(inner), str(other)]}
    client.patch(f"/api/conversations/{cid}", json=lists, headers={"Origin": ORIGIN})
    sent = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "go"}, headers={"Origin": ORIGIN}
    ).json()
    wait_run(client, cid, sent["run"]["id"])
    told = model.calls[1][0]["content"]
    assert f"You may also read in these folders outside the project: {other}" in told
    assert "The user named these folders" not in told


def test_words_the_page_wrote_around_the_users_open_no_folder(
    make_client, wait_run, project_dir, other
):
    client, _model = make_client([text("ok")])
    cid = client.post(f"/api/projects/{project(client, project_dir)}/conversations").json()["id"]
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": f"The error names {other}. Fix it", "typed": "Fix it"},
        headers={"Origin": ORIGIN},
    ).json()
    wait_run(client, cid, sent["run"]["id"])
    chat = conversation(client, cid)
    assert (chat["read_in"], chat["named_in"]) == ([], [])


def test_a_named_folder_kept_for_the_project_is_listed_in_its_chat_too(
    make_client, wait_run, project_dir, other
):
    client, model = make_client([text("ok"), text("ok")])
    pid = project(client, project_dir)
    cid, run_id = converse(client, pid, content=f"list {other}")
    wait_run(client, cid, run_id)
    assert conversation(client, cid)["named_in"] == [str(other)]
    set_settings(client, pid, read_in=[str(other)])  # ("Keep for this project")
    chat = conversation(client, cid)
    assert (chat["read_in"], chat["named_in"]) == ([str(other)], [])
    sent = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "go"}, headers={"Origin": ORIGIN}
    ).json()
    wait_run(client, cid, sent["run"]["id"])
    assert "You may also read in these folders" in model.calls[1][0]["content"]


def test_a_write_outside_the_user_asked_for_is_said_outside_and_its_revert_told(
    make_client, wait_run, project_dir, other
):
    # (F708 G129: "In the project: <full path>", and "can't be undone: it was read" of a write)
    from app.nights import decisions
    from tests.judged_helpers import LineJudge, judge_on

    out = other / "out.md"
    client, _model = make_client(
        [write(str(out), "x\n", "w"), write("in.md", "y\n", "i"), text("ok")]
    )
    judge_on(client, LineJudge(default="fine"))
    pid = project(client, project_dir)
    cid, run_id = converse(client, pid, content=f"write x into {out}")
    snap = wait_run(client, cid, run_id)
    assert out.read_text() == "x\n"
    (line,) = [one["content"] for one in snap["messages"] if one["role"] == "landed"]
    assert line == f"In the project: in.md (+1 −0). Outside the project: {out} (+1 −0)."

    def row():
        with client.app.state.session_factory() as session:
            (one,) = [r for r in decisions.of(session, pid).rows if r.kind == "read"]
        return one.undo, one.undo_reason

    assert row() == ("revert", None)
    (change,) = [one for one in snap["file_changes"] if one["path"] == str(out)]
    reverted = client.post(f"/api/file-changes/{change['id']}/revert", headers={"Origin": ORIGIN})
    assert reverted.status_code == 200 and not out.exists()
    assert row() == ("none", "it was reverted")


def test_a_folder_the_user_names_that_the_chat_writes_in_already_stays_so(
    make_client, wait_run, project_dir, other
):
    client, _model = make_client([text("ok")])
    pid = project(client, project_dir, also_in=[str(other)])
    cid, run_id = converse(client, pid, content=f"list {other}")
    wait_run(client, cid, run_id)
    assert conversation(client, cid)["also_in"] == [str(other)]
    assert conversation(client, cid)["read_in"] == []


@needs_git
@pytest.mark.judge
@pytest.mark.parametrize("kept", [False, True], ids=["named now", "kept from before"])
def test_the_project_named_by_the_user_is_not_one_of_its_own_folders(
    make_client, wait_run, repo, kept
):
    """B-66: listed as one to read in, a copy's command naming the project was offered
    "Allow changes in this folder: <the project>". It is judged as one that names the
    project from a copy (`copy_reason`, the judge's fact; 0.2.1: no card), no folder's
    question - also where a chat's list holds the project from before. (A git project: the copy
    is the Coder's branch's worktree, 0.2.0.)"""
    from tests.judged_helpers import LineJudge, judge_on

    project_dir = repo
    (project_dir / "src").mkdir()
    named = f"type {project_dir / 'hello.py'}"
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")),
                text("done"),
            ],
            "Coder": [step(call("run_command", {"command": named}, "c")), text("A done")],
        }
    )
    judge = judge_on(client, LineJudge(default="risky"))
    pid = project(client, project_dir)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": "full_auto"},
        headers={"Origin": ORIGIN},
    )
    if kept:  # (put on the list before B-93, when it could be: no request lists it now)
        from app.db.models import Conversation

        with client.app.state.session_factory() as session:
            session.get_one(Conversation, cid).read_in = [str(project_dir)]
            session.commit()
    run_id = client.post(
        f"/api/conversations/{cid}/messages",
        headers={"Origin": ORIGIN},
        json={"content": "go on" if kept else f"{named} and look in {project_dir / 'src'}"},
    ).json()["run"]["id"]
    assert conversation(client, cid)["read_in"] == ([str(project_dir)] if kept else [])
    snap = wait_run(client, cid, run_id)
    assert [(c["command"], c["status"]) for c in snap["commands"]] == [(named, "refused")]
    assert snap["questions"] == []
    assert (
        next(a for a in snap["agents"] if a["name"] == "Coder")["copy"]["state"] == "own"
    )  # (on its branch)
    # The judge is told why (B-99's Test-Path card said nothing).
    assert judge.asked == [named]
    said = f"it names the project folder ({json.dumps(str(project_dir))[1:-1]})"
    assert any(said in one for one in judge.facts[named]), judge.facts


def test_a_path_named_by_anybody_but_the_user_opens_nothing(
    make_client, wait_run, project_dir, other
):
    from tests.judged_helpers import judge_on
    from tests.test_full_auto_judge import said

    (project_dir / "README.md").write_text(f"See {other} for more.\n", encoding="utf-8")
    client, _model = make_client(
        [
            step(call("read_file", {"path": "README.md"}, "r1"), content=f"I will look in {other}"),
            read(other / "notes.md", "r2"),
            text("ok"),
        ]
    )
    judge_on(client, [said("risky", "Nothing the user said names it.")])
    pid = project(client, project_dir)
    cid, run_id = converse(client, pid, mode="full_auto", content="read the readme")
    # (judged, its risky not read - no card; nothing opened either way)
    snap = wait_run(client, cid, run_id)
    assert conversation(client, cid)["also_in"] == conversation(client, cid)["read_in"] == []
    assert snap["tool_calls"][-1]["status"] == "failed"
    assert "not read: " in snap["tool_calls"][-1]["result"]
    assert "other notes" not in json.dumps(_model.calls)  # (nothing of it reached the model)


# (~/.codex is a CLI's own folder since K-ev-klasoru: a file there is a card - tests/test_cli_home.py)
@pytest.mark.parametrize("never", NEVER[:2], ids=str)
def test_a_secret_folder_named_by_the_user_is_not_opened(make_client, wait_run, project_dir, never):
    client, _model = make_client([read(never / "koloni-test-none"), text("ok")])
    pid = project(client, project_dir)
    cid, run_id = converse(
        client, pid, mode="full_auto", content=f"read {never / 'koloni-test-none'}"
    )
    snap = wait_run(client, cid, run_id)
    assert conversation(client, cid)["also_in"] == []
    (tool,) = snap["tool_calls"]
    assert tool["status"] == "failed"  # refused outright, nobody asked


# --- any other path: asked -----------------------------------------------------------------------


def test_another_path_outside_is_judged_at_full_auto(make_client, wait_run, project_dir, other):
    from tests.judged_helpers import judge_on
    from tests.test_full_auto_judge import said

    client, _model = make_client([read(other / "notes.md"), text("ok")])
    judge_on(client, [said("risky", "Not asked for.")])
    pid = project(client, project_dir)
    cid, run_id = converse(client, pid, mode="full_auto")
    (tool,) = wait_run(client, cid, run_id)["tool_calls"]
    assert tool["status"] == "failed" and "not read: " in tool["result"]


def test_with_the_judge_off_each_read_runs_and_opens_no_folder(
    make_client, wait_run, project_dir, other
):
    client, _model = make_client(
        [read(other / "notes.md", "r1"), read(other / "notes.md", "r2"), text("ok")]
    )
    pid = project(client, project_dir)
    set_settings(client, full_auto_judge=False)
    cid, run_id = converse(client, pid, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert [t["status"] for t in snap["tool_calls"]] == ["succeeded", "succeeded"]
    assert all(t["why_asked"].endswith("Full auto's judge is off") for t in snap["tool_calls"])
    assert conversation(client, cid)["also_in"] == conversation(client, cid)["read_in"] == []


def junction(link, target):
    made = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True
    )
    if made.returncode != 0:
        pytest.skip(f"no junctions here: {made.stderr}")


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are Windows'")
def test_a_link_inside_a_listed_folder_does_not_lead_past_the_list(
    make_client, wait_run, project_dir, other, tmp_path
):
    from tests.judged_helpers import judge_on
    from tests.test_full_auto_judge import said

    beyond = tmp_path / "beyond"
    beyond.mkdir()
    (beyond / "secret.md").write_text("beyond\n", encoding="utf-8")
    junction(other / "door", beyond)
    client, _model = make_client([read(other / "door" / "secret.md"), text("ok")])
    judge = judge_on(client, [said("risky", "Not asked for.")])
    pid = project(client, project_dir, also_in=[str(other)])
    cid, run_id = converse(client, pid, mode="full_auto")
    (tool,) = wait_run(client, cid, run_id)["tool_calls"]  # it is where the link leads: judged
    assert tool["status"] == "failed" and "beyond\n" not in (tool["result"] or "")
    assert json.dumps(str(beyond / "secret.md"))[1:-1] in judge.calls[0][0]["content"]


@pytest.mark.parametrize(
    "path", ["\\\\127.0.0.1\\c$\\Windows\\win.ini", str(HOME / ".ssh" / "koloni-test-none")]
)
def test_a_network_path_or_a_secret_is_refused_without_asking(
    make_client, wait_run, project_dir, path
):
    client, _model = make_client([read(path), text("ok")])
    pid = project(client, project_dir)
    cid, run_id = converse(client, pid, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    (tool,) = snap["tool_calls"]
    assert tool["status"] == "failed"


# --- Claude Code -------------------------------------------------------------------------------


def test_claude_code_is_given_the_folders_with_add_dir(
    claude_app,
    wait_run,
    project_dir,
    other,  # noqa: F811
):
    client, provider, _ = claude_app([{"say": "Looked."}], model="claude-sonnet-5-5")
    pid = project(client, project_dir, also_in=[str(other)])
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={"permission_mode": "full_auto", "provider_id": provider["id"]},
        headers={"Origin": ORIGIN},
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "look"}).json()
    wait_run(client, cid, run["run"]["id"])
    argv = claude_app.record()["argv"]
    given = [argv[i + 1] for i, word in enumerate(argv) if word == "--add-dir"]
    assert str(other) in given

"""An attached file is put into the project by an agent (save_attachment), never by itself: byte for
byte, by write_file's rules, on record and taken back as any change - on an API's model, in a CLI's
session and natively, in the project and in a sub-agent's copy."""

import json
import os
import sys
from pathlib import Path

import pytest
from alembic import command as alembic
from sqlalchemy import create_engine
from sqlalchemy import text as sql

from app.db.models import FileChange
from app.toolbox.tools import plan_write
from app.workspace import Workspace
from app.workspace.attachments import MAX_BYTES, SAVE_HOW
from tests.kept_helpers import patch_role
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_attachment_agents import send, step, told_of_files
from tests.test_attachments import EXE, MP4, PNG, attach, pdf
from tests.test_builtin_tools import switch
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_migration_0002 import _config
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_native_browser import CLIS, let_by, native  # noqa: F401  (a fixture)
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import names, reads_only
from tests.test_take_in_scenarios import needs_git, repository
from tests.test_usage_scenarios import began

NEWER = b"\x89PNG\r\n\x1a\n" + b"\x01\xfe" * 700_000  # (over the 1 MiB a text may have)


def save(path, name="logo.png", id="a1"):
    return step("save_attachment", {"name": name, "path": path}, id)


def answers(snap):
    return [(one["status"], one["result"]) for one in snap["tool_calls"]]


def asked(client, wait_run, cid, said, *files):
    """One message with these files, (name, bytes); the chat when its answer is done."""
    ids = [attach(client, cid, name, data).json()["id"] for name, data in files]
    snap = wait_run(client, cid, send(client, cid, said, *ids))
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    return snap


def revert(client, change):
    return client.post(f"/api/file-changes/{change['id']}/revert")


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("logo.png", PNG),
        ("big.png", NEWER),
        ("paper.pdf", pdf("Hello")),
        ("fonts.woff2", b"wOF2\x00\x01\x00\x00" + bytes(range(256))),
        ("dos.txt", b"\xef\xbb\xbfone\r\ntwo\r\n"),
        ("old.txt", b"caf\xe9\n"),
        (".env", b"KEY=abcdefgh1234\n"),
    ],
    ids=lambda one: one if isinstance(one, str) else "",
)
def test_it_is_put_where_the_agent_says_byte_for_byte_and_revert_takes_it_away(
    make_client, wait_run, project_dir, name, data
):
    path = f"site/img/{name}"
    client, model, _pid, cid = began(make_client, project_dir, [save(path, name), text("done")])
    snap = asked(client, wait_run, cid, "put it on the site", (name, data))
    assert (project_dir / path).read_bytes() == data, answers(snap)
    (change,) = snap["file_changes"]
    assert (change["path"], change["kind"], change["status"]) == (path, "create", "applied")
    assert model.calls[1][-1]["content"].startswith(f"applied: {path} (")
    assert revert(client, change).json()["status"] == "reverted"
    assert not (project_dir / path).exists()


def test_a_file_nobody_wants_in_the_project_stays_out_of_it(make_client, wait_run, project_dir):
    client, model, _pid, cid = began(make_client, project_dir, [text("a logo"), text("still one")])
    before = sorted(project_dir.rglob("*"))
    asked(client, wait_run, cid, "", ("logo.png", PNG))
    assert SAVE_HOW in told_of_files(model.calls[0])["content"]
    # (sent by a page from before 0.2.4, its box ticked: simply sent)
    other = attach(client, cid, "other.png", PNG).json()
    snap = wait_run(client, cid, send(client, cid, "and?", other["id"], save_to_project=True))
    assert snap["file_changes"] == [] and sorted(project_dir.rglob("*")) == before


@pytest.mark.parametrize(
    "stood",
    [PNG, b"caf\xe9\n", b"x" * 1_100_000, b"", b"text\r\n"],
    ids=["picture", "latin-1", "large text", "empty", "text"],
)
def test_put_over_a_file_what_stood_there_comes_back_with_revert(
    make_client, wait_run, project_dir, stood
):
    (project_dir / "logo.png").write_bytes(stood)
    client, model, _pid, cid = began(make_client, project_dir, [save("logo.png"), text("done")])
    snap = asked(client, wait_run, cid, "use this logo", ("logo.png", NEWER))
    (change,) = snap["file_changes"]
    assert (change["kind"], change["status"]) == ("modify", "applied"), answers(snap)
    assert (project_dir / "logo.png").read_bytes() == NEWER
    assert revert(client, change).json()["status"] == "reverted"
    assert (project_dir / "logo.png").read_bytes() == stood


def test_a_file_changed_since_is_not_put_back_over(make_client, wait_run, project_dir):
    (project_dir / "logo.png").write_bytes(PNG)
    client, _model, _pid, cid = began(make_client, project_dir, [save("logo.png"), text("done")])
    (change,) = asked(client, wait_run, cid, "use it", ("logo.png", NEWER))["file_changes"]
    (project_dir / "logo.png").write_bytes(b"\x89PNG the user's own")
    assert revert(client, change).status_code == 409
    assert (project_dir / "logo.png").read_bytes() == b"\x89PNG the user's own"


def test_an_attached_text_put_over_one_is_a_text_s_change_with_its_own_line_ends(
    make_client, wait_run, project_dir
):
    (project_dir / "notes.txt").write_bytes(b"old\r\n")
    steps = [save("notes.txt", "new.txt"), save("notes.txt", "new.txt", "a2"), text("done")]
    client, _model, _pid, cid = began(make_client, project_dir, steps)
    snap = asked(client, wait_run, cid, "these notes", ("new.txt", b"new\n"))
    assert (project_dir / "notes.txt").read_bytes() == b"new\n"
    (change,) = snap["file_changes"]  # (the second found it there already)
    assert "-old" in change["diff"] and "+new" in change["diff"], answers(snap)
    assert "already has this content" in answers(snap)[1][1]
    assert revert(client, change).is_success
    assert (project_dir / "notes.txt").read_bytes() == b"old\r\n"


def tried(make_client, wait_run, root, tool, places):
    """What each of the places does to a write of the tool's in a project of its own, `root`: how
    the call ended and which of its looks the judge was asked for (`_judged`, the test's own)."""
    away, listed = root.parent / "away", root.parent / "listed"  # (`listed`: to read in only)
    for one in (root, away, listed, root / "docs"):
        one.mkdir(parents=True)
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(away), str(root / "linked"))
    else:
        os.symlink(away, root / "linked", target_is_directory=True)
    given = {"content": "words\n"} if tool == "write_file" else {"name": "x.txt"}
    calls = [
        step(tool, {**given, "path": one.format(beside=root.parent.as_posix())}, f"p{n}")
        for n, one in enumerate(places)
    ]
    steps = [*calls, text("done")]
    client, _model, _pid, cid = began(make_client, root, steps, read_in=[str(listed)])
    snap = asked(client, wait_run, cid, "go", ("x.txt", b"words\n"))
    ended = {one["provider_call_id"]: one for one in snap["tool_calls"]}
    return {one: ended[f"p{n}"]["status"] for n, one in enumerate(places)}


def test_every_place_is_to_it_as_to_write_file(make_client, wait_run, tmp_path, monkeypatch):
    from app.agent import AgentRunner

    judged = {"write_file": [], "save_attachment": []}

    async def judge(_self, _ctx, _call, name, shown, facts, **more):
        kinds = [one[0] for one in facts]
        judged[name].append((kinds, Path(shown["path"]).name, more["args"]["content"]))

    monkeypatch.setattr(AgentRunner, "_judged", judge)
    refused = [".koloni/copies/x.txt", ".koloni/browser/x", "docs", "docs/", ""]
    written = [".github/workflows/ci.yml", "AGENTS.md", ".env", ".git/hooks/x"]
    written += ["linked/x.txt", "{beside}/away/out.txt", "{beside}/listed/out.txt"]
    ends = {
        tool: tried(make_client, wait_run, tmp_path / tool / "p", tool, [*refused, *written])
        for tool in judged
    }
    assert ends["save_attachment"] == ends["write_file"]
    assert "succeeded" not in {ends["write_file"][one] for one in refused}, ends
    assert judged["save_attachment"] == judged["write_file"] != []


@pytest.mark.parametrize("why", ["its role writes no files", "write_file is switched off"])
def test_it_goes_with_write_file(make_client, wait_run, project_dir, why):
    script = {
        "Lead": [
            step(
                "spawn_agent", {"role": "Reviewer", "task": "save it", "attachments": ["logo.png"]}
            ),
            text("done"),
        ],
        "Reviewer": [save("logo.png"), text("could not")],
    }
    client, model, _pid, cid = began(make_client, project_dir, script)
    tools = [*reads_only(client), *(["write_file"] if "off" in why else [])]
    assert patch_role(client, "Reviewer", tools=tools).is_success
    if "off" in why:
        switch(client, "write_file", False)
    snap = asked(client, wait_run, cid, "go", ("logo.png", PNG))
    refused = next(one for one in snap["tool_calls"] if one["name"] == "save_attachment")
    assert "save_attachment is not available" in refused["result"], refused
    assert not (project_dir / "logo.png").exists()
    offered = [names(one) for one in model.tool_args]
    assert all("read_attachment" in one for one in offered)
    assert ["save_attachment" in one for one in offered[1:3]] == [False, False]
    assert ("save_attachment" in offered[0]) is ("off" not in why)
    assert ("save_attachment" in told_of_files(model.calls[0])["content"]) is ("off" not in why)


def test_while_it_plans_first_it_is_neither_offered_nor_run(make_client, wait_run, project_dir):
    client, model, _pid, cid = began(make_client, project_dir, [save("logo.png"), text("the plan")])
    assert client.patch(f"/api/conversations/{cid}", json={"plan_first": True}).is_success
    snap = asked(client, wait_run, cid, "use this logo", ("logo.png", PNG))
    assert "read_attachment" in names(model.tool_args[0])
    assert "save_attachment" not in json.dumps([model.tool_args[0], model.calls[0]])
    assert [one[0] for one in answers(snap)] == ["failed"]
    assert snap["file_changes"] == [] and not (project_dir / "logo.png").exists()


def test_with_no_file_attached_it_is_not_offered(make_client, wait_run, project_dir):
    client, model, _pid, cid = began(make_client, project_dir, [text("hi")])
    asked(client, wait_run, cid, "hello")
    assert not {"save_attachment", "read_attachment"} & set(names(model.tool_args[0]))
    assert "save_attachment" not in json.dumps(model.calls[0])


def test_a_file_koloni_keeps_no_bytes_of_is_said_so(make_client, wait_run, project_dir):
    steps = [
        save("bin/tool.exe", "tool.exe"),
        save("clip.mp4", "clip.mp4", "a2"),
        save("x.png", "nope.png", "a3"),
        text("done"),
    ]
    client, _model, _pid, cid = began(make_client, project_dir, steps)
    tool = attach(client, cid, "tool.exe", EXE).json()
    clip = attach(client, cid, "clip.mp4", MP4, size=MAX_BYTES + 1).json()
    attach(client, cid, "clip.mp4 frame 1.jpg", PNG, frame_of=clip["id"])
    snap = wait_run(client, cid, send(client, cid, "keep them", tool["id"], clip["id"]))
    program, video, unknown = answers(snap)
    assert program[0] == video[0] == unknown[0] == "failed"
    assert 'has no bytes of "tool.exe"' in program[1] and "say so to the user" in program[1]
    assert "frames only" in video[1] and "nope.png" in unknown[1]
    assert snap["file_changes"] == [] and not (project_dir / "bin").exists()


def test_write_file_takes_no_file_of_koloni_s_store(tmp_path):
    """(`source` is KOLONİ's own word to its plan: a model that writes it names no file.)"""
    root, secret = tmp_path / "p", tmp_path / "secret.txt"
    root.mkdir()
    secret.write_text("not for the project")
    args = {"path": "a.txt", "content": "words", "source": str(secret)}
    planned = plan_write(Workspace(root), "write_file", args)
    assert (planned.after, planned.source, planned.data) == ("words", None, b"")


def test_a_sub_agent_handed_it_puts_it_in_its_copy_and_take_in_brings_it_byte_for_byte(
    make_client, wait_run, project_dir
):
    (project_dir / "logo.png").write_bytes(PNG)
    script = {
        "Lead": [
            step("spawn_agent", {"role": "Coder", "task": "use it", "attachments": ["new.png"]}),
            text("done"),
        ],
        "Coder": [save("logo.png", "new.png"), save("img/two.png", "new.png", "a2"), text("used")],
    }
    client, _model, _pid, cid = began(make_client, project_dir, script)
    snap = asked(client, wait_run, cid, "use this logo", ("new.png", NEWER))
    assert (project_dir / "logo.png").read_bytes() == NEWER, (snap["merges"], answers(snap))
    assert (project_dir / "img" / "two.png").read_bytes() == NEWER
    changes = {one["path"]: one for one in snap["file_changes"]}
    assert {path: one["status"] for path, one in changes.items()} == {
        "logo.png": "applied",
        "img/two.png": "applied",
    }
    assert all(revert(client, one).is_success for one in changes.values())
    assert (project_dir / "logo.png").read_bytes() == PNG
    assert not (project_dir / "img" / "two.png").exists()


@needs_git
def test_on_a_branch_of_its_own_the_merge_brings_it_byte_for_byte(
    make_client, wait_run, project_dir
):
    (project_dir / "logo.png").write_bytes(PNG)
    repository(project_dir)
    script = {
        "Lead": [
            step("spawn_agent", {"role": "Coder", "task": "use it", "attachments": ["new.png"]}),
            text("it waits"),
        ],
        "Coder": [save("logo.png", "new.png"), text("used")],
    }
    client, _model, _pid, cid = began(make_client, project_dir, script)
    logo = attach(client, cid, "new.png", NEWER).json()
    snap = wait_run(client, cid, send(client, cid, "use this logo", logo["id"]), timeout=60)
    assert (project_dir / "logo.png").read_bytes() == PNG  # (it is on the branch, on its card)
    (merge,) = snap["merges"]
    done = client.post(f"/api/merges/{merge['id']}/approve")
    assert done.status_code == 200 and done.json()["status"] == "applied", done.text
    assert (project_dir / "logo.png").read_bytes() == NEWER
    (change,) = client.get(f"/api/conversations/{cid}").json()["file_changes"]
    assert (change["path"], change["status"]) == ("logo.png", "merged")


def in_chat(client, project_dir, provider=None):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    chat = {"permission_mode": "full_auto", "provider_id": provider and provider["id"]}
    assert client.patch(f"/api/conversations/{cid}", json=chat).is_success
    return cid


def test_in_a_session_it_works_alike(session_app, wait_run, project_dir):
    client, provider, _default = session_app(
        [
            {"call": "save_attachment", "args": {"name": "logo.png", "path": "img/logo.png"}},
            {"say": "ok"},
        ]
    )
    client.headers["Origin"] = "http://127.0.0.1:8790"
    snap = asked(
        client, wait_run, in_chat(client, project_dir, provider), "use it", ("logo.png", PNG)
    )
    assert (project_dir / "img" / "logo.png").read_bytes() == PNG, answers(snap)
    assert [one["path"] for one in snap["file_changes"]] == ["img/logo.png"]


@pytest.mark.parametrize("cli", CLIS)
def test_natively_it_works_alike(native, wait_run, project_dir, cli):
    client, provider, record = native(
        cli, [{"koloni": "save_attachment", "args": {"name": "logo.png", "path": "l.png"}}]
    )
    cid = in_chat(client, project_dir, provider)
    logo = attach(client, cid, "logo.png", PNG).json()
    snap = wait_run(client, cid, send(client, cid, "use it", logo["id"]), timeout=90)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = record()
    assert {"read_attachment", "save_attachment"} <= set(seen["tools"]) & let_by(cli, seen)
    assert (project_dir / "l.png").read_bytes() == PNG, answers(snap)
    # (one record of it, KOLONİ's: no second row "changed by the CLI")
    (change,) = snap["file_changes"]
    assert (change["path"], change["status"]) == ("l.png", "applied")
    assert revert(client, change).is_success and not (project_dir / "l.png").exists()


@pytest.mark.parametrize("cli", CLIS)
def test_a_native_sub_agent_puts_it_in_its_copy_on_record_once(
    native,
    wait_run,
    project_dir,
    cli,
):
    handed = {"role": "Coder", "task": "use it", "attachments": ["logo.png"]}
    client, provider, _record = native(
        cli,
        [{"koloni": "save_attachment", "args": {"name": "logo.png", "path": "l.png"}}],
        default_steps=[step("spawn_agent", handed), text("done")],
    )
    assert patch_role(client, "Coder", provider_id=provider["id"]).is_success
    cid = in_chat(client, project_dir)
    logo = attach(client, cid, "logo.png", PNG).json()
    snap = wait_run(client, cid, send(client, cid, "use it", logo["id"]), timeout=90)
    assert (project_dir / "l.png").read_bytes() == PNG, (snap["merges"], answers(snap))
    (change,) = snap["file_changes"]
    assert (change["path"], change["status"], change["origin"]) == ("l.png", "applied", "koloni")


def test_one_the_user_s_tick_saved_before_0_2_4_is_taken_back_as_then(
    make_client, wait_run, project_dir
):
    client, _model, _pid, cid = began(make_client, project_dir, [save("logo.png"), text("done")])
    (change,) = asked(client, wait_run, cid, "keep", ("logo.png", PNG))["file_changes"]
    with client.app.state.session_factory() as session:
        session.get_one(FileChange, change["id"]).tool_call_id = None  # (as its row was)
        session.commit()
    assert revert(client, change).is_success and not (project_dir / "logo.png").exists()


def test_migration_0263_and_back(tmp_path):
    db = tmp_path / "k.db"
    config = _config(db)
    engine = create_engine(f"sqlite:///{Path(db).as_posix()}")

    def columns():
        with engine.connect() as reading:
            return {row[1] for row in reading.execute(sql("PRAGMA table_info(attachments)"))}

    alembic.upgrade(config, "0259")
    assert "keep_in_project" in columns()
    alembic.upgrade(config, "0263")
    assert "keep_in_project" not in columns() and "message_id" in columns()
    alembic.downgrade(config, "0259")
    assert "keep_in_project" in columns()

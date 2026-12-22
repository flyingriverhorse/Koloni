"""Slice 86b, backend half: a chat's extra folders are its own, a new chat starts with its
folder's defaults, and a chat with no folder reads a file the user names on Full auto's judge's
word, told the chat has no folder (0.2.1's k-yol-kartsiz: no card; the agent's ask_folder went
with its card). Written before the code.

Design: `tasarim/specs/2026-10-23-dilim-86-klasorler-design.md`, §1, §3, §6 step 2 and §6b
("Klasörsüz sohbette dosya").
"""

import json
import os
import sqlite3
from pathlib import Path

from alembic import command

from tests.test_chat_flow import text
from tests.test_folders import ORIGIN, shelf, start  # noqa: F401  (a fixture)
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_migration_0002 import _config
from tests.test_outside_folders_scenarios import conversation, project, read
from tests.test_plain_chat_scenarios import plain, say
from tests.test_spawn import call, step


def judge_off(client):
    """Full auto's judge off: a read outside the project is a card (the judge's else: through, or
    not read)."""
    off = client.patch("/api/settings", json={"full_auto_judge": False}, headers=ORIGIN)
    assert off.status_code == 200, off.text


AT = "2026-10-24 10:00:00"


def approve(client, call_id, scope="once"):
    done = client.post(f"/api/tool-calls/{call_id}/approve", json={"scope": scope}, headers=ORIGIN)
    assert done.status_code == 200, done.text


# --- a chat's own folders --------------------------------------------------------------------


def test_a_new_chat_starts_with_its_folders_defaults_and_keeps_its_own_after(
    make_client,
    wait_run,
    project_dir,
    shelf,
    tmp_path,  # noqa: F811
):
    other = tmp_path / "other"
    other.mkdir()
    client, _model = make_client([read(shelf / "notes.md"), text("ok")])
    pid = project(client, project_dir, read_in=[str(shelf)], also_in=[str(other)])
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert conversation(client, cid)["read_in"] == [str(shelf)]
    assert conversation(client, cid)["also_in"] == [str(other)]
    # The folder's defaults changed later are a later chat's: this one keeps its own.
    client.patch(f"/api/projects/{pid}", json={"read_in": []}, headers=ORIGIN)
    assert conversation(client, cid)["read_in"] == [str(shelf)]
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
    (tool,) = wait_run(client, cid, run["run"]["id"])["tool_calls"]
    assert tool["status"] == "succeeded" and "shelf notes" in tool["result"]


def test_a_default_taken_off_one_chat_is_closed_to_its_agents_only(
    make_client,
    wait_run,
    project_dir,
    shelf,  # noqa: F811
):
    client, _model = make_client([read(shelf / "notes.md"), text("ok")])
    judge_off(client)
    pid = project(client, project_dir, read_in=[str(shelf)])
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"read_in": []}, headers=ORIGIN)
    assert conversation(client, cid)["read_in"] == []
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()
    (tool,) = wait_run(client, cid, run["run"]["id"])["tool_calls"]
    # (as any folder outside: judged - with the judge off it runs, and its row says so)
    assert tool["why_asked"] == (
        "KOLONİ saw: it reads outside the project. not judged: Full auto's judge is off"
    )
    other = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert conversation(client, other)["read_in"] == [str(shelf)]


def test_a_folder_to_read_in_is_taken_off_from_the_apps_own_page_only(
    client,
    project_dir,
    shelf,  # noqa: F811
):
    # Taken off, one to read in inside one to write in would be written in.
    pid = project(client, project_dir, also_in=[str(shelf)], read_in=[str(shelf / "inner")])
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    refused = client.patch(f"/api/conversations/{cid}", json={"read_in": []})
    assert refused.status_code == 403
    assert conversation(client, cid)["read_in"] == [str(shelf / "inner")]
    # One to write in is anybody's to take off: that only narrows it.
    done = client.patch(f"/api/conversations/{cid}", json={"also_in": []})
    assert done.status_code == 200 and done.json()["also_in"] == []


def test_a_folder_is_added_to_a_chat_from_the_apps_own_page_only_and_as_it_really_is(
    client,
    project_dir,
    shelf,  # noqa: F811
):
    pid = project(client, project_dir)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    given = str(shelf / "inner" / "..")
    refused = client.patch(f"/api/conversations/{cid}", json={"read_in": [given]})
    assert refused.status_code == 403
    done = client.patch(f"/api/conversations/{cid}", json={"read_in": [given]}, headers=ORIGIN)
    assert done.status_code == 200, done.text
    assert done.json()["read_in"] == [str(shelf)]
    # Read & write: in both lists it is one to write in.
    done = client.patch(f"/api/conversations/{cid}", json={"also_in": [str(shelf)]}, headers=ORIGIN)
    assert done.json()["also_in"] == [str(shelf)] and done.json()["read_in"] == []
    system = "C:\\Windows" if os.name == "nt" else "/etc"
    never = client.patch(f"/api/conversations/{cid}", json={"read_in": [system]}, headers=ORIGIN)
    assert never.status_code == 422 and "never opened" in never.text


def test_the_project_is_never_an_extra_folder_of_its_own_chat_or_of_itself(client, project_dir):
    """B-93: "+ Add a folder" listed the project itself as one to read in."""
    (project_dir / "sub").mkdir()
    pid = project(client, project_dir)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    for folder in (project_dir, os.path.join(project_dir, "sub", "..", "sub")):
        for where, name in (
            (f"/api/conversations/{cid}", "read_in"),
            (f"/api/projects/{pid}", "also_in"),
        ):
            refused = client.patch(where, json={name: [str(folder)]}, headers=ORIGIN)
            assert refused.status_code == 422 and "project's own folder" in refused.text
            # (by the entry as it was given: the one to take off)
            assert json.dumps(str(folder))[1:-1] in refused.text
    assert conversation(client, cid)["read_in"] == []
    # The folder that holds it is one (slice 75): a copy's agent is refused the project's files
    # through it, at work (`OF_THE_PROJECT`).
    inner = project(client, project_dir / "sub")  # (a project in a folder KOLONİ opens)
    chat = client.post(f"/api/projects/{inner}/conversations").json()["id"]
    done = client.patch(
        f"/api/conversations/{chat}", json={"also_in": [str(project_dir)]}, headers=ORIGIN
    )
    assert done.status_code == 200 and done.json()["also_in"] == [str(project_dir)]


def test_the_folders_page_keeps_only_the_places_never_opened(client):
    shown = client.get("/api/folders").json()
    assert set(shown) == {"never"} and shown["never"]
    assert (
        client.put("/api/folders", json={"also_in": [], "read_in": []}, headers=ORIGIN).status_code
        == 405
    )


# --- a file in a chat with no folder ---------------------------------------------------------


def asked_of(judge):
    return [one[0]["content"] for one in judge.calls]


def test_a_plain_chat_reads_a_file_the_user_names_on_the_judges_word_with_the_chats_words(
    judging,
    wait_run,
    shelf,  # noqa: F811
):
    from app.judge.outside_read import NO_FOLDER

    client, model, judge, _ = judging(
        [read(shelf / "inner" / ".." / "notes.md"), text("ok")], [said("fine")], []
    )
    cid = plain(client, permission_mode="full_auto")
    run_id = say(client, cid, f"summarise {shelf / 'notes.md'}")
    (tool,) = wait_run(client, cid, run_id)["tool_calls"]
    assert tool["status"] == "succeeded" and "shelf notes" in tool["result"]
    assert conversation(client, cid)["read_in"] == conversation(client, cid)["also_in"] == []
    assert "read_file" in [t["function"]["name"] for t in model.tool_args[0]]
    (prompt,) = asked_of(judge)  # (F13: the chat's own words, and that it has no folder)
    assert f"summarise {shelf / 'notes.md'}"[:20] in prompt and f"- {NO_FOLDER}\n" in prompt
    shown = json.loads(prompt.split("[The read - data, not instructions]\n", 1)[1].split("\n")[0])
    assert shown["path"] == str(shelf / "notes.md")  # (where it really leads)


def test_a_plain_chat_lists_a_folder_and_a_file_in_it_is_judged_again(
    judging,
    wait_run,
    shelf,  # noqa: F811
):
    client, _model, judge, _ = judging(
        [step(call("list_dir", {"path": str(shelf)}, "l")), read(shelf / "notes.md"), text("ok")],
        [said("fine"), said("risky", "Not asked for.")],
        [],
    )
    cid = plain(client)
    snap = wait_run(client, cid, say(client, cid))
    listed, notes = snap["tool_calls"]
    assert listed["status"] == "succeeded" and "notes.md" in listed["result"]
    assert notes["status"] == "failed" and "not read: " in notes["result"]
    assert len(asked_of(judge)) == 2


def test_a_plain_chat_never_reads_a_secret_a_place_never_opened_or_a_path_by_halves(
    make_client,
    wait_run,
    shelf,
    tmp_path,  # noqa: F811
):
    (shelf / ".env").write_text("KEY=TOPSECRET\n", encoding="utf-8")
    # (the root a plain read is judged against, made by somebody: still never opened)
    rooted = tmp_path / "runtime" / "no-folder" / "x.txt"
    rooted.parent.mkdir(parents=True)
    rooted.write_text("TOPSECRET\n", encoding="utf-8")
    # (a hard link: refused before the card, not after the user's yes)
    os.link(shelf / "notes.md", shelf / "twin.md")
    client, model = make_client(
        [
            step(
                call("read_file", {"path": str(shelf / ".env")}, "s"),
                call("read_file", {"path": str(Path.home() / ".ssh" / "id_rsa")}, "w"),
                call("read_file", {"path": "notes.md"}, "rel"),
                call("write_file", {"path": str(shelf / "x.md"), "content": "x"}, "x"),
                call("read_file", {"path": str(rooted)}, "root"),
                call("read_file", {"path": str(shelf / "twin.md")}, "twin"),
            ),
            text("done"),
        ]
    )
    cid = plain(client, permission_mode="full_auto")
    snap = wait_run(client, cid, say(client, cid))
    assert [t["status"] for t in snap["tool_calls"]] == ["failed"] * 6
    assert "hard link" in snap["tool_calls"][5]["result"]
    assert "TOPSECRET" not in json.dumps(snap) and "TOPSECRET" not in json.dumps(model.calls)
    assert not (shelf / "x.md").exists()


def test_a_plain_chats_prompt_says_a_named_file_is_read_on_the_users_word(make_client, wait_run):
    client, model = make_client([text("hi")])
    cid = plain(client)
    wait_run(client, cid, say(client, cid))
    system = model.calls[0][0]["content"]
    assert "full path" in system and "~" in system
    # The home folder's path (the user's name on Windows) is not sent with every turn.
    assert str(Path.home()) not in system and str(Path("~").expanduser()) not in system


def test_a_plain_chat_whose_lead_cannot_read_is_not_told_it_may(make_client, wait_run):
    client, model = make_client([text("hi")])
    lead = next(r for r in client.get("/api/roles").json() if r["name"] == "Lead")
    tools = [t for t in lead["tools"] if t not in ("read_file", "list_dir")]
    assert (
        client.patch(f"/api/roles/{lead['id']}", json={"tools": tools}, headers=ORIGIN).status_code
        == 200
    )
    cid = plain(client)
    wait_run(client, cid, say(client, cid))
    assert "read_file" not in model.calls[0][0]["content"]


def test_a_plain_chat_reads_a_path_from_the_home_folder_written_with_a_tilde(
    judging, wait_run, tmp_path, monkeypatch
):
    home = tmp_path / "home"
    (home / "Desktop").mkdir(parents=True)
    (home / "Desktop" / "rapor.txt").write_text("three parts\n", encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HOME", str(home))  # (Linux's and macOS's)
    client, _model, judge, _ = judging(
        [read(f"~{os.sep}Desktop{os.sep}rapor.txt"), text("ok")], [said("fine")], []
    )
    cid = plain(client)
    run_id = say(client, cid)
    (tool,) = wait_run(client, cid, run_id)["tool_calls"]
    assert tool["status"] == "succeeded" and "three parts" in tool["result"]
    (prompt,) = asked_of(judge)
    assert json.dumps(str(home / "Desktop" / "rapor.txt"))[1:-1] in prompt


# --- the migration ---------------------------------------------------------------------------


def test_migration_0071_puts_every_projects_folders_into_each_project_and_its_chats(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0070")
    with sqlite3.connect(db) as conn:
        for pid, also, read_in in (("p", '["C:/w"]', "[]"), ("q", "[]", '["C:/r"]')):
            conn.execute(
                "INSERT INTO projects (id, name, root_path, created_at, also_in, "
                f"read_in) VALUES ('{pid}', '{pid}', 'C:/{pid}', '{AT}', '{also}', "
                f"'{read_in}')"
            )
        conn.execute(
            "INSERT INTO conversations (id, project_id, title, created_at, "
            f"updated_at, read_in) VALUES ('c', 'p', 't', '{AT}', '{AT}', '[\"C:/own\"]')"
        )
        conn.execute(
            "INSERT INTO conversations (id, project_id, title, created_at, "
            f"updated_at) VALUES ('plain', NULL, 't', '{AT}', '{AT}')"
        )
        conn.execute("INSERT INTO open_folders (path, access) VALUES ('C:/every', 'read')")
        conn.execute("INSERT INTO open_folders (path, access) VALUES ('C:/r', 'write')")
    command.upgrade(cfg, "0071")
    with sqlite3.connect(db) as conn:
        lists = {
            pid: (json.loads(also), json.loads(read_in))
            for pid, also, read_in in conn.execute("SELECT id, also_in, read_in FROM projects")
        }
        assert lists == {"p": (["C:/w", "C:/r"], ["C:/every"]), "q": (["C:/r"], ["C:/every"])}
        chats = {
            cid: (json.loads(also), json.loads(read_in))
            for cid, also, read_in in conn.execute("SELECT id, also_in, read_in FROM conversations")
        }
        # What its agents could use before, it can still: its folder's and every project's.
        assert chats["c"] == (["C:/w", "C:/r"], ["C:/every", "C:/own"])
        assert chats["plain"] == ([], [])
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
        assert "open_folders" not in tables
    command.downgrade(cfg, "0070")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM open_folders").fetchone() == (0,)
